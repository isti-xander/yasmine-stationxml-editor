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
#
# ****************************************************************************/


import os
import shutil
import tempfile
import unittest
from zipfile import ZipFile

from obspy.core.inventory import Equipment

from yasmine.app.enums.xml_node import XmlNodeAttrEnum, XmlNodeEnum
from yasmine.app.exceptions.exceptions import BusinessException
from yasmine.app.models import XmlNodeAttrModel, XmlNodeAttrValModel
from yasmine.app.models.inventory import XmlNodeAttrRelationModel
from yasmine.app.services.gatito_library import GATITO_FILES, equipment_properties
from yasmine.app.services.user_library_service import UserLibraryService
from yasmine.app.settings import RESOURCES_SCHEMA_GATITO
from yasmine.app.tests.integration.utils.integration_util import get_file_path, migrate_db, remove_db
from yasmine.app.utils.facade import DbMixin

FIXTURE = 'gatito/gatito-master'


class ParseUserLibraryYamlTest(unittest.TestCase, DbMixin):
    def __init__(self, *args, **kwargs):
        super(ParseUserLibraryYamlTest, self).__init__(*args, **kwargs)
        migrate_db(__class__.__name__)
        DbMixin.__init__(self, *args, **kwargs)

    def test_import_user_library_from_folder(self):
        folder = get_file_path(FIXTURE)
        if not os.path.isdir(folder):
            self.skipTest('gatito fixture folder is missing')
        UserLibraryService(self).import_from_folder(folder)
        self._check_common_result()
        self._check_folder_result()

    def test_import_user_library_from_zip(self):
        file = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'data/gatito/gatito-master.zip')
        if not os.path.isfile(file):
            self.skipTest('gatito zip fixture is missing')
        with ZipFile(file, 'r') as zip_file:
            UserLibraryService(self).import_from_zip(zip_file)
        self._check_common_result()
        # The zip has no network_comment.yaml or equipment.yaml: older libraries must still import.
        self.assertEqual([], self._network_comments())
        self.assertEqual([], self._equipment(XmlNodeEnum.STATION))

    def test_every_schema_is_imported(self):
        schemas = {name[:-len('.schema.json')] for name in os.listdir(RESOURCES_SCHEMA_GATITO)
                   if name.endswith('.schema.json')}
        self.assertEqual(schemas, {gatito_file.name for gatito_file in GATITO_FILES})

    def test_the_schemas_map_files_to_fields_of_the_editor(self):
        files = {(gatito_file.name, gatito_file.field): gatito_file.levels for gatito_file in GATITO_FILES}
        self.assertEqual((XmlNodeEnum.STATION,), files['geology', XmlNodeAttrEnum.GEOLOGY])
        self.assertEqual((XmlNodeEnum.CHANNEL,), files['channel_comment', XmlNodeAttrEnum.COMMENTS])
        self.assertEqual((XmlNodeEnum.STATION, XmlNodeEnum.CHANNEL), files['equipment', XmlNodeAttrEnum.EQUIPMENTS])

        rows = self.db.query(XmlNodeAttrRelationModel.node_id, XmlNodeAttrModel.name) \
            .join(XmlNodeAttrModel, XmlNodeAttrModel.id == XmlNodeAttrRelationModel.attr_id).all()
        editor_fields = {tuple(row) for row in rows}
        for (name, field), levels in files.items():
            for level in levels:
                self.assertIn((level, field), editor_fields, msg=name)

    def test_equipment_properties_come_from_the_schema(self):
        self.assertEqual(
            ['type', 'description', 'manufacturer', 'vendor', 'model'], list(equipment_properties()))
        # The report reads them from the document's equipment, so the names must exist there.
        for name in equipment_properties():
            self.assertTrue(hasattr(Equipment(), name), msg=name)

    def _write_unknown_file(self, folder):
        with open(os.path.join(folder, 'sensor.yaml'), 'w') as file:
            file.write('- Sensor: STS-2\n')

    def test_unknown_files_are_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(get_file_path(FIXTURE), folder, dirs_exist_ok=True)
            self.assertEqual([], UserLibraryService(self).import_from_folder(folder))
            self._write_unknown_file(folder)
            self.assertEqual(['sensor.yaml'], UserLibraryService(self).import_from_folder(folder))
        self._check_common_result()

    def test_known_files_are_still_validated(self):
        with tempfile.TemporaryDirectory() as folder:
            self._write_unknown_file(folder)
            with open(os.path.join(folder, 'vault.yaml'), 'w') as file:
                file.write('- Wrong: Tunnel\n')
            with self.assertRaises(BusinessException):
                UserLibraryService(self).import_from_folder(folder)

    def test_archive_without_known_files_keeps_the_lists(self):
        UserLibraryService(self).import_from_folder(get_file_path(FIXTURE))
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(BusinessException):
                UserLibraryService(self).import_from_folder(folder)
            self._write_unknown_file(folder)
            with self.assertRaises(BusinessException):
                UserLibraryService(self).import_from_folder(folder)
        self._check_common_result()

    @unittest.skip
    def test_user_library_from_url(self):
        url = "https://gitlab.com/resif/gatito/-/archive/master/gatito-master.zip"
        UserLibraryService(self).import_from_url(url)

    def _library_values(self, node_id, attr_name):
        data = self.db.query(XmlNodeAttrValModel).filter(XmlNodeAttrValModel.node_inst_id.is_(None)).all()
        return [x.value_obj for x in data if x.attr_name == attr_name and x.node_id == node_id]

    def _network_comments(self):
        return [x['value'] for x in self._library_values(XmlNodeEnum.NETWORK, XmlNodeAttrEnum.COMMENTS)]

    def _equipment(self, node_id):
        return self._library_values(node_id, XmlNodeAttrEnum.EQUIPMENTS)

    def _check_folder_result(self):
        self.assertEqual(4, len(self._network_comments()))
        self.assertIn('Network is closed', self._network_comments())

        self.assertEqual([], self._equipment(XmlNodeEnum.NETWORK))
        for node_id in (XmlNodeEnum.STATION, XmlNodeEnum.CHANNEL):
            equipment = self._equipment(node_id)
            self.assertEqual(['Battery', 'Modem'], sorted(x['type'] for x in equipment))
            self.assertIn({
                'type': 'Modem',
                'description': 'Cellular data transmission',
                'manufacturer': 'Example Manufacturer',
                'vendor': 'Example Vendor',
                'model': '130',
            }, equipment)

        data = self.db.query(XmlNodeAttrValModel).filter(XmlNodeAttrValModel.node_inst_id.is_(None)).all()
        node_id = XmlNodeEnum.STATION

        items = list((filter(lambda x: x.attr_name == XmlNodeAttrEnum.OPERATORS and x.node_id == node_id, data)))
        operator = items[0].value_obj
        self.assertIsNotNone(operator.get('agency'))
        self.assertIsNotNone(operator.get('website'))
        self.assertIsNotNone(operator.get('help'))
        self.assertEqual(2, len(operator.get('contacts')))

    def _check_common_result(self):
        data = self.db.query(XmlNodeAttrValModel).filter(XmlNodeAttrValModel.node_inst_id.is_(None)).all()

        node_id = XmlNodeEnum.NETWORK
        items = list((filter(lambda x: x.attr_name == XmlNodeAttrEnum.IDENTIFIERS and x.node_id == node_id, data)))
        self.assertEqual(2, len(items))
        self.assertIsNotNone(next((x for x in items if x.value_obj.get('value') == 'doi:10.18715/GEOSCOPE.G'), None))

        node_id = XmlNodeEnum.STATION
        items = list((filter(lambda x: x.attr_name == XmlNodeAttrEnum.VAULT and x.node_id == node_id, data)))
        self.assertEqual(22, len(items))
        self.assertIsNotNone(next((x for x in items if x.value_obj.get('value') == 'Tunnel'), None))
        items = list((filter(lambda x: x.attr_name == XmlNodeAttrEnum.GEOLOGY and x.node_id == node_id, data)))
        self.assertEqual(11, len(items))
        self.assertIsNotNone(next((x for x in items if x.value_obj.get('value') == 'O (other)'), None))
        items = list((filter(lambda x: x.attr_name == XmlNodeAttrEnum.COMMENTS and x.node_id == node_id, data)))
        self.assertEqual(12, len(items))
        self.assertIsNotNone(next((x for x in items if x.value_obj.get('value') == 'Station is down'), None))

        node_id = XmlNodeEnum.CHANNEL
        items = list((filter(lambda x: x.attr_name == XmlNodeAttrEnum.COMMENTS and x.node_id == node_id, data)))
        self.assertEqual(21, len(items))
        self.assertIsNotNone(next((x for x in items if x.value_obj.get('value') == 'Channel is down'), None))

    @classmethod
    def tearDownClass(cls):
        remove_db(__class__.__name__)


if __name__ == "__main__":
    unittest.main()
