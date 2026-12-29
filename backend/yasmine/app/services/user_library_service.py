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
# 2026-12-29: record the imported version, Xander
#
# ****************************************************************************/
import logging
import os
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

import jsonref

from yasmine.app.exceptions.exceptions import BusinessException
from yasmine.app.models import ConfigModel, XmlNodeAttrValModel, XmlNodeAttrModel
from yasmine.app.services.file_convertor_service import FileConvertorService
from yasmine.app.services.file_validator_service import FileValidatorService
from yasmine.app.services.gatito_library import GATITO_FILES
from yasmine.app.settings import RESOURCES_SCHEMA_GATITO
from yasmine.app.utils.db import db_transaction
from yasmine.app.utils.facade import HandlerMixin

# One import at a time: an automatic refresh must not replace a library uploaded meanwhile.
LIBRARY_LOCK = threading.RLock()


class UserLibraryService(HandlerMixin):
    def __init__(self, *_, **__):
        super(UserLibraryService, self).__init__(*_, **__)
        self.logger = logging.getLogger(__name__)

    def import_from_url(self, url, version=None):
        new_folder = FileConvertorService(True, False).convert_from_url(url)
        return self._import_converted(new_folder, version)

    def import_from_zip(self, zip_file):
        new_folder = FileConvertorService(True, False).convert_from_zip(zip_file)
        return self._import_converted(new_folder)

    def import_from_folder(self, folder):
        new_folder = FileConvertorService(True, False).convert_from_folder(folder)
        return self._import_converted(new_folder)

    def installed(self):
        """Return the version and import date of the library. An uploaded library has no version."""
        record = self._installed_record()
        return record.value_obj if record else {'version': None, 'imported_at': None}

    def _installed_record(self):
        return self.db.query(ConfigModel).populate_existing() \
            .filter(ConfigModel.group == 'gatito', ConfigModel.name == 'installed').first()

    def _import_converted(self, folder, version=None):
        """Import a converted library and return the names of the skipped files."""
        try:
            known, skipped = self._split_files(folder)
            self._validate_files(known)
            with LIBRARY_LOCK:
                self._parse_library(folder, version)
            return skipped
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _split_files(self, folder):
        """Return the supported files, and the names of the others: they must not block the import."""
        supported = {gatito_file.name for gatito_file in GATITO_FILES}
        files = list(Path(folder).iterdir())
        known = [file for file in files if file.stem in supported]
        if not known:
            # Importing replaces every list: an unrelated archive must not clear them.
            raise BusinessException('No GATITO library files were found. Nothing was imported.')
        skipped = sorted(f'{file.stem}.yaml' for file in files if file.stem not in supported)
        if skipped:
            self.logger.warning('Skipped unknown GATITO files: %s', ', '.join(skipped))
        return known, skipped

    def _parse_library(self, folder, version):
        with db_transaction(self.db):
            self.db.query(XmlNodeAttrValModel)\
                .filter(XmlNodeAttrValModel.node_inst_id.is_(None))\
                .delete()
            attr_ids = {attr.name: attr.id for attr in self.db.query(XmlNodeAttrModel).all()}
            for gatito_file in GATITO_FILES:
                self.db.add_all(self._parse_file(gatito_file, attr_ids.get(gatito_file.field), folder))
            record = self._installed_record()
            if record is None:
                record = ConfigModel(group='gatito', name='installed')
                self.db.add(record)
            record.value_obj = {'version': version,
                                'imported_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}

    def _validate_files(self, files):
        all_errors = []
        for file in files:
            schema = os.path.join(RESOURCES_SCHEMA_GATITO, f'{file.stem}.schema.json')
            errors = FileValidatorService(self).validate([file], schema)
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
        return [XmlNodeAttrValModel(node_id=node_id, attr_id=attr_id, value_obj=gatito_file.convert(item))
                for node_id in gatito_file.levels for item in items]
