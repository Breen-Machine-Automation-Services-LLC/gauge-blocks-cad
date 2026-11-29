"""Native BricsCAD orchestration with synthetic files and mocked CAD entry points."""
import json
from pathlib import Path
import re

import ezdxf
import pytest
from checker import scoring
from generators import run_bricscad as runner, run_autocad
from generators.autolisp import check_lsp
from programs import autocad_batch


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    for folder in ('intent', 'generators/autolisp', 'native/ezdxf', 'results'):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / 'generators' / 'authoring_bricscad.py').write_bytes((runner.R / 'generators' / 'authoring_bricscad.py').read_bytes())
    (tmp_path / 'generators/authoring_common.py').write_bytes((runner.R / 'generators/authoring_common.py').read_bytes())
    monkeypatch.setattr(runner, 'TOPICS', {'first': 'feature_first', 'second': 'feature_second'})
    for name in ('common', 'bricscad', 'first', 'second'):
        (tmp_path / 'generators/autolisp' / (name + '.lsp')).write_text('; synthetic')
    for topic in runner.TOPICS:
        (tmp_path / 'intent' / ('feature_' + topic + '.json')).write_text(json.dumps(
            dict(intent_id='feature_' + topic, representation_id='reference_1', expected=[])))
    (tmp_path / 'native/ezdxf/J_img.png').write_bytes(b'synthetic')
    monkeypatch.setattr(runner, 'VERSIONS', {'2000': 'AC1015', 'R12': 'AC1009'})
    monkeypatch.setattr(runner.privacy, 'assert_clean', lambda p: None)
    monkeypatch.setattr(runner, 'compare', lambda doc, intent, *a: [dict(
        intent_id=intent['intent_id'], field='F1.value', status='absent',
        reader='ezdxf ' + ezdxf.__version__, expected=1, actual=None, tolerance=0)])
    monkeypatch.setattr(runner.Oda, 'read_dwg_many', lambda self, paths: {p: ezdxf.new('R2000') for p in paths})
    def convert(self, jobs):
        for _, dest, *_ in jobs:
            ezdxf.new('R2000').saveas(dest)
        return {j[1]: None for j in jobs}
    monkeypatch.setattr(runner.Oda, 'save_many', convert)
    return tmp_path


def author(script, work, *args):
    out = Path(re.search(r'\(setq \*out-dir\* "([^"]+)"\)', script)[1])
    topic = re.search(r'\(setq \*topic\* "([^"]+)"\)', script)[1]
    lines = ['gap\tF1\tbricscad synthetic builder limitation']
    for p in runner._outputs(Path('/'), topic):
        dest = out / p.name
        if dest.suffix == '.dxf':
            ezdxf.new('R12' if '_R12_' in p.name else 'R2000').saveas(
                dest, fmt='bin' if '_binary.' in p.name else 'asc')
        else:
            dest.write_bytes(b'synthetic DWG')
        lines.append('save\t' + str(dest) + '\tok')
    (out / (topic + '.build.log')).write_text('\n'.join(lines + ['end']))
    return 0


@pytest.mark.parametrize('topic,iid', run_autocad.TOPICS.items())
def test_script_per_topic(topic, iid, tmp_path):
    script = runner.native_script(topic, iid, tmp_path / 'work', tmp_path / 'repo')
    folder = tmp_path / 'repo/generators/autolisp'
    loads = [f'(load "{folder}/{name}.lsp")' for name in ('common', 'bricscad', topic)]
    assert [line for line in script.splitlines() if line.startswith('(load ')] == loads
    assert script.index('(setq *program* "bricscad")') < script.index(loads[0])
    assert f'(setq *intent* "{iid}")' in script
    assert f'(setq *asset-dir* "{runner.ASSET_DIR}/")' in script
    assert script.endswith('(mk-main)\n_.QUIT _Y\n')
    assert 'autocad.lsp' not in script


def test_author_plan_gap_readers_observations(corpus, monkeypatch):
    calls = []
    def launch(*args):
        calls.append(args)
        return author(*args)
    monkeypatch.setattr(runner, 'run_script', launch)
    assert len(runner.plan(root=corpus)['resave']) == 10
    runner.main(root=corpus)
    assert len(calls) == 2 and calls[0][1] != calls[1][1]
    rows = scoring.load_rows(corpus / 'results/native_bricscad_checks.json')
    assert all(r['gap'] == 'bricscad synthetic builder limitation' for r in rows)
    assert all(r['writer_engine'] == 'oda-teigha' for r in rows)
    assert any(r['converter'] is None and not r['shared_engine'] for r in rows)
    assert any(r['converter'] and r['shared_engine'] for r in rows)
    assert len(runner.plan(root=corpus)['carried']) == 10
    observations = json.loads((corpus / 'results/native_bricscad_observations.json').read_text())
    assert set(observations['gaps']) == {'first', 'second'}
    assert len(observations['modelspace_entities_by_file']) == 10
    (corpus / 'generators/autolisp/first.lsp').write_text('; changed topic')
    assert len(runner.plan(root=corpus)['resave']) == 5
    (corpus / 'generators/autolisp/bricscad.lsp').write_text('; changed program')
    assert len(runner.plan(root=corpus)['resave']) == 10


