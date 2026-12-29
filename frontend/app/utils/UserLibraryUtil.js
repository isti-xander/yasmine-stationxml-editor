/* ****************************************************************************
*
* This file is part of the yasmine editing tool.
*
* yasmine (Yet Another Station Metadata INformation Editor), a tool to
* create and edit station metadata information in FDSN stationXML format,
* is a common development of IRIS and RESIF.
* Development and addition of new features is shared and agreed between * IRIS and RESIF.
*
*
* Version 1.0 of the software was funded by SAGE, a major facility fully
* funded by the National Science Foundation (EAR-1261681-SAGE),
* development done by ISTI and led by IRIS Data Services.
* Version 2.0 of the software was funded by CNRS and development led by * RESIF.
*
* This program is free software; you can redistribute it
* and/or modify it under the terms of the GNU Lesser General Public
* License as published by the Free Software Foundation; either
* version 3 of the License, or (at your option) any later version. *
* This program is distributed in the hope that it will be
* useful, but WITHOUT ANY WARRANTY; without even the implied warranty
* of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
* GNU Lesser General Public License (GNU-LGPL) for more details. *
* You should have received a copy of the GNU Lesser General Public
* License along with this software. If not, see
* <https://www.gnu.org/licenses/>
*
*
* 2019/10/07 : version 2.0.0 initial commit
* 2026-09-27, version 4.4.0-beta: ASGSR, Alexey Emanov
* 2026/12/28 : Xander - name the GATITO files skipped by the import
* 2026/12/29 : Xander - update GATITO from its releases
*
* ****************************************************************************/


Ext.define("yasmine.utils.UserLibraryUtil", {
  singleton: true,
  showImported: function (result) {
    var skipped = result.skipped || [];
    if (!skipped.length) {
      Ext.toast({ html: 'User Library has been imported', align: 't' });
      return;
    }
    Ext.MessageBox.alert(
      'User Library has been imported',
      'These files were skipped because this version of YASMINE does not support them: ' +
        Ext.String.htmlEncode(skipped.join(', '))
    );
  },
  /** Describe the installed library and the newest release, as escaped HTML. */
  releaseText: function (status) {
    var encode = Ext.String.htmlEncode;
    var imported = (status.imported_at || '').replace('T', ' ').replace(/:\d\dZ$/, ' UTC');
    var lines = [];
    if (status.version) {
      lines.push('Installed: GATITO ' + encode(status.version) + ', imported ' + encode(imported));
    } else if (imported) {
      lines.push('Installed: uploaded file (version N/A), imported ' + encode(imported));
    } else {
      lines.push('Installed: version unknown');
    }
    if (status.latest && status.latest === status.version) {
      lines.push('This is the latest release.');
    } else if (status.latest && status.version) {
      lines.push('<b>GATITO ' + encode(status.latest) + ' is available.</b>');
    } else if (status.latest) {
      // An uploaded file can be older or newer than the release, so do not call the release new.
      lines.push('Latest release: ' + encode(status.latest));
    } else if (!status.error) {
      lines.push('No release has been published yet.');
    }
    if (status.paused) {
      lines.push('Automatic refresh is paused, to keep the uploaded file. Click Update to resume it.');
    }
    if (status.error) {
      lines.push(encode(status.error));
    }
    return lines.join('<br>');
  },
  loadRelease: function (callback) {
    Ext.Ajax.request({
      url: '/api/helper/gatito-release/',
      method: 'GET',
      success: function (response) {
        callback(yasmine.utils.UserLibraryUtil.releaseText(JSON.parse(response.responseText)));
      },
      failure: function () {
        callback('Unable to check the GATITO releases.');
      }
    });
  },
  /** Import the newest release. The callback runs whether or not it succeeds. */
  updateToRelease: function (callback) {
    Ext.Ajax.request({
      url: '/api/helper/gatito-release/',
      method: 'POST',
      timeout: 120000,
      success: function (response) {
        var result = {};
        try {
          result = JSON.parse(response.responseText || '{}');
        } catch (e) {
          Ext.MessageBox.alert('Error', 'Unable to import user library.');
          return;
        }
        if (result.success) {
          yasmine.utils.UserLibraryUtil.showImported(result);
        } else {
          Ext.MessageBox.show({
            title: 'An error occurred',
            msg: Ext.String.htmlEncode(result.message),
            buttons: Ext.MessageBox.OK,
            icon: Ext.MessageBox['ERROR']
          });
        }
      },
      failure: function () {
        Ext.MessageBox.alert('Error', 'Unable to import user library.');
      },
      callback: callback
    });
  },
  importFromFile: function (form, onImported) {
    form.submit({
      url: '/api/helper/zip-user-library/',
      success: function (fp, o) {
        var result = {};
        try {
          result = JSON.parse(o.response.responseText || '{}');
        } catch (e) {
          Ext.MessageBox.alert('Error', 'Unable to import user library.');
          return;
        }
        if (result.success) {
          yasmine.utils.UserLibraryUtil.showImported(result);
          onImported();
        } else {
          Ext.MessageBox.alert('Error', result.message || 'Unable to import user library.');
        }
      },
      failure: function (fp, action) {
        var message = (action && action.result && action.result.message) || 'Unable to import user library.';
        Ext.MessageBox.alert('Error', message);
      }
    });
  }
});
