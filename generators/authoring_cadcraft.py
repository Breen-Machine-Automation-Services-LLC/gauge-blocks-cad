"""CADCraft recipe translation and native save commands."""
import base64
import json
import re
from programs.cadcraft_mcp import HarnessError
from programs import privacy

def missing_authoring(command, params, response):
    """Only explicit unavailable commands/functions/entities establish an authoring gap."""
    error = response.get('error', '') if isinstance(response, dict) else ''
    if re.search(r'unknown command|no function definition', error, re.I):
        return error
    code = params.get('code', '')
    if (command == 'lisp' and '(entmake ' in code and
            isinstance(response, dict) and response.get('value') == 'nil'):
        return 'CADCraft entmake returns nil: ' + code
    return None


def author(topic, iid, root, work, mcp, outputs, binary, versions):
    recipes = json.loads((root / 'generators/cadcraft' / (topic + '.json')).read_text())
    image = base64.b64encode((root / 'native/ezdxf/J_img.png').read_bytes()).decode('ascii')
    gaps, steps = [], []
    m = mcp(binary, work)
    try:
        m.call('new_drawing')
        identity = ('(progn (regapp "ZEV_IDENTITY") '
                    '(entmod (append (entget (tblobjname "BLOCK" "*Model_Space")) '
                    "'((-3 (\"ZEV_IDENTITY\" (1000 . " + json.dumps(iid) +
                    ') (1000 . "reference_1")))))))')
        try:
            response = m.ex('lisp', code=identity)
        except HarnessError:
            raise
        except RuntimeError as exc:
            response = dict(error=str(exc))
        steps.append(dict(feature='identity', command='lisp', params=dict(code=identity), response=response))
        reason = missing_authoring('lisp', dict(code=identity), response)
        if reason:
            gaps.append(dict(feature='identity', reason=reason))
        for feature in recipes:
            m.ex('layout.set', name='Model')
            m.ex('layer.set', name='0', current=True)
            handles = {}
            for item in feature['commands']:
                if 'capture' in item:
                    entities = m.call('query_entities', limit=10000)['entities']
                    if not entities:
                        steps.append(dict(feature=feature['feature'], error='No entity to capture after authoring refusal'))
                        break
                    handles[item['capture']] = entities[-1]['handle']
                    continue
                def resolve(v):
                    if isinstance(v, list):
                        return [resolve(x) for x in v]
                    if isinstance(v, dict):
                        return {k: resolve(x) for k, x in v.items()}
                    return handles.get(v, v) if isinstance(v, str) else v
                command, params = item['command'], resolve(item['params'])
                if command == 'imageattach':
                    params.update(path='J_img.png', data=image)
                try:
                    response = m.ex(command, **params)
                except HarnessError:
                    raise
                except RuntimeError as exc:
                    response = dict(error=str(exc))
                steps.append(dict(feature=feature['feature'], command=command,
                                  params={k: v for k, v in params.items() if k != 'data'}, response=response))
                reason = missing_authoring(command, params, response)
                if reason:
                    for field in feature['fields']:
                        gap = dict(feature=field, reason=reason)
                        if gap not in gaps:
                            gaps.append(gap)
        for dest in outputs(root, topic):
            version = dest.stem.rsplit('_', 2)[1]
            target = work / dest.name
            m.ex('saveas', **save_options(target, dest.suffix[1:].upper(), version,
                                       dest.stem.rsplit('_', 1)[1], versions))
            privacy.assert_clean(target)
    finally:
        m.close()
    return gaps, steps


SAVEAS_VERSIONS={'2000':2000,'2004':2004,'2007':2007,'2010':2010,'2013':2013,'2018':2018}

def save_options(path, format, version, encoding, versions=SAVEAS_VERSIONS):
    return dict(path=str(path), version=versions[version],
                **({'binary': encoding == 'binary'} if format == 'DXF' else {}))


def outputs(root, topic, versions):
    return sorted(root / 'native/cadcraft' / f'{topic}_{v}_{enc}.{fmt}'
                  for v in versions
                  for fmt, enc in [('dxf', 'ASCII'), ('dxf', 'binary'), ('dwg', 'binary')])



def save_source(session, source, target, format, version, encoding, versions=SAVEAS_VERSIONS):
    # Save-as renames the session drawing, so every save opens the original source.
    session.call('open', path=str(source))
    session.ex('saveas', **save_options(target, format, version, encoding, versions))
