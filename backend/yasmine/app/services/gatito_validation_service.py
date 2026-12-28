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
"""Compare a document with the vocabulary imported from the GATITO library."""
from types import SimpleNamespace

from yasmine.app.enums.xml_node import XmlNodeAttrEnum, XmlNodeEnum
from yasmine.app.exceptions.exceptions import BusinessException
from yasmine.app.models import XmlModel, XmlNodeAttrModel, XmlNodeAttrValModel, XmlNodeInstModel
from yasmine.app.utils.facade import HandlerMixin
from yasmine.app.utils.stationxml_strict_validation import _channel_path, _station_path

LEVELS = {
    XmlNodeEnum.NETWORK: 'Network',
    XmlNodeEnum.STATION: 'Station',
    XmlNodeEnum.CHANNEL: 'Channel',
}

# Report order. Comments and sites are often specific to one station, so they come last.
FIELDS = (
    (XmlNodeAttrEnum.VAULT, 'Vault', (XmlNodeEnum.STATION,)),
    (XmlNodeAttrEnum.GEOLOGY, 'Geology', (XmlNodeEnum.STATION,)),
    (XmlNodeAttrEnum.OPERATORS, 'Operators', (XmlNodeEnum.STATION,)),
    (XmlNodeAttrEnum.IDENTIFIERS, 'Identifiers', tuple(LEVELS)),
    (XmlNodeAttrEnum.EQUIPMENTS, 'Equipment', (XmlNodeEnum.STATION, XmlNodeEnum.CHANNEL)),
    (XmlNodeAttrEnum.CALIBRATION_UNITS, 'Calibration units', (XmlNodeEnum.CHANNEL,)),
    (XmlNodeAttrEnum.CALIBRATION_UNITS_DESCRIPTION, 'Calibration units description', (XmlNodeEnum.CHANNEL,)),
    (XmlNodeAttrEnum.COMMENTS, 'Comments', tuple(LEVELS)),
    (XmlNodeAttrEnum.SITE, 'Site', (XmlNodeEnum.STATION,)),
)

EQUIPMENT_KEYS = ('type', 'manufacturer', 'model')


def _field(item, name):
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


def _text(value):
    return ' '.join(str(value).split()) if value is not None else ''


def _identifier(item):
    if isinstance(item, str):
        return _text(item)
    kind, value = _text(_field(item, 'type')), _text(_field(item, 'value'))
    return '%s:%s' % (kind, value) if kind and value else value


def _document_text(attr_name, item):
    """Return the text of one document value that is compared and reported."""
    if attr_name == XmlNodeAttrEnum.IDENTIFIERS:
        return _identifier(item)
    if attr_name == XmlNodeAttrEnum.OPERATORS:
        return _text(_field(item, 'agency'))
    if attr_name == XmlNodeAttrEnum.COMMENTS:
        return _text(_field(item, 'value'))
    if attr_name == XmlNodeAttrEnum.SITE:
        return _text(_field(item, 'name'))
    if attr_name == XmlNodeAttrEnum.EQUIPMENTS:
        return ' '.join(filter(None, (_text(_field(item, key)) for key in EQUIPMENT_KEYS)))
    return _text(item)


def _library_entry(attr_name, item):
    """Return the comparable form of one library value, or None when it is empty."""
    if attr_name == XmlNodeAttrEnum.EQUIPMENTS:
        # A key the library leaves blank accepts any value.
        entry = {key: _text(item.get(key)) for key in EQUIPMENT_KEYS if _text(item.get(key))}
        return entry or None
    key = {XmlNodeAttrEnum.OPERATORS: 'agency', XmlNodeAttrEnum.SITE: 'Name'}.get(attr_name, 'value')
    return _text(item.get(key)) or None


def _matches(attr_name, item, text, entries):
    if attr_name == XmlNodeAttrEnum.EQUIPMENTS:
        return any(all(_text(_field(item, key)) == value for key, value in entry.items()) for entry in entries)
    return text in entries


class GatitoValidationService(HandlerMixin):
    def validate(self, xml_id):
        if self.db.get(XmlModel, xml_id) is None:
            raise BusinessException('XML not found')

        library = self._load_library()
        result = {'library_loaded': bool(library), 'checked': [], 'not_checked': [], 'issues': []}
        for attr_name, label, node_ids in FIELDS:
            for node_id in node_ids:
                name = '%s %s' % (LEVELS[node_id], label[0].lower() + label[1:])
                result['checked' if (node_id, attr_name) in library else 'not_checked'].append(name)
        if library:
            result['issues'] = self._find_issues(xml_id, library)
        return result

    def _load_library(self):
        """Map (node type, attribute) to its values. A missing or empty list has no key."""
        library = {}
        rows = self.db.query(XmlNodeAttrValModel, XmlNodeAttrModel.name) \
            .join(XmlNodeAttrValModel.attr) \
            .filter(XmlNodeAttrValModel.node_inst_id.is_(None)) \
            .all()
        supported = {attr_name for attr_name, _, _ in FIELDS}
        for row, attr_name in rows:
            if attr_name not in supported:
                continue
            entry = _library_entry(attr_name, row.value_obj or {})
            if entry is not None:
                library.setdefault((row.node_id, attr_name), []).append(entry)
        return library

    def _find_issues(self, xml_id, library):
        nodes = {node.id: node for node in
                 self.db.query(XmlNodeInstModel).filter(XmlNodeInstModel.xml_id == xml_id).all()}
        locations = {}
        values = []
        names = {attr_name for _, attr_name in library} | {XmlNodeAttrEnum.LOCATION_CODE}
        rows = self.db.query(XmlNodeAttrValModel, XmlNodeAttrModel.name) \
            .join(XmlNodeAttrValModel.attr) \
            .join(XmlNodeAttrValModel.node_inst) \
            .filter(XmlNodeInstModel.xml_id == xml_id, XmlNodeAttrModel.name.in_(names)) \
            .all()
        for row, attr_name in rows:
            if row.value is None:
                continue
            if attr_name == XmlNodeAttrEnum.LOCATION_CODE:
                locations[row.node_inst_id] = row.value_obj
            elif (nodes[row.node_inst_id].node_id, attr_name) in library:
                values.append((row.node_inst_id, attr_name, row.value_obj))

        order = {attr_name: index for index, (attr_name, _, _) in enumerate(FIELDS)}
        labels = {attr_name: label for attr_name, label, _ in FIELDS}
        issues = []
        for inst_id, attr_name, value in values:
            node = nodes[inst_id]
            entries = library[(node.node_id, attr_name)]
            reported = set()
            for item in value if isinstance(value, (list, tuple)) else [value]:
                text = _document_text(attr_name, item) if item is not None else ''
                if not text or text in reported or _matches(attr_name, item, text, entries):
                    continue
                reported.add(text)
                issues.append({
                    'severity': 'warning',
                    'category': labels[attr_name],
                    'path': self._path(node, nodes, locations),
                    'message': '"%s" is not in the GATITO library' % text,
                    'order': order[attr_name],
                })
        issues.sort(key=lambda issue: (issue.pop('order'), issue['message'], issue['path']))
        return issues

    @staticmethod
    def _path(node, nodes, locations):
        parent = nodes.get(node.parent_id)
        if node.node_id == XmlNodeEnum.STATION:
            return _station_path(parent, node)
        if node.node_id == XmlNodeEnum.CHANNEL:
            channel = SimpleNamespace(
                code=node.code, location_code=locations.get(node.id),
                start_date=node.start_date, end_date=node.end_date)
            return _channel_path(nodes.get(parent.parent_id) if parent else None, parent, channel)
        return node.code or '?'
