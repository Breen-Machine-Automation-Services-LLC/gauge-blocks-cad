"""Split-round drawing-input contracts with isolated authoring inputs."""
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil

import pytest

from checker.scoring import native_input, scoring_intent
from generators import authoring_libredwg, run_libredwg
from programs.outcomes import is_hang
from test_run_libredwg import corpus


ROOT = Path(__file__).resolve().parents[1]
IID = 'background_blocks'
TOPIC = 'blocks'


@pytest.fixture
def split_root(tmp_path):
    for relative in ('generators/libredwg', 'generators/authoring_libredwg.py',
                     'generators/authoring_common.py',
                     'generators/run_libredwg.py', 'native/ezdxf/J_img.png',
                     'intent/background_blocks.json'):
        source = ROOT / relative
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns('__pycache__'))
        else:
            shutil.copyfile(source, target)
    return tmp_path


def test_S2_runner_comment_does_not_change_inputs(split_root):
    before = run_libredwg.inputs(split_root, IID, TOPIC)
    with (split_root / 'generators/run_libredwg.py').open('a') as stream:
        stream.write('\n# Synthetic orchestration comment.\n')
    assert run_libredwg.inputs(split_root, IID, TOPIC) == before


def test_S2_authoring_comment_changes_inputs(split_root):
    before = run_libredwg.inputs(split_root, IID, TOPIC)
    with (split_root / 'generators/authoring_libredwg.py').open('a') as stream:
        stream.write('\n# Synthetic authoring comment.\n')
    assert run_libredwg.inputs(split_root, IID, TOPIC) != before


def test_S2_exact_digest_members(split_root):
    sources = run_libredwg.builder.recipe_files(TOPIC, split_root)
    intent = json.loads((split_root / 'intent/background_blocks.json').read_text())
    members = [split_root / 'generators/authoring_libredwg.py',
               split_root / 'generators/authoring_common.py', *sources,
               split_root / 'native/ezdxf/J_img.png']
    expected = hashlib.sha256(scoring_intent(intent) +
                              b''.join(path.read_bytes() for path in members)).hexdigest()
    assert run_libredwg.inputs(split_root, IID, TOPIC) == expected


@pytest.mark.parametrize('relative', [
    'native/ezdxf/J_img.png', 'generators/libredwg/builder.py',
    'generators/libredwg/blocks.py',
])
def test_S2_recipe_and_raster_remain_inputs(split_root, relative):
    before = run_libredwg.inputs(split_root, IID, TOPIC)
    path = split_root / relative
    path.write_bytes(path.read_bytes() + b'\n')
    assert run_libredwg.inputs(split_root, IID, TOPIC) != before


def test_S1_runner_names_tools_only_through_authoring_calls():
    tree = ast.parse((ROOT / 'generators/run_libredwg.py').read_text())
    authoring_modules = set()
    authoring_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == 'generators.authoring_libredwg':
                authoring_names.update(alias.asname or alias.name for alias in node.names)
            elif node.module == 'generators':
                authoring_modules.update(alias.asname or alias.name for alias in node.names
                                         if alias.name == 'authoring_libredwg')
        elif isinstance(node, ast.Import):
            authoring_modules.update(alias.asname or alias.name for alias in node.names
                                     if alias.name == 'generators.authoring_libredwg')
    allowed = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = ast.unparse(node.func)
        if name in authoring_names or any(name.startswith(module + '.')
                                         for module in authoring_modules):
            allowed.update(id(child) for argument in [*node.args, *node.keywords]
                           for child in ast.walk(argument))
    tools = re.compile(r'\b(?:dwgwrite|dwg2dxf|dxf2dwg|dwgread)\b')
    violations = []
    for node in ast.walk(tree):
        text = (node.value if isinstance(node, ast.Constant) and isinstance(node.value, str)
                else node.id if isinstance(node, ast.Name)
                else node.attr if isinstance(node, ast.Attribute) else '')
        if tools.search(text) and id(node) not in allowed:
            violations.append((node.lineno, text))
    assert not violations, f'LibreDWG tool names outside authoring calls: {violations}'


def test_S1_R51_protected_sources_and_generator_digest_traps():
    # The existing guard checks the frozen manifest and the wave exclusions.
    from test_libredwg_integration import test_R51_protected_sources_and_generator_digest_traps
    test_R51_protected_sources_and_generator_digest_traps()


def test_S1_libredwg_modules_do_not_enter_ezdxf_digest(split_root):
    before = native_input(split_root, IID)[0]
    for relative in ('generators/run_libredwg.py', 'generators/authoring_libredwg.py',
                     'generators/libredwg/blocks.py'):
        path = split_root / relative
        path.write_bytes(path.read_bytes() + b'\n# Synthetic drawing code edit.\n')
    assert native_input(split_root, IID)[0] == before


