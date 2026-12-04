"""Spec-only native LibreDWG contracts with fake command-line writers.

Fake DXFs are synthetic reader fixtures, never production recipe inputs.
Expected filenames, statuses and values are literals independent of the runner.
"""
import hashlib
import importlib
import json
import os
import re
from pathlib import Path
import shutil
import sys

import ezdxf
import pytest

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = {"R12": "AC1009", "2000": "AC1015", "2004": "AC1018",
            "2007": "AC1021", "2010": "AC1024", "2013": "AC1027", "2018": "AC1032"}
TOPICS = {"k_tables": "future_k_tables", "k_regions_solids": "future_k_regions_solids"}
TOPICS.update({t: "feature_" + t for t in (
    "a_text", "b_geometry", "c_layouts", "d_dimensions", "e_objects", "f_extents",
    "g_blocks", "h_attributes", "i_dictionaries", "j_raster", "l_proxy", "n_misc")})
TOPICS.update({t: "background_" + t for t in ("blocks", "layers", "styles", "plots", "metadata", "named")})


def runner():
    path = ROOT / "generators/run_libredwg.py"
    assert path.is_file(), "R1-R54: native LibreDWG runner does not exist"
    return importlib.import_module("generators.run_libredwg")


def read_json(path):
    return json.loads(path.read_text())


def put_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n")


def expected_outputs(topic):
    return {f"native/libredwg/{topic}_{v}_{enc}.{fmt}"
            for v in VERSIONS for fmt, enc in
            (("dxf", "ASCII"), ("dxf", "binary"), ("dwg", "binary"))
            if v != "R12" or (fmt, enc) == ("dxf", "ASCII")}


def safe_copy(source, target):
    """Copy allowed authoring inputs without visiting excluded program paths."""
    if "cadcraft" in str(source).lower():
        return
    if source.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            if child.name != "__pycache__":
                safe_copy(child, target / child.name)
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    """Use real authored recipes and isolated fake outputs with a literal line."""
    mod = runner()
    monkeypatch.delenv("LIBREDWG_EXPECTED_VERSION", raising=False)
    root = tmp_path / "repo"
    for folder in ("intent", "generators/libredwg", "native/ezdxf", "results", "native/libredwg"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    safe_copy(ROOT / "generators/libredwg", root / "generators/libredwg")
    for name in ("authoring_libredwg.py", "authoring_common.py", "run_libredwg.py"):
        safe_copy(ROOT / "generators" / name, root / "generators" / name)
    for iid in TOPICS.values():
        safe_copy(ROOT / "intent" / (iid + ".json"), root / "intent" / (iid + ".json"))
    safe_copy(ROOT / "native/ezdxf/J_img.png", root / "native/ezdxf/J_img.png")
    put_json(root / "native/libredwg/gaps.json", {})
    put_json(root / "native/libredwg/audit.json", {})
    prefix = tmp_path / "fake-tools"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "lib").mkdir()
    (prefix / "fixtures").mkdir()
    (prefix / "lib/libredwg.so.0.0.15").write_bytes(b"synthetic GNU release library")
    (prefix / "lib/libredwg.so").symlink_to("libredwg.so.0.0.15")
    put_json(prefix / "mode.json", {"mode": "ok"})
    for version, magic in VERSIONS.items():
        for encoding in ("ASCII", "binary"):
            doc = ezdxf.new("R12" if version == "R12" else "R" + version)
            doc.modelspace().add_line((0, 0, 0), (17, 11, 0))
            doc.saveas(prefix / "fixtures" / f"{version}_{encoding}.dxf",
                       fmt="bin" if encoding == "binary" else "asc")
    tool = "#!" + sys.executable + "\n" + FAKE_TOOL
    for name in ("dwgwrite", "dwg2dxf", "dwgread", "dwgadd", "dxfwrite", "dxf2dwg", "dwgrewrite"):
        path = prefix / "bin" / name
        path.write_text(tool)
        path.chmod(0o755)
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, "libredwg_prefix", str(prefix))
    monkeypatch.setitem(SETTINGS, "libredwg_expected_version", "0.15")
    monkeypatch.setitem(SETTINGS, "libredwg_topic_timeout_seconds", 600)
    monkeypatch.setitem(SETTINGS, "libredwg_timeout_seconds", 60)
    monkeypatch.setattr(mod, "R", root)
    # ODA is a reader boundary; no external converter runs in these tests.
    def read_many(self, paths):
        return {p: ("synthetic ODA refusal" if read_json(prefix / "mode.json")["mode"] == "oda_refusal"
                    else ezdxf.readfile(prefix / "fixtures/2018_ASCII.dxf")) for p in paths}
    def save_many(self, jobs):
        answer = {}
        for source, dest, fmt, version, encoding in jobs:
            shutil.copyfile(prefix / "fixtures" / f"{version}_ASCII.dxf", dest)
            answer[dest] = None
        return answer
    from programs.adapters import BricsCad
    monkeypatch.setattr(BricsCad, "read_dwg_many", lambda self, paths: {
        p: ezdxf.readfile(prefix / "fixtures/2018_ASCII.dxf") for p in paths})
    monkeypatch.setattr(mod.Oda, "read_dwg_many", read_many)
    monkeypatch.setattr(mod.Oda, "save_many", save_many)
    return root, prefix, mod


