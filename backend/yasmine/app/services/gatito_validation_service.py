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
from yasmine.app.services.gatito_library import GATITO_FILES, equipment_properties
from yasmine.app.utils.facade import HandlerMixin
from yasmine.app.utils.stationxml_strict_validation import _channel_path, _station_path

LEVELS = {
    XmlNodeEnum.NETWORK: 'Network',
    XmlNodeEnum.STATION: 'Station',
    XmlNodeEnum.CHANNEL: 'Channel',
}


def _field(item, name):
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


def _text(value):
    return ' '.join(str(value).split()) if value is not None else ''


def _label(attr_name):
    if attr_name == XmlNodeAttrEnum.EQUIPMENTS:
        return 'Equipment'
    return attr_name.replace('_', ' ').capitalize()


def _order(attr_name):
    """Sort key: fields in GATITO_FILES order, then any other field."""
    names = [gatito_file.field for gatito_file in GATITO_FILES]
    position = names.index(attr_name) if attr_name in names else len(names)
    return position, attr_name


def _identifier(item):
    if isinstance(item, str):
        return _text(item)
    kind, value = _text(_field(item, 'type')), _text(_field(item, 'value'))
    return '%s:%s' % (kind, value) if kind and value else value


def _compared_properties(attr_name):
    """Map the document properties of a field that holds objects to their imported names."""
    if attr_name == XmlNodeAttrEnum.EQUIPMENTS:
        return {name: name for name in equipment_properties()}
    return {
        XmlNodeAttrEnum.OPERATORS: {'agency': 'agency'},
        XmlNodeAttrEnum.SITE: {'name': 'Name'},
        XmlNodeAttrEnum.COMMENTS: {'value': 'value'},
    }.get(attr_name)


def _document_values(attr_name, item):
    """Return the compared texts of one document value by imported name, or None without a rule for it."""
    if attr_name == XmlNodeAttrEnum.IDENTIFIERS:
        return {'value': _identifier(item)}
    properties = _compared_properties(attr_name)
    if properties:
        return {imported: _text(_field(item, name)) for name, imported in properties.items()}
    return {'value': _text(item)} if isinstance(item, (str, int, float)) else None


def _library_values(attr_name, item):
    """Return the compared texts of one imported value, or None without a rule for it.

    Blank ones are left out: they accept anything.
    """
    names = (_compared_properties(attr_name) or {'value': 'value'}).values()
    if not isinstance(item, dict) or not any(name in item for name in names):
        return None
    return {name: _text(item.get(name)) for name in names if _text(item.get(name))}


class GatitoValidationService(HandlerMixin):
    def validate(self, xml_id):
        if self.db.get(XmlModel, xml_id) is None:
            raise BusinessException('XML not found')

        library, not_comparable = self._load_library()
        loaded = bool(library or not_comparable)
        issues = []
        if library:
            issues, not_compared = self._find_issues(xml_id, library)
            not_comparable |= not_compared
        checked = set(library) - not_comparable
        expected = {(node_id, gatito_file.field) for gatito_file in GATITO_FILES for node_id in gatito_file.levels}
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
        for row, attr_name in rows:
            field = (row.node_id, attr_name)
            entry = _library_values(attr_name, row.value_obj)
            if entry is None:
                not_comparable.add(field)
            elif entry:
                library.setdefault(field, []).append(entry)
        return library, not_comparable

    def _find_issues(self, xml_id, library):
        """Return the values missing from the library, and the fields that could not be compared."""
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

        issues, not_comparable = [], set()
        # Documents repeat the same few values, so each one is looked up in the library once.
        known = {}
        for inst_id, attr_name, value in values:
            node = nodes[inst_id]
            field = (node.node_id, attr_name)
            reported = set()
            for item in value if isinstance(value, (list, tuple)) else [value]:
                if item is None:
                    continue
                compared = _document_values(attr_name, item)
                if compared is None:
                    not_comparable.add(field)
                    continue
                text = ', '.join(filter(None, compared.values()))
                if not text or text in reported:
                    continue
                key = (field, tuple(compared.values()))
                if key not in known:
                    known[key] = any(entry.items() <= compared.items() for entry in library[field])
                if known[key]:
                    continue
                reported.add(text)
                issues.append((_order(attr_name), {
                    'severity': 'warning',
                    'category': _label(attr_name),
                    'path': self._path(node, nodes, locations),
                    'message': '"%s" is not in the GATITO library' % text,
                }))
        issues.sort(key=lambda entry: (entry[0], entry[1]['message'], entry[1]['path']))
        return [issue for _, issue in issues], not_comparable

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
