"""LibreDWG gap attribution uses exact field IDs and measured scoped evidence."""
import importlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def runner():
    assert (ROOT / 'generators/run_libredwg.py').is_file(), 'R35-R41: LibreDWG gap runner is missing'
    return importlib.import_module('generators.run_libredwg')


def declarations():
    path = ROOT / 'native/libredwg/gaps.json'
    assert path.is_file(), 'R35: LibreDWG gap declaration is missing'
    return json.loads(path.read_text())


def test_R35_gap_shape_exact_field_and_scope():
    from generators.autolisp import TOPICS
    gaps = declarations()
    for topic, entries in gaps.items():
        intent = json.loads((ROOT / 'intent' / (TOPICS[topic] + '.json')).read_text())
        fields = {e['id'] for e in intent['expected']}
        for entry in entries:
            assert entry['feature'] in fields
            assert entry['reason'] and entry['evidence']
            assert set(entry.get('versions', [])) <= {'R12', '2000', '2004', '2007', '2010', '2013', '2018'}
            assert set(entry.get('formats', [])) <= {'DWG', 'DXF ASCII', 'DXF binary'}


def test_R36_exact_scoped_matching_and_clearing_old_marks():
    mod = runner()
    rows = [dict(file='native/libredwg/blocks_2000_binary.dxf', field='X', status='absent'),
            dict(file='native/libredwg/blocks_2000_ASCII.dxf', field='X', status='absent', gap='old'),
            dict(file='native/libredwg/blocks_2018_binary.dxf', field='X', status='differs'),
            dict(file='native/libredwg/blocks_2000_binary.dwg', field='X', status='absent'),
            dict(file='native/libredwg/blocks_2000_binary.dxf', field='X.y', status='absent'),
            dict(file='native/libredwg/blocks_2000_binary.dxf', field='X', status='same')]
    mod.mark_gaps(rows, [dict(feature='X', reason='synthetic measured loss', versions=['2000'], formats=['DXF binary'])])
    assert rows[0]['gap'] == 'synthetic measured loss'
    assert all('gap' not in r for r in rows[1:])
    mod.mark_gaps(rows, [])
    assert all('gap' not in r for r in rows)


def measured_rows():
    path = ROOT / 'results/native_libredwg_checks.json'
    assert path.is_file(), 'R37: runner measurements are missing'
    return json.loads(path.read_text())


def test_R37_each_gap_has_a_runner_measured_failure():
    rows = measured_rows()
    gaps = declarations()
    for topic, entries in gaps.items():
        for entry in entries:
            matching = [r for r in rows if r.get('gap') == entry['reason'] and r['field'] == entry['feature']
                        and Path(r['file']).name.startswith(topic + '_')]
            assert matching, (topic, entry)
            assert all(r['status'] in ('absent', 'differs') for r in matching)
            assert set(entry['evidence']) == {'attempts', 'rows'}


def test_R38_gap_attribution_has_same_version_ascii_witness():
    rows = measured_rows()
    for row in rows:
        if not row.get('gap'):
            continue
        assert row['status'] in ('absent', 'differs')
        file = row['file']
        if file.endswith('_binary.dwg') or file.endswith('_binary.dxf'):
            ascii_file = file.rsplit('_binary.', 1)[0] + '_ASCII.dxf'
            witness = [r for r in rows if r['file'] == ascii_file and r['field'] == row['field'] and not r.get('converter')]
            assert witness, row
            if file.endswith('.dwg'):
                assert all(r['status'] in ('absent', 'differs') for r in witness), row
            else:
                assert all(r['status'] == 'same' for r in witness), row


