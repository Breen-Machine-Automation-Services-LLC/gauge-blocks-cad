"""Contracts S0-S8: a published native sidecar must agree with its result rows.

`checker.sidecar_agreement.check_sidecar_agreement(root, program)` returns a list of failure strings
(empty when all agree). Fixtures are synthetic repositories in a temporary directory; S8 runs on copies
of the release data. No CAD program is launched.
"""
import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from test_data_safety import migrate, real_data_copy, require_git_history
from test_hang_round import artifact_check
from test_run_libredwg import put_json, read_json

ROOT = Path(__file__).resolve().parents[1]
ODA = 'oda 27.1'
BRICS = 'bricscad 26.2'
AUTO = 'autocad LT 2027.1'
SELF = 'libredwg 0.15 (GNU release) (self-read)'
PROGRAMS = ('libredwg', 'autocad', 'bricscad', 'cadcraft')


def checker():
    try:
        from checker import sidecar_agreement
    except ImportError as exc:
        pytest.fail(f'S0: checker/sidecar_agreement.py is required ({exc})')
    return sidecar_agreement.check_sidecar_agreement


def row(file, converter=None, status='same', field='probe.text'):
    return dict(file=file, intent_id='synthetic_probe', field=field, reader='ezdxf 1.4.4', converter=converter,
                status=status, expected='X', actual='X' if status == 'same' else None, tolerance=0, detail='')


def refused(file, converter):
    return row(file, converter, 'refused', 'open')


class Repo:
    """A synthetic repository holding native sidecars, drawings and result rows for one program."""

    def __init__(self, tmp_path, program='libredwg'):
        self.root, self.program = tmp_path / 'repo', program
        (self.root / f'native/{program}').mkdir(parents=True)
        (self.root / 'results').mkdir()
        self.rows, self.scores = [], {}

    def drawing(self, name, rows=(), scores=False, **fields):
        rel = f'native/{self.program}/{name}'
        suffix = name.rsplit('.', 1)[1]
        meta = dict(intent_id='synthetic_probe', representation_id='r', program=self.program, build='b',
                    format=suffix.upper(), version='2000', encoding='binary' if suffix == 'dwg' else 'ASCII',
                    ezdxf_based=False, content_digest='a' * 64,
                    made_by=dict(script=f'generators/run_{self.program}.py', input_digest='b' * 64))
        meta.update(fields)
        (self.root / rel).write_bytes(b'synthetic drawing')
        (self.root / (rel + '.provenance.json')).write_text(json.dumps(meta) + '\n')
        self.rows.extend(dict(r, file=rel) for r in rows)
        if scores:
            self.scores[rel] = dict(scored_with='synthetic', reader=None, converter=None, read_input_digest=None)
        return rel

    def check(self):
        put_json(self.root / f'results/native_{self.program}_checks.json', self.rows)
        put_json(self.root / f'results/native_{self.program}_checks.scores.json', self.scores)
        return checker()(self.root, self.program)


def dwg(repo, name='probe_2000_binary.dwg', **kwargs):
    return repo.drawing(name, **kwargs)


def independent(reader=ODA, nrows=2, refused_list=(), **extra):
    """A DWG read by an independent reader."""
    spec = dict(rows=[row('x', reader, field=f'f{i}') for i in range(nrows)], digest_reader=reader,
                independent_readers_refused=list(refused_list), independent_readers_not_tried=[])
    spec.update(extra)
    return spec


def self_read(readers=(ODA, BRICS), **extra):
    """A DWG refused by every reader and read through the self-reader."""
    spec = dict(rows=[refused('x', r) for r in readers], digest_reader=SELF,
                independent_readers_refused=[dict(reader=r, message='synthetic refusal') for r in readers],
                independent_readers_not_tried=[])
    spec.update(extra)
    return spec


def failures_for(tmp_path, spec, program='libredwg', name='probe_2000_binary.dwg', scores=False):
    repo = Repo(tmp_path, program)
    rel = repo.drawing(name, scores=scores, **spec)
    return rel, repo.check()


