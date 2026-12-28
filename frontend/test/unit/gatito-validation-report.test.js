/* 2026-12-28, version 4.4.0-beta: ISTI, Xander */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {htmlEncode, loadSingleton} = require('./ext-singleton');

const CONTROLLER = 'app/view/builder/BuilderController.js';
const issue = (path, message, category) => ({
  severity: 'warning', category: category || 'Operators', path: path, message: message
});

test('a value used in many places is one list line', () => {
  const controller = loadSingleton(CONTROLLER, {yasmine: {}});
  const rows = ['A.1 [2020 – 2021]', 'A.1 [2021 – open]', 'A.2', 'A.3', 'A.4', 'A.5'].map((path) => issue(path, 'same'));
  const grouped = controller.groupRepeatedIssues(rows.concat([issue('A.1', 'same', 'Comments')]));
  assert.deepEqual(Array.from(grouped, (row) => [row.category, row.path]), [
    ['Operators', 'A.1, A.2, A.3 and 2 more'],
    ['Comments', 'A.1']
  ]);
  assert.equal(rows[0].path, 'A.1 [2020 – 2021]');
});

test('the report counts distinct values and names the unchecked fields', () => {
  const controller = loadSingleton(CONTROLLER, {yasmine: {}, Ext: {String: {htmlEncode: htmlEncode}}});
  let shown;
  controller.showIssueReport = (rows, options) => {
    shown = {rows: rows, options: options};
  };
  controller.showGatitoValidationReport({
    issues: [issue('A.1', 'same'), issue('A.2', 'same')],
    checked: ['Station operators'],
    not_checked: ['Station site'],
    not_comparable: ['Channel <types>']
  });
  assert.equal(shown.options.title, 'GATITO check — 1 value not in the library');
  assert.equal(shown.rows.length, 2);
  assert.match(shown.options.note, /Checked:<\/b> Station operators/);
  assert.match(shown.options.note, /Not checked \(no list in GATITO\):<\/b> Station site/);
  assert.match(shown.options.note, /cannot compare them\):<\/b> Channel &lt;types&gt;$/);
});
