"""Native BricsCAD command text and neutral raster location."""
from pathlib import Path

ASSET_DIR = Path("/dev/shm/gauge-blocks-cad")

def native_script(topic, iid, work, root):
    from generators.authoring_common import quote
    folder = root / 'generators/autolisp'
    return ('(setvar "FILEDIA" 0)\n(setvar "CMDECHO" 0)\n'
            '(setq *program* "bricscad")\n'
            f'(setq *out-dir* {quote(str(work / "out") + "/")})\n'
            f'(setq *asset-dir* {quote(str(ASSET_DIR) + "/")})\n'
            f'(setq *topic* {quote(topic)})\n(setq *intent* {quote(iid)})\n'
            + ''.join(f'(load {quote(folder / (name + ".lsp"))})\n'
                      for name in ('common', 'bricscad', topic))
            + '(mk-main)\n_.QUIT _Y\n')


TYPES={('DXF','R12'):1,('DXF','2000'):13,('DXF','2004'):25,('DXF','2007'):37,('DXF','2010'):49,('DXF','2013'):61,('DXF','2018'):65,
       ('DWG','2000'):12,('DWG','2004'):24,('DWG','2007'):36,('DWG','2010'):48,('DWG','2013'):60,('DWG','2018'):64}

def save_spec(format,version,encoding):
 if format=='DXF' and encoding=='binary':return 'B:'+version
 if format=='DWG' and encoding!='binary':raise ValueError('DWG requires binary encoding')
 if (format,version) not in TYPES:raise ValueError(f'BricsCAD cannot write {format} {version}')
 return str(TYPES[(format,version)])


def outputs(root, topic, versions):
    return sorted(root / 'native/bricscad' / f'{topic}_{v}_{enc}.{fmt}'
                  for v in versions for fmt, enc in
                  [('dxf', 'ASCII'), ('dxf', 'binary'), ('dwg', 'binary')]
                  if fmt != 'dwg' or v != 'R12')



def stage_raster(root, folder):
    import shutil
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / 'native/ezdxf/J_img.png', folder / 'J_img.png')
