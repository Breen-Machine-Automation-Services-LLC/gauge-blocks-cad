"""LibreDWG tools, output validation, and native command environment."""
from pathlib import Path
import hashlib
from functools import lru_cache
import os
import re
import subprocess
import ezdxf
from programs.settings import SETTINGS
from generators.authoring_common import VERSIONS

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
