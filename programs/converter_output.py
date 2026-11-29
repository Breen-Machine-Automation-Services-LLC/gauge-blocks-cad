"""Canonicalize converter-created set ordering without changing direct DXF reads."""


def normalize(doc):
    """Sort only the recomposition record's data handles in their existing slots."""
    record = doc.rootdict.get('ACDB_RECOMPOSE_DATA')
    if record is None or record.dxftype() != 'XRECORD':
        return doc
    handles = [tag for tag in record.tags if tag.code == 330]
    if len(handles) < 2:
        return doc
    ordered = iter(sorted(handles, key=lambda tag: int(tag.value, 16)))
    record.tags[:] = [next(ordered) if tag.code == 330 else tag for tag in record.tags]
    return doc
