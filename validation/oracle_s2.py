"""Direct target workbook verification; no RDF, SQL, mapper or old answers."""
from pathlib import Path
import hashlib,json,os,sys,time
import openpyxl
def main(out):
 t=time.perf_counter();cfg=json.loads(Path(os.environ['MFG_BINDING']).read_text());data={}; cols=cfg['columns']
 def ix(role,field):return openpyxl.utils.column_index_from_string(cols[role][field])-1
 def code(role,field):return openpyxl.utils.column_index_from_string(next(c for c,n in cols[role]['code_fields'].items() if n==field))-1
 for slot,b in cfg['sources'].items():
  meta=cfg['sources'][slot];p=Path(meta['source_path']);assert hashlib.sha256(p.read_bytes()).hexdigest()==meta['sha256']
  w=openpyxl.load_workbook(p,read_only=True,data_only=False);s=w[b['sheet']]
  rows=list(s.iter_rows(values_only=True));w.close();data[slot]=rows
 def clean(x):return '' if x is None else str(x).strip()
 plans=[(cfg['sources']['PLAN']['file_id']+':r'+str(i),a) for i,a in enumerate(data['PLAN'][1:],2) if clean(a[ix('PLAN','work_order')])]
 reports=[(cfg['sources']['REPORT']['file_id']+':r'+str(i),a) for i,a in enumerate(data['REPORT'][1:],2) if clean(a[ix('REPORT','work_order')])]
 pairs=[]
 for pid,a in plans:
  for rid,b in reports:
   if clean(a[code('PLAN','model')]) and clean(a[code('PLAN','suffix')]) and clean(a[ix('PLAN','work_order')])==clean(b[ix('REPORT','work_order')]) and clean(a[code('PLAN','model')])+'.'+clean(a[code('PLAN','suffix')])==clean(b[code('REPORT','model_suffix')]):pairs.append([pid,rid])
 mp={p for p,r in pairs};mr={r for p,r in pairs}
 expected={'all_records':[[x[0]] for x in plans+reports],'plan_records':[[x[0]] for x in plans],
 'result_records':[[x[0]] for x in reports],'candidate_pairs':pairs,'unmatched_plan':[[x[0]] for x in plans if x[0] not in mp],
 'unmatched_result':[[x[0]] for x in reports if x[0] not in mr]}
 out.mkdir(exist_ok=False)
 (out/'expected.json').write_text(json.dumps({q:sorted(v) for q,v in expected.items()},indent=2)+'\n')
 (out/'verification.json').write_text(json.dumps({'source':'Direct workbook cells; exhaustive pair comparison','scope':cfg['scope'],'oracle_wall_seconds':time.perf_counter()-t,'row_count':{'plan':len(plans),'report':len(reports)},'prior_count_used':False,'same_researcher_not_blind':True},indent=2)+'\n')
 print(json.dumps({q:len(v) for q,v in expected.items()}))
if __name__=='__main__':main(Path(sys.argv[1]))
