"""Build and validate authored LibreDWG documents without launching tools."""
from pathlib import Path
import hashlib
import importlib.util
import json
from generators.authoring_common import VERSIONS
from .graph import Drawing
from .recipe_common import identity

class RecipeError(ValueError):
    pass


def _construct(topic, intent, root):
    folder = root / 'generators/libredwg'
    spec = importlib.util.spec_from_file_location('generators.libredwg._recipe_' + topic, folder / (topic + '.py'))
    recipe = importlib.util.module_from_spec(spec)
    exec(compile((folder / (topic + '.py')).read_bytes(), str(folder / (topic + '.py')), 'exec'), recipe.__dict__)
    if not isinstance(recipe.RECIPE, dict):
        raise RecipeError('RECIPE must be a dictionary')
    graph = Drawing(root)
    for feature in intent.get('features', []):
        if feature.startswith('F'):
            graph.layer(feature)
    recipe.construct(graph, intent)
    identity(graph, intent['intent_id'])
    return graph


def recipe_files(topic, root=None):
    from generators.autolisp import TOPICS
    root = Path(__file__).resolve().parents[2] if root is None else Path(root)
    folder = root / 'generators/libredwg'
    intent = json.loads((root / 'intent' / (TOPICS[topic] + '.json')).read_text())
    recipe = folder / (topic + '.py')
    if not recipe.exists():
        return [folder / (topic + '.json')]
    graph = _construct(topic, intent, root)
    sources = graph.sources | {recipe, folder / 'graph.py', folder / 'builder.py', folder / 'recipe_common.py'}
    if topic == 'k_regions_solids':
        sources.add(folder / 'templates/solid_seed.json')
    for source in list(sources):
        if source.suffix == '.json':
            command = (folder / 'templates/skeleton.dwgadd' if source.name == 'skeleton.json' else source.with_suffix('.dwgadd'))
            if command.exists():
                sources.add(command)
    return sorted(sources)


def recipe_digest(topic, root):
    base = Path(root)
    digest = hashlib.sha256()
    for source in sorted(recipe_files(topic, root)):
        rel = source.relative_to(base).as_posix()
        digest.update(rel.encode() + b'\0' + (root / rel).read_bytes() + b'\0')
    return digest.hexdigest()


def build_topic(topic, intent, version, root):
    root = Path(root)
    folder = root / 'generators/libredwg'
    try:
        if (folder / (topic + '.json')).exists():
            doc = json.loads((folder / (topic + '.json')).read_text())
        else:
            graph = _construct(topic, intent, root)
            doc = graph.finish()
        def absolute(value):
            if isinstance(value, dict):
                return {key: absolute(child) for key, child in value.items()}
            if isinstance(value, list):
                if len(value) == 4 and all(type(v) is int for v in value) and value[0] in (6, 8, 10, 12):
                    target = value[3]
                    return [4, max(1, (target.bit_length()+7)//8), target, target] if target else [0,0,0,0]
                return [absolute(child) for child in value]
            return value
        doc = absolute(doc)
        doc['FILEHEADER']['version'] = VERSIONS[version]
        # Fixed synthetic metadata keeps repeated authoring deterministic.
        for key in ('TDCREATE', 'TDUPDATE', 'TDINDWG', 'TDUSRTIMER'):
            if key in doc['HEADER']:
                doc['HEADER'][key] = [2451545, 0]
        for obj in doc['OBJECTS']:
            handle = obj['handle']
            obj['handle'] = [handle[0], max(1, (handle[2].bit_length()+7)//8), handle[2], handle[2]]
            if obj.get('entity') in ('TEXT', 'MTEXT'):
                obj.pop('tag', None)
            if obj.get('entity') in ('SPLINE', 'WIPEOUT', 'IMAGE', 'REGION'):
                obj.pop('extrusion', None)
            if obj.get('object') == 'IMAGEDEF_REACTOR':
                obj['ownerhandle'] = obj.pop('imagedef', [0, 0, 0, 0])
            if obj.get('object') == 'IMAGEDEF':
                obj['file_path'] = '/dev/shm/gauge-blocks-cad/J_img.png'
        for obj in doc['OBJECTS']:
            entries = obj.get('eed', [])
            starts = [i for i, e in enumerate(entries) if e.get('size', 0)]
            for begin, end in zip(starts, starts[1:] + [len(entries)]):
                size = 0
                for entry in entries[begin:end]:
                    code = entry['code']
                    value = entry['value']
                    if code == 0:
                        size += 3 + len(value.encode('utf-16-le')) if version not in ('R12', '2000', '2004') else 4 + len(value.encode())
                    elif code == 2:
                        entry['value'] = 0 if value == '{' else 1
                        size += 2
                    elif code == 70:
                        size += 3
                    else:
                        size += 9
                entries[begin]['size'] = size
        return doc
    except RecipeError:
        raise
    except Exception as exc:
        raise RecipeError('recipe_error: ' + str(exc)) from exc


def check_document(doc):
    try:
        if not isinstance(doc, dict):
            raise RecipeError('recipe_error: document must be an object')
        if not {'FILEHEADER', 'HEADER', 'CLASSES', 'OBJECTS'} <= doc.keys():
            raise RecipeError('recipe_error: missing document section')
        if not isinstance(doc['HEADER'], dict) or not isinstance(doc['CLASSES'], list) or not isinstance(doc['OBJECTS'], list):
            raise RecipeError('recipe_error: invalid document section type')
        if doc['FILEHEADER']['version'] not in VERSIONS.values():
            raise RecipeError('recipe_error: invalid version')
        handles = set()
        for obj in doc['OBJECTS']:
            h = obj['handle']
            if len(h) != 4 or h[2] != h[3] or h[2] in handles:
                raise RecipeError('recipe_error: invalid or duplicate handle')
            handles.add(h[2])
        def visit(value, key=''):
            if isinstance(value, dict):
                for k, child in value.items():
                    if k not in ('handle', 'HANDSEED'):
                        visit(child, k)
            elif isinstance(value, list):
                if len(value) == 4 and all(type(v) is int for v in value) and value[0] in (0, 2, 3, 4, 5) and value[2] == value[3]:
                    if value[2] and value[2] not in handles:
                        raise RecipeError('recipe_error: dangling reference ' + str(value))
                else:
                    for child in value:
                        visit(child, key)
        visit(doc)
        app = next(o for o in doc['OBJECTS'] if o.get('object') == 'APPID' and o.get('name') == 'ZEV_IDENTITY')
        block = next(o for o in doc['OBJECTS'] if o.get('entity') == 'BLOCK' and o.get('name') == '*MODEL_SPACE')
        identity_entries = block.get('eed', [])
        if (len([e for e in identity_entries if e.get('code') == 0 and isinstance(e.get('value'), str)]) < 2 or
                not any(e.get('handle', [0,0,0])[2] == app['handle'][2] for e in identity_entries)):
            raise RecipeError('recipe_error: missing model-space identity')
    except (KeyError, TypeError, StopIteration, AttributeError, IndexError) as exc:
        raise RecipeError('recipe_error: invalid document or missing identity') from exc
