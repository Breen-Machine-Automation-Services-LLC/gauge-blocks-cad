"""Author native LibreDWG drawings and score them through independent readers."""
from pathlib import Path
import sys
import json
import tempfile
import re
import time
import hashlib
import copy
from collections import Counter

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
if __name__ == '__main__':
    import argparse
    from generators.authoring_common import VERSIONS as _CLI_VERSIONS
    _parser = argparse.ArgumentParser(description=__doc__)
    _parser.add_argument('--intent')
    _parser.add_argument('--with-autocad', action='store_true')
    _parser.add_argument('--force', action='store_true')
    _parser.add_argument('--reclassify-hangs', action='store_true')
    _parser.add_argument('--version', choices=_CLI_VERSIONS)
    _cli_args = _parser.parse_args()

import ezdxf
from checker.scoring import (native_input, empty_plan, file_current, current, load_rows,
                             annotate, record_score, stamp_refusal)
from checker.core import compare, encoding_intent, digest
from checker import json_io
from programs.adapters import LibreDwg, Oda, BricsCad, AutoCad, VERSIONS
from programs import privacy
from programs.settings import SETTINGS
from programs.outcomes import is_hang, reader_no_answer
from programs.folder_lock import native_run, folder_lock
from programs.libredwg_launch import Launcher
from regenerate import sidecar, publish, write_json
from generators.autolisp import TOPICS
from generators.libredwg import builder
from generators.authoring_libredwg import (installation, ASSET_DIR, WriterFailure, run_step,
                                         self_read, build_documents, drawing_route,
                                         author_group, copy_drawing, publish_drawing, write_recipe,
                                         stage_assets, author_groups, HANG)


class HarnessStop(RuntimeError):
    """A harness failure already annotated with its repository-relative target."""


def reclassify_hangs(root):
    """Move missing reader answers out of retained refusal evidence."""
    root = Path(root)
    changed, untried, migrated = [], {}, {}
    pending = []
    for path in sorted((root / 'native/libredwg').glob('*.provenance.json')):
        meta = json.loads(path.read_text())
        refusals = meta.get('independent_readers_refused', [])
        hangs = [entry for entry in refusals if is_hang(entry.get('message', '')) or
                 entry.get('message', '').startswith("CalledProcessError: Command '['virsh'")]
        for entry in hangs:
            if (entry['reader'].startswith('autocad') and
                    entry.get('message', '').startswith("CalledProcessError: Command '['virsh'")):
                attempts = list(meta.get('autocad_attempts', []))
                if 'refused' in attempts:
                    attempts[attempts.index('refused')] = 'no answer'
                if 'refused' in attempts:
                    name = path.relative_to(root).as_posix().removesuffix('.provenance.json')
                    raise RuntimeError(f'{name}: remaining AutoCAD refusal needs a re-run with AutoCAD')
                meta['autocad_attempts'] = attempts
        if hangs:
            not_tried = meta.setdefault('independent_readers_not_tried', [])
            for entry in hangs:
                if entry['reader'] not in not_tried:
                    not_tried.append(entry['reader'])
            remaining = [entry for entry in refusals if entry not in hangs]
            if remaining:
                meta['independent_readers_refused'] = remaining
            else:
                meta.pop('independent_readers_refused', None)
            pending.append((path, meta))
        name = path.relative_to(root).as_posix().removesuffix('.provenance.json')
        untried[name] = meta.get('independent_readers_not_tried', [])
        migrated[name] = [entry['reader'] for entry in hangs]
    result = root / 'results/native_libredwg_checks.json'
    if untried and result.exists():
        rows = json.loads(result.read_text())
        kept = [row for row in rows if not (row.get('status') == 'refused' and any(
            row.get(key) in (untried if is_hang(row) else migrated).get(row.get('file'), [])
            for key in ('reader', 'converter')))]
        if kept != rows:
            pending.append((result, kept))
    # Validate the entire migration before publishing any changed file.
    for path, data in pending:
        json_io.write_json(path, data, indent=2)
        changed.append(path.relative_to(root).as_posix())
    return changed


