"""LibreDWG tools, output validation, and native command environment."""
from pathlib import Path
import hashlib
import json
from functools import lru_cache
import os
import re
import subprocess
import shutil
import tempfile
from collections import Counter
from io import StringIO
import ezdxf
from programs.settings import SETTINGS
from generators.authoring_common import VERSIONS
from programs import privacy
from generators.libredwg import builder
from regenerate import write_json

HANG = 'LibreDWG hung or did not reach the file'

ASSET_DIR = Path('/dev/shm/gauge-blocks-cad')
SENTINEL = b'AutoCAD Binary DXF\r\n\x1a\x00'


def installation():
    prefix = Path(SETTINGS.get('libredwg_prefix', '/opt/libredwg'))
    paths = [prefix / 'lib/libredwg.so', *(prefix / 'bin' / name for name in ('dwgwrite', 'dwg2dxf', 'dwgread'))]
    signature = tuple((path.stat().st_mtime_ns, path.stat().st_ctime_ns, path.stat().st_size) if path.exists() else None for path in paths)
    return _installation(str(prefix), os.environ.get('LIBREDWG_EXPECTED_VERSION', SETTINGS.get('libredwg_expected_version', '0.15')), signature)


@lru_cache(maxsize=16)
def _installation(configured_prefix, expected, signature):
    prefix = Path(configured_prefix)
    for name in ('dwgwrite', 'dwg2dxf', 'dwgread'):
        if not (prefix / 'bin' / name).is_file() or not os.access(prefix / 'bin' / name, os.X_OK):
            raise RuntimeError('libredwg_prefix does not contain ' + name)
    library = prefix / 'lib/libredwg.so'
    if not library.is_file():
        raise RuntimeError('libredwg_prefix does not contain lib/libredwg.so')
    result = subprocess.run([str(prefix / 'bin/dwgwrite'), '--version'],
                            env=environment(prefix, prefix), capture_output=True, text=True, timeout=10)
    match = re.search(r'\b\d+\.\d+(?:\.\d+)?\b', result.stdout.splitlines()[0])
    if not match:
        raise RuntimeError('libredwg_prefix: cannot read dwgwrite version')
    found = match.group()
    expected = os.environ.get('LIBREDWG_EXPECTED_VERSION', SETTINGS.get('libredwg_expected_version', '0.15'))
    if found != expected:
        raise RuntimeError(f'LibreDWG version {found} does not match expected {expected}; re-measure the capability map and update libredwg_expected_version')
    sha = hashlib.sha256(library.read_bytes()).hexdigest()[:16]
    return prefix, f'{found} (GNU release, local build, libredwg.so sha256 {sha})'


def environment(prefix, staging):
    return dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), LD_LIBRARY_PATH=str(prefix / 'lib'),
                LC_ALL='C', TZ='UTC', HOME=str(staging))


