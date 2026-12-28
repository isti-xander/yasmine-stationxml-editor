# 2026-12-28, version 4.4.0-beta: ISTI, Xander
# HTTP coverage for the Check against GATITO report.

from yasmine.app.enums.xml_node import XmlNodeAttrEnum, XmlNodeEnum
from yasmine.app.models import XmlNodeAttrModel, XmlNodeAttrValModel
from yasmine.app.tests.common.http import YasmineHTTPTestCase

DOCUMENT = """<?xml version="1.0" encoding="UTF-8"?>
<FDSNStationXML xmlns="http://www.fdsn.org/xml/station/1" schemaVersion="1.2">
<Source>test</Source><Created>2026-01-01T00:00:00Z</Created>
<Network code="XX" startDate="2020-01-01T00:00:00Z">
  <Identifier type="doi">10.1/known</Identifier><Identifier type="doi">10.1/other</Identifier>
  <Comment><Value>Network note</Value></Comment>
  <Station code="STA" startDate="2020-01-01T00:00:00Z">
    <Description>Quiet place</Description>
    <Comment><Value>Station is down</Value></Comment>
    <Comment><Value>Free text</Value></Comment>
    <Comment><Value>Free text</Value></Comment>
    <Latitude>45</Latitude><Longitude>5</Longitude><Elevation>100</Elevation>
    <Site><Name>Somewhere</Name></Site>
    <Vault>Granite cave</Vault><Geology>Rock</Geology>
    <Equipment><Type>Modem</Type><Manufacturer>Any</Manufacturer><Model>M1</Model></Equipment>
    <Equipment><Type>Battery</Type><Model>Wrong</Model></Equipment>
    <Operator><Agency>Known agency</Agency></Operator>
    <Operator><Agency>Unknown agency</Agency></Operator>
    <Channel code="BHZ" locationCode="00" startDate="2020-01-01T00:00:00Z">
      <ExternalReference><URI>http://y</URI><Description>Y</Description></ExternalReference>
      <Latitude>45</Latitude><Longitude>5</Longitude><Elevation>100</Elevation><Depth>0</Depth>
      <CalibrationUnits><Name>M/S</Name></CalibrationUnits>
    </Channel>
  </Station>
</Network>
</FDSNStationXML>"""


