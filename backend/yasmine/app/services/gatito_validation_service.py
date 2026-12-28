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

# Fields that GATITO is expected to describe, in report order. Only used to name the lists that are
# missing: what is checked comes from the imported values, so other fields need no entry here.
# Comments and sites are often specific to one station, so they come last.
EXPECTED_FIELDS = (
    (XmlNodeAttrEnum.VAULT, (XmlNodeEnum.STATION,)),
    (XmlNodeAttrEnum.GEOLOGY, (XmlNodeEnum.STATION,)),
    (XmlNodeAttrEnum.OPERATORS, (XmlNodeEnum.STATION,)),
    (XmlNodeAttrEnum.IDENTIFIERS, tuple(LEVELS)),
    (XmlNodeAttrEnum.EQUIPMENTS, (XmlNodeEnum.STATION, XmlNodeEnum.CHANNEL)),
    (XmlNodeAttrEnum.CALIBRATION_UNITS, (XmlNodeEnum.CHANNEL,)),
    (XmlNodeAttrEnum.CALIBRATION_UNITS_DESCRIPTION, (XmlNodeEnum.CHANNEL,)),
    (XmlNodeAttrEnum.COMMENTS, tuple(LEVELS)),
    (XmlNodeAttrEnum.SITE, (XmlNodeEnum.STATION,)),
)
LAST_FIELDS = (XmlNodeAttrEnum.COMMENTS, XmlNodeAttrEnum.SITE)

# Fields holding objects need a rule for what counts as a match. Any other field is compared as text.
EQUIPMENT_FIELDS = (
    XmlNodeAttrEnum.EQUIPMENTS, XmlNodeAttrEnum.SENSOR, XmlNodeAttrEnum.PRE_AMPLIFIER, XmlNodeAttrEnum.DATA_LOGGER)
EQUIPMENT_KEYS = ('type', 'manufacturer', 'model')


def _field(item, name):
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


def _text(value):
    return ' '.join(str(value).split()) if value is not None else ''


def _label(attr_name):
    if attr_name == XmlNodeAttrEnum.EQUIPMENTS:
        return 'Equipment'
    return attr_name.replace('_', ' ').capitalize()


def _order(attr_name):
    """Sort key: expected fields first, then any other field, then the station-specific ones."""
    names = [name for name, _ in EXPECTED_FIELDS]
    position = names.index(attr_name) if attr_name in names else len(names)
    return attr_name in LAST_FIELDS, position, attr_name


def _identifier(item):
    if isinstance(item, str):
        return _text(item)
    kind, value = _text(_field(item, 'type')), _text(_field(item, 'value'))
    return '%s:%s' % (kind, value) if kind and value else value


def _document_text(attr_name, item):
    """Return the text of one document value, or None when there is no rule to compare it."""
    if attr_name == XmlNodeAttrEnum.IDENTIFIERS:
        return _identifier(item)
    if attr_name == XmlNodeAttrEnum.OPERATORS:
        return _text(_field(item, 'agency'))
    if attr_name == XmlNodeAttrEnum.COMMENTS:
        return _text(_field(item, 'value'))
    if attr_name == XmlNodeAttrEnum.SITE:
        return _text(_field(item, 'name'))
    if attr_name in EQUIPMENT_FIELDS:
        return ' '.join(filter(None, (_text(_field(item, key)) for key in EQUIPMENT_KEYS)))
    return _text(item) if isinstance(item, (str, int, float)) else None


def _library_entry(attr_name, item):
    """Return the comparable form of one library value, or None when it is empty."""
    if attr_name in EQUIPMENT_FIELDS:
        # A key the library leaves blank accepts any value.
        entry = {key: _text(item.get(key)) for key in EQUIPMENT_KEYS if _text(item.get(key))}
        return entry or None
    key = {XmlNodeAttrEnum.OPERATORS: 'agency', XmlNodeAttrEnum.SITE: 'Name'}.get(attr_name, 'value')
    return _text(item.get(key)) or None


def _matches(attr_name, item, text, entries):
    if attr_name in EQUIPMENT_FIELDS:
        return any(all(_text(_field(item, key)) == value for key, value in entry.items()) for entry in entries)
    return text in entries


class GatitoValidationService(HandlerMixin):
    def validate(self, xml_id):
        if self.db.get(XmlModel, xml_id) is None:
            raise BusinessException('XML not found')

        library, not_comparable = self._load_library()
        loaded = bool(library or not_comparable)
        issues = self._find_issues(xml_id, library, not_comparable) if library else []
        checked = set(library) - not_comparable
        expected = {(node_id, attr_name) for attr_name, node_ids in EXPECTED_FIELDS for node_id in node_ids}
        return {
            'library_loaded': loaded,
            'checked': self._names(checked),
            'not_checked': self._names(expected - checked - not_comparable),
            'not_comparable': self._names(not_comparable),
            'issues': issues,
        }

    @staticmethod
    def _names(fields):
        ordered = sorted(fields, key=lambda field: (_order(field[1]), field[0]))
        return ['%s %s' % (LEVELS[node_id], _label(attr_name).lower()) for node_id, attr_name in ordered]

    def _load_library(self):
        """Read the imported values, which are stored with the level and the field they belong to.

        Return them by (level, field), and the fields whose values this version cannot compare.
        A missing or empty list appears in neither.
        """
        library, not_comparable = {}, set()
        rows = self.db.query(XmlNodeAttrValModel, XmlNodeAttrModel.name) \
            .join(XmlNodeAttrValModel.attr) \
            .filter(XmlNodeAttrValModel.node_inst_id.is_(None), XmlNodeAttrValModel.node_id.in_(LEVELS)) \
            .all()
        ruled = {XmlNodeAttrEnum.OPERATORS, XmlNodeAttrEnum.SITE, *EQUIPMENT_FIELDS}
        for row, attr_name in rows:
            item = row.value_obj
            if not item:
                continue
            if attr_name not in ruled and not (isinstance(item, dict) and 'value' in item):
                not_comparable.add((row.node_id, attr_name))
                continue
            entry = _library_entry(attr_name, item)
            if entry is not None:
                library.setdefault((row.node_id, attr_name), []).append(entry)
        return library, not_comparable

    def _find_issues(self, xml_id, library, not_comparable):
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

        issues = []
        for inst_id, attr_name, value in values:
            node = nodes[inst_id]
            entries = library[(node.node_id, attr_name)]
            reported = set()
            for item in value if isinstance(value, (list, tuple)) else [value]:
                text = _document_text(attr_name, item) if item is not None else ''
                if text is None:
                    not_comparable.add((node.node_id, attr_name))
                    continue
                if not text or text in reported or _matches(attr_name, item, text, entries):
                    continue
                reported.add(text)
                issues.append({
                    'severity': 'warning',
                    'category': _label(attr_name),
                    'path': self._path(node, nodes, locations),
                    'message': '"%s" is not in the GATITO library' % text,
                    'order': _order(attr_name),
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
