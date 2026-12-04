"""Cross sets for the BricsCAD and CADCraft phase: every native file of a writer, saved again by another program at
the same format and version, with a sidecar and checker rows per output.

Pairs and source folders are declared in programs/pairs.json. ezdxf sources also produce DWG.
Binary DXF is written by BricsCAD, ODA, CADCraft, and AutoCAD LT. A request the re-saver cannot write is recorded in
results/cross_not_run.json (a capability gap), never as a failed row. DWG outputs are read through a configured
converter: ODA reads BricsCAD- and CADCraft-written DWG, BricsCAD reads ODA-written DWG. Rows go to
results/cross_<writer>__<resaver>_checks.json after every chunk, and a finished output is skipped on rerun.
Usage: python -I generators/run_cross.py [pair ...] [--limit N]. Foreground only; it does not commit or push.
"""
from pathlib import Path
import sys, json, shutil, collections, time, hashlib
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
import ezdxf
from checker.scoring import annotate, current, reading_current
from checker.core import encoding_intent, digest, compare
from programs.folder_lock import cross_run, cross_sources
from programs.outcomes import is_hang
from programs import privacy
from programs import adapters
from programs.adapters import VERSIONS, workdir
from collections.abc import Mapping
from regenerate import sidecar, publish, write_json


class AdapterRegistry(Mapping):
    """Resolve adapters from the shared registry at call time."""

    def __getitem__(self, name):
        return adapters.ADAPTERS[name]

    def __iter__(self):
        return iter(adapters.ADAPTERS)

    def __len__(self):
        return len(adapters.ADAPTERS)


ADAPTERS = AdapterRegistry()

CHUNK = {'autocad': 40, 'bricscad': 40, 'cadcraft': 16, 'oda': 60}
PAIRS = {p['writer']+'__'+p['resaver']: (p['sources'], p['resaver']) for p in json.loads((R/'programs/pairs.json').read_text())}
READER = {'autocad': 'oda', 'bricscad': 'oda', 'cadcraft': 'oda', 'oda': 'bricscad'}   # DWG reader program; engine families record shared implementations
LOG = R / 'logs/run_cross.log'


def refused_row(rel, intent_id, reader, converter, detail):
    return dict(file=rel, intent_id=intent_id, field='open', reader=reader, converter=converter,
                self_read=False, status='refused', expected=None, actual=None, tolerance=0,
                detail=privacy.scrub_detail(detail)[:300])


def gap_reason(root, program, fmt, version, encoding):
    name = json.loads((root/'programs/capabilities.json').read_text())[program]['name']
    return f'{name} does not write {fmt} {version}' + (f' {encoding}' if fmt != 'DWG' else '')

def log(msg):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('a') as f:
        f.write(time.strftime('%Y-%m-%dT%H:%M:%S') + ' ' + msg + '\n')
    print(msg, flush=True)


def load_json(p, default):
    return json.loads(p.read_text()) if p.exists() else default


def jobs_for(pair, limit=None, intent=None, root=None, source_root=None):
    root=R if root is None else Path(root)
    source_root = root if source_root is None else Path(source_root)
    folder, resaver = PAIRS[pair]; writer = pair.split('__')[0]; out = []
    for src in sorted((source_root / folder).glob('*.d[xw][fg]')):
        side = json.loads(src.with_suffix(src.suffix + '.provenance.json').read_text())
        if intent and side['intent_id'] != intent: continue
        if writer == 'ezdxf' and side['program'] != 'ezdxf':
            continue
        formats = ['DXF', 'DWG'] if (writer == 'ezdxf') else [side['format']]
        for fmt in formats:
            stem = src.stem
            dest = root / 'cross' / pair / (stem + '.' + fmt.lower())
            out.append((src, dest, fmt, side['version'], 'binary' if fmt == 'DWG' else side['encoding'], side))
    return out[:limit] if limit else out


def reader_for(pair, root, reader_name):
    """Keep the measured reader cohort unless a caller selects a reader explicitly."""
    if reader_name:return reader_name
    rows=load_json(root/'results'/f'cross_{pair}_checks.json',[])
    names={r['converter'].split(' ',1)[0] for r in rows if r.get('converter') and r['file'].endswith('.dwg')}
    return next(iter(names)) if len(names)==1 and names<=ADAPTERS.keys() else READER[pair.split('__')[1]]


