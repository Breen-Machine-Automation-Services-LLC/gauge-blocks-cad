"""Reader failures stay local to the drawing being processed."""
from pathlib import Path

import ezdxf
import pytest

from test_run_libredwg import corpus, run_case, calls


@pytest.mark.parametrize("error", [AttributeError, RuntimeError])
@pytest.mark.parametrize("site", ["validation", "scoring", "converted", "selfread"])
def test_reader_exception_is_refused_and_next_drawing_is_authored(corpus, monkeypatch, error, site):
    root, prefix, mod = corpus
    original_readfile = ezdxf.readfile
    original_read = ezdxf.read
    hit = []

    def fail():
        hit.append(True)
        raise error("synthetic reader failure")

    def readfile(path, *args, **kwargs):
        path = Path(path)
        if not hit and path.name == ("blocks_2000_binary.dxf" if site == "converted" else "blocks_2000_ASCII.dxf"):
            if site == "validation" and path.parent.name == "2000-1":
                fail()
            if site == "scoring" and path.parent.name == "2000-1":
                # Validation reads this file first, scoring reads it second.
                seen.append(path)
                if len(seen) == 2:
                    fail()
            if site == "converted" and path.parent.name == "read":
                fail()
        return original_readfile(path, *args, **kwargs)

    def read(stream, *args, **kwargs):
        if site == "selfread" and not hit:
            fail()
        return original_read(stream, *args, **kwargs)

    seen = []
    monkeypatch.setattr(ezdxf, "readfile", readfile)
    monkeypatch.setattr(ezdxf, "read", read)
    rows = run_case(corpus, mode="selfread_ok" if site == "selfread" else "ok")
    name = "blocks_2000_binary.dwg" if site == "selfread" else (
        "blocks_2000_binary.dxf" if site == "converted" else "blocks_2000_ASCII.dxf")
    refused = [r for r in rows if r["file"].endswith(name) and r["status"] == "refused"]
    if site == "selfread":
        # Self-read observations cannot override a successful independent ODA read.
        assert hit
        scored = [r for r in rows if r["file"].endswith(name)]
        assert scored and all(r["status"] != "refused" for r in scored)
        assert all(r.get("converter", "").startswith("oda ") for r in scored)
        return
    assert hit and refused
    assert f"{error.__name__}: synthetic reader failure" in refused[0]["detail"]
    assert not refused[0].get("gap")
    file_rows = [r for r in rows if r["file"].endswith(name)]
    if site == "converted":
        direct = [r for r in file_rows if not r.get("converter")]
        converted = [r for r in file_rows if r.get("converter")]
        assert direct and all(r["status"] != "refused" for r in direct)
        assert all(r["reader"].startswith("ezdxf ") for r in direct)
        assert converted == refused
        assert all("binary DXF to ASCII DXF" in r["converter"] for r in converted)
        assert (root / "native/libredwg" / name).is_file()
        assert (root / "native/libredwg" / (name + ".provenance.json")).is_file()
    else:
        assert all(r["status"] == "refused" for r in file_rows)
    assert any(c["tool"] == "dwgwrite" and "r2004" in c["args"] for c in calls(corpus))
    assert (root / "native/libredwg/blocks_2004_ASCII.dxf").exists()


@pytest.fixture
def independent_refusals(corpus, monkeypatch):
    """Fake both independent reader boundaries so no desktop program can start."""
    from programs.adapters import BricsCad
    root, prefix, mod = corpus
    seen = {'oda': [], 'bricscad': []}
    messages = {'oda': 'synthetic ODA refuses DWG',
                'bricscad': 'synthetic BricsCAD refuses DWG'}

    def refuse(reader):
        def read_many(self, paths):
            seen[reader].extend(Path(p).name for p in paths)
            return {p: messages[reader] for p in paths}
        return read_many

    monkeypatch.setattr(mod.Oda, 'read_dwg_many', refuse('oda'))
    monkeypatch.setattr(BricsCad, 'read_dwg_many', refuse('bricscad'))
    return seen, messages


def test_postproduction_all_independent_refusals_keep_selfread_evidence(corpus, independent_refusals):
    """A self-read digest preserves authored evidence without claiming field fidelity."""
    import json
    from checker.core import digest
    root, prefix, mod = corpus
    seen, messages = independent_refusals
    # The fake dwgread emits this fixture, independently of the fake DWG bytes.
    expected_digest = digest(ezdxf.readfile(prefix / 'fixtures/2018_ASCII.dxf'))
    rows = run_case(corpus, mode='selfread_ok')
    names = {f'blocks_{v}_binary.dwg' for v in ('2000', '2004', '2007', '2010', '2013', '2018')}
    assert all(set(seen[reader]) == names for reader in messages)
    for name in names:
        drawing = root / 'native/libredwg' / name
        assert drawing.read_bytes().endswith(b'synthetic fake DWG')
        sidecar = drawing.with_suffix('.dwg.provenance.json')
        assert sidecar.is_file(), 'A published DWG must retain provenance even when both readers refuse'
        meta = json.loads(sidecar.read_text())
        assert meta['content_digest'] == expected_digest
        assert meta['digest_reader'].lower().startswith('libredwg ')
        assert 'self' in meta['digest_reader'].lower()
        refusals = meta['independent_readers_refused']
        assert len(refusals) == 2
        assert {r['message'] for r in refusals} == set(messages.values())
        assert {r['reader'].lower().split()[0] for r in refusals} == {'oda', 'bricscad'}
        file_rows = [r for r in rows if Path(r['file']).name == name]
        assert len(file_rows) == 2
        assert {r['detail'] for r in file_rows} == set(messages.values())
        assert all(r['field'] == 'open' and r['status'] == 'refused'
                   and r.get('expected') is None and r.get('actual') is None
                   and not r.get('gap') for r in file_rows)
        for refusal in refusals:
            assert any(refusal['reader'] in (r.get('reader'), r.get('converter'))
                       and refusal['message'] == r['detail'] for r in file_rows)