def observe(doc):
    return dict(Counter(f'{e.dxftype()} on {e.dxf.get("layer", "?")}' for e in doc.modelspace()))


def topics(root, intent_id=None):
    result = {}
    for topic, iid in TOPICS.items():
        path = root / 'intent' / (iid + '.json')
        if (intent_id is None or iid == intent_id) and path.is_file() and any(
                (root / 'generators/libredwg' / (topic + ext)).is_file() for ext in ('.py', '.json')):
            if json.loads(path.read_text()).get('status') != 'wanted':
                result[topic] = iid
    return result


def _outputs(root, topic):
    return [root / 'native/libredwg' / f'{topic}_{v}_{enc}.{fmt}' for v in VERSIONS
            for fmt, enc in [('dxf', 'ASCII'), ('dxf', 'binary'), ('dwg', 'binary')]
            if v != 'R12' or (fmt, enc) == ('dxf', 'ASCII')]


def inputs(root, iid, topic):
    sources = builder.recipe_files(topic, root)
    return native_input(root, iid, 'libredwg', Path(__file__), sources)[0]


def autocad_read_attempts():
    limit = SETTINGS.get('autocad_read_attempts', 2)
    if type(limit) is not int or limit < 1:
        raise ValueError('autocad_read_attempts must be an integer of at least 1')
    return limit


def plan(intent_id=None, force=False, root=None, with_autocad=False):
    limit = autocad_read_attempts() if with_autocad else None
    root = R if root is None else Path(root)
    build = LibreDwg.build
    result = root / 'results/native_libredwg_checks.json'
    previous = load_rows(result)
    work = empty_plan()
    for topic, iid in topics(root, intent_id).items():
        try:
            inp = inputs(root, iid, topic)
        except Exception as exc:
            raise HarnessStop(f'native/libredwg/{topic}: {reader_error(exc)}') from exc
        states = []
        for dest in _outputs(root, topic):
            rel = dest.relative_to(root).as_posix()
            rows = [r for r in previous if r.get('file') == rel]
            sc = dest.with_suffix(dest.suffix + '.provenance.json')
            meta = json.loads(sc.read_text()) if sc.exists() else {}
            reader_refusal = bool(rows) and dest.exists() and any(r.get('converter') or r.get('reader', '').startswith('ezdxf ') for r in rows)
            refused = not reader_refusal and bool(rows) and all(r['status'] == 'refused' for r in rows) and current(rows, root, iid, inp, build)
            stale = any(is_hang(r) for r in rows) or (not refused and (
                not dest.exists() or not sc.exists() or meta.get('build') != build or
                meta.get('made_by', {}).get('input_digest') != inp))
            scored = current(rows, root, iid, inp, build) if reader_refusal else file_current(rows, root, iid, result, rel)
            if dest.suffix == '.dwg' and any(
                    reader.split()[0] in ({'bricscad', 'autocad'} if with_autocad else {'bricscad'})
                    for reader in meta.get('independent_readers_not_tried', [])):
                scored = refused = False
            if with_autocad and dest.suffix == '.dwg' and meta.get('independent_readers_refused') and not meta.get('scored_through'):
                attempted = {entry['reader'].split()[0] for entry in meta['independent_readers_refused']}
                if ('autocad' not in attempted or meta.get('independent_readers_not_tried') or
                        len(meta.get('autocad_attempts', [])) < limit):
                    scored = refused = False
            if (with_autocad and dest.suffix == '.dwg' and
                    (meta.get('scored_through') or '').split()[:1] == ['autocad'] and
                    'autocad_attempts' not in meta):
                scored = refused = False
            states.append((rel, stale, refused or scored))
        rebuild = force or any(s[1] for s in states)
        for rel, _, scored in states:
            work['resave' if rebuild else 'carried' if scored else 'rescore'].append(rel)
    return work


