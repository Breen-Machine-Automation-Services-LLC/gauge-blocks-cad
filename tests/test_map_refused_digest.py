import contextlib
import importlib.util
import io
import json
from pathlib import Path

import pytest

from map.check_links import page_data

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('refusal_map_builder', ROOT / 'map/build.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
TARGET = 'cross/ezdxf__oda/blocks_2000_binary.dwg'


def make_tree(tmp_path, monkeypatch, digests):
    for name in ('intent', 'native/ezdxf', 'cross', 'results', 'map', 'programs'):
        (tmp_path / name).mkdir(parents=True)
    for name in ('intent/background_blocks.json', 'map/template.html',
                 'programs/capabilities.json', 'programs/pairs.json'):
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    original = json.loads((ROOT / 'native/ezdxf/blocks_2000_ASCII.dxf.provenance.json').read_text())
    other_intent = json.loads((tmp_path / 'intent/background_blocks.json').read_text())
    other_intent['intent_id'] = 'other_blocks'
    (tmp_path / 'intent/other_blocks.json').write_text(json.dumps(other_intent))
    for suffix, digest, version, intent in (('dwg', 'dwg-digest', '2000', 'background_blocks'),
                                             ('dxf', 'dxf-digest', '2004', 'other_blocks')):
        path = tmp_path / f'native/ezdxf/blocks_2000_binary.{suffix}'
        path.write_text('synthetic drawing')
        meta = dict(original, content_digest=digest, format=suffix.upper(), encoding='binary',
                    version=version, intent_id=intent)
        path.with_name(path.name + '.provenance.json').write_text(json.dumps(meta))
    rows = [dict(file=TARGET, intent_id='background_blocks', status='refused', reader=f'reader-{i}',
                 **({'attempt_input_digest': digest} if digest is not None else {}))
            for i, digest in enumerate(digests)]
    (tmp_path / 'results/checks.json').write_text(json.dumps(rows))
    monkeypatch.setattr(builder, 'ROOT', tmp_path)


def test_refused_collision_uses_recorded_source(tmp_path, monkeypatch):
    make_tree(tmp_path, monkeypatch, ['dwg-digest'])
    with contextlib.redirect_stdout(io.StringIO()):
        builder.main()
    data = page_data((tmp_path / 'map/index.html').read_text())
    topic = next(t for t in data['topics'] if t['id'] == 'background_blocks')
    cell = topic['features'][0]['cells'][data['columns'].index(['DWG', '2000', 'binary'])]
    run = next(r for r in cell['runs'] if r['output'] == TARGET)
    assert run['inputs'] == ['native/ezdxf/blocks_2000_binary.dwg']


@pytest.mark.parametrize(('digests', 'condition'), [
    (['unknown'], 'not exactly one source'),
    ([None], 'no attempt input digest'),
    (['dwg-digest', 'dxf-digest'], 'disagree'),
])
def test_refused_invalid_provenance(tmp_path, monkeypatch, digests, condition):
    make_tree(tmp_path, monkeypatch, digests)
    with pytest.raises(ValueError) as exc:
        builder.main()
    assert TARGET in str(exc.value)
    assert condition in str(exc.value)
