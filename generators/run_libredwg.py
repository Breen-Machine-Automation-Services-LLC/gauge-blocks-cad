"""Author native LibreDWG drawings and score them through independent readers."""
from pathlib import Path
import sys
import json
import shutil
import tempfile
import re
import time
import hashlib
from collections import Counter
from io import StringIO

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
if __name__ == '__main__':
    import argparse
    from generators.authoring_common import VERSIONS as _CLI_VERSIONS
    _parser = argparse.ArgumentParser(description=__doc__)
    _parser.add_argument('--intent')
    _parser.add_argument('--with-autocad', action='store_true')
    _parser.add_argument('--force', action='store_true')
    _parser.add_argument('--version', choices=_CLI_VERSIONS)
    _cli_args = _parser.parse_args()

import ezdxf
from checker.scoring import (native_input, empty_plan, file_current, current, load_rows,
                             annotate, record_score, stamp_refusal)
from checker.core import compare, encoding_intent, digest
from programs.adapters import LibreDwg, Oda, BricsCad, AutoCad, VERSIONS
from programs import privacy
from programs.settings import SETTINGS
from programs.outcomes import is_hang
from programs.folder_lock import native_run
from programs.libredwg_launch import Launcher
from regenerate import sidecar, publish, write_json
from generators.autolisp import TOPICS
from generators.libredwg import builder
from generators.authoring_libredwg import installation, environment, validate_container, ASSET_DIR

HANG = 'LibreDWG hung or did not reach the file'

class WriterFailure(Exception):
    def __init__(self, outcome, detail):
        self.outcome, self.detail = outcome, detail
        super().__init__(detail)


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


def plan(intent_id=None, force=False, root=None, with_autocad=False):
    root = R if root is None else Path(root)
    build = LibreDwg.build
    result = root / 'results/native_libredwg_checks.json'
    previous = load_rows(result)
    work = empty_plan()
    for topic, iid in topics(root, intent_id).items():
        inp = inputs(root, iid, topic)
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
            if with_autocad and dest.suffix == '.dwg' and meta.get('independent_readers_refused') and not meta.get('scored_through'):
                attempted = {entry['reader'].split()[0] for entry in meta['independent_readers_refused']}
                if 'autocad' not in attempted or meta.get('independent_readers_not_tried'):
                    scored = False
            states.append((rel, stale, refused or scored))
        rebuild = force or any(s[1] for s in states)
        for rel, _, scored in states:
            work['resave' if rebuild else 'carried' if scored else 'rescore'].append(rel)
    return work


