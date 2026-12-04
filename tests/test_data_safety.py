"""Contracts C1, C2, L1-L4, X1, A1, D1 and D2: our own failures never become a program's answer.

Spec: agent-work/shared/gauge-blocks-cad-publish/data-safety/SPEC.md. Every CAD program and reader is
a fake. A VM-control failure (a `virsh` command that fails) is no answer from a reader; any other
exception from our own code or configuration stops the run and never deletes a published file.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import ezdxf
import pytest

from test_autocad_retry import FIRST, SECOND, readable_doc, set_attempts, sidecar_of
from test_hang_round import DIALOG, HANG
from test_reader_requirements6 import reader_case
from test_run_libredwg import corpus, put_json, read_json, run_case

ROOT = Path(__file__).resolve().parents[1]
VIRSH_CMD = ['virsh', '-c', 'qemu:///system', 'qemu-agent-command', 'autocad',
             '{"execute": "guest-exec-status", "arguments": {"pid": 1812}}', '--timeout', '30']
VIRSH_MESSAGE = ("CalledProcessError: Command '['virsh', '-c', 'qem<out>', 'qemu-agent-command', 'autocad', "
                 "'{\"execute\": \"guest-exec-status\", \"arguments\": {\"pid\": 1812}}', '--timeout', '30']' "
                 "returned non-zero exit status 1.")
OTHER_MESSAGE = "CalledProcessError: Command '['ls', '-l']' returned non-zero exit status 1."


def virsh_error():
    return subprocess.CalledProcessError(1, list(VIRSH_CMD))


def non_virsh_error():
    return subprocess.CalledProcessError(1, ['ls', '-l'])


def reader_no_answer():
    from programs import outcomes
    function = getattr(outcomes, 'reader_no_answer', None)
    assert callable(function), 'C1: programs.outcomes.reader_no_answer(reader, exc) is required'
    return function


# ----------------------------------------------------------------------------------------------- C1 / C2

@pytest.mark.parametrize('reader', ['AutoCAD', 'BricsCAD', 'ODA'])
@pytest.mark.parametrize('make', [
    lambda: subprocess.CalledProcessError(1, list(VIRSH_CMD)),
    lambda: subprocess.TimeoutExpired(list(VIRSH_CMD), 30),
    lambda: subprocess.CalledProcessError(1, 'virsh -c qemu:///system list'),
    lambda: subprocess.TimeoutExpired('virsh -c qemu:///system list', 30),
], ids=['called_list', 'timeout_list', 'called_string', 'timeout_string'])
def test_C1_virsh_failure_is_no_answer_in_hang_form(reader, make):
    message = reader_no_answer()(reader, make())
    assert isinstance(message, str), 'C1: a failing virsh command is no answer, not a harness failure'
    assert message.startswith(f'{reader} hung or did not reach the file: VM control failed: ')


def test_C1_message_scrubs_local_paths():
    exc = subprocess.CalledProcessError(1, ['virsh', '-c', 'qemu:///system', '/home/synthetic-user/private/file'])
    message = reader_no_answer()('AutoCAD', exc)
    assert isinstance(message, str)
    assert 'synthetic-user' not in message and '/home/' not in message


@pytest.mark.parametrize('exc', [
    subprocess.CalledProcessError(1, ['ls', '-l']),
    subprocess.CalledProcessError(1, 'ls -l'),
    subprocess.TimeoutExpired(['ls'], 5),
    subprocess.CalledProcessError(1, ['virshx', '-c', 'x']),
    subprocess.CalledProcessError(1, ['not-virsh', 'virsh']),
    RuntimeError('synthetic harness bug'),
    ValueError('bad configuration'),
    KeyError('missing'),
    OSError('no such program'),
    FileNotFoundError('virsh'),
    RuntimeError('AutoCAD hung or did not reach the file'),
], ids=lambda exc: type(exc).__name__ + ':' + str(getattr(exc, 'cmd', exc))[:24])
def test_C1_everything_else_is_a_harness_failure(exc):
    assert reader_no_answer()('AutoCAD', exc) is None, 'C1: every other exception is a harness failure (None)'


@pytest.mark.parametrize('reader', ['AutoCAD', 'BricsCAD', 'ODA'])
def test_C2_is_hang_recognizes_every_no_answer_message(reader):
    from programs.outcomes import is_hang
    message = reader_no_answer()(reader, virsh_error())
    assert is_hang(message), 'C2: is_hang must recognize the message C1 produces'
    assert is_hang({'detail': message})


def test_C2_oda_hang_form_is_recognized():
    from programs.outcomes import is_hang
    assert is_hang('ODA hung or did not reach the file: VM control failed: synthetic'), 'C2: ODA hang form'


@pytest.mark.parametrize('text', [
    'BricsCAD hung or did not reach the file',
    'AutoCAD hung or did not reach the file: AutoCAD did not run the batch script',
    'LibreDWG hung or did not reach the file',
])
def test_C2_existing_hang_messages_still_recognized(text):
    from programs.outcomes import is_hang
    assert is_hang(text) and is_hang({'detail': text})


@pytest.mark.parametrize('text', [DIALOG, VIRSH_MESSAGE, OTHER_MESSAGE, 'ODA produced no output', ''])
def test_C2_ordinary_refusals_are_not_hangs(text):
    from programs.outcomes import is_hang
    assert not is_hang(text)


# ------------------------------------------------------------------------------------------------- L1

def set_reader(monkeypatch, mod, adapters, attr, build, read):
    """Replace the Oda or BricsCad boundary: read(paths) returns the answer dict or raises."""
    cls = type(attr, (), {'build': build, 'read_dwg_many': lambda self, paths: read(paths)})
    monkeypatch.setattr(mod, attr, cls)
    monkeypatch.setattr(adapters, attr, cls)


def raiser(exc):
    def read(paths):
        raise exc
    return read


def refuser(text):
    return lambda paths: {p: text for p in paths}


def install_auto(monkeypatch, mod, adapters, script):
    """Fake AutoCAD LT. Each save_many call consumes one scripted step: ('open',), ('refuse', text),
    ('badfile',), ('virsh',), ('harness', exc)."""
    launches = []

    class Auto:
        build = 'synthetic LT'

        def save_many(self, jobs):
            launches.append(list(jobs))
            step = script[len(launches) - 1] if len(launches) <= len(script) else ('refuse', 'unscripted extra launch')
            results = {}
            for source, output, fmt, version, encoding in jobs:
                kind = step[0]
                if kind == 'virsh':
                    raise virsh_error()
                if kind == 'harness':
                    raise step[1]
                if kind == 'open':
                    readable_doc().saveas(output)
                    results[output] = None
                elif kind == 'badfile':
                    Path(output).write_bytes(b'this is not a drawing exchange file')
                    results[output] = None
                else:
                    results[output] = step[1]
            return results
    monkeypatch.setattr(mod, 'AutoCad', Auto)
    monkeypatch.setattr(adapters, 'AutoCad', Auto)
    return launches


def score(case, monkeypatch, script=None, attempts=2, with_autocad=True, source=None, dest=None):
    mod, adapters, src, default_dest, scratch, intent, calls = case
    launches = install_auto(monkeypatch, mod, adapters, script or []) if script is not None else []
    set_attempts(monkeypatch, attempts)
    dest = default_dest if dest is None else dest
    rows, _ = mod.score_file(src if source is None else source, dest, intent, 'b' * 64, mod.Oda(), True,
                             False, scratch, None, None, with_autocad=with_autocad)
    return rows, sidecar_of(dest), launches


def readers(entries):
    return [entry['reader'] for entry in entries]


def converters(rows):
    return [row.get('converter') for row in rows]


@pytest.mark.parametrize('script,classes,outcome', [
    ([('virsh',), ('virsh',)], ['no answer', 'no answer'], 'untried'),
    ([('virsh',), ('refuse', FIRST)], ['no answer', 'refused'], 'refused'),
    ([('refuse', FIRST), ('virsh',)], ['refused', 'no answer'], 'refused'),
    ([('virsh',), ('open',)], ['no answer', 'opened'], 'opened'),
], ids=['virsh_twice', 'virsh_then_refusal', 'refusal_then_virsh', 'virsh_then_open'])
def test_L1_autocad_vm_control_failure_is_no_answer_and_retry_continues(reader_case, monkeypatch, script, classes, outcome):
    rows, meta, launches = score(reader_case, monkeypatch, script)
    assert len(launches) == 2, 'L1: the retry continues to the next attempt after a VM-control failure'
    assert meta['autocad_attempts'] == classes
    autocad_refused = [e for e in meta['independent_readers_refused'] if e['reader'].startswith('autocad ')]
    autocad_rows = [c for c in converters(rows) if (c or '').startswith('autocad ')]
    if outcome == 'untried':
        assert meta['independent_readers_not_tried'] == ['autocad synthetic LT'], 'L1: no answer is not tried'
        assert autocad_refused == [] and autocad_rows == [], 'L1: a VM-control failure is never a refusal'
    elif outcome == 'refused':
        assert meta['independent_readers_not_tried'] == []
        assert [e['message'] for e in autocad_refused] == [FIRST], 'L1: only the real AutoCAD refusal is kept'
        assert not any('virsh' in e['message'] for e in meta['independent_readers_refused'])
        assert not any('virsh' in str(r.get('detail')) for r in rows)
    else:
        assert meta['scored_through'] == 'autocad synthetic LT'
        assert meta['independent_readers_not_tried'] == []


def test_L1_no_virsh_text_reaches_the_published_sidecar_or_rows(reader_case, monkeypatch):
    rows, meta, _ = score(reader_case, monkeypatch, [('virsh',), ('virsh',)])
    assert 'virsh' not in json.dumps(meta) and 'virsh' not in json.dumps(rows)


def test_L1_bricscad_vm_control_failure_is_not_tried_not_refused(reader_case, monkeypatch):
    mod, adapters, *_ = reader_case
    set_reader(monkeypatch, mod, adapters, 'BricsCad', 'synthetic BricsCAD', raiser(virsh_error()))
    rows, meta, _ = score(reader_case, monkeypatch, with_autocad=False)
    assert 'bricscad synthetic BricsCAD' in meta['independent_readers_not_tried'], 'L1: BricsCAD gave no answer'
    assert readers(meta['independent_readers_refused']) == ['oda synthetic ODA']
    assert converters(rows) == ['oda synthetic ODA'], 'L1: no refused row for a reader that never answered'


def test_L1_oda_vm_control_failure_is_not_tried_not_refused(reader_case, monkeypatch):
    mod, adapters, *_ = reader_case
    set_reader(monkeypatch, mod, adapters, 'Oda', 'synthetic ODA', raiser(virsh_error()))
    rows, meta, calls = score(reader_case, monkeypatch, with_autocad=False)
    assert 'oda synthetic ODA' in meta['independent_readers_not_tried'], 'L1: ODA gave no answer'
    assert readers(meta['independent_readers_refused']) == ['bricscad synthetic BricsCAD']
    assert converters(rows) == ['bricscad synthetic BricsCAD'], 'L1: no refused row for a reader that never answered'
    assert not any('virsh' in str(r.get('detail')) for r in rows)


@pytest.mark.parametrize('which,build,exc', [
    ('Oda', 'synthetic ODA', RuntimeError('synthetic harness bug')),
    ('Oda', 'synthetic ODA', subprocess.CalledProcessError(1, ['ls'])),
    ('BricsCad', 'synthetic BricsCAD', ValueError('synthetic configuration fault')),
    ('BricsCad', 'synthetic BricsCAD', KeyError('missing adapter key')),
], ids=['oda_runtime', 'oda_non_virsh_called_process', 'bricscad_value', 'bricscad_key'])
def test_L1_other_reader_exceptions_propagate_out_of_score_file(reader_case, monkeypatch, which, build, exc):
    mod, adapters, *_ = reader_case
    set_reader(monkeypatch, mod, adapters, which, build, raiser(exc))
    with pytest.raises(type(exc)):
        score(reader_case, monkeypatch, with_autocad=False)


@pytest.mark.parametrize('script', [
    [('harness', RuntimeError('synthetic harness bug')), ('open',)],
    [('harness', subprocess.CalledProcessError(1, ['ls', '-l'])), ('open',)],
    [('refuse', FIRST), ('harness', ValueError('synthetic configuration fault'))],
], ids=['runtime_first', 'non_virsh_called_process', 'harness_after_refusal'])
def test_L1_autocad_harness_failure_propagates_out_of_score_file(reader_case, monkeypatch, script):
    exc = script[[s[0] for s in script].index('harness')][1]
    with pytest.raises(type(exc)):
        score(reader_case, monkeypatch, script)


def test_L1_ezdxf_refusal_on_autocad_exported_dxf_is_still_a_refusal(reader_case, monkeypatch):
    rows, meta, _ = score(reader_case, monkeypatch, [('badfile',), ('badfile',)])
    assert meta['autocad_attempts'] == ['refused', 'refused']
    assert readers(meta['independent_readers_refused'])[-1].startswith('autocad ')
    assert meta['independent_readers_not_tried'] == []
    assert converters(rows)[-1].startswith('autocad ')


def test_L1_ezdxf_readfile_exception_on_a_dxf_is_still_the_readers_refusal(reader_case, monkeypatch):
    mod, adapters, _, _, scratch, intent, _ = reader_case
    root = mod.R
    source = root / 'input_2000_ASCII.dxf'
    source.write_bytes(b'this is not a drawing exchange file')
    dest = root / 'native/libredwg/probe_2000_ASCII.dxf'
    rows, _ = mod.score_file(source, dest, intent, 'b' * 64, mod.Oda(), True, False, scratch, None, None)
    assert len(rows) == 1 and rows[0]['status'] == 'refused'
    assert rows[0]['reader'].startswith('ezdxf ') and rows[0].get('converter') is None


# ------------------------------------------------------------------------------------------------- A1

def valid_dxf_save_many(self, jobs, *args, **kwargs):
    results = {}
    for _, dest, *_ in jobs:
        readable_doc().saveas(dest)
        results[dest] = None
    return results


def garbage_dxf_save_many(self, jobs, *args, **kwargs):
    results = {}
    for _, dest, *_ in jobs:
        Path(dest).write_bytes(b'this is not a drawing exchange file')
        results[dest] = None
    return results


@pytest.mark.parametrize('which', ['Oda', 'BricsCad'])
def test_A1_normalize_exception_propagates(tmp_path, monkeypatch, which):
    from programs import adapters
    monkeypatch.setattr(adapters, 'SCRATCH_ROOT', tmp_path)
    monkeypatch.setattr(getattr(adapters, which), 'save_many', valid_dxf_save_many)

    def broken(doc):
        raise RuntimeError('synthetic normalize bug')
    monkeypatch.setattr(adapters, 'normalize', broken)
    source = tmp_path / 'in.dwg'
    source.write_bytes(b'AC1015synthetic')
    with pytest.raises(RuntimeError, match='synthetic normalize bug'):
        getattr(adapters, which)().read_dwg_many([source])


@pytest.mark.parametrize('which', ['Oda', 'BricsCad'])
def test_A1_ezdxf_readfile_exception_is_still_a_read_failed_string(tmp_path, monkeypatch, which):
    from programs import adapters
    monkeypatch.setattr(adapters, 'SCRATCH_ROOT', tmp_path)
    monkeypatch.setattr(getattr(adapters, which), 'save_many', garbage_dxf_save_many)
    source = tmp_path / 'in.dwg'
    source.write_bytes(b'AC1015synthetic')
    answer = getattr(adapters, which)().read_dwg_many([source])[source]
    assert isinstance(answer, str) and answer.startswith('read failed: ')


@pytest.mark.parametrize('which', ['Oda', 'BricsCad'])
def test_A1_readable_dxf_still_returns_a_document(tmp_path, monkeypatch, which):
    from programs import adapters
    monkeypatch.setattr(adapters, 'SCRATCH_ROOT', tmp_path)
    monkeypatch.setattr(getattr(adapters, which), 'save_many', valid_dxf_save_many)
    source = tmp_path / 'in.dwg'
    source.write_bytes(b'AC1015synthetic')
    assert not isinstance(getattr(adapters, which)().read_dwg_many([source])[source], str)


# ----------------------------------------------------------------------------------- L2 / L3 / L4 (_main)

def rel(root, path):
    return Path(path).relative_to(root).as_posix()


def rows_by_file(rows):
    result = {}
    for row in rows:
        result.setdefault(row['file'], []).append(row)
    return result


def prepare_published_run(corpus):
    """Publish a full set of drawings, then plant a distinguishable prior state. Returns the destinations,
    a snapshot of every published file, and the previous results as written (compact JSON, prior marker)."""
    root, prefix, mod = corpus
    run_case(corpus)
    destinations = mod._outputs(root, 'blocks')
    results = root / 'results/native_libredwg_checks.json'
    rows = read_json(results)
    for row in rows:
        row['prior_run'] = True
    put_json(results, rows)
    obs_path = root / 'results/native_libredwg_observations.json'
    obs = read_json(obs_path)
    obs['modelspace_entities_by_file'] = {d.name: {'PRIOR ' + d.name: 1} for d in destinations}
    put_json(obs_path, obs)
    for dest in destinations:
        sidecar = dest.with_suffix(dest.suffix + '.provenance.json')
        dest.write_bytes(dest.read_bytes() + b'\nPRIOR-STATE')
        sidecar.write_text(sidecar.read_text() + '\n\n')
    return destinations, snapshot(root), results.read_bytes(), obs_path.read_bytes()


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / 'native/libredwg').iterdir() if p.is_file()}


def wrap_score(mod, monkeypatch, fail_name, exc, rewrite_first=False):
    """Run the real score_file; the one named drawing raises exc instead (after the real call when
    rewrite_first, so score_file has already rewritten its drawing and sidecar). Finished rows are marked."""
    real = mod.score_file

    def wrapper(source, dest, *args, **kwargs):
        if dest.name == fail_name:
            if rewrite_first:
                real(source, dest, *args, **kwargs)
            raise exc
        checks, counts = real(source, dest, *args, **kwargs)
        for row in checks:
            row['this_run'] = True
        return checks, counts
    monkeypatch.setattr(mod, 'score_file', wrapper)


@pytest.mark.parametrize('rewrite_first', [False, True], ids=['raises_early', 'after_score_file_rewrote_files'])
def test_L2_L4_unexpected_scoring_exception_stops_the_run_and_restores_the_drawing(corpus, monkeypatch, tmp_path, capsys, rewrite_first):
    root, prefix, mod = corpus
    destinations, before, prior_results, prior_obs = prepare_published_run(corpus)
    failing = destinations[len(destinations) // 2]
    failing_rel = rel(root, failing)
    previous = rows_by_file(json.loads(prior_results))
    assert previous[failing_rel], 'fixture: the failing drawing has previous rows'
    cause = f'synthetic scoring bug at {root}/results/scratch/file.dxf'
    wrap_score(mod, monkeypatch, failing.name, KeyError(cause), rewrite_first)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', force=True, root=root)
    message = str(stopped.value)
    assert failing_rel in message, 'L4: the exception names the drawing (repository-relative path)'
    assert 'synthetic scoring bug' in message, 'L4: the exception names the original cause'
    captured = capsys.readouterr()
    assert str(root) not in message and str(tmp_path) not in message, 'L4: no local absolute path in the message'
    assert str(root) not in captured.out + captured.err, 'L4: no local absolute path in the output text'
    sidecar = failing.with_suffix(failing.suffix + '.provenance.json')
    assert failing.exists() and sidecar.exists(), 'L2: an unexpected exception never deletes the drawing or sidecar'
    after = snapshot(root)
    assert after[failing_rel] == before[failing_rel], 'L4: the drawing is byte-identical to its state before the run'
    assert after[failing_rel + '.provenance.json'] == before[failing_rel + '.provenance.json'], 'L4: so is its sidecar'
    assert set(after) == set(before), 'L4: no other published drawing or sidecar is deleted by the stop'
    rows = json.loads((root / 'results/native_libredwg_checks.json').read_bytes())
    assert (root / 'results/native_libredwg_checks.json').read_bytes() != prior_results, 'L4: checks file is written'
    by_file = rows_by_file(rows)
    position = destinations.index(failing)
    for dest in destinations[:position]:
        assert by_file.get(rel(root, dest)) and all(r.get('this_run') for r in by_file[rel(root, dest)]), \
            'L4: rows for every file finished in this run'
    for dest in destinations[position:]:
        assert by_file.get(rel(root, dest)) == previous[rel(root, dest)], \
            'L4: previous rows of every planned file not finished, including the failing one'
    obs = read_json(root / 'results/native_libredwg_observations.json')
    assert (root / 'results/native_libredwg_observations.json').read_bytes() != prior_obs, 'L4: observations are written'
    entries = obs['modelspace_entities_by_file']
    assert not any(k.startswith('PRIOR') for name in [destinations[0].name] for k in entries[name]), \
        'L4: observations of a finished file come from this run'
    assert entries[failing.name] == {'PRIOR ' + failing.name: 1}, 'L4: the unfinished file keeps its previous observation'


@pytest.mark.parametrize('rewrite_first', [False, True], ids=['raises_early', 'after_score_file_published_files'])
def test_L4_stop_on_a_drawing_with_no_prior_published_file_leaves_none(corpus, monkeypatch, rewrite_first):
    root, prefix, mod = corpus
    failing = mod._outputs(root, 'blocks')[5]
    assert not failing.exists(), 'fixture: nothing was published before the run'
    wrap_score(mod, monkeypatch, failing.name, KeyError('synthetic scoring bug'), rewrite_first)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', root=root)
    assert rel(root, failing) in str(stopped.value)
    assert not failing.exists(), 'L4: no drawing at the failing path'
    assert not failing.with_suffix(failing.suffix + '.provenance.json').exists(), 'L4: no sidecar at the failing path'


def test_L4a_keyboard_interrupt_restores_the_drawing_writes_results_and_reraises_unchanged(corpus, monkeypatch):
    root, prefix, mod = corpus
    destinations, before, prior_results, prior_obs = prepare_published_run(corpus)
    failing = destinations[len(destinations) // 2]
    previous = rows_by_file(json.loads(prior_results))
    interrupt = KeyboardInterrupt()
    wrap_score(mod, monkeypatch, failing.name, interrupt, rewrite_first=True)
    with pytest.raises(KeyboardInterrupt) as stopped:
        mod.main(intent_id='background_blocks', force=True, root=root)
    assert stopped.value is interrupt, 'L4a: the KeyboardInterrupt is re-raised unchanged, not wrapped'
    assert snapshot(root) == before, 'L4a: the drawing being scored is restored; nothing is deleted'
    results = root / 'results/native_libredwg_checks.json'
    assert results.read_bytes() != prior_results, 'L4a: the checks file is written'
    by_file = rows_by_file(read_json(results))
    position = destinations.index(failing)
    for dest in destinations[:position]:
        assert by_file.get(rel(root, dest)) and all(r.get('this_run') for r in by_file[rel(root, dest)])
    for dest in destinations[position:]:
        assert by_file.get(rel(root, dest)) == previous[rel(root, dest)]
    assert (root / 'results/native_libredwg_observations.json').read_bytes() != prior_obs, 'L4a: observations are written'


def test_L4a_stop_during_topic_setup_names_the_topic_folder(corpus, monkeypatch, tmp_path):
    root, prefix, mod = corpus

    def broken(*args, **kwargs):
        raise KeyError('synthetic setup bug')
    monkeypatch.setattr(mod, 'inputs', broken)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', root=root)
    message = str(stopped.value)
    assert 'native/libredwg/blocks' in message, 'L4a: a setup stop names native/libredwg/<topic>'
    assert 'synthetic setup bug' in message and str(root) not in message


def test_stop_RuntimeError_chains_the_original_scoring_exception(corpus, monkeypatch):
    root, prefix, mod = corpus
    destinations, *_ = prepare_published_run(corpus)
    original = KeyError('synthetic scoring bug')
    wrap_score(mod, monkeypatch, destinations[3].name, original)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', force=True, root=root)
    assert stopped.value.__cause__ is original, 'the stop is raised from the original exception'


def test_stop_RuntimeError_chains_the_original_authoring_exception(corpus, monkeypatch):
    root, prefix, mod = corpus
    original = KeyError('synthetic authoring bug')

    def broken(*args, **kwargs):
        raise original
    monkeypatch.setattr(mod, 'author_group', broken)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', root=root)
    assert stopped.value.__cause__ is original


def test_stop_RuntimeError_chains_the_original_setup_exception(corpus, monkeypatch):
    root, prefix, mod = corpus
    original = KeyError('synthetic setup bug')

    def broken(*args, **kwargs):
        raise original
    monkeypatch.setattr(mod, 'inputs', broken)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', root=root)
    assert stopped.value.__cause__ is original


@pytest.mark.parametrize('error', [
    lambda: __import__('generators.authoring_libredwg', fromlist=['WriterFailure']).WriterFailure(
        'unclassified', 'LibreDWG run failed: synthetic writer failure'),
    lambda: __import__('programs.privacy', fromlist=['PrivacyError']).PrivacyError('synthetic privacy failure'),
], ids=['WriterFailure', 'PrivacyError'])
def test_L2_writer_failure_and_privacy_error_still_remove_the_published_drawing(corpus, monkeypatch, error):
    root, prefix, mod = corpus
    destinations, *_ = prepare_published_run(corpus)
    failing = destinations[len(destinations) // 2]
    wrap_score(mod, monkeypatch, failing.name, error())
    mod.main(intent_id='background_blocks', force=True, root=root)
    assert not failing.exists() and not failing.with_suffix(failing.suffix + '.provenance.json').exists()
    rows = rows_by_file(read_json(root / 'results/native_libredwg_checks.json'))
    assert rows[rel(root, failing)] and all(r['status'] == 'refused' for r in rows[rel(root, failing)])
    others = [d for d in destinations if d != failing]
    assert all(d.exists() for d in others), 'the other drawings are untouched by one refusal'


def test_L2_writer_failure_recorded_during_authoring_still_removes_drawings(corpus):
    root, prefix, mod = corpus
    run_case(corpus)
    assert any((root / 'native/libredwg').glob('blocks_*'))
    rows = run_case(corpus, mode='error', force=True)
    assert rows and all(r['status'] == 'refused' for r in rows)
    assert not list((root / 'native/libredwg').glob('blocks_*')), 'the authoring failure removes every drawing and sidecar'


def test_L3_unexpected_authoring_exception_stops_the_run_without_wrapping(corpus, monkeypatch, tmp_path):
    root, prefix, mod = corpus
    destinations, before, prior_results, prior_obs = prepare_published_run(corpus)
    previous = rows_by_file(json.loads(prior_results))

    def broken(*args, **kwargs):
        raise KeyError(f'synthetic authoring bug at {root}/results/scratch/x')
    monkeypatch.setattr(mod, 'author_group', broken)
    with pytest.raises(RuntimeError) as stopped:
        mod.main(intent_id='background_blocks', force=True, root=root)
    message = str(stopped.value)
    assert 'synthetic authoring bug' in message, 'L3/L4: the exception names the original cause'
    assert 'native/libredwg/blocks_' in message, 'L4: the exception names the drawing'
    assert 'unclassified' not in message, 'L3: no longer wrapped as WriterFailure unclassified'
    assert str(root) not in message and str(tmp_path) not in message
    assert snapshot(root) == before, 'L3/L4: no published drawing or sidecar is deleted or changed'
    assert (root / 'results/native_libredwg_checks.json').read_bytes() != prior_results, 'L4: checks file is written'
    assert rows_by_file(read_json(root / 'results/native_libredwg_checks.json')) == previous, \
        'L4: previous rows of every planned file are kept'
    assert (root / 'results/native_libredwg_observations.json').read_bytes() != prior_obs, 'L4: observations are written'


def test_L3_writer_failure_in_authoring_is_still_a_drawing_refusal(corpus, monkeypatch):
    root, prefix, mod = corpus
    from generators.authoring_libredwg import WriterFailure
    run_case(corpus)
    real = mod.author_group

    def author(launcher, prefix_, staging, topic, version, *args, **kwargs):
        if version == '2000':
            raise WriterFailure('unclassified', 'LibreDWG run failed: synthetic writer failure')
        return real(launcher, prefix_, staging, topic, version, *args, **kwargs)
    monkeypatch.setattr(mod, 'author_group', author)
    mod.main(intent_id='background_blocks', force=True, root=root)
    rows = read_json(root / 'results/native_libredwg_checks.json')
    failed = [r for r in rows if '_2000_' in r['file']]
    assert failed and all(r['status'] == 'refused' for r in failed)
    assert not list((root / 'native/libredwg').glob('blocks_2000_*'))
    assert any('_2018_' in r['file'] and r['status'] != 'refused' for r in rows)


def test_L3_tool_hang_still_gets_one_retry(corpus, monkeypatch):
    root, prefix, mod = corpus
    from generators.authoring_libredwg import WriterFailure
    real = mod.author_group
    calls = []

    def author(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise WriterFailure('tool_hang', HANG)
        return real(*args, **kwargs)
    monkeypatch.setattr(mod, 'author_group', author)
    rows = run_case(corpus)
    assert rows and not any(r['status'] == 'refused' for r in rows), 'the retry after one tool_hang succeeds'
    assert len(calls) > 6


# ------------------------------------------------------------------------------------------------- X1

CROSS_INTENT = 'synthetic_probe'


def cross_case(tmp_path, monkeypatch, names=('a_2000', 'b_2000', 'c_2000'), fmt='DWG', previous_marker=True):
    """A temporary repository whose planner reports every output as a rescore, with fake adapters."""
    from generators import run_cross
    from checker import scoring
    root = tmp_path / 'repo'
    (root / 'native/ezdxf').mkdir(parents=True)
    (root / 'cross/ezdxf__oda').mkdir(parents=True)
    (root / 'results').mkdir()
    (root / 'intent').mkdir()
    put_json(root / 'intent' / (CROSS_INTENT + '.json'), {
        'intent_id': CROSS_INTENT, 'representation_id': 'default', 'expected': [
            {'id': 'probe.text', 'versions': ['AC1015', 'AC1032'], 'value': 'EXPECTED', 'tolerance': 0,
             'selector': {'kind': 'feature_attr', 'name': 'PROBE', 'table': 'TEXT', 'attr': 'text'}}]})
    monkeypatch.setattr(scoring, 'stamp', lambda *args, **kwargs: 'synthetic stamp')
    side = {'intent_id': CROSS_INTENT, 'content_digest': 'a' * 64, 'program': 'ezdxf'}
    jobs, prior = [], []
    for name in names:
        dest = root / 'cross/ezdxf__oda' / (name + '.' + fmt.lower())
        dest.write_bytes(b'AC1015synthetic drawing ' + name.encode())
        sidecar = dest.with_suffix(dest.suffix + '.provenance.json')
        sidecar.write_text(json.dumps({'synthetic': name}) + '\n')
        jobs.append((root / 'native/ezdxf' / (name + '.dxf'), dest, fmt, '2000', 'binary' if fmt == 'DWG' else 'ASCII', side))
        prior.append(dict(file=rel(root, dest), intent_id=CROSS_INTENT, field='probe.text', status='same',
                          expected='EXPECTED', actual='EXPECTED', tolerance=0, detail='', converter='oda x',
                          reader='ezdxf', prior_run=True))
    put_json(root / 'results/cross_ezdxf__oda_checks.json', prior)
    monkeypatch.setattr(run_cross, 'jobs_for', lambda *a, **k: list(jobs))
    monkeypatch.setattr(run_cross, 'plan', lambda *a, **k: dict(
        resave=[], rescore=[rel(root, j[1]) for j in jobs], carried=[], gaps=[]))
    return run_cross, root, jobs, prior


class FakeProgram:
    def __init__(self, name, build, answer):
        self.name, self.build, self.answer = name, build, answer

    def read_dwg_many(self, paths):
        return {p: self.answer(p) for p in paths}


def run_rescore(run_cross, root, answer):
    return run_cross.run_pair('ezdxf__oda', root=root, source_root=root, reader_name='oda',
                              resaver=FakeProgram('oda', 'synthetic resaver', None),
                              reader=FakeProgram('oda', 'synthetic reader', answer))


def test_X1_reader_exception_on_a_dwg_stops_the_run_and_keeps_the_drawing(tmp_path, monkeypatch):
    run_cross, root, jobs, prior = cross_case(tmp_path, monkeypatch)
    broken = jobs[1][1]
    before = {p: p.read_bytes() for j in jobs for p in (j[1], j[1].with_suffix('.dwg.provenance.json'))}
    removed = []
    monkeypatch.setattr(run_cross, 'remove_refused_output', lambda *a, **k: removed.append(a[0].name))
    written_before = (root / 'results/cross_ezdxf__oda_checks.json').read_bytes()

    def answer(path):
        if Path(path) == broken:
            raise KeyError(f'synthetic reader bug at {root}/x')
        doc = readable_doc()
        return doc
    with pytest.raises(RuntimeError) as stopped:
        run_rescore(run_cross, root, answer)
    message = str(stopped.value)
    assert rel(root, broken) in message, 'X1: the exception names the drawing'
    assert 'synthetic reader bug' in message and str(root) not in message
    assert broken.name not in removed, 'X1: remove_refused_output is not called for the failing drawing'
    assert {p: p.read_bytes() for p in before} == before, 'X1: published drawings and sidecars are untouched'
    path = root / 'results/cross_ezdxf__oda_checks.json'
    assert path.read_bytes() != written_before, 'X1: the checks file is written'
    by_file = rows_by_file(read_json(path))
    first, second, third = (rel(root, j[1]) for j in jobs)
    assert by_file[first] and not any(r.get('prior_run') for r in by_file[first]), 'X1: rows of files already rescored'
    assert by_file[second] == rows_by_file(prior)[second] and by_file[third] == rows_by_file(prior)[third], \
        'X1: previous rows of the rest'


def test_X1_stop_RuntimeError_chains_the_original_reader_exception(tmp_path, monkeypatch):
    run_cross, root, jobs, _ = cross_case(tmp_path, monkeypatch)
    original = KeyError('synthetic reader bug')

    def answer(path):
        if Path(path) == jobs[1][1]:
            raise original
        return readable_doc()
    with pytest.raises(RuntimeError) as stopped:
        run_rescore(run_cross, root, answer)
    assert stopped.value.__cause__ is original


@pytest.mark.parametrize('text', ['BricsCAD hung or did not reach the file',
                                  'ODA hung or did not reach the file: VM control failed: synthetic'])
def test_X2_reader_no_answer_changes_nothing_and_names_the_drawing(tmp_path, monkeypatch, capsys, text):
    run_cross, root, jobs, prior = cross_case(tmp_path, monkeypatch)
    hung = jobs[1][1]
    files = {p: p.read_bytes() for j in jobs for p in (j[1], j[1].with_suffix('.dwg.provenance.json'))}
    run_rescore(run_cross, root, lambda p: text if Path(p) == hung else readable_doc())
    assert {p: (p.read_bytes() if p.exists() else None) for p in files} == files, \
        'X2: published drawings and sidecars are unchanged'
    rows = rows_by_file(read_json(root / 'results/cross_ezdxf__oda_checks.json'))
    assert rows[rel(root, hung)] == rows_by_file(prior)[rel(root, hung)], 'X2: the previous rows stay'
    assert not any(r['status'] == 'refused' for v in rows.values() for r in v), 'X2: no refused row is written'
    out = capsys.readouterr().out
    assert any(rel(root, hung) in line for line in out.splitlines()), 'X2: a printed line names the drawing'
    assert not any(rel(root, jobs[0][1]) in line and 'hung' in line for line in out.splitlines())


def test_X1_reader_refusal_string_still_removes_the_drawing(tmp_path, monkeypatch):
    run_cross, root, jobs, _ = cross_case(tmp_path, monkeypatch)
    broken = jobs[1][1]
    run_rescore(run_cross, root, lambda p: 'synthetic reader refusal' if Path(p) == broken else readable_doc())
    assert not broken.exists() and not broken.with_suffix('.dwg.provenance.json').exists()
    assert jobs[0][1].exists() and jobs[2][1].exists()
    rows = rows_by_file(read_json(root / 'results/cross_ezdxf__oda_checks.json'))
    assert rows[rel(root, broken)][0]['status'] == 'refused'


def test_X1_ezdxf_readfile_exception_on_a_dxf_is_still_a_refused_row(tmp_path, monkeypatch):
    run_cross, root, jobs, _ = cross_case(tmp_path, monkeypatch, fmt='DXF')
    for _, dest, *_ in jobs:
        dest.write_bytes(b'this is not a drawing exchange file')
    run_rescore(run_cross, root, lambda p: pytest.fail('the DXF path never asks the DWG reader'))
    rows = rows_by_file(read_json(root / 'results/cross_ezdxf__oda_checks.json'))
    assert all(r[0]['status'] == 'refused' for r in rows.values()) and len(rows) == 3
    assert not any(j[1].exists() for j in jobs), 'a refused DXF still removes its drawing'


# ------------------------------------------------------------------------------------------------- D1

def virsh_case(root, attempts=('refused', 'no answer'), autocad_message=VIRSH_MESSAGE):
    name = 'native/libredwg/probe_2000_binary.dwg'
    drawing = root / name
    drawing.parent.mkdir(parents=True, exist_ok=True)
    drawing.write_bytes(b'AC1015synthetic drawing')
    refusals = [{'reader': 'oda synthetic', 'message': 'synthetic ODA refusal'},
                {'reader': 'bricscad synthetic', 'message': 'synthetic BricsCAD refusal'},
                {'reader': 'autocad synthetic LT', 'message': autocad_message}]
    meta = dict(intent_id='synthetic_probe', representation_id='synthetic_probe_2000_binary_dwg',
                program='libredwg', build='synthetic-build', format='DWG', version='2000', encoding='binary',
                made_by=dict(script='generators/run_libredwg.py', input_digest=hashlib.sha256(b'synthetic-input').hexdigest()),
                ezdxf_based=False, content_digest=hashlib.sha256(drawing.read_bytes()).hexdigest(),
                digest_reader='sha256 file bytes', independent_readers_refused=refusals,
                independent_readers_not_tried=[], autocad_attempts=list(attempts))
    side = root / (name + '.provenance.json')
    put_json(side, meta)
    rows = [dict(file=name, intent_id='synthetic_probe', field='open', reader='ezdxf synthetic',
                 converter=r['reader'], status='refused', detail=r['message']) for r in refusals]
    rows.append(dict(file='native/libredwg/other_2007_binary.dwg', field='open', reader='ezdxf synthetic',
                     converter='oda synthetic', status='refused', detail=VIRSH_MESSAGE.replace('autocad', 'other')))
    result = root / 'results/native_libredwg_checks.json'
    put_json(result, rows)
    return drawing, side, result, meta, rows


def migrate(root):
    from generators import run_libredwg as mod
    return mod.reclassify_hangs(root)


@pytest.mark.parametrize('attempts,after', [
    (['refused', 'no answer'], ['no answer', 'no answer']),
    (['no answer', 'refused'], ['no answer', 'no answer']),
], ids=['refused_then_no_answer', 'no_answer_then_refused'])
def test_D1_virsh_refusal_becomes_not_tried(tmp_path, attempts, after):
    drawing, side, result, meta, rows = virsh_case(tmp_path, attempts)
    drawing_bytes = drawing.read_bytes()
    changed = migrate(tmp_path)
    assert set(changed) == {side.relative_to(tmp_path).as_posix(), result.relative_to(tmp_path).as_posix()}
    updated = read_json(side)
    assert readers(updated['independent_readers_refused']) == ['oda synthetic', 'bricscad synthetic'], \
        'D1: the reader leaves independent_readers_refused'
    assert updated['independent_readers_not_tried'] == ['autocad synthetic LT'], 'D1: and enters independent_readers_not_tried'
    assert updated['autocad_attempts'] == after, 'D1: the first refused attempt becomes no answer'
    assert read_json(result) == rows[:2] + rows[3:], 'D1: only the matched refused row of this file is removed'
    assert drawing.read_bytes() == drawing_bytes
    expected = dict(meta, independent_readers_refused=meta['independent_readers_refused'][:2],
                    independent_readers_not_tried=['autocad synthetic LT'], autocad_attempts=after)
    assert updated == expected


def test_D1_remaining_refused_attempt_raises_an_error_naming_the_file(tmp_path):
    virsh_case(tmp_path, ['refused', 'refused'])
    with pytest.raises(Exception, match='probe_2000_binary.dwg'):
        migrate(tmp_path)


def test_D1_error_leaves_every_sidecar_and_the_results_file_unchanged(tmp_path):
    """The migration validates every file before it writes any: a bad file blocks the whole migration."""
    good, good_side, result, _, rows = virsh_case(tmp_path, ['refused', 'no answer'])
    bad_name = 'native/libredwg/zzz_2000_binary.dwg'
    bad_side = tmp_path / (bad_name + '.provenance.json')
    bad_meta = read_json(good_side)
    bad_meta['autocad_attempts'] = ['refused', 'refused']
    (tmp_path / bad_name).write_bytes(b'AC1015synthetic drawing')
    put_json(bad_side, bad_meta)
    put_json(result, rows + [dict(r, file=bad_name) for r in rows[:3]])
    assert good_side.name < bad_side.name, 'fixture: the migratable file sorts before the bad one'
    before = [p.read_bytes() for p in (good_side, bad_side, result)]
    with pytest.raises(Exception, match='zzz_2000_binary.dwg'):
        migrate(tmp_path)
    assert [p.read_bytes() for p in (good_side, bad_side, result)] == before, \
        'D1: nothing is written when any file raises'


def test_D1_is_idempotent(tmp_path):
    drawing, side, result, _, _ = virsh_case(tmp_path)
    migrate(tmp_path)
    before = [p.read_bytes() for p in (drawing, side, result)]
    assert migrate(tmp_path) == []
    assert [p.read_bytes() for p in (drawing, side, result)] == before


@pytest.mark.parametrize('message,attempts', [
    (DIALOG, ['refused', 'refused']),
    (DIALOG, ['refused', 'no answer']),
    (OTHER_MESSAGE, ['refused', 'refused']),
    ("RuntimeError: Command '['virsh'", ['refused', 'refused']),
], ids=['autocad_dialog', 'autocad_dialog_with_no_answer', 'non_virsh_called_process', 'other_exception_type'])
def test_D1_a_refusal_autocad_truly_gave_is_not_reclassified(tmp_path, message, attempts):
    drawing, side, result, _, _ = virsh_case(tmp_path, attempts, autocad_message=message)
    before = [p.read_bytes() for p in (drawing, side, result)]
    assert migrate(tmp_path) == []
    assert [p.read_bytes() for p in (drawing, side, result)] == before


def test_D1_normal_run_migrates_virsh_refusals_at_startup(tmp_path, monkeypatch):
    _, side, _, _, _ = virsh_case(tmp_path)
    from generators import run_libredwg as mod
    monkeypatch.setattr(mod, 'topics', lambda *args: {})

    class Stop(Exception):
        pass

    def installation():
        raise Stop()
    monkeypatch.setattr(mod, 'installation', installation)
    with pytest.raises(Stop):
        mod.main(root=tmp_path, launcher=object())
    updated = read_json(side)
    assert updated['independent_readers_not_tried'] == ['autocad synthetic LT']
    assert updated['autocad_attempts'] == ['no answer', 'no answer']


# ------------------------------------------------------------------------------------------------- D2

def require_git_history():
    """Tests that read history need the repository's .git; a source archive has none."""
    if not (ROOT / '.git').exists():
        pytest.skip('repository has no .git (source archive): this test reads git history')