FAKE_TOOL = r'''
import json, os, pathlib, shutil, sys, time
prefix = pathlib.Path(__file__).resolve().parents[1]
args = sys.argv[1:]
name = pathlib.Path(__file__).name
if "--version" in args:
    version = "9.99" if json.loads((prefix / "mode.json").read_text())["mode"] == "version_mismatch" else "0.15"
    print(name + " " + version)
    raise SystemExit(0)
with (prefix / "calls.jsonl").open("a") as stream:
    stream.write(json.dumps(dict(tool=name, args=args, cwd=os.getcwd(), env=dict(os.environ))) + "\n")
mode = json.loads((prefix / "mode.json").read_text())["mode"]
if name == "dwgread" and mode == "selfread_ok":
    sys.stdout.buffer.write((prefix / "fixtures/2018_ASCII.dxf").read_bytes())
    raise SystemExit(0)
if name == "dwgread":
    print("ERROR: synthetic self-read error")
    raise SystemExit(0)
if mode == "hang":
    import subprocess
    child = "import pathlib,time; time.sleep(1); pathlib.Path(" + repr(str(prefix / "escaped-child")) + ").touch()"
    subprocess.Popen([sys.executable, "-c", child])
    time.sleep(10)
if mode == "no_output":
    print("SUCCESS")
    raise SystemExit(0)
out = pathlib.Path(args[args.index("-o") + 1])
if mode == "zero":
    out.touch()
    raise SystemExit(0)
if mode in ("error", "nonzero", "unknown"):
    out.write_bytes(b"garbage")
    print("ERROR: synthetic write failure" if mode == "error" else "synthetic unknown failure")
    raise SystemExit(1 if mode == "nonzero" else 0)
version = args[args.index("--as") + 1][1:]
version = "R12" if version == "12" else version
if mode == "wrong_version":
    version = "2018" if version != "2018" else "2000"
if name == "dwgwrite":
    recipe = pathlib.Path(args[-1])
    shutil.copyfile(recipe, prefix / ("captured_" + recipe.name))
    magic = {"2000":"AC1015", "2004":"AC1018", "2007":"AC1021", "2010":"AC1024", "2013":"AC1027", "2018":"AC1032"}[version]
    out.write_bytes(magic.encode() + b"synthetic fake DWG")
else:
    enc = "binary" if "-b" in args else "ASCII"
    if mode == "wrong_encoding":
        enc = "ASCII"
    if mode == "r12_structure" and version == "R12":
        data = (prefix / "fixtures" / ("2000_" + enc + ".dxf")).read_bytes()
        out.write_bytes(data.replace(b"AC1015", b"AC1009"))
    else:
        shutil.copyfile(prefix / "fixtures" / (version + "_" + enc + ".dxf"), out)
    if mode == "privacy":
        with out.open("ab") as stream:
            stream.write(b"/home/synthetic-user/private")
print("Warning: Expected a CODE 4 handle, got a 0")
print("SUCCESS")
'''


def run_case(corpus, mode="ok", force=False, iid="background_blocks"):
    root, prefix, mod = corpus
    put_json(prefix / "mode.json", {"mode": mode})
    mod.main(intent_id=iid, force=force, root=root)
    return read_json(root / "results/native_libredwg_checks.json")


def calls(corpus):
    path = corpus[1] / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_R1_topics_filter_existing_recipes_and_wanted(corpus):
    root, _, mod = corpus
    assert mod.topics(root) == TOPICS
    assert mod.topics(root, "background_blocks") == {"blocks": "background_blocks"}
    put_json(root / "intent/future_synthetic.json", {"status": "wanted"})
    (root / "generators/libredwg/synthetic.json").write_text("{}")
    assert mod.topics(root) == TOPICS
    path = root / "intent/background_blocks.json"
    intent = read_json(path)
    intent["status"] = "wanted"
    put_json(path, intent)
    assert "blocks" not in mod.topics(root)
    path.unlink()
    assert "blocks" not in mod.topics(root)


def test_R2_exact_nineteen_outputs_and_380_total():
    """Unwritable binary R12 is excluded from every topic, not attempted and refused."""
    mod = runner()
    for topic in TOPICS:
        assert {p.relative_to(ROOT).as_posix() for p in mod._outputs(ROOT, topic)} == expected_outputs(topic)
    assert sum(len(mod._outputs(ROOT, t)) for t in TOPICS) == 380


def test_R3_json_embeds_independent_identity_and_ownership(corpus):
    run_case(corpus)
    recipes = list(corpus[1].glob("captured_*.json"))
    assert len(recipes) == 6
    for path in recipes:
        graph = read_json(path)
        text = json.dumps(graph)
        assert "ZEV_IDENTITY" in text and "background_blocks" in text and "reference_1" in text
        assert "ZEV_TAG" in text and "ZEV_VALUE" in text
        assert "first_entity" in text and "last_entity" in text
        assert "ownerhandle" in text and "flag0" in text


def test_R4_recipe_inputs_are_own_json_not_foreign_drawing(corpus):
    run_case(corpus)
    for call in calls(corpus):
        if call["tool"] == "dwgwrite":
            assert call["args"][-1].endswith(".json")
            assert "-I" in call["args"] and call["args"][call["args"].index("-I") + 1] == "JSON"
        assert not any("/share/" in arg or "native/ezdxf/" in arg for arg in call["args"])


def test_R5_six_versioned_dwgwrite_calls(corpus):
    run_case(corpus)
    writes = [c for c in calls(corpus) if c["tool"] == "dwgwrite"]
    assert len(writes) == 6
    assert {c["args"][c["args"].index("--as") + 1] for c in writes} == {
        "r2000", "r2004", "r2007", "r2010", "r2013", "r2018"}
    assert all("-y" in c["args"] and c["args"][-1].endswith(".json") for c in writes)


def test_R6_dxf_uses_same_version_own_dwg(corpus):
    run_case(corpus)
    exports = [c for c in calls(corpus) if c["tool"] == "dwg2dxf" and "r12" not in c["args"]]
    assert len(exports) == 12
    for c in exports:
        version = c["args"][c["args"].index("--as") + 1][1:]
        assert c["args"][-1].endswith(f"_{version}_binary.dwg")
        assert "-y" in c["args"]
    assert sum("-b" in c["args"] for c in exports) == 6


def test_R7_r12_comes_from_2000_and_route_records_it(corpus):
    run_case(corpus)
    exports = [c for c in calls(corpus) if "r12" in c["args"]]
    assert len(exports) == 1
    assert all("-b" not in c["args"] for c in exports)
    assert all(c["tool"] == "dwg2dxf" and c["args"][-1].endswith("_2000_binary.dwg") for c in exports)
    for path in (corpus[0] / "native/libredwg").glob("*_R12_*.provenance.json"):
        route = read_json(path)["made_by"]["route"]
        assert "r2000" in route and "r12" in route


