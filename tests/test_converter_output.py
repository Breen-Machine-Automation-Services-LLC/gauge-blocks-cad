"""Converter reads normalize only the recomposition handle set."""
import itertools
from unittest.mock import Mock

import ezdxf
import pytest
from checker.core import digest
from programs import adapters
from programs.converter_output import normalize


def document():
    doc = ezdxf.new('R2018')
    record = doc.rootdict.add_xrecord('ACDB_RECOMPOSE_DATA')
    record.reset([(1, 'synthetic'), (330, '10'), (90, 7), (330, '2'), (330, 'A')])
    doc.rootdict.add_xrecord('OTHER').reset([(330, '10'), (330, '2')])
    return doc


def test_permutations_preserve_other_tags():
    doc = document()
    record = doc.rootdict['ACDB_RECOMPOSE_DATA']
    original = list(record.tags)
    others = list(doc.rootdict['OTHER'].tags)
    digests = set()
    for values in itertools.permutations([t for t in original if t.code == 330]):
        values = iter(values)
        record.tags[:] = [next(values) if t.code == 330 else t for t in original]
        assert normalize(doc) is doc
        digests.add(digest(doc))
        assert [t for t in record.tags if t.code != 330] == [t for t in original if t.code != 330]
        assert [t.value for t in record.tags if t.code == 330] == ['2', 'A', '10']
        assert list(doc.rootdict['OTHER'].tags) == others
    assert len(digests) == 1


@pytest.mark.parametrize('handles', [None, [], [(330, 'A')]])
def test_noop(handles):
    doc = ezdxf.new()
    if handles is not None:
        doc.rootdict.add_xrecord('ACDB_RECOMPOSE_DATA').reset(handles)
    before = digest(doc)
    normalize(doc)
    assert digest(doc) == before


@pytest.mark.parametrize('cls,method', [(adapters.Oda, 'read_dwg'),
    (adapters.Oda, 'read_dwg_many'), (adapters.BricsCad, 'read_dwg_many')])
def test_read_paths(cls, method, tmp_path, monkeypatch):
    doc = document()
    monkeypatch.setattr(adapters, 'SCRATCH_ROOT', tmp_path)
    monkeypatch.setattr(adapters.ezdxf, 'readfile', lambda p: doc)
    monkeypatch.setattr(cls, 'save', lambda *a: None)
    monkeypatch.setattr(cls, 'save_many', lambda self, jobs, *a: {j[1]: None for j in jobs})
    spy = Mock(wraps=normalize)
    monkeypatch.setattr(adapters, 'normalize', spy)
    path = tmp_path / 'synthetic.dwg'
    result = getattr(cls(), method)(path if method == 'read_dwg' else [path])
    assert (result if method == 'read_dwg' else result[path]) is doc
    spy.assert_called_once_with(doc)


def test_direct_dxf_does_not_normalize(monkeypatch):
    doc = document()
    before = digest(doc)
    monkeypatch.setattr(adapters.ezdxf, 'readfile', lambda p: doc)
    assert digest(adapters.Ezdxf().open('synthetic.dxf')) == before


def test_release_text():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    design = (root / 'DESIGN.md').read_text()
    assert 'Converter-read DWG digests sort the `ACDB_RECOMPOSE_DATA`' in design
    assert 'direct DXF reads preserve the written order' in design
