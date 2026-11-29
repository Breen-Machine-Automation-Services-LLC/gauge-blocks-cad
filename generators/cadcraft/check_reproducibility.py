"""Author every CADCraft topic twice and compare saved content digests without ODA."""
from collections import Counter
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import ezdxf
from ezdxf.lldxf.tagwriter import TagCollector
from checker.core import VOLATILE
from generators import run_cadcraft


def differing_records(first, second):
    a, b = ezdxf.readfile(first), ezdxf.readfile(second)
    headers = [dict(header=k, first=str(a.header.get(k)), second=str(b.header.get(k)))
               for k in set(a.header.varnames()) | set(b.header.varnames())
               if k not in VOLATILE and a.header.get(k) != b.header.get(k)]
    def records(doc):
        return {e.dxf.handle: (e.dxftype(), [(t.code, str(t.value))
                 for t in TagCollector.dxftags(e, dxfversion='AC1032')])
                for e in doc.entitydb.values() if e.is_alive}
    left, right = records(a), records(b)
    return headers + [dict(handle=h, first=left.get(h), second=right.get(h))
                      for h in sorted(left.keys() | right.keys()) if left.get(h) != right.get(h)]


def main():
    counts, differences = {}, []
    with tempfile.TemporaryDirectory(prefix='cadcraft-reproduce-') as tmp:
        snapshot = Path(tmp)
        with redirect_stdout(io.StringIO()):
            run_cadcraft.main(force=True, author_only=True)
        files = [p for topic in run_cadcraft.TOPICS for p in run_cadcraft._outputs(ROOT, topic)]
        for p in files:
            shutil.copyfile(p, snapshot / p.name)
            side = p.with_suffix(p.suffix + '.provenance.json')
            shutil.copyfile(side, snapshot / side.name)
        with redirect_stdout(io.StringIO()):
            run_cadcraft.main(force=True, author_only=True)
        for p in files:
            side = p.with_suffix(p.suffix + '.provenance.json')
            old = json.loads((snapshot / side.name).read_text())
            new = json.loads(side.read_text())
            equal = old['content_digest'] == new['content_digest']
            key = old['version'] + ' ' + old['format']
            count = counts.setdefault(key, Counter())
            count['equal' if equal else 'different'] += 1
            if not equal:
                records = differing_records(snapshot / p.name, p) if p.suffix == '.dxf' else []
                differences.append(dict(file=p.name, records=records,
                    detail='CADCraft self-read DWG digest differs' if p.suffix == '.dwg' else 'Direct DXF digest differs'))
    print(json.dumps(dict(counts=counts, differences=differences), indent=2))


if __name__ == '__main__':
    main()
