"""Build a standalone heatmap from intents, drawing sidecars and results only."""
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
import json
import gzip
import base64
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checker.attribution import Attribution, outcome, counts, BUCKETS, ORDER, reading_label, display_program
from checker.json_io import dumps as published_dumps
from checker.core import SAT_READ_CAUSE
from generators.run_cross import gap_reason

DISPLAY = {k: k.replace('_', ' ') for k in (
    'reader_error', 'not_scored', 'partial', 'kept', 'changed', 'lost',
    'capability gap', 'refused', 'not run', 'not applicable', 'no source', 'planned', 'wanted', 'blocked',
    'source not readable', 'lost in writer or converter', 'unreadable by reader',
    'measured', 'not measured', 'native drawing', 'no native drawing', 'included',
    'present', 'future', 'omitted', 'same', 'differs', 'absent', 'lost by converter')}
DISPLAY.update(reader_error='read failed')
COVERAGE_DISPLAY = {**{s: s for s in ('planned', 'wanted', 'blocked', 'no source', 'not applicable')},
                    'covered': 'measured', 'partial': 'partly measured'}

def display(status):
    return DISPLAY.get(status, status.replace('_', ' '))

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = dict(zip(['R12','2000','2004','2007','2010','2013','2018'],
                    ['AC1009','AC1015','AC1018','AC1021','AC1024','AC1027','AC1032']))

def read(path):
    return json.loads(path.read_text())

from urllib.parse import urlencode


def _inventory(root):
    path = root/'standard/dxf-inventory.json'
    items = read(path) if path.is_file() else []
    names = defaultdict(int)
    for item in items:
        names[item['name']] += 1
    for item in items:
        if names[item['name']] > 1:
            item['duplicate_name'] = True
    return items


def _view_inputs(root):
    intents = {i['intent_id']: i for p in sorted((root/'intent').glob('*.json'))
               if not p.name.endswith('.schema.json') for i in [read(p)]}
    provenance = {}
    for folder in ('native', 'cross'):
        for p in sorted((root/folder).rglob('*.provenance.json')):
            provenance[p.relative_to(root).as_posix()[:-len('.provenance.json')]] = read(p)
    rows, seen = [], set()
    for p in sorted((root/'results').glob('*checks.json')):
        data = read(p)
        if not isinstance(data, list):
            continue
        for row in data:
            key = tuple(row.get(k) for k in ('file', 'field', 'reader', 'converter'))
            if key not in seen:
                rows.append(row)
                seen.add(key)
    attribution = Attribution(provenance, rows, read(root/'programs/pairs.json'))
    return intents, provenance, [attribution.attribute(r) for r in rows]


def _status(rows):
    return outcome(rows)


def _cell(status, item, program, evidence, label=None, pair=None, **extra):
    query = dict(item=item['name'], program=program)
    if item.get('duplicate_name'):
        query['kind'] = item['kind']
    if pair:
        query['pair'] = pair
    icons = {'capability gap': '×', 'kept': '✓', 'changed': '≠', 'lost': '−', 'refused': '×',
             'measured': '✓', 'native drawing': '✓', 'included': '✓', 'partial': '◐',
             'present': '✓', 'future': '◇', 'omitted': '·',
             'not measured': '·', 'no native drawing': '·', 'not scored': '·',
             'reader_error': '×', 'source not readable': '×', 'unreadable by reader': '×',
             'lost in writer or converter': '≠', 'lost by converter': '≠'}
    return dict(status=status, label=label or display(status), icon=icons.get(status, '?'),
                evidence=evidence, detail_link='#detailed?' + urlencode(query), **extra)


def _field_matches_item(field, item):
    selector = field.get('selector', {})
    if selector and item['kind'] == 'header':
        return selector['kind'] == 'header_value' and selector['name'] == item['name']
    if selector.get('kind') == 'container_entity':
        return item['kind'] == 'entity' and item['name'] in (selector['table'], selector.get('parent'))
    return field.get('reference', {}).get('url') == item['reference_url']


