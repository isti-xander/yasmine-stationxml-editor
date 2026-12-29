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
# 2026-12-29, version 4.4.0-beta: ISTI, Xander
#
# ****************************************************************************/
"""Keep the GATITO library up to date with the releases in its GitLab Package Registry."""
import json
import logging
import time
from http.client import HTTPException
from urllib.parse import quote
from urllib.request import Request, urlopen

from yasmine.app.exceptions.exceptions import BusinessException
from yasmine.app.services.user_library_service import LIBRARY_LOCK, UserLibraryService
from yasmine.app.utils.facade import HandlerMixin
from yasmine.app.utils.url_guard import validate_url

PACKAGE = 'gatito'
ARCHIVE = 'gatito.zip'
# The CI also publishes every release under this fixed name.
LATEST_ALIAS = 'latest'
CHECK_TIMEOUT = 10
DEFAULT_REFRESH_MINUTES = 60


class GatitoReleaseService(HandlerMixin):
    def __init__(self, *_, **__):
        super(GatitoReleaseService, self).__init__(*_, **__)
        self.logger = logging.getLogger(__name__)

    def status(self):
        """Compare the installed library with the newest release."""
        installed = UserLibraryService(self.application).installed()
        latest, error = None, None
        try:
            latest = self.latest_version()
        except BusinessException as err:
            error = str(err)
        automatic = bool(self.config.get('gatito', 'auto_refresh'))
        paused = automatic and self._is_uploaded(installed)
        if automatic and not paused and latest and latest != installed['version']:
            # The registry answers, so what is left to explain is a refresh that failed.
            error = self.application.gatito_refresh_error
        return {
            'success': True,
            'version': installed['version'],
            'imported_at': installed['imported_at'],
            'latest': latest,
            'paused': paused,
            'error': error,
        }

    def update(self):
        """Import the newest release and return the names of the skipped files."""
        with LIBRARY_LOCK:
            version = self.latest_version()
            if version is None:
                raise BusinessException('No GATITO release has been published yet.')
            return self._import(version)

    def refresh_if_due(self):
        """Import a new release when automatic refresh is on and its interval has passed."""
        if not self.config.get('gatito', 'auto_refresh'):
            return
        minutes = max(1, int(self.config.get('gatito', 'refresh_minutes') or DEFAULT_REFRESH_MINUTES))
        checked_at = self.application.gatito_checked_at
        if checked_at is not None and time.monotonic() - checked_at < minutes * 60:
            return
        self.application.gatito_checked_at = time.monotonic()
        try:
            self._refresh()
            self.application.gatito_refresh_error = None
        except Exception as err:
            self.application.gatito_refresh_error = f'Automatic refresh failed: {err}'
            self.logger.exception('GATITO refresh failed')

    def _refresh(self):
        with LIBRARY_LOCK:
            installed = UserLibraryService(self.application).installed()
            if self._is_uploaded(installed):
                # Somebody chose this file: keep it until they ask for a release.
                return
            version = self.latest_version()
            if version and version != installed['version']:
                self._import(version)
                self.logger.info('GATITO %s was imported', version)

    def _import(self, version):
        url = f'{self._packages_url()}/generic/{PACKAGE}/{quote(version, safe="")}/{ARCHIVE}'
        return UserLibraryService(self.application).import_from_url(url, version)

    def latest_version(self):
        """Return the tag of the newest release, or None when there is no release."""
        url = f'{self._packages_url()}?package_type=generic&package_name={PACKAGE}' \
              '&order_by=created_at&sort=desc&per_page=100'
        try:
            request = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urlopen(request, timeout=CHECK_TIMEOUT) as response:
                packages = json.load(response)
            # GitLab matches a part of the name, so compare all of it here.
            return next((package['version'] for package in packages
                         if package['name'] == PACKAGE and package['version'] != LATEST_ALIAS), None)
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as err:
            raise BusinessException(f'Cannot read the GATITO releases: {getattr(err, "reason", None) or err}')

    def _packages_url(self):
        url = (self.config.get('general', 'user_library_source_url') or '').strip().rstrip('/')
        if not url.endswith('/packages'):
            raise BusinessException('The GATITO address in Settings must be the packages address of a GitLab '
                                    'project, for example https://gitlab.com/api/v4/projects/15309046/packages')
        try:
            return validate_url(url)
        except ValueError as err:
            raise BusinessException(f'The GATITO address in Settings cannot be used: {err}')

    @staticmethod
    def _is_uploaded(installed):
        return bool(installed['imported_at']) and not installed['version']
