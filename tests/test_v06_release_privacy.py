"""Release-round privacy contracts P1 and P2 (SPEC.md, "Release round after the merged rescore").

Interface the implementer must provide, defined here because the spec leaves the signature open:

    generators.run_cross.refused_row(rel, intent_id, reader, converter, detail) -> dict

returns the one refused result row every refusal site in generators/run_cross.py writes:
    file=rel, intent_id=intent_id, field='open', reader=reader, converter=converter, self_read=False,
    status='refused', expected=None, actual=None, tolerance=0,
    detail=<detail passed through programs.privacy.scrub_detail, then cut to at most 300 characters>.
`reader` and `converter` are stored unchanged. Every refused row and every `read_error` the runner
writes (including the one in the retained-unreadable sidecar) is built from that helper's scrubbed text.

P1: checker.json_io.dumps / write_json raise ValueError before touching the output file when a string
value in the payload holds a local path (programs.privacy.scan_local_paths). The message names the output
path, the JSON location of the first offending string (for example `$[3].detail`) and, for rows, `field`.
All paths here are synthetic.
"""
import hashlib
import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOCAL = '/home/synthetic/private/stage/29.dxf'
WINDOWS = 'C:\\Users\\someone\\stage\\out.dxf'


# ------------------------------------------------------------------ P1

def rows_with(detail):
    return [dict(file='cross/a__b/x.dxf', field='F1', status='same', detail='fine'),
            dict(file='cross/a__b/y.dxf', field='F2', status='same', detail='fine'),
            dict(file='cross/a__b/z.dxf', field='F3', status='same', detail='fine'),
            dict(file='cross/a__b/w.dxf', field='F_open', status='refused', detail=detail)]


@pytest.mark.parametrize('bad', [f'File {LOCAL} is not a DXF file', f'cannot read {WINDOWS}'])
def test_P1_write_json_refuses_local_path_names_location_and_field(tmp_path, bad):
    from checker.json_io import write_json
    out = tmp_path / 'results' / 'synthetic_checks.json'
    with pytest.raises(ValueError) as error:
        write_json(out, rows_with(bad))
    message = str(error.value)
    assert str(out) in message and '$[3].detail' in message and 'F_open' in message
    assert not out.exists(), 'the check must run before the file is created'
    assert not out.parent.exists() or not list(out.parent.iterdir())


def test_P1_refusal_leaves_an_existing_file_unchanged(tmp_path):
    from checker.json_io import write_json
    out = tmp_path / 'existing.json'
    out.write_text('[1]\n')
    with pytest.raises(ValueError):
        write_json(out, [dict(field='F', detail=LOCAL)])
    assert out.read_text() == '[1]\n'


def test_P1_dumps_refuses_too_and_has_no_bypass(tmp_path):
    import inspect
    from checker.json_io import dumps, write_json
    with pytest.raises(ValueError, match=r'\$\.detail'):
        dumps(dict(detail=LOCAL), path=tmp_path / 'x.json')
    for function in (dumps, write_json):
        names = set(inspect.signature(function).parameters)
        assert not names & {'allow_local_paths', 'unsafe', 'force', 'check', 'scrub', 'allow_paths'}
    with pytest.raises(ValueError):
        write_json(tmp_path / 'x.json', dict(detail=LOCAL), allow_local_paths=True)


def test_P1_repository_relative_and_authoring_vm_paths_write_normally(tmp_path):
    from checker.json_io import write_json
    out = tmp_path / 'ok.json'
    rows = [dict(file='cross/a__b/x.dxf', field='F', detail='refused at native/libredwg/y.dwg'),
            dict(file='native/z.dxf', field='G', detail='C:\\Users\\BMAS\\Documents\\drawing.dwg and Z:\\native-authoring\\a.dxf')]
    write_json(out, rows)
    assert json.loads(out.read_text()) == rows


