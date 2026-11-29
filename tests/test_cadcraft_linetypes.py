"""Recipes define nonstandard linetypes before assigning them."""
import copy
import json
from pathlib import Path
import re

import ezdxf
import pytest

ROOT = Path(__file__).resolve().parents[1]


def undefined_linetypes(recipe):
    defined = {'BYLAYER', 'BYBLOCK', 'CONTINUOUS'}
    missing = []
    for feature in recipe:
        for item in feature['commands']:
            command = item.get('command', '')
            params = item.get('params', {})
            code = params.get('code', '')
            # Table entries use group 2 for the name; group 6 assigns a reference.
            if command == 'lisp':
                for form in re.split(r'\(entmake[x]?\s+', code, flags=re.I)[1:]:
                    if re.search(r'\(0\s*\.\s*"LTYPE"\)', form, re.I):
                        name = re.search(r'\(2\s*\.\s*"([^"]+)"\)', form)
                        if name:
                            defined.add(name[1].upper())
                    missing.extend(name for name in re.findall(r'\(6\s*\.\s*"([^"]+)"\)', form)
                                   if name.upper() not in defined)
            if command == 'linetype':
                text = params.get('text', '')
                defined.update(name.upper() for name in re.findall(r'^\*([^,\n]+),', text, re.M))
                load = params.get('load')
                if load and not text and load != '*':
                    defined.add(load.upper())
            references = [v for k, v in params.items() if k.lower() == 'linetype']
            if command == 'linetype' and 'current' in params:
                references.append(params['current'])
            missing.extend(name for name in references if name.upper() not in defined)
    return missing


def test_every_recipe_defines_linetypes():
    for path in sorted((ROOT / 'generators/cadcraft').glob('*.json')):
        assert not undefined_linetypes(json.loads(path.read_text())), path


def test_missing_custom_definition_fails():
    recipe = json.loads((ROOT / 'generators/cadcraft/b_geometry.json').read_text())
    original = copy.deepcopy(recipe)
    feature = next(f for f in original if f['feature'] == 'F35_linetype_custom')
    feature['commands'] = [c for c in feature['commands'] if c['command'] != 'linetype']
    assert undefined_linetypes(original) == ['F35CUSTOM']


@pytest.mark.parametrize('definition', [
    dict(command='linetype', params=dict(load='SYNTH', text='*SYNTH,Synthetic\nA,4,-2\n')),
    dict(command='lisp', params=dict(code='(entmake \'((0 . "LTYPE") (2 . "SYNTH")))')),
])
def test_command_and_entmake_references(definition):
    reference = dict(command='layer.new', params=dict(name='Synthetic', linetype='SYNTH'))
    assert undefined_linetypes([dict(commands=[reference])]) == ['SYNTH']
    assert not undefined_linetypes([dict(commands=[definition, reference])])


def test_native_geometry_pattern_and_audit():
    paths = sorted((ROOT / 'native/cadcraft').glob('b_geometry_*.dxf'))
    assert len(paths) == 12
    for path in paths:
        doc = ezdxf.readfile(path)
        ltype = doc.linetypes.get('F35CUSTOM')
        assert ltype.dxf.description == 'custom dash dot'
        assert [(tag.code, tag.value) for tag in ltype.pattern_tags.tags if tag.code in (40, 49)] == [
            (40, 8.0), (49, 4.0), (49, -2.0), (49, 0.0), (49, -2.0)]
        audit = doc.audit()
        assert not audit.errors and not audit.fixes, path
