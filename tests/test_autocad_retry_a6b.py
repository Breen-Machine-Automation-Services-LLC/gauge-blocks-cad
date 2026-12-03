"""Contract A6b: the planner re-scores AutoCAD reads made before attempts were recorded.

Every CAD program is a fake. With with_autocad, a DWG whose sidecar names AutoCAD in
scored_through and has no autocad_attempts needs a re-score (not a rebuild). Expected values are literals.
"""
import pytest

from test_autocad_retry import READER, read_json, put_json, refusal_state, set_attempts
from test_hang_round import retry_case
from test_reader_requirements6 import reader_case
from test_run_libredwg import corpus

ACAD = 'autocad synthetic LT'
ODA = 'oda synthetic ODA'


def planned(reader_case, monkeypatch, scored_through, attempts, with_autocad):
    """Return the plan, the refused DWG, and the read-through DWG after setting the latter's sidecar."""
    mod, dest, sibling, intent = retry_case(reader_case, monkeypatch, READER)
    refused = refusal_state(mod, dest, intent, ['refused', 'refused', 'refused'])
    side = sibling.with_suffix('.dwg.provenance.json')
    meta = read_json(side)
    meta['scored_through'] = scored_through
    meta.pop('autocad_attempts', None)
    if attempts is not None:
        meta['autocad_attempts'] = attempts
    put_json(side, meta)
    set_attempts(monkeypatch, 3)
    work = mod.plan(root=mod.R, with_autocad=with_autocad)
    return work, refused, sibling.relative_to(mod.R).as_posix()


def test_A6b_autocad_read_without_attempts_is_rescored_not_rebuilt(reader_case, monkeypatch):
    """A6b: with AutoCAD enabled, a DWG scored through AutoCAD with no attempts record is re-scored."""
    work, refused, read_through = planned(reader_case, monkeypatch, ACAD, None, True)
    assert work['rescore'] == [read_through]
    assert work['resave'] == []
    assert work['carried'] == [refused]


@pytest.mark.parametrize('attempts', [['opened'], ['refused', 'opened']])
def test_A6b_autocad_read_with_attempts_is_carried(reader_case, monkeypatch, attempts):
    """A6b: a DWG scored through AutoCAD whose sidecar has an attempts record is not re-scored."""
    work, refused, read_through = planned(reader_case, monkeypatch, ACAD, attempts, True)
    assert work['rescore'] == []
    assert work['resave'] == []
    assert set(work['carried']) == {refused, read_through}


@pytest.mark.parametrize('attempts', [None, ['opened']])
def test_A6b_without_autocad_the_rule_does_nothing(reader_case, monkeypatch, attempts):
    """A6b: without with_autocad the DWG is carried with or without the key."""
    work, refused, read_through = planned(reader_case, monkeypatch, ACAD, attempts, False)
    assert work['rescore'] == []
    assert work['resave'] == []
    assert set(work['carried']) == {refused, read_through}


@pytest.mark.parametrize('with_autocad', [True, False])
def test_A6b_oda_read_without_attempts_is_carried_in_both_modes(reader_case, monkeypatch, with_autocad):
    """A6b: a DWG read through ODA has no attempts record by design and is never re-scored by this rule."""
    work, refused, read_through = planned(reader_case, monkeypatch, ODA, None, with_autocad)
    assert work['rescore'] == []
    assert work['resave'] == []
    assert set(work['carried']) == {refused, read_through}
