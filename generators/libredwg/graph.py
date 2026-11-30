"""Construct LibreDWG ownership graphs from authored templates."""
import copy
import json

def h(o):
    return o['handle'][2]

def ref(o, code=4):
    n = h(o) if isinstance(o, dict) else o
    return [code, max(1, (n.bit_length() + 7) // 8), n, n] if n else [0, 0, 0, 0]

class Drawing:

    def __init__(self, root):
        self.sources = {root / 'generators/libredwg/skeleton.json'}
        self.root = root
        self.d = copy.deepcopy(json.loads((root / 'generators/libredwg/skeleton.json').read_text()))
        self.objects = self.d['OBJECTS']
        self.objects[:] = [o for o in self.objects if o.get('entity') != 'LINE']
        self.n = 100
        self.ms = self.find('BLOCK_HEADER', '*MODEL_SPACE')
        self.ps = self.find('BLOCK_HEADER', '*PAPER_SPACE')
        self.spaces = {h(self.ms): [], h(self.ps): []}
        self.classes = {c['dxfname']: c for c in self.d['CLASSES']}
        self.templates = {}

    def find(self, t, name=None):
        return next((o for o in self.objects if o.get('object', o.get('entity')) == t and (name is None or o.get('name') == name)))

    def new(self, t, entity=False, **kw):
        o = {'entity' if entity else 'object': t, 'type': {'DIMSTYLE': 69, 'UCS': 63, 'VIEW': 61, 'XRECORD': 79, 'DICTIONARYVAR': 505, 'SCALE': 506, 'IMAGE': 507, 'IMAGEDEF': 508, 'IMAGEDEF_REACTOR': 509, 'HATCH': 78, 'WIPEOUT': 510, 'SORTENTSTABLE': 511, 'TABLE': 512, 'VISUALSTYLE': 513, 'REGION': 38, '3DSOLID': 39}.get(t, 0), 'handle': [0, 1, self.n, self.n], 'size': 0, 'bitsize': 0}
        self.n += 1
        if entity:
            o.update(entmode=2, color=256, layer=ref(16, 5), ltype_scale=1.0, linewt=29, nolinks=1, extrusion=[0.0, 0.0, 1.0])
        o.update(kw)
        self.objects.append(o)
        return o

    def template(self, t, command=''):
        if t not in self.templates:
            self.sources.add(self.root / 'generators/libredwg/templates' / (('dimension_linear' if t == 'DIMSTYLE' else t.lower()) + '.json'))
            data = json.loads((self.root / 'generators/libredwg/templates' / (('dimension_linear' if t == 'DIMSTYLE' else t.lower()) + '.json')).read_text())
            self.templates[t] = next((o for o in data['OBJECTS'] if o.get('entity', o.get('object')) == t))
            for c in data['CLASSES']:
                self.classes[c['dxfname']] = c
        return copy.deepcopy(self.templates[t])

    def add(self, t, command, owner=None, layer=None, **kw):
        o = self.template(t, command)
        o['handle'] = [0, 2, self.n, self.n]
        self.n += 1
        for k in ['index', 'prev_entity', 'next_entity']:
            o.pop(k, None)
        if t == 'VIEWPORT':
            o['vport_entity_header'] = ref(0)
        if t.startswith('DIMENSION'):
            o['block'] = ref(0)
            o['dimstyle'] = ref(self.table('DIMSTYLE', 'Standard'), 5)
        o['nolinks'] = 1
        o.update(kw)
        self.objects.append(o)
        if 'entity' in o:
            owner = owner or self.ms
            o['ownerhandle'] = ref(owner)
            o['entmode'] = 2 if owner is self.ms else 1 if owner is self.ps else 0
            self.spaces.setdefault(h(owner), []).append(o)
            if layer:
                o['layer'] = ref(self.layer(layer), 5)
        return o

    def table(self, t, name, **kw):
        try:
            o = self.find(t, name)
        except StopIteration:
            try:
                base = self.find(t)
            except StopIteration:
                base = self.template('DIMSTYLE') if t == 'DIMSTYLE' else None
            o = self.new(t, **copy.deepcopy({k: v for k, v in (base or {}).items() if k not in ['object', 'handle', 'index', 'ownerhandle']}))
            o['name'] = name
            control = self.find(t + '_CONTROL')
            o['ownerhandle'] = ref(control)
            control.setdefault('entries', []).append(ref(o, 2))
            control['num_entries'] = len(control['entries'])
        o.update(kw)
        return o

    def layer(self, name, **kw):
        return self.table('LAYER', name, **kw)

    def block(self, name, **kw):
        o = self.table('BLOCK_HEADER', name, **kw) if False else self.new('BLOCK_HEADER', **copy.deepcopy({k: v for k, v in self.ms.items() if k not in ['object', 'handle', 'index', 'first_entity', 'last_entity', 'entities', 'block_entity', 'endblk_entity', 'layout']}))
        o.update(name=name, ownerhandle=ref(1), **kw)
        ctrl = self.find('BLOCK_CONTROL')
        ctrl.setdefault('entries', []).append(ref(o, 2))
        ctrl['num_entries'] = len(ctrl['entries'])
        b = self.add('BLOCK', 'block "TEMP"', owner=o, name=name)
        e = self.add('ENDBLK', 'block "TEMP"\nendblk', owner=o)
        self.spaces[h(o)] = []
        o['block_entity'] = ref(b, 3)
        o['endblk_entity'] = ref(e, 3)
        o['layout'] = ref(0)
        return o

    def dictionary(self, key, parent=None):
        parent = parent or self.find('DICTIONARY')
        o = self.new('DICTIONARY', ownerhandle=ref(parent), cloning=1, is_hardowner=0, items={})
        self.file(parent, key, o)
        return o

    def file(self, parent, key, o):
        parent.setdefault('items', {})[key] = ref(o, 2)
        parent['numitems'] = len(parent['items'])
        o['ownerhandle'] = ref(parent)

    def finish(self):
        for o in self.objects:
            if o.get('object') == 'BLOCK_HEADER':
                es = self.spaces.get(h(o), [])
                o['entities'] = [ref(e) for e in es]
                o['num_owned'] = len(es)
                o['first_entity'] = ref(es[0]) if es else ref(0)
                o['last_entity'] = ref(es[-1]) if es else ref(0)
                for i, e in enumerate(es):
                    e['prev_entity'] = ref(es[i - 1]) if i else ref(0)
                    e['next_entity'] = ref(es[i + 1]) if i + 1 < len(es) else ref(0)
                    e['nolinks'] = 0
            if o.get('object') == 'LTYPE':
                o.setdefault('dashes', [])
        self.d['HEADER']['HANDSEED'] = [0, 1, self.n + 20, self.n + 20]
        self.d['CLASSES'] = list(self.classes.values())
        fixed = {'XRECORD': 79, 'DIMSTYLE': 69, 'UCS': 63, 'VIEW': 61, 'DICTIONARY': 42, 'HATCH': 78, 'REGION': 38, '3DSOLID': 39}
        for o in self.objects:
            t = o.get('object', o.get('entity'))
            if t in ['SCALE', 'IMAGE', 'IMAGEDEF', 'IMAGEDEF_REACTOR', 'WIPEOUT', 'SORTENTSTABLE', 'TABLE', 'VISUALSTYLE', 'DICTIONARYVAR']:
                dxf = {'TABLE': 'ACAD_TABLE'}.get(t, t)
                if dxf not in self.classes:
                    c = {'number': 500 + len(self.classes), 'proxyflag': 0, 'appname': 'ObjectDBX Classes', 'cppname': 'AcDb' + t.title().replace('_', ''), 'dxfname': dxf, 'is_zombie': 0, 'item_class_id': 499 if 'object' in o else 498, 'num_instances': 1, 'dwg_version': 23, 'maint_version': 0, 'unknown_1': 0, 'unknown_2': 0}
                    self.classes[dxf] = c
                o['type'] = self.classes[dxf]['number']
        self.d['CLASSES'] = list(self.classes.values())
        for i, o in enumerate(self.objects):
            o['index'] = i
            o['handle'][1] = max(1, (o['handle'][2].bit_length() + 7) // 8)
            if o.get('entity') == 'ATTRIB':
                o.pop('prompt', None)
            if o.get('entity') in ['ATTRIB', 'ATTDEF']:
                o['tag'] = o.get('tag', 'TAG').strip(chr(34))
        return self.d
