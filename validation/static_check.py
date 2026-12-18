"""Data-free static inspection. Never imports or executes the research pipeline."""
from pathlib import Path
import ast,json,re
ROOT=Path(__file__).resolve().parents[1]

def main():
    files=[p for p in ROOT.rglob('*') if p.is_file() and not any(x in p.parts for x in ('.venv','venv','.git','__pycache__','private','work'))]
    counts={'python_parsed':0,'json_parsed':0,'turtle_parsed':0,'sparql_parsed':0}
    for p in files:
        if p.suffix=='.py':ast.parse(p.read_text(),filename=str(p.relative_to(ROOT)));counts['python_parsed']+=1
        elif p.suffix=='.json':json.loads(p.read_text());counts['json_parsed']+=1
    from rdflib import Graph,Namespace
    from rdflib.namespace import RDF,OWL,RDFS
    from rdflib.collection import Collection
    from rdflib.plugins.sparql.parser import parseQuery
    for p in files:
        if p.suffix=='.ttl':Graph().parse(p);counts['turtle_parsed']+=1
        elif p.suffix=='.rq':parseQuery(p.read_text());counts['sparql_parsed']+=1
    n=Namespace('https://example.org/moe/operational/');g=Graph().parse(ROOT/'ontology/schema.ttl')
    assert len(set(g.subjects(RDF.type,OWL.Class)))==5
    assert len(set(g.subjects(RDF.type,OWL.ObjectProperty)))==5
    assert len(set(g.subjects(RDF.type,OWL.DatatypeProperty)))==21
    assert (n.resultKey,OWL.inverseOf,n.keyResult) in g
    assert list(Collection(g,g.value(n.candidateResult,OWL.propertyChainAxiom)))==[n.planKey,n.keyResult]
    assert (n.source,RDFS.domain,n.ManufacturingRecord) in g
    assert (n.PlanSnapshotRecord,OWL.disjointWith,n.ProductionReportRecord) in g
    s1=json.loads((ROOT/'experiments/S1/design.json').read_text())
    s2=json.loads((ROOT/'experiments/S2/design.json').read_text())
    assert s1['CQ_denominator']==8 and s2['CQ_denominator']==6
    assert s1['query_names'][:6]==s2['query_names']
    selects=json.loads((ROOT/'queries/sql/selects.json').read_text())
    for q in s1['query_names']:
        assert q in selects and (ROOT/f'queries/sparql/cq/{q}.rq').is_file()
    # Relative documentation links, without following external URLs.
    for p in files:
        if p.suffix!='.md':continue
        for target in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            target=target.split('#',1)[0]
            if target and not re.match(r'\w+://',target):
                assert (p.parent/target).is_file(),f'Broken link in {p.name}: {target}'
    print(json.dumps({'status':'STATIC_CHECK_PASS','checks':counts,'new_experiments':0,
        'runtime_validation':'NOT_PERFORMED','SQL_execution':'NOT_PERFORMED','original_data_required_for_numeric_reproduction':True},indent=2))

if __name__=='__main__':main()
