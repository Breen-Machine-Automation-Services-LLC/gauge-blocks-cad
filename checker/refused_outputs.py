"""Check retained refusal evidence and reject artifacts left by refused writers."""
from collections import defaultdict
import json
from checker.digest_kind import digest_kind


def refused_outputs(root, rows):
    by_file = defaultdict(list)
    for row in rows:
        by_file[row['file']].append(row)
    invalid = set()
    for name, group in by_file.items():
        if (name.startswith('cross/') or (name.startswith('native/libredwg/') and
                all(r.get('reader', '').startswith('libredwg ') for r in group))):
            if all(r.get('status') == 'refused' for r in group) and (
                    (root / name).exists() or (root / (name + '.provenance.json')).exists()):
                invalid.add(name)
    # Only this result stream owns LibreDWG refusal evidence.
    own = root / 'results/native_libredwg_checks.json'
    own_rows = json.loads(own.read_text()) if own.exists() else rows
    if rows != own_rows:
        return sorted(invalid)
    for path in (root / 'native/libredwg').glob('*.provenance.json'):
        meta = json.loads(path.read_text())
        if 'independent_readers_refused' not in meta:
            continue
        name = path.relative_to(root).as_posix().removesuffix('.provenance.json')
        if meta.get('scored_through'):
            if not by_file[name] or any(row.get('converter') != meta['scored_through'] for row in by_file[name]):
                invalid.add(name)
            continue
        refusals = meta['independent_readers_refused']
        if isinstance(refusals, list):
            refusals = [entry for entry in refusals if isinstance(entry, dict)]
        group = by_file[name]
        valid = (isinstance(refusals, list) and bool(refusals) and
                 bool(meta.get('content_digest')) and
                 digest_kind(meta, path) in ('raw bytes', 'libredwg self-read') and (root / name).is_file() and
                 len(group) == len(refusals) and all(row.get('field') == 'open' and
                 row.get('status') == 'refused' and not row.get('gap') for row in group))
        valid = valid and all(any(
            row.get('field') == 'open' and row.get('status') == 'refused' and
            not row.get('gap') and refusal.get('reader') in (row.get('reader'), row.get('converter')) and
            refusal.get('message') == row.get('detail') for row in group) for refusal in refusals)
        if not valid:
            invalid.add(name)
    return sorted(invalid)
