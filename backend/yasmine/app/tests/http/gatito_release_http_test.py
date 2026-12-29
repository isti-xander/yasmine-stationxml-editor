# 2026-12-29, version 4.4.0-beta: ISTI, Xander
# HTTP coverage for GATITO releases: status, update, upload and automatic refresh.

import io
import json
from unittest.mock import patch
from urllib.error import URLError
from zipfile import ZipFile

from yasmine.app.enums.xml_node import XmlNodeAttrEnum, XmlNodeEnum
from yasmine.app.models import XmlNodeAttrModel, XmlNodeAttrValModel
from yasmine.app.tests.common.http import YasmineHTTPTestCase

URL = '/api/helper/gatito-release/'
PACKAGES = 'https://gitlab.com/api/v4/projects/15309046/packages'


def library(vault):
    data = io.BytesIO()
    with ZipFile(data, 'w') as zip_file:
        zip_file.writestr('vault.yaml', '- %s\n' % vault)
    return data.getvalue()


class GatitoReleaseHttpTest(YasmineHTTPTestCase):
    def setUp(self):
        super(GatitoReleaseHttpTest, self).setUp()
        self.releases = {}  # newest first
        self.offline = False
        self.requested = []
        for target in ('gatito_release_service.urlopen', 'file_convertor_service.urlopen'):
            self._patch('yasmine.app.services.' + target, self._urlopen)
        self._patch('yasmine.app.services.gatito_release_service.validate_url', lambda url: url)
        self._patch('yasmine.app.services.file_convertor_service.validate_url', lambda url: url)

    def _patch(self, target, value):
        patcher = patch(target, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _urlopen(self, request, timeout):
        url = request.full_url
        self.requested.append(url)
        if self.offline:
            raise URLError(OSError('no network'))
        if url.startswith(PACKAGES + '?'):
            packages = [{'name': 'gatito', 'version': 'latest'}, {'name': 'gatito-old', 'version': 'v9'}]
            packages += [{'name': 'gatito', 'version': version} for version in self.releases]
            return io.BytesIO(json.dumps(packages).encode('utf-8'))
        version = url[len(PACKAGES + '/generic/gatito/'):-len('/gatito.zip')]
        return io.BytesIO(self.releases[version])

    def _status(self):
        response, payload = self.fetch_json(URL)
        self.assertEqual(200, response.code)
        return payload

    def _update(self):
        return self.fetch_json(URL, method='POST', body={})[1]

    def _configure(self, **values):
        payload = self.fetch_json('/api/cfg/0', method='PUT', body=values)[1]
        self.assertTrue(payload['success'])

    def _upload(self, data):
        body = (b'--X\r\nContent-Disposition: form-data; name="zip-path"; filename="g.zip"\r\n'
                b'Content-Type: application/zip\r\n\r\n' + data + b'\r\n--X--\r\n')
        payload = self.fetch_json('/api/helper/zip-user-library/', method='POST', body=body,
                                  headers={'Content-Type': 'multipart/form-data; boundary=X'})[1]
        self.assertTrue(payload['success'], msg=payload)

    def _refresh(self, due=True):
        if due:
            self._app.gatito_checked_at = None
        self._app._refresh_gatito_blocking()

    def _vaults(self):
        rows = self._app.db.query(XmlNodeAttrValModel) \
            .join(XmlNodeAttrModel, XmlNodeAttrModel.id == XmlNodeAttrValModel.attr_id) \
            .filter(XmlNodeAttrValModel.node_inst_id.is_(None), XmlNodeAttrValModel.node_id == XmlNodeEnum.STATION,
                    XmlNodeAttrModel.name == XmlNodeAttrEnum.VAULT).all()
        values = [row.value_obj['value'] for row in rows]
        self._app.db.remove()
        return values

    def test_defaults(self):
        config = self.fetch_json('/api/cfg/0')[1]
        self.assertEqual(PACKAGES, config['general__user_library_source_url'])
        self.assertFalse(config['gatito__auto_refresh'])
        self.assertEqual(60, config['gatito__refresh_minutes'])

    def test_update_imports_the_newest_release(self):
        self.assertIsNone(self._status()['latest'])
        self.assertIn('No GATITO release', self._update()['message'])

        self.releases = {'v1.2': library('Vault: New'), 'v1.1': library('Vault: Old')}
        status = self._status()
        self.assertEqual((None, None, 'v1.2'), (status['version'], status['imported_at'], status['latest']))

        self.assertTrue(self._update()['success'])
        self.assertEqual(['New'], self._vaults())
        status = self._status()
        self.assertEqual(('v1.2', 'v1.2', None), (status['version'], status['latest'], status['error']))
        self.assertRegex(status['imported_at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')

    def test_the_version_is_escaped_in_the_address(self):
        self.releases = {'v1%2Fa': library('Vault: New')}
        with patch('yasmine.app.services.gatito_release_service.GatitoReleaseService.latest_version',
                   return_value='v1/a'):
            self.assertTrue(self._update()['success'])

    def test_a_failed_update_keeps_the_library(self):
        self.releases = {'v1': library('Vault: Tunnel')}
        self._update()
        self.releases = {'v2': library('Wrong: Tunnel')}
        self.assertFalse(self._update()['success'])
        self.assertEqual(['Tunnel'], self._vaults())
        self.assertEqual('v1', self._status()['version'])

    def test_an_unreachable_registry_is_reported(self):
        self.offline = True
        self.assertIn('no network', self._status()['error'])
        self.assertIn('no network', self._update()['message'])

    def test_the_old_zip_address_is_explained(self):
        self._configure(general__user_library_source_url='https://gitlab.com/a/b/-/archive/master/b.zip')
        self.assertIn('must be the packages address', self._status()['error'])
        self.assertIn('must be the packages address', self._update()['message'])
        self.assertEqual([], self.requested)

    def test_automatic_refresh_is_off_by_default(self):
        self.releases = {'v1': library('Vault: Tunnel')}
        self._refresh()
        self.assertEqual([], self.requested)

    def test_automatic_refresh_imports_only_new_releases(self):
        self._configure(gatito__auto_refresh=True, gatito__refresh_minutes=5)
        self.releases = {'v1': library('Vault: Tunnel')}
        self._refresh()
        self.assertEqual(['Tunnel'], self._vaults())

        self.requested.clear()
        self._refresh(due=False)
        self.assertEqual([], self.requested)
        self._refresh()
        self.assertEqual(1, len(self.requested), msg='the archive must not be downloaded again')

        self.releases = {'v2': library('Vault: Cave')}
        self._app.gatito_checked_at -= 5 * 60
        self._refresh(due=False)
        self.assertEqual(['Cave'], self._vaults())

    def test_automatic_refresh_shows_its_error(self):
        self._configure(gatito__auto_refresh=True)
        self.releases = {'v1': library('Wrong: Tunnel')}
        self._refresh()
        self.assertIn('Automatic refresh failed', self._status()['error'])

        self.releases = {'v2': library('Vault: Tunnel')}
        self._refresh()
        self.assertIsNone(self._status()['error'])

    def test_an_uploaded_library_pauses_automatic_refresh(self):
        self._configure(gatito__auto_refresh=True)
        self.releases = {'v1': library('Vault: Tunnel')}
        self._upload(library('Vault: Mine'))
        self._refresh()
        self.assertEqual(['Mine'], self._vaults())
        status = self._status()
        self.assertTrue(status['paused'])
        self.assertIsNone(status['version'])
        self.assertIsNotNone(status['imported_at'])

        self.assertTrue(self._update()['success'])
        self.assertFalse(self._status()['paused'])
        self.releases = {'v2': library('Vault: Cave')}
        self._refresh()
        self.assertEqual(['Cave'], self._vaults())