# ------------------------------------------------------------------------------------------ passing cases

@pytest.mark.parametrize('spec', [
    independent(),
    independent(AUTO, scored_through=AUTO, autocad_attempts=['opened'],
                refused_list=[dict(reader=ODA, message='m'), dict(reader=BRICS, message='m')]),
    independent(AUTO, autocad_attempts=['no answer', 'opened'], scored_through=AUTO,
                refused_list=[dict(reader=ODA, message='m'), dict(reader=BRICS, message='m')]),
    self_read(),
    self_read((ODA, BRICS, AUTO), autocad_attempts=['refused', 'refused']),
    self_read((ODA, BRICS, AUTO), autocad_attempts=['no answer', 'refused']),
    self_read((ODA, BRICS), autocad_attempts=['no answer', 'no answer'], independent_readers_not_tried=[AUTO]),
], ids=['oda', 'autocad_opened', 'autocad_opened_on_retry', 'all_refused', 'autocad_refused_twice',
        'autocad_mixed_refusal', 'autocad_untried'])
def test_agreeing_sidecar_passes(tmp_path, spec):
    spec = dict(spec)
    spec['rows'] = [dict(r, file='x') for r in spec['rows']]
    rel, failures = failures_for(tmp_path, spec)
    assert failures == []


# ----------------------------------------------------------------------------------------------------- S1

def test_S1_sidecar_without_rows_or_scores_record_fails(tmp_path):
    repo = Repo(tmp_path)
    rel = repo.drawing('probe_2000_ASCII.dxf')
    failures = repo.check()
    assert len(failures) == 1 and rel in failures[0], 'S1: a sidecar whose drawing has no rows needs a scores record'


def test_S1_scores_record_satisfies_the_rule(tmp_path):
    repo = Repo(tmp_path)
    repo.drawing('probe_2000_ASCII.dxf', scores=True)
    assert repo.check() == []


def test_S1_dwg_with_an_empty_comparison_record_and_no_rows_passes(tmp_path):
    spec = dict(digest_reader=ODA, independent_readers_refused=[], independent_readers_not_tried=[])
    rel, failures = failures_for(tmp_path, spec, scores=True)
    assert failures == [], 'S1/S8: an empty comparison with its record is not a disagreement'


def test_S1_dwg_with_no_rows_and_no_record_fails(tmp_path):
    spec = dict(digest_reader=ODA, independent_readers_refused=[], independent_readers_not_tried=[])
    rel, failures = failures_for(tmp_path, spec)
    assert any(rel in f for f in failures)


# ----------------------------------------------------------------------------------------------------- S2

def test_S2_row_converter_must_equal_digest_reader(tmp_path):
    spec = independent()
    spec['rows'] = [row('x', ODA), row('x', BRICS, field='g')]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and all(rel in f for f in failures), 'S2: every non-refused row names the digest reader'


def test_S2_refused_row_beside_an_independent_reader_fails(tmp_path):
    spec = independent()
    spec['rows'] = spec['rows'] + [refused('x', BRICS)]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


def test_S2_only_refused_rows_with_an_independent_reader_fails(tmp_path):
    spec = independent()
    spec['rows'] = [refused('x', ODA)]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


def test_S2_digest_reader_listed_as_refused_fails(tmp_path):
    spec = independent(refused_list=[dict(reader=ODA, message='m')])
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


# ----------------------------------------------------------------------------------------------------- S3

def test_S3_scored_row_in_a_self_read_file_fails(tmp_path):
    spec = self_read()
    spec['rows'] = spec['rows'] + [row('x', ODA)]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


def test_S3_missing_refused_row_for_a_listed_reader_fails(tmp_path):
    spec = self_read()
    spec['rows'] = spec['rows'][:1]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


def test_S3_refused_row_for_an_unlisted_reader_fails(tmp_path):
    spec = self_read()
    spec['rows'] = spec['rows'] + [refused('x', AUTO)]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


RAW = 'sha256 file bytes'


