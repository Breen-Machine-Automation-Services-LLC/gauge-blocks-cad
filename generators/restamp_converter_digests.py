"""Restamp converter ordering digests after byte and permutation proof.

Run explicitly with --ref v0.4.0; --dry-run performs every gate without writes.
This command launches the converters and belongs in the dispatcher's CAD run.
"""
import argparse
import copy
import itertools
import json
from pathlib import Path
import subprocess
import sys

from ezdxf.lldxf.const import DXFError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checker.json_io import dumps as published_dumps
from checker.core import digest
from programs.converter_output import normalize


def ordering_matches(doc, old):
    """Prove the old digest by varying only the set's handle slots."""
    record = doc.rootdict.get('ACDB_RECOMPOSE_DATA')
    if record is None or record.dxftype() != 'XRECORD':
        return False
    tags = list(record.tags)
    handles = [tag for tag in tags if tag.code == 330]
    if len(handles) < 2:
        return False
    try:
        for permutation in itertools.permutations(handles):
            values = iter(permutation)
            record.tags[:] = [next(values) if tag.code == 330 else tag for tag in tags]
            if digest(doc) == old:
                return True
        return False
    finally:
        record.tags[:] = tags


def stripped(value):
    """Remove only the three authorized keys for the structural diff."""
    value = copy.deepcopy(value)
    if isinstance(value, list):
        for row in value:
            row.pop('attempt_input_digest', None)
    elif isinstance(value, dict):
        value.pop('content_digest', None)
        value.get('made_by', {}).pop('input_digest', None)
    return value


def tagged(root, ref, path):
    return subprocess.check_output(['git', 'show', f'{ref}:{path}'], cwd=root,
                                   stderr=subprocess.PIPE)


def restamp(root, ref, dry_run=False, readers=None, baseline=tagged):
    root = Path(root)
    if readers is None:
        from programs.adapters import Oda, BricsCad
        readers = {'oda': Oda(), 'bricscad': BricsCad()}
    sidecars = sorted(p for folder in ('native', 'cross')
                      for p in (root / folder).rglob('*.provenance.json'))
    originals = {p: json.loads(p.read_text()) for p in sidecars}
    pending = copy.deepcopy(originals)
    changes = {}
    refused = []
    for side, meta in originals.items():
        drawing = Path(str(side).removesuffix('.provenance.json'))
        if drawing.suffix.lower() != '.dwg':
            continue
        relative = drawing.relative_to(root).as_posix()
        try:
            recorded = baseline(root, ref, relative)
            if drawing.read_bytes() != recorded:
                raise ValueError('drawing bytes differ from named ref')
            name = meta.get('digest_reader', '').split(' ', 1)[0]
            if not name:
                name = 'bricscad' if meta['program'] == 'oda' else 'oda'
            if name not in readers:
                raise ValueError('unknown converter reader: ' + name)
            doc = readers[name].read_dwg_many([drawing])[drawing]
            if isinstance(doc, str):
                raise ValueError(doc)
            normalize(doc)
            new = digest(doc)
            old = meta['content_digest']
            if new == old:
                continue
            if not ordering_matches(doc, old):
                raise ValueError('old digest is not a handle-order permutation')
            if drawing.read_bytes() != recorded:
                raise ValueError('drawing bytes change during read')
            if old in changes and changes[old] != new:
                raise ValueError('old digest maps to conflicting normalized digests')
            changes[old] = new
            pending[side]['content_digest'] = new
            print(f'{"Would restamp" if dry_run else "Restamp"}: {relative}: {old} -> {new}')
        except (OSError, ValueError, KeyError, RuntimeError, DXFError, subprocess.CalledProcessError) as exc:
            refused.append(relative)
            print(f'Refused: {relative}: {exc}')

    pairs_path = root / 'programs/pairs.json'
    pairs = json.loads(pairs_path.read_text())
    for pair in pairs:
        folder = root / 'cross' / (pair['writer'] + '__' + pair['resaver'])
        for side in sidecars:
            if side.parent != folder:
                continue
            source = root / pair['sources'] / side.name
            if source not in pending:
                continue
            old = originals[source].get('content_digest')
            new = pending[source].get('content_digest')
            made = pending[side].get('made_by', {})
            if old != new and made.get('input_digest') == old:
                made['input_digest'] = new
    for path in sorted((root / 'results').glob('*.json')):
        value = json.loads(path.read_text())
        if not isinstance(value, list):
            continue
        after = copy.deepcopy(value)
        for row in after:
            if isinstance(row, dict) and row.get('status') == 'refused':
                old = row.get('attempt_input_digest')
                if old in changes:
                    row['attempt_input_digest'] = changes[old]
        originals[path] = value
        pending[path] = after
    writes = []
    for path, after in pending.items():
        before = originals[path]
        if before == after:
            continue
        if stripped(before) != stripped(after):
            raise AssertionError('Changes outside authorized digest keys: ' + str(path))
        text = published_dumps(after, path=path, indent=2) + '\n'
        if stripped(json.loads(text)) != stripped(before):
            raise AssertionError('Serialized JSON changes other fields')
        writes.append((path, text))
        print(f'{"Would rewrite" if dry_run else "Rewrite"}: {path.relative_to(root)}')
    if not dry_run:
        for path, text in writes:
            path.write_text(text)
            if stripped(json.loads(path.read_text())) != stripped(originals[path]):
                raise AssertionError('Rewritten JSON changes other fields')
    print(f'{len(writes)} JSON files; {len(refused)} refused drawings')
    return refused


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', required=True, help='Named byte baseline, normally v0.4.0')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    return bool(restamp(ROOT, args.ref, args.dry_run))


if __name__ == '__main__':
    sys.exit(main())
