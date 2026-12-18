"""Map selected source records to the scoped record ontology."""
import json,hashlib,argparse,time
from decimal import Decimal
from pathlib import Path
from rdflib import Graph,Namespace,URIRef,Literal,BNode
from rdflib.namespace import RDF,RDFS,OWL,XSD
from rdflib.collection import Collection
from owlrl import DeductiveClosure,OWLRL_Semantics
ROOT=Path(__file__).resolve().parents[1]
N=Namespace('https://example.org/moe/operational/')
def ident(x):return N['r_'+hashlib.sha256(str(x).encode()).hexdigest()[:24]]
def schema():
 g=Graph();g.bind('op',N);g.bind('owl',OWL)
 g.add((N.O01, RDF.type,OWL.Ontology))
 for c in ['ManufacturingRecord','PlanSnapshotRecord','ProductionReportRecord','CollectionScopedAssociationKey','SourceFile']:
  g.add((N[c],RDF.type,OWL.Class))
 for c in ['PlanSnapshotRecord','ProductionReportRecord']:g.add((N[c],RDFS.subClassOf,N.ManufacturingRecord))
 g.add((N.PlanSnapshotRecord,OWL.disjointWith,N.ProductionReportRecord))
 obj={'planKey':('PlanSnapshotRecord','CollectionScopedAssociationKey'),'resultKey':('ProductionReportRecord','CollectionScopedAssociationKey'),'keyResult':('CollectionScopedAssociationKey','ProductionReportRecord'),'candidateResult':('PlanSnapshotRecord','ProductionReportRecord'),'source':('ManufacturingRecord','SourceFile')}
 for p,(d,r) in obj.items():
  g.add((N[p],RDF.type,OWL.ObjectProperty));g.add((N[p],RDFS.domain,N[d]));g.add((N[p],RDFS.range,N[r]))
 g.add((N.resultKey,OWL.inverseOf,N.keyResult))
 head=BNode();Collection(g,head,[N.planKey,N.keyResult]);g.add((N.candidateResult,OWL.propertyChainAxiom,head))
 for p in ['recordId','workOrder','modelExpression','org','pst','locator','sourceHash','role','identityStatus','collectionScope','woQty','remainQty','snapshotResultQty','periodQty','reportedQuantity','pstDateTimeLexical','workOrderStatus','planResultFlag','dailyNumericSum','dailyMissingCount','dailyNumericCount']:
  g.add((N[p],RDF.type,OWL.DatatypeProperty))
 return g

def load_rows(path):return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
def build(data):
 g=schema();plans=load_rows(data/'plan_records.jsonl');results=load_rows(data/'result_records.jsonl');trace=[]
 for role,rows in [('plan',plans),('result',results)]:
  for r in rows:
   u=ident(r['record_id']);g.add((u,RDF.type,N.PlanSnapshotRecord if role=='plan' else N.ProductionReportRecord));g.add((u,N.recordId,Literal(r['record_id'])))
   s=r['source'];f=N['file_'+s['sha256']];g.add((f,RDF.type,N.SourceFile));g.add((f,N.sourceHash,Literal(s['sha256'])));g.add((u,N.source,f));g.add((u,N.locator,Literal(s['locator'])))
   g.add((u,N.role,Literal('plan_snapshot' if role=='plan' else 'reported_result_row')))
   for src,p in [('work_order','workOrder'),('pst','pst'),('org','org'),('collection_scope','collectionScope'),('pst_datetime','pstDateTimeLexical'),('wo_status','workOrderStatus'),('plan_result','planResultFlag')]:
    if r.get(src) is not None:g.add((u,N[p],Literal(str(r[src]))))
   model=r.get('model_suffix');wo=r.get('work_order')
   if model is not None:g.add((u,N.modelExpression,Literal(model)))
   if wo and model:
    key=[r['collection_scope'],wo,model];ku=ident('key:'+json.dumps(key,ensure_ascii=False));g.add((u,N.planKey if role=='plan' else N.resultKey,ku));g.add((ku,RDF.type,N.CollectionScopedAssociationKey));g.add((ku,N.identityStatus,Literal('UNRESOLVED_ORGANIZATION_AND_LIFECYCLE_IDENTITY')))
   for src,p in [('wo_qty','woQty'),('remain_qty','remainQty'),('snapshot_result_qty','snapshotResultQty'),('period_qty','periodQty'),('result_quantity','reportedQuantity')]:
    if r.get(src) is not None:g.add((u,N[p],Literal(Decimal(r[src]),datatype=XSD.decimal)))
   if role=='plan':
    vals=[Decimal(x['quantity'])for x in r.get('daily_quantities',[])if x.get('quantity')is not None]
    g.add((u,N.dailyNumericSum,Literal(sum(vals,Decimal(0)),datatype=XSD.decimal)));g.add((u,N.dailyNumericCount,Literal(len(vals))));g.add((u,N.dailyMissingCount,Literal(len(r.get('daily_quantities',[]))-len(vals))))
   trace.append({'record_id':r['record_id'],'ontology_iri':str(u),'source':s,'key_role':'candidate association only','numeric_sum_role':'external spreadsheet SUM over provided numeric slots; blank != observed zero'})
 return g,trace
PREFIX='PREFIX op: <https://example.org/moe/operational/> '
QUERIES={
 'all_records':'SELECT ?id WHERE {?r a op:ManufacturingRecord; op:recordId ?id}',
 'plan_records':'SELECT ?id WHERE {?r a op:PlanSnapshotRecord; op:recordId ?id}',
 'result_records':'SELECT ?id WHERE {?r a op:ProductionReportRecord; op:recordId ?id}',
 'candidate_pairs':'SELECT ?plan ?result WHERE {?p op:candidateResult ?r; op:recordId ?plan. ?r op:recordId ?result}',
 'unmatched_plan':'SELECT ?id WHERE {?p a op:PlanSnapshotRecord; op:recordId ?id. FILTER NOT EXISTS {?p op:candidateResult ?r}}',
 'unmatched_result':'SELECT ?id WHERE {?r a op:ProductionReportRecord; op:recordId ?id. FILTER NOT EXISTS {?p op:candidateResult ?r}}',
 'wo_arithmetic_difference':'SELECT ?id WHERE {?p a op:PlanSnapshotRecord; op:recordId ?id; op:woQty ?w; op:remainQty ?rem; op:snapshotResultQty ?s. FILTER(?w != (?rem + ?s))}',
 'period_arithmetic_difference':'SELECT ?id WHERE {?p a op:PlanSnapshotRecord; op:recordId ?id; op:periodQty ?q; op:dailyNumericSum ?s. FILTER(?q != ?s)}',
 'plan_org_assertions':'SELECT ?id ?org WHERE {?p a op:PlanSnapshotRecord; op:recordId ?id; op:org ?org}'
}
def queries(g):return {k:sorted([list(map(str,row))for row in g.query(PREFIX+q)])for k,q in QUERIES.items()}