def raw_bytes(readers=(ODA, BRICS), **extra):
    """A DWG every reader refused and whose self-read also failed: score_file records the raw byte digest."""
    spec = self_read(readers, **extra)
    spec['digest_reader'] = RAW
    return spec


def test_S3_raw_byte_digest_with_matching_refusal_rows_passes(tmp_path):
    rel, failures = failures_for(tmp_path, raw_bytes())
    assert failures == [], "S3 governs 'sha256 file bytes': refused by every reader"


def test_S3_raw_byte_digest_with_autocad_refusal_and_attempts_passes(tmp_path):
    rel, failures = failures_for(tmp_path, raw_bytes((ODA, BRICS, AUTO), autocad_attempts=['refused', 'refused']))
    assert failures == []


def test_S3_raw_byte_digest_with_a_scored_row_fails(tmp_path):
    spec = raw_bytes()
    spec['rows'] = spec['rows'] + [row('x', ODA)]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


def test_S3_raw_byte_digest_with_mismatched_refusal_rows_fails(tmp_path):
    spec = raw_bytes()
    spec['rows'] = spec['rows'][:1]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


def no_rows(**fields):
    base = dict(independent_readers_refused=[], independent_readers_not_tried=[])
    base.update(fields)
    return base


def rule_text(failure, rel):
    return failure.replace(rel, '<drawing>')


def test_S2a_independent_reader_listed_as_refused_fails_even_without_rows(tmp_path):
    spec = no_rows(digest_reader=ODA, independent_readers_refused=[dict(reader=ODA, message='m')])
    rel, failures = failures_for(tmp_path, spec, scores=True)
    assert failures and all(rel in f for f in failures)


def test_S3a_self_read_without_rows_but_with_listed_refusals_fails(tmp_path):
    spec = no_rows(digest_reader=SELF, independent_readers_refused=[dict(reader=ODA, message='m'),
                                                                   dict(reader=BRICS, message='m')])
    rel, failures = failures_for(tmp_path, spec, scores=True)
    assert failures and all(rel in f for f in failures), 'S3a: refused rows must equal the listed refusing readers'


@pytest.mark.parametrize('digest', [SELF, RAW])
def test_S3a_self_read_with_no_refusing_reader_fails_with_its_own_message(tmp_path, digest):
    untried = no_rows(digest_reader=digest, independent_readers_not_tried=[ODA, BRICS])
    rel, failures = failures_for(tmp_path / 'untried', untried, scores=True)
    assert failures and all(rel in f for f in failures), 'S3a: no reader refused, so it is untried, not refused by all'
    listed = no_rows(digest_reader=digest, independent_readers_refused=[dict(reader=ODA, message='m')])
    rel2, other = failures_for(tmp_path / 'listed', listed, scores=True)
    assert other
    assert {rule_text(f, rel) for f in failures}.isdisjoint({rule_text(f, rel2) for f in other}), \
        'S3a: a file no reader answered has its own message'


def test_S9_dwg_with_rows_and_no_digest_reader_fails(tmp_path):
    spec = independent()
    del spec['digest_reader']
    rel, failures = failures_for(tmp_path, spec)
    assert failures and all(rel in f for f in failures)


def test_S9_dwg_with_empty_digest_reader_fails(tmp_path):
    spec = independent()
    spec['digest_reader'] = ''
    rel, failures = failures_for(tmp_path, spec)
    assert failures and all(rel in f for f in failures)


def test_S2_independent_reader_dwg_with_no_rows_and_a_scores_record_still_passes(tmp_path):
    rel, failures = failures_for(tmp_path, no_rows(digest_reader=ODA), scores=True)
    assert failures == []


# ----------------------------------------------------------------------------------------------------- S4

def test_S4_scored_through_must_equal_digest_reader(tmp_path):
    spec = independent(scored_through=BRICS)
    rel, failures = failures_for(tmp_path, spec)
    assert failures and rel in failures[0]


# ----------------------------------------------------------------------------------------------------- S5