def summary(root, rows, topic_count):
    authored = {row['file'] for row in rows if (root / row['file']).is_file()}
    refused = set()
    retried = opens_on_retry = 0
    for name in authored:
        path = root / (name + '.provenance.json')
        if path.exists():
            meta = json.loads(path.read_text())
            attempts = meta.get('autocad_attempts', [])
            retried += len(attempts) > 1
            opens_on_retry += len(attempts) > 1 and attempts[-1] == 'opened'
            if meta.get('independent_readers_refused') and meta.get('independent_readers_not_tried') == [] and not meta.get('scored_through'):
                refused.add(name)
    return {'cells authored': len(authored),
            'cells refused by every independent reader': len(refused),
            'capability gaps': len({(row['file'], row['field']) for row in rows if row.get('gap')}),
            'unwritable formats': topic_count,
            'AutoCAD files retried': retried,
            'AutoCAD opens on a retry': opens_on_retry}


def in_scope(row, gap):
    path = Path(row['file'])
    version, encoding = path.stem.rsplit('_', 2)[-2:]
    fmt = 'DWG' if path.suffix == '.dwg' else 'DXF ' + encoding
    return version in gap.get('versions', VERSIONS) and fmt in gap.get('formats', ['DWG', 'DXF ASCII', 'DXF binary'])


def mark_gaps(rows, gaps):
    for row in rows:
        row.pop('gap', None)
        for gap in gaps:
            if row['status'] in ('differs', 'absent') and row['field'] == gap['feature'] and in_scope(row, gap):
                row['gap'] = gap['reason']
    return rows


def refusal(iid, detail, reader=None):
    return [dict(intent_id=iid, field='open', reader=reader or 'libredwg ' + LibreDwg.build,
                 status='refused', expected=None, actual=None, tolerance=0, detail=scrub_detail(detail))]


def scrub_detail(value):
    return privacy.scrub_detail(value)


def reader_error(exc):
    return scrub_detail(f'{type(exc).__name__}: {exc}')