def _item_features(intent, item):
    for feature in intent.get('features', [intent['title']]):
        if feature.lower() == 'file identity':
            continue
        fields = set(intent.get('feature_fields', {}).get(feature, []))
        expected = [e for e in intent.get('expected', []) if not fields or e['id'] in fields]
        if any(_field_matches_item(e, item) for e in expected):
            yield feature


def _refused_open(row):
    return row['status'] == 'refused' and row.get('field') in (None, '', 'open')


def _item_evidence(item, intents, rows):
    fields = {iid: {e['id'] for e in intents.get(iid, {}).get('expected', [])
                    if _field_matches_item(e, item)}
              for iid in item['dataset']['intents']}
    return [r for r in rows if r.get('field') in fields.get(r.get('intent_id'), set())
            or (fields.get(r.get('intent_id')) and _refused_open(r))]


def _feature_rows(intent, feature, rows):
    fields = set(intent.get('feature_fields', {}).get(feature, []))
    return [r for r in rows if r.get('intent_id') == intent['intent_id'] and
            (not fields or r.get('field') in fields or (_refused_open(r)))]


def comparison_rows(writer, resaver, root, _inputs=None):
    intents, provenance, rows = _inputs or _view_inputs(root)
    attribution = Attribution(provenance, rows, read(root/'programs/pairs.json'))
    pair = writer + '__' + resaver
    declared = any(p['writer'] == writer and p['resaver'] == resaver
                   for p in read(root/'programs/pairs.json'))
    selected = [r for r in rows if r['file'].startswith('cross/' + pair + '/')] if declared else []
    selected_by_intent = defaultdict(list)
    for row in selected:
        selected_by_intent[row.get('intent_id')].append(row)
    native_ids = {p.get('intent_id') for path, p in provenance.items() if path.startswith('native/' + writer + '/')}
    native_by_intent = defaultdict(list)
    for row in rows:
        if row['file'].startswith('native/'+writer+'/'):
            native_by_intent[row.get('intent_id')].append(row)
    summarized = set()
    summarized_fields = {}
    groups, summary = [], counts([])
    for item in _inventory(root):
        features = []
        for iid in item['dataset']['intents']:
            intent = intents.get(iid)
            if not intent:
                continue
            for feature in _item_features(intent, item):
                # A feature has one outcome across every inventory item it references.
                evidence = _feature_rows(intent, feature, selected_by_intent[iid])
                slots = defaultdict(list)
                for r in evidence:
                    meta = provenance.get(r['file'], {})
                    slot = tuple(meta.get(k) for k in ('format', 'version', 'encoding'))
                    # Refusals without an output sidecar still identify a file slot.
                    slots[slot if any(slot) else r['file']].append(r)
                kept = sum(_status(rs) == 'kept' for rs in slots.values())
                status = _status(evidence)
                shared = any(r.get('shared_engine') for r in evidence)
                label = f'{reading_label(status, evidence)}: kept {kept} of {len(slots)} format/version/encoding slots (including not scored)'
                if shared:
                    label += ' · shared engine'
                native = iid in native_ids
                native_rows = _feature_rows(intent, feature, native_by_intent[iid])
                converter_evidence = attribution.native_converter(native_rows)
                native_read = _cell('lost by converter' if converter_evidence else 'not measured', item, resaver, converter_evidence,
                    'lost by converter: '+', '.join(sorted({display_program(r['converter']) for r in converter_evidence if r.get('converter')})) if converter_evidence else None)
                features.append(dict(intent_id=iid, feature=feature, native=native, native_read=native_read,
                                     round_trip=_cell(status, item, resaver, evidence, label,
                                                      pair, kept=kept, total=len(slots), shared_engine=shared,
                                                      field_counts=counts(outcome([r]) for r in evidence))))
                if (iid, feature) not in summarized:
                    summarized.add((iid, feature))
                    for row in evidence:
                        key = tuple(row.get(k) for k in ('file', 'field', 'reader', 'converter'))
                        summarized_fields[key] = row
                    summary['total'] += 1
                    summary_status = status
                    summary[BUCKETS.get(summary_status, 'not_measured')] += 1
        if features:
            groups.append(dict(kind=item['kind'], name=item['name'], rows=features))
    summary['label'] = f"{summary['total']} features"
    summary['field_counts'] = counts(outcome([r]) for r in summarized_fields.values())
    return dict(declared=declared, label='measured' if selected else 'not measured', groups=groups, summary=summary)


