"""Restamp native input provenance only after checking measured authoring inputs."""
import argparse
import ast
import copy
import hashlib
import importlib
import json
from pathlib import Path
import subprocess
import sys

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
from checker.json_io import dumps as published_dumps
from checker.scoring import scoring_intent
from generators.autolisp import TOPICS


def tagged(root, path):
    return subprocess.check_output(['git', 'show', 'v0.4.0:' + path], cwd=root)


def function(text, name, namespace):
    """Load only a pure renderer so the comparison cannot launch a CAD process."""
    node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<renderer>', 'exec'), namespace)
    return namespace[name]


def premise(root, program):
    from programs import autocad_batch as batch
    from generators import authoring_autocad as ac, authoring_bricscad as bc
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', 'v0.4.0', 'generators/autolisp/'], cwd=root).decode().splitlines()
    actual = {p.relative_to(root).as_posix() for p in (root / 'generators/autolisp').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    if actual != set(paths):
        raise ValueError('AutoLISP file set differs from v0.4.0')
    for path in paths + ['native/ezdxf/J_img.png']:
        if (root / path).read_bytes() != tagged(root, path):
            raise ValueError('Authoring asset differs from v0.4.0: ' + path)
    work = batch.TRANSFER / 'native-authoring'
    if program == 'autocad':
        old = function(tagged(root, 'programs/autocad_batch.py').decode(), 'native_script', dict(Path=Path, quote=batch.quote, win=batch.win))
        for topic, iid in TOPICS.items():
            if old((topic, iid), work).encode() != ac.native_script((topic, iid), work, batch.win).encode():
                raise ValueError('AutoCAD command bytes differ: ' + topic)
    else:
        measured_source = tagged(root, 'generators/run_bricscad.py').decode()
        asset_node = next(n.value for n in ast.parse(measured_source).body
                          if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ASSET_DIR' for t in n.targets))
        measured_asset = Path(ast.literal_eval(asset_node.args[0]))
        old = function(measured_source, 'native_script', dict(ASSET_DIR=measured_asset))
        for topic, iid in TOPICS.items():
            if old(topic, iid, work, root).encode() != bc.native_script(topic, iid, work, root).encode():
                raise ValueError('BricsCAD command bytes differ: ' + topic)
    from programs.adapters import VERSIONS, BricsCad
    old_outputs = function(tagged(root, 'generators/run_' + program + '.py').decode(),
                           '_outputs', dict(VERSIONS=VERSIONS))
    authoring = ac if program == 'autocad' else bc
    for topic in TOPICS:
        if old_outputs(root, topic) != authoring.outputs(root, topic, VERSIONS):
            raise ValueError('Native output cases differ: ' + topic)
    if program == 'bricscad':
        tree = ast.parse(tagged(root, 'programs/adapters.py'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'BricsCad')
        nodes = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'spec'
                 or isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'TYPES' for t in n.targets)]
        namespace = {}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(name='Measured', bases=[], keywords=[], body=nodes, decorator_list=[])], type_ignores=[])), '<save-options>', 'exec'), namespace)
        measured = namespace['Measured']()
        for fmt, version in measured.TYPES:
            for encoding in ('ASCII', 'binary'):
                if fmt == 'DWG' and encoding == 'ASCII':
                    continue
                if measured.spec(fmt, version, encoding) != bc.save_spec(fmt, version, encoding):
                    raise ValueError('BricsCAD save options differ')
    from generators import authoring_common as common
    helper_namespace = dict(Path=Path, PureWindowsPath=__import__('pathlib').PureWindowsPath,
                            TRANSFER=batch.TRANSFER, WINDOWS=batch.WINDOWS)
    measured_win = function(tagged(root, 'programs/autocad_batch.py').decode(), 'win', helper_namespace)
    measured_quote = function(tagged(root, 'programs/autocad_batch.py').decode(), 'quote', helper_namespace)
    for value in (work, work / 'out', work / 'J_img.png', work / 'a "quoted" path'):
        if measured_win(value) != common.win(value, batch.TRANSFER, batch.WINDOWS):
            raise ValueError('Authoring path mapping differs')
        if measured_quote(value) != common.quote(value):
            raise ValueError('Authoring path quoting differs')
    old_versions = next(n.value for n in ast.parse(tagged(root, 'programs/adapters.py')).body
                        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'VERSIONS' for t in n.targets))
    if ast.literal_eval(old_versions) != common.VERSIONS:
        raise ValueError('Authoring versions differ')
    old_runner = tagged(root, 'generators/run_' + program + '.py')
    old_inputs = {}
    for topic, iid in TOPICS.items():
        intent = scoring_intent(json.loads((root / 'intent' / (iid + '.json')).read_text()))
        if intent != scoring_intent(json.loads(tagged(root, 'intent/' + iid + '.json'))):
            raise ValueError('Scoring intent differs: ' + iid)
        source = old_runner + b''.join(tagged(root, 'generators/autolisp/' + name + '.lsp') for name in ('common', program, topic))
        old_inputs[topic] = hashlib.sha256(intent + source).hexdigest()
    print(f'Premise passed: {len(paths)} AutoLISP files and raster match v0.4.0; {len(TOPICS)} topic scripts are byte-identical; output cases, save options, scoring intents, and path helpers match.')
    return old_inputs


