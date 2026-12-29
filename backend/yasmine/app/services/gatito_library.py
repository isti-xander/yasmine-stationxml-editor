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
# 2026-12-28, version 4.4.0-beta: ISTI, Xander
#
# ****************************************************************************/
"""The files of the GATITO library and the document fields they describe.

The import and the Check against GATITO report both read GATITO_FILES, which is built from the schemas in
resources/schemas/gatito: x-levels says which levels a file is for, x-field which StationXML element its
entries are. To support a new file, add its schema, and the element to ELEMENTS if it is not there yet.
"""
import json
import os
import re
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

from yasmine.app.enums.xml_node import XmlNodeAttrEnum, XmlNodeEnum
from yasmine.app.lookup.lookup_objects import OperatorLookup
from yasmine.app.settings import RESOURCES_SCHEMA_GATITO

# name: file name without extension; field: XmlNodeAttrEnum name; levels: node types the values are
# offered for; convert: turns one file entry into the stored value.
GatitoFile = namedtuple('GatitoFile', 'name field levels convert')

LEVELS = {
    'network': XmlNodeEnum.NETWORK,
    'station': XmlNodeEnum.STATION,
    'channel': XmlNodeEnum.CHANNEL,
}


@lru_cache(maxsize=None)
def equipment_properties():
    """Map the document names of the equipment properties to their GATITO names, as the schema lists them."""
    with open(os.path.join(RESOURCES_SCHEMA_GATITO, 'equipment.schema.json'), encoding='utf-8') as file:
        schema = json.load(file)
    names = schema['items']['properties']['Equipment']['properties']
    # SerialNumber -> serial_number
    return {re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower(): name for name in names}


def _text(value_key, description_key):
    def convert(item):
        return {'value': item.get(value_key), 'description': item.get(description_key)}
    return convert


def _identifier(item):
    return {'value': f'{item.get("type")}:{item.get("Identifier")}', 'description': item.get('Help')}


def _comment(item):
    comment = item.get('Comment')
    return {'value': comment.get('Value'), 'description': comment.get('subject')}


def _equipment(item):
    equipment = item.get('Equipment')
    return {key: equipment.get(name) for key, name in equipment_properties().items()}


def _operator(item):
    return OperatorLookup().create(item)


def _site(item):
    return item.get('Site')


# The document fields filled from each StationXML element, with their converters. The report lists fields
# in this order. Comments and sites are often specific to one station, so they come last.
ELEMENTS = {
    'Vault': ((XmlNodeAttrEnum.VAULT, _text('Vault', 'Help')),),
    'Geology': ((XmlNodeAttrEnum.GEOLOGY, _text('Geology', 'Help')),),
    'Operator': ((XmlNodeAttrEnum.OPERATORS, _operator),),
    'Identifier': ((XmlNodeAttrEnum.IDENTIFIERS, _identifier),),
    'Equipment': ((XmlNodeAttrEnum.EQUIPMENTS, _equipment),),
    'CalibrationUnits': (
        (XmlNodeAttrEnum.CALIBRATION_UNITS, _text('Name', 'Description')),
        (XmlNodeAttrEnum.CALIBRATION_UNITS_DESCRIPTION, _text('Description', 'Name')),
    ),
    'Comment': ((XmlNodeAttrEnum.COMMENTS, _comment),),
    'Site': ((XmlNodeAttrEnum.SITE, _site),),
}


def _read_files():
    files = {}
    for path in Path(RESOURCES_SCHEMA_GATITO).glob('*.schema.json'):
        schema = json.loads(path.read_text(encoding='utf-8'))
        levels = tuple(LEVELS[level] for level in schema['x-levels'])
        files.setdefault(schema['x-field'], []).append((levels, path.name[:-len('.schema.json')]))
    return tuple(GatitoFile(name, field, levels, convert)
                 for element, fields in ELEMENTS.items()
                 for levels, name in sorted(files.get(element, []))
                 for field, convert in fields)


GATITO_FILES = _read_files()
