import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checker.json_io import write_json
import json
p=Path(__file__).parent
string={'type':'string','minLength':1};sha={'type':'string','pattern':'^[a-f0-9]{64}$'}
def obj(props,required=None):return {'type':'object','properties':props,'required':required or list(props),'additionalProperties':False}
identity={'intent_id':string,'representation_id':string}
selector=obj({'kind':{'enum':['identity','query_count','insert_attributes','linetype_pattern','complex_pattern','table','block','layer_count','layout_count','viewport_freeze','viewport_color','object','xdata','xrecord','group','feature_attr']},'table':string,'name':string,'attr':string,'dictionary':string},['kind'])
required_by_kind={'feature_attr':['table','name','attr'],'table':['table','name','attr'],'block':['name','attr'],'layout_count':['name'],'viewport_color':['name'],'object':['dictionary','name','attr'],'group':['name'],'query_count':['name'],'linetype_pattern':['name'],'complex_pattern':['name','attr']}
selector['allOf']=[{'if':{'properties':{'kind':{'const':k}}},'then':{'required':v}} for k,v in required_by_kind.items()]
selector['properties']['kind']['enum'] += ['container_entity', 'mtext_content', 'header_value']
selector['properties'].update(container={'enum': ['block', 'paper']}, space=string, parent=string)
for kind, keys in {'container_entity': ['table','name','container','space','attr'], 'mtext_content': ['name','attr'], 'header_value': ['name']}.items():
 selector['allOf'].append({'if': {'properties': {'kind': {'const': kind}}}, 'then': {'required': keys}})
selector['allOf'] += [
 {'if': {'properties': {'kind': {'const': 'container_entity'}}}, 'then': {'properties': {'attr': {'enum': ['placement','vertices']}}, 'allOf': [
  {'if': {'properties': {'table': {'enum': ['ATTRIB','VERTEX','SEQEND']}}}, 'then': {'required': ['parent']}, 'else': {'not': {'required': ['parent']}}},
  {'if': {'properties': {'attr': {'const': 'vertices'}}}, 'then': {'properties': {'table': {'const': 'LEADER'}}}}]}},
 {'if': {'properties': {'kind': {'const': 'mtext_content'}}}, 'then': {'properties': {'attr': {'enum': ['commands','text','column_type','column_count','column_width','column_gutter_width']}}}},
 {'if': {'properties': {'kind': {'const': 'header_value'}}}, 'then': {'properties': {'name': {'type': 'string', 'pattern': r'^\$[A-Z0-9]+$'}}, 'not': {'required': ['attr']}}}
]
f=obj({'id':string,'value':{},'selector':selector,'reference':obj({'section':string,'source':string,'url':{'type':'string','format':'uri','pattern':r'^https://help\.autodesk\.com/cloudhelp/\d{4}/ENU/AutoCAD-DXF/files/GUID-[A-F0-9-]+\.htm(?:#.*)?$'},'basis':string,'basis_type':{'enum':['normative','application_semantics','compatibility_policy','synthetic']}}),'tolerance':{'type':'number','minimum':0},'versions':{'type':'array','items':{'enum':['AC1009','AC1015','AC1018','AC1021','AC1024','AC1027','AC1032']},'minItems':1,'uniqueItems':True}})
f['properties']['relative_tolerance']={'type':'number','minimum':0,'maximum':1}
f['allOf']=[{'if': {'properties': {'selector': {'properties': {'kind': {'const': 'header_value'}}}}}, 'then': {'required': ['relative_tolerance']}, 'else': {'not': {'required': ['relative_tolerance']}}}]
f['properties']['recomputed_width_relative_tolerance']={'type':'number','minimum':0,'maximum':1}
intent=obj({**identity,'feature_fields':{'type':'object','additionalProperties':{'type':'array','items':string,'minItems':1,'uniqueItems':True}},'title':string,'description':string,'status':{'enum':['wanted','planned','blocked']},'features':{'type':'array','items':string,'minItems':1,'uniqueItems':True},'expected':{'type':'array','items':f,'minItems':1}})
intent['required']=['intent_id','title','description']
intent['allOf']=[{'if':{'not':{'required':['status']}},'then':{'required':['representation_id','features','expected']}}]
side=obj({**identity,'program':{'enum':['ezdxf','oda','bricscad','cadcraft','autocad','libredwg']},'build':string,'format':{'enum':['DXF','DWG']},'version':{'enum':['R12','2000','2004','2007','2010','2013','2018']},'encoding':{'enum':['ASCII','binary']},'made_by':obj({'script':string,'input_digest':sha,'route':string,'recipe':string,'recipe_digest':sha},['script','input_digest']),'content_digest':sha,'ezdxf_based':{'type':'boolean'},'digest_reader':string,'scored_through':string,'independent_readers_not_tried':{'type':'array','items':string},'independent_readers_refused':{'type':'array','minItems':1,'items':obj({'reader':string,'message':string},['reader','message'])}},['intent_id','representation_id','program','build','format','version','encoding','made_by','content_digest','ezdxf_based'])
for n,s in [('intent',intent),('provenance',side)]:s['$schema']='https://json-schema.org/draft/2020-12/schema';write_json(p/(n+'.schema.json'), s, indent=2)
