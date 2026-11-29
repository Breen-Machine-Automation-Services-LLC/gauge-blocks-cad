"""Check that published refused outputs have no retained artifacts."""
from collections import defaultdict


def refused_outputs(root, rows):
    by_file = defaultdict(list)
    for row in rows:
        by_file[row['file']].append(row)
    return [name for name, group in by_file.items()
            if name.startswith('cross/') and all(r.get('status') == 'refused' for r in group)
            and ((root / name).exists() or (root / (name + '.provenance.json')).exists())]
