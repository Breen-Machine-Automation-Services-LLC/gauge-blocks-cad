"""Check published evidence, score currency, uniqueness and derived files."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
from contextlib import redirect_stdout
from io import StringIO
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checker.scoring import current, stamp
from programs.outcomes import is_hang
from checker.refused_outputs import refused_outputs
from checker.digest_kind import digest_kind
from checker.derived import DERIVED, rebuild
from programs.privacy import scan_local_paths

R = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--no-cad', action='store_true', help='Check native DWG provenance without launching a converter; skip DWG content digests')
args = parser.parse_args()
failures = []
skipped_dwg_digests = []


def fail(file, message, command):
    failures.append(f'{file}: {message}; run {command}')


def evidence(name, predicate, command):
    path = R / name
    try:
        data = json.loads(path.read_text())
        if not predicate(data):
            fail(name, 'invalid evidence', command)
        return data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fail(name, str(exc), command)
        return []


a = evidence('results/audits.json', lambda x: len(x) == 77 and all(r['errors'] == 0 for r in x), 'python regenerate.py')
r = evidence('results/checks.json', lambda x: all(row['status'] == 'same' for row in x if row['file'].startswith('native/')), 'python regenerate.py')
e = evidence('results/digest_evidence.json', lambda x: len(x) == 13 and all(row['equal'] and row['one_field_changes_digest'] for row in x), 'python checker/probe_digest.py')
for folder in ('native', 'cross'):
    for path in (R / folder).rglob('*'):
        if path.is_file() and path.suffix.lower() in ('.dxf', '.dwg') and scan_local_paths(path.read_bytes()):
            source = path.relative_to(R).parts[1]
            if folder == 'cross':
                command = f'python regenerate.py --pairs {source}'
            else:
                option = {'libredwg': ' --with-libredwg', 'autocad': ' --with-autocad', 'bricscad': ' --with-bricscad', 'cadcraft': ' --with-cadcraft'}.get(source, '')
                command = f'python regenerate.py{option}'
            fail(path.relative_to(R), 'local path in drawing', command)
try:
    if '\u2014' in (R / 'README.md').read_text():
        fail('README.md', 'contains an em dash', 'edit README.md')
except OSError as exc:
    fail('README.md', str(exc), 'restore README.md')



def check_native_sidecars(program, no_cad=False):
    """Verify native provenance and the content as read, before any audit."""
    import ezdxf
    from checker.core import digest
    from programs.adapters import Oda
    from generators import run_autocad, run_bricscad, run_cadcraft, run_libredwg
    runner, writer = {'libredwg': (run_libredwg, run_libredwg.LibreDwg), 'autocad': (run_autocad, run_autocad.AutoCad),
                      'bricscad': (run_bricscad, run_bricscad.BricsCad),
                      'cadcraft': (run_cadcraft, run_cadcraft.CadCraft)}[program]
    folder = R / 'native' / program
    for drawing in sorted(folder.glob('*')):
        if drawing.suffix not in ('.dxf', '.dwg'):
            continue
        command = f'python generators/run_{program}.py --force'
        try:
            meta = json.loads(drawing.with_suffix(drawing.suffix + '.provenance.json').read_text())
            assert meta['program'] == program, 'wrong native writer'
            assert meta['ezdxf_based'] is False, 'wrong native content origin'
            assert meta['made_by']['script'] == f'generators/run_{program}.py', 'wrong native generator'
            topic = drawing.stem.rsplit('_', 2)[0]
            assert runner.TOPICS.get(topic) == meta['intent_id'], 'wrong native topic or intent'
            assert isinstance(meta['build'], str) and meta['build'], 'missing writer build'
            if program != 'libredwg':
                assert meta['build'] == writer.build, 'stale writer build'
            assert meta['made_by']['input_digest'] == runner.inputs(R, meta['intent_id'], topic), 'stale native input'
            if program == 'libredwg':
                from generators.libredwg import builder
                source = R / 'generators/libredwg' / (topic + '.py')
                if not source.exists():
                    source = source.with_suffix('.json')
                assert source.is_file(), 'missing authored recipe'
                assert meta['made_by'].get('recipe') == source.relative_to(R).as_posix(), 'wrong authored recipe'
                assert meta['made_by'].get('recipe_digest') == builder.recipe_digest(topic, R), 'stale recipe digest'
            if program == 'libredwg' and drawing.suffix == '.dwg' and 'autocad_attempts' in meta:
                attempts = meta['autocad_attempts']
                scored_through = meta.get('scored_through')
                scored = isinstance(scored_through, str) and scored_through.startswith('autocad ')
                refused = any(isinstance(entry, dict) and isinstance(entry.get('reader'), str) and
                              entry['reader'].startswith('autocad ') for entry in meta.get('independent_readers_refused', []))
                untried = any(isinstance(reader, str) and reader.startswith('autocad ')
                              for reader in meta.get('independent_readers_not_tried', []))
                if (not isinstance(attempts, list) or
                        any(item not in ('opened', 'refused', 'no answer') for item in attempts) or
                        (scored and (not attempts or attempts[-1] != 'opened')) or
                        (refused and ('opened' in attempts or 'refused' not in attempts)) or
                        (untried and any(item != 'no answer' for item in attempts))):
                    fail(drawing.relative_to(R), 'autocad_attempts contradicts outcome',
                         'python regenerate.py --with-libredwg --with-autocad')
            if program == 'libredwg' and meta.get('independent_readers_refused') and not meta.get('scored_through'):
                from checker.refused_outputs import refused_outputs
                rows = json.loads((R / 'results/native_libredwg_checks.json').read_text())
                assert drawing.relative_to(R).as_posix() not in refused_outputs(R, rows), 'unmatched independent reader refusal'
                if digest_kind(meta, drawing.with_suffix(drawing.suffix + '.provenance.json')) == 'raw bytes':
                    import hashlib
                    assert hashlib.sha256(drawing.read_bytes()).hexdigest() == meta['content_digest'], 'native byte digest mismatch'
                    continue
            if no_cad and drawing.suffix == '.dwg':
                skipped_dwg_digests.append(drawing.relative_to(R).as_posix())
                continue
            if program == 'libredwg' and meta.get('independent_readers_refused') and not meta.get('scored_through'):
                from io import StringIO
                from programs.libredwg_launch import Launcher
                from generators.authoring_libredwg import installation, environment
                from programs.settings import SETTINGS
                from checker.refused_outputs import refused_outputs
                rows = json.loads((R / 'results/native_libredwg_checks.json').read_text())
                assert drawing.relative_to(R).as_posix() not in refused_outputs(R, rows), 'unmatched independent reader refusal'
                try:
                    prefix, _ = installation()
                except RuntimeError:
                    skipped_dwg_digests.append(drawing.relative_to(R).as_posix())
                    continue
                with TemporaryDirectory(prefix='libredwg-digest-', dir=R / 'results') as tmp:
                    staging = Path(tmp)
                    source = staging / drawing.name
                    shutil.copyfile(drawing, source)
                    result = Launcher().run([str(prefix / 'bin/dwgread'), '-O', 'DXF', str(source)], staging,
                                            environment(prefix, staging), SETTINGS.get('libredwg_timeout_seconds', 120))
                    assert not result.timed_out and result.returncode == 0, 'self-read failed'
                    assert not any(line.startswith('ERROR') for line in (result.stdout + '\n' + result.stderr).splitlines()), 'self-read error'
                    doc = ezdxf.read(StringIO(result.stdout))
            else:
                if drawing.suffix == '.dwg' and isinstance(meta.get('scored_through'), str) and meta['scored_through'].startswith('autocad '):
                    from programs.adapters import AutoCad
                    with TemporaryDirectory(prefix='autocad-digest-', dir=R / 'results') as tmp:
                        target = Path(tmp) / 'read.dxf'
                        error = AutoCad().save_many([(drawing, target, 'DXF', '2018', 'ASCII')])[target]
                        assert error is None, str(error)
                        doc = ezdxf.readfile(target)
                else:
                    doc = Oda().read_dwg_many([drawing])[drawing] if drawing.suffix == '.dwg' else ezdxf.readfile(drawing)
            assert not isinstance(doc, str), str(doc)
            assert digest(doc) == meta['content_digest'], 'native content digest mismatch'
        except (OSError, ValueError, KeyError, AssertionError, RuntimeError, ezdxf.DXFError) as exc:
            fail(drawing.relative_to(R), str(exc), command)


from checker.native_gaps import check_native_gaps
for drawing, message in check_native_gaps(R):
    fail(drawing.relative_to(R), message, 'python generators/run_libredwg.py')

from checker.native_audit import check_native_audits

for drawing, message in check_native_audits(R):
    fail(drawing.relative_to(R), message, 'review native writer output and audit declarations')


from checker.sidecar_agreement import check_sidecar_agreement

for native_program in ('autocad', 'bricscad', 'cadcraft', 'libredwg'):
    failures.extend(check_sidecar_agreement(R, native_program))
    check_native_sidecars(native_program, no_cad=args.no_cad)

# Resolve the same source digest and build that each planner uses for refusals.
refusal_inputs = None

def refusal_context():
    global refusal_inputs
    if refusal_inputs is None:
        from generators import run_cross, run_bricscad, run_autocad, run_cadcraft, run_libredwg
        from checker.scoring import native_input
        refusal_inputs = {}
        for pair in run_cross.PAIRS:
            build = run_cross.ADAPTERS[pair.split('__')[1]].build
            for _, dest, _, _, _, side in run_cross.jobs_for(pair, root=R):
                refusal_inputs[dest.relative_to(R).as_posix()] = (side['content_digest'], build)
        for topic, iid in run_bricscad.TOPICS.items():
            if (R / 'intent' / (iid + '.json')).exists():
                inp = run_bricscad.inputs(R, iid, topic)
                for dest in run_bricscad._outputs(R, topic):
                    refusal_inputs[dest.relative_to(R).as_posix()] = (inp, run_bricscad.BricsCad.build)
        for topic, iid in run_cadcraft.TOPICS.items():
            inp = run_cadcraft.inputs(R, iid, topic)
            for dest in run_cadcraft._outputs(R, topic):
                refusal_inputs[dest.relative_to(R).as_posix()] = (inp, run_cadcraft.CadCraft.build)
        for topic, iid in run_autocad.topics(R).items():
            inp = run_autocad.inputs(R, iid, topic)
            for dest in run_autocad._outputs(R, topic):
                refusal_inputs[dest.relative_to(R).as_posix()] = (inp, run_autocad.AutoCad.build)
        native_builds = {json.loads(p.read_text()).get('build') for p in (R / 'native/libredwg').glob('*.provenance.json')}
        native_builds.discard(None)
        refusal_build = next(iter(native_builds)) if len(native_builds) == 1 else run_libredwg.LibreDwg.build
        for topic, iid in run_libredwg.topics(R).items():
            inp = run_libredwg.inputs(R, iid, topic)
            for dest in run_libredwg._outputs(R, topic):
                sidecar = dest.with_suffix(dest.suffix + '.provenance.json')
                provenance = json.loads(sidecar.read_text()) if sidecar.exists() else {}
                refusal_inputs[dest.relative_to(R).as_posix()] = (inp, provenance.get('build', refusal_build))
    return refusal_inputs


owners = {}
duplicates = set()
stamps = {}
result_paths = set((R / 'results').glob('*checks.json')) | set((R / 'results').glob('cross_*_refused.json'))
for path in sorted(result_paths):
    try:
        rows = json.loads(path.read_text())
        if not isinstance(rows, list):
            continue
        for output in refused_outputs(R, rows):
            fail(output, "output exists for refused rows", "python generators/run_libredwg.py" if output.startswith('native/libredwg/') else "python generators/run_cross.py")
        count = 0
        from programs.privacy import scan_local_paths
        if scan_local_paths(json.dumps(rows).encode()):
            fail(path.relative_to(R), 'local path in results', 'scrub result details')
        for row in rows:
            if is_hang(row):
                if path.name == 'native_libredwg_checks.json':
                    command = 'python generators/run_libredwg.py'
                    if (row.get('converter') or '').startswith('autocad '):
                        command += ' --with-autocad'
                elif path.name.startswith('native_'):
                    program = path.name.removeprefix('native_').removesuffix('_checks.json')
                    command = f'python regenerate.py --with-{program}'
                elif path.name.startswith('cross_'):
                    pair = path.name.removeprefix('cross_').removesuffix('.json').removesuffix('_checks').removesuffix('_refused')
                    command = f'python regenerate.py --pairs {pair}'
                    resaver = pair.split('__')[-1]
                    if resaver in ('bricscad', 'autocad'):
                        command += f' --with-{resaver}'
                else:
                    command = 'python regenerate.py'
                fail(path.relative_to(R), f"hang in {row.get('file', '?')}", command)
            key = tuple(row.get(k) for k in ('file', 'field', 'reader', 'converter'))
            previous = owners.setdefault(key, path.name)
            if previous != path.name:
                duplicates.add((previous, path.name))
            try:
                iid = row['intent_id']
                if row.get('status') == 'refused':
                    inp, build = refusal_context().get(row['file'], (None, None))
                    valid = current([row], R, iid, inp, build)
                else:
                    if iid not in stamps:
                        stamps[iid] = stamp(R, iid)
                    valid = current([row], R, iid, score=stamps[iid])
            except (OSError, KeyError, ValueError, TypeError):
                valid = False
            count += not valid
        if count:
            fail(path.relative_to(R), f'{count} stale rows', 'python regenerate.py')
    except (OSError, ValueError, TypeError) as exc:
        fail(path.relative_to(R), str(exc), 'python regenerate.py')
for first, second in sorted(duplicates):
    fail(f'results/{first} and results/{second}', 'duplicate measurements', 'python regenerate.py')

with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
    try:
        rebuild(Path(tmp))
        for names, command, _ in DERIVED:
            for name in names:
                if not (R / name).is_file() or (R / name).read_bytes() != (Path(tmp) / name).read_bytes():
                    fail(name, 'stale derived file', f'python {command}')
    except (OSError, ValueError, KeyError) as exc:
        fail('derived files', f'rebuild failed: {exc}', 'python checker/derived.py')

if failures:
    print('\n'.join(failures))
    raise SystemExit(1)
print(json.dumps({'drawings': len(a), 'native_fields_same': sum(x['status'] == 'same' for x in r if x['file'].startswith('native/')), 'cross_fields': sum(x['file'].startswith('cross/') for x in r), 'audit_errors': sum(x['errors'] for x in a), 'audit_fixes': sum(x['fixes'] for x in a), 'digest_cases': len(e), 'artifact_checks': 'pass', 'skipped_native_dwg_digests': skipped_dwg_digests}))