def main_view_rows(root, _inputs=None):
    intents, provenance, rows = _inputs or _view_inputs(root)
    by_intent = defaultdict(list)
    for row in rows:
        by_intent[row.get('intent_id')].append(row)
    caps = read(root/'programs/capabilities.json')
    programs = []
    for pid, cap in caps.items():
        engine = cap.get('engine', pid)
        shared = sum(c.get('engine', p) == engine for p, c in caps.items()) > 1
        name = display_program(pid) if pid in ('oda', 'autocad') else cap['name']
        programs.append(dict(id=pid, name=name, engine=engine, shared_engine=shared,
                             label=name + ' · ' + engine + (' · shared engine' if shared else '')))
    declarations = read(root/'programs/pairs.json')
    attribution = Attribution(provenance, rows, declarations)
    groups = []
    for kind in ('entity', 'object', 'table', 'header'):
        items = []
        for item in _inventory(root):
            if item['kind'] != kind:
                continue
            ids = item['dataset']['intents']
            relevant = _item_evidence(item, intents, [row for iid in ids for row in by_intent[iid]])
            cells = {}
            for program in programs:
                pid = program['id']
                reads = [r for r in relevant if r.get('intent_id') in ids and
                         str(r.get('reader', '')).split(' ')[0] == pid and r['status'] != 'not_scored']
                writes = [p for path, p in provenance.items() if path.startswith('native/' + pid + '/') and p.get('intent_id') in ids]
                pairs = {p['writer']+'__'+p['resaver'] for p in declarations if p['resaver'] == pid}
                evidence = [r for r in relevant if r.get('intent_id') in ids and
                            len(r['file'].split('/')) > 2 and r['file'].split('/')[0] == 'cross' and r['file'].split('/')[1] in pairs]
                field_evidence = [r for r in evidence if not _refused_open(r)]
                drawings = len({r['file'] for r in evidence})
                refused_drawings = len({r['file'] for r in evidence if _refused_open(r)})
                measured = []
                for iid in ids:
                    if iid not in intents:
                        if Path(root).resolve() != ROOT.resolve():
                            continue
                        raise ValueError('Inventory references missing intent: ' + iid)
                    intent = intents[iid]
                    for feature in _item_features(intent, item):
                        rs = _feature_rows(intent, feature, field_evidence)
                        if any(r['status'] != 'not_scored' for r in rs):
                            measured.append(_status(rs))
                totals = counts(measured)
                kept, total = totals['kept'], totals['total']
                status = next((s for s in ORDER if s in measured), 'not measured') if total else 'refused' if refused_drawings and refused_drawings == drawings else 'not measured'
                if total and kept == total:status = 'kept'
                label = f'kept {kept} of {total} measured feature' + ('s' if total != 1 else '') if total else 'not measured'
                if status in ('source not readable','lost in writer or converter','unreadable by reader') or (total and len(set(measured))==1 and status!='kept'):
                    label += ' · '+reading_label(status, field_evidence)
                if refused_drawings:
                    refusal_label = f'{refused_drawings} of {drawings} drawing' + ('s' if drawings != 1 else '') + ' refused'
                    label = refusal_label if not total and status == 'refused' else label + ' · ' + refusal_label
                public_errors = [r for r in reads if r.get('read_observation',{}).get('status')=='reader_error' or r['status']=='reader_error']
                converted = [r for r in relevant if r.get('converter','') and r['converter'].split(' ')[0]==pid]
                converter_evidence = attribution.native_converter(converted)
                read_status = 'reader_error' if public_errors else 'lost by converter' if converter_evidence else 'measured' if reads else 'not measured'
                read_label = display(read_status)
                if public_errors:
                    observations = [r.get('read_observation', r) for r in public_errors]
                    readers = sorted({r.get('reader', '') for r in observations})
                    cause = next((SAT_READ_CAUSE for r in observations if SAT_READ_CAUSE in str(r.get('detail', ''))), '')
                    read_label += ': ' + ', '.join(readers) + (' ' + cause if cause else '')
                elif converter_evidence:
                    read_label += ': '+', '.join(sorted({display_program(r['converter']) for r in converter_evidence if r.get('converter')}))
                read_evidence = reads + converter_evidence
                read_refused = len({r['file'] for r in reads if _refused_open(r)})
                read_counts = {}
                if read_refused:
                    read_drawings = len({r['file'] for r in read_evidence})
                    drawing_label = f'{read_refused} of {read_drawings} drawing' + ('s' if read_drawings != 1 else '')
                    if not converter_evidence and all(_refused_open(r) for r in reads):
                        read_status = 'refused'
                        read_label = 'refused: ' + drawing_label
                    else:
                        read_label += ' · ' + drawing_label + ' refused'
                    read_counts = dict(refused_drawings=read_refused, drawings=read_drawings, refusals=read_status != 'refused')
                native_rows = [r for r in relevant if r['file'].startswith('native/'+pid+'/')]
                write_status = ('refused' if any(r['status']=='refused' for r in native_rows) else
                                'capability gap' if any(r.get('gap') for r in native_rows) else
                                'native drawing' if writes else 'no native drawing')
                cells[pid] = dict(reads=_cell(read_status, item, pid, read_evidence, read_label, reader_error=len(public_errors), **read_counts),
                                  writes=_cell(write_status, item, pid, native_rows if write_status in ('refused','capability gap') else writes),
                                  round_trip=_cell(status, item, pid, evidence, label,
                                                   field_counts=counts(outcome([r]) for r in evidence),
                                                   refused_drawings=refused_drawings, drawings=drawings,
                                                   refusals=bool(refused_drawings and status != 'refused'), **totals))
            dataset = _cell(item['dataset']['status'], item, '', [item['dataset']], intents=ids)
            items.append(dict(item, dataset=dataset, programs=cells))
        groups.append(dict(kind=kind, rows=items))
    return dict(programs=programs, groups=groups)


