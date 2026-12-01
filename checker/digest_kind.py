"""Classify the content digest recorded in a provenance sidecar."""


def digest_kind(meta, sidecar=None):
    reader = meta.get('digest_reader')
    if not reader:
        location = f' in {sidecar}' if sidecar is not None else ''
        raise ValueError(f'Missing or empty digest_reader{location}')
    if reader == 'sha256 file bytes':
        return 'raw bytes'
    if reader.startswith('libredwg ') and reader.endswith(' (self-read)'):
        return 'libredwg self-read'
    return 'reader'
