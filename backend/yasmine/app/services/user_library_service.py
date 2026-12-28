# ****************************************************************************
#
# This file is part of the yasmine editing tool.
#
# yasmine (Yet Another Station Metadata INformation Editor), a tool to
# create and edit station metadata information in FDSN stationXML format,
# is a common development of IRIS and RESIF.
# Development and addition of new features is shared and agreed between * IRIS and RESIF.
#
#
# Version 1.0 of the software was funded by SAGE, a major facility fully
# funded by the National Science Foundation (EAR-1261681-SAGE),
# development done by ISTI and led by IRIS Data Services.
# Version 2.0 of the software was funded by CNRS and development led by * RESIF.
#
# This program is free software; you can redistribute it
# and/or modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version. *
# This program is distributed in the hope that it will be
# useful, but WITHOUT ANY WARRANTY; without even the implied warranty
# of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Lesser General Public License (GNU-LGPL) for more details. *
# You should have received a copy of the GNU Lesser General Public
# License along with this software. If not, see
# <https://www.gnu.org/licenses/>
#
#
# 2019/10/07 : version 2.0.0 initial commit
# 2026-09-18, version 4.1.3-beta: ASGSR, Alexey Emanov
# 2026-12-28: skip GATITO files without a schema, Xander
# 2026-12-28: import network comments and equipment, Xander
#
# ****************************************************************************/
import logging
import os
import shutil
from pathlib import Path

import jsonref

from yasmine.app.exceptions.exceptions import BusinessException
from yasmine.app.models import XmlNodeAttrValModel, XmlNodeAttrModel
from yasmine.app.services.file_convertor_service import FileConvertorService
from yasmine.app.services.file_validator_service import FileValidatorService
from yasmine.app.services.gatito_library import GATITO_FILES
from yasmine.app.settings import RESOURCES_SCHEMA_GATITO
from yasmine.app.utils.db import db_transaction
from yasmine.app.utils.facade import HandlerMixin


class UserLibraryService(HandlerMixin):
    def __init__(self, *_, **__):
        super(UserLibraryService, self).__init__(*_, **__)
        self.logger = logging.getLogger(__name__)

    def import_from_url(self, url):
        new_folder = FileConvertorService(True, False).convert_from_url(url)
        return self._import_converted(new_folder)

    def import_from_zip(self, zip_file):
        new_folder = FileConvertorService(True, False).convert_from_zip(zip_file)
        return self._import_converted(new_folder)

    def import_from_folder(self, folder):
        new_folder = FileConvertorService(True, False).convert_from_folder(folder)
        return self._import_converted(new_folder)

    def _import_converted(self, folder):
        """Import a converted library and return the names of the skipped files."""
        try:
            skipped = self._remove_unknown_files(folder)
            self._parse_library(folder)
            return skipped
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _remove_unknown_files(self, folder):
        """Drop files without a schema, so that new GATITO object types do not block the import."""
        known, unknown = [], []
        for file in Path(folder).iterdir():
            if file.is_file():
                (known if os.path.isfile(self._schema_path(file)) else unknown).append(file)
        if not known:
            # Importing replaces every list: an unrelated archive must not clear them.
            raise BusinessException('No GATITO library files were found. Nothing was imported.')
        for file in unknown:
            file.unlink()
        skipped = sorted(f'{file.stem}.yaml' for file in unknown)
        if skipped:
            self.logger.warning('Skipped unknown GATITO files: %s', ', '.join(skipped))
        return skipped

    @staticmethod
    def _schema_path(file):
        return os.path.join(RESOURCES_SCHEMA_GATITO, f'{Path(file).stem}.schema.json')

    def _parse_library(self, folder):
        self._validate_files(folder)

        with db_transaction(self.db):
            self.db.query(XmlNodeAttrValModel)\
                .filter(XmlNodeAttrValModel.node_inst_id.is_(None))\
                .delete()
            attr_ids = {attr.name: attr.id for attr in self.db.query(XmlNodeAttrModel).all()}
            for gatito_file in GATITO_FILES:
                self.db.add_all(self._parse_file(gatito_file, attr_ids.get(gatito_file.field), folder))

    def _validate_files(self, folder):
        files = [p for p in Path(folder).iterdir() if p.is_file()]
        all_errors = []
        for file in files:
            errors = FileValidatorService(self).validate([file], self._schema_path(file))
            all_errors.extend(errors)
        if len(all_errors) > 0:
            raise BusinessException('Gatito library is not valid, see log.')

    @staticmethod
    def _parse_file(gatito_file, attr_id, folder):
        path = os.path.join(folder, f'{gatito_file.name}.json')
        if attr_id is None or not os.path.isfile(path):
            return []
        with open(path, 'rb') as f:
            items = jsonref.load(f, base_uri=Path(folder).as_uri())
        result = []
        for node_id in gatito_file.levels:
            for item in items:
                value_obj = gatito_file.convert(item)
                if value_obj is not None:
                    result.append(XmlNodeAttrValModel(node_id=node_id, attr_id=attr_id, value_obj=value_obj))
        return result
