"""Supplementary, separately recorded direct SPARQL path control.

Not a change to the frozen B1 queries and not added to the CQ denominator.
Question fixed before execution: can a hand-written path express the same
candidate relation without OWL reasoning, using the full existing key facts?
"""
from pathlib import Path
import hashlib,json,os,sys,time
from rdflib import Graph
ROOT=Path(os.environ['MFG_WORKDIR']).resolve()
QUERY='''PREFIX op: <https://example.org/moe/operational/>
SELECT ?plan ?result WHERE {
 ?p op:planKey/^op:resultKey ?r;op:recordId ?plan.
 ?r op:recordId ?result.
}'''
out=Path(sys.argv[1]);t=time.perf_counter()
g=Graph().parse(ROOT/'inputs/asserted.ttl')
rows=sorted([list(map(str,row)) for row in g.query(QUERY)])
(out/'result.json').write_text(json.dumps({'query':QUERY,'reasoning':False,'rows':rows,
 'input_sha256':hashlib.sha256((ROOT/'inputs/asserted.ttl').read_bytes()).hexdigest(),
 'wall_seconds':time.perf_counter()-t,'scope':'Supplementary expressibility control, outside frozen 8 CQs'},indent=2)+'\n')
print(json.dumps({'direct_SPARQL_path_rows':len(rows),'reasoning':False}))