def plan(pair, intent_id=None, force=False, root=None, reader_name=None, source_root=None, resaver=None):
    from checker.scoring import empty_plan, file_current, writable
    root=R if root is None else Path(root)
    work=empty_plan();resaver=resaver or ADAPTERS[pair.split('__')[1]]()
    reader_name = reader_for(pair,root,reader_name)
    path=root/'results'/f'cross_{pair}_checks.json'
    previous=load_json(path,[])
    if pair.startswith('oda__'):
        previous += load_json(root/'results'/f'cross_{pair}_refused.json',[])
    gaps=load_json(root/'results/cross_not_run.json',{})
    builds=load_json(root/'results/cross_gap_builds.json',{})
    for src,dest,fmt,version,enc,side in jobs_for(pair,intent=intent_id,root=root,source_root=source_root):
        rel=dest.relative_to(root).as_posix();key=pair+'|'+rel
        sc=dest.with_suffix(dest.suffix+'.provenance.json');old=load_json(sc,{})
        rows=[r for r in previous if r['file']==rel]
        if not force and key in gaps and builds.get(key)==resaver.build and not writable(root,resaver.name,fmt,version,enc):
            kind='gaps'
        elif not force and current(rows,root,side['intent_id'],side['content_digest'],resaver.build) and all(r.get('status') == 'refused' for r in rows):
            kind='carried'
        elif force or key in gaps or not dest.exists() or old.get('build')!=resaver.build or old.get('made_by',{}).get('input_digest')!=side['content_digest']:
            kind='resave'
        elif not file_current(rows,root,side['intent_id'],path,rel,current, f'ezdxf {ezdxf.__version__}',None if fmt=='DXF' else f'{ADAPTERS[reader_name].name} {ADAPTERS[reader_name].build}',reading_fn=reading_current):
            kind='rescore'
        else:kind='carried'
        work[kind].append(rel)
    return work


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pairs', nargs='*', choices=list(PAIRS))
    parser.add_argument('--limit', type=int)
    parser.add_argument('--budget', type=float)
    args = parser.parse_args()
    limit, budget = args.limit, args.budget
    pairs = args.pairs or list(PAIRS)
    t0 = time.time()
    with cross_sources(R, pairs, PAIRS):
        for pair in pairs:
            if run_pair(pair, limit, t0, budget):
                return


def remove_refused_output(dest, rows, retain_unreadable=False):
    """Published refusals keep no drawing or provenance from an earlier attempt."""
    if not retain_unreadable and rows and all(row.get('status') == 'refused' for row in rows):
        dest.unlink(missing_ok=True)
        dest.with_suffix(dest.suffix + '.provenance.json').unlink(missing_ok=True)