@pytest.mark.parametrize('rc', [0, 1, 124])
def test_missing_outputs_and_session_failures(corpus, monkeypatch, rc):
    def launch(script, work, *args):
        if rc == 0:
            out = Path(work).parent / 'out'
            (out / (out.parent.name + '.build.log')).write_text('end\n')
        return rc
    monkeypatch.setattr(runner, 'run_script', launch)
    runner.main(root=corpus)
    rows = scoring.load_rows(corpus / 'results/native_bricscad_checks.json')
    assert len(rows) == 10 and all(r['status'] == 'refused' for r in rows)
    assert all(r['attempt_input_digest'] and r['attempt_build'] == runner.BricsCad.build for r in rows)
    assert len(runner.plan(root=corpus)['carried' if rc == 0 else 'resave']) == 10


@pytest.mark.parametrize('topic,iid', run_autocad.TOPICS.items())
def test_static_topics(topic, iid):
    assert check_lsp.check(topic, iid) == []


def test_autocad_script_load_order(tmp_path, monkeypatch):
    monkeypatch.setattr(autocad_batch, 'TRANSFER', tmp_path)
    text = autocad_batch.native_script(('a_text', 'feature_a_text'), tmp_path)
    loads = [f'(load "{autocad_batch.win(tmp_path / (name + ".lsp"))}")'
             for name in ('common', 'autocad', 'a_text')]
    assert [line for line in text.splitlines() if line.startswith('(load ')] == loads
    assert text.index('(setq *program* "autocad")') < text.index(loads[0])


def test_autocad_session_functions_are_preserved():
    """Fingerprints of the original measured command sequences before the split."""
    import hashlib
    text = (run_autocad.R / 'generators/autolisp/autocad.lsp').read_text()
    warm = text[text.index('(defun mk-warm '):text.index('(defun mk-save (')]
    saves = text[text.index('(defun mk-save ('):]
    assert hashlib.sha256(warm.encode()).hexdigest() == 'd969da74ba7697d1466c593af57c4d1d0f5c3960318c8692e9b9ba8a0c5878e0'
    assert hashlib.sha256(saves.encode()).hexdigest() == 'f1ee1d3ae1bcc579682910ee34b657adcc68ee296393201f248a16fec3d5ece5'


@pytest.mark.parametrize('name', ['common', 'autocad', 'bricscad'])
def test_program_helpers_balanced(name):
    _, problems = check_lsp.strip((runner.R / 'generators/autolisp' / (name + '.lsp')).read_text())
    assert problems == []


def test_gap_matching_excludes_same_and_prefix_collisions():
    rows = [dict(field='F1.value', status='absent'), dict(field='F10.value', status='absent'),
            dict(field='F1.other', status='same')]
    runner.mark_gaps(rows, [dict(feature='F1', reason='builder limitation')])
    assert rows[0]['gap'] == 'builder limitation'
    assert 'gap' not in rows[1] and 'gap' not in rows[2]


def test_program_and_runner_inputs(corpus, tmp_path, monkeypatch):
    baseline = runner.inputs(corpus, 'feature_first', 'first')
    (corpus / 'generators/autolisp/common.lsp').write_text('; changed common')
    changed = runner.inputs(corpus, 'feature_first', 'first')
    assert changed != baseline
    script = tmp_path / 'synthetic-runner.py'
    script.write_text('# synthetic')
    monkeypatch.setattr(runner, '__file__', str(script))
    before = runner.inputs(corpus, 'feature_first', 'first')
    script.write_text('# revised synthetic')
    assert runner.inputs(corpus, 'feature_first', 'first') == before


def test_stale_scores_rescore_without_session(corpus, monkeypatch):
    monkeypatch.setattr(runner, 'run_script', author)
    runner.main(root=corpus)
    result = corpus / 'results/native_bricscad_checks.json'
    rows = scoring.load_rows(result)
    rel = rows[0]['file']
    for row in rows:
        if row['file'] == rel:
            row['scored_with']['checker'] = 'obsolete synthetic checker'
    result.write_text(json.dumps(rows))
    assert runner.plan(root=corpus)['rescore'] == [rel]
    def forbidden(*args):
        pytest.fail('Rescoring must not launch a session')
    monkeypatch.setattr(runner, 'run_script', forbidden)
    runner.main(root=corpus)
    assert len(runner.plan(root=corpus)['carried']) == 10


def test_autocad_script_preserves_original_commands(tmp_path, monkeypatch):
    monkeypatch.setattr(autocad_batch, 'TRANSFER', tmp_path)
    work = tmp_path / 'synthetic'
    q = autocad_batch.quote
    win = autocad_batch.win
    folder = q(win(work))
    original = ['FILEDIA', '0', 'CMDDIA', '0', 'SDI', '1',
                '(setvar "LOGFILEPATH" ' + q(win(work / 'out') + '/') + ')', 'LOGFILEON',
                '(if (not (vl-string-search ' + folder + ' (getvar "TRUSTEDPATHS"))) '
                '(setvar "TRUSTEDPATHS" (strcat (getvar "TRUSTEDPATHS") ";" ' + folder + ')))',
                '(setq *out-dir* ' + q(win(work / 'out') + '/') + ')',
                '(setq *asset-dir* ' + q(win(work) + '/') + ')',
                '(setq *topic* "a_text" *intent* "feature_a_text")',
                '(load ' + q(win(work / 'common.lsp')) + ')',
                '(load ' + q(win(work / 'a_text.lsp')) + ')', '(mk-main)']
    text = autocad_batch.native_script(('a_text', 'feature_a_text'), work)
    text = text.replace('(setq *program* "autocad")\r\n', '')
    text = text.replace('(load ' + q(win(work / 'autocad.lsp')) + ')\r\n', '')
    assert text == '\r\n'.join(original) + '\r\n'
