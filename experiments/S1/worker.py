"""Isolated actual engines. This file has no expected counts or oracle imports."""
from pathlib import Path
import csv, hashlib, io, json, os, resource, socket, subprocess, sys, time
from importlib.metadata import version
from rdflib import Graph, Namespace
from rdflib.namespace import RDF, RDFS, OWL
from rdflib.collection import Collection
from owlrl import DeductiveClosure, OWLRL_Semantics

ROOT = Path(os.environ['MFG_WORKDIR']).resolve()
REPO = Path(__file__).resolve().parents[2]
N = Namespace('https://example.org/moe/operational/')
PG = Path(os.environ['MFG_PSQL'])

def sql(query):
    cp = subprocess.run([str(PG), '-X', '-w', '-h', '127.0.0.1', '-p', os.environ['MFG_PGPORT'], '-U', os.environ['MFG_PGUSER'],
                         '-d', os.environ['MFG_PGDATABASE'], '-v', 'ON_ERROR_STOP=1', '--csv', '-t', '-c', query],
                        capture_output=True, text=True, check=True, env=dict(os.environ, PGOPTIONS='-c search_path='+os.environ['MFG_PGSCHEMA']))
    return sorted(list(csv.reader(io.StringIO(cp.stdout))))

def run(mode, out):
    wall = time.perf_counter(); cpu = time.process_time()
    isolation = {}
    try:
        (ROOT / 'evaluator/answers/expected.json').read_bytes()
        isolation['oracle_read_denied'] = False
    except PermissionError:
        isolation['oracle_read_denied'] = True
    try:
        s = socket.socket(); s.settimeout(.1); s.connect(('127.0.0.1', 1)); s.close()
        isolation['unauthorized_network_denied'] = False
    except PermissionError:
        isolation['unauthorized_network_denied'] = True
    assert all(isolation.values()), isolation
    result = {'mode': mode, 'isolation': isolation, 'queries': {}, 'query_seconds': {}}
    qnames = sorted(p.stem for p in (REPO / 'queries/sparql/cq').glob('*.rq'))
    if mode == 'B0':
        query_map = {
          'all_records':'SELECT id FROM all_records', 'plan_records':'SELECT id FROM plan',
          'result_records':'SELECT id FROM report', 'candidate_pairs':'SELECT plan_id,result_id FROM candidate_pairs',
          'unmatched_plan':'SELECT id FROM plan p WHERE NOT EXISTS(SELECT 1 FROM candidate_pairs c WHERE c.plan_id=p.id)',
          'unmatched_result':'SELECT id FROM report r WHERE NOT EXISTS(SELECT 1 FROM candidate_pairs c WHERE c.result_id=r.id)',
          'wo_arithmetic_difference':'SELECT id FROM plan WHERE wo_qty <> remain_qty+snapshot_result_qty',
          'period_arithmetic_difference':'SELECT p.id FROM plan p JOIN daily_sum d USING(id) WHERE p.period_qty<>d.amount'}
        result['engine'] = sql('SELECT version()')[0][0]
        result['database_privileges'] = sql("SELECT current_user,rolsuper,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=current_user")
        result['query_text'] = query_map
        for name in qnames:
            t = time.perf_counter(); result['queries'][name] = sql(query_map[name]); result['query_seconds'][name] = time.perf_counter()-t
        result['provenance'] = sql('SELECT p.id,r.id,p.source_hash,p.locator,r.source_hash,r.locator FROM candidate_pairs c JOIN plan p ON p.id=c.plan_id JOIN report r ON r.id=c.result_id')
    else:
        asserted_path = ROOT / 'inputs/asserted.ttl'
        result['input_sha256'] = hashlib.sha256(asserted_path.read_bytes()).hexdigest()
        result['query_sha256'] = {n:hashlib.sha256((REPO/'queries/sparql/cq'/f'{n}.rq').read_bytes()).hexdigest() for n in qnames}
        g = Graph().parse(asserted_path)
        result['pre_inference'] = {
            'candidateResult': len(list(g.triples((None, N.candidateResult, None)))),
            'keyResult': len(list(g.triples((None, N.keyResult, None)))),
            'ManufacturingRecord': len(list(g.triples((None, RDF.type, N.ManufacturingRecord))))}
        removed = []
        if mode == 'minus_inverse': removed = list(g.triples((N.resultKey, OWL.inverseOf, N.keyResult)))
        elif mode == 'minus_chain':
            removed = list(g.triples((N.candidateResult, OWL.propertyChainAxiom, None)))
            result['chain_members'] = [str(x) for x in Collection(g, removed[0][2])]
        elif mode == 'minus_subclass':
            removed = [(N.PlanSnapshotRecord,RDFS.subClassOf,N.ManufacturingRecord),
                       (N.ProductionReportRecord,RDFS.subClassOf,N.ManufacturingRecord)]
        for triple in removed: assert triple in g; g.remove(triple)
        result['removed_axioms'] = [[str(x) for x in t] for t in removed]
        result['engine'] = {p:version(p) for p in ['rdflib','owlrl','pyshacl']}
        t = time.perf_counter()
        if mode != 'B1': DeductiveClosure(OWLRL_Semantics).expand(g)
        result['closure_seconds'] = time.perf_counter()-t
        for name in qnames:
            t=time.perf_counter()
            result['queries'][name]=sorted([list(map(str,row)) for row in g.query((REPO/'queries/sparql/cq'/f'{name}.rq').read_text())])
            result['query_seconds'][name]=time.perf_counter()-t
        prefix='PREFIX op: <https://example.org/moe/operational/> '
        result['provenance']=sorted([list(map(str,row)) for row in g.query(prefix+'''SELECT ?pID ?rID ?ph ?pl ?rh ?rl WHERE {
          ?p op:candidateResult ?r;op:recordId ?pID;op:source ?pf;op:locator ?pl.
          ?r op:recordId ?rID;op:source ?rf;op:locator ?rl. ?pf op:sourceHash ?ph. ?rf op:sourceHash ?rh.}''')])
        records = {u for u in g.subjects(N.recordId,None)}
        result['controls'] = {
          'plan_org_assertions': [[str(a),str(b)] for a in g.subjects(RDF.type,N.PlanSnapshotRecord) for b in g.objects(a,N.org)],
          'distinct_record_sameAs': [[str(a),str(b)] for a,b in g.subject_objects(OWL.sameAs) if a!=b and (a in records or b in records)],
          'dual_role_records': [str(a) for a in g.subjects(RDF.type,N.PlanSnapshotRecord) if (a,RDF.type,N.ProductionReportRecord) in g],
          'inverse_key_links': len(list(g.triples((None,N.keyResult,None))))}
        if mode == 'O1':
            from pyshacl import validate
            t=time.perf_counter()
            conforms, report, _ = validate(g, shacl_graph=Graph().parse(REPO/'validation/shapes.ttl'), inference='none')
            result['shacl']={'conforms':bool(conforms),'seconds':time.perf_counter()-t,'scope':'source locator/hash links, role, and no plan ORG imputation; no business identity proof'}
            report.serialize(out/'shacl_report.ttl',format='turtle')
    result['wall_seconds']=time.perf_counter()-wall
    result['cpu_seconds']=time.process_time()-cpu
    result['max_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result['resource_scope']='This Python process; PostgreSQL server CPU/RSS excluded. B0 wall includes psql startup. Not a speed comparison.'
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'mode':mode,'counts':{k:len(v) for k,v in result['queries'].items()},'wall_seconds':result['wall_seconds']}))

if __name__ == '__main__': run(sys.argv[1],Path(sys.argv[2]))