def _page_evidence(data):
    """Share compact evidence across cells; detailed runs retain expected/actual values."""
    # Score stamps remain in the result files; repeating them in each
    # detailed difference adds no evidence about the field's value or attribution.
    for topic in data.get('topics', []):
        for feature in topic['features']:
            for cell in feature['cells']:
                for run in cell['runs']:
                    run['diffs'] = [{k:v for k,v in row.items() if k!='scored_with'} for row in run['diffs']]
                    # Missing flags are false in the page; keep positive provenance flags.
                    for key in ('stale', 'unavailable', 'self', 'shared_engine'):
                        if run.get(key) is False:run.pop(key)
    # Small datasets retain inline evidence without a shared-table indirection.
    views = [data['main_view'], data['comparisons']]
    if len(json.dumps(views)) < 1_000_000:
        return
    rows, indices = [], {}

    def pack(node):
        if isinstance(node, dict):
            for key, value in list(node.items()):
                if key == 'evidence':
                    refs = []
                    for row in value:
                        # Result cells show field identity and measurement provenance.
                        # Dataset and native-writing cells retain their own metadata.
                        compact = ({k: row[k] for k in
                                    ('intent_id', 'field', 'file', 'status', 'reader',
                                     'converter', 'shared_engine', 'read_observation', 'source_status', 'attribution', 'detail', 'gap') if k in row}
                                   if 'file' in row else row)
                        signature = json.dumps(compact, sort_keys=True, ensure_ascii=False)
                        if signature not in indices:
                            indices[signature] = len(rows)
                            rows.append(compact)
                        refs.append(indices[signature])
                    # Consecutive evidence indices use inclusive ranges on disk.
                    spans = []
                    for index in refs:
                        if spans and index == spans[-1][1] + 1:
                            spans[-1][1] = index
                        else:
                            spans.append([index, index])
                    node[key] = ','.join(str(a) if a == b else f'{a}:{b}'
                                         for a, b in spans)
                else:
                    pack(value)
        elif isinstance(node, list):
            for value in node:
                pack(value)

    pack(data['main_view'])
    pack(data['comparisons'])
    # File and reader metadata is shared by the fields measured in that context.
    contexts, context_ids, fields, field_ids, packed = [], {}, [], {}, []
    for row in rows:
        if 'file' not in row:
            packed.append(row)
            continue
        context = {k: v for k, v in row.items() if k not in ('field', 'status')}
        signature = json.dumps(context, sort_keys=True)
        if signature not in context_ids:
            context_ids[signature] = len(contexts)
            contexts.append(context)
        field = row.get('field')
        if field not in field_ids:
            field_ids[field] = len(fields)
            fields.append(field)
        packed.append([context_ids[signature], field_ids[field], row['status']])
    data['evidence_rows'] = packed
    data['evidence_contexts'] = contexts
    data['evidence_fields'] = fields