def summary(root, rows, topic_count):
    authored = {row['file'] for row in rows if (root / row['file']).is_file()}
    refused = set()
    for name in authored:
        path = root / (name + '.provenance.json')
        if path.exists():
            meta = json.loads(path.read_text())
            if meta.get('independent_readers_refused') and meta.get('independent_readers_not_tried') == [] and not meta.get('scored_through'):
                refused.add(name)
    return {'cells authored': len(authored),
            'cells refused by every independent reader': len(refused),
            'capability gaps': len({(row['file'], row['field']) for row in rows if row.get('gap')}),
            'unwritable formats': topic_count}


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
    version, encoding = dest.stem.rsplit('_', 2)[-2:]
    dwg = dest.suffix == '.dwg'
    privacy.assert_clean(source)
    not_tried = []
    opened = False
    scoring_converter = 'oda ' + oda.build if dwg else None
    try:
        if validation_error is not None:
            raise RuntimeError(validation_error)
        doc = oda.read_dwg_many([source])[source] if dwg else ezdxf.readfile(source)
    except Exception as exc:
        doc = reader_error(exc)
    if isinstance(doc, str):
        checks = refusal(intent['intent_id'], doc, 'ezdxf ' + ezdxf.__version__)
        if dwg:
            checks[0]['converter'] = 'oda ' + oda.build
        refusals = [dict(reader='oda ' + oda.build, message=scrub_detail(doc))] if dwg else []
        if dwg:
            brics = BricsCad()
            try:
                other = brics.read_dwg_many([source])[source]
            except Exception as exc:
                other = reader_error(exc)
            if isinstance(other, str):
                reader = 'bricscad ' + brics.build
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
                target = scratch / (dest.stem + '.autocad.dxf')
                try:
                    error = auto.save_many([(source, target, 'DXF', '2018', 'ASCII')])[target]
                    other = error if error else ezdxf.readfile(target)
                except Exception as exc:
                    other = reader_error(exc)
                if isinstance(other, str):
                    refusals.append(dict(reader=reader, message=scrub_detail(other)))
                    third = refusal(intent['intent_id'], other, 'ezdxf ' + ezdxf.__version__)
                    third[0]['converter'] = reader
                    checks.extend(third)
                else:
                    doc, scoring_converter, opened = other, reader, True
                    checks = compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, VERSIONS[version])
                    for row in checks:
                        row['converter'] = reader
            else:
                not_tried.append(reader)
        if isinstance(doc, str):
            if not dwg:
                refusals = [dict(reader='ezdxf ' + ezdxf.__version__, message=scrub_detail(doc))]
            if self_doc is not None:
                doc = self_doc
            else:
                meta = dict(program='libredwg', build=LibreDwg.build, intent_id=intent['intent_id'],
                            representation_id=intent.get('representation_id', 'default'), format='DWG' if dwg else 'DXF',
                            version=version, encoding=encoding, ezdxf_based=False,
                            content_digest=hashlib.sha256(source.read_bytes()).hexdigest(), digest_reader='sha256 file bytes',
                            independent_readers_refused=refusals, independent_readers_not_tried=not_tried,
                            made_by=dict(script='generators/run_libredwg.py', input_digest=inp))
                topic = dest.stem.rsplit('_', 2)[0]
                recipe = 'generators/libredwg/' + topic
                meta['made_by'].update(recipe=recipe + ('.py' if (R / (recipe + '.py')).exists() else '.json'),
                                       recipe_digest=builder.recipe_digest(topic, R))
                dest.parent.mkdir(parents=True, exist_ok=True)
                if source != dest:
                    shutil.copyfile(source, dest)
                write_json(dest.with_suffix(dest.suffix + '.provenance.json'), meta)
                return checks, None
    else:
        refusals = []
    content = digest(doc)
    meta = sidecar(dest, doc, intent, LibreDwg(), version, encoding, inp)
    meta['content_digest'] = content
    checks = checks if refusals else compare(doc, encoding_intent(intent, encoding), 'ezdxf ' + ezdxf.__version__, VERSIONS[version] if dwg else None)
    counts = observe(doc)
    if not dwg:
        audit = doc.audit()
        if audit.errors:
            raise WriterFailure('audit_error', 'ezdxf audit error in LibreDWG output: ' + audit.errors[0].message)
    if rebuild:
        topic = dest.stem.rsplit('_', 2)[0]
        source_version = '2000' if version == 'R12' else version
        route = f'dwgwrite -I JSON --as r{source_version}'
        if not dwg:
            route += ' > dwg2dxf ' + ('-b ' if encoding == 'binary' else '') + '--as r' + ('12' if version == 'R12' else version)
        meta['ezdxf_based'] = False
        meta['made_by'].update(script='generators/run_libredwg.py', route=route,
                               recipe='generators/libredwg/' + topic + ('.py' if (scratch.parents[2] / 'generators/libredwg' / (topic + '.py')).exists() else '.json'),
                               recipe_digest=builder.recipe_digest(topic, scratch.parents[2]))
        if dwg:
            meta['digest_reader'] = 'libredwg ' + LibreDwg.build + ' (self-read)' if refusals else scoring_converter
            if refusals:
                meta['independent_readers_refused'] = refusals
            meta['independent_readers_not_tried'] = not_tried
            if opened:
                meta['scored_through'] = scoring_converter
                meta['digest_reader'] = scoring_converter
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.publish-', dir=dest.parent) as staging:
            staged = Path(staging) / source.name
            shutil.copyfile(source, staged)
            doc.filename = str(staged)
            # Force rebuilds the recipe; unchanged semantic content retains drawing bytes.
            publish(staged, dest, meta, force=False, doc=doc)
    if not rebuild:
        sc = dest.with_suffix(dest.suffix + '.provenance.json')
        previous = json.loads(sc.read_text())
        previous['content_digest'] = content
        if dwg:
            previous['digest_reader'] = ('libredwg ' + LibreDwg.build + ' (self-read)' if refusals else scoring_converter)
        if refusals:
            previous['independent_readers_refused'] = refusals
        else:
            previous.pop('independent_readers_refused', None)
        if dwg:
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