def test_R39_gap_declarations_do_not_change_input_digest(tmp_path):
    mod = runner()
    from test_run_libredwg import safe_copy
    for relative in ('generators/libredwg', 'generators/authoring_libredwg.py', 'generators/authoring_common.py', 'generators/run_libredwg.py',
                     'intent/background_blocks.json', 'native/ezdxf/J_img.png'):
        safe_copy(ROOT / relative, tmp_path / relative)
    before = mod.inputs(tmp_path, 'background_blocks', 'blocks')
    folder = tmp_path / 'native/libredwg'
    folder.mkdir(parents=True)
    (folder / 'gaps.json').write_text('{"blocks": [{"feature": "synthetic"}]}')
    (folder / 'audit.json').write_text('{"synthetic": []}')
    assert mod.inputs(tmp_path, 'background_blocks', 'blocks') == before


def test_R40_audit_declarations_name_writer_and_normalize_handles():
    path = ROOT / 'native/libredwg/audit.json'
    assert path.is_file(), 'R40: LibreDWG audit declaration is missing'
    from checker.native_audit import normalize
    for stem, entries in json.loads(path.read_text()).items():
        assert not stem.endswith('.dxf')
        for entry in entries:
            assert entry['cause'].startswith('LibreDWG writes') and '\n' not in entry['cause']
            assert entry['message'] == normalize(entry['message'])


def test_R41_no_speculative_or_unverified_viewport_gap():
    gaps = declarations()
    for entries in gaps.values():
        for entry in entries:
            assert entry['feature'] != 'vp.color'
            reason = entry['reason'].lower()
            assert not any(word in reason for word in ('probably', 'maybe', 'guess', 'unverified'))


def gap_checker():
    assert (ROOT / 'checker/native_gaps.py').is_file(), 'R39: root-scoped gap checker is missing'
    return importlib.import_module('checker.native_gaps').check_native_gaps


@pytest.fixture
def gap_root(tmp_path):
    """Two authored constructions and literal rows supply independent evidence."""
    from test_run_libredwg import put_json
    for folder in ('generators/libredwg', 'native/libredwg', 'results', 'intent'):
        (tmp_path / folder).mkdir(parents=True)
    # Different entity encodings express the same synthetic segment without sharing a graph.
    put_json(tmp_path / 'generators/libredwg/one.json', dict(HEADER={}, OBJECTS=[
        dict(object='LINE', handle=[0, 1, 1, 1], start=[0, 0, 0], end=[1, 0, 0])]))
    put_json(tmp_path / 'generators/libredwg/two.json', dict(HEADER={}, OBJECTS=[
        dict(object='LWPOLYLINE', handle=[0, 1, 1, 1], points=[[0, 0], [1, 0]])]))
    put_json(tmp_path / 'intent/background_blocks.json', dict(intent_id='background_blocks', expected=[dict(id='X')]))
    binary = 'native/libredwg/blocks_2000_binary.dxf'
    ascii_file = 'native/libredwg/blocks_2000_ASCII.dxf'
    rows = [dict(file=binary, field='X', status='differs', gap='measured loss'),
            dict(file=ascii_file, field='X', status='same')]
    entry = dict(feature='X', reason='measured loss', versions=['2000'], formats=['DXF binary'], evidence=dict(
        attempts=[dict(route='json-variant', recipe='generators/libredwg/' + recipe,
                       output=binary, fields=['X'], result='differs') for recipe in ('one.json', 'two.json')],
        rows=[dict(file=binary, field='X', status='differs')]))
    put_json(tmp_path / 'results/native_libredwg_checks.json', rows)
    put_json(tmp_path / 'native/libredwg/gaps.json', {'blocks': [entry]})
    return tmp_path, entry, rows


def test_R38_R39_valid_typed_evidence_passes(gap_root):
    assert gap_checker()(gap_root[0]) == []


@pytest.mark.parametrize('defect', [
    'one_attempt', 'duplicate_attempt', 'missing_recipe', 'bad_route', 'bad_result',
    'bad_fields', 'missing_output', 'missing_rows', 'unmeasured_row', 'same_row',
    'wrong_version', 'wrong_format', 'binary_ascii_fails', 'undeclared_field', 'malformed'])