def git_show(spec):
    require_git_history()
    return subprocess.run(['git', '-C', str(ROOT), 'show', spec], capture_output=True, text=True, check=True).stdout


def real_data_copy(tmp_path, programs=('libredwg', 'autocad', 'bricscad', 'cadcraft')):
    """Copies of the release sidecars and native results; drawings are read-only links to the real files."""
    root = tmp_path / 'release'
    for program in programs:
        folder = root / 'native' / program
        folder.mkdir(parents=True)
        for path in (ROOT / 'native' / program).iterdir():
            if path.name.endswith('.provenance.json'):
                shutil.copyfile(path, folder / path.name)
            elif path.suffix in ('.dxf', '.dwg'):
                (folder / path.name).symlink_to(path)
        (root / 'results').mkdir(exist_ok=True)
        for suffix in ('_checks.json', '_checks.scores.json', '_observations.json'):
            source = ROOT / 'results' / f'native_{program}{suffix}'
            if source.exists():
                shutil.copyfile(source, root / 'results' / source.name)
    return root


def test_D2_real_data_plots_2007_binary_is_reclassified_and_nothing_else_changes(tmp_path):
    require_git_history()
    root = real_data_copy(tmp_path, programs=('libredwg',))
    target = 'native/libredwg/plots_2007_binary.dwg'
    # The correction is committed in the worktree, so the defect is seeded from the base commit.
    (root / (target + '.provenance.json')).write_text(git_show('0a62cd39:' + target + '.provenance.json'))
    (root / 'results/native_libredwg_checks.json').write_text(git_show('0a62cd39:results/native_libredwg_checks.json'))
    originals = {p.name: p.read_bytes() for p in (root / 'native/libredwg').glob('*.provenance.json')}
    original_rows = read_json(root / 'results/native_libredwg_checks.json')
    assert 'virsh' in originals['plots_2007_binary.dwg.provenance.json'].decode(), 'fixture: release data has the defect'
    migrate(root)
    meta = read_json(root / (target + '.provenance.json'))
    assert meta['autocad_attempts'] == ['no answer', 'no answer']
    assert [r for r in meta['independent_readers_not_tried'] if r.startswith('autocad ')] != []
    assert not [e for e in meta.get('independent_readers_refused', []) if e['reader'].startswith('autocad ')]
    assert 'virsh' not in json.dumps(meta)
    rows = read_json(root / 'results/native_libredwg_checks.json')
    assert not [r for r in rows if r['file'] == target and (r.get('converter') or '').startswith('autocad ')]
    expected = [r for r in original_rows if not (r['file'] == target and (r.get('converter') or '').startswith('autocad '))]
    assert rows == expected, 'D2: no other file\'s rows change'
    for path in (root / 'native/libredwg').glob('*.provenance.json'):
        if path.name != 'plots_2007_binary.dwg.provenance.json':
            assert path.read_bytes() == originals[path.name], f'D2: {path.name} must not change'