def test_R8_no_forbidden_publication_tools(corpus):
    run_case(corpus)
    assert {c["tool"] for c in calls(corpus)} <= {"dwgwrite", "dwg2dxf", "dwgread", "dwgadd"}
    assert not any(c["tool"] == "dwgadd" and "--binary" in c["args"] for c in calls(corpus))


def test_R9_no_r12_dwg_or_r13_r14_output(corpus):
    run_case(corpus)
    names = {p.name for p in (corpus[0] / "native/libredwg").iterdir()}
    assert not any("_R12_binary.dwg" in n or "_R13_" in n or "_R14_" in n for n in names)


def test_R10_fixed_neutral_raster_folder():
    runner()
    author = importlib.import_module("generators.authoring_libredwg")
    assert str(author.ASSET_DIR).rstrip("/") == "/dev/shm/gauge-blocks-cad"
    text = "\n".join(p.read_text() for p in (ROOT / "generators/libredwg").rglob("*") if p.is_file() and p.suffix in (".json", ".py"))
    assert "J_img.png" in text


def test_R11_proxy_topic_keeps_writable_content(corpus):
    rows = run_case(corpus, iid="feature_l_proxy")
    assert rows and not all(r["status"] == "refused" for r in rows)
    captured = "".join(p.read_text() for p in corpus[1].glob("captured_*.json"))
    assert "SYNTH_WIDGET" not in captured
    assert "LAYER" in captured and "feature_l_proxy" in captured


def test_R12_force_repeats_content_without_rewriting(corpus):
    run_case(corpus, force=True)
    folder = corpus[0] / "native/libredwg"
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in folder.iterdir() if p.suffix in (".dwg", ".dxf")}
    digests = {p.name: read_json(p)["content_digest"] for p in folder.glob("*.provenance.json")}
    run_case(corpus, force=True)
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in folder.iterdir() if p.suffix in (".dwg", ".dxf")}
    assert digests == {p.name: read_json(p)["content_digest"] for p in folder.glob("*.provenance.json")}


def test_R13_minimal_environment_absolute_output_private_cwd(corpus, monkeypatch):
    monkeypatch.setenv("SYNTHETIC_PARENT_TOKEN", "must not reach tool")
    old = os.environ.get("LD_LIBRARY_PATH")
    run_case(corpus)
    for call in calls(corpus):
        env = call["env"]
        # Python may add LC_CTYPE during interpreter locale initialization.
        assert set(env) <= {"PATH", "LD_LIBRARY_PATH", "LC_ALL", "TZ", "HOME", "LC_CTYPE"}
        assert env["LD_LIBRARY_PATH"] == str(corpus[1] / "lib")
        assert env["LC_ALL"] == "C" and env["TZ"] == "UTC"
        assert env["HOME"] == call["cwd"]
        if "-o" in call["args"]:
            out = Path(call["args"][call["args"].index("-o") + 1])
            assert out.is_absolute() and out.is_relative_to(Path(call["cwd"]))
    assert os.environ.get("LD_LIBRARY_PATH") == old


@pytest.mark.parametrize("relative", ["generators/authoring_libredwg.py", "native/ezdxf/J_img.png"])
def test_R14_digest_tracks_authoring_and_raster(corpus, relative):
    root, _, mod = corpus
    before = mod.inputs(root, "background_blocks", "blocks")
    path = root / relative
    path.write_bytes(path.read_bytes() + b" ")
    assert mod.inputs(root, "background_blocks", "blocks") != before


def test_R14_topic_recipe_isolation(corpus):
    root, _, mod = corpus
    before = {t: mod.inputs(root, i, t) for t, i in TOPICS.items()}
    path = next((root / "generators/libredwg").glob("blocks.*"))
    path.write_bytes(path.read_bytes() + b" ")
    assert {t for t, i in TOPICS.items() if mod.inputs(root, i, t) != before[t]} == {"blocks"}


def test_R15_sidecars_route_schema_and_oda_digest_reader(corpus):
    run_case(corpus)
    import jsonschema
    schema = read_json(ROOT / "intent/provenance.schema.json")
    paths = list((corpus[0] / "native/libredwg").glob("*.provenance.json"))
    assert len(paths) == 19
    for path in paths:
        meta = read_json(path)
        assert meta["program"] == "libredwg" and meta["ezdxf_based"] is False
        assert meta["made_by"]["script"] == "generators/run_libredwg.py"
        route = meta["made_by"]["route"]
        assert "dwgwrite" in route and "/" not in route
        if ".dxf." in path.name:
            assert "dwg2dxf" in route
            if "_binary." in path.name:
                assert "-b" in route
        else:
            assert meta["digest_reader"].startswith("oda ")
        jsonschema.validate(meta, schema)


def test_R16_digest_precedes_audit(corpus, monkeypatch):
    """R16: a digest calculation occurs on each document before its first audit."""
    from ezdxf.document import Drawing
    import checker.core as core
    import regenerate
    events = []
    original_digest = core.digest
    original_audit = Drawing.audit
    def digest(doc):
        events.append((id(doc), "digest"))
        return original_digest(doc)
    def audit(doc):
        events.append((id(doc), "audit"))
        return original_audit(doc)
    monkeypatch.setattr(core, "digest", digest)
    if hasattr(regenerate, "digest"):
        monkeypatch.setattr(regenerate, "digest", digest)
    if hasattr(corpus[2], "digest"):
        monkeypatch.setattr(corpus[2], "digest", digest)
    monkeypatch.setattr(Drawing, "audit", audit)
    run_case(corpus)
    audited = {identity for identity, event in events if event == "audit"}
    assert audited
    for identity in audited:
        sequence = [event for key, event in events if key == identity]
        assert "digest" in sequence and sequence.index("digest") < sequence.index("audit")


def test_R17_conductor_runtime_library_hash_build(corpus):
    run_case(corpus)
    digest = hashlib.sha256((corpus[1] / "lib/libredwg.so.0.0.15").read_bytes()).hexdigest()[:16]
    meta = read_json(corpus[0] / "native/libredwg/blocks_2000_ASCII.dxf.provenance.json")
    assert meta["build"] == f"0.15 (GNU release, local build, libredwg.so sha256 {digest})"


