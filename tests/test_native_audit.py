"""Native repair declarations match the repairs exactly, including multiplicity."""
import json

import ezdxf

from checker.native_audit import check_native_audits, normalize


def fixture(tmp_path):
    folder = tmp_path / 'native/synthetic'
    folder.mkdir(parents=True)
    path = folder / 'line.dxf'
    doc = ezdxf.new('R2000')
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={'linetype': 'SYNTHETIC'})
    doc.saveas(path)
    return path


def test_undeclared_repair_fails(tmp_path):
    path = fixture(tmp_path)
    failures = check_native_audits(tmp_path)
    assert len(failures) == 1
    assert failures[0][0] == path
    assert 'undeclared audit repair' in failures[0][1]
    assert 'undefined linetype' in failures[0][1]


def declare(path):
    message = normalize(ezdxf.readfile(path).audit().fixes[0].message)
    (path.parent / 'audit.json').write_text(json.dumps({path.stem: [dict(
        message=message, cause="The synthetic program's own output references an undefined linetype.")]}))


def test_declared_repair_passes_without_changing_drawing(tmp_path):
    path = fixture(tmp_path)
    declare(path)
    before = path.read_bytes()
    assert not check_native_audits(tmp_path)
    assert path.read_bytes() == before


def test_stale_declaration_fails(tmp_path):
    path = fixture(tmp_path)
    declare(path)
    ezdxf.new('R2000').saveas(path)
    failures = check_native_audits(tmp_path)
    assert failures[0][0] == path
    assert 'declared audit repair no longer occurs' in failures[0][1]


def test_handle_normalization_preserves_other_details():
    assert normalize('Entity LINE(#AB12) in group #FF does not have group as persistent reactor') == (
        'Entity LINE(#<handle>) in group #<handle> does not have group as persistent reactor')