class GatitoValidationHttpTest(YasmineHTTPTestCase):
    def setUp(self):
        super(GatitoValidationHttpTest, self).setUp()
        self.db = self._app.db
        self.xml_id = self._import_document()

    def _import_document(self):
        boundary = 'yasmine'
        body = (
            '--{0}\r\nContent-Disposition: form-data; name="name"\r\n\r\ngatito\r\n'
            '--{0}\r\nContent-Disposition: form-data; name="xml-path"; filename="a.xml"\r\n'
            'Content-Type: text/xml\r\n\r\n{1}\r\n--{0}--\r\n'
        ).format(boundary, DOCUMENT)
        response, payload = self.fetch_json(
            '/api/xml/ie/', method='POST', body=body,
            headers={'Content-Type': 'multipart/form-data; boundary=%s' % boundary})
        self.assertTrue(payload.get('success'), msg=payload)
        _, payload = self.fetch_json('/api/xml/')
        return payload['data'][0]['id']

    def _add_library(self, node_id, attr_name, *values):
        attr = self.db.query(XmlNodeAttrModel).filter(XmlNodeAttrModel.name == attr_name).one()
        for value in values:
            self.db.add(XmlNodeAttrValModel(node_id=node_id, attr_id=attr.id, value_obj=value))
        self.db.commit()

    def _validate(self):
        response, payload = self.fetch_json('/api/xml/validate-gatito/%s' % self.xml_id)
        self.assertEqual(200, response.code)
        self.assertTrue(payload['success'], msg=payload)
        return payload

    def _values(self, payload, category):
        return [(x['path'].split(' ')[0], x['message'].split('"')[1])
                for x in payload['issues'] if x['category'] == category]

    def test_nothing_is_checked_without_a_library(self):
        payload = self._validate()
        self.assertFalse(payload['library_loaded'])
        self.assertEqual([], payload['issues'])
        self.assertEqual([], payload['checked'])

    def test_only_fields_with_a_list_are_checked(self):
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.VAULT, {'value': 'Tunnel', 'description': None})
        # A list whose entries are all empty is the same as no list.
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.GEOLOGY, {'value': None, 'description': None})
        payload = self._validate()
        self.assertTrue(payload['library_loaded'])
        self.assertEqual(['Station vault'], payload['checked'])
        self.assertIn('Station geology', payload['not_checked'])
        self.assertEqual([('Vault', '"Granite cave" is not in the GATITO library')],
                         [(x['category'], x['message']) for x in payload['issues']])
        self.assertTrue(payload['issues'][0]['path'].startswith('XX.STA ['), msg=payload['issues'])

    def test_known_values_pass_and_others_are_reported(self):
        self._add_library(XmlNodeEnum.NETWORK, XmlNodeAttrEnum.IDENTIFIERS, {'value': 'doi:10.1/known'})
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.COMMENTS, {'value': 'Station is  down'})
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.OPERATORS, {'agency': 'Known agency'})
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.SITE, {'Name': 'Elsewhere'})
        self._add_library(XmlNodeEnum.CHANNEL, XmlNodeAttrEnum.CALIBRATION_UNITS, {'value': 'm/s'})
        self._add_library(
            XmlNodeEnum.STATION, XmlNodeAttrEnum.EQUIPMENTS,
            {'type': 'Modem', 'manufacturer': None, 'model': 'M1'},
            {'type': 'Battery', 'manufacturer': None, 'model': 'B1'})
        payload = self._validate()
        self.assertEqual([('XX', 'doi:10.1/other')], self._values(payload, 'Identifiers'))
        # The network comment has no list, and a repeated comment is reported once.
        self.assertEqual([('XX.STA', 'Free text')], self._values(payload, 'Comments'))
        self.assertEqual([('XX.STA', 'Unknown agency')], self._values(payload, 'Operators'))
        self.assertEqual([('XX.STA', 'Somewhere')], self._values(payload, 'Site'))
        self.assertEqual([('XX.STA', 'Battery, Wrong')], self._values(payload, 'Equipment'))
        self.assertEqual([('XX.STA.00.BHZ', 'M/S')], self._values(payload, 'Calibration units'))
        self.assertEqual(6, len(payload['issues']), msg=payload['issues'])

    def test_equipment_matches_on_every_property_of_the_entry(self):
        entry = {'type': 'Modem', 'description': None, 'manufacturer': 'Any', 'vendor': None, 'model': 'M1'}
        battery = {'type': 'Battery'}
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.EQUIPMENTS, dict(entry, vendor='Shop'), battery)
        self.assertEqual([('XX.STA', 'Modem, Any, M1')], self._values(self._validate(), 'Equipment'))
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.EQUIPMENTS, dict(entry, description='4G'))
        self.assertEqual([('XX.STA', 'Modem, Any, M1')], self._values(self._validate(), 'Equipment'))
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.EQUIPMENTS, entry)
        self.assertEqual([], self._values(self._validate(), 'Equipment'))

    def test_fields_come_from_the_imported_values(self):
        # No GATITO file describes this field: the stored level and field are enough.
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.DESCRIPTION, {'value': 'Known'})
        payload = self._validate()
        self.assertEqual(['Station description'], payload['checked'])
        self.assertEqual([('XX.STA', 'Quiet place')], self._values(payload, 'Description'))
        self.assertEqual(1, len(payload['issues']), msg=payload['issues'])

    def test_objects_without_a_rule_are_named_and_not_reported(self):
        self._add_library(XmlNodeEnum.STATION, XmlNodeAttrEnum.EXTERNAL_REFERENCES, {'uri': 'http://x'})
        # Text in the library, but objects in the document.
        self._add_library(XmlNodeEnum.CHANNEL, XmlNodeAttrEnum.EXTERNAL_REFERENCES, {'value': 'http://x'})
        payload = self._validate()
        self.assertTrue(payload['library_loaded'])
        self.assertEqual([], payload['checked'])
        self.assertEqual(['Station external references', 'Channel external references'], payload['not_comparable'])
        self.assertEqual([], payload['issues'])

    def test_unknown_document(self):
        response, payload = self.fetch_json('/api/xml/validate-gatito/999999')
        self.assertEqual(200, response.code)
        self.assertFalse(payload['success'])
