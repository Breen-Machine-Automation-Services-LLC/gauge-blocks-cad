"""Inspect literal MTEXT content and explicit column definitions."""
import re
COLUMNS = {'column_type': 'column_type', 'column_count': 'count',
           'column_width': 'width', 'column_gutter_width': 'gutter_width'}

def extract(doc, selector):
    from . import SelectedMissing
    from checker.core import CheckerLimit, name_key
    attr = selector['attr']
    if attr not in {'text', 'commands'} | COLUMNS.keys():
        raise CheckerLimit('Unsupported MTEXT attribute: ' + attr)
    entities = [e for e in doc.entitydb.values() if e.is_alive and e.dxftype() == 'MTEXT'
                and name_key(e.dxf.layer) == name_key(selector['name'])]
    if not entities:
        raise SelectedMissing(selector['name'])
    if attr in COLUMNS:
        if len(entities) > 1:
            entities = [e for e in entities if e.has_columns]
            if not entities:
                raise SelectedMissing('MTEXT has no columns')
            if len(entities) != 1:
                raise CheckerLimit('Ambiguous MTEXT column selection')
        if not entities[0].has_columns:
            raise SelectedMissing('MTEXT has no columns')
        return getattr(entities[0].columns, COLUMNS[attr])
    if len(entities) != 1:
        raise CheckerLimit('Ambiguous MTEXT selection')
    text = entities[0].text
    return text if attr == 'text' else sorted({m.group(1) for m in re.finditer(r'\\([A-Za-z~{}\\])', text)})

def semantic_equal(doc, field, actual):
    from checker.core import equal
    if field['selector']['attr'] in {'column_width', 'column_gutter_width'}:
        return equal(actual, field['value'], field['tolerance'])
    return type(actual) is type(field['value']) and actual == field['value']
