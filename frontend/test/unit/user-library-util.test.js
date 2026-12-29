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

test('the release text covers every state of the library', () => {
  const {util} = setup();
  const text = (status) => util.releaseText(status);
  const imported = '2026-12-29T10:15:30Z';

  assert.equal(text({version: 'v1', imported_at: imported, latest: 'v1'}),
    'Installed: GATITO v1, imported 2026-12-29 10:15 UTC<br>This is the latest release.');
  assert.match(text({version: 'v1', imported_at: imported, latest: 'v<2'}), /GATITO v&lt;2 is available/);

  const uploaded = text({version: null, imported_at: imported, latest: 'v2', paused: true});
  assert.match(uploaded, /uploaded file \(version N\/A\).*Latest release: v2.*paused/);
  assert.doesNotMatch(uploaded, /is available/);

  assert.match(text({}), /version unknown<br>No release has been published yet/);
  const failed = text({error: 'a<b'});
  assert.match(failed, /a&lt;b/);
  assert.doesNotMatch(failed, /No release/);
});