@pytest.mark.parametrize("mode", ["wrong_version", "wrong_encoding", "r12_structure"])
def test_R18_rejects_wrong_container_even_with_success(corpus, mode):
    rows = run_case(corpus, mode)
    refused = [r for r in rows if r["status"] == "refused"]
    assert refused and all("instead of" in r["detail"] for r in refused)
    for row in refused:
        assert not (corpus[0] / row["file"]).exists()


def test_R19_independent_readers_and_binary_second_read(corpus):
    rows = run_case(corpus)
    assert any(r["file"].endswith(".dwg") and r["converter"].startswith("oda ") for r in rows)
    assert any(r["file"].endswith("_binary.dxf") and "binary DXF to ASCII DXF" in (r.get("converter") or "") for r in rows)
    assert any(r["file"].endswith("_ASCII.dxf") and r.get("converter") is None for r in rows)
    assert all(r["reader"].startswith("ezdxf ") for r in rows)


def test_R20_libredwg_has_no_shared_engine(tmp_path):
    from checker.scoring import annotate, ENGINES
    assert ENGINES.get("libredwg") == "libredwg"
    put_json(tmp_path / "intent/synthetic.json", {"expected": []})
    for reader in ("oda", "ezdxf"):
        rows = [{}]
        annotate(rows, tmp_path, "synthetic", "libredwg", reader)
        assert rows[0]["shared_engine"] is False


def test_R21_oda_refusal_is_reader_evidence_kept(corpus):
    rows = run_case(corpus, "oda_refusal")
    dwg = [r for r in rows if r["file"].endswith(".dwg")]
    # BricsCAD opens the file after ODA refuses, so field scores and provenance survive.
    assert any(row["status"] != "refused" for row in dwg)
    for version in ("2000", "2004", "2007", "2010", "2013", "2018"):
        drawing = corpus[0] / f"native/libredwg/blocks_{version}_binary.dwg"
        assert drawing.is_file()
        assert Path(str(drawing) + ".provenance.json").is_file()


def test_R22_scoring_identity_and_records(corpus):
    rows = run_case(corpus)
    assert rows and all(r["self_read"] is False and "scored_with" in r for r in rows)
    assert all(r["writer_engine"] == "libredwg" for r in rows)
    assert all(r["status"] in {"same", "differs", "absent", "refused"} for r in rows)


def test_R23_binary_angle_is_scored_as_written(corpus):
    root, prefix, mod = corpus
    doc = ezdxf.readfile(prefix / "fixtures/2000_binary.dxf")
    block = doc.blocks.new("SYNTHETIC_ANGLE")
    block.add_line((0, 0), (1, 0))
    doc.modelspace().add_blockref("SYNTHETIC_ANGLE", (0, 0), dxfattribs={"rotation": 0.5236})
    doc.saveas(prefix / "fixtures/2000_binary.dxf", fmt="bin")
    seen = []
    original = mod.compare
    def compare(doc, *args, **kwargs):
        seen.extend(e.dxf.rotation for e in doc.modelspace().query("INSERT"))
        return original(doc, *args, **kwargs)
    from unittest.mock import patch
    with patch.object(mod, "compare", compare):
        run_case(corpus)
    assert 0.5236 in seen and 30.0 not in seen


def test_R24_publish_uses_publish_staging_after_read(corpus, monkeypatch):
    mod = corpus[2]
    original = mod.publish
    seen = []
    def publish(source, dest, *args, **kwargs):
        assert any(part.startswith(".publish-") for part in Path(source).parts)
        if Path(source).suffix == ".dxf":
            ezdxf.readfile(source)
        seen.append(Path(dest).name)
        return original(source, dest, *args, **kwargs)
    monkeypatch.setattr(mod, "publish", publish)
    run_case(corpus)
    assert len(seen) == 19


def test_R25_audit_errors_refuse_before_publish(corpus, monkeypatch):
    from ezdxf.document import Drawing
    from types import SimpleNamespace
    monkeypatch.setattr(Drawing, "audit", lambda self: SimpleNamespace(
        errors=[SimpleNamespace(message="synthetic audit defect")], fixes=[]))
    rows = run_case(corpus)
    dxf = [r for r in rows if r["file"].endswith(".dxf")]
    assert dxf and all(r["status"] == "refused" and "ezdxf audit error in LibreDWG output: synthetic audit defect" in r["detail"] for r in dxf)
    assert not list((corpus[0] / "native/libredwg").glob("*.dxf"))


def test_R26_privacy_refuses_without_neutralizing(corpus):
    rows = run_case(corpus, "privacy")
    dxf = [r for r in rows if r["file"].endswith(".dxf")]
    assert dxf and all(r["detail"] == "Privacy scan rejected this output" for r in dxf)
    assert not list((corpus[0] / "native/libredwg").glob("*.dxf"))


def test_R27_exact_observation_schema_and_failure_is_not_gate(corpus):
    rows = run_case(corpus)
    assert any(r["status"] != "refused" for r in rows)
    obs = read_json(corpus[0] / "results/native_libredwg_observations.json")
    assert set(obs) == {"schema_version", "modelspace_entities_by_file", "generator_steps",
                        "gaps", "unexplained", "libredwg_selfread"}
    assert obs["schema_version"] == 1
    assert len(obs["modelspace_entities_by_file"]) == 19
    for counts in obs["modelspace_entities_by_file"].values():
        assert counts == {"LINE on 0": 1}
    assert obs["gaps"]["blocks"] == []
    assert obs["unexplained"] == sorted(
        r["file"] + "|" + r["field"] for r in rows if r["status"] != "same" and not r.get("gap"))
    # The synthetic self-reader reports ERROR, so it contributes no success record.
    assert obs["libredwg_selfread"] == {}
    steps = obs["generator_steps"]["blocks"]
    assert len(steps) == 19
    for step in steps:
        assert set(step) == {"tool", "version", "binary", "returncode", "attempt",
                             "warnings", "errors", "outcome"}
        assert step["tool"] in {"dwgwrite", "dwg2dxf", "dwgadd"}
        assert step["version"] in VERSIONS and type(step["binary"]) is bool
        assert step["returncode"] == 0 and step["attempt"] == 1 and step["outcome"] == "ok"
        assert step["warnings"] == {"Warning: Expected a CODE # handle, got a #": 1}
        assert step["errors"] == {}
    assert str(corpus[0]) not in json.dumps(obs)