def score_file(source, dest, intent, inp, oda, rebuild, force, scratch, self_doc=None, validation_error=None, with_autocad=False):
    limit = autocad_read_attempts() if with_autocad else None
    version, encoding = dest.stem.rsplit('_', 2)[-2:]
    dwg = dest.suffix == '.dwg'
    privacy.assert_clean(source)
    not_tried = []
    attempts = None
    opened = False
    self_read_only = False
    scoring_converter = 'oda ' + oda.build if dwg else None
    if validation_error is not None:
        doc = reader_error(RuntimeError(validation_error))
    elif dwg:
        try:
            doc = oda.read_dwg_many([source])[source]
        except Exception as exc:
            doc = reader_no_answer('ODA', exc)
            if doc is None:
                raise
    else:
        try:
            doc = ezdxf.readfile(source)
        except Exception as exc:
            doc = reader_error(exc)
    if isinstance(doc, str):
        checks = refusal(intent['intent_id'], doc, 'ezdxf ' + ezdxf.__version__)
        if dwg:
            checks[0]['converter'] = 'oda ' + oda.build
        refusals = [dict(reader='oda ' + oda.build, message=scrub_detail(doc))] if dwg else []
        if dwg and is_hang(doc):
            not_tried.append('oda ' + oda.build)
            checks, refusals = [], []
        if dwg:
            brics = BricsCad()
            try:
                other = brics.read_dwg_many([source])[source]
            except Exception as exc:
                other = reader_no_answer('BricsCAD', exc)
                if other is None:
                    raise
            if isinstance(other, str):
                reader = 'bricscad ' + brics.build
                if is_hang(other):
                    not_tried.append(reader)
                else:
                    refusals.append(dict(reader=reader, message=scrub_detail(other)))
                    second = refusal(intent['intent_id'], other, 'ezdxf ' + ezdxf.__version__)
                    second[0]['converter'] = reader
                    checks.extend(second)
            else:
                doc = other
                scoring_converter = 'bricscad ' + brics.build
                checks = compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, VERSIONS[version])
                for row in checks:
                    row['converter'] = 'bricscad ' + brics.build
                refusals = []
        if dwg and isinstance(doc, str):
            auto = AutoCad()
            reader = 'autocad ' + auto.build
            if with_autocad:
                attempts = []
                first_refusal = None
                target = scratch / (dest.stem + '.autocad.dxf')
                for _ in range(limit):
                    try:
                        error = auto.save_many([(source, target, 'DXF', '2018', 'ASCII')])[target]
                    except Exception as exc:
                        error = reader_no_answer('AutoCAD', exc)
                        if error is None:
                            raise
                    if error:
                        other = error
                    else:
                        try:
                            other = ezdxf.readfile(target)
                        except Exception as exc:
                            other = reader_error(exc)
                    if isinstance(other, str):
                        if is_hang(other):
                            attempts.append('no answer')
                        else:
                            attempts.append('refused')
                            if first_refusal is None:
                                first_refusal = other
                    else:
                        attempts.append('opened')
                        doc, scoring_converter, opened = other, reader, True
                        checks = compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, VERSIONS[version])
                        for row in checks:
                            row['converter'] = reader
                        break
                if not opened:
                    if first_refusal is None:
                        not_tried.append(reader)
                    else:
                        refusals.append(dict(reader=reader, message=scrub_detail(first_refusal)))
                        third = refusal(intent['intent_id'], first_refusal, 'ezdxf ' + ezdxf.__version__)
                        third[0]['converter'] = reader
                        checks.extend(third)
            else:
                not_tried.append(reader)
        if isinstance(doc, str):
            if not dwg:
                refusals = [dict(reader='ezdxf ' + ezdxf.__version__, message=scrub_detail(doc))]
            if self_doc is not None:
                doc = self_doc
                self_read_only = dwg
            else:
                meta = dict(program='libredwg', build=LibreDwg.build, intent_id=intent['intent_id'],
                            representation_id=intent.get('representation_id', 'default'), format='DWG' if dwg else 'DXF',
                            version=version, encoding=encoding, ezdxf_based=False,
                            content_digest=hashlib.sha256(source.read_bytes()).hexdigest(), digest_reader='sha256 file bytes',
                            independent_readers_refused=refusals, independent_readers_not_tried=not_tried,
                            made_by=dict(script='generators/run_libredwg.py', input_digest=inp))
                if attempts is not None:
                    meta['autocad_attempts'] = attempts
                topic = dest.stem.rsplit('_', 2)[0]
                recipe = 'generators/libredwg/' + topic
                meta['made_by'].update(recipe=recipe + ('.py' if (R / (recipe + '.py')).exists() else '.json'),
                                       recipe_digest=builder.recipe_digest(topic, R))
                dest.parent.mkdir(parents=True, exist_ok=True)
                if source != dest:
                    copy_drawing(source, dest)
                write_json(dest.with_suffix(dest.suffix + '.provenance.json'), meta)
                return checks, None
    else:
        refusals = []
    content = digest(doc)
    meta = sidecar(dest, doc, intent, LibreDwg(), version, encoding, inp)
    meta['content_digest'] = content
    checks = checks if self_read_only or refusals else compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, VERSIONS[version] if dwg else None)
    counts = observe(doc)
    if not dwg:
        audit = doc.audit()
        if audit.errors:
            raise WriterFailure('audit_error', 'ezdxf audit error in LibreDWG output: ' + audit.errors[0].message)
    if rebuild:
        topic = dest.stem.rsplit('_', 2)[0]
        route = drawing_route(version, encoding, dwg)
        meta['ezdxf_based'] = False
        meta['made_by'].update(script='generators/run_libredwg.py', route=route,
                               recipe='generators/libredwg/' + topic + ('.py' if (scratch.parents[2] / 'generators/libredwg' / (topic + '.py')).exists() else '.json'),
                               recipe_digest=builder.recipe_digest(topic, scratch.parents[2]))
        if dwg:
            if attempts is not None:
                meta['autocad_attempts'] = attempts
            meta['digest_reader'] = 'libredwg ' + LibreDwg.build + ' (self-read)' if self_read_only else scoring_converter
            if refusals:
                meta['independent_readers_refused'] = refusals
            meta['independent_readers_not_tried'] = not_tried
            if opened:
                meta['scored_through'] = scoring_converter
                meta['digest_reader'] = scoring_converter
        dest.parent.mkdir(parents=True, exist_ok=True)
        publish_drawing(source, dest, meta, doc, publish)
    if not rebuild:
        sc = dest.with_suffix(dest.suffix + '.provenance.json')
        previous = json.loads(sc.read_text())
        previous['content_digest'] = content
        if dwg:
            previous['digest_reader'] = ('libredwg ' + LibreDwg.build + ' (self-read)' if self_read_only else scoring_converter)
        if refusals:
            previous['independent_readers_refused'] = refusals
        else:
            previous.pop('independent_readers_refused', None)
        if dwg:
            previous.pop('autocad_attempts', None)
            if attempts is not None:
                previous['autocad_attempts'] = attempts
            previous['independent_readers_not_tried'] = not_tried
            previous.pop('scored_through', None)
            if opened:
                previous['scored_through'] = scoring_converter
                previous['digest_reader'] = scoring_converter
        write_json(sc, previous)
    for row in checks:
        row.setdefault('converter', scoring_converter)
    if not dwg and encoding == 'binary':
        target = scratch / dest.name
        status = oda.save_many([(dest, target, 'DXF', version, 'ASCII')])[target]
        try:
            second_doc = ezdxf.readfile(target) if not status else None
        except Exception as exc:
            status = reader_error(exc)
        second = (refusal(intent['intent_id'], status, 'ezdxf ' + ezdxf.__version__) if status else
                  compare(second_doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, None))
        for row in second:
            row['converter'] = 'oda ' + oda.build + ' (binary DXF to ASCII DXF)'
        checks.extend(second)
    return checks, counts


