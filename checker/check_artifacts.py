"""Check published evidence, score currency, uniqueness and derived files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from io import StringIO
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checker.scoring import current, stamp
from checker.refused_outputs import refused_outputs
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
                option = {'autocad': ' --with-autocad', 'bricscad': ' --with-bricscad', 'cadcraft': ' --with-cadcraft'}.get(source, '')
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
    from generators import run_autocad, run_bricscad, run_cadcraft
    runner, writer = {'autocad': (run_autocad, run_autocad.AutoCad),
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
            assert meta['build'] == writer.build, 'stale writer build'
            assert meta['made_by']['input_digest'] == runner.inputs(R, meta['intent_id'], topic), 'stale native input'
            if no_cad and drawing.suffix == '.dwg':
                skipped_dwg_digests.append(drawing.relative_to(R).as_posix())
                continue
            doc = Oda().read_dwg_many([drawing])[drawing] if drawing.suffix == '.dwg' else ezdxf.readfile(drawing)
            assert not isinstance(doc, str), str(doc)
            assert digest(doc) == meta['content_digest'], 'native content digest mismatch'
        except (OSError, ValueError, KeyError, AssertionError, RuntimeError, ezdxf.DXFError) as exc:
            fail(drawing.relative_to(R), str(exc), command)


from checker.native_audit import check_native_audits

for drawing, message in check_native_audits(R):
    fail(drawing.relative_to(R), message, 'review native writer output and audit declarations')


for native_program in ('autocad', 'bricscad', 'cadcraft'):
    check_native_sidecars(native_program, no_cad=args.no_cad)

# Resolve the same source digest and build that each planner uses for refusals.
refusal_inputs = None

def refusal_context():
    global refusal_inputs
    if refusal_inputs is None:
        from generators import run_cross, run_bricscad, run_autocad, run_cadcraft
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
            fail(output, "output exists for refused rows", "python generators/run_cross.py")
        count = 0
        for row in rows:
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