def validate_container(path, version, encoding):
    data = path.read_bytes()
    requested = VERSIONS[version]
    if path.suffix == '.dwg':
        found = data[:6].decode('ascii', errors='replace')
        if found != requested:
            raise ValueError(f'LibreDWG wrote {found} instead of {requested}')
        return
    if version == 'R12':
        forbidden = (b'CLASSES', b'MTEXT', b'LWPOLYLINE', b'HATCH', b'IMAGE', b'IMAGEDEF', b'LAYOUT', b'ACAD_TABLE', b'ACAD_PROXY_ENTITY')
        if any(re.search(rb'(?<![A-Z_])' + name + rb'(?![A-Z_])', data) for name in forbidden):
            raise ValueError('LibreDWG wrote R13+ content instead of R12 structure')
    records = b'BLOCK_RECORD' in data
    if records != (version != 'R12'):
        raise ValueError(f'LibreDWG wrote {"BLOCK_RECORD table" if records else "no BLOCK_RECORD table"} instead of {version} structure')
    binary = data.startswith(SENTINEL)
    if binary != (encoding == 'binary'):
        raise ValueError(f'LibreDWG wrote {"binary" if binary else "ASCII"} instead of {encoding}')
    if binary:
        from ezdxf.lldxf.tagger import binary_tags_loader
        try:
            tags = iter(binary_tags_loader(data))
            label = next((next(tags).value for tag in tags if tag.code == 9 and tag.value == '$ACADVER'), None)
        except Exception as exc:
            raise ValueError('LibreDWG wrote an invalid DXF version header') from exc
    else:
        match = re.search(rb'(?m)^\s*9\s*\r?\n\$ACADVER\s*\r?\n\s*1\s*\r?\n(AC[0-9]+)\s*$', data)
        label = match.group(1).decode('ascii') if match else None
    if label != requested:
        raise ValueError(f'LibreDWG wrote {label or "unknown version"} instead of {requested}')
    try:
        doc = ezdxf.readfile(path)
    except Exception as exc:
        # A correctly identified container remains evidence for a reader refusal.
        if requested.encode() not in data:
            raise ValueError(f'LibreDWG wrote unknown version instead of {requested}')
        return exc
    if doc.dxfversion != requested:
        raise ValueError(f'LibreDWG wrote {doc.dxfversion} instead of {requested}')
    if version == 'R12':
        forbidden = (b'CLASSES', b'MTEXT', b'LWPOLYLINE', b'HATCH', b'IMAGE', b'IMAGEDEF', b'LAYOUT', b'ACAD_TABLE', b'ACAD_PROXY_ENTITY')
        if any(re.search(rb'(?<![A-Z_])' + name + rb'(?![A-Z_])', data) for name in forbidden):
            raise ValueError('LibreDWG wrote R13+ content instead of R12 structure')
    records = b'BLOCK_RECORD' in data
    if records != (version != 'R12'):
        raise ValueError(f'LibreDWG wrote {"BLOCK_RECORD table" if records else "no BLOCK_RECORD table"} instead of {version} structure')


class WriterFailure(Exception):
    def __init__(self, outcome, detail):
        self.outcome, self.detail = outcome, detail
        super().__init__(detail)


def _messages(text, staging, prefix):
    counts = Counter()
    for line in text.splitlines():
        if line.startswith(prefix):
            line = re.sub(r'(?:/[^\s:]+)+', '<out>', line)
            counts[re.sub(r'\d+', '#', line)] += 1
    return dict(counts)


def self_read(launcher, prefix, drawing, staging):
    """Keep optional self-reader failures separate from independent measurements."""
    try:
        result = launcher.run([str(prefix / 'bin/dwgread'), '-O', 'DXF', str(drawing)], staging,
                              environment(prefix, staging), SETTINGS.get('libredwg_timeout_seconds', 120))
        errors = sum(line.startswith('ERROR') for line in (result.stdout + '\n' + result.stderr).splitlines())
        if result.timed_out or result.returncode or errors:
            return None
        return ezdxf.read(StringIO(result.stdout)), errors
    except Exception:
        return None


def run_step(launcher, prefix, staging, tool, args, version, binary, attempt, steps, reader_errors=None):
    result = launcher.run([str(prefix / 'bin' / tool), *map(str, args)], staging,
                          environment(prefix, staging), SETTINGS.get('libredwg_timeout_seconds', 120))
    text = result.stdout + '\n' + result.stderr
    errors = [s for s in text.splitlines() if s.startswith('ERROR')]
    outcome = 'tool_hang' if result.timed_out else 'tool_failed' if result.returncode or errors else 'ok'
    step = dict(tool=tool, version=version, binary=binary, returncode=result.returncode,
                attempt=attempt, warnings=_messages(text, staging, 'Warning'),
                errors=_messages(text, staging, 'ERROR'), outcome=outcome)
    steps.append(step)
    if outcome == 'tool_hang':
        raise WriterFailure(outcome, HANG)
    if outcome == 'tool_failed':
        detail = (errors or [result.stderr.strip() or result.stdout.strip() or f'exit {result.returncode}'])[0]
        raise WriterFailure(outcome, 'LibreDWG could not write this drawing: ' + detail.replace(str(staging), '<out>'))
    output = Path(args[args.index('-o') + 1])
    if not output.is_file() or not output.stat().st_size:
        step['outcome'] = 'no_output'
        raise WriterFailure('no_output', 'LibreDWG produced no output')
    try:
        privacy.assert_clean(output)
    except privacy.PrivacyError:
        step['outcome'] = 'privacy'
        raise WriterFailure('privacy', 'Privacy scan rejected this output')
    try:
        error = validate_container(output, version, 'binary' if binary else 'ASCII')
        if error is not None and reader_errors is not None:
            reader_errors[output.name] = privacy.scrub_detail(f'{type(error).__name__}: {error}')
    except ValueError as exc:
        step['outcome'] = 'wrong_container'
        raise WriterFailure('wrong_container', str(exc)) from exc
    return output


