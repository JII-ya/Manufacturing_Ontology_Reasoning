"""S2 execution: six reused SQL/O1 CQs and an explicit SPARQL path control."""
from pathlib import Path
import csv,hashlib,io,json,os,resource,socket,subprocess,sys,time
from importlib.metadata import version
from rdflib import Graph, Namespace
from rdflib.namespace import RDF, OWL
ROOT=Path(os.environ['MFG_WORKDIR']).resolve(); BASE=Path(__file__).resolve().parents[2]
N=Namespace('https://example.org/moe/operational/')
PG=Path(os.environ['MFG_PSQL'])
def sql(q):
 cp=subprocess.run([str(PG),'-X','-w','-h','127.0.0.1','-p',os.environ['MFG_PGPORT'],'-U',os.environ['MFG_PGUSER'],'-d',os.environ['MFG_PGDATABASE'],'--csv','-t','-v','ON_ERROR_STOP=1','-c',q],capture_output=True,text=True,check=True,env=dict(os.environ,PGOPTIONS='-c search_path='+os.environ['MFG_PGSCHEMA']))
 return sorted(list(csv.reader(io.StringIO(cp.stdout))))
def main(mode,out):
 start=time.perf_counter();cpu=time.process_time();stages=[];result={'method':mode,'stages':stages}
 def measured(name,fn):
  t=time.perf_counter();c=time.process_time();v=fn();stages.append({'stage':name,'wall_seconds':time.perf_counter()-t,'client_cpu_seconds':time.process_time()-c});return v
 try:(ROOT/'evaluator/answers/expected.json').read_bytes();denied=False
 except PermissionError:denied=True
 assert denied,'Oracle readable'
 try:
  s=socket.socket();s.settimeout(.1);s.connect(('127.0.0.1',1));network_denied=False
 except PermissionError:network_denied=True
 assert network_denied
 result['isolation']={'oracle_read_denied':denied,'unauthorized_network_denied':network_denied}
 names=json.loads((ROOT/'inputs/query_names.json').read_text())
 if mode=='SQL':
  qs=json.loads((ROOT/'inputs/sql_queries.json').read_text());result['engine']=sql('SELECT version()')[0][0]
  result['answers']={q:measured('query_'+q,lambda q=q:sql(qs[q])) for q in names}
  checks=measured('source_contract_validation',lambda:sql(f"SELECT count(*)::text FROM (SELECT id,scope,source_hash,locator FROM plan UNION ALL SELECT id,scope,source_hash,locator FROM report) s WHERE id IS NULL OR scope <> '{os.environ['MFG_SCOPE']}' OR source_hash IS NULL OR length(source_hash) <> 64 OR locator IS NULL"))
  assert checks==[['0']]
  result['validation']={'source_contract_violations':0,'plan_org_policy':'Plan table has no ORG column','role_policy':'Separate plan/report source tables; record PKs enforced','scope':'Equivalent source/role invariants; no new semantic interpreter'}
  result['provenance']=measured('provenance_query_and_packaging',lambda:sql('SELECT p.id,r.id,p.scope,p.source_hash,p.locator,r.source_hash,r.locator FROM candidate_pairs c JOIN plan p ON p.id=c.plan_id JOIN report r ON r.id=c.result_id'))
 else:
  g=measured('RDF_load',lambda:Graph().parse(ROOT/'inputs/asserted.ttl'))
  result['engine']={x:version(x) for x in ['rdflib','owlrl','pyshacl']}
  if mode=='PATH':
   result['answers']={'candidate_pairs':measured('explicit_path_query',lambda:sorted([list(map(str,row)) for row in g.query((ROOT/'inputs/path_query.rq').read_text())]))}
  else:
   result['preinference_target_counts']={'candidate':len(list(g.triples((None,N.candidateResult,None)))),'inverse':len(list(g.triples((None,N.keyResult,None)))),'common_type':len(list(g.triples((None,RDF.type,N.ManufacturingRecord))))}
   assert not any(result['preinference_target_counts'].values())
   from owlrl import DeductiveClosure,OWLRL_Semantics
   measured('OWL_RL_closure',lambda:DeductiveClosure(OWLRL_Semantics).expand(g))
   result['answers']={q:measured('query_'+q,lambda q=q:sorted([list(map(str,row)) for row in g.query((BASE/'queries/sparql/cq'/f'{q}.rq').read_text())])) for q in names}
   from pyshacl import validate
   conforms,report,_=measured('SHACL_validation',lambda:validate(g,shacl_graph=Graph().parse(BASE/'validation/shapes.ttl'),inference='none'))
   report.serialize(out/'shacl_report.ttl',format='turtle')
   result['validation']={'shacl_conforms':bool(conforms),'message_note':'Same no-organization-imputation shape; source-specific message generalized for distribution.'}
   assert conforms
   result['provenance']=measured('provenance_query_and_packaging',lambda:sorted([list(map(str,row)) for row in g.query('''PREFIX op: <https://example.org/moe/operational/>
    SELECT ?pID ?rID ?scope ?ph ?pl ?rh ?rl WHERE {
    ?p op:candidateResult ?r;op:recordId ?pID;op:collectionScope ?scope;op:source ?pf;op:locator ?pl.
    ?r op:recordId ?rID;op:source ?rf;op:locator ?rl. ?pf op:sourceHash ?ph. ?rf op:sourceHash ?rh.}''')]))
   result['forbidden_assertions']={'plan_org':len([(p,o) for p in g.subjects(RDF.type,N.PlanSnapshotRecord) for o in g.objects(p,N.org)]),'distinct_sameAs':len([(s,o) for s,o in g.subject_objects(OWL.sameAs) if s!=o])}
 result.update(wall_seconds=time.perf_counter()-start,client_cpu_seconds=time.process_time()-cpu,max_client_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,server_resources='Not collected; SQL server CPU/RSS excluded. No speed ratio.',cache_policy='single execution, no warmup; state uncontrolled; source prep has read files')
 (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'method':mode,'answer_counts':{q:len(a) for q,a in result['answers'].items()},'seconds':result['wall_seconds']}))
if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]))
