"""Contracts A1 to A9: AutoCAD LT reads a LibreDWG DWG in several separate sessions.

Every CAD program is a fake. A published AutoCAD refusal must mean every attempt refused,
and the sidecar records the class of each attempt. Expected values are literals.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import ezdxf
import pytest

from test_hang_round import retry_case
from test_reader_requirements6 import reader_case
from test_run_libredwg import corpus, put_json, read_json, run_case

ROOT = Path(__file__).resolve().parents[1]
SETTING = 'autocad_read_attempts'
READER = 'autocad synthetic LT'
ODA_ENTRY = {'reader': 'oda synthetic ODA', 'message': 'ODA refuses synthetic input'}
BRICS_ENTRY = {'reader': 'bricscad synthetic BricsCAD', 'message': 'BricsCAD refuses synthetic input'}
HANG = 'AutoCAD hung or did not reach the file: AutoCAD did not run the batch script'
FIRST = 'AutoCAD LT Message: first synthetic refusal'
SECOND = 'AutoCAD LT Message: second synthetic refusal'
OPEN = ('open', None)
BADFILE = ('badfile', None)
NO_ANSWER = ('refuse', HANG)
RAISE = ('raise', 'synthetic launch failure')
RAISE_VIRSH = ('raise', subprocess.CalledProcessError(1, ['virsh', '-c', 'qemu:///system', 'list']))


def refuse(message):
    return ('refuse', message)


def set_attempts(monkeypatch, value):
    from programs.settings import SETTINGS
    if value == 'absent':
        monkeypatch.delitem(SETTINGS, SETTING, raising=False)
    else:
        monkeypatch.setitem(SETTINGS, SETTING, value)


def install_auto(monkeypatch, mod, adapters, script):
    """Fake AutoCAD LT. Each save_many call is one launch and consumes one scripted step."""
    launches = []

    class Auto:
        build = 'synthetic LT'

        def save_many(self, jobs):
            launches.append(list(jobs))
            index = len(launches) - 1
            kind, text = script[index] if index < len(script) else ('refuse', 'unscripted extra launch')
            results = {}
            for source, output, fmt, version, encoding in jobs:
                assert (fmt, version, encoding) == ('DXF', '2018', 'ASCII')
                if kind == 'raise':
                    raise (text if isinstance(text, BaseException) else RuntimeError(text))
                if kind == 'open':
                    doc = ezdxf.new('R2018')
                    doc.modelspace().add_text('EXPECTED', dxfattribs={'layer': 'PROBE'})
                    doc.saveas(output)
                    results[output] = None
                elif kind == 'badfile':
                    Path(output).write_bytes(b'this is not a drawing exchange file')
                    results[output] = None
                else:
                    results[output] = text
            return results
    monkeypatch.setattr(mod, 'AutoCad', Auto)
    monkeypatch.setattr(adapters, 'AutoCad', Auto)
    return launches


def readable_doc():
    doc = ezdxf.new('R2018')
    doc.modelspace().add_text('EXPECTED', dxfattribs={'layer': 'PROBE'})
    return doc


def sidecar_of(dest):
    return read_json(dest.with_suffix('.dwg.provenance.json'))


def score(case, script, attempts, monkeypatch, with_autocad=True, rebuild=True, self_doc=None, source=None):
    mod, adapters, src, dest, scratch, intent, _ = case
    launches = install_auto(monkeypatch, mod, adapters, script)
    set_attempts(monkeypatch, attempts)
    rows, _ = mod.score_file(src if source is None else source, dest, intent, 'b' * 64, mod.Oda(), rebuild,
                             False, scratch, self_doc, None, with_autocad=with_autocad)
    return rows, sidecar_of(dest), launches


def readers(entries):
    return [entry['reader'] for entry in entries]


SCENARIOS = [
    # id, script, N, launches, attempts, outcome, first refusal message
    ('open_first', [OPEN], 2, 1, ['opened'], 'opened', None),
    ('refuse_then_open', [refuse(FIRST), OPEN], 2, 2, ['refused', 'opened'], 'opened', None),
    ('refuse_twice', [refuse(FIRST), refuse(SECOND)], 2, 2, ['refused', 'refused'], 'refused', FIRST),
    ('refuse_then_no_answer', [refuse(FIRST), NO_ANSWER], 2, 2, ['refused', 'no answer'], 'refused', FIRST),
    ('no_answer_then_refuse', [NO_ANSWER, refuse(SECOND)], 2, 2, ['no answer', 'refused'], 'refused', SECOND),
    ('no_answer_then_open', [NO_ANSWER, OPEN], 2, 2, ['no answer', 'opened'], 'opened', None),
    ('no_answer_twice', [NO_ANSWER, NO_ANSWER], 2, 2, ['no answer', 'no answer'], 'untried', None),
    ('n1_open', [OPEN], 1, 1, ['opened'], 'opened', None),
    ('n1_refuse', [refuse(FIRST), OPEN], 1, 1, ['refused'], 'refused', FIRST),
    ('n1_no_answer', [NO_ANSWER, OPEN], 1, 1, ['no answer'], 'untried', None),
    ('n3_open_on_third', [refuse(FIRST), refuse(SECOND), OPEN], 3, 3, ['refused', 'refused', 'opened'], 'opened', None),
    ('n3_stops_at_first_open', [OPEN, refuse(FIRST), refuse(SECOND)], 3, 1, ['opened'], 'opened', None),
    ('n3_all_refuse', [refuse(FIRST), refuse(SECOND), refuse(SECOND)], 3, 3, ['refused'] * 3, 'refused', FIRST),
    ('n3_mixed_no_open', [refuse(FIRST), NO_ANSWER, refuse(SECOND)], 3, 3,
     ['refused', 'no answer', 'refused'], 'refused', FIRST),
    ('n3_all_no_answer', [NO_ANSWER] * 3, 3, 3, ['no answer'] * 3, 'untried', None),
    ('default_when_absent_is_two', [refuse(FIRST), refuse(SECOND), OPEN], 'absent', 2,
     ['refused', 'refused'], 'refused', FIRST),
    ('unreadable_saved_dxf_then_open', [BADFILE, OPEN], 2, 2, ['refused', 'opened'], 'opened', None),
    ('virsh_failure_is_no_answer', [RAISE_VIRSH, RAISE_VIRSH], 2, 2,
     ['no answer', 'no answer'], 'untried', None),
]


@pytest.mark.parametrize('name,script,attempts,launches,classes,outcome,message',
                         SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_A1_A2_A3_attempts_classes_and_file_outcome(reader_case, monkeypatch, name, script, attempts,
                                                    launches, classes, outcome, message):
    """A1 counts launches, A2 classes each attempt, A3 sets the outcome of the file and its sidecar."""
    mod, _, source, _, _, _, _ = reader_case
    rows, meta, log = score(reader_case, script, attempts, monkeypatch)
    assert len(log) == launches, 'A1: one separate launch per attempt, stopping at the first open'
    assert all(len(jobs) == 1 and jobs[0][0] == source for jobs in log), 'A1: each launch reads this one file'
    assert meta['autocad_attempts'] == classes, 'A2/A4: the class of each attempt in order'
    if outcome == 'opened':
        assert meta['scored_through'] == READER
        assert meta['independent_readers_refused'] == [ODA_ENTRY, BRICS_ENTRY], 'A3: no AutoCAD refusal entry'
        assert meta['independent_readers_not_tried'] == []
        assert rows and all(row['converter'] == READER and row['status'] != 'refused' for row in rows)
    elif outcome == 'refused':
        assert meta['independent_readers_refused'] == [ODA_ENTRY, BRICS_ENTRY, {'reader': READER, 'message': message}]
        assert meta['independent_readers_not_tried'] == []
        assert 'scored_through' not in meta
        assert [row['converter'] for row in rows] == ['oda synthetic ODA', 'bricscad synthetic BricsCAD', READER]
        assert [row['status'] for row in rows] == ['refused'] * 3
        assert rows[2]['detail'] == message
    else:
        assert meta['independent_readers_refused'] == [ODA_ENTRY, BRICS_ENTRY]
        assert meta['independent_readers_not_tried'] == [READER]
        assert 'scored_through' not in meta
        assert [row['converter'] for row in rows] == ['oda synthetic ODA', 'bricscad synthetic BricsCAD']


@pytest.mark.parametrize('script', [[RAISE, RAISE], [RAISE, OPEN]], ids=['exception_propagates', 'exception_then_open_propagates'])
def test_A1_non_virsh_exception_from_the_adapter_propagates(reader_case, monkeypatch, script):
    """A non-virsh exception from AutoCad.save_many is a harness failure: it leaves score_file, never a refusal."""
    with pytest.raises(RuntimeError, match='synthetic launch failure'):
        score(reader_case, script, 2, monkeypatch)


def test_A2_unreadable_saved_dxf_is_refused(reader_case, monkeypatch):
    """A2 classes an ezdxf read failure of the saved DXF as refused and records a message for it."""
    rows, meta, log = score(reader_case, [BADFILE], 1, monkeypatch)
    assert len(log) == 1 and meta['autocad_attempts'] == ['refused']
    entry = meta['independent_readers_refused'][-1]
    assert entry['reader'] == READER and isinstance(entry['message'], str) and entry['message']
    assert meta['independent_readers_not_tried'] == []
    assert rows[-1]['status'] == 'refused' and rows[-1]['converter'] == READER


def test_A3_refusal_message_is_the_first_refused_attempt_not_a_later_one(reader_case, monkeypatch):
    """A3 keeps the message of the first refused attempt even when later attempts refuse differently."""
    _, meta, _ = score(reader_case, [NO_ANSWER, refuse(FIRST), refuse(SECOND)], 3, monkeypatch)
    assert meta['autocad_attempts'] == ['no answer', 'refused', 'refused']
    assert meta['independent_readers_refused'][-1] == {'reader': READER, 'message': FIRST}


@pytest.mark.parametrize('bad', [0, -1, True, False, 1.5, 2.0, '2', None, [2], {'n': 2}],
                         ids=['zero', 'negative', 'true', 'false', 'float', 'whole_float', 'string', 'none', 'list', 'dict'])
def test_A5_invalid_setting_raises_before_any_launch(reader_case, monkeypatch, bad):
    """A5 rejects every value that is not an int of at least 1, naming the setting, before a launch."""
    mod, adapters, source, dest, scratch, intent, _ = reader_case
    launches = install_auto(monkeypatch, mod, adapters, [OPEN] * 5)
    set_attempts(monkeypatch, bad)
    with pytest.raises(ValueError, match=SETTING):
        mod.score_file(source, dest, intent, 'b' * 64, mod.Oda(), True, False, scratch, with_autocad=True)
    assert launches == [], 'A5: the setting is checked before AutoCAD starts'


@pytest.mark.parametrize('good,expected_launches', [(1, 1), (2, 2), (3, 3), (5, 5)])
def test_A5_valid_setting_values_set_the_attempt_limit(reader_case, monkeypatch, good, expected_launches):
    """A5 accepts any int of at least 1 and A1 uses it as the attempt limit."""
    _, meta, log = score(reader_case, [refuse(FIRST)] * 6, good, monkeypatch)
    assert len(log) == expected_launches
    assert meta['autocad_attempts'] == ['refused'] * expected_launches


def test_A5_n1_matches_todays_behavior_plus_one_entry(reader_case, monkeypatch):
    """A5 with N = 1: a single refusal is published as the refusal, with a one-entry record."""
    rows, meta, log = score(reader_case, [refuse(FIRST), OPEN], 1, monkeypatch)
    assert len(log) == 1
    assert meta['independent_readers_refused'][-1] == {'reader': READER, 'message': FIRST}
    assert meta['autocad_attempts'] == ['refused'] and len(rows) == 3


# A4: the key is absent whenever AutoCAD is not tried.

def oda_reads(monkeypatch, mod):
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', lambda self, paths: {p: readable_doc() for p in paths})


def brics_reads(monkeypatch, mod):
    monkeypatch.setattr(mod.BricsCad, 'read_dwg_many', lambda self, paths: {p: readable_doc() for p in paths})


def stale_sidecar(**fields):
    """A complete, schema-valid LibreDWG DWG sidecar (shape of a real published one) for planting stale state."""
    meta = {
        'intent_id': 'background_blocks', 'representation_id': 'reference_1', 'program': 'libredwg',
        'build': 'synthetic build', 'format': 'DWG', 'version': '2000', 'encoding': 'binary',
        'made_by': {'script': 'generators/run_libredwg.py', 'input_digest': 'b' * 64},
        'content_digest': 'x', 'ezdxf_based': False,
    }
    meta.update(fields)
    return meta


@pytest.mark.parametrize('rebuild', [True, False], ids=['rebuild', 'rescore'])
def test_A4_key_absent_when_oda_reads_the_file(reader_case, monkeypatch, rebuild):
    """A4: AutoCAD is never tried for a file ODA reads, so the sidecar has no attempts key."""
    mod, adapters, source, dest, _, _, _ = reader_case
    oda_reads(monkeypatch, mod)
    if not rebuild:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
        put_json(dest.with_suffix('.dwg.provenance.json'), stale_sidecar(autocad_attempts=['refused']))
    _, meta, log = score(reader_case, [OPEN], 2, monkeypatch, rebuild=rebuild, source=dest if not rebuild else None)
    assert log == []
    assert 'autocad_attempts' not in meta


@pytest.mark.parametrize('rebuild', [True, False], ids=['rebuild', 'rescore'])
def test_A4_key_absent_when_bricscad_reads_the_file(reader_case, monkeypatch, rebuild):
    """A4: AutoCAD is never tried for a file BricsCAD reads, so the sidecar has no attempts key."""
    mod, adapters, source, dest, _, _, _ = reader_case
    brics_reads(monkeypatch, mod)
    if not rebuild:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
        put_json(dest.with_suffix('.dwg.provenance.json'), stale_sidecar(autocad_attempts=['refused']))
    _, meta, log = score(reader_case, [OPEN], 2, monkeypatch, rebuild=rebuild, source=dest if not rebuild else None)
    assert log == []
    assert 'autocad_attempts' not in meta


def test_A4_key_absent_without_with_autocad_on_the_early_return_path(reader_case, monkeypatch):
    """A4: without --with-autocad AutoCAD is untried and no attempts key is written."""
    _, meta, log = score(reader_case, [OPEN], 2, monkeypatch, with_autocad=False)
    assert log == []
    assert meta['independent_readers_not_tried'] == [READER]
    assert 'autocad_attempts' not in meta


def test_A4_key_absent_without_with_autocad_on_the_rebuild_path(reader_case, monkeypatch):
    """A4: the rebuild path (self-read digest) also omits the key when AutoCAD is not enabled."""
    _, meta, log = score(reader_case, [OPEN], 2, monkeypatch, with_autocad=False, self_doc=readable_doc())
    assert log == []
    assert meta['independent_readers_not_tried'] == [READER]
    assert 'autocad_attempts' not in meta


# A4: every sidecar write path records the attempts when AutoCAD was tried.

def test_A4_early_return_path_records_attempts(reader_case, monkeypatch):
    """A4: the early-return refusal path (no self-read) writes the attempt classes."""
    _, meta, _ = score(reader_case, [refuse(FIRST), NO_ANSWER], 2, monkeypatch)
    assert meta['autocad_attempts'] == ['refused', 'no answer']
    assert meta['digest_reader'] == 'sha256 file bytes'


@pytest.mark.parametrize('script,classes', [
    ([refuse(FIRST), refuse(SECOND)], ['refused', 'refused']),
    ([NO_ANSWER, NO_ANSWER], ['no answer', 'no answer']),
    ([refuse(FIRST), NO_ANSWER], ['refused', 'no answer']),
])
def test_A4_rebuild_path_records_attempts_when_all_readers_refuse(reader_case, monkeypatch, script, classes):
    """A4: the rebuild path with a self-read digest writes the attempt classes."""
    _, meta, _ = score(reader_case, script, 2, monkeypatch, self_doc=readable_doc())
    assert meta['autocad_attempts'] == classes
    assert meta['digest_reader'] == 'libredwg synthetic writer (self-read)'


def test_A4_rebuild_path_records_attempts_when_autocad_opens(reader_case, monkeypatch):
    """A4: the rebuild path writes the attempt classes with the AutoCAD read as the digest reader."""
    _, meta, log = score(reader_case, [refuse(FIRST), OPEN], 2, monkeypatch, self_doc=readable_doc())
    assert len(log) == 2
    assert meta['autocad_attempts'] == ['refused', 'opened']
    assert meta['scored_through'] == READER and meta['digest_reader'] == READER


def rescore_case(case, monkeypatch, stale):
    """Publish a sidecar, then plant a stale attempts record so a re-score has something to replace."""
    mod, _, source, dest, _, _, _ = case
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(source.read_bytes())
    meta = stale_sidecar(digest_reader='sha256 file bytes', independent_readers_refused=[],
                         independent_readers_not_tried=[])
    if stale is not None:
        meta['autocad_attempts'] = stale
    put_json(dest.with_suffix('.dwg.provenance.json'), meta)
    return dest


def test_A4_rescore_path_records_attempts_when_autocad_opens(reader_case, monkeypatch):
    """A4: a re-score (not rebuild) that reads through AutoCAD replaces the stored attempts."""
    dest = rescore_case(reader_case, monkeypatch, ['refused', 'refused'])
    _, meta, log = score(reader_case, [refuse(FIRST), OPEN], 2, monkeypatch, rebuild=False, source=dest)
    assert len(log) == 2
    assert meta['autocad_attempts'] == ['refused', 'opened']
    assert meta['scored_through'] == READER


def test_A4_rescore_path_records_attempts_when_autocad_refuses(reader_case, monkeypatch):
    """A4: a re-score (not rebuild) where AutoCAD refuses every attempt stores the new attempts."""
    dest = rescore_case(reader_case, monkeypatch, None)
    _, meta, _ = score(reader_case, [refuse(FIRST), refuse(SECOND)], 2, monkeypatch, rebuild=False,
                       source=dest, self_doc=readable_doc())
    assert meta['autocad_attempts'] == ['refused', 'refused']
    assert meta['independent_readers_refused'][-1] == {'reader': READER, 'message': FIRST}
    assert 'scored_through' not in meta


def test_A4_rescore_path_records_attempts_when_autocad_gives_no_answer(reader_case, monkeypatch):
    """A4: a re-score where every attempt hangs records the classes and leaves AutoCAD untried."""
    dest = rescore_case(reader_case, monkeypatch, ['refused'])
    _, meta, _ = score(reader_case, [NO_ANSWER, NO_ANSWER], 2, monkeypatch, rebuild=False,
                       source=dest, self_doc=readable_doc())
    assert meta['autocad_attempts'] == ['no answer', 'no answer']
    assert meta['independent_readers_not_tried'] == [READER]


def test_A4_rescore_without_autocad_removes_stale_attempts(reader_case, monkeypatch):
    """A4: a re-score that does not enable AutoCAD removes a stale attempts record."""
    dest = rescore_case(reader_case, monkeypatch, ['refused', 'refused'])
    _, meta, log = score(reader_case, [OPEN], 2, monkeypatch, with_autocad=False, rebuild=False,
                         source=dest, self_doc=readable_doc())
    assert log == []
    assert 'autocad_attempts' not in meta


# A6: the planner.

def refusal_state(mod, dest, intent, attempts, message=FIRST):
    """Rewrite the dest sidecar and rows as a published three-reader refusal with the given attempts."""
    from checker.scoring import stamp_refusal
    root = mod.R
    side = dest.with_suffix('.dwg.provenance.json')
    meta = read_json(side)
    meta['independent_readers_refused'] = [ODA_ENTRY, BRICS_ENTRY, {'reader': READER, 'message': message}]
    meta['independent_readers_not_tried'] = []
    meta.pop('scored_through', None)
    meta.pop('autocad_attempts', None)
    if attempts is not None:
        meta['autocad_attempts'] = attempts
    put_json(side, meta)
    result = root / 'results/native_libredwg_checks.json'
    rel = dest.relative_to(root).as_posix()
    kept = [row for row in read_json(result) if row['file'] != rel]
    rows = []
    for entry in meta['independent_readers_refused']:
        rows.append(dict(intent_id=intent['intent_id'], file=rel, field='open', reader='ezdxf ' + ezdxf.__version__,
                         converter=entry['reader'], status='refused', expected=None, actual=None,
                         tolerance=0, detail=entry['message']))
    stamp_refusal(rows, mod.inputs(root, intent['intent_id'], 'probe'), mod.LibreDwg.build)
    put_json(result, rows + kept)
    return rel


@pytest.mark.parametrize('stored,n,expected', [
    (None, 'absent', 'rescore'),
    (None, 2, 'rescore'),
    (None, 1, 'rescore'),
    ([], 2, 'rescore'),
    (['refused'], 2, 'rescore'),
    (['refused'], 3, 'rescore'),
    (['refused', 'refused'], 3, 'rescore'),
    (['refused', 'refused'], 2, 'carried'),
    (['refused', 'refused'], 'absent', 'carried'),
    (['refused'], 1, 'carried'),
    (['refused', 'refused', 'refused'], 3, 'carried'),
    (['refused', 'refused', 'refused'], 2, 'carried'),
])
def test_A6_stale_autocad_refusal_is_rescored_with_autocad(reader_case, monkeypatch, stored, n, expected):
    """A6: with AutoCAD enabled, a refusal whose attempts are absent or fewer than N needs a re-score."""
    mod, dest, sibling, intent = retry_case(reader_case, monkeypatch, READER)
    rel = refusal_state(mod, dest, intent, stored)
    set_attempts(monkeypatch, n)
    work = mod.plan(root=mod.R, with_autocad=True)
    other = sibling.relative_to(mod.R).as_posix()
    assert work['resave'] == []
    assert work['rescore'] == ([rel] if expected == 'rescore' else [])
    assert set(work['carried']) == ({other} if expected == 'rescore' else {rel, other})


@pytest.mark.parametrize('stored', [None, ['refused']])
def test_A6_rule_applies_only_with_autocad_enabled(reader_case, monkeypatch, stored):
    """A6: without with_autocad a short or missing attempts record does not trigger a re-score."""
    mod, dest, sibling, intent = retry_case(reader_case, monkeypatch, READER)
    rel = refusal_state(mod, dest, intent, stored)
    set_attempts(monkeypatch, 3)
    work = mod.plan(root=mod.R, with_autocad=False)
    assert work['rescore'] == [] and work['resave'] == []
    assert set(work['carried']) == {rel, sibling.relative_to(mod.R).as_posix()}


@pytest.mark.parametrize('stored', [['opened'], ['refused', 'opened']])
def test_A6_file_read_through_autocad_is_not_rescored(reader_case, monkeypatch, stored):
    """A6: a DWG read through AutoCAD with an attempts record is carried, even when the record is short.
    A read with no record at all is re-scored under A6b (tests/test_autocad_retry_a6b.py)."""
    mod, dest, sibling, intent = retry_case(reader_case, monkeypatch, READER)
    rel = refusal_state(mod, dest, intent, ['refused', 'refused', 'refused'])
    side = sibling.with_suffix('.dwg.provenance.json')
    meta = read_json(side)
    meta.pop('autocad_attempts', None)
    if stored is not None:
        meta['autocad_attempts'] = stored
    put_json(side, meta)
    set_attempts(monkeypatch, 3)
    work = mod.plan(root=mod.R, with_autocad=True)
    other = sibling.relative_to(mod.R).as_posix()
    assert other in work['carried'] and other not in work['rescore'] + work['resave']
    assert rel in work['carried']


# A7: summary counts.

def summary_root(tmp_path, sidecars):
    rows = []
    for index, meta in enumerate(sidecars):
        name = f'native/libredwg/probe_{index}_binary.dwg'
        drawing = tmp_path / name
        drawing.parent.mkdir(parents=True, exist_ok=True)
        drawing.write_bytes(b'AC1015synthetic drawing')
        put_json(tmp_path / (name + '.provenance.json'), meta)
        rows.append({'file': name, 'field': 'open', 'status': 'refused'})
    return rows


def readthrough(attempts):
    meta = {'independent_readers_refused': [ODA_ENTRY, BRICS_ENTRY], 'independent_readers_not_tried': [],
            'scored_through': READER}
    if attempts is not None:
        meta['autocad_attempts'] = attempts
    return meta


def refused_all(attempts):
    meta = {'independent_readers_refused': [ODA_ENTRY, BRICS_ENTRY, {'reader': READER, 'message': FIRST}],
            'independent_readers_not_tried': []}
    if attempts is not None:
        meta['autocad_attempts'] = attempts
    return meta


def test_A7_summary_counts_retried_files_and_opens_on_a_retry(tmp_path):
    """A7: files retried have more than one entry; opens on a retry end in opened after another entry."""
    from generators import run_libredwg as mod
    rows = summary_root(tmp_path, [
        readthrough(['opened']),
        readthrough(['refused', 'opened']),
        refused_all(['refused', 'refused']),
        readthrough(['no answer', 'opened']),
        readthrough(['refused', 'refused', 'opened']),
        refused_all(['refused']),
        {'independent_readers_refused': [ODA_ENTRY], 'independent_readers_not_tried': [READER],
         'autocad_attempts': ['no answer']},
        {'independent_readers_refused': [], 'independent_readers_not_tried': []},
        readthrough(None),
    ])
    result = mod.summary(tmp_path, rows, 1)
    assert result['AutoCAD files retried'] == 4
    assert result['AutoCAD opens on a retry'] == 3
    assert result['cells authored'] == 9


def test_A7_summary_counts_are_zero_without_attempts(tmp_path):
    """A7: sidecars without autocad_attempts add nothing to either count."""
    from generators import run_libredwg as mod
    rows = summary_root(tmp_path, [readthrough(None), refused_all(None)])
    result = mod.summary(tmp_path, rows, 1)
    assert result['AutoCAD files retried'] == 0
    assert result['AutoCAD opens on a retry'] == 0


def test_A7_summary_keeps_the_existing_counts(tmp_path):
    """A7 adds two counts and leaves the four existing counts and their meaning in place."""
    from generators import run_libredwg as mod
    rows = summary_root(tmp_path, [refused_all(['refused', 'refused']), readthrough(['opened'])])
    result = mod.summary(tmp_path, rows, 7)
    assert result['cells authored'] == 2
    assert result['cells refused by every independent reader'] == 1
    assert result['capability gaps'] == 0 and result['unwritable formats'] == 7


@pytest.fixture
def independent_refusals(corpus, monkeypatch):
    """Both independent readers refuse every DWG, with no desktop program started."""
    from programs.adapters import BricsCad
    _, _, mod = corpus
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', lambda self, paths: {p: 'synthetic ODA refuses DWG' for p in paths})
    monkeypatch.setattr(BricsCad, 'read_dwg_many', lambda self, paths: {p: 'synthetic BricsCAD refuses DWG' for p in paths})


@pytest.mark.parametrize('retry_opens,retried,opens', [(False, 6, 0), (True, 6, 6)])
def test_A7_summary_prints_the_two_counts_with_the_existing_summary(corpus, independent_refusals, capsys,
                                                                    monkeypatch, retry_opens, retried, opens):
    """A7: the printed LibreDWG summary names both new counts next to the existing ones."""
    root, _, mod = corpus
    set_attempts(monkeypatch, 2)
    seen = {}

    class Auto:
        build = 'synthetic LT'

        def save_many(self, jobs):
            results = {}
            for source, output, fmt, version, encoding in jobs:
                seen[source] = seen.get(source, 0) + 1
                if retry_opens and seen[source] == 2:
                    readable_doc().saveas(output)
                    results[output] = None
                else:
                    results[output] = 'synthetic AutoCAD refusal'
            return results
    monkeypatch.setattr(mod, 'AutoCad', Auto)
    run_case(corpus, mode='selfread_ok')
    capsys.readouterr()
    mod.main(intent_id='background_blocks', force=True, root=root, with_autocad=True)
    text = capsys.readouterr().out
    line = next(line for line in text.splitlines() if 'cells authored' in line)
    assert f'AutoCAD files retried: {retried}' in line
    assert f'AutoCAD opens on a retry: {opens}' in line
    assert 'capability gaps: ' in line and 'unwritable formats: ' in line


# A8: the artifact checker.

NAME = 'native/libredwg/probe_2000_binary.dwg'


def checker_stubs(root, monkeypatch):
    """Stub the program runners and unrelated checks so only the sidecar rules are live."""
    import checker.derived as derived
    import checker.native_audit as audit
    import checker.native_gaps as gaps
    import checker.scoring as scoring
    from generators.libredwg import builder
    monkeypatch.setattr(derived, 'DERIVED', [])
    monkeypatch.setattr(derived, 'rebuild', lambda target: None)
    monkeypatch.setattr(scoring, 'current', lambda *args, **kwargs: True)
    monkeypatch.setattr(scoring, 'stamp', lambda *args: 'synthetic stamp')
    monkeypatch.setattr(audit, 'check_native_audits', lambda target: [])
    monkeypatch.setattr(gaps, 'check_native_gaps', lambda target: [])
    monkeypatch.setattr(builder, 'recipe_digest', lambda *args: 'a' * 64)

    def module(name, **attributes):
        stub = ModuleType('generators.' + name)
        for cls in ('AutoCad', 'BricsCad', 'CadCraft'):
            setattr(stub, cls, type(cls, (), {'name': cls.lower(), 'build': 'synthetic'}))
        for key, value in attributes.items():
            setattr(stub, key, value)
        monkeypatch.setitem(sys.modules, stub.__name__, stub)
        monkeypatch.setattr('generators.' + name, stub, raising=False)
    destination = root / NAME
    module('run_cross', PAIRS=[], ADAPTERS={}, jobs_for=lambda *a, **k: [])
    module('run_bricscad', TOPICS={}, inputs=lambda *a: 'c' * 64, _outputs=lambda *a: [])
    module('run_cadcraft', TOPICS={}, inputs=lambda *a: 'c' * 64, _outputs=lambda *a: [])
    module('run_autocad', topics=lambda target: {}, TOPICS={}, inputs=lambda *a: 'c' * 64, _outputs=lambda *a: [])
    module('run_libredwg', TOPICS={'probe': 'synthetic_probe'}, topics=lambda target: {'probe': 'synthetic_probe'},
           inputs=lambda *a: 'c' * 64, _outputs=lambda *a: [destination],
           LibreDwg=type('LibreDwg', (), {'name': 'libredwg', 'build': 'synthetic writer'}))


def plant(root, attempts, scored=False, autocad_refused=False, autocad_untried=False):
    """Write one LibreDWG DWG sidecar with its matching result rows and the shared evidence files."""
    drawing = root / NAME
    drawing.parent.mkdir(parents=True, exist_ok=True)
    drawing.write_bytes(b'AC1015synthetic drawing')
    recipe = root / 'generators/libredwg/probe.py'
    recipe.parent.mkdir(parents=True, exist_ok=True)
    recipe.write_text('# synthetic recipe\n')
    refusals = [ODA_ENTRY, BRICS_ENTRY] + ([{'reader': READER, 'message': FIRST}] if autocad_refused else [])
    meta = dict(program='libredwg', ezdxf_based=False, intent_id='synthetic_probe', build='synthetic writer',
                made_by=dict(script='generators/run_libredwg.py', input_digest='c' * 64,
                             recipe='generators/libredwg/probe.py', recipe_digest='a' * 64),
                content_digest=hashlib.sha256(drawing.read_bytes()).hexdigest(), digest_reader='sha256 file bytes',
                independent_readers_refused=refusals,
                independent_readers_not_tried=[READER] if autocad_untried else [])
    if scored:
        meta.update(scored_through=READER, digest_reader=READER)
        rows = [dict(intent_id='synthetic_probe', file=NAME, field='probe.text', reader='ezdxf synthetic',
                     converter=READER, status='same', expected='EXPECTED', actual='EXPECTED')]
    else:
        rows = [dict(intent_id='synthetic_probe', file=NAME, field='open', reader='ezdxf synthetic',
                     converter=entry['reader'], status='refused', expected=None, actual=None,
                     tolerance=0, detail=entry['message']) for entry in refusals]
    if attempts is not None:
        meta['autocad_attempts'] = attempts
    put_json(root / (NAME + '.provenance.json'), meta)
    put_json(root / 'results/native_libredwg_checks.json', rows)
    put_json(root / 'results/audits.json', [dict(errors=0, fixes=0)] * 77)
    put_json(root / 'results/checks.json', [])
    put_json(root / 'results/digest_evidence.json', [dict(equal=True, one_field_changes_digest=True)] * 13)
    (root / 'README.md').write_text('Synthetic readme\n')


def run_checker(root, monkeypatch):
    checker_stubs(root, monkeypatch)
    path = ROOT / 'checker/check_artifacts.py'
    monkeypatch.setattr(sys, 'argv', [str(path), '--no-cad'])
    namespace = {'__name__': '__main__', '__file__': str(root / 'checker/check_artifacts.py')}
    try:
        exec(compile(path.read_text(), str(path), 'exec'), namespace)
    except SystemExit as exc:
        return exc.code
    return 0


CONSISTENT = [
    dict(attempts=['opened'], scored=True),
    dict(attempts=['refused', 'opened'], scored=True),
    dict(attempts=['no answer', 'opened'], scored=True),
    dict(attempts=['refused', 'refused'], autocad_refused=True),
    dict(attempts=['refused'], autocad_refused=True),
    dict(attempts=['no answer', 'refused'], autocad_refused=True),
    dict(attempts=['refused', 'no answer', 'refused'], autocad_refused=True),
    dict(attempts=['no answer', 'no answer'], autocad_untried=True),
    dict(attempts=['no answer'], autocad_untried=True),
]
CONTRADICTIONS = [
    ('scored_last_is_refused', dict(attempts=['refused'], scored=True)),
    ('scored_last_is_no_answer', dict(attempts=['opened', 'no answer'], scored=True)),
    ('scored_opened_then_refused', dict(attempts=['opened', 'refused'], scored=True)),
    ('refusal_entry_with_opened', dict(attempts=['refused', 'opened'], autocad_refused=True)),
    ('refusal_entry_only_opened', dict(attempts=['opened'], autocad_refused=True)),
    ('refusal_entry_without_refused', dict(attempts=['no answer', 'no answer'], autocad_refused=True)),
    ('refusal_entry_empty_list', dict(attempts=[], autocad_refused=True)),
    ('not_tried_with_refused', dict(attempts=['refused', 'no answer'], autocad_untried=True)),
    ('not_tried_with_opened', dict(attempts=['no answer', 'opened'], autocad_untried=True)),
    ('not_tried_only_refused', dict(attempts=['refused'], autocad_untried=True)),
    ('unknown_class_scored', dict(attempts=['refused', 'opened', 'extra'], scored=True)),
    ('unknown_class_refusal', dict(attempts=['refused', 'maybe'], autocad_refused=True)),
    ('unknown_class_not_tried', dict(attempts=['no answer', 'timed out'], autocad_untried=True)),
    ('wrong_case_class', dict(attempts=['Refused', 'Refused'], autocad_refused=True)),
]


@pytest.mark.parametrize('state', CONSISTENT, ids=[json.dumps(s['attempts']) + ('-scored' if s.get('scored') else '-refused' if s.get('autocad_refused') else '-untried') for s in CONSISTENT])
def test_A8_consistent_sidecar_is_not_reported(tmp_path, monkeypatch, capsys, state):
    """A8: a sidecar whose attempts agree with its outcome passes the artifact check."""
    plant(tmp_path, **state)
    status = run_checker(tmp_path, monkeypatch)
    output = capsys.readouterr().out
    assert status == 0, output


@pytest.mark.parametrize('name,state', CONTRADICTIONS, ids=[c[0] for c in CONTRADICTIONS])
def test_A8_contradiction_is_reported(tmp_path, monkeypatch, capsys, name, state):
    """A8: each contradiction between autocad_attempts and the outcome is an error naming the drawing."""
    plant(tmp_path, **state)
    status = run_checker(tmp_path, monkeypatch)
    output = capsys.readouterr().out
    assert status not in (0, None), 'A8: the contradiction must fail the artifact check'
    assert NAME in output


def test_A8_baseline_fixture_without_the_key_passes(tmp_path, monkeypatch, capsys):
    """The fixture itself is a valid published sidecar, so A8 failures come from autocad_attempts alone."""
    plant(tmp_path, None, autocad_untried=True)
    assert run_checker(tmp_path, monkeypatch) == 0, capsys.readouterr().out


# A9: documentation.

def test_A9_settings_example_has_the_attempt_limit():
    """A9: settings.example.json gains autocad_read_attempts set to the integer 2."""
    settings = json.loads((ROOT / 'settings.example.json').read_text())
    assert SETTING in settings
    assert settings[SETTING] == 2 and type(settings[SETTING]) is int


def test_A9_readme_libredwg_paragraph_states_the_retry_rule():
    """A9: the README LibreDWG paragraph names separate sessions and the every-attempt refusal rule."""
    text = (ROOT / 'README.md').read_text()
    paragraphs = [p for p in re.split(r'\n\s*\n', text) if 'LibreDWG' in p and 'AutoCAD LT' in p]
    assert any('separate sessions' in p.lower() and 'every attempt' in p.lower() and 'refus' in p.lower()
               for p in paragraphs), 'A9: no LibreDWG paragraph states the retry rule'


def test_A9_readme_has_no_em_dash():
    """A9: the documentation change keeps the README free of em dashes, as the artifact check requires."""
    assert '—' not in (ROOT / 'README.md').read_text()
