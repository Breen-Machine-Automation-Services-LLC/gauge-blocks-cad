"""Match native DXF repairs to explicit declarations of writer output."""
from collections import Counter
import json
import re

import ezdxf


def normalize(message):
    """Ignore hexadecimal handles while retaining the repair and entity type."""
    return re.sub(r'#[0-9A-Fa-f]+\b', '#<handle>', message)


def check_native_audits(root):
    """Return file-specific failures without saving audited documents."""
    failures = []
    for folder in sorted((root / 'native').glob('*')):
        if not folder.is_dir():
            continue
        declaration = folder / 'audit.json'
        try:
            declared = json.loads(declaration.read_text()) if declaration.exists() else {}
            if not isinstance(declared, dict):
                raise ValueError('audit declarations must map drawing stems to repairs')
            for stem, entries in declared.items():
                if not isinstance(entries, list):
                    raise ValueError(f'{stem}: repairs must be a list')
                for entry in entries:
                    if (not isinstance(entry.get('message'), str) or
                            not isinstance(entry.get('cause'), str) or
                            not entry['cause'].strip() or '\n' in entry['cause']):
                        raise ValueError(f'{stem}: each repair needs a message and one-line cause')
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            failures.append((declaration, str(exc)))
            continue
        for path in sorted(folder.glob('*.dxf')):
            try:
                audit = ezdxf.readfile(path).audit()
                for error in audit.errors:
                    failures.append((path, 'audit error: ' + normalize(error.message)))
                actual = Counter(normalize(fix.message) for fix in audit.fixes)
                expected = Counter(entry['message'] for entry in declared.get(path.stem, []))
                for message, count in (actual - expected).items():
                    failures.append((path, f'undeclared audit repair ({count}): {message}'))
                for message, count in (expected - actual).items():
                    failures.append((path, f'declared audit repair no longer occurs ({count}): {message}'))
            except (OSError, ezdxf.DXFError, AttributeError, IndexError) as exc:
                failures.append((path, f'audit failed: {exc}'))
    return failures