@cross_run
def run_pair(pair, limit=None, t0=0, budget=None, intent=None, reader_name=None, retain_unreadable=False, force=False, root=None, source_root=None, resaver=None, reader=None):
    from checker.scoring import record_score, stamp_refusal, writable
    root=R if root is None else Path(root)
    work_plan=plan(pair,intent_id=intent,force=force,root=root,reader_name=reader_name,source_root=source_root,resaver=resaver)
    def emit(message):
        if root==R:
            log(message)
        else:
            path=root/'logs/run_cross.log';path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('a') as stream:stream.write(time.strftime('%Y-%m-%dT%H:%M:%S')+' '+message+'\n')
            print(message,flush=True)

    reader_name=reader_for(pair,root,reader_name)
    writer_name, resaver_name = pair.split('__'); resaver = resaver or ADAPTERS[resaver_name](); reader = reader or ADAPTERS[reader_name or READER[resaver_name]]()
    folder = root / 'cross' / pair; folder.mkdir(parents=True, exist_ok=True)
    checks_path = root / 'results' / f'cross_{pair}_checks.json'
    refused_path = root / 'results' / (f'cross_{pair}_refused.json' if writer_name == 'oda' else f'cross_{pair}_refused_checks.json')
    rows_by_file = collections.defaultdict(list)
    previous=load_json(checks_path, [])
    if writer_name=='oda':previous+=load_json(refused_path,[])
    for r in previous:
        rows_by_file[r['file']].append(r)
    not_run = load_json(root/'results/cross_not_run.json',{})
    gap_builds = load_json(root/'results/cross_gap_builds.json',{})
    intents = {p.stem: json.loads(p.read_text()) for p in (root/'intent').glob('*.json') if not p.name.endswith('.schema.json')}
    jobs=jobs_for(pair,limit,intent,root=root,source_root=source_root)
    todo=[job for job in jobs if job[1].relative_to(root).as_posix() in work_plan['resave']]
    rescore=[job for job in jobs if job[1].relative_to(root).as_posix() in work_plan['rescore']]
    for src,dest,fmt,version,enc,side in rescore:
        rel=dest.relative_to(root).as_posix()
        try:
            doc=ezdxf.readfile(dest) if fmt=='DXF' else reader.read_dwg_many([dest])[dest]
        except Exception as ex:
            if fmt == 'DWG':
                write_json(checks_path,[r for k,v in sorted(rows_by_file.items())
                                       if writer_name!='oda' or not v or v[0]['status']!='refused' for r in v])
                if writer_name=='oda':
                    write_json(refused_path,[r for v in rows_by_file.values() if v and v[0]['status']=='refused' for r in v])
                detail = privacy.scrub_detail(f'{type(ex).__name__}: {ex}')
                raise RuntimeError(f'{rel}: {detail}') from ex
            doc=str(ex)
        if fmt == 'DWG' and isinstance(doc, str) and is_hang(doc):
            emit(f'{rel}: {privacy.scrub_detail(doc)}; keeping previous results')
            continue
        converter=None if fmt=='DXF' else f'{ADAPTERS[reader_name].name} {ADAPTERS[reader_name].build}'
        if isinstance(doc,str):
            rows=[refused_row(rel, side['intent_id'], f'ezdxf {ezdxf.__version__}', converter, doc)]
        else:
            rows=compare(doc, encoding_intent(intents[side['intent_id']], enc), f'ezdxf {ezdxf.__version__}', VERSIONS[version] if fmt=='DWG' else None)
            for row in rows:row.update(file=rel,converter=converter,self_read=(fmt=='DWG' and reader.name==resaver.name))
        stamp_refusal(rows,side['content_digest'],resaver.build)
        annotate(rows,root,side['intent_id'],resaver_name,'ezdxf' if fmt=='DXF' else (reader_name or READER[resaver_name]))
        remove_refused_output(dest, rows, retain_unreadable)
        rows_by_file[rel]=rows
        record_score(rows,root,side['intent_id'],checks_path,rel,f'ezdxf {ezdxf.__version__}',converter)
    if rescore:
        write_json(checks_path,[r for k,v in sorted(rows_by_file.items())
                               if writer_name!='oda' or not v or v[0]['status']!='refused' for r in v])
        if writer_name=='oda':
            write_json(refused_path,[r for v in rows_by_file.values() if v and v[0]['status']=='refused' for r in v])
    emit(f'{pair}: {len(jobs)} outputs planned, {len(todo)} to resave, {len(rescore)} to rescore')
    size = CHUNK[resaver_name]
    for start in range(0, len(todo), size):
        if budget and time.time() - t0 > budget:
            emit(f'{pair}: time budget reached with {len(todo) - start} outputs left; run again to resume')
            return True
        chunk = todo[start:start + size]; stage = Path(workdir('cross-', root/'results'))
        for job in chunk:
            key=pair+'|'+job[1].relative_to(root).as_posix()
            not_run.pop(key,None);gap_builds.pop(key,None)
        try:
            staged = {dest: stage / f'{i}{dest.suffix}' for i, (src, dest, *_ ) in enumerate(chunk)}
            sjobs = [(src, staged[dest], fmt, version, enc) for src, dest, fmt, version, enc, side in chunk
                     if writable(root,resaver_name,fmt,version,enc)]
            if resaver_name == 'cadcraft':
                from concurrent.futures import ThreadPoolExecutor
                groups = [sjobs[i::4] for i in range(4)]
                with ThreadPoolExecutor(max_workers=4) as pool:
                    results = {}
                    for part in pool.map(resaver.save_many, [g for g in groups if g]):
                        results.update(part)
            else:
                results = resaver.save_many(sjobs) if sjobs else {}
            written = []
            for src, dest, fmt, version, enc, side in chunk:
                err = results.get(staged[dest])
                if not writable(root,resaver_name,fmt,version,enc):
                    err = gap_reason(root, resaver_name, fmt, version, enc)
                if err is None and not staged[dest].exists():
                    err = f'{resaver.name} produced no output'
                rel = dest.relative_to(root).as_posix()
                if err is None:
                    written.append((src, dest, fmt, version, enc, side)); continue
                if not writable(root,resaver_name,fmt,version,enc):
                    not_run[f'{pair}|{rel}'] = err
                    gap_builds[f'{pair}|{rel}'] = resaver.build
                    rows_by_file.pop(rel,None)
                else:
                    rows_by_file[rel] = [refused_row(rel, side['intent_id'], f'{resaver.name} {resaver.build}', None, err)]
            dwg = [(s, d, f, v, e, sd) for s, d, f, v, e, sd in written if f == 'DWG']
            docs = reader.read_dwg_many([staged[d] for s, d, *_ in dwg]) if dwg else {}
            for src, dest, fmt, version, enc, side in written:
                rel = dest.relative_to(root).as_posix(); intent = intents[side['intent_id']]
                if fmt == 'DXF':
                    converter = None
                    try:
                        doc = ezdxf.readfile(staged[dest]); converter = None; digest_reader = None
                    except Exception as ex:
                        doc = str(ex)
                else:
                    doc = docs[staged[dest]]; converter = f'{reader.name} {reader.build}'; digest_reader = converter
                if isinstance(doc, str):
                    row = refused_row(rel, side['intent_id'], f'ezdxf {ezdxf.__version__}', converter, doc)
                    if retain_unreadable:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(staged[dest], dest)
                        meta = dict(side, program=resaver.name, build=resaver.build, format=fmt, version=version, encoding=enc,
                                    made_by={'script': 'compare_build.py', 'input_digest': side['content_digest']},
                                    content_digest=hashlib.sha256(dest.read_bytes()).hexdigest(),
                                    digest_algorithm='raw-sha256 (unreadable output)', read_error=row['detail'])
                        write_json(dest.with_suffix(dest.suffix + '.provenance.json'), meta)
                    rows_by_file[rel] = [row]
                    continue
                meta = sidecar(dest, doc, intent, resaver, version, enc, side['content_digest'])
                meta['ezdxf_based'] = side['ezdxf_based']; meta['made_by']['script'] = 'generators/run_cross.py'
                if digest_reader:
                    meta['digest_reader'] = digest_reader
                privacy.assert_clean(staged[dest])
                publish(staged[dest], dest, meta, force=force, doc=doc)
                sc = dest.with_suffix(dest.suffix + '.provenance.json')
                if json.loads(sc.read_text()) != meta:   # publish keeps an unchanged output; its sidecar must still name the current source
                    write_json(sc, meta)
                rows = compare(doc, encoding_intent(intent, enc), f'ezdxf {ezdxf.__version__}', VERSIONS[version] if fmt=='DWG' else None)
                for row in rows:
                    row.update(file=rel, converter=converter, self_read=(fmt == 'DWG' and reader.name == resaver.name))
                rows_by_file[rel] = rows
                record_score(rows,root,side['intent_id'],checks_path,rel,f'ezdxf {ezdxf.__version__}',converter)
            del docs
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        for src, dest, fmt, version, enc, side in chunk:
            rel=dest.relative_to(root).as_posix();rows=rows_by_file.get(rel, [])
            remove_refused_output(dest, rows, retain_unreadable)
            if rows:
                stamp_refusal(rows,side['content_digest'],resaver.build)
                record_score(rows,root,rows[0]['intent_id'],checks_path,rel)
                annotate(rows,root,rows[0]['intent_id'],resaver_name,'ezdxf' if rel.endswith('.dxf') else (reader_name or READER[resaver_name]))
        refused = {k: v for k, v in rows_by_file.items() if v and v[0]['status'] == 'refused'}
        write_json(checks_path, [r for k, v in sorted(rows_by_file.items()) if k not in refused or writer_name != 'oda' for r in v])
        if writer_name == 'oda':
            write_json(refused_path, [r for v in refused.values() for r in v])
        write_json(root / 'results/cross_not_run.json', dict(sorted(not_run.items())))
        write_json(root / 'results/cross_gap_builds.json', dict(sorted(gap_builds.items())))
        emit(f'{pair}: {min(start + size, len(todo))}/{len(todo)} done')
    for rel in work_plan['gaps']:
        gap_builds.setdefault(pair+'|'+rel,resaver.build)
    if work_plan['gaps']:
        write_json(root/'results/cross_gap_builds.json',dict(sorted(gap_builds.items())))
    counts = collections.Counter(r['status'] for v in rows_by_file.values() for r in v)
    emit(f'{pair}: finished; rows {dict(counts)}; not run {sum(1 for k in not_run if k.startswith(pair + "|"))}')
    return False


if __name__ == '__main__':
    main()