@pytest.mark.parametrize('spec', [
    independent(ODA, autocad_attempts=['opened']),
    independent(AUTO, autocad_attempts=['refused', 'refused'], scored_through=AUTO),
    self_read((ODA, BRICS), autocad_attempts=['refused', 'refused']),
    self_read((ODA, BRICS), autocad_attempts=['no answer', 'no answer']),
    self_read((ODA, BRICS), autocad_attempts=['refused', 'no answer'], independent_readers_not_tried=[AUTO]),
    self_read((ODA, BRICS, AUTO), autocad_attempts=['no answer', 'no answer']),
], ids=['opened_but_not_digest_reader', 'digest_reader_but_no_open',
        'refused_attempts_autocad_not_listed', 'untried_attempts_autocad_not_listed',
        'untried_listed_but_one_attempt_refused', 'untried_attempts_but_listed_refused'])
def test_S5_autocad_attempts_must_agree_with_the_readers(tmp_path, spec):
    spec = dict(spec)
    spec['rows'] = [dict(r, file='x') for r in spec['rows']]
    rel, failures = failures_for(tmp_path, spec)
    assert failures and all(rel in f for f in failures), 'S5: attempts contradict the readers'


# ----------------------------------------------------------------------------------------------------- S6

def test_S6_dxf_sidecars_are_checked_only_by_the_rows_rule(tmp_path):
    repo = Repo(tmp_path)
    repo.drawing('probe_2000_ASCII.dxf', rows=[row('x', None)], digest_reader='whatever',
                 independent_readers_refused=[dict(reader=ODA, message='m')], scored_through=BRICS,
                 autocad_attempts=['opened', 'bogus'])
    assert repo.check() == []


# ----------------------------------------------------------------------------------------------------- S0 / S7

@pytest.mark.parametrize('program', PROGRAMS)
def test_S0_every_native_program_is_checked(tmp_path, program):
    repo = Repo(tmp_path, program)
    rel = repo.drawing('probe_2000_ASCII.dxf')
    failures = repo.check()
    assert failures and rel in failures[0]


@pytest.mark.parametrize('program', PROGRAMS)
def test_S7_failure_names_the_drawing_and_gives_the_fix_command(tmp_path, program):
    repo = Repo(tmp_path, program)
    rel = repo.drawing('probe_2000_ASCII.dxf')
    (failure,) = repo.check()
    assert rel in failure
    assert f'python generators/run_{program}.py --force' in failure


def test_S7_different_rules_give_different_messages(tmp_path):
    first = failures_for(tmp_path / 'a', dict(digest_reader=ODA, independent_readers_refused=[], independent_readers_not_tried=[]))[1]
    second_spec = self_read()
    second_spec['rows'] = second_spec['rows'][:1]
    second = failures_for(tmp_path / 'b', second_spec)[1]
    assert first and second and first[0].split(':', 1)[1] != second[0].split(':', 1)[1]


def test_S0_cross_sidecars_are_out_of_scope(tmp_path):
    repo = Repo(tmp_path)
    cross = repo.root / 'cross/ezdxf__oda'
    cross.mkdir(parents=True)
    (cross / 'probe_2000.dxf').write_bytes(b'x')
    (cross / 'probe_2000.dxf.provenance.json').write_text('{}\n')
    assert repo.check() == []


def test_S0_a_program_without_a_native_folder_has_no_failures(tmp_path):
    root = tmp_path / 'repo'
    (root / 'results').mkdir(parents=True)
    put_json(root / 'results/native_cadcraft_checks.json', [])
    assert checker()(root, 'cadcraft') == []


def test_S0_the_check_launches_no_program(tmp_path, monkeypatch):
    repo = Repo(tmp_path)
    repo.drawing('probe_2000_ASCII.dxf')

    def forbidden(*args, **kwargs):
        pytest.fail('S0: the agreement check launched a process')
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    assert len(repo.check()) == 1