@pytest.mark.parametrize('defect', ['missing', 'scored', 'wrong_message', 'wrong_reader', 'wrong_file'])
def test_postproduction_artifact_guard_requires_matching_refusal(tmp_path, defect):
    """Each sidecar refusal needs its own matching refused row before evidence is accepted."""
    import json
    from checker.refused_outputs import refused_outputs
    name = 'native/libredwg/blocks_2000_binary.dwg'
    drawing = tmp_path / name
    drawing.parent.mkdir(parents=True)
    drawing.write_bytes(b'AC1015synthetic fake DWG')
    messages = [('oda synthetic', 'synthetic ODA refuses DWG'),
                ('bricscad synthetic', 'synthetic BricsCAD refuses DWG')]
    drawing.with_suffix('.dwg.provenance.json').write_text(json.dumps(dict(
        program='libredwg', content_digest='a' * 64,
        digest_reader='libredwg synthetic (self-read)',
        independent_readers_refused=[dict(reader=r, message=m) for r, m in messages])))
    rows = [dict(file=name, field='open', status='refused', reader='ezdxf synthetic',
                 converter=reader, detail=message) for reader, message in messages]
    assert refused_outputs(tmp_path, rows) == []
    if defect == 'missing':
        rows.pop()
    elif defect == 'scored':
        # Add a score alongside both refusals so this checks scores, not missing evidence.
        rows.append(dict(rows[-1], status='same', field='synthetic.field'))
    elif defect == 'wrong_message':
        rows[-1]['detail'] = 'different refusal'
    elif defect == 'wrong_reader':
        rows[-1]['converter'] = 'another reader'
    else:
        rows[-1]['file'] = 'native/libredwg/blocks_2004_binary.dwg'
    assert name in refused_outputs(tmp_path, rows)


@pytest.mark.parametrize('with_autocad', [True, False])
def test_postproduction_summary_distinguishes_four_counts(corpus, independent_refusals, capsys, monkeypatch, with_autocad):
    """Counts measure cells and separate reader refusals, field gaps, and unwritable formats."""
    import json
    import re
    from test_run_libredwg import put_json, read_json
    root, _, mod = corpus
    auto_calls = []
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, 'autocad_read_attempts', 1)

    class RefusingAutoCad:
        build = 'synthetic LT'

        def save_many(self, jobs):
            auto_calls.extend(jobs)
            return {dest: 'synthetic AutoCAD refusal' for _, dest, _, _, _ in jobs}

    monkeypatch.setattr(mod, 'AutoCad', RefusingAutoCad)
    rows = run_case(corpus, mode='selfread_ok')
    target = next(r for r in rows if r['file'].endswith('_2000_ASCII.dxf')
                  and r['status'] in ('absent', 'differs') and r['field'] != 'identity')
    recipe = 'generators/libredwg/blocks.py'
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [dict(
        feature=target['field'], reason='synthetic measured field loss',
        versions=['2000'], formats=['DXF ASCII'], evidence=dict(
            attempts=[dict(route=route, recipe=recipe, output=target['file'],
                           fields=[target['field']], result=target['status'])
                      for route in ('json-dwgwrite', 'json-variant')],
            rows=[dict(file=target['file'], field=target['field'], status=target['status'])]))]})
    capsys.readouterr()
    mod.main(intent_id='background_blocks', force=True, root=root, with_autocad=with_autocad)
    rows = read_json(root / 'results/native_libredwg_checks.json')
    output = capsys.readouterr().out.lower()
    # Accept either label-first or number-first prose, but require four named counts.
    for label, count in [('(?:cells )?authored', 19),
                         ('(?:cells )?refused by (?:every|all) independent readers?', 6 if with_autocad else 0),
                         ('capability gaps?', 1), ('unwritable formats?', 1)]:
        assert re.search(rf'(?:\b{count}\s+{label}\b|\b{label}\s*[:=]?\s*{count}\b)', output), output
    assert len({r['file'] for r in rows}) == 19
    refused_files = {r['file'] for r in rows if r['status'] == 'refused'}
    assert len(refused_files) == 6
    assert len(auto_calls) == (6 if with_autocad else 0)
    for name in refused_files:
        meta = json.loads((root / (name + '.provenance.json')).read_text())
        assert len(meta['independent_readers_refused']) == (3 if with_autocad else 2)
        untried = meta['independent_readers_not_tried']
        assert untried == ([] if with_autocad else ['autocad synthetic LT'])
    assert len([r for r in rows if r.get('gap')]) == 1
