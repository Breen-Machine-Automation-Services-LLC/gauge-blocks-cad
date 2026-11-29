"""Compare combined native DXFs with isolated capability-map field observations."""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import ezdxf
from checker.core import compare
from generators.run_bricscad import mark_gaps
from generators.autolisp import TOPICS


def measure(capmap, root=ROOT):
    isolated = json.loads((capmap / 'results.json').read_text())
    gaps = json.loads((root / 'native/cadcraft/gaps.json').read_text())
    summary, regressions, details = [], [], []
    for topic, iid in TOPICS.items():
        intent = json.loads((root / 'intent' / (iid + '.json')).read_text())
        doc = ezdxf.readfile(root / 'native/cadcraft' / (topic + '_2018_ASCII.dxf'))
        rows = mark_gaps(compare(doc, intent, 'ezdxf ' + ezdxf.__version__), gaps[topic])
        by_field = {r['field']: r for r in rows}
        combined = Counter(); cap = Counter()
        for feature in (r for r in isolated if r['topic'] == topic):
            cap[feature['created']] += 1
            fields = [by_field[f] for f in intent['feature_fields'][feature['feature']] if f in by_field]
            state = ('gap' if any(r.get('gap') for r in fields) else
                     'absent' if any(r['status'] == 'absent' for r in fields) else
                     'differs' if any(r['status'] != 'same' for r in fields) else 'same')
            combined[state] += 1
            failed = [r for r in fields if r['status'] != 'same']
            detail = dict(topic=topic, feature=feature['feature'], isolated=feature['created'],
                          combined=state, failed=failed)
            details.append(detail)
            if feature['created'] == 'yes' and state != 'same':
                regressions.append(detail)
        summary.append(dict(topic=topic, map=dict(cap), combined=dict(combined)))
    return dict(summary=summary, yes_regressions=regressions, features=details)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capmap', type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.capmap), indent=2))
