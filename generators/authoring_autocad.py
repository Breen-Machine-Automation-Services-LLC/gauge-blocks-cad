"""Native AutoCAD startup commands and save command text."""
from pathlib import Path
from generators.authoring_common import quote

def native_script(topic, work, win):
    """Build one topic in the startup drawing."""
    name, intent = topic
    work = Path(work)
    folder = quote(win(work))
    lines = ['FILEDIA', '0', 'CMDDIA', '0', 'SDI', '1',
             '(setvar "LOGFILEPATH" ' + quote(win(work / 'out') + '/') + ')', 'LOGFILEON',
             '(if (not (vl-string-search ' + folder + ' (getvar "TRUSTEDPATHS"))) '
             '(setvar "TRUSTEDPATHS" (strcat (getvar "TRUSTEDPATHS") ";" ' + folder + ')))',
             '(setq *out-dir* ' + quote(win(work / 'out') + '/') + ')',
             '(setq *asset-dir* ' + quote(win(work) + '/') + ')',
             '(setq *topic* ' + quote(name) + ' *intent* ' + quote(intent) + ')',
             '(setq *program* "autocad")',
             '(load ' + quote(win(work / 'common.lsp')) + ')',
             '(load ' + quote(win(work / 'autocad.lsp')) + ')',
             '(load ' + quote(win(work / (name + '.lsp'))) + ')', '(mk-main)']
    return '\r\n'.join(lines) + '\r\n'



def outputs(root, topic, versions):
    return sorted(root / 'native/autocad' / f'{topic}_{v}_{enc}.{fmt}'
                  for v in versions for fmt, enc in
                  [('dxf', 'ASCII'), ('dxf', 'binary'), ('dwg', 'binary')]
                  if fmt != 'dwg' or v != 'R12')



def stage_raster(root, folder):
    import shutil
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / 'native/ezdxf/J_img.png', folder / 'J_img.png')