def main(intent_id=None, force=False, root=None, launcher=None, clock=None, version=None, with_autocad=False):
    if with_autocad:
        autocad_read_attempts()
    return _main(intent_id, force, root, launcher, clock, version, with_autocad)


@native_run('libredwg')
def _main(intent_id=None, force=False, root=None, launcher=None, clock=None, version=None, with_autocad=False):
    root = R if root is None else Path(root)
    reclassify_hangs(root)
    selected_version = version
    selected = topics(root, intent_id)
    documents = build_documents(root, selected)
    prefix, build = installation()
    launcher = launcher or Launcher()
    clock = clock or time.monotonic
    result = root / 'results/native_libredwg_checks.json'
    obs_path = root / 'results/native_libredwg_observations.json'
    saved = json.loads(obs_path.read_text()) if obs_path.exists() else dict(
        schema_version=1, modelspace_entities_by_file={}, generator_steps={}, gaps={}, unexplained=[], libredwg_selfread={})
    gap_path = root / 'native/libredwg/gaps.json'
    gaps = json.loads(gap_path.read_text()) if gap_path.exists() else {}
    previous_rows = load_rows(result)
    previous_observations = copy.deepcopy(saved)
    finished = set()
    changed = set()
    # Retire the former unwritable-cell refusals when a topic is refreshed.
    for topic in selected:
        obsolete = root / 'native/libredwg' / (topic + '_R12_binary.dxf')
        changed.add(obsolete.relative_to(root).as_posix())
    rows = [r for r in previous_rows if r.get('file') not in changed]
    (root / 'results').mkdir(parents=True, exist_ok=True)
    oda = Oda(scratch_root=root / 'results')
    active = root / 'native/libredwg'
    snapshot = {}
    try:
        work = plan(intent_id, force, root, with_autocad=True) if with_autocad else plan(intent_id, force, root)
        if selected_version is not None:
            for key in work:
                work[key] = [name for name in work[key] if Path(name).stem.rsplit('_', 2)[-2] == selected_version]
        changed.update(work['resave'] + work['rescore'])
        rows = [r for r in previous_rows if r.get('file') not in changed]
        for topic, iid in selected.items():
            active = root / 'native/libredwg' / topic
            saved['gaps'][topic] = gaps.get(topic, [])
            intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
            inp = inputs(root, iid, topic)
            destinations = _outputs(root, topic)
            if not any(p.relative_to(root).as_posix() in changed for p in destinations):
                continue
            started = clock()
            steps = saved['generator_steps'][topic] = []
            failures, produced, reader_errors, self_docs = {}, {}, {}, {}
            with tempfile.TemporaryDirectory(prefix='libredwg-native-', dir=root / 'results') as tmp:
                session = Path(tmp)
                scratch = session / 'read'
                scratch.mkdir()
                stage_assets(root, topic, ASSET_DIR)
                rebuild = any(p.relative_to(root).as_posix() in work['resave'] for p in destinations)
                if rebuild:
                    # R12 shares its R2000 source, including the drawing retry.
                    for version, group in author_groups(destinations):
                        active = group[0]
                        if clock() - started >= SETTINGS.get('libredwg_topic_timeout_seconds', 600):
                            for dest in group:
                                failures[dest.name] = HANG
                            continue
                        for attempt in (1, 2):
                            for dest in group:
                                failures.pop(dest.name, None)
                                reader_errors.pop(dest.name, None)
                            staging = session / (version + '-' + str(attempt))
                            staging.mkdir()
                            recipe = write_recipe(staging, topic, version, documents[topic, version])
                            try:
                                dwg, outputs = author_group(launcher, prefix, staging, topic, version,
                                                         recipe, group, attempt,
                                                         steps, reader_errors, failures, run_step)
                                produced.update(outputs)
                                # The self-reader supplies a digest when independent readers refuse.
                                reading = self_read(launcher, prefix, dwg, staging)
                                saved['libredwg_selfread'].pop(dwg.name, None)
                                if reading is not None:
                                    sd, errors = reading
                                    self_docs[dwg.name] = sd
                                    saved['libredwg_selfread'][dwg.name] = dict(errors=errors, entities=len(sd.modelspace()))
                                break
                            except WriterFailure as exc:
                                if exc.outcome == 'tool_hang' and attempt == 1:
                                    continue
                                for dest in group:
                                    failures[dest.name] = exc.detail
                                break
                for dest in destinations:
                    rel = dest.relative_to(root).as_posix()
                    if rel not in changed:
                        continue
                    active = dest
                    sc = dest.with_suffix(dest.suffix + '.provenance.json')
                    snapshot = {p: p.read_bytes() if p.exists() else None for p in (dest, sc)}
                    source = produced.get(dest.name, dest)
                    writer_refusal = dest.name in failures
                    if not rebuild and dest.suffix == '.dwg':
                        staging = session / ('selfread-' + dest.stem)
                        staging.mkdir()
                        staged = staging / dest.name
                        copy_drawing(source, staged)
                        reading = self_read(launcher, prefix, staged, staging)
                        saved['libredwg_selfread'].pop(dest.name, None)
                        if reading is not None:
                            sd, errors = reading
                            self_docs[dest.name] = sd
                            saved['libredwg_selfread'][dest.name] = dict(errors=errors, entities=len(sd.modelspace()))
                    try:
                        if writer_refusal:
                            checks, counts = refusal(iid, failures[dest.name]), None
                        else:
                            checks, counts = score_file(source, dest, intent, inp, oda, rebuild, force, scratch, self_docs.get(dest.name), reader_errors.get(dest.name), with_autocad=with_autocad)
                    except privacy.PrivacyError:
                        checks, counts, writer_refusal = refusal(iid, 'Privacy scan rejected this output'), None, True
                    except WriterFailure as exc:
                        checks, counts, writer_refusal = refusal(iid, exc.detail), None, True
                    if writer_refusal:
                        dest.unlink(missing_ok=True)
                        dest.with_suffix(dest.suffix + '.provenance.json').unlink(missing_ok=True)
                        saved['libredwg_selfread'].pop(dest.name, None)
                    if counts is None:
                        saved['modelspace_entities_by_file'].pop(dest.name, None)
                    else:
                        saved['modelspace_entities_by_file'][dest.name] = counts
                    for row in checks:
                        row['detail'] = scrub_detail(row.get('detail', ''))
                        row.update(file=rel, self_read=False)
                        row.setdefault('converter', None)
                        stamp_refusal([row], inp, build)
                        annotate([row], root, iid, 'libredwg', row['converter'].split()[0] if row['converter'] else 'ezdxf')
                    record_score(checks, root, iid, result, rel)
                    rows.extend(checks)
                    finished.add(rel)
                    snapshot = {}
    except (Exception, KeyboardInterrupt) as exc:
        for path, content in snapshot.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(content)
        unfinished = changed - finished
        rows.extend(r for r in previous_rows if r.get('file') in unfinished)
        for key in ('modelspace_entities_by_file', 'libredwg_selfread'):
            for name in unfinished:
                filename = Path(name).name
                saved[key].pop(filename, None)
                if filename in previous_observations.get(key, {}):
                    saved[key][filename] = previous_observations[key][filename]
        write_json(result, rows)
        write_json(obs_path, saved)
        if isinstance(exc, KeyboardInterrupt):
            raise
        if isinstance(exc, HarnessStop):
            raise
        raise RuntimeError(f'{active.relative_to(root).as_posix()}: {reader_error(exc)}') from exc
    for topic in selected:
        obsolete = root / 'native/libredwg' / (topic + '_R12_binary.dxf')
        obsolete.unlink(missing_ok=True)
        obsolete.with_suffix('.dxf.provenance.json').unlink(missing_ok=True)
    for topic, entries in gaps.items():
        subset = [r for r in rows if Path(r['file']).name.rsplit('_', 2)[0] == topic]
        mark_gaps(subset, entries)
        for entry in entries:
            if not any(r.get('gap') == entry['reason'] for r in subset):
                print('Warning: declared gap no longer occurs: ' + entry['feature'])
    # Clear removed declarations as well as reapplying the current ones.
    for topic in {Path(r['file']).name.rsplit('_', 2)[0] for r in rows} - gaps.keys():
        mark_gaps([r for r in rows if Path(r['file']).name.rsplit('_', 2)[0] == topic], [])
    saved['unexplained'] = sorted(r['file']+'|'+r['field'] for r in rows if r['status'] in ('differs', 'absent') and not r.get('gap'))
    print('LibreDWG: ' + ', '.join(f'{label}: {count}' for label, count in summary(root, rows, len({r['intent_id'] for r in rows})).items()))
    print(f"LibreDWG: {len(saved['unexplained'])} unexplained rows")
    write_json(result, rows)
    write_json(obs_path, saved)


if __name__ == '__main__':
    if _cli_args.reclassify_hangs:
        with folder_lock(R / 'native/libredwg'):
            reclassify_hangs(R)
        raise SystemExit(0)
    main(_cli_args.intent, _cli_args.force, version=_cli_args.version, with_autocad=_cli_args.with_autocad)
