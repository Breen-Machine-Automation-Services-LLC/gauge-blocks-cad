import json
import shutil

import pytest

from checker import verify


@pytest.fixture
def native_results(tmp_path):
    results = tmp_path / 'results'
    results.mkdir()
    writers = {p.relative_to(verify.R / 'native').parts[0]
               for p in (verify.R / 'native').rglob('*.dxf')}
    for writer in writers - {'ezdxf'}:
        name = f'native_{writer}_checks.json'
        shutil.copyfile(verify.R / 'results' / name, results / name)


def test_native_counts():
    counts = verify.check_natives()
    assert counts['ezdxf'] > 0
    assert counts['bricscad'] > 0


def test_changed_recorded_status_fails(tmp_path, monkeypatch, native_results):
    for name in ('native', 'intent'):
        (tmp_path / name).symlink_to(verify.R / name, target_is_directory=True)
    rows = json.loads((verify.R / 'results/native_bricscad_checks.json').read_text())
    row = min((x for x in rows if x['converter'] is None), key=lambda x: x['file'])
    row['status'] = 'differs' if row['status'] == 'same' else 'same'
    (tmp_path / 'results/native_bricscad_checks.json').write_text(json.dumps(rows))
    monkeypatch.setattr(verify, 'R', tmp_path)
    with pytest.raises(AssertionError, match=row['field'].replace('.', r'\.')) as exc:
        verify.check_natives()
    assert row['file'] in str(exc.value)


def test_extra_recorded_row_for_empty_drawing_fails(tmp_path, monkeypatch, native_results):
    for name in ('native', 'intent'):
        (tmp_path / name).symlink_to(verify.R / name, target_is_directory=True)
    rows = json.loads((verify.R / 'results/native_bricscad_checks.json').read_text())
    drawing = 'native/bricscad/k_tables_R12_ASCII.dxf'
    assert not any(x['file'] == drawing and x['converter'] is None for x in rows)
    rows.append({'file': drawing, 'converter': None, 'field': 'extra',
                 'status': 'same', 'expected': 1, 'actual': 1})
    (tmp_path / 'results/native_bricscad_checks.json').write_text(json.dumps(rows))
    monkeypatch.setattr(verify, 'R', tmp_path)
    with pytest.raises(AssertionError, match='extra differs from recorded result') as exc:
        verify.check_natives()
    assert drawing in str(exc.value)


def test_native_comparison_precedes_audit_repairs(tmp_path, monkeypatch):
    import ezdxf
    from checker.core import digest

    native = tmp_path / 'native' / 'synthetic'
    native.mkdir(parents=True)
    (tmp_path / 'intent').mkdir()
    (tmp_path / 'results').mkdir()
    path = native / 'line.dxf'
    doc = ezdxf.new('R2000')
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={
        'layer': 'SYNTHETIC_LINE', 'linetype': 'SYNTHETIC_DASH'})
    doc.saveas(path)
    loaded = ezdxf.readfile(path)
    path.with_suffix('.dxf.provenance.json').write_text(json.dumps({
        'content_digest': digest(loaded), 'intent_id': 'synthetic'}))
    (tmp_path / 'intent/synthetic.json').write_text(json.dumps({
        'intent_id': 'synthetic', 'expected': [{
            'id': 'line.linetype', 'value': 'SYNTHETIC_DASH', 'tolerance': 0,
            'versions': ['AC1015'], 'selector': {
                'kind': 'feature_attr', 'table': 'LINE',
                'name': 'SYNTHETIC_LINE', 'attr': 'linetype'}}]}))
    (tmp_path / 'results/native_synthetic_checks.json').write_text(json.dumps([{
        'file': 'native/synthetic/line.dxf', 'converter': None,
        'field': 'line.linetype', 'status': 'same',
        'expected': 'SYNTHETIC_DASH', 'actual': 'SYNTHETIC_DASH'}]))
    # Audit repairs an undefined reference, so observations must use the loaded value.
    audit = loaded.audit()
    assert not audit.errors
    assert audit.fixes
    assert next(iter(loaded.modelspace())).dxf.linetype == 'BYLAYER'
    monkeypatch.setattr(verify, 'R', tmp_path)
    assert verify.check_natives() == {'synthetic': 1}
