"""Revision after the independent review of the AutoCAD LT retry (A5, A7, A8, A9).

Every CAD program is a fake. Expected values are literals.
"""
import json
import re
from pathlib import Path

import pytest

from test_autocad_retry import (BRICS_ENTRY, FIRST, NAME, ODA_ENTRY, READER, SETTING, plant, readthrough,
                                refused_all, run_checker, summary_root)
from test_run_libredwg import calls, corpus, put_json, run_case

ROOT = Path(__file__).resolve().parents[1]
INVALID = [0, -1, 1.5, True, '2', None]
INVALID_IDS = ['zero', 'negative', 'float', 'true', 'string', 'none']


def set_setting(monkeypatch, value):
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, SETTING, value)


def published(root):
    """Bytes of every published DWG, sidecar and result file under a temp root."""
    files = {}
    for folder, patterns in (('native/libredwg', ('*.dwg', '*.provenance.json')),
                             ('results', ('native_libredwg_*.json',))):
        for pattern in patterns:
            for path in (root / folder).glob(pattern):
                files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


@pytest.fixture
def watched(corpus, monkeypatch):
    """A published corpus whose every CAD reader is a counting fake; the counters report any launch."""
    from programs.adapters import BricsCad
    root, _, mod = corpus
    seen = {'oda': 0, 'bricscad': 0, 'autocad': 0}

    def oda(self, paths):
        seen['oda'] += 1
        return {p: 'synthetic ODA refuses DWG' for p in paths}

    def brics(self, paths):
        seen['bricscad'] += 1
        return {p: 'synthetic BricsCAD refuses DWG' for p in paths}

    class Auto:
        build = 'synthetic LT'

        def __init__(self):
            seen['autocad'] += 1

        def save_many(self, jobs):
            seen['autocad'] += 1
            return {output: 'synthetic AutoCAD refusal' for _, output, *_ in jobs}
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', oda)
    monkeypatch.setattr(BricsCad, 'read_dwg_many', brics)
    monkeypatch.setattr(mod, 'AutoCad', Auto)
    run_case(corpus, mode='selfread_ok')
    assert published(root), 'the fixture publishes DWG files and sidecars'
    for key in seen:
        seen[key] = 0
    return corpus, seen


@pytest.mark.parametrize('bad', INVALID, ids=INVALID_IDS)
def test_A5_revised_main_rejects_a_bad_setting_before_any_file_or_launch(watched, monkeypatch, bad):
    """A5 (revised): main validates the setting first, so nothing is launched, written or removed."""
    (root, _, mod), seen = watched
    before = published(root)
    tool_calls = len(calls((root, _, mod)))
    set_setting(monkeypatch, bad)
    with pytest.raises(ValueError, match=SETTING):
        mod.main(intent_id='background_blocks', force=True, root=root, with_autocad=True)
    assert seen == {'oda': 0, 'bricscad': 0, 'autocad': 0}, 'A5 (revised): no reader launch before validation'
    assert len(calls((root, _, mod))) == tool_calls, 'A5 (revised): no LibreDWG program launch'
    assert published(root) == before, 'A5 (revised): published DWGs, sidecars and results stay byte-identical'


@pytest.mark.parametrize('bad', INVALID, ids=INVALID_IDS)
def test_A5_revised_plan_rejects_a_bad_setting_with_autocad(watched, monkeypatch, bad):
    """A5 (revised): plan uses the same validator when with_autocad is true."""
    (root, _, mod), _ = watched
    set_setting(monkeypatch, bad)
    with pytest.raises(ValueError, match=SETTING):
        mod.plan(root=root, with_autocad=True)


@pytest.mark.parametrize('bad', INVALID, ids=INVALID_IDS)
def test_A5_revised_bad_setting_is_ignored_without_autocad(watched, monkeypatch, bad):
    """A5 (revised): with with_autocad false the setting is not read, so plan and main do not raise."""
    (root, _, mod), seen = watched
    set_setting(monkeypatch, bad)
    mod.plan(root=root, with_autocad=False)
    mod.main(intent_id='background_blocks', force=False, root=root, with_autocad=False)
    assert seen['autocad'] == 0


# A7 (revised): the README table shows both retry counts.

