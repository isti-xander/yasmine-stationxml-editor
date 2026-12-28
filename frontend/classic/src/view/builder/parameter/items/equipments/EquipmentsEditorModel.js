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
* 2026-09-23, version 4.2.0-beta: ASGSR, Alexey Emanov
* 2026/12/28 : Xander - GATITO equipment templates
*
* ****************************************************************************/


Ext.define('yasmine.view.xml.builder.parameter.items.equipments.EquipmentsEditorModel', {
  extend: 'yasmine.view.xml.builder.parameter.ParameterItemEditorModel',
  alias: 'viewmodel.equipments-editor',
  data: {
    selectedEquipment: null
  },
  stores: {
    helpStore: {
      model: 'yasmine.view.xml.builder.parameter.items.equipments.EquipmentTemplate',
      type: 'json',
      proxy: {
        type: 'rest',
        url: '/api/helper/{nodeId}/{attrId}'
      },
      sorters: [{
        property: 'label',
        direction: 'ASC'
      }],
      remoteFilter: false,
      autoLoad: true
    },
    equipmentsStore: {
      model: 'yasmine.view.xml.builder.parameter.items.equipments.Equipment',
      data: []
    },
    calibrationDateStore: {
      model: 'yasmine.view.xml.builder.parameter.items.equipments.CalibrationDate',
      data: []
    }
  },
  formulas: {
    nodeId: {
      bind: {
        bindTo: '{record}'
      },
      get: function (record) {
        return record.get('node_type_id');
      }
    },
    attrId: {
      bind: {
        bindTo: '{record}'
      },
      get: function (record) {
        return record.get('parameterId');
      }
    }
  }
});

Ext.define('yasmine.view.xml.builder.parameter.items.equipments.EquipmentTemplate', {
  extend: 'yasmine.model.CollectionItem',
  fields: [
    {name: 'type', type: 'string'},
    {name: 'description', type: 'string'},
    {name: 'model', type: 'string'},
    {name: 'manufacturer', type: 'string'},
    {name: 'vendor', type: 'string'},
    {
      name: 'label',
      persist: false,
      depends: ['type', 'description', 'model', 'manufacturer'],
      convert: function (value, record) {
        let device = [record.get('manufacturer'), record.get('model')].filter(Boolean).join(' ');
        return [record.get('type'), device || record.get('description')].filter(Boolean).join(' - ');
      }
    }
  ]
});

Ext.define('yasmine.view.xml.builder.parameter.items.equipments.CalibrationDate', {
  extend: 'yasmine.model.CollectionItem',
  fields: [
    { name: 'value', type: 'date' }
  ]
});

Ext.define('yasmine.view.xml.builder.parameter.items.equipments.Equipment', {
  extend: 'yasmine.model.CollectionItem',
  fields: [
    {name: 'type', type: 'string'},
    {name: 'description', type: 'string'},
    {name: 'model', type: 'string'},
    {name: 'manufacturer', type: 'string'},
    {name: 'vendor', type: 'string'},
    {name: 'serialNumber', type: 'string'},
    {name: 'resourceId', type: 'string'},
    {name: 'installationDate', type: 'date', dateFormat: yasmine.Globals.DateReadFormat },
    {name: 'removalDate', type: 'date', dateFormat: yasmine.Globals.DateReadFormat },
    {name: 'calibrationDates', type: 'auto' },
    {
      name: 'summary',
      persist: false,
      depends: ['type', 'description', 'model', 'manufacturer', 'vendor', 'serialNumber', 'resourceId'],
      convert: function (value, record) {
        return `
        ${record.get('type')}
        ${record.get('description')}
        ${record.get('model')}
        ${record.get('manufacturer')}
        ${record.get('vendor')}
        ${record.get('serialNumber')}
        ${record.get('resourceId')}
        `;
      }
    }
  ]
});
