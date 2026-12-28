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

The import and the Check against GATITO report both read GATITO_FILES. To support a new file, add
its schema to resources/schemas/gatito and an entry here.
"""
import json
import os
import re
from collections import namedtuple
from functools import lru_cache

from yasmine.app.enums.xml_node import XmlNodeAttrEnum, XmlNodeEnum
from yasmine.app.lookup.lookup_objects import OperatorLookup
from yasmine.app.settings import RESOURCES_SCHEMA_GATITO

# name: file name without extension; field: XmlNodeAttrEnum name; levels: node types the values are
# offered for; convert: turns one file entry into the stored value, or None to leave it out.
GatitoFile = namedtuple('GatitoFile', 'name field levels convert')

NETWORK = (XmlNodeEnum.NETWORK,)
STATION = (XmlNodeEnum.STATION,)
CHANNEL = (XmlNodeEnum.CHANNEL,)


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
    return {'value': comment.get('Value'), 'description': comment.get('subject')} if comment else None


def _equipment(item):
    equipment = item.get('Equipment')
    return {key: equipment.get(name) for key, name in equipment_properties().items()}


def _operator(item):
    return OperatorLookup().create(item)


def _site(item):
    return item.get('Site')


# The report lists fields in this order. Comments and sites are often specific to one station, so
# they come last.
GATITO_FILES = (
    GatitoFile('vault', XmlNodeAttrEnum.VAULT, STATION, _text('Vault', 'Help')),
    GatitoFile('geology', XmlNodeAttrEnum.GEOLOGY, STATION, _text('Geology', 'Help')),
    GatitoFile('operator', XmlNodeAttrEnum.OPERATORS, STATION, _operator),
    GatitoFile('identifier', XmlNodeAttrEnum.IDENTIFIERS, NETWORK + STATION + CHANNEL, _identifier),
    GatitoFile('equipment', XmlNodeAttrEnum.EQUIPMENTS, STATION + CHANNEL, _equipment),
    GatitoFile('units', XmlNodeAttrEnum.CALIBRATION_UNITS, CHANNEL, _text('Name', 'Description')),
    GatitoFile('units', XmlNodeAttrEnum.CALIBRATION_UNITS_DESCRIPTION, CHANNEL, _text('Description', 'Name')),
    GatitoFile('network_comment', XmlNodeAttrEnum.COMMENTS, NETWORK, _comment),
    GatitoFile('station_comment', XmlNodeAttrEnum.COMMENTS, STATION, _comment),
    GatitoFile('channel_comment', XmlNodeAttrEnum.COMMENTS, CHANNEL, _comment),
    GatitoFile('site', XmlNodeAttrEnum.SITE, STATION, _site),
)
