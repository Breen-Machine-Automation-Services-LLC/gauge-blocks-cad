"""Author native CADCraft drawings; author-only never instantiates a converter."""
from pathlib import Path
import base64
import json
import re
import shutil
import sys
import tempfile

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
import ezdxf
from checker.core import compare, encoding_intent
from checker.scoring import (native_input, empty_plan, load_rows, file_current, current,
                             annotate, record_score)
from generators.autolisp import TOPICS
from generators.run_bricscad import mark_gaps, observe
from programs.adapters import CadCraft, Oda, VERSIONS
from programs.cadcraft_mcp import MCP, HarnessError
from programs import privacy
from regenerate import sidecar, publish, write_json


def inputs(root, iid, topic):
    return native_input(root, iid, 'cadcraft', Path(__file__), (
        root / 'generators/cadcraft' / (topic + '.json'),))[0]




def _outputs(root, topic):
    from generators.authoring_cadcraft import outputs
    return outputs(root, topic, CadCraft.SAVEAS_VERSIONS)


def plan(intent_id=None, force=False, root=None):
    root = R if root is None else Path(root)
    result = root / 'results/native_cadcraft_checks.json'
    previous = load_rows(result)
    work = empty_plan()
    for topic, iid in TOPICS.items():
        if intent_id and iid != intent_id:
            continue
        inp = inputs(root, iid, topic)
        states = []
        for dest in _outputs(root, topic):
            rel = dest.relative_to(root).as_posix()
            sc = dest.with_suffix(dest.suffix + '.provenance.json')
            meta = json.loads(sc.read_text()) if sc.exists() else {}
            stale = (not dest.exists() or meta.get('build') != CadCraft.build or
                     meta.get('made_by', {}).get('input_digest') != inp)
            rows = [r for r in previous if r['file'] == rel]
            states.append((rel, stale, file_current(rows, root, iid, result, rel, current)))
        rebuild = force or any(s[1] for s in states)
        for rel, _, scored in states:
            work['resave' if rebuild else 'carried' if scored else 'rescore'].append(rel)
    return work






from generators.authoring_cadcraft import missing_authoring
from generators import authoring_cadcraft


def author(topic, iid, root, work):
    return authoring_cadcraft.author(topic, iid, root, work, MCP, _outputs,
                                    CadCraft.binary, CadCraft.SAVEAS_VERSIONS)


def read_self(source, work):
    """Author-only DWG digests name CADCraft's own DXF export as their reading path."""
    m = MCP(CadCraft.binary, work)
    try:
        m.call('open', path=str(source))
        target = work / 'read.dxf'
        m.ex('saveas', path=str(target), version=2018, binary=False)
        privacy.assert_clean(target)
        return ezdxf.readfile(target)
    finally:
        m.close()


from programs.folder_lock import native_run

@native_run('cadcraft')
def main(intent_id=None, force=False, root=None, author_only=False):
    root = R if root is None else Path(root)
    work_plan = plan(intent_id, force, root)
    result = root / 'results/native_cadcraft_checks.json'
    observation_path = root / 'results/native_cadcraft_observations.json'
    gap_path = root / 'native/cadcraft/gaps.json'
    saved_gaps = json.loads(gap_path.read_text()) if gap_path.exists() else {}
    saved = json.loads(observation_path.read_text()) if observation_path.exists() else {}
    changed = set(work_plan['resave'] + ([] if author_only else work_plan['rescore']))
    rows = [r for r in load_rows(result) if r['file'] not in changed]
    oda = None if author_only else Oda()
    for topic, iid in TOPICS.items():
        if intent_id and iid != intent_id:
            continue
        destinations = _outputs(root, topic)
        if not any(p.relative_to(root).as_posix() in changed for p in destinations):
            continue
        print('Authoring ' + topic if any(p.relative_to(root).as_posix() in work_plan['resave'] for p in destinations) else 'Scoring ' + topic, flush=True)
        intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
        inp = inputs(root, iid, topic)
        with tempfile.TemporaryDirectory(prefix='cadcraft-native-') as tmp:
            work = Path(tmp)
            rebuilding = any(p.relative_to(root).as_posix() in work_plan['resave'] for p in destinations)
            if rebuilding:
                gaps, steps = author(topic, iid, root, work)
                saved_gaps[topic] = gaps
                # Keep neutral logs beside the natives without modifying published result files in author-only mode.
                neutral = json.dumps(steps).replace(str(work), '<out>')
                write_json(root / 'native/cadcraft' / (topic + '.commands.json'), json.loads(neutral))
            gaps = saved_gaps.get(topic, [])
            for dest in destinations:
                rel = dest.relative_to(root).as_posix()
                if rel not in changed:
                    continue
                source = work / dest.name if rebuilding else dest
                privacy.assert_clean(source)
                dwg = dest.suffix == '.dwg'
                if dwg and author_only:
                    read_work = work / (dest.stem + '-read')
                    read_work.mkdir()
                    doc = read_self(source, read_work)
                elif dwg:
                    doc = oda.read_dwg_many([source])[source]
                else:
                    doc = ezdxf.readfile(source)
                if isinstance(doc, str):
                    raise RuntimeError(doc)
                version, encoding = dest.stem.rsplit('_', 2)[-2:]
                # Digest the document before comparison or audit, including on a full-mode rescore.
                meta = sidecar(dest, doc, intent, CadCraft(), version, encoding, inp)
                meta['ezdxf_based'] = False
                meta['made_by']['script'] = 'generators/run_cadcraft.py'
                if dwg:
                    meta['digest_reader'] = ('cadcraft ' + CadCraft.build + ' (self-read DXF export)'
                                             if author_only else 'oda ' + oda.build)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if rebuilding:
                    with tempfile.TemporaryDirectory(prefix='.publish-', dir=dest.parent) as staging:
                        staged = Path(staging) / dest.name
                        shutil.copyfile(source, staged)
                        publish(staged, dest, meta, force=force, doc=doc)
                else:
                    write_json(dest.with_suffix(dest.suffix + '.provenance.json'), meta)
                print('  ' + rel, flush=True)
                if author_only:
                    continue
                checks = compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__,
                                 VERSIONS[version] if dwg else None)
                mark_gaps(checks, gaps)
                for row in checks:
                    row.update(file=rel, self_read=False, converter='oda ' + oda.build if dwg else None)
                annotate(checks, root, iid, 'cadcraft', 'oda' if dwg else 'ezdxf')
                record_score(checks, root, iid, result, rel)
                rows.extend(checks)
                saved.setdefault('modelspace_entities_by_file', {})[dest.name] = observe(doc)
            write_json(gap_path, saved_gaps)
    if not author_only:
        saved['gaps'] = saved_gaps
        write_json(result, rows)
        write_json(observation_path, saved)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intent')
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--author-only', action='store_true')
    args = parser.parse_args()
    main(args.intent, args.force, author_only=args.author_only)
