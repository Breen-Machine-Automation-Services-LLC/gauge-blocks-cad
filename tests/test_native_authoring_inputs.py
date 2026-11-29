"""Authoring inputs track content while copied orchestration remains independent."""
import importlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest
from generators.autolisp import TOPICS
from generators import restamp_native_inputs as restamp

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('program', ['autocad', 'bricscad', 'cadcraft'])
def test_every_topic_ignores_orchestration_and_tracks_authoring(tmp_path, program):
    for folder in ('generators', 'programs', 'intent'):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns('__pycache__'))
    (tmp_path / 'native/ezdxf').mkdir(parents=True)
    shutil.copyfile(ROOT / 'native/ezdxf/J_img.png', tmp_path / 'native/ezdxf/J_img.png')
    runner = importlib.import_module('generators.run_' + program)
    def values():
        return {topic: runner.inputs(tmp_path, iid, topic) for topic, iid in TOPICS.items()}
    baseline = values()
    writer = {'autocad': runner.AutoCad if program == 'autocad' else None,
              'bricscad': runner.BricsCad if program == 'bricscad' else None,
              'cadcraft': runner.CadCraft if program == 'cadcraft' else None}[program]
    for topic, iid in TOPICS.items():
        for output in runner._outputs(tmp_path, topic):
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(b'synthetic drawing')
            output.with_suffix(output.suffix + '.provenance.json').write_text(json.dumps(
                dict(build=writer.build, made_by=dict(input_digest=baseline[topic]))))
    assert not runner.plan(root=tmp_path)['resave']
    for name in ('generators/run_' + program + '.py', 'programs/adapters.py',
                 'programs/folder_lock.py', 'programs/cadcraft_mcp.py', 'programs/outcomes.py'):
        with (tmp_path / name).open('a') as stream:
            stream.write('\n# Synthetic orchestration change\n')
        assert values() == baseline
        assert not runner.plan(root=tmp_path)['resave']
    topic = next(iter(TOPICS))
    source = tmp_path / 'generators' / ('cadcraft/' + topic + '.json' if program == 'cadcraft' else 'autolisp/' + topic + '.lsp')
    source.write_bytes(source.read_bytes() + b'\n ')
    assert {t for t, digest in values().items() if digest != baseline[t]} == {topic}
    assert set(runner.plan(root=tmp_path)['resave']) == {
        p.relative_to(tmp_path).as_posix() for p in runner._outputs(tmp_path, topic)}
    baseline = values()
    source = tmp_path / 'generators' / ('authoring_' + program + '.py')
    source.write_bytes(source.read_bytes() + b'\n# Synthetic command change\n')
    assert all(value != baseline[t] for t, value in values().items())
    baseline = values()
    (tmp_path / 'native/ezdxf/J_img.png').write_bytes(b'changed synthetic image')
    assert all(value != baseline[t] for t, value in values().items())


@pytest.mark.parametrize('program', ['autocad', 'bricscad'])
def test_measured_premise(program):
    assert set(restamp.premise(ROOT, program)) == set(TOPICS)


def test_premise_refuses_changed_source(tmp_path, monkeypatch):
    shutil.copytree(ROOT / 'generators/autolisp', tmp_path / 'generators/autolisp',
                    ignore=shutil.ignore_patterns('__pycache__'))
    (tmp_path / 'generators/autolisp/common.lsp').write_text('; changed source')
    original = subprocess.check_output
    monkeypatch.setattr(restamp.subprocess, 'check_output', lambda args, **kw: original(args, cwd=ROOT))
    with pytest.raises(ValueError, match='Authoring asset differs'):
        restamp.premise(tmp_path, 'autocad')


def test_restamp_changes_only_allowed_keys_and_is_idempotent(tmp_path, monkeypatch):
    topic, iid = next(iter(TOPICS.items()))
    path = tmp_path / 'native/autocad' / (topic + '_2018_ASCII.dxf.provenance.json')
    path.parent.mkdir(parents=True)
    before = dict(intent_id=iid, content_digest='independent content',
                  made_by=dict(script='synthetic', input_digest='old'))
    path.write_text(json.dumps(before, indent=2) + '\n')
    result = tmp_path / 'results/native_autocad_checks.json'
    result.parent.mkdir()
    rows = [dict(intent_id=iid, file='native/autocad/' + topic + '_2018_binary.dwg',
                 field='open', status='refused', detail='synthetic refusal', attempt_input_digest='old'),
            dict(intent_id=iid, file='native/autocad/' + topic + '_2018_ASCII.dxf',
                 field='value', status='same', actual=2)]
    result.write_text(json.dumps(rows, indent=2) + '\n')
    from generators import run_autocad
    monkeypatch.setattr(restamp, 'premise', lambda *a: {topic: 'old'})
    monkeypatch.setattr(run_autocad, 'inputs', lambda *a: 'new')
    monkeypatch.setattr(restamp, 'tagged', lambda *a: json.dumps(rows).encode())
    restamp.restamp(tmp_path, 'autocad')
    assert restamp.without_digest(json.loads(path.read_text()), True) == restamp.without_digest(before, True)
    changed = json.loads(result.read_text())
    assert changed[0]['attempt_input_digest'] == 'new'
    assert restamp.without_digest(changed, False) == restamp.without_digest(rows, False)
    first = path.read_bytes(), result.read_bytes()
    restamp.restamp(tmp_path, 'autocad')
    assert (path.read_bytes(), result.read_bytes()) == first


@pytest.mark.parametrize('program', ['autocad', 'bricscad'])
def test_premise_refuses_changed_authoring_commands(program, monkeypatch):
    module = importlib.import_module('generators.authoring_' + program)
    render = module.native_script
    monkeypatch.setattr(module, 'native_script', lambda *args: render(*args) + '(synthetic-command)\n')
    with pytest.raises(ValueError, match='command bytes differ'):
        restamp.premise(ROOT, program)


def test_premise_refuses_changed_raster_folder(monkeypatch):
    from generators import authoring_bricscad
    monkeypatch.setattr(authoring_bricscad, 'ASSET_DIR', Path('/synthetic-raster-folder'))
    with pytest.raises(ValueError, match='command bytes differ'):
        restamp.premise(ROOT, 'bricscad')