def test_S0_importing_the_module_loads_no_cad_runner(tmp_path):
    script = tmp_path / 'probe.py'
    script.write_text(textwrap.dedent(f'''
        import sys
        sys.path.insert(0, {str(ROOT)!r})
        import checker.sidecar_agreement
        loaded = [m for m in sys.modules if m.startswith('generators.run_') or m == 'programs.autocad_batch'
                  or m == 'programs.bricscad_batch']
        raise SystemExit('loaded: ' + ', '.join(loaded) if loaded else 0)
    '''))
    result = subprocess.run([sys.executable, '-I', str(script)], capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


# -------------------------------------------------------------------------- wiring into check_artifacts.py

@pytest.mark.parametrize('no_cad', [False, True])
def test_S0_check_artifacts_calls_the_check_for_the_four_programs_and_fails_on_a_returned_string(tmp_path, monkeypatch, capsys, no_cad):
    try:
        import checker.sidecar_agreement  # noqa: F401
    except ImportError as exc:
        pytest.fail(f'S0: checker/sidecar_agreement.py is required ({exc})')
    calls = []

    def fake(root, program):
        calls.append((Path(root), program))
        return [f'native/{program}/synthetic.dwg: synthetic disagreement; run python generators/run_{program}.py --force']
    monkeypatch.setattr('checker.sidecar_agreement.check_sidecar_agreement', fake)
    status = artifact_check(tmp_path, monkeypatch, no_cad)
    output = capsys.readouterr().out
    assert sorted(program for _, program in calls) == sorted(PROGRAMS)
    assert {root for root, _ in calls} == {tmp_path}
    assert status != 0
    for program in PROGRAMS:
        assert f'native/{program}/synthetic.dwg: synthetic disagreement' in output


@pytest.mark.parametrize('no_cad', [False, True])
def test_S0_check_artifacts_passes_when_nothing_disagrees(tmp_path, monkeypatch, no_cad):
    try:
        import checker.sidecar_agreement  # noqa: F401
    except ImportError as exc:
        pytest.fail(f'S0: checker/sidecar_agreement.py is required ({exc})')
    monkeypatch.setattr('checker.sidecar_agreement.check_sidecar_agreement', lambda root, program: [])
    put_json(tmp_path / 'results/native_libredwg_checks.json', [])
    assert artifact_check(tmp_path, monkeypatch, no_cad) == 0


@pytest.mark.parametrize('no_cad', [False, True])
def test_S0_check_artifacts_reports_a_real_disagreement_in_a_repository(tmp_path, monkeypatch, capsys, no_cad):
    """A published sidecar with no result rows and no scores record fails the artifact check."""
    repo = Repo(tmp_path)
    rel = 'native/libredwg/probe_2000_ASCII.dxf'
    put_json(repo.root / (rel + '.provenance.json'), {'synthetic': True})
    put_json(repo.root / 'results/native_libredwg_checks.json', [])
    status = artifact_check(repo.root, monkeypatch, no_cad)
    output = capsys.readouterr().out
    assert status != 0
    assert rel in output and 'python generators/run_libredwg.py --force' in output


# --------------------------------------------------------------------------------------------- S8 real data

def test_S8_release_data_has_no_disagreement_after_the_correction(tmp_path):
    require_git_history()
    root = real_data_copy(tmp_path)
    migrate(root)
    for program in PROGRAMS:
        assert checker()(root, program) == [], program


def test_S8_old_results_with_current_sidecars_report_disagreements(tmp_path):
    require_git_history()
    root = real_data_copy(tmp_path, programs=('libredwg',))
    migrate(root)
    old = subprocess.run(['git', '-C', str(ROOT), 'show', '2ecb1e5e~1:results/native_libredwg_checks.json'],
                         capture_output=True, text=True, check=True).stdout
    (root / 'results/native_libredwg_checks.json').write_text(old)
    failures = checker()(root, 'libredwg')
    drawings = {f.split(':', 1)[0].strip() for f in failures}
    assert len(drawings) >= 10, 'S8: the stale results disagree with the sidecars on many drawings'
    assert all(d.startswith('native/libredwg/') for d in drawings)
    assert 'native/libredwg/c_layouts_2007_binary.dwg' in drawings
    assert all('python generators/run_libredwg.py --force' in f for f in failures)
