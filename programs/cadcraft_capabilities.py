"""Compare CADCraft's live saveas advertisement with the writer declarations."""
import json
import re
from pathlib import Path


def validate_saveas(commands, versions=None, capabilities=None):
    from programs.adapters import CadCraft
    from programs.cadcraft_mcp import HarnessError
    versions = CadCraft.SAVEAS_VERSIONS if versions is None else versions
    if capabilities is None:
        capabilities = json.loads(Path(__file__).with_name('capabilities.json').read_text())['cadcraft']
    saveas = next((c for c in commands if c.get('id') == 'saveas'), {})
    params = saveas.get('params', '')
    match = re.search(r'\bversion\??:\s*([\w|]+)', params)
    advertised = set(match.group(1).split('|')) if match else set()
    binary = bool(re.search(r'\bbinary\??:\s*bool\b', params))
    expected = {(fmt, v, enc) for v in advertised for fmt, enc in
                [('DXF', 'ASCII'), ('DWG', 'binary')] + ([('DXF', 'binary')] if binary else [])}
    declared = {tuple(o) for o in capabilities['outputs']}
    errors = []
    if set(versions) != advertised or any(str(v) != k for k, v in versions.items()):
        errors.append(f'SAVEAS_VERSIONS={versions}; advertised versions={sorted(advertised)}')
    if set(capabilities['versions']) != advertised:
        errors.append(f'capabilities.json versions={capabilities["versions"]}; advertised={sorted(advertised)}')
    formats = {fmt: sorted({enc for f, _, enc in expected if f == fmt}) for fmt in ('DXF', 'DWG')}
    if {f: sorted(e) for f, e in capabilities['formats'].items()} != formats:
        errors.append(f'capabilities.json formats={capabilities["formats"]}; advertised binary={binary}')
    if declared != expected:
        errors.append(f'capabilities.json outputs missing={sorted(expected-declared)}, unadvertised={sorted(declared-expected)}; advertised binary={binary}')
    if errors:
        raise HarnessError('CADCraft saveas capability mismatch: ' + '; '.join(errors))