@pytest.mark.parametrize('payload,location', [
    ({LOCAL: 1}, LOCAL),
    ([dict(field='F', by_file={WINDOWS: 2})], WINDOWS),
    ({'results': {'rows': {'/home/synthetic/x.dxf': 1}}}, '/home/synthetic/x.dxf')])
def test_P1_dictionary_key_holding_a_local_path_is_refused(tmp_path, payload, location):
    """Published maps are keyed by file name, so keys are serialized text too; the location names the key."""
    from checker.json_io import write_json
    out = tmp_path / 'keyed.json'
    with pytest.raises(ValueError) as error:
        write_json(out, payload)
    message = str(error.value)
    assert str(out) in message and location in message
    assert not out.exists()


def test_P1_key_location_has_the_json_path_prefix(tmp_path):
    from checker.json_io import dumps
    with pytest.raises(ValueError) as error:
        dumps({'a': {'/home/synthetic/x.dxf': 1}}, path=tmp_path / 'x.json')
    assert '$.a' in str(error.value) and '/home/synthetic/x.dxf' in str(error.value)


def test_P1_repository_relative_keys_write_normally(tmp_path):
    from checker.json_io import write_json
    write_json(tmp_path / 'ok.json', {'cross/a__b/x.dxf': 1, 'native/libredwg/y.dwg': {'native/z.dxf': 2}})
    assert json.loads((tmp_path / 'ok.json').read_text())['cross/a__b/x.dxf'] == 1


# ------------------------------------------------------------------ P2

def test_P2_refused_row_helper_scrubs_and_keeps_row_shape():
    from generators.run_cross import refused_row
    row = refused_row('cross/a__b/x.dxf', 'synthetic_intent', 'ezdxf 1.4.4', 'oda 27',
                      f"File '{LOCAL}' is not a DXF file")
    assert row == dict(file='cross/a__b/x.dxf', intent_id='synthetic_intent', field='open',
                       reader='ezdxf 1.4.4', converter='oda 27', self_read=False, status='refused',
                       expected=None, actual=None, tolerance=0, detail=row['detail'])
    assert '<out>' in row['detail'] and '/home/' not in row['detail'] and 'synthetic' not in row['detail'].replace('synthetic_intent', '')
    assert row['detail'].endswith('is not a DXF file')
    windows = refused_row('r', 'i', 'ezdxf', None, f'cannot open {WINDOWS} here')
    assert windows['detail'] == 'cannot open <out> here' and windows['converter'] is None


def test_P2_refused_row_scrubs_before_cutting_to_300():
    from generators.run_cross import refused_row
    row = refused_row('r', 'i', 'ezdxf', None, 'x' * 295 + f' {LOCAL}')
    assert len(row['detail']) <= 300 and '/home/' not in row['detail'] and 'synthetic' not in row['detail']
    row = refused_row('r', 'i', 'ezdxf', None, 'y' * 500)
    assert len(row['detail']) == 300


def test_P2_no_refused_literal_outside_the_helper():
    """The three refusal sites cannot build a row by hand: only refused_row may spell status='refused'."""
    tree = ast.parse((ROOT / 'generators/run_cross.py').read_text())
    helpers = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'refused_row']
    assert len(helpers) == 1, 'generators/run_cross.py must define refused_row'
    inside = {id(n) for n in ast.walk(helpers[0])}
    literals = []
    for node in ast.walk(tree):
        spelled = (isinstance(node, ast.keyword) and node.arg == 'status' and isinstance(node.value, ast.Constant)
                   and node.value.value == 'refused')
        spelled = spelled or (isinstance(node, ast.Dict) and any(
            isinstance(k, ast.Constant) and k.value == 'status' and isinstance(v, ast.Constant) and v.value == 'refused'
            for k, v in zip(node.keys, node.values)))
        if spelled and id(node) not in inside:
            literals.append(node.lineno)
    assert not literals, f'refused rows built outside refused_row at lines {literals}'