def test_R28_plan_carries_current_rescores_stale_scores_and_resaves_missing(corpus):
    root, _, mod = corpus
    run_case(corpus)
    plan = mod.plan("background_blocks", False, root)
    assert len(plan["carried"]) == 19 and not plan["resave"] and not plan["rescore"]
    path = root / "results/native_libredwg_checks.json"
    rows = read_json(path)
    target = "native/libredwg/blocks_2000_ASCII.dxf"
    for row in rows:
        if row["file"] == target:
            row["scored_with"]["checker"] = "synthetic stale checker"
    put_json(path, rows)
    assert mod.plan("background_blocks", False, root)["rescore"] == [target]
    (root / (target + ".provenance.json")).unlink()
    assert len(mod.plan("background_blocks", False, root)["resave"]) == 19


def test_R29_main_locks_before_planning(corpus, monkeypatch):
    import subprocess
    from programs.folder_lock import folder_lock
    root, _, mod = corpus
    code = "from programs.folder_lock import folder_lock; from pathlib import Path; import sys; "
    code += "ctx=folder_lock(Path(sys.argv[1])); ctx.__enter__(); print('ready', flush=True); sys.stdin.read()"
    proc = subprocess.Popen([sys.executable, "-c", code, str(root / "native/libredwg")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "ready"
        with pytest.raises(SystemExit, match="locked by holder pid"):
            mod.main(intent_id="background_blocks", root=root)
        assert calls(corpus) == []
    finally:
        proc.communicate("", timeout=5)


def test_R30_scratch_is_under_results_and_removed(corpus):
    run_case(corpus)
    directories = {Path(c["cwd"]) for c in calls(corpus)}
    assert directories and all(p.is_relative_to(corpus[0] / "results") for p in directories)
    assert all(not p.exists() for p in directories)


def test_R31_timeout_retries_once_and_then_refuses(corpus):
    """A real process-group timeout must kill a child that demonstrably started.

    Retry counts and topic budgets use the injected-clock test below. This test
    exercises only operating-system termination with a generous startup margin.
    """
    from programs.libredwg_launch import Launcher
    root, prefix, _ = corpus
    script = prefix / "bin/child-group"
    marker = prefix / "child-started"
    child = "import pathlib,os,time; pathlib.Path(" + repr(str(marker)) + ").write_text(str(os.getpid())); time.sleep(30)"
    script.write_text("#!" + sys.executable + "\nimport subprocess,sys,time\nsubprocess.Popen([sys.executable, '-c', " + repr(child) + "])\ntime.sleep(30)\n")
    script.chmod(0o755)
    result = Launcher().run([str(script)], prefix, dict(os.environ), 2)
    assert result.timed_out
    assert marker.is_file(), "The child must start for the descendant assertion to be meaningful"
    # A killed child can remain a zombie until its adoptive parent reaps it.
    stat = Path('/proc') / marker.read_text() / 'stat'
    try:
        gone = not stat.exists() or stat.read_text().split()[2] == 'Z'
    except (ProcessLookupError, FileNotFoundError):
        gone = True   # reaped between the check and the read: gone, as the check wants
    assert gone


@pytest.mark.parametrize("mode,detail", [
    ("no_output", "LibreDWG produced no output"),
    ("zero", "LibreDWG produced no output"),
    ("error", "LibreDWG could not write this drawing: ERROR: synthetic write failure"),
])
def test_R32_writer_refusal_removes_stale_files_and_observations(corpus, mode, detail):
    run_case(corpus)
    rows = run_case(corpus, mode, force=True)
    assert rows and all(r["status"] == "refused" and r["field"] == "open" and r["detail"] == detail for r in rows)
    folder = corpus[0] / "native/libredwg"
    assert not list(folder.glob("*.dwg")) and not list(folder.glob("*.dxf"))
    assert not list(folder.glob("*.provenance.json"))
    obs = read_json(corpus[0] / "results/native_libredwg_observations.json")
    assert obs["modelspace_entities_by_file"] == {}


def test_R33_hang_is_not_current():
    from programs.outcomes import is_hang
    from checker.scoring import refusal_current
    detail = "LibreDWG hung or did not reach the file"
    assert is_hang(detail)
    assert not is_hang("LibreDWG could not write this drawing: ERROR: synthetic")
    assert not refusal_current([dict(status="refused", detail=detail, attempt_input_digest="x", attempt_build="b")], "x", "b")


def test_R34_missing_prefix_aborts_without_rows_or_outputs(corpus, monkeypatch):
    from programs.settings import SETTINGS
    root, prefix, mod = corpus
    monkeypatch.setitem(SETTINGS, "libredwg_prefix", str(prefix / "missing"))
    with pytest.raises((RuntimeError, ValueError, FileNotFoundError, SystemExit), match="libredwg_prefix"):
        mod.main(intent_id="background_blocks", root=root)
    assert calls(corpus) == []
    assert not (root / "results/native_libredwg_checks.json").exists()
    assert not list((root / "native/libredwg").glob("*.provenance.json"))


def test_negative_unclassified_never_succeeds_or_becomes_gap(corpus, monkeypatch):
    """R32 and section 3.5: an unmatched runtime failure stops the run; it is never a success, a gap or a refusal."""
    root, _, mod = corpus
    run_case(corpus)
    before = {p: p.read_bytes() for p in (root / "native/libredwg").iterdir() if p.is_file()}
    def fail(*args, **kwargs):
        raise RuntimeError("synthetic unknown failure")
    monkeypatch.setattr(mod, "score_file", fail)
    with pytest.raises(RuntimeError, match="synthetic unknown failure") as stopped:
        mod.main(intent_id="background_blocks", force=True, root=root)
    assert "native/libredwg/blocks_" in str(stopped.value), "the stop names the drawing"
    assert {p: p.read_bytes() for p in (root / "native/libredwg").iterdir() if p.is_file()} == before, \
        "the published drawings and sidecars are untouched"
    rows = read_json(root / "results/native_libredwg_checks.json")
    assert rows and not any(r.get("gap") or "unclassified" in str(r.get("detail")) for r in rows)


def test_negative_warning_only_is_not_refusal(corpus):
    """R27 and section 5: warnings with valid output are observations."""
    rows = run_case(corpus)
    assert rows and not any(r["status"] == "refused" for r in rows)


def test_negative_hang_replans_next_run(corpus):
    """R28/R33: a hang is retried on the next invocation."""
    # Advance the injectable clock instead of depending on subprocess startup time.
    from programs.libredwg_launch import Launcher, LaunchResult
    root, _, mod = corpus
    fake = InjectedLauncher(Launcher(), LaunchResult, exhausted=True)
    mod.main(intent_id="background_blocks", root=root, launcher=fake, clock=fake.now)
    assert len(mod.plan("background_blocks", False, root)["resave"]) == 19


@pytest.mark.parametrize("boundary", ["build_topic", "check_document"])
def test_R34_builder_failure_aborts_before_tools_and_preserves_results(corpus, monkeypatch, boundary):
    root, _, mod = corpus
    builder = importlib.import_module("generators.libredwg.builder")
    put_json(root / "results/native_libredwg_checks.json", [{"synthetic": "unchanged"}])
    before = (root / "results/native_libredwg_checks.json").read_bytes()
    def fail(*args, **kwargs):
        raise builder.RecipeError("synthetic recipe failure")
    monkeypatch.setattr(builder, boundary, fail)
    with pytest.raises((builder.RecipeError, SystemExit), match="synthetic recipe failure"):
        mod.main(root=root)
    assert calls(corpus) == []
    assert (root / "results/native_libredwg_checks.json").read_bytes() == before
    assert not list((root / "native/libredwg").glob("*.provenance.json"))


def test_R28_completed_refusal_is_current_until_recipe_changes(corpus):
    root, _, mod = corpus
    run_case(corpus, 'no_output')
    assert len(mod.plan('background_blocks', False, root)['carried']) == 19
    path = next((root / 'generators/libredwg').glob('blocks.*'))
    path.write_bytes(path.read_bytes() + b' ')
    assert len(mod.plan('background_blocks', False, root)['resave']) == 19


def test_R36_gap_edit_reapplies_to_carried_rows_without_tools(corpus):
    root, _, mod = corpus
    rows = run_case(corpus)
    target = next(r for r in rows if r['status'] in ('absent', 'differs') and r['field'] != 'identity')
    field = target['field']
    recipe = next(p for p in (root / 'generators/libredwg').glob('blocks.*') if p.suffix in ('.py', '.json'))
    recipe_path = recipe.relative_to(root).as_posix()
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [dict(
        feature=field, reason='synthetic measured loss in two constructions',
        evidence=dict(attempts=[dict(route=route, recipe=recipe_path,
            output=target['file'], fields=[field], result=target['status']) for route in ('json-variant', 'json-dwgwrite')],
            rows=[dict(file=target['file'], field=field, status=target['status'])]))]})
    before = len(calls(corpus))
    rows = run_case(corpus)
    assert len(calls(corpus)) == before
    assert any(r.get('gap') == 'synthetic measured loss in two constructions' for r in rows)
    put_json(root / 'native/libredwg/gaps.json', {})
    rows = run_case(corpus)
    assert len(calls(corpus)) == before and all(not r.get('gap') for r in rows)


