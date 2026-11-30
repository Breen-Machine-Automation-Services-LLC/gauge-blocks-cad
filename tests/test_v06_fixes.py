"""Spec contracts X2, X3, and X6 for the fix round."""
import gzip
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import ezdxf
from ezdxf.acis import api as acis
import pytest

from checker import core

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def empty_region(monkeypatch):
    doc = ezdxf.new('R2000')
    doc.layers.new('SYNTHETIC_REGION')
    region = doc.modelspace().add_region(dxfattribs={'layer': 'SYNTHETIC_REGION'})
    region.sat = ('synthetic body input',)
    body = object()
    monkeypatch.setattr(acis, 'load', lambda data: [body])
    monkeypatch.setattr(acis, 'load_dxf', lambda entity: [body])
    monkeypatch.setattr(acis, 'mesh_from_body', lambda body: [SimpleNamespace(vertices=[])])
    return doc, region


def test_X2_empty_region_mesh_scores_absent_with_null_actual(empty_region):
    doc, region = empty_region
    field = dict(id='region.bounds', selector=dict(kind='feature_attr', table='REGION',
                 name='SYNTHETIC_REGION', attr='acis_bbox_size'), value=[2, 3, 0],
                 tolerance=0, versions=['AC1015'])
    row, = core.compare(doc, dict(intent_id='synthetic_region', expected=[field]), 'synthetic reader')
    assert (row['status'], row['actual']) == ('absent', None), row
    assert 'vert' in row['detail'].lower() or 'mesh' in row['detail'].lower(), row
    with pytest.raises(KeyError, match='(?i)(vert|mesh)'):
        core.acis_value(region, 'acis_bbox_size')
    assert core.acis_value(region, 'acis_body_count') == 1


@pytest.mark.parametrize('number', [float('nan'), float('inf'), -float('inf')],
                         ids=['NaN', 'Infinity', 'negative-Infinity'])
def test_X3_results_writer_rejects_nonfinite_actual_with_file_and_field(tmp_path, number):
    from regenerate import write_json
    path = tmp_path / 'synthetic_checks.json'
    with pytest.raises(ValueError) as error:
        write_json(path, [dict(field='synthetic.bounds', actual=number)])
    assert path.name in str(error.value)
    assert 'synthetic.bounds' in str(error.value)


def test_X3_tracked_published_json_and_map_data_have_no_nonfinite_tokens():
    tracked = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout.split('\0')
    paths = [ROOT / name for name in tracked if name and
             (name.startswith('results/') and name.endswith('.json') or
              name.endswith('.provenance.json') or name == 'map/index.html')]
    violations = []
    def inspect(value, location):
        if isinstance(value, list):
            for index, child in enumerate(value):
                inspect(child, f'{location}[{index}]')
        elif isinstance(value, dict):
            for key, child in value.items():
                inspect(child, f'{location}.{key}')
        elif isinstance(value, float) and not __import__('math').isfinite(value):
            violations.append(f'{location}: {value}')
    for path in paths:
        text = path.read_text()
        if path.name == 'index.html':
            encoded = json.loads(text.split('const DATA_GZIP=', 1)[1].split(';\n', 1)[0])
            text = gzip.decompress(base64.b64decode(encoded)).decode()
        inspect(json.loads(text), str(path.relative_to(ROOT)))
    assert paths
    assert not violations, '\n'.join(violations)


def test_X6_checker_collection_exits_zero_without_importing_oda_probes(tmp_path):
    # The isolated tree contains collection side effects from other checker scripts.
    for path in ROOT.iterdir():
        if path.name in {'checker', 'results'}:
            shutil.copytree(path, tmp_path / path.name, ignore=shutil.ignore_patterns('__pycache__'))
        elif path.name != '.git':
            (tmp_path / path.name).symlink_to(path, target_is_directory=path.is_dir())
    plugin = tmp_path / 'collection_guard.py'
    plugin.write_text('''import sys, socket, subprocess
class Guard:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.rsplit('.', 1)[-1] in {'test_oda_digest', 'test_oda_2000_digest', 'probe_oda_digest', 'probe_oda_2000_digest'}:
            raise AssertionError('X6: collection attempts to import ODA probe ' + fullname)
sys.meta_path.insert(0, Guard())
def blocked(*args, **kwargs):
    raise AssertionError('X6: collection attempts an external process or network connection')
subprocess.Popen = blocked
socket.socket.connect = blocked
socket.create_connection = blocked
''')
    env = dict(os.environ, PYTHONPATH=str(tmp_path), PYTHONDONTWRITEBYTECODE='1',
               PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    result = subprocess.run([sys.executable, '-m', 'pytest', '--collect-only', '-q',
                             '-p', 'collection_guard', 'checker'], cwd=tmp_path,
                            env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