def _messages(text, staging, prefix):
    counts = Counter()
    for line in text.splitlines():
        if line.startswith(prefix):
            line = re.sub(r'(?:/[^\s:]+)+', '<out>', line)
            counts[re.sub(r'\d+', '#', line)] += 1
    return dict(counts)


def self_read(launcher, prefix, drawing, staging):
    """Keep optional self-reader failures separate from independent measurements."""
    try:
        result = launcher.run([str(prefix / 'bin/dwgread'), '-O', 'DXF', str(drawing)], staging,
                              environment(prefix, staging), SETTINGS.get('libredwg_timeout_seconds', 120))
        errors = sum(line.startswith('ERROR') for line in (result.stdout + '\n' + result.stderr).splitlines())
        if result.timed_out or result.returncode or errors:
            return None
        return ezdxf.read(StringIO(result.stdout)), errors
    except Exception:
        return None


def run_step(launcher, prefix, staging, tool, args, version, binary, attempt, steps, reader_errors=None):
    result = launcher.run([str(prefix / 'bin' / tool), *map(str, args)], staging,
                          environment(prefix, staging), SETTINGS.get('libredwg_timeout_seconds', 120))
    text = result.stdout + '\n' + result.stderr
    errors = [s for s in text.splitlines() if s.startswith('ERROR')]
    outcome = 'tool_hang' if result.timed_out else 'tool_failed' if result.returncode or errors else 'ok'
    step = dict(tool=tool, version=version, binary=binary, returncode=result.returncode,
                attempt=attempt, warnings=_messages(text, staging, 'Warning'),
                errors=_messages(text, staging, 'ERROR'), outcome=outcome)
    steps.append(step)
    if outcome == 'tool_hang':
        raise WriterFailure(outcome, HANG)
    if outcome == 'tool_failed':
        detail = (errors or [result.stderr.strip() or result.stdout.strip() or f'exit {result.returncode}'])[0]
        raise WriterFailure(outcome, 'LibreDWG could not write this drawing: ' + detail.replace(str(staging), '<out>'))
    output = Path(args[args.index('-o') + 1])
    if not output.is_file() or not output.stat().st_size:
        step['outcome'] = 'no_output'
        raise WriterFailure('no_output', 'LibreDWG produced no output')
    try:
        privacy.assert_clean(output)
    except privacy.PrivacyError:
        step['outcome'] = 'privacy'
        raise WriterFailure('privacy', 'Privacy scan rejected this output')
    try:
        error = validate_container(output, version, 'binary' if binary else 'ASCII')
        if error is not None and reader_errors is not None:
            reader_errors[output.name] = reader_error(error)
    except ValueError as exc:
        step['outcome'] = 'wrong_container'
        raise WriterFailure('wrong_container', str(exc)) from exc
    return output