def test_R39_unused_gap_warns_without_reauthoring(corpus, capsys):
    root, _, _ = corpus
    run_case(corpus)
    before = len(calls(corpus))
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [dict(
        feature='synthetic.no_matching_row', reason='synthetic measured absence in two constructions',
        evidence=dict(attempts=[], rows=[]))]})
    run_case(corpus)
    output = capsys.readouterr().out
    assert 'synthetic.no_matching_row' in output and 'warn' in output.lower()
    assert len(calls(corpus)) == before


def test_R40_undeclared_fix_is_artifact_failure(tmp_path, monkeypatch):
    """R25/R40: a fix publishes but cannot silently escape the audit declaration."""
    runner()
    from checker.native_audit import check_native_audits
    from types import SimpleNamespace
    from ezdxf.document import Drawing
    folder = tmp_path / 'native/libredwg'
    folder.mkdir(parents=True)
    ezdxf.new('R2000').saveas(folder / 'synthetic_2000_ASCII.dxf')
    (folder / 'audit.json').write_text('{}')
    monkeypatch.setattr(Drawing, 'audit', lambda doc: SimpleNamespace(
        errors=[], fixes=[SimpleNamespace(message='synthetic repair for LINE #A1')]))
    failures = check_native_audits(tmp_path)
    assert len(failures) == 1
    assert 'undeclared audit repair' in failures[0][1] and '#<handle>' in failures[0][1]


REAL_PREFIX = Path.home() / '.local/opt/libredwg'


