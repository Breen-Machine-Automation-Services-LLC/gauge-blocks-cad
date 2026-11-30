"""Validate LibreDWG gap scopes against current measurements and authored attempts."""
from pathlib import Path
import json
from generators.autolisp import TOPICS
from generators.authoring_common import VERSIONS

FORMATS = {'DWG', 'DXF ASCII', 'DXF binary'}


def _scope(row, entry):
    path = Path(row['file'])
    version, enc = path.stem.rsplit('_', 2)[-2:]
    fmt = 'DWG' if path.suffix == '.dwg' else 'DXF ' + enc
    return version in entry.get('versions', VERSIONS) and fmt in entry.get('formats', FORMATS)


def check_native_gaps(root):
    root = Path(root)
    path = root / 'native/libredwg/gaps.json'
    if not path.exists():
        return []
    failures = []
    try:
        gaps = json.loads(path.read_text())
        checks = root / 'results/native_libredwg_checks.json'
        rows = json.loads(checks.read_text()) if checks.exists() else []
        if not isinstance(gaps, dict):
            return [(path, 'malformed gap declaration')]
    except (OSError, ValueError) as exc:
        return [(path, str(exc))]
    for topic, entries in gaps.items():
        try:
            intent = json.loads((root / 'intent' / (TOPICS[topic] + '.json')).read_text())
            fields = {f['id'] for f in intent['expected']}
            if not isinstance(entries, list):
                raise ValueError('entries must be a list')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            failures.append((path, f'{topic}: {exc}'))
            continue
        for entry in entries:
            try:
                if not isinstance(entry, dict) or entry.get('feature') not in fields or not isinstance(entry.get('reason'), str) or not entry['reason'].strip():
                    raise ValueError('malformed shape or non-exact expected-field id')
                if not set(entry.get('versions', VERSIONS)) <= set(VERSIONS) or not set(entry.get('formats', FORMATS)) <= FORMATS:
                    raise ValueError('invalid version or format scope')
                feature = entry['feature']
                measured = [r for r in rows if Path(r['file']).name.rsplit('_', 2)[0] == topic and
                            r.get('field') == feature and r.get('status') in ('absent', 'differs') and _scope(r, entry)]
                if not measured:
                    failures.append((path, f'{topic}/{feature}: declared gap no longer occurs'))
                evidence = entry['evidence']
                if not isinstance(evidence, dict) or set(evidence) != {'attempts', 'rows'}:
                    raise ValueError('invalid evidence block')
                attempts = evidence['attempts']
                if not isinstance(attempts, list) or len(attempts) < 2 or len({(a['route'], a['recipe']) for a in attempts}) < 2:
                    raise ValueError('two distinct attempts required')
                for attempt in attempts:
                    if (attempt['route'] not in ('json-dwgwrite', 'dwgadd-command', 'json-variant') or
                        attempt['result'] not in ('absent', 'differs', 'refused') or
                        not isinstance(attempt['fields'], list) or feature not in attempt['fields'] or
                        not set(attempt['fields']) <= fields or not isinstance(attempt['output'], str) or not attempt['output']):
                        raise ValueError('invalid typed attempt')
                    output = Path(attempt['output'])
                    if output.is_absolute() or '..' in output.parts or not ((root / output).is_file() or any(row['file'] == output.as_posix() for row in measured)):
                        raise ValueError('attempt output is not repository evidence or a measured row')
                    recipe = Path(attempt['recipe'])
                    if recipe.is_absolute() or '..' in recipe.parts or recipe.parts[:2] != ('generators', 'libredwg') or not (root / recipe).is_file():
                        raise ValueError('attempt recipe does not exist')
                constructions = []
                for attempt in attempts:
                    source = (root / attempt['recipe']).read_text()
                    if 'shifted_handles' in source or attempt['recipe'].endswith('/variants.py'):
                        continue
                    try:
                        graph = json.loads(source)
                        def semantic(value):
                            if isinstance(value, dict):
                                return {k: semantic(v) for k, v in value.items() if 'handle' not in k.lower() and k != 'HANDSEED'}
                            if isinstance(value, list):
                                return [semantic(v) for v in value]
                            return value
                        source = json.dumps(semantic(graph), sort_keys=True)
                    except ValueError:
                        pass
                    constructions.append(source)
                if len(set(constructions)) < 2:
                    raise ValueError('two distinct feature constructions required')
                refs = evidence['rows']
                if not isinstance(refs, list) or not refs:
                    raise ValueError('missing measured rows')
                for ref in refs:
                    if ref.get('field') != feature or ref.get('status') not in ('differs', 'absent') or not any(
                            all(r.get(k) == ref.get(k) for k in ('file', 'field', 'status')) for r in measured):
                        raise ValueError('row reference is not a scoped measured failure')
                for ref in measured:
                    name = ref['file']
                    if not name.startswith('native/libredwg/') or '..' in Path(name).parts:
                        raise ValueError('row reference is outside native/libredwg')
                    if name.endswith('_binary.dwg') or name.endswith('_binary.dxf'):
                        witness = name.rsplit('_binary.', 1)[0] + '_ASCII.dxf'
                        ascii_rows = [r for r in rows if r['file'] == witness and r.get('field') == feature and not r.get('converter')]
                        wanted = {'same'} if entry.get('formats') == ['DXF binary'] else {'absent', 'differs'} if name.endswith('.dwg') else None
                        if wanted and (not ascii_rows or any(r['status'] not in wanted for r in ascii_rows)):
                            raise ValueError('same-version ASCII attribution witness fails')
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                failures.append((path, f'{topic}: invalid gap evidence: {exc}'))
    return failures