def serialize_data(data, path=None):
    return published_dumps(data, path=path if path is not None else ROOT/'map/index.html', ensure_ascii=False, separators=(',', ':'))


def main(output=None):
    intents = [read(p) for p in sorted((ROOT/'intent').glob('*.json')) if not p.name.endswith('.schema.json')]
    declared = read(ROOT/'programs/pairs.json')
    pairs = {p['writer']+'__'+p['resaver']: p for p in declared}
    files = []
    builds = set()
    for folder in ('native','cross'):
        for p in sorted((ROOT/folder).rglob('*.provenance.json')):
            s = read(p)
            path = p.relative_to(ROOT).as_posix()[:-len('.provenance.json')]
            pair = p.parts[-2] if folder == 'cross' else ''
            files.append(dict(s, path=path, pair=pair, unavailable=not (ROOT/path).is_file()))
            builds.add(s['program']+' '+s['build'])
    checks = defaultdict(list)
    seen = set()
    for p in sorted((ROOT/'results').glob('*checks.json')):
        rows = read(p)
        if not isinstance(rows, list): continue
        for row in rows:
            key = tuple(row.get(k) for k in ('file','field','reader','converter','attempt_input_digest'))
            if key in seen: continue
            seen.add(key)
            checks[row['file']].append(row)
    attribution = Attribution({s['path']:s for s in files}, [r for rs in checks.values() for r in rs], declared)
    checks = defaultdict(list, {path:[attribution.attribute(r) for r in rs] for path,rs in checks.items()})
    # A refused open may leave no cross drawing or sidecar. Recover its
    # target slot from the checked path and the matching native source sidecar.
    known_paths = {s['path'] for s in files}
    for path, measured in checks.items():
        if path in known_paths or not any(r['status']=='refused' for r in measured):
            continue
        target = Path(path)
        if len(target.parts)==3 and target.parts[0]=='native':
            program = target.parts[1]
            topic, version, encoding = target.stem.rsplit('_', 2)
            intent_ids = {r['intent_id'] for r in measured if r.get('intent_id')}
            siblings = [s for s in files if not s['pair'] and not s.get('unavailable')
                        and (not intent_ids or s['intent_id'] in intent_ids)
                        and Path(s['path']).stem.rsplit('_',2)[0]==topic]
            if (len({s['intent_id'] for s in siblings})!=1 or version not in VERSIONS
                    or encoding not in ('ASCII','binary') or target.suffix.lower() not in ('.dxf','.dwg')):
                raise ValueError(f'Cannot place refused native result without topic provenance: {path}')
            files.append(dict(intent_id=siblings[0]['intent_id'], program=program,
                              path=path, pair='', version=version,
                              format=target.suffix[1:].upper(), encoding=encoding, unavailable=True))
            continue
        if len(target.parts)!=3 or target.parts[0]!='cross' or '__' not in target.parts[1]:
            raise ValueError(f'Refused result lacks a cross-pair path: {path}')
        pair = target.parts[1]
        writer, resaver = pair.split('__',1)
        digests = {r.get('attempt_input_digest') for r in measured
                   if r['status']=='refused' and r.get('attempt_input_digest')}
        if not digests:
            raise ValueError(f'Refused result has no attempt input digest: {path}')
        if len(digests)!=1:
            raise ValueError(f'Refused result attempt input digests disagree: {path}')
        digest = next(iter(digests))
        sources = [s for s in files if not s['pair'] and s['program']==writer
                   and Path(s['path']).stem==target.stem and s.get('content_digest')==digest]
        if len(sources)!=1:
            raise ValueError(f'Refused result has not exactly one source matching its digest: {path}')
        if target.suffix.lower() not in ('.dwg','.dxf'):
            raise ValueError(f'Cannot place refused result without source provenance: {path}')
        source = sources[0]
        files.append(dict(source, path=path, pair=pair, program=resaver,
                          format=target.suffix[1:].upper(),
                          encoding='binary' if target.suffix.lower()=='.dwg' else source['encoding'],
                          made_by={'input_digest':source['content_digest']}, unavailable=True))
    columns = [[fmt,v,enc] for fmt in ('DWG','DXF') for enc in (['binary'] if fmt=='DWG' else ['ASCII','binary']) for v in VERSIONS]
    capabilities = read(ROOT/'programs/capabilities.json')
    topics = []
    for i in intents:
        topic = dict(title=i['title'], id=i['intent_id'], description=i.get('description',''), features=[])
        own = [s for s in files if s['intent_id']==i['intent_id']]
        for feature in [f for f in i.get('features',[]) if f.lower() != 'file identity'] or [i['title']]:
            ids = i.get('feature_fields',{}).get(feature,[])
            expected = [e for e in i.get('expected',[]) if not ids or e['id'] in ids]
            cells = []
            for fmt,v,enc in columns:
                applicable = not expected or any(VERSIONS[v] in e.get('versions',VERSIONS.values()) for e in expected)
                fs = [s for s in own if (s['format'],s['version'],s['encoding'])==(fmt,v,enc)]
                missing, impossible = [], []
                has_source = False
                for pair, declaration in pairs.items():
                    sources = [s for s in fs if not s.get('unavailable') and
                               str(Path(s['path']).parent)==declaration['sources']]
                    if not sources:
                        # DXF inputs can also supply a requested DWG output.
                        if fmt == 'DWG' and [fmt,v,enc] not in capabilities[declaration['resaver']]['outputs'] and any(
                                s['format']=='DXF' and s['version']==v and not s.get('unavailable') and
                                str(Path(s['path']).parent)==declaration['sources'] for s in own):
                            impossible.append(gap_reason(ROOT, declaration['resaver'], fmt, v, enc))
                        continue
                    has_source = True
                    writer, resaver = declaration['writer'], declaration['resaver']
                    caps = capabilities[resaver]
                    label = capabilities[writer]['name']+' to '+caps['name']
                    if [fmt,v,enc] not in caps['outputs']:
                        impossible.append(gap_reason(ROOT, resaver, fmt, v, enc))
                        continue
                    measured = any(s['pair']==pair and any(not ids or r.get('field') in ids or r['status']=='refused' for r in checks[s['path']]) for s in fs)
                    if not measured: missing.append('not yet run: '+label)
                # A source folder is reachable when its native author can write this
                # cell, or a declared preceding pair can produce it from such a source.
                slot = [fmt, v, enc]
                reachable = {str(Path(s['path']).parent) for s in own
                             if s['path'].startswith('native/') and
                             (slot in capabilities[s['program']]['outputs'] or
                              (fmt == 'DWG' and any(o[0] == 'DXF' and o[1] == v for o in capabilities[s['program']]['outputs'])))}
                changed = True
                while changed:
                    before = len(reachable)
                    for declaration in declared:
                        if declaration['sources'] in reachable and slot in capabilities[declaration['resaver']]['outputs']:
                            reachable.add('cross/'+declaration['writer']+'__'+declaration['resaver'])
                    changed = len(reachable) != before
                possible_source = any(d['sources'] in reachable for d in declared)
                coverage = ('not applicable' if not applicable else
                            ('partial' if missing else 'covered') if has_source else
                            'no source' if own and not possible_source else i.get('status','planned'))
                runs = []
                for s in fs:
                    if not s['pair'] and not checks[s['path']]: continue
                    selected = [r for r in checks[s['path']] if not ids or r.get('field') in ids or r['status']=='refused']
                    diffs = [r for r in selected if r['status']!='same' or r.get('gap')]
                    state = 'not run'
                    if selected:
                        state = _status(selected).replace('not scored','not_scored')
                    # Match the source by provenance digest, including DXF-to-DWG conversion.
                    sources = [x for x in own if not x.get('unavailable') and x['path']!=s['path'] and x['content_digest']==s.get('made_by',{}).get('input_digest')]
                    stale = False
                    if not sources and s['pair'] in pairs:
                        declaration = pairs[s['pair']]
                        sources = [x for x in own if not x.get('unavailable') and
                                   str(Path(x['path']).parent)==declaration['sources'] and
                                   Path(x['path']).stem==Path(s['path']).stem and
                                   (declaration['writer']=='ezdxf' or x['format']==s['format'])]
                        stale = bool(sources)
                    runs.append(dict(pair=s['pair'] or 'native/'+s['program'], status=state, diffs=diffs, stale=stale,
                                     field_counts={k:v for k,v in counts(outcome([r]) for r in selected).items() if v},
                                     readers=sorted({r.get('reader','unspecified')+(' via '+str(r['converter']) if r.get('converter') else '') for r in selected}),
                                     self=any(r.get('shared_engine',r.get('self_read')) for r in selected), shared_engine=any(r.get('shared_engine') for r in selected), output=s['path'], unavailable=s.get('unavailable',False), inputs=[x['path'] for x in sources]))
                cells.append(dict(coverage=coverage, missing=missing, impossible=impossible, applicable=applicable, runs=runs, files=[s['path'] for s in fs if not s.get('unavailable')]))
            topic['features'].append(dict(name=feature,cells=cells))
        topics.append(topic)
    inputs = _view_inputs(ROOT)
    data = dict(display=DISPLAY, coverage_display=COVERAGE_DISPLAY, main_view=main_view_rows(ROOT, inputs), comparisons={key: comparison_rows(p['writer'], p['resaver'], ROOT, inputs) for key, p in pairs.items()}, topics=topics, columns=columns, pairs=list(pairs), builds=sorted(builds), generated='')
    _page_evidence(data)
    from collections import Counter
    print('Coverage cells:', dict(Counter(c['coverage'] for t in topics for f in t['features'] for c in f['cells'])))
    template = (ROOT/'map/template.html').read_text()
    destination = Path(output) if output else ROOT/'map/index.html'
    serialized = serialize_data(data) if output is None else serialize_data(data, path=destination)
    compressed = gzip.compress(serialized.encode('utf-8'), mtime=0)
    payload = json.dumps(base64.b64encode(compressed).decode('ascii'))
    destination.write_text(template.replace('/*DATA*/', payload))
    print(f'{len(topics)} topics; {sum(len(t["features"]) for t in topics)} features; {sum(map(len,checks.values()))} measured fields')

if __name__=='__main__':
    main()