@native_run('libredwg')
def main(intent_id=None, force=False, root=None, launcher=None, clock=None, version=None, with_autocad=False):
    root = R if root is None else Path(root)
    selected_version = version
    selected = topics(root, intent_id)
    # Build every graph before any authoring or result mutation.
    documents = {}
    for topic, iid in selected.items():
        intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
        for version in VERSIONS:
            doc = builder.build_topic(topic, intent, version, root)
            builder.check_document(doc)
            if doc['FILEHEADER']['version'] != VERSIONS[version]:
                raise builder.RecipeError('recipe_error: wrong requested version')
            documents[topic, version] = doc
    prefix, build = installation()
    work = plan(intent_id, force, root, with_autocad=True) if with_autocad else plan(intent_id, force, root)
    if selected_version is not None:
        for key in work:
            work[key] = [name for name in work[key] if Path(name).stem.rsplit('_', 2)[-2] == selected_version]
    launcher = launcher or Launcher()
    clock = clock or time.monotonic
    result = root / 'results/native_libredwg_checks.json'
    obs_path = root / 'results/native_libredwg_observations.json'
    saved = json.loads(obs_path.read_text()) if obs_path.exists() else dict(
        schema_version=1, modelspace_entities_by_file={}, generator_steps={}, gaps={}, unexplained=[], libredwg_selfread={})
    gap_path = root / 'native/libredwg/gaps.json'
    gaps = json.loads(gap_path.read_text()) if gap_path.exists() else {}
    changed = set(work['resave'] + work['rescore'])
    # Retire the former unwritable-cell refusals when a topic is refreshed.
    for topic in selected:
        obsolete = root / 'native/libredwg' / (topic + '_R12_binary.dxf')
        changed.add(obsolete.relative_to(root).as_posix())
        obsolete.unlink(missing_ok=True)
        obsolete.with_suffix('.dxf.provenance.json').unlink(missing_ok=True)
    rows = [r for r in load_rows(result) if r.get('file') not in changed]
    (root / 'results').mkdir(parents=True, exist_ok=True)
    oda = Oda(scratch_root=root / 'results')
    for topic, iid in selected.items():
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
            if topic == 'j_raster':
                from generators.authoring_bricscad import stage_raster
                stage_raster(root, ASSET_DIR)
            rebuild = any(p.relative_to(root).as_posix() in work['resave'] for p in destinations)
            if rebuild:
                # R12 shares its R2000 source, including the drawing retry.
                for version in (v for v in VERSIONS if v != 'R12'):
                    group = [p for p in destinations if p.stem.rsplit('_', 2)[-2] == version or
                             version == '2000' and '_R12_' in p.name]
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
                        recipe = staging / f'{topic}_{version}.json'
                        write_json(recipe, documents[topic, version])
                        try:
                            dwg = staging / f'{topic}_{version}_binary.dwg'
                            run_step(launcher, prefix, staging, 'dwgwrite', ['-y', '-I', 'JSON', '--as', 'r'+version, '-o', dwg, recipe], version, True, attempt, steps)
                            outputs = {dwg.name: dwg}
                            for dest in group:
                                if dest.suffix == '.dwg':
                                    continue
                                v, enc = dest.stem.rsplit('_', 2)[-2:]
                                args = ['-y', '--as', 'r'+('12' if v == 'R12' else v)]
                                if enc == 'binary':
                                    args.append('-b')
                                args += ['-o', staging / dest.name, dwg]
                                try:
                                    outputs[dest.name] = run_step(launcher, prefix, staging, 'dwg2dxf', args, v, enc == 'binary', attempt, steps, reader_errors)
                                except Exception as error:
                                    exc = error if isinstance(error, WriterFailure) else WriterFailure('unclassified', 'LibreDWG run failed: unclassified: ' + scrub_detail(error))
                                    if exc.outcome == 'tool_hang':
                                        raise
                                    failures[dest.name] = exc.detail
                            produced.update(outputs)
                            # The self-reader supplies a digest when independent readers refuse.
                            reading = self_read(launcher, prefix, dwg, staging)
                            saved['libredwg_selfread'].pop(dwg.name, None)
                            if reading is not None:
                                sd, errors = reading
                                self_docs[dwg.name] = sd
                                saved['libredwg_selfread'][dwg.name] = dict(errors=errors, entities=len(sd.modelspace()))
                            break
                        except Exception as error:
                            exc = error if isinstance(error, WriterFailure) else WriterFailure('unclassified', 'LibreDWG run failed: unclassified: ' + scrub_detail(error))
                            if exc.outcome == 'tool_hang' and attempt == 1:
                                continue
                            for dest in group:
                                failures[dest.name] = exc.detail
                            break
            for dest in destinations:
                rel = dest.relative_to(root).as_posix()
                if rel not in changed:
                    continue
                source = produced.get(dest.name, dest)
                writer_refusal = dest.name in failures
                if not rebuild and dest.suffix == '.dwg':
                    staging = session / ('selfread-' + dest.stem)
                    staging.mkdir()
                    staged = staging / dest.name
                    shutil.copyfile(source, staged)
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
                except Exception as exc:
                    checks, counts, writer_refusal = refusal(iid, 'LibreDWG run failed: unclassified: ' + str(exc).replace(str(session), '<out>')), None, True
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
    main(_cli_args.intent, _cli_args.force, version=_cli_args.version, with_autocad=_cli_args.with_autocad)
