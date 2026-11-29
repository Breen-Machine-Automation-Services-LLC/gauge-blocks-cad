"""Keep published tables tied to measured results and independent intent groups."""
from pathlib import Path
import json
import os

from generators.readme_tables import ROOT, preservation, tables, update


def test_readme_tables_are_current():
    text = (ROOT / 'README.md').read_text()
    assert update(text, tables()) == text
    for index, table in enumerate(tables().values()):
        assert f'<!-- readme-table:{index} -->\n{table}\n<!-- /readme-table:{index} -->' in text


def test_v040_reproduction():
    export = os.environ.get('CADCRAFT_V040_EXPORT')
    if not export:
        import pytest
        pytest.skip('Set CADCRAFT_V040_EXPORT to an exported v0.4.0 results/intent tree')
    root = Path(export)
    published = (root / 'README.md').read_text()
    generated = tables(root)
    assert len(generated) == 4
    for table in generated.values():
        assert table in published


def test_native_baseline_uses_exact_encoding_and_excludes_gaps(tmp_path):
    (tmp_path / 'intent').mkdir()
    (tmp_path / 'results').mkdir()
    (tmp_path / 'intent/a.json').write_text(json.dumps({'intent_id':'a', 'feature_fields':{'line':['line.x'], 'File identity':['identity']}}))
    def row(encoding, field, status, **extra):
        return dict(file=f'native/cadcraft/a_2018_{encoding}.dxf', intent_id='a', field=field, status=status, **extra)
    source = [row('ASCII','line.x','same'), row('binary','line.x','absent'), row('ASCII','identity','absent',gap='unsupported')]
    (tmp_path / 'results/native_cadcraft_checks.json').write_text(json.dumps(source))
    cross = [dict(r, file=r['file'].replace('native/cadcraft','cross/cadcraft__oda'),status='same') for r in source]
    cross += [dict(file='cross/cadcraft__oda/b_2018_ASCII.dxf', intent_id='a',field='open',status='refused')]
    (tmp_path / 'results/cross_cadcraft__oda_checks.json').write_text(json.dumps(cross))
    assert preservation(tmp_path,['cadcraft'],'oda') == (1,1,1,2)
