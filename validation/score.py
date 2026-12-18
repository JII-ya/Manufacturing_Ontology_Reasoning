"""Score future private saved outputs; never execute a research engine.

Distribution wrapper. S1 metric function is copied unchanged; S2 retains its
separate empty-set convention. No historical answer IDs or totals are embedded.
"""
from pathlib import Path
import argparse,csv,hashlib,json
REPO=Path(__file__).resolve().parents[1]

def metrics(expected, actual):
    e={tuple(x) for x in expected};a={tuple(x) for x in actual}
    tp=sorted(e&a);fp=sorted(a-e);fn=sorted(e-a)
    p=len(tp)/len(a) if a else None;r=len(tp)/len(e) if e else None
    denominator=2*len(tp)+len(fp)+len(fn)
    return {'TP':len(tp),'FP':len(fp),'FN':len(fn),'precision':p,'recall':r,
       'f1':2*len(tp)/denominator if denominator else None,'correct_row_recovery':r,
       'exact_match':a==e and len(a)==len(actual),'duplicate_output_rows':len(actual)-len(a),
       'tp_ids':tp,'fp_ids':fp,'fn_ids':fn,'expected_rows':len(e),'actual_rows':len(actual)}

def metrics_s2(expected,actual):
    # The exact empty-set conventions used in the S2 finalizer are retained.
    e,a={tuple(x) for x in expected},{tuple(x) for x in actual}
    tp,fp,fn=len(a&e),len(a-e),len(e-a)
    precision=tp/len(a) if a else (1.0 if not e else 0.0)
    recall=tp/len(e) if e else 1.0
    f1=2*precision*recall/(precision+recall) if precision+recall else 0.0
    return {'TP':tp,'FP':fp,'FN':fn,'precision':precision,'recall':recall,'f1':f1,
       'correct_row_recovery':recall,'exact_match':a==e and len(actual)==len(a),
       'duplicate_output_rows':len(actual)-len(a),'expected_rows':len(e),'actual_rows':len(actual),
       'tp_ids':sorted(a&e),'fp_ids':sorted(a-e),'fn_ids':sorted(e-a)}

