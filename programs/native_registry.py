"""Guard all native-program registrations by inspecting their real structures."""
from pathlib import Path
import ast
import json

ROOT = Path(__file__).resolve().parents[1]


def _tree(name):
    return ast.parse((ROOT / name).read_text())


def _dict_keys(tree):
    return {key.value for node in ast.walk(tree) if isinstance(node, ast.Dict)
            for key in node.keys if isinstance(key, ast.Constant) and isinstance(key.value, str)}


def _closed_values(tree, variable):
    values = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == variable:
            for item in node.comparators:
                if isinstance(item, (ast.Tuple, ast.List)):
                    values.update(e.value for e in item.elts if isinstance(e, ast.Constant))
                elif isinstance(item, ast.Constant):
                    values.add(item.value)
    return values


def native_sites():
    from checker.scoring import ENGINES
    from programs.adapters import ADAPTERS
    from generators.readme_tables import NAMES
    scoring = _tree('checker/scoring.py')
    artifact = _tree('checker/check_artifacts.py')
    attribution = _tree('checker/attribution.py')
    regen = _tree('regenerate.py')
    flags = {arg.value.removeprefix('--with-') for node in ast.walk(regen)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'add_argument'
             for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith('--with-')}
    flags.add('ezdxf')
    schema = json.loads((ROOT / 'intent/provenance.schema.json').read_text())['properties']['program']['enum']
    supported = _closed_values(scoring, 'program') | {'ezdxf'}
    artifact_tuple = {e.value for node in ast.walk(artifact) if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == 'native_program' for e in node.iter.elts if isinstance(e, ast.Constant)}
    runner_map = {key.value for node in ast.walk(artifact) if isinstance(node, ast.FunctionDef) and node.name == 'check_native_sidecars' for child in ast.walk(node) if isinstance(child, ast.Dict) for key in child.keys if isinstance(key, ast.Constant)}
    artifact_programs = (artifact_tuple & runner_map) | {'ezdxf'}
    names = {key.value for node in ast.walk(attribution) if isinstance(node, ast.FunctionDef) and node.name == 'display_program' for child in ast.walk(node) if isinstance(child, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'names' for t in child.targets) and isinstance(child.value, ast.Dict) for key in child.value.keys if isinstance(key, ast.Constant)} | {'ezdxf'}
    return dict(engines=lambda p: p in ENGINES,
                native_input=lambda p: p in supported,
                check_artifacts=lambda p: p in artifact_programs,
                readme_names=lambda p: p in NAMES,
                display_program=lambda p: p in names,
                regenerate_flag=lambda p: p in flags,
                schema_enum=lambda p: p in schema,
                adapters=lambda p: p in ADAPTERS)


def native_programs(root):
    root = Path(root)
    caps = json.loads((root / 'programs/capabilities.json').read_text())
    return sorted(p for p in caps if (root / 'native' / p).is_dir() or
                  (root / 'generators' / ('run_' + p + '.py')).is_file())


def missing_sites(root):
    sites = native_sites()
    return {p: missing for p in native_programs(root)
            if (missing := sorted(name for name, registered in sites.items() if not registered(p)))}
