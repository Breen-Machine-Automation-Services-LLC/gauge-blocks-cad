"""Author, publish and score native BricsCAD drawings. Foreground only."""
from pathlib import Path
import sys
import json
import shutil
import tempfile

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
import ezdxf
from checker.scoring import (native_input, empty_plan, file_current, current, load_rows,
                             annotate, record_score, stamp_refusal)
from checker.core import compare, encoding_intent
from programs.adapters import BricsCad, Oda, VERSIONS
from programs import privacy
from programs.bricscad_batch import run_script
from collections import Counter
from ezdxf.lldxf.tagwriter import TagCollector
from regenerate import sidecar, publish, write_json

from generators.autolisp import TOPICS

# The image is attached from this fixed folder so the drawings hold the same neutral path on every run (no login name, no random temp folder).
ASSET_DIR = Path('/dev/shm/gauge-blocks-cad')

def observe(doc):
    seen = Counter()
    for e in doc.modelspace():
        layer = next((t.value for t in TagCollector.dxftags(e) if t.code == 8), None)
        seen[f'{e.dxftype()} on {layer if layer is not None else e.dxf.get("layer", "?")}'] += 1
    return dict(seen)


def inputs(root, iid, topic):
    folder = root / 'generators/autolisp'
    return native_input(root, iid, 'bricscad', Path(__file__),
                        (folder / 'common.lsp', folder / 'bricscad.lsp', folder / (topic + '.lsp')))[0]


def topics(root, intent_id=None):
    return {t: i for t, i in TOPICS.items() if (not intent_id or i == intent_id)
            and (root / 'generators/autolisp' / (t + '.lsp')).is_file()
            and (root / 'intent' / (i + '.json')).is_file()}


def _outputs(root, topic):
    return sorted(root / 'native/bricscad' / f'{topic}_{v}_{enc}.{fmt}'
                  for v in VERSIONS for fmt, enc in
                  [('dxf', 'ASCII'), ('dxf', 'binary'), ('dwg', 'binary')]
                  if fmt != 'dwg' or v != 'R12')


def plan(intent_id=None, force=False, root=None):
    root = R if root is None else Path(root)
    result = root / 'results/native_bricscad_checks.json'
    previous = load_rows(result)
    work = empty_plan()
    for topic, iid in topics(root, intent_id).items():
        inp = inputs(root, iid, topic)
        states = []
        for dest in _outputs(root, topic):
            rel = dest.relative_to(root).as_posix()
            rows = [r for r in previous if r['file'] == rel]
            sc = dest.with_suffix(dest.suffix + '.provenance.json')
            meta = json.loads(sc.read_text()) if sc.exists() else {}
            run_failure = any(r['status'] == 'refused' and r.get('detail') in (
                'BricsCAD stalled while building this drawing',
                'BricsCAD stopped before finishing this drawing',
                'BricsCAD did not start this drawing') for r in rows)
            refused = not run_failure and bool(rows) and all(r['status'] == 'refused' for r in rows) and current(rows, root, iid, inp, BricsCad.build)
            stale = run_failure or (not refused and (not dest.exists() or meta.get('build') != BricsCad.build or meta.get('made_by', {}).get('input_digest') != inp))
            states.append((rel, stale, refused or file_current(rows, root, iid, result, rel, current)))
        rebuild = force or any(s[1] for s in states)
        for rel, _, scored in states:
            work['resave' if rebuild else 'carried' if scored else 'rescore'].append(rel)
    return work


def parse_build(path, work):
    lines = path.read_text(errors='replace').splitlines() if path.exists() else []
    lines = [line.replace(str(work / 'out'), '<out>').replace(str(work), '<out>') for line in lines]
    gaps, saves = [], {}
    for line in lines:
        parts = line.split('\t')
        if parts[0] == 'gap' and len(parts) >= 3:
            gaps.append(dict(feature=parts[1], reason='\t'.join(parts[2:])))
        if parts[0] == 'save' and len(parts) >= 3:
            saves[parts[1].replace('\\', '/').rsplit('/', 1)[-1]] = line
    return lines, gaps, saves


def native_script(topic, iid, work, root):
    from programs.autocad_batch import quote
    folder = root / 'generators/autolisp'
    return ('(setvar "FILEDIA" 0)\n(setvar "CMDECHO" 0)\n'
            '(setq *program* "bricscad")\n'
            f'(setq *out-dir* {quote(str(work / "out") + "/")})\n'
            f'(setq *asset-dir* {quote(str(ASSET_DIR) + "/")})\n'
            f'(setq *topic* {quote(topic)})\n(setq *intent* {quote(iid)})\n'
            + ''.join(f'(load {quote(folder / (name + ".lsp"))})\n'
                      for name in ('common', 'bricscad', topic))
            + '(mk-main)\n_.QUIT _Y\n')


def mark_gaps(rows, gaps):
    for row in rows:
        row.pop('gap', None)
        for gap in gaps:
            if row['status'] != 'same' and (row['field'] == gap['feature'] or row['field'].startswith(gap['feature'] + '.')):
                row['gap'] = gap['reason']
    return rows


