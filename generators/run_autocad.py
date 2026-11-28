"""Author, publish and score native AutoCAD LT drawings. Foreground only."""
from pathlib import Path
import sys
import json
import shutil
import tempfile
import re

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
import ezdxf
from checker.scoring import (native_input, empty_plan, file_current, current, load_rows,
                             annotate, record_score, stamp_refusal)
from checker.core import compare, encoding_intent
from programs.adapters import AutoCad, Oda, VERSIONS
from programs import privacy, autocad_batch
from generators.run_bricscad import observe
from regenerate import sidecar, publish, write_json

TOPICS = {'k_tables': 'future_k_tables', 'k_regions_solids': 'future_k_regions_solids'}
TOPICS.update({t: 'feature_' + t for t in (
    'a_text', 'b_geometry', 'c_layouts', 'd_dimensions', 'e_objects', 'f_extents',
    'g_blocks', 'h_attributes', 'i_dictionaries', 'j_raster', 'l_proxy', 'n_misc')})
TOPICS.update({t: 'background_' + t for t in ('blocks', 'layers', 'styles', 'plots', 'metadata', 'named')})


def inputs(root, iid, topic):
    folder = root / 'generators/autocad'
    return native_input(root, iid, 'autocad', Path(__file__),
                        (folder / 'common.lsp', folder / (topic + '.lsp')))[0]


def topics(root, intent_id=None):
    return {t: i for t, i in TOPICS.items() if (not intent_id or i == intent_id)
            and (root / 'generators/autocad' / (t + '.lsp')).is_file()
            and (root / 'intent' / (i + '.json')).is_file()}


def _outputs(root, topic):
    return sorted(root / 'native/autocad' / f'{topic}_{v}_{enc}.{fmt}'
                  for v in VERSIONS for fmt, enc in
                  [('dxf', 'ASCII'), ('dxf', 'binary'), ('dwg', 'binary')]
                  if fmt != 'dwg' or v != 'R12')


def plan(intent_id=None, force=False, root=None):
    root = R if root is None else Path(root)
    result = root / 'results/native_autocad_checks.json'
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
                'AutoCAD stalled while building this drawing',
                'AutoCAD stopped before finishing this drawing',
                'AutoCAD did not start this drawing') for r in rows)
            refused = not run_failure and bool(rows) and all(r['status'] == 'refused' for r in rows) and current(rows, root, iid, inp, AutoCad.build)
            stale = run_failure or (not refused and (not dest.exists() or meta.get('build') != AutoCad.build or meta.get('made_by', {}).get('input_digest') != inp))
            states.append((rel, stale, refused or file_current(rows, root, iid, result, rel)))
        rebuild = force or any(s[1] for s in states)
        for rel, _, scored in states:
            work['resave' if rebuild else 'carried' if scored else 'rescore'].append(rel)
    return work


def parse_build(path, work):
    lines = path.read_text(errors='replace').splitlines() if path.exists() else []
    gaps = []
    saves = {}
    for line in lines:
        parts = line.split('\t')
        if parts[0] == 'gap' and len(parts) >= 3:
            gaps.append(dict(feature=parts[1], reason='\t'.join(parts[2:])))
        if parts[0] == 'save' and len(parts) >= 3:
            saves[parts[1].replace('\\', '/').rsplit('/', 1)[-1]] = line
    def clean(line):
        return line.replace(autocad_batch.win(work / 'out'), '<out>').replace(str(work / 'out'), '<out>').replace(autocad_batch.win(work), '<out>').replace(str(work), '<out>')
    return [clean(line) for line in lines], gaps, {k: clean(v) for k, v in saves.items()}


def history_errors(out, names):
    """Map save failures to output names using AutoCAD's command history."""
    errors = {}
    for log in sorted(out.glob('*.log')):
        if log.name.endswith('.build.log'):
            continue
        data = log.read_bytes()
        encoding = 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else ('utf-16-le' if b'\x00' in data[:100] else 'utf-8')
        for line in data.decode(encoding, errors='replace').splitlines():
            normalized = line.replace('\\', '/')
            for name in names:
                path = autocad_batch.win(out / name).replace('\\', '/')
                if re.search(re.escape(path) + r'(?=\s|$)', normalized, re.IGNORECASE):
                    match = re.search(r'(?i)unable to save to drawing', line)
                    if match:
                        errors[name] = 'AutoCAD LT: ' + match.group(0)
    return errors


def mark_gaps(rows, gaps):
    for row in rows:
        row.pop('gap', None)
        for gap in gaps:
            if row['status'] != 'same' and (row['field'] == gap['feature'] or row['field'].startswith(gap['feature'] + '.')):
                row['gap'] = gap['reason']
    return rows


def refusal(iid, detail, reader=None):
    return [dict(intent_id=iid, field='open', reader=reader or AutoCad.name + ' ' + AutoCad.build,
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
        meta = sidecar(dest, doc, intent, AutoCad(), version, encoding, inp)
        meta['ezdxf_based'] = False
        meta['made_by']['script'] = 'generators/run_autocad.py'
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
    result = root / 'results/native_autocad_checks.json'
    observation_path = root / 'results/native_autocad_observations.json'
    saved = json.loads(observation_path.read_text()) if observation_path.exists() else {}
    observations = saved.setdefault('modelspace_entities_by_file', {})
    steps = saved.setdefault('generator_steps', {})
    gaps = saved.setdefault('gaps', {})
    saved['template'] = 'acadlt.dwt'
    changed = set(work_plan['resave'] + work_plan['rescore'])
    rows = [r for r in load_rows(result) if r['file'] not in changed]
    rebuild = [(t, i) for t, i in selected.items() if any(p.relative_to(root).as_posix() in work_plan['resave'] for p in _outputs(root, t))]
    if not changed:
        return
    if rebuild:
        autocad_batch.TRANSFER.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='native-') as tmp, tempfile.TemporaryDirectory(prefix='autocad-read-') as scratch:
        # AutoCAD keeps TRUSTEDPATHS in its profile, so authoring always uses one fixed folder: a new folder per run
        # would add a trusted path every run.
        work = autocad_batch.TRANSFER / 'native-authoring' if rebuild else Path(tmp)
        if rebuild:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir()
        (work / 'out').mkdir()
        failures = {}
        history = {}
        saves = {}
        if rebuild:
            for t in ['common'] + [t for t, _ in rebuild]:
                shutil.copyfile(root / 'generators/autocad' / (t + '.lsp'), work / (t + '.lsp'))
            shutil.copyfile(root / 'native/ezdxf/J_img.png', work / 'J_img.png')
            failures = autocad_batch.run_native(rebuild, work)
            history = history_errors(work / 'out', {p.name for topic, _ in rebuild for p in _outputs(root, topic)})
            for topic, _ in rebuild:
                steps[topic], gaps[topic], saves[topic] = parse_build(work / 'out' / (topic + '.build.log'), work)
        oda = Oda()
        for topic, iid in selected.items():
            intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
            inp = inputs(root, iid, topic)
            for dest in _outputs(root, topic):
                rel = dest.relative_to(root).as_posix()
                if rel not in changed:
                    continue
                building = rel in work_plan['resave']
                source = work / 'out' / dest.name if building else dest
                if not source.exists():
                    detail = (failures.get(topic) or history.get(dest.name) or
                              saves.get(topic, {}).get(dest.name, 'AutoCAD produced no output; no build-log save line'))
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
                    stamp_refusal([row], inp, AutoCad.build)
                    annotate([row], root, iid, 'autocad', 'oda' if row['converter'] else 'ezdxf')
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
