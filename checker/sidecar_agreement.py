"""Check published native provenance against its recorded reader answers."""
import json
from collections import defaultdict
from pathlib import Path


def check_sidecar_agreement(root, program):
    root = Path(root)
    result = root / 'results' / f'native_{program}_checks.json'
    scores_path = result.with_suffix('.scores.json')
    rows = json.loads(result.read_text()) if result.exists() else []
    scores = json.loads(scores_path.read_text()) if scores_path.exists() else {}
    by_file = defaultdict(list)
    for row in rows:
        by_file[row['file']].append(row)
    failures = []
    for path in sorted((root / 'native' / program).glob('*.provenance.json')):
        name = path.relative_to(root).as_posix().removesuffix('.provenance.json')
        meta = json.loads(path.read_text())
        checks = by_file[name]

        def fail(rule, message):
            failures.append(f'{name}: {rule}: {message}; run python generators/run_{program}.py --force')

        if not checks:
            if name not in scores:
                fail('S1', 'no result rows or empty-comparison record')
        if not name.endswith('.dwg'):
            continue
        reader = meta.get('digest_reader') or ''
        refused_entries = meta.get('independent_readers_refused')
        untried_entries = meta.get('independent_readers_not_tried')
        refused = {entry['reader'] for entry in refused_entries
                   if isinstance(entry, dict) and isinstance(entry.get('reader'), str)} if isinstance(refused_entries, list) else set()
        untried = {entry for entry in untried_entries if isinstance(entry, str)} if isinstance(untried_entries, list) else set()
        refused_rows = [row for row in checks if row.get('status') == 'refused']
        scored_rows = [row for row in checks if row.get('status') != 'refused']
        if not reader:
            fail('S9', 'DWG has no non-empty digest_reader')
        elif '(self-read)' in reader or reader == 'sha256 file bytes':
            if not refused:
                fail('S3a', 'all-readers-refused provenance has no refusing reader')
            if scored_rows or {row.get('converter') for row in refused_rows} != refused:
                fail('S3', 'all-readers-refused provenance disagrees with refused reader rows')
        else:
            if reader in refused:
                fail('S2a', 'independent digest reader is listed as refusing')
            if checks and (not scored_rows or refused_rows or
                           any(row.get('converter') != reader for row in scored_rows)):
                fail('S2', 'independent digest reader disagrees with result rows')
        if meta.get('scored_through') is not None and meta['scored_through'] != reader:
            fail('S4', 'scored_through differs from digest_reader')
        if 'autocad_attempts' in meta:
            attempts = meta['autocad_attempts']
            opened = 'opened' in attempts
            if ((opened != reader.startswith('autocad')) or
                    ((not opened and 'refused' in attempts) != any(r.startswith('autocad') for r in refused)) or
                    (all(a == 'no answer' for a in attempts) != any(r.startswith('autocad') for r in untried))):
                fail('S5', 'AutoCAD attempts disagree with reader outcome')
    return failures
