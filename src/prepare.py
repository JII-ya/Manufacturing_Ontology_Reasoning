"""Distribution-only binding/packaging wrapper around the retained reader/mapper.

NOT executed for this release. Private workbooks and approved bindings required.
No network and no automatic search for source files. Never overwrite a work area.
"""
from pathlib import Path
import argparse, csv, hashlib, json, os, re, shutil
import source_reader
import mapping

REPO = Path(__file__).resolve().parents[1]

def binding(path):
    cfg = json.loads(path.read_text())
    if cfg['study'] not in ('S1', 'S2'):
        raise ValueError('Set study to S1 or S2')
    # Scope is also used as a SQL literal by the retained S2 validation query.
    if not isinstance(cfg['scope'], str) or not re.fullmatch(r'[A-Za-z0-9_.:-]+', cfg['scope']):
        raise ValueError('Use a nonempty local alphanumeric scope token')
    for role in ('PLAN', 'REPORT'):
        src = cfg['sources'][role]
        if not all(isinstance(src.get(k), str) and src[k] for k in ('source_path','sheet','file_id','sha256')):
            raise ValueError('Complete private source bindings before execution')
        if not Path(src['source_path']).is_absolute() or not Path(src['source_path']).is_file():
            raise ValueError('Bind an existing absolute local workbook path')
        if not re.fullmatch(r'[0-9a-f]{64}', src['sha256']):
            raise ValueError('A locally verified SHA-256 is required')
        c = cfg['columns'][role]
        names = set(c['code_fields'].values())
        needed = {'model','suffix','wo_status'} if role == 'PLAN' else {'org','model_suffix','plan_result'}
        quantities = {'wo_qty','remain_qty','period_qty','snapshot_result_qty'} if role == 'PLAN' else {'result_quantity'}
        if names != needed or set(c['quantities'].values()) != quantities:
            raise ValueError('Binding must implement the existing fixed-role field contract')
        columns = [c['work_order'],c['date'],*c['code_fields'],*c['quantities'],*c.get('daily',[])]
        if not all(isinstance(x,str) and re.fullmatch(r'[A-Z]+',x) for x in columns):
            raise ValueError('Excel column letters required; no automatic schema inference')
        if set(c['selected_columns']) != set(columns) or len(set(c['selected_columns'])) != len(c['selected_columns']):
            raise ValueError('Retain the original selected-column set and locator order in the binding')
        if role == 'PLAN' and (not c['daily'] or len(set(c['daily'])) != len(c['daily'])):
            raise ValueError('Provide the original ordered displayed daily columns, without duplicates')
    if cfg['sources']['PLAN']['file_id'] == cfg['sources']['REPORT']['file_id']:
        raise ValueError('Plan/report source IDs must be distinct')
    return cfg

def main(config, work):
    os.umask(0o077)
    cfg = binding(config)
    if work.exists():
        raise FileExistsError('Use a fresh private work directory')
    for src in cfg['sources'].values():
        if hashlib.sha256(Path(src['source_path']).read_bytes()).hexdigest() != src['sha256']:
            raise ValueError('Source hash differs from approved local binding')
    work.mkdir(parents=True)
    inp=work/'inputs'; inp.mkdir()
    ev=work/'evidence'; ev.mkdir()
    source_reader.configure(cfg)
    records,stats,headers,dates=source_reader.extraction(cfg['sources'])
    def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n')
    for role,name in [('PLAN','plan_records.jsonl'),('REPORT','result_records.jsonl')]:
        (inp/name).write_text(''.join(json.dumps(r,ensure_ascii=False,default=str)+'\n' for r in records[role]))
    dump(ev/'source_extraction.json',{'stats':stats,'headers':headers,'date_headers':dates})
    dump(inp/'run_config.json',{'study':cfg['study'],'scope':cfg['scope']})
    def csvout(name,rows):
        with (inp/name).open('w',newline='') as f: csv.writer(f).writerows(rows)
    csvout('plan.csv',[[r['record_id'],r['collection_scope'],r['work_order'],r['model'],r['suffix'],r['wo_qty'],r['remain_qty'],r['snapshot_result_qty'],r['period_qty'],r['source']['sha256'],r['source']['locator']] for r in records['PLAN']])
    csvout('report.csv',[[r['record_id'],r['collection_scope'],r['work_order'],r['model_suffix'],r['org'],r['pst'],r['plan_result'],r['result_quantity'],r['source']['sha256'],r['source']['locator']] for r in records['REPORT']])
    csvout('daily.csv',[[r['record_id'],d['cell'],d['quantity']] for r in records['PLAN'] for d in r['daily_quantities']])
    graph,trace=mapping.build(inp)
    graph.serialize(inp/'asserted.ttl',format='turtle')
    mapping.schema().serialize(inp/'schema.ttl',format='turtle')
    dump(ev/'mapping_trace.json',trace)
    from rdflib import Graph
    from rdflib.compare import isomorphic
    if not isomorphic(Graph().parse(inp/'schema.ttl'),Graph().parse(REPO/'ontology/schema.ttl')):
        raise ValueError('Generated TBox differs from the retained research TBox')
    design=json.loads((REPO/f"experiments/{cfg['study']}/design.json").read_text())
    dump(inp/'query_names.json',design['query_names'])
    sql=json.loads((REPO/'queries/sql/selects.json').read_text())
    dump(inp/'sql_queries.json',{n:sql[n] for n in design['query_names']})
    shutil.copyfile(REPO/'queries/sparql/explicit_path.rq',inp/'path_query.rq')
    print('Private inputs prepared; no engine or oracle has run. Keep the work area private.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binding',type=Path,required=True);p.add_argument('--work',type=Path,required=True)
    a=p.parse_args();main(a.binding.resolve(),a.work.resolve())
