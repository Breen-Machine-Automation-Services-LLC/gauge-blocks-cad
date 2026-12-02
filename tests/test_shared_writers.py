"""Contracts for the shared JSON writers and README refresh."""
import ast
import importlib
import json
from pathlib import Path
import runpy
import sys
import types
from contextlib import nullcontext

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULES = [
    'intent/create.py', 'intent/extra_details.py', 'intent/phase2.py',
    'intent/phase2b.py', 'intent/group_features.py', 'intent/traceability.py',
    'intent/alignment_expectations.py', 'intent/feature_inventory.py',
    'intent/feature_details.py', 'intent/schema_build.py',
    'standard/build_inventory.py',
]


def save_expressions(name):
    """Find each published JSON call without executing import-time authoring."""
    tree = ast.parse((ROOT / name).read_text())
    aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == 'checker.json_io':
            aliases.update(a.asname or a.name for a in node.names if a.name == 'write_json')
    calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == 'write_text' and node.args:
            if any(isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute)
                   and x.func.attr == 'dumps' for x in ast.walk(node.args[0])):
                calls.append(('raw', node))
        elif isinstance(f, ast.Name) and f.id in aliases and len(node.args) >= 2:
            calls.append(('shared', node))
        elif (isinstance(f, ast.Attribute) and f.attr == 'write_json'
              and len(node.args) >= 2):
            calls.append(('shared', node))
    return calls


def exercise_save(kind, call, target, value):
    # Substitute only the output path and value so the actual serialization call is tested.
    call = ast.fix_missing_locations(ast.parse(ast.unparse(call), mode='eval')).body
    if kind == 'raw':
        call.func.value = ast.Name(id='target', ctx=ast.Load())
        dumps = next(x for x in ast.walk(call.args[0]) if isinstance(x, ast.Call)
                     and isinstance(x.func, ast.Attribute) and x.func.attr == 'dumps')
        dumps.args[0] = ast.Name(id='value', ctx=ast.Load())
    else:
        call.args[:2] = [ast.Name(id='target', ctx=ast.Load()), ast.Name(id='value', ctx=ast.Load())]
        # Resolve any local alias to the shared implementation.
        call.func = ast.Name(id='shared_write_json', ctx=ast.Load())
    from checker.json_io import write_json
    expression = ast.fix_missing_locations(ast.Expression(call))
    eval(compile(expression, '<save expression>', 'eval'),
         {'target': target, 'value': value, 'json': json, 'shared_write_json': write_json})


@pytest.mark.parametrize('name', MODULES)
def test_w1_each_save_rejects_nan_before_changing_existing_file(name, tmp_path):
    calls = save_expressions(name)
    assert calls, f'{name} has no recognized JSON save path'
    for index, (kind, call) in enumerate(calls):
        target = tmp_path / f'{index}.json'
        target.write_bytes(b'original bytes\n')
        with pytest.raises(ValueError):
            exercise_save(kind, call, target, {'value': float('nan')})
        assert target.read_bytes() == b'original bytes\n'


@pytest.mark.parametrize('name', MODULES)
def test_w1_each_save_preserves_ordinary_json_bytes(name, tmp_path):
    calls = save_expressions(name)
    assert calls, f'{name} has no recognized JSON save path'
    value = {'text': 'caf\u00e9', 'items': [1, True, None]}
    expected = (json.dumps(value, indent=2, ensure_ascii=name != 'standard/build_inventory.py') + '\n').encode()
    for index, (kind, call) in enumerate(calls):
        target = tmp_path / f'{index}.json'
        exercise_save(kind, call, target, value)
        assert target.read_bytes() == expected


@pytest.mark.parametrize('name', MODULES)
def test_w2_no_raw_json_dump_or_write_text_dumps(name):
    tree = ast.parse((ROOT / name).read_text())
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        assert not (isinstance(node.func.value, ast.Name) and node.func.value.id == 'json'
                    and node.func.attr == 'dump'), name
        if node.func.attr == 'write_text' and node.args:
            assert not any(isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute)
                           and isinstance(x.func.value, ast.Name) and x.func.value.id == 'json'
                           and x.func.attr == 'dumps' for x in ast.walk(node.args[0])), name


def test_w3_full_regenerate_refreshes_after_rebuild_but_intent_does_not(monkeypatch, tmp_path):
    import regenerate
    import checker.derived
    import intent.validate
    from generators import readme_tables
    events = []
    readme_roots = []
    monkeypatch.setattr(regenerate, 'ROOT', tmp_path)
    (tmp_path / 'intent').mkdir()
    (tmp_path / 'intent' / 'feature_example.json').write_text('{}')
    monkeypatch.setattr(regenerate, 'folder_lock', lambda *a, **k: nullcontext())
    monkeypatch.setattr(regenerate, 'run_native', lambda *a, **k: None)
    monkeypatch.setattr(regenerate, 'load_rows', lambda *a, **k: [])
    monkeypatch.setattr(regenerate, 'write_json', lambda *a, **k: None)
    monkeypatch.setattr(checker.derived, 'rebuild', lambda *a, **k: events.append('rebuild'))
    monkeypatch.setattr(intent.validate, 'main', lambda *a, **k: events.append('validate'))
    def write_readme(root):
        readme_roots.append(root)
        events.append('readme')
    monkeypatch.setattr(readme_tables, 'write_readme', write_readme, raising=False)
    for module_name in ('run_features', 'run_bricscad', 'run_autocad', 'run_cross', 'run_libredwg', 'run_' + 'cad' + 'craft'):
        fake = types.ModuleType('generators.' + module_name)
        fake.TOPICS = {'example': 'feature_example'} if module_name != 'run_features' else ['example']
        fake.PAIRS = {}
        fake.main = lambda *a, **k: None
        fake.run_pair = lambda *a, **k: None
        monkeypatch.setitem(sys.modules, fake.__name__, fake)
        import generators
        monkeypatch.setattr(generators, module_name, fake, raising=False)
    monkeypatch.setattr(sys, 'argv', ['regenerate.py', '--intent', 'feature_example'])
    regenerate.main()
    assert 'readme' not in events
    events.clear()
    monkeypatch.setattr(sys, 'argv', ['regenerate.py'])
    regenerate.main()
    assert events.index('rebuild') < events.index('readme')
    assert readme_roots == [tmp_path]


def test_w3_cli_write_and_refresh_function_produce_same_readme(monkeypatch, tmp_path):
    from generators import readme_tables
    roots = [tmp_path / 'function', tmp_path / 'cli']
    for root in roots:
        root.mkdir()
        original = '\n'.join(f'<!-- readme-table:{i} -->\nstale\n<!-- /readme-table:{i} -->' for i, _ in enumerate(readme_tables.tables(root)))
        (root / 'README.md').write_text(original)
    readme_tables.write_readme(roots[0])
    monkeypatch.setattr(sys, 'argv', ['readme_tables', '--root', str(roots[1]), '--write'])
    runpy.run_module('generators.readme_tables', run_name='__main__')
    assert (roots[0] / 'README.md').read_bytes() == (roots[1] / 'README.md').read_bytes()
    assert (roots[0] / 'README.md').read_text() != original