def build_root(tmp_path, kind):
    """Isolated cross root with one DXF source, planned as `resave` or `rescore`."""
    pair = 'cadcraft__oda'
    rel = f'cross/{pair}/synthetic_2018_ASCII.dxf'
    source = tmp_path / 'native/cadcraft/synthetic_2018_ASCII.dxf'
    source.parent.mkdir(parents=True)
    source.write_text('synthetic source')
    side = dict(intent_id='synthetic', representation_id='synthetic_2018_ASCII_dxf', ezdxf_based=False,
                content_digest=hashlib.sha256(b'synthetic-source').hexdigest(), format='DXF', version='2018', encoding='ASCII')
    source.with_suffix('.dxf.provenance.json').write_text(json.dumps(side))
    (tmp_path / 'intent').mkdir()
    (tmp_path / 'intent/synthetic.json').write_text(json.dumps({'expected': []}))
    (tmp_path / 'results').mkdir()
    dest = tmp_path / rel
    dest.parent.mkdir(parents=True)
    if kind == 'rescore':
        dest.write_text('synthetic existing output')
        dest.with_suffix('.dxf.provenance.json').write_text(json.dumps(dict(side, build='synthetic-build')))
    plan = dict(resave=[rel] if kind != 'rescore' else [], rescore=[rel] if kind == 'rescore' else [], carried=[], gaps=[])
    return pair, rel, dest, plan


def drive(tmp_path, monkeypatch, kind, save_error=None, retain_unreadable=False):
    """Run the real run_pair with fake adapters; every error text names a synthetic local path."""
    import ezdxf
    from generators import run_cross
    pair, rel, dest, plan = build_root(tmp_path, kind)
    monkeypatch.setattr(run_cross, 'plan', lambda *a, **kw: plan)

    def unreadable(path, *args, **kwargs):
        raise OSError(f"File '{LOCAL}' is not a DXF file")
    monkeypatch.setattr(ezdxf, 'readfile', unreadable)

    def save_many(jobs):
        results = {}
        for job in jobs:
            if save_error:
                results[job[1]] = save_error
            else:
                Path(job[1]).write_text('synthetic unreadable output')
                results[job[1]] = None
        return results
    resaver = SimpleNamespace(name='oda', build='synthetic-build', save_many=save_many)
    reader = SimpleNamespace(name='bricscad', build='synthetic-reader')
    run_cross.run_pair(pair, root=tmp_path, resaver=resaver, reader=reader, retain_unreadable=retain_unreadable)
    rows = []
    for name in (f'cross_{pair}_checks.json', f'cross_{pair}_refused.json'):
        path = tmp_path / 'results' / name
        if path.exists():
            rows += json.loads(path.read_text())
    return rel, dest, [r for r in rows if r['file'] == rel]


def assert_scrubbed(rows):
    assert rows and all(r['status'] == 'refused' for r in rows)
    for row in rows:
        assert '<out>' in row['detail'] and '/home/' not in row['detail'] and 'synthetic/private' not in row['detail'], row


def test_P2_site_resaver_error_is_scrubbed(tmp_path, monkeypatch):
    _, _, rows = drive(tmp_path, monkeypatch, 'resave', save_error=f'program refused {LOCAL}')
    assert_scrubbed(rows)


def test_P2_site_unreadable_output_is_scrubbed(tmp_path, monkeypatch):
    _, _, rows = drive(tmp_path, monkeypatch, 'resave')
    assert_scrubbed(rows)


def test_P2_site_unreadable_output_read_error_in_sidecar_is_scrubbed(tmp_path, monkeypatch):
    _, dest, rows = drive(tmp_path, monkeypatch, 'resave', retain_unreadable=True)
    sidecar = json.loads(dest.with_suffix('.dxf.provenance.json').read_text())
    assert '<out>' in sidecar['read_error'] and '/home/' not in sidecar['read_error']
    assert_scrubbed(rows)


def test_P2_site_rescore_of_existing_output_is_scrubbed(tmp_path, monkeypatch):
    _, _, rows = drive(tmp_path, monkeypatch, 'rescore')
    assert_scrubbed(rows)