@pytest.mark.skipif(not (REAL_PREFIX / 'bin/dwgwrite').is_file(), reason='Installed LibreDWG tools are absent')
def test_R18_real_tools_one_topic_all_nineteen_containers(corpus, monkeypatch):
    """R3/R7/R18: plan nineteen cells and refuse invalid R12 writer output.

    ODA stays fake; this test makes no claim about independent DWG fidelity.
    """
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, 'libredwg_prefix', str(REAL_PREFIX))
    monkeypatch.setitem(SETTINGS, 'libredwg_timeout_seconds', 120)
    assert set(corpus[2].plan('background_blocks', False, corpus[0])['resave']) == expected_outputs('blocks')
    rows = run_case(corpus)
    folder = corpus[0] / 'native/libredwg'
    drawings = [p for p in folder.iterdir() if p.suffix in ('.dwg', '.dxf')]
    assert len(drawings) == 18
    rejected = folder / 'blocks_R12_ASCII.dxf'
    assert not rejected.exists()
    assert not rejected.with_suffix('.dxf.provenance.json').exists()
    refused = [r for r in rows if r['file'].endswith('/blocks_R12_ASCII.dxf')]
    assert refused and all(r['status'] == 'refused' and r['reader'].startswith('libredwg ')
                           and not r.get('converter')
                           and not r.get('gap') for r in refused)
    assert all('R13+ content instead of R12 structure' in r['detail'] for r in refused)
    assert {r['file'] for r in rows} == expected_outputs('blocks')
    for path in drawings:
        version, encoding = path.stem.rsplit('_', 2)[-2:]
        data = path.read_bytes()
        if path.suffix == '.dwg':
            assert data[:6].decode('ascii') == VERSIONS[version]
        else:
            assert data.startswith(b'AutoCAD Binary DXF\r\n\x1a\x00') == (encoding == 'binary')
            doc = ezdxf.readfile(path)
            assert doc.dxfversion == VERSIONS[version]
            if version == 'R12':
                assert b'BLOCK_RECORD' not in data
            if encoding == 'ASCII' and version == '2000':
                definitions = list(doc.blocks.get('ZEV_UNUSED').query('ATTDEF'))
                assert len(definitions) == 1
                assert definitions[0].dxf.tag == 'ZEV_TAG'
                assert definitions[0].dxf.text == 'ZEV_VALUE'
    assert rows


@pytest.mark.parametrize("missing", ["dwgwrite", "dwg2dxf", "dwgread"])
def test_R34_missing_tool_is_abort_not_drawing_refusal(corpus, missing):
    root, prefix, mod = corpus
    (prefix / "bin" / missing).unlink()
    with pytest.raises((FileNotFoundError, RuntimeError, ValueError, SystemExit)):
        mod.main(intent_id="background_blocks", root=root)
    assert calls(corpus) == []
    assert not (root / "results/native_libredwg_checks.json").exists()
    assert not list((root / "native/libredwg").glob("*.dwg"))


def test_R17_wrong_tool_version_aborts_before_authoring(corpus):
    root, prefix, mod = corpus
    put_json(prefix / "mode.json", {"mode": "version_mismatch"})
    with pytest.raises((RuntimeError, ValueError, SystemExit), match=re.escape("LibreDWG version 9.99 does not match expected 0.15; re-measure the capability map and update libredwg_expected_version")):
        mod.main(intent_id="background_blocks", root=root)
    assert calls(corpus) == []
    assert not (root / "results/native_libredwg_checks.json").exists()


@pytest.mark.parametrize("version", ["R13", "R14"])
def test_R9_cli_rejects_versions_outside_dataset_before_tools(corpus, version):
    import subprocess
    root, prefix, mod = corpus
    settings = prefix / "settings.json"
    put_json(settings, {"libredwg_prefix": str(prefix), "libredwg_timeout_seconds": 60})
    env = dict(os.environ, CAD_DATASET_SETTINGS=str(settings), PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run([sys.executable, str(ROOT / "generators/run_libredwg.py"),
                                "--version", version], cwd=root, env=env, capture_output=True,
                               text=True, timeout=10)
    assert completed.returncode != 0
    assert version in completed.stderr
    assert calls(corpus) == []


def test_R17_environment_overrides_expected_version(corpus, monkeypatch):
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, "libredwg_expected_version", "9.99")
    monkeypatch.setenv("LIBREDWG_EXPECTED_VERSION", "0.15")
    assert run_case(corpus)


def test_R17_new_library_hash_changes_build_without_abort(corpus):
    run_case(corpus)
    path = corpus[0] / "native/libredwg/blocks_2000_ASCII.dxf.provenance.json"
    old = read_json(path)["build"]
    library = corpus[1] / "lib/libredwg.so.0.0.15"
    library.write_bytes(b"second synthetic library")
    assert len(corpus[2].plan("background_blocks", False, corpus[0])["resave"]) == 19
    run_case(corpus)
    assert read_json(path)["build"] != old
    assert hashlib.sha256(library.read_bytes()).hexdigest()[:16] in read_json(path)["build"]


def test_R4_recorded_recipe_exists_and_digest_tracks_authored_source(corpus):
    run_case(corpus)
    sidecars = list((corpus[0] / "native/libredwg").glob("*.provenance.json"))
    assert len(sidecars) == 19
    digests = set()
    for path in sidecars:
        made = read_json(path)["made_by"]
        source = Path(made["recipe"])
        assert not source.is_absolute() and ".." not in source.parts
        assert source.as_posix().startswith("generators/libredwg/")
        assert (corpus[0] / source).is_file()
        assert re.fullmatch(r"[0-9a-f]{64}", made["recipe_digest"])
        digests.add(made["recipe_digest"])
    recipe = corpus[0] / read_json(sidecars[0])["made_by"]["recipe"]
    recipe.write_bytes(recipe.read_bytes() + b" ")
    run_case(corpus)
    assert all(read_json(p)["made_by"]["recipe_digest"] not in digests for p in sidecars)


def test_R4_launcher_rejects_foreign_input_before_execution(corpus):
    launch = importlib.import_module("programs.libredwg_launch")
    root, prefix, _ = corpus
    staging = root / "results/private"
    staging.mkdir()
    foreign = root / "native/ezdxf/foreign.json"
    foreign.write_text("{}")
    argv = [str(prefix / "bin/dwgwrite"), "-I", "JSON", "--as", "r2000",
            "-o", str(staging / "out.dwg"), str(foreign)]
    with pytest.raises((ValueError, RuntimeError, SystemExit), match="recipe_error: foreign input path"):
        launch.Launcher().run(argv, staging, {}, 1)
    assert calls(corpus) == []
    assert not (staging / "out.dwg").exists()