def main(study,work,run_name):
    read=lambda p:json.loads(p.read_text())
    run=work/'runs'/run_name;out=run/'evaluation';out.mkdir(exist_ok=False)
    expected=read(work/'evaluator/answers/expected.json')
    modes=read(REPO/f'experiments/{study}/design.json')['methods']
    names=read(REPO/f'experiments/{study}/design.json')['query_names']
    if set(expected)!=set(names):raise ValueError('Expected query contract mismatch')
    outputs={m:read(run/m/'result.json') for m in modes}
    metrics_fn=metrics if study=='S1' else metrics_s2
    audit={};rows=[];summaries={}
    for mode,d in outputs.items():
        answers=d['queries' if study=='S1' else 'answers']
        scored=['candidate_pairs'] if mode=='PATH' else names
        if set(answers)!=set(scored):raise ValueError('Worker query contract mismatch')
        audit[mode]={q:metrics_fn(expected[q],answers[q]) for q in scored}
        for q,m in audit[mode].items():rows.append({'method':mode,'query':q,**{k:v for k,v in m.items() if not k.endswith('_ids')}})
        ms=list(audit[mode].values());tp=sum(m['TP'] for m in ms);fp=sum(m['FP'] for m in ms);fn=sum(m['FN'] for m in ms)
        summaries[mode]={'CQ_exact':sum(m['exact_match'] for m in ms),'CQ_total':len(ms),
           'TP_occurrences':tp,'FP_occurrences':fp,'FN_occurrences':fn,
           'micro_precision':tp/(tp+fp) if tp+fp else None,
           'micro_recall':tp/(tp+fn) if tp+fn else None,'micro_f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None}
    key='queries' if study=='S1' else 'answers';sql='B0' if study=='S1' else 'SQL'
    o=outputs['O1'];s=outputs[sql]
    checks={'SQL_O1_query_ID_equality':s[key]==o[key],
            'SQL_O1_provenance_equality':s['provenance']==o['provenance'],
            'isolation_probes':all(all(d['isolation'].values()) for d in outputs.values())}
    changes={}
    if study=='S1':
        checks['B1_O1_identical_graph_and_queries']=(outputs['B1']['input_sha256']==o['input_sha256'] and outputs['B1']['query_sha256']==o['query_sha256'])
        checks['no_prematerialized_targets']=not any(o['pre_inference'].values())
        checks['SHACL_conforms']=o['shacl']['conforms']
        for mode in ['minus_inverse','minus_chain','minus_subclass']:
            changes[mode]=[q for q in names if outputs[mode][key][q]!=o[key][q]]
        checks['inverse_dependency']=set(changes['minus_inverse'])=={'candidate_pairs','unmatched_plan','unmatched_result'}
        checks['chain_dependency']=set(changes['minus_chain'])=={'candidate_pairs','unmatched_plan','unmatched_result'}
        checks['subclass_no_effect']=not changes['minus_subclass']
        checks['no_unsupported_identity_org_or_dual_role']=all(not d['controls']['plan_org_assertions'] and not d['controls']['distinct_record_sameAs'] and not d['controls']['dual_role_records'] for d in outputs.values() if 'controls' in d)
        path=read(run/'PATH/result.json')['rows']
    else:
        checks['SHACL_conforms']=o['validation']['shacl_conforms']
        checks['no_prematerialized_targets']=not any(o['preinference_target_counts'].values())
        checks['no_unsupported_assertions']=not any(o['forbidden_assertions'].values())
        checks['SQL_source_contract']=s['validation']['source_contract_violations']==0
        path=outputs['PATH']['answers']['candidate_pairs']
        selects=read(REPO/'queries/sql/selects.json');target=read(work/'inputs/sql_queries.json')
        checks['six_SQL_SELECTs_unchanged']=all(target[n]==selects[n] for n in names)
    checks['explicit_path_ID_equality']=path==o[key]['candidate_pairs']==expected['candidate_pairs']
    freeze=read(work/'freeze.json')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    checks['frozen_inputs_unchanged']=all(sha(work/p)==h for p,h in freeze['inputs'].items())
    checks['frozen_repository_unchanged']=all(sha(REPO/p)==h for p,h in freeze['repository'].items())
    checks['frozen_expected_unchanged']=sha(work/'evaluator/answers/expected.json')==freeze['expected_sha256']
    trace={r['record_id']:r for r in read(work/'evidence/mapping_trace.json')}
    scope=read(work/'inputs/run_config.json')['scope'];prov=[]
    for p,r in expected['candidate_pairs']:
        ps,rs=trace[p]['source'],trace[r]['source']
        prov.append([p,r]+([scope] if study=='S2' else [])+[ps['sha256'],ps['locator'],rs['sha256'],rs['locator']])
    checks['provenance_matches_source_trace']=sorted(prov)==o['provenance']==s['provenance']
    checks['complete_methods_exact']=all(m['exact_match'] for mode in [sql,'O1'] for m in audit[mode].values())
    result={'study':study,'methods':summaries,'checks':checks,'ablations_changed_queries':changes,
       'path_control_outside_main_CQ_denominator':True,'status':'PASS' if all(checks.values()) else 'FAIL',
       'metric_scope':'Query-tagged answer occurrences, not independent samples or unique triples',
       'packaging_wrapper_not_historical_runner':True}
    for name,value in [('summary.json',result),('answer_id_audit.json',audit)]:
        (out/name).write_text(json.dumps(value,indent=2)+'\n')
    with (out/'query_metrics.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(result['status'])
    if not all(checks.values()):raise RuntimeError('Failed checks retained in private evaluation output')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',choices=['S1','S2'],required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--run-name',default='run_001')
    a=p.parse_args();main(a.study,a.work.resolve(),a.run_name)
