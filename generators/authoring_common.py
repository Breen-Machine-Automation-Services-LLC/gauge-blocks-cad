"""Shared authoring version identifiers and CAD path text."""
from pathlib import Path, PureWindowsPath

VERSIONS={'2000':'AC1015','2004':'AC1018','2007':'AC1021','2010':'AC1024','2013':'AC1027','2018':'AC1032','R12':'AC1009'}

def quote(value):
    return '"' + str(value).replace('\\', '/').replace('"', '\\"') + '"'


def win(path, transfer, windows):
    rel = Path(path).resolve().relative_to(transfer.resolve())
    return str(PureWindowsPath(windows, *rel.parts)).replace('\\', '/')

