"""Generate README tables from measured rows without launching CAD programs."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {'libredwg': 'LibreDWG', 'bricscad': 'BricsCAD', 'cadcraft': 'CADCraft', 'oda': 'ODA File Converter', 'autocad': 'AutoCAD LT', 'ezdxf': 'ezdxf'}
GROUPS = [
    ('Sources written by ezdxf and ODA File Converter', [('bricscad', ['ezdxf', 'oda']), ('cadcraft', ['ezdxf']), ('oda', ['ezdxf']), ('autocad', ['ezdxf'])]),
    ('Sources written natively by BricsCAD', [(p, ['bricscad']) for p in ('cadcraft', 'oda', 'autocad')]),
    ('Sources written natively by AutoCAD LT', [(p, ['autocad']) for p in ('bricscad', 'cadcraft', 'oda')]),
    ('Sources written natively by CADCraft', [(p, ['cadcraft']) for p in ('oda', 'bricscad', 'autocad')]),
    ('Sources written natively by LibreDWG', [('oda', ['libredwg'])]),
]


def load(root, name):
    path = root / name
    return json.loads(path.read_text()) if path.exists() else []


def direct(row):
    return row['file'].endswith('.dxf') and not row.get('converter')


def key(row):
    return (Path(row['file']).name, row.get('field'))


def preservation(root, writers, resaver):
    fields = {}
    for p in (root / 'intent').glob('*.json'):
        intent = json.loads(p.read_text())
        for feature, ids in intent.get('feature_fields', {}).items():
            if feature.lower() != 'file identity':
                for field in ids:
                    fields[(intent['intent_id'], field)] = feature
    features, files = defaultdict(list), defaultdict(list)
    for writer in writers:
        baseline = {key(r) for r in load(root, f'results/native_{writer}_checks.json')
                    if direct(r) and r['status'] == 'same' and not r.get('gap')}
        for row in load(root, f'results/cross_{writer}__{resaver}_checks.json'):
            if not direct(row) or row.get('gap') or row['status'] == 'not_scored':
                continue
            if writer in ('bricscad', 'autocad', 'cadcraft', 'libredwg') and row.get('field') != 'open' and key(row) not in baseline:
                continue
            kept = row['status'] == 'same'
            files[row['file']].append(kept)
            feature = fields.get((row.get('intent_id'), row.get('field')))
            if feature:
                features[(row['intent_id'], feature)].append(kept)
    return sum(all(v) for v in features.values()), len(features), sum(all(v) for v in files.values()), len(files)


def tables(root=ROOT):
    root = Path(root)
    output = {}
    for title, rows in GROUPS:
        if 'CADCraft' in title and not (root / 'results/native_cadcraft_checks.json').exists():
            continue
        text = f'**{title}**\n\n| Re-saving program | Measured features kept in every file | Files keeping every measured field |\n| --- | ---: | ---: |\n'
        for program, writers in rows:
            kept, total, good, count = preservation(root, writers, program)
            text += f'| {NAMES[program]} | {kept} of {total} | {round(100 * good / count) if count else 0}% ({good} of {count}) |\n'
        output[title] = text.rstrip()
    text = '| Native author | Drawings authored | Matching field rows | Gap rows |\n| --- | ---: | ---: | ---: |\n'
    for writer in ('ezdxf', 'autocad', 'bricscad', 'cadcraft', 'libredwg'):
        rows = load(root, f'results/native_{writer}_checks.json') if writer != 'ezdxf' else load(root, 'results/checks.json') + load(root, 'results/features_checks.json')
        rows = [r for r in rows if r['file'].startswith(f'native/{writer}/')]
        # Attached gaps count once per measured row, not once per reason.
        gaps = load(root, f'native/{writer}/gaps.json')
        if gaps or writer == 'libredwg':
            declared = {item['feature'] for items in (gaps or {}).values() for item in items}
            assert all(r.get('field') in declared for r in rows if r.get('gap')), writer
        same = sum(r['status'] == 'same' and not r.get('gap') for r in rows)
        gap_count = sum(bool(r.get('gap')) for r in rows)
        text += f'| {NAMES[writer]} | {len({r["intent_id"] for r in rows})} | {same:,} | {gap_count:,} |\n'
    text += '\nNative ezdxf topics:\n\n| Topic | Files |\n| --- | ---: |\n'
    topics = {}
    for sidecar in sorted((root / 'native/ezdxf').glob('*.provenance.json')):
        topic = json.loads(sidecar.read_text())['intent_id']
        topics[topic] = topics.get(topic, 0) + 1
    for topic, count in sorted(topics.items()):
        text += f'| {topic} | {count} |\n'
    if (root / 'results/native_libredwg_checks.json').exists():
        from generators.run_libredwg import summary
        rows = load(root, 'results/native_libredwg_checks.json')
        topic_count = len({r['intent_id'] for r in rows})
        counts = summary(root, rows, topic_count)
        text += '\nLibreDWG cells and capabilities:\n\n| Measure | Count |\n| --- | ---: |\n'
        for label, count in counts.items():
            text += f'| {label.capitalize()} | {count:,} |\n'
    output['Native authors'] = text.rstrip()
    return output


def update(text, generated):
    titles = [title for title, _ in GROUPS[:-1]] + ['Native authors', GROUPS[-1][0]]
    markers = {title: index for index, title in enumerate(titles)}
    for title, table in generated.items():
        index = markers[title]
        start, end = f'<!-- readme-table:{index} -->', f'<!-- /readme-table:{index} -->'
        if start in text:
            left, rest = text.split(start, 1)
            _, right = rest.split(end, 1)
            text = left + start + '\n' + table + '\n' + end + right
        elif title == 'Native authors':
            begin = text.index('| Native author |')
            finish = text.index('\n\n', begin)
            text = text[:begin] + start + '\n' + table + '\n' + end + text[finish:]
        elif title in text:
            begin = text.index('**' + title + '**')
            finish = text.index('\n\n', text.index('| ---', begin))
            text = text[:begin] + start + '\n' + table + '\n' + end + text[finish:]
        else:
            anchor = 'A field in each native-source table'
            if anchor not in text:
                anchor = 'A field in either native-source table'
            begin = text.index(anchor)
            text = text[:begin] + start + '\n' + table + '\n' + end + '\n\n' + text[begin:]
    return text


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    generated = tables(args.root)
    if args.write:
        path = args.root / 'README.md'
        path.write_text(update(path.read_text(), generated))
    else:
        print('\n\n'.join(generated.values()))
