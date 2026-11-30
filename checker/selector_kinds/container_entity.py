"""Resolve placement through real ownership without expanding INSERTs."""
def extract(doc, selector):
    from . import SelectedMissing
    from checker.core import CheckerLimit, name_key
    attr = selector['attr']
    if attr not in {'placement', 'vertices'} or (attr == 'vertices' and selector['table'] != 'LEADER'):
        raise CheckerLimit('Unsupported container attribute: ' + attr)
    owners = {}
    layout_handles = set()
    for layout in doc.layouts:
        handle = layout.block_record_handle
        owners[handle] = ['model', 'Model'] if layout.name == 'Model' else ['paper', layout.name]
        layout_handles.add(handle)
    for block in doc.blocks:
        handle = block.block_record_handle
        if handle not in layout_handles:
            owners[handle] = ['block', block.name]
    matches = []
    for entity in doc.entitydb.values():
        if not entity.is_alive or name_key(entity.dxf.layer if entity.dxf.is_supported('layer') else '') != name_key(selector['name']):
            continue
        if 'parent' in selector:
            if entity.dxftype() != selector['parent']:
                continue
            children = entity.attribs if selector['table'] == 'ATTRIB' else entity.vertices if selector['table'] == 'VERTEX' else ([entity.seqend] if entity.attribs else [])
            for child in children:
                if child is not None and child.is_alive and child.dxftype() == selector['table']:
                    matches.append((child, entity.dxf.owner))
        elif entity.dxftype() == selector['table']:
            matches.append((entity, entity.dxf.owner))
    if not matches:
        raise SelectedMissing(selector['name'])
    if attr == 'vertices':
        if len(matches) != 1:
            raise CheckerLimit('Ambiguous LEADER selection')
        return [list(v) for v in matches[0][0].vertices]
    return sorted([owners[owner] if owner in owners else ['unowned', ''] for _, owner in matches],
                  key=lambda pair: (pair[0], name_key(pair[1])))

def semantic_equal(doc, field, actual):
    from checker.core import equal, name_key
    expected = field['value']
    if field['selector']['attr'] == 'vertices':
        return equal(actual, expected, field['tolerance'])
    normalize = lambda pairs: sorted((token, name_key(space)) for token, space in pairs)
    return normalize(actual) == normalize(expected)