def refusal(iid, detail, reader=None):
    return [dict(intent_id=iid, field='open', reader=reader or BricsCad.name + ' ' + BricsCad.build,
                 status='refused', expected=None, actual=None, tolerance=0, detail=detail)]


def score_file(source, dest, intent, inp, oda, rebuild, force, scratch):
    version, encoding = dest.stem.rsplit('_', 2)[-2:]
    dwg = dest.suffix == '.dwg'
    privacy.assert_clean(source)
    doc = oda.read_dwg_many([source])[source] if dwg else ezdxf.readfile(source)
    if isinstance(doc, str):
        checks = refusal(intent['intent_id'], doc, 'ezdxf ' + ezdxf.__version__)
        for row in checks:
            row['converter'] = 'oda ' + oda.build
        return checks, None
    if rebuild:
        meta = sidecar(dest, doc, intent, BricsCad(), version, encoding, inp)
        meta['ezdxf_based'] = False
        meta['made_by']['script'] = 'generators/run_bricscad.py'
        if dwg:
            meta['digest_reader'] = 'oda ' + oda.build
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.publish-', dir=dest.parent) as staging:
            staged = Path(staging) / source.name
            shutil.copyfile(source, staged)
            doc.filename = str(staged)
            publish(staged, dest, meta, force=force, doc=doc)
    checks = compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, VERSIONS[version] if dwg else None)
    for row in checks:
        row.update(converter='oda ' + oda.build if dwg else None)
    if not dwg and encoding == 'binary':
        target = scratch / dest.name
        status = oda.save_many([(dest, target, 'DXF', version, 'ASCII')])[target]
        second = (refusal(intent['intent_id'], status, 'ezdxf ' + ezdxf.__version__) if status else
                  compare(ezdxf.readfile(target), encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, None))
        for row in second:
            row.update(converter='oda ' + oda.build + ' (binary DXF to ASCII DXF)')
        checks.extend(second)
    return checks, observe(doc)


def main(intent_id=None, force=False, root=None):
    root = R if root is None else Path(root)
    selected = topics(root, intent_id)
    work_plan = plan(intent_id, force, root)
    result = root / 'results/native_bricscad_checks.json'
    observation_path = root / 'results/native_bricscad_observations.json'
    saved = json.loads(observation_path.read_text()) if observation_path.exists() else {}
    observations = saved.setdefault('modelspace_entities_by_file', {})
    steps = saved.setdefault('generator_steps', {})
    gaps = saved.setdefault('gaps', {})
    changed = set(work_plan['resave'] + work_plan['rescore'])
    rows = [r for r in load_rows(result) if r['file'] not in changed]
    rebuild = [(t, i) for t, i in selected.items() if any(p.relative_to(root).as_posix() in work_plan['resave'] for p in _outputs(root, t))]
    if not changed:
        return
    with tempfile.TemporaryDirectory(prefix='bricscad-native-') as tmp, tempfile.TemporaryDirectory(prefix='bricscad-read-') as scratch:
        work = Path(tmp)
        failures, saves = {}, {}
        topic_work = {}
        for topic, iid in rebuild:
            session = work / topic
            (session / 'out').mkdir(parents=True)
            ASSET_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / 'native/ezdxf/J_img.png', ASSET_DIR / 'J_img.png')
            rc = run_script(native_script(topic, iid, session, root), session / 'run', 'gen', 600)
            steps[topic], gaps[topic], saves[topic] = parse_build(session / 'out' / (topic + '.build.log'), session)
            topic_work[topic] = session
            if rc == 124:
                failures[topic] = 'BricsCAD stalled while building this drawing'
            elif rc != 0 or 'end' not in steps[topic]:
                failures[topic] = 'BricsCAD stopped before finishing this drawing'
        oda = Oda()
        for topic, iid in selected.items():
            intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
            inp = inputs(root, iid, topic)
            for dest in _outputs(root, topic):
                rel = dest.relative_to(root).as_posix()
                if rel not in changed:
                    continue
                building = rel in work_plan['resave']
                source = topic_work[topic] / 'out' / dest.name if building else dest
                if not source.exists():
                    detail = (failures.get(topic) or
                              saves.get(topic, {}).get(dest.name, 'BricsCAD produced no output; no build-log save line'))
                    checks, counts = refusal(iid, detail), None
                else:
                    try:
                        checks, counts = score_file(source, dest, intent, inp, oda, building, force, Path(scratch))
                    except privacy.PrivacyError:
                        checks, counts = refusal(iid, 'Privacy scan rejected this output'), None
                    except (ezdxf.DXFError, OSError) as exc:
                        checks, counts = refusal(iid, str(exc).replace(str(work), '<out>')), None
                if counts is None:
                    observations.pop(dest.name, None)
                else:
                    observations[dest.name] = counts
                mark_gaps(checks, gaps.get(topic, []))
                for row in checks:
                    row.update(file=rel, self_read=False)
                    row.setdefault('converter', None)
                    stamp_refusal([row], inp, BricsCad.build)
                    annotate([row], root, iid, 'bricscad', 'oda' if row['converter'] else 'ezdxf')
                record_score(checks, root, iid, result, rel)
                rows.extend(checks)
    write_json(result, rows)
    write_json(observation_path, saved)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intent')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    main(args.intent, args.force)