@pytest.mark.parametrize('contract', [
    'test_R5_six_versioned_dwgwrite_calls',
    'test_R6_dxf_uses_same_version_own_dwg',
    'test_R7_r12_comes_from_2000_and_route_records_it',
    'test_R12_force_repeats_content_without_rewriting',
    'test_R15_sidecars_route_schema_and_oda_digest_reader',
    'test_R22_scoring_identity_and_records',
])
def test_S3_existing_fake_tool_contracts(corpus, monkeypatch, tmp_path, contract):
    """Literal existing contracts check drawings, routes, sidecars, and rows."""
    import test_run_libredwg as contracts
    from generators import authoring_libredwg
    assets = tmp_path / 'assets'
    monkeypatch.setattr(corpus[2], 'ASSET_DIR', assets)
    monkeypatch.setattr(authoring_libredwg, 'ASSET_DIR', assets)
    shutil.copyfile(ROOT / 'generators/authoring_common.py',
                    corpus[0] / 'generators/authoring_common.py')
    getattr(contracts, contract)(corpus)


def test_SR1_runner_has_no_source_version_grouping_literals():
    """Authoring owns source grouping; output eligibility may still name R12."""
    tree = ast.parse((ROOT / 'generators/run_libredwg.py').read_text())
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        literals = {child.value for child in ast.walk(node)
                    if isinstance(child, ast.Constant) and isinstance(child.value, str)}
        # The output eligibility filter excludes unsupported R12 containers.
        if literals & {'R12', '2000', '_R12_'} and not any(
                isinstance(parent, ast.FunctionDef) and parent.name == '_outputs'
                and node in set(ast.walk(parent)) for parent in ast.walk(tree)):
            violations.append((node.lineno, ast.unparse(node)))
    assert not violations, f'Source version grouping remains in runner: {violations}'


def test_SR1_author_groups_assigns_each_destination_to_its_source():
    group_destinations = getattr(authoring_libredwg, 'author_groups', None)
    assert callable(group_destinations), 'SR1: authoring needs the author_groups test seam'
    versions = ('2000', '2004', '2007', '2010', '2013', '2018')
    r12 = Path('blocks_R12_ASCII.dxf')
    expected = {version: {Path(f'blocks_{version}_binary.dwg'),
                          Path(f'blocks_{version}_ASCII.dxf'),
                          Path(f'blocks_{version}_binary.dxf')}
                for version in versions}
    expected['2000'].add(r12)
    destinations = [r12, *(path for version in versions
                           for path in sorted(expected[version] - {r12}))]
    pairs = [(version, list(group)) for version, group in group_destinations(destinations)]
    assert len(pairs) == len(expected)
    assert {version: set(group) for version, group in pairs} == expected
    assert sorted(path for _, group in pairs for path in group) == sorted(destinations)
    source_version = next(version for version, group in pairs if r12 in group)
    assert source_version == '2000'
    route = authoring_libredwg.drawing_route('R12', 'ASCII', False)
    assert route == f'dwgwrite -I JSON --as r{source_version} > dwg2dxf --as r12'


def test_SR1_runner_calls_authoring_groups(corpus, monkeypatch, tmp_path):
    group_destinations = getattr(authoring_libredwg, 'author_groups', None)
    assert callable(group_destinations), 'SR1: authoring needs the author_groups test seam'
    seen = []

    def record(destinations):
        destinations = list(destinations)
        seen.append(destinations)
        return group_destinations(destinations)

    monkeypatch.setattr(authoring_libredwg, 'author_groups', record)
    if hasattr(corpus[2], 'author_groups'):
        monkeypatch.setattr(corpus[2], 'author_groups', record)
    test_S3_existing_fake_tool_contracts(
        corpus, monkeypatch, tmp_path, 'test_R5_six_versioned_dwgwrite_calls')
    expected = set(corpus[2]._outputs(corpus[0], TOPIC))
    assert any(set(destinations) == expected for destinations in seen), (
        'The runner delegates destination grouping to authoring')


def test_SR2_runner_uses_authoring_hang_object():
    assert run_libredwg.HANG is authoring_libredwg.HANG
    assert is_hang(authoring_libredwg.HANG)


def test_SR2_runner_imports_hang_instead_of_defining_it():
    tree = ast.parse((ROOT / 'generators/run_libredwg.py').read_text())
    assert not [(node.lineno, node.value) for node in ast.walk(tree)
                if isinstance(node, ast.Constant)
                and node.value == authoring_libredwg.HANG], 'The writer hang message has one definition'


def test_SR3_shared_version_table_comment_changes_inputs(split_root):
    before = run_libredwg.inputs(split_root, IID, TOPIC)
    with (split_root / 'generators/authoring_common.py').open('a') as stream:
        stream.write('\n# Synthetic version table comment.\n')
    assert run_libredwg.inputs(split_root, IID, TOPIC) != before
