/* 2026-12-28, version 4.4.0-beta: ISTI, Xander */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {loadSingleton} = require('./ext-singleton');

const CONTROLLER =
  'classic/src/view/builder/parameter/items/equipments/EquipmentsEditorController.js';

function recordWith(values) {
  return {
    values: values,
    get: (key) => values[key],
    set: (key, value) => {
      values[key] = value;
    }
  };
}

function setup(viewModelValues) {
  const controller = loadSingleton(CONTROLLER, {yasmine: {}});
  const vm = recordWith(viewModelValues);
  controller.getViewModel = () => vm;
  return {controller, vm};
}

const TEMPLATE = recordWith({
  type: 'Modem', description: '', model: '130', manufacturer: 'Example', vendor: ''
});

test('a template fills the descriptive fields and keeps device-specific ones', () => {
  const equipment = recordWith({
    type: 'Old', description: 'Old description', model: 'Old', manufacturer: 'Old',
    vendor: 'Old', serialNumber: 'SN1', resourceId: 'R1', installationDate: 'D1'
  });
  const {controller} = setup({selectedEquipment: equipment});
  controller.onGatitoSelect(null, TEMPLATE);
  assert.deepEqual(equipment.values, {
    type: 'Modem', description: '', model: '130', manufacturer: 'Example',
    vendor: '', serialNumber: 'SN1', resourceId: 'R1', installationDate: 'D1'
  });
});

test('a template without a selected equipment is ignored', () => {
  const {controller} = setup({selectedEquipment: null});
  assert.doesNotThrow(() => controller.onGatitoSelect(null, TEMPLATE));
});