@pytest.mark.parametrize("version", list(VERSIONS))
def test_R34_builder_returns_valid_versioned_document_without_io(corpus, version):
    builder = importlib.import_module("generators.libredwg.builder")
    root = corpus[0]
    doc = builder.build_topic("blocks", read_json(root / "intent/background_blocks.json"), version, root)
    assert isinstance(doc, dict)
    assert {"FILEHEADER", "HEADER", "CLASSES", "OBJECTS"} <= doc.keys()
    assert doc["FILEHEADER"]["version"] == VERSIONS[version]
    assert builder.check_document(doc) is None
    assert calls(corpus) == []
    handles = [obj["handle"] for obj in doc["OBJECTS"]]
    assert all(len(h) == 4 and h[2] == h[3] for h in handles)
    assert len({h[2] for h in handles}) == len(handles)
    assert "ZEV_IDENTITY" in json.dumps(doc)
    bad = json.loads(json.dumps(doc))
    bad["OBJECTS"].append(bad["OBJECTS"][0])
    with pytest.raises(builder.RecipeError):
        builder.check_document(bad)
    for key in ("FILEHEADER", "HEADER", "CLASSES", "OBJECTS"):
        bad = dict(doc)
        del bad[key]
        with pytest.raises(builder.RecipeError):
            builder.check_document(bad)


class InjectedLauncher:
    """Delegate successful calls and inject timeouts without wall-clock waits."""
    def __init__(self, real, result, exhausted=False):
        self.real, self.result, self.exhausted = real, result, exhausted
        self.elapsed = 0.0
        self.writes = []

    def now(self):
        return self.elapsed

    def run(self, argv, cwd, env, timeout):
        if Path(argv[0]).name == "dwgwrite" and "--version" not in argv:
            version = argv[argv.index("--as") + 1]
            self.writes.append((version, str(cwd)))
            if self.exhausted:
                self.elapsed = 601.0
            if version == "r2000" or self.exhausted:
                return self.result(returncode=-9, stdout="", stderr="", timed_out=True)
        return self.real.run(argv, cwd, env, timeout)


@pytest.mark.parametrize("exhausted", [False, True])
def test_R31_injected_drawing_retry_and_topic_budget(corpus, exhausted):
    launch = importlib.import_module("programs.libredwg_launch")
    fake = InjectedLauncher(launch.Launcher(), launch.LaunchResult, exhausted)
    root, _, mod = corpus
    mod.main(intent_id="background_blocks", force=True, root=root, launcher=fake, clock=fake.now)
    rows = read_json(root / "results/native_libredwg_checks.json")
    assert rows
    if exhausted:
        assert len(fake.writes) <= 2
        assert all(r["status"] == "refused" and r["detail"] == "LibreDWG hung or did not reach the file" for r in rows)
        assert len(mod.plan("background_blocks", False, root)["resave"]) == 19
    else:
        attempts = [cwd for version, cwd in fake.writes if version == "r2000"]
        assert len(attempts) == 2 and attempts[0] != attempts[1]
        assert {v for v, _ in fake.writes} == {"r2000", "r2004", "r2007", "r2010", "r2013", "r2018"}
        assert all(sum(v == version for v, _ in fake.writes) == 1 for version in ("r2004", "r2007", "r2010", "r2013", "r2018"))
        assert any("_2018_" in r["file"] and r["status"] != "refused" for r in rows)
        assert all(r["detail"] == "LibreDWG hung or did not reach the file" for r in rows if "_2000_" in r["file"])


def test_R27_selfread_success_has_typed_counts_and_no_score_rows(corpus):
    rows = run_case(corpus, 'selfread_ok')
    obs = read_json(corpus[0] / 'results/native_libredwg_observations.json')
    assert len(obs['libredwg_selfread']) == 6
    for file, counts in obs['libredwg_selfread'].items():
        assert file.endswith('.dwg')
        assert counts == {'errors': 0, 'entities': 1}
    assert all(r['reader'].startswith('ezdxf ') and not r['self_read'] for r in rows)


def test_R17_environment_mismatch_uses_exact_override_message(corpus, monkeypatch):
    root, _, mod = corpus
    monkeypatch.setenv('LIBREDWG_EXPECTED_VERSION', '0.16')
    message = ('LibreDWG version 0.15 does not match expected 0.16; '
               're-measure the capability map and update libredwg_expected_version')
    with pytest.raises((RuntimeError, ValueError, SystemExit)) as error:
        mod.main(intent_id='background_blocks', root=root)
    assert str(error.value) == message
    assert calls(corpus) == []
    assert not (root / 'results/native_libredwg_checks.json').exists()


def test_R34_document_check_rejects_missing_identity_and_dangling_reference(corpus):
    builder = importlib.import_module('generators.libredwg.builder')
    root = corpus[0]
    doc = builder.build_topic('blocks', read_json(root / 'intent/background_blocks.json'), '2000', root)
    bad = json.loads(json.dumps(doc).replace('ZEV_IDENTITY', 'SYNTHETIC_NO_IDENTITY'))
    with pytest.raises(builder.RecipeError):
        builder.check_document(bad)
    bad = json.loads(json.dumps(doc))
    bad['FILEHEADER']['version'] = 'INVALID'
    with pytest.raises(builder.RecipeError):
        builder.check_document(bad)
    known = {obj['handle'][2] for obj in doc['OBJECTS']}
    references = []
    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key != 'handle':
                    visit(child)
        elif isinstance(value, list):
            if len(value) == 4 and all(type(v) is int for v in value) and value[2] in known and value[2] != 0:
                references.append(value)
            else:
                for child in value:
                    visit(child)
    visit(doc['OBJECTS'])
    assert references, 'R34: the authored graph contains ownership references'
    dangling = max(known) + 100
    references[0][2:] = [dangling, dangling]
    with pytest.raises(builder.RecipeError):
        builder.check_document(doc)


def test_postproduction_plan_never_attempts_binary_r12(corpus):
    """An unwritable format has no planned cell, tool attempt, row, or artifact."""
    root, _, mod = corpus
    planned = mod.plan("background_blocks", False, root)
    assert len(planned["resave"]) == 19
    assert not any("_R12_binary" in name for group in planned.values() for name in group)
    rows = run_case(corpus)
    assert not any("r12" in c["args"] and "-b" in c["args"] for c in calls(corpus))
    assert not any("_R12_binary" in r["file"] for r in rows)
    assert not list((root / "native/libredwg").glob("*_R12_binary*"))
