"""Postprocess saved candidate pairs; no reasoning, no new query evaluation.

Adapted from the S1 analysis and S2 finalizer. These source-and-axiom witnesses
are not formal proofs issued by the reasoner. All outputs remain private.
"""
from pathlib import Path
import argparse,json
from rdflib import Graph,Namespace
N=Namespace('https://example.org/moe/operational/')

def main(study,work,run_name):
    read=lambda p:json.loads(p.read_text())
    run=work/'runs'/run_name
    dest=run/'source_witnesses.json'
    if dest.exists():raise FileExistsError('Preserve prior witnesses')
    trace={r['record_id']:r for r in read(work/'evidence/mapping_trace.json')}
    result=read(run/'O1/result.json');pairs=result['queries' if study=='S1' else 'answers']['candidate_pairs']
    g=Graph().parse(work/'inputs/asserted.ttl');ids={str(v):u for u,v in g.subject_objects(N.recordId)}
    witnesses=[]
    for p,r in pairs:
        shared=set(g.objects(ids[p],N.planKey)) & set(g.objects(ids[r],N.resultKey))
        if len(shared)!=1:raise ValueError('Expected one asserted common association key')
        k=next(iter(shared))
        if list(g.objects(ids[p],N.collectionScope))!=list(g.objects(ids[r],N.collectionScope)):
            raise ValueError('Collection scope mismatch')
        witnesses.append({'plan_id':p,'report_id':r,'plan_source':trace[p]['source'],'report_source':trace[r]['source'],
          'asserted_path':[[str(ids[p]),str(N.planKey),str(k)],[str(ids[r]),str(N.resultKey),str(k)]],
          'axioms':['resultKey owl:inverseOf keyResult','candidateResult owl:propertyChainAxiom (planKey keyResult)'],
          'proof_kind':'POSTPROCESSED_SOURCE_AND_AXIOM_WITNESS_NOT_NATIVE_REASONER_PROOF',
          'interpretation':'Candidate only; organization, real-world identity and production completion unresolved'})
    dest.write_text(json.dumps(witnesses,indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',choices=['S1','S2'],required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--run-name',default='run_001')
    a=p.parse_args();main(a.study,a.work.resolve(),a.run_name)