def without_digest(value, sidecar):
    result = copy.deepcopy(value)
    if sidecar:
        result['made_by'].pop('input_digest', None)
    else:
        for row in result:
            row.pop('attempt_input_digest', None)
    return result


def restamp(root, program):
    old = premise(root, program)
    runner = importlib.import_module('generators.run_' + program)
    pending = []
    for path in sorted((root / 'native' / program).glob('*.provenance.json')):
        before = json.loads(path.read_text())
        after = copy.deepcopy(before)
        topic = path.name.rsplit('_', 2)[0]
        new = runner.inputs(root, before['intent_id'], topic)
        if before['made_by']['input_digest'] not in (old[topic], new):
            measured = json.loads(tagged(root, path.relative_to(root).as_posix()))
            if without_digest(before, True) != without_digest(measured, True):
                raise ValueError('Unrecognized measured provenance: ' + str(path))
        after['made_by']['input_digest'] = new
        if without_digest(before, True) != without_digest(after, True):
            raise AssertionError('Sidecar changes outside input digest')
        if before != after:
            pending.append((path, before, after, True))
    count = len(pending)
    path = root / 'results' / ('native_' + program + '_checks.json')
    before = json.loads(path.read_text())
    after = copy.deepcopy(before)
    rows = 0
    measured_rows = json.loads(tagged(root, path.relative_to(root).as_posix()))
    for row in after:
        if row.get('status') != 'refused':
            continue
        topic = Path(row['file']).stem.rsplit('_', 2)[0]
        measured = [r for r in measured_rows if r.get('file') == row['file'] and r.get('field') == row.get('field')]
        tagged_match = any(without_digest([row], False) == without_digest([r], False) for r in measured)
        if row.get('attempt_input_digest') == old[topic] or tagged_match:
            new = runner.inputs(root, row['intent_id'], topic)
            if row.get('attempt_input_digest') != new:
                row['attempt_input_digest'] = new
                rows += 1
    if without_digest(before, False) != without_digest(after, False):
        raise AssertionError('Result changes outside attempt input digest')
    if before != after:
        pending.append((path, before, after, False))
    for path, before, after, sidecar in pending:
        text = path.read_text()
        # Replace digest strings in place to preserve JSON formatting and all other bytes.
        if sidecar:
            text = text.replace(before['made_by']['input_digest'], after['made_by']['input_digest'])
        else:
            for a, b in zip(before, after):
                if a.get('attempt_input_digest') != b.get('attempt_input_digest'):
                    text = text.replace(a['attempt_input_digest'], b['attempt_input_digest'])
        if json.loads(text) != after:
            raise AssertionError('Serialized JSON changes unexpected fields')
        published_dumps(after, path=path)
        path.write_text(text)
        if without_digest(json.loads(path.read_text()), sidecar) != without_digest(before, sidecar):
            raise AssertionError('Rewritten JSON differs outside allowed keys')
    print(f'{program}: {count} sidecars and {rows} refused rows rewritten; all other JSON fields match.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('program', choices=('autocad', 'bricscad'))
    args = parser.parse_args()
    restamp(R, args.program)