def test_R38_R39_invalid_evidence_fails(gap_root, defect):
    from test_run_libredwg import put_json
    root, entry, rows = gap_root
    evidence = entry['evidence']
    if defect == 'one_attempt': evidence['attempts'].pop()
    elif defect == 'duplicate_attempt': evidence['attempts'][1] = dict(evidence['attempts'][0])
    elif defect == 'missing_recipe': evidence['attempts'][0]['recipe'] = 'generators/libredwg/missing.json'
    elif defect == 'bad_route': evidence['attempts'][0]['route'] = 'invented'
    elif defect == 'bad_result': evidence['attempts'][0]['result'] = 'same'
    elif defect == 'bad_fields': evidence['attempts'][0]['fields'] = 'X'
    elif defect == 'missing_output': del evidence['attempts'][0]['output']
    elif defect == 'missing_rows': evidence['rows'] = []
    elif defect == 'unmeasured_row': evidence['rows'][0]['field'] = 'X.y'
    elif defect == 'same_row': rows[0]['status'] = evidence['rows'][0]['status'] = 'same'
    elif defect == 'wrong_version': entry['versions'] = ['2018']
    elif defect == 'wrong_format': entry['formats'] = ['DWG']
    elif defect == 'binary_ascii_fails': rows[1]['status'] = 'differs'
    elif defect == 'undeclared_field': entry['feature'] = 'X.y'
    elif defect == 'malformed': entry['evidence'] = 'legacy free prose'
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [entry]})
    put_json(root / 'results/native_libredwg_checks.json', rows)
    failures = gap_checker()(root)
    assert failures and all(len(f) == 2 for f in failures), defect
    assert all('libredwg' in str(path) for path, message in failures)


@pytest.mark.parametrize('ascii_status,accepted', [('same', False), ('differs', True), ('absent', True)])
def test_R38_dwg_requires_same_version_ascii_failure(gap_root, ascii_status, accepted):
    from test_run_libredwg import put_json
    root, entry, rows = gap_root
    entry['formats'] = ['DWG']
    rows[0]['file'] = rows[0]['file'].replace('.dxf', '.dwg')
    rows[1]['status'] = ascii_status
    entry['evidence']['rows'][0]['file'] = rows[0]['file']
    for attempt in entry['evidence']['attempts']: attempt['output'] = rows[0]['file']
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [entry]})
    put_json(root / 'results/native_libredwg_checks.json', rows)
    assert (gap_checker()(root) == []) is accepted


def test_R39_stale_gap_fails_and_missing_declaration_is_empty(gap_root):
    from test_run_libredwg import put_json
    root, entry, rows = gap_root
    rows[0]['status'] = 'same'
    rows[0].pop('gap')
    put_json(root / 'results/native_libredwg_checks.json', rows)
    failures = gap_checker()(root)
    assert any('declared gap no longer occurs' in message for path, message in failures)
    (root / 'native/libredwg/gaps.json').unlink()
    assert gap_checker()(root) == []


def test_R38_distinct_routes_with_one_recipe_are_not_two_attempts(gap_root):
    from test_run_libredwg import put_json
    root, entry, _ = gap_root
    first, second = entry['evidence']['attempts']
    second['recipe'] = first['recipe']
    second['route'] = 'json-dwgwrite'
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [entry]})
    failures = gap_checker()(root)
    assert any('distinct feature constructions' in message for _, message in failures)


def test_R38_ascii_gap_references_the_failing_dxf(gap_root):
    from test_run_libredwg import put_json
    root, entry, rows = gap_root
    entry['formats'] = ['DXF ASCII']
    rows[1]['status'] = 'absent'
    rows[1]['gap'] = entry['reason']
    rows[0].pop('gap')
    entry['evidence']['rows'] = [dict(file=rows[1]['file'], field='X', status='absent')]
    for attempt in entry['evidence']['attempts']:
        attempt['output'] = rows[1]['file']
        attempt['result'] = 'absent'
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [entry]})
    put_json(root / 'results/native_libredwg_checks.json', rows)
    assert gap_checker()(root) == []
