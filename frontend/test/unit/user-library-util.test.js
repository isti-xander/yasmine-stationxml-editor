/* 2026-12-28, version 4.4.0-beta: ISTI, Xander */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {htmlEncode, loadSingleton} = require('./ext-singleton');

function setup() {
  const shown = {toasts: 0, alerts: []};
  const util = loadSingleton('app/utils/UserLibraryUtil.js', {
    Ext: {
      String: {htmlEncode: htmlEncode},
      toast: () => {
        shown.toasts += 1;
      },
      MessageBox: {alert: (title, message) => shown.alerts.push(message)}
    }
  });
  return {util, shown};
}

test('a complete import only shows the toast', () => {
  const {util, shown} = setup();
  util.showImported({success: true, skipped: []});
  util.showImported({success: true});
  assert.equal(shown.toasts, 2);
  assert.equal(shown.alerts.length, 0);
});

test('skipped files are named', () => {
  const {util, shown} = setup();
  util.showImported({success: true, skipped: ['a<b.yaml', 'sensor.yaml']});
  assert.equal(shown.toasts, 0);
  assert.match(shown.alerts[0], /a&lt;b\.yaml, sensor\.yaml$/);
});