def table_root(tmp_path):
    rows = summary_root(tmp_path, [
        readthrough(['refused', 'opened']),
        refused_all(['refused', 'refused']),
        readthrough(['opened']),
        readthrough(None),
    ])
    for row in rows:
        row['intent_id'] = 'synthetic_probe'
    put_json(tmp_path / 'results/native_libredwg_checks.json', rows)
    return tmp_path


def test_A7_revised_readme_table_has_both_retry_rows_spelled_autocad(tmp_path):
    """A7 (revised): the LibreDWG table lists the two counts with AutoCAD in its exact spelling."""
    from generators.readme_tables import tables
    text = tables(table_root(tmp_path))['Native authors']
    assert '| AutoCAD files retried | 2 |' in text
    assert '| AutoCAD opens on a retry | 1 |' in text
    assert 'Autocad' not in text


def test_A7_revised_readme_table_keeps_existing_rows_unchanged(tmp_path):
    """A7 (revised): existing labels keep their current capitalization and text."""
    from generators.readme_tables import tables
    text = tables(table_root(tmp_path))['Native authors']
    assert '| Cells authored | 4 |' in text
    assert '| Cells refused by every independent reader | 1 |' in text
    assert '| Capability gaps | 0 |' in text
    assert '| Unwritable formats | 1 |' in text


# A8 (revised): the check tolerates malformed sidecar values.

def edit_sidecar(root, change):
    path = root / (NAME + '.provenance.json')
    meta = json.loads(path.read_text())
    change(meta)
    put_json(path, meta)


def null_scored(meta):
    meta['scored_through'] = None


def junk_refusal(meta):
    meta['independent_readers_refused'].insert(0, 'not a dict')


def junk_not_tried(meta):
    meta['independent_readers_not_tried'].insert(0, 7)


ROBUST = [
    ('null_scored_through', dict(attempts=['refused', 'refused'], autocad_refused=True), null_scored),
    ('non_dict_refusal_entry', dict(attempts=['refused', 'refused'], autocad_refused=True), junk_refusal),
    ('non_string_not_tried_entry', dict(attempts=['no answer'], autocad_untried=True), junk_not_tried),
]


@pytest.mark.parametrize('name,state,change', ROBUST, ids=[r[0] for r in ROBUST])
def test_A8_robust_consistent_sidecar_with_malformed_value_passes(tmp_path, monkeypatch, capsys, name, state, change):
    """A8 (robustness): a malformed value is treated as absent and does not produce a crash or an error."""
    plant(tmp_path, **state)
    edit_sidecar(tmp_path, change)
    status = run_checker(tmp_path, monkeypatch)
    assert status == 0, capsys.readouterr().out


CONTRADICTORY = [
    ('null_scored_through', dict(attempts=['refused', 'opened'], autocad_refused=True), null_scored),
    ('non_dict_refusal_entry', dict(attempts=['refused', 'opened'], autocad_refused=True), junk_refusal),
    ('non_string_not_tried_entry', dict(attempts=['refused', 'no answer'], autocad_untried=True), junk_not_tried),
]


@pytest.mark.parametrize('name,state,change', CONTRADICTORY, ids=[r[0] for r in CONTRADICTORY])
def test_A8_robust_contradiction_is_still_reported_with_malformed_value(tmp_path, monkeypatch, capsys, name, state, change):
    """A8 (robustness): the real contradiction is named for the drawing, with the setting in the message."""
    plant(tmp_path, **state)
    edit_sidecar(tmp_path, change)
    status = run_checker(tmp_path, monkeypatch)
    output = capsys.readouterr().out
    assert status not in (0, None)
    assert NAME in output and 'autocad_attempts' in output


# A9 (strength): the README states the refusal rule itself.

def test_A9_strength_readme_states_when_a_file_counts_as_refused_by_autocad():
    """A9 (strength): the LibreDWG paragraph says refused means no attempt opens and at least one refuses."""
    text = (ROOT / 'README.md').read_text()
    paragraphs = [re.sub(r'\s+', ' ', p) for p in re.split(r'\n\s*\n', text) if 'For LibreDWG native authoring' in p]
    assert paragraphs, 'A9: the LibreDWG native authoring paragraph is present'
    assert any('a file counts as refused by AutoCAD when no attempt opens and at least one refuses' in p
               for p in paragraphs)
