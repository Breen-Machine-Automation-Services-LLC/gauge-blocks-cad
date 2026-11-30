"""Privacy scan: no saved drawing may carry the machine login name or a real person's name.

The scan also rejects local filesystem path prefixes in saved drawings, allowing the fixed AutoCAD authoring transfer
folder Z:\\native-authoring\\ and the AutoCAD authoring VM profile C:\\Users\\BMAS\\ because they identify the authoring
environment, not a person or this machine. BricsCAD attaches images from the fixed neutral folder
/dev/shm/gauge-blocks-cad/ (ASSET_DIR in generators/run_bricscad.py), so its drawings hold that path.
The scan is byte level. A name can be stored as single-byte text (DXF, DWG 2000 summary information) or as UTF-16LE
text (DWG 2007 and later summary information), so both encodings are searched, case-insensitively. DWG 2004 and later
compress some header sections, so this scan has limited power on those sections; programs/CAPABILITIES.md records the
power test that shows which output formats expose an unneutralized name to this scan.
"""
from pathlib import Path
import pwd, os, socket

# Fixed tokens: the login name, the Windows account of the legacy install, and the full name for the login.
from programs.settings import SETTINGS
TOKENS = SETTINGS.get('privacy_tokens', [])


class PrivacyError(RuntimeError):
    pass


def tokens():
    found = list(TOKENS)
    found.append(pwd.getpwuid(os.getuid()).pw_name.lower())
    try:
        gecos = pwd.getpwuid(os.getuid()).pw_gecos.split(',')[0].strip()
        if gecos and gecos.lower() not in found:
            found.append(gecos.lower())
    except KeyError:
        pass
    host = socket.gethostname().strip().lower()   # BricsCAD's lock file names the host, which here carries a first name
    if host and host not in found:
        found.append(host)
    return found


def scan_bytes(data):
    """Return the list of (token, encoding) hits in a byte string."""
    low = data.lower()
    hits = []
    for t in tokens():
        for enc in ('ascii', 'utf-16-le'):
            needle = t.encode(enc)
            if needle in low:
                hits.append((t, enc))
    return hits


LOCAL_PATH_PREFIXES = ('/home/', '/tmp/', '/run/media/', '/var/tmp/', ':\\users\\')
# This is the AutoCAD authoring VM's account.
AUTHORING_VM_ACCOUNT = 'bmas'


def scan_local_paths(data):
    """Return local path prefix and encoding hits in a byte string."""
    low = data.lower()
    hits = []
    for prefix in LOCAL_PATH_PREFIXES:
        for encoding in ('ascii', 'utf-16-le'):
            needle = prefix.encode(encoding)
            occurrences = low.split(needle)[1:]
            allowed = (AUTHORING_VM_ACCOUNT + '\\').encode(encoding)
            if any(prefix != ':\\users\\' or not suffix.startswith(allowed) for suffix in occurrences):
                hits.append((prefix, encoding))
    return hits


def scan(path):
    return scan_bytes(Path(path).read_bytes())


def assert_clean(path):
    data = Path(path).read_bytes()
    hits = scan_bytes(data) + scan_local_paths(data)
    if hits:
        details = ', '.join(f'{token} ({encoding})' for token, encoding in hits)
        raise PrivacyError(f'{path}: found {details}; the writer was not neutralized (see programs/CAPABILITIES.md)')


def scrub_detail(value):
    """Replace local filenames in published reader and tool messages."""
    import re
    text = re.sub(r"(?:[A-Za-z]:[\\/]|/)[^\s\"'<>]+", "<out>", str(value))
    if scan_local_paths(text.encode()):
        raise PrivacyError("Local path remains in result detail")
    return text