def build_documents(root, selected):
    documents = {}
    for topic, iid in selected.items():
        intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
        for version in VERSIONS:
            doc = builder.build_topic(topic, intent, version, root)
            builder.check_document(doc)
            if doc['FILEHEADER']['version'] != VERSIONS[version]:
                raise builder.RecipeError('recipe_error: wrong requested version')
            documents[topic, version] = doc
    return documents


def _source_version(version):
    return '2000' if version == 'R12' else version


def author_groups(destinations):
    groups = {}
    for dest in destinations:
        version = _source_version(dest.stem.rsplit('_', 2)[-2])
        groups.setdefault(version, []).append(dest)
    return [(version, groups[version]) for version in VERSIONS if version in groups]


def drawing_route(version, encoding, dwg):
    source_version = _source_version(version)
    route = f'dwgwrite -I JSON --as r{source_version}'
    if not dwg:
        route += ' > dwg2dxf ' + ('-b ' if encoding == 'binary' else '') + '--as r' + ('12' if version == 'R12' else version)
    return route


def author_group(launcher, prefix, staging, topic, version, recipe, group, attempt,
                 steps, reader_errors, failures, run_step=run_step):
    dwg = staging / f'{topic}_{version}_binary.dwg'
    run_step(launcher, prefix, staging, 'dwgwrite', ['-y', '-I', 'JSON', '--as', 'r'+version, '-o', dwg, recipe], version, True, attempt, steps)
    outputs = {dwg.name: dwg}
    for dest in group:
        if dest.suffix == '.dwg':
            continue
        v, enc = dest.stem.rsplit('_', 2)[-2:]
        args = ['-y', '--as', 'r'+('12' if v == 'R12' else v)]
        if enc == 'binary':
            args.append('-b')
        args += ['-o', staging / dest.name, dwg]
        try:
            outputs[dest.name] = run_step(launcher, prefix, staging, 'dwg2dxf', args, v, enc == 'binary', attempt, steps, reader_errors)
        except Exception as error:
            exc = error if isinstance(error, WriterFailure) else WriterFailure('unclassified', 'LibreDWG run failed: unclassified: ' + privacy.scrub_detail(error))
            if exc.outcome == 'tool_hang':
                raise
            failures[dest.name] = exc.detail
    return dwg, outputs


def copy_drawing(source, dest):
    shutil.copyfile(source, dest)


def publish_drawing(source, dest, meta, doc, publish):
    with tempfile.TemporaryDirectory(prefix='.publish-', dir=dest.parent) as staging:
        staged = Path(staging) / source.name
        copy_drawing(source, staged)
        doc.filename = str(staged)
        # Force rebuilds the recipe; unchanged semantic content retains drawing bytes.
        publish(staged, dest, meta, force=False, doc=doc)


def write_recipe(staging, topic, version, document):
    recipe = staging / f'{topic}_{version}.json'
    write_json(recipe, document)
    return recipe


def stage_assets(root, topic, asset_dir):
    if topic == 'j_raster':
        from generators.authoring_bricscad import stage_raster
        stage_raster(root, asset_dir)
