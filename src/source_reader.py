"""Original fixed-role reader with private workbook/column bindings externalized.
No example manufacturing rows are distributed.
"""
from pathlib import Path
import csv,json,hashlib,re,zipfile,posixpath,datetime
from decimal import Decimal,InvalidOperation
from collections import defaultdict,Counter
import xml.etree.ElementTree as ET
import openpyxl
from openpyxl.utils import get_column_letter
SCOPE = None
SHEETS = {}
PROFILE = {}
PLAN_COLS = []
RESULT_COLS = []

def configure(config):
 global SCOPE,SHEETS,PROFILE,PLAN_COLS,RESULT_COLS
 SCOPE=config['scope'];PROFILE=config['columns']
 SHEETS={role:config['sources'][role]['sheet'] for role in ['PLAN','REPORT']}
 PLAN_COLS=list(PROFILE['PLAN']['selected_columns'])
 RESULT_COLS=list(PROFILE['REPORT']['selected_columns'])

N={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):
 p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():raise RuntimeError('Refuse overwrite '+str(p))
 p.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n')
def raw_xml_cells(path,sheet,allowed_cols):
 """Preserve original XLSX numeric <v> lexical values, before float conversion."""
 with zipfile.ZipFile(path)as z:
  wb=ET.fromstring(z.read('xl/workbook.xml'));rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
  rid=next(s.attrib['{'+N['r']+'}id']for s in wb.findall('m:sheets/m:sheet',N)if s.attrib['name']==sheet)
  target=next(a.attrib['Target']for a in rels if a.attrib['Id']==rid)
  target=target.lstrip('/')if target.startswith('/')else posixpath.normpath('xl/'+target)
  root=ET.fromstring(z.read(target));out={}
  for c in root.findall('.//m:sheetData/m:row/m:c',N):
   coord=c.attrib['r'];col=re.match(r'[A-Z]+',coord)[0]
   if col not in allowed_cols:continue
   vv=c.find('m:v',N);ff=c.find('m:f',N);typ=c.attrib.get('t','n')
   out[coord]={'xml_type':typ,'xml_value':vv.text if vv is not None else None,'formula':ff.text if ff is not None else None,'raw_numeric_lexical':vv.text if vv is not None and typ=='n' else None}
  return out

def clean_code(value):
 raw=''if value is None else str(value)
 cleaned=raw.strip()
 return cleaned,{'raw_value':raw if value is not None else None,'cleaned_value':cleaned,'changed':cleaned!=raw,'operation':'strip leading/trailing whitespace only; case and internal characters preserved'}
def date_info(cell,raw):
 value=cell.value;base={'raw_value':value.isoformat()if isinstance(value,(datetime.datetime,datetime.date))else value,'raw_numeric_lexical':raw.get('raw_numeric_lexical'),'excel_data_type':cell.data_type,'number_format':cell.number_format,'timezone':'UNRESOLVED','business_expansion_of_PST':'UNRESOLVED'}
 if isinstance(value,datetime.datetime):base.update(date=value.date().isoformat(),datetime=value.isoformat(),interpretation='openpyxl Excel date-style/epoch interpretation; time retained, date is projection')
 elif isinstance(value,datetime.date):base.update(date=value.isoformat(),datetime=None,interpretation='Excel date-style/epoch interpretation')
 elif isinstance(value,str)and re.fullmatch(r'\d{4}\.\d{2}\.\d{2}',value.strip()):
  try:base.update(date=datetime.datetime.strptime(value.strip(),'%Y.%m.%d').date().isoformat(),datetime=None,interpretation='explicit lexical format YYYY.MM.DD to ISO calendar date')
  except ValueError:base.update(date=None,datetime=None,interpretation='UNRESOLVED invalid calendar date')
 else:base.update(date=None,datetime=None,interpretation='UNRESOLVED unsupported/empty date representation')
 return base

def numeric(cell,raw):
 value=cell.value;lex=raw.get('raw_numeric_lexical');out={'raw_value':value,'raw_numeric_lexical':lex,'excel_data_type':cell.data_type,'formula':raw.get('formula'),'decimal':None,'status':'UNRESOLVED'}
 if raw.get('formula')is not None:out['reason']='formula cell requires separate calculation; no cached-value substitution';return out
 if value is None:out.update(status='BLANK',reason='blank, not asserted zero');return out
 if type(value)in[int,float] and lex is not None:
  try:d=Decimal(lex)
  except InvalidOperation:out['reason']='invalid numeric lexical';return out
  if not d.is_finite():out['reason']='nonfinite numeric';return out
  out.update(decimal=str(d),status='NUMERIC');return out
 out['reason']='not an explicit numeric cell';return out

def source(fid,meta,row,cols):return {'file_id':meta['file_id'],'sha256':meta['sha256'],'sheet':SHEETS[fid],'row':row,'locator':SHEETS[fid]+'!'+','.join(c+str(row)for c in cols),'path':meta['source_path']}
def extraction(meta):
 records={};stats={};headers={};dateheaders={}
 for fid in ['PLAN','REPORT']:
  w=openpyxl.load_workbook(meta[fid]['source_path'],read_only=True,data_only=False);s=w[SHEETS[fid]];cols=PLAN_COLS if fid=='PLAN'else RESULT_COLS;xml=raw_xml_cells(meta[fid]['source_path'],s.title,cols)
  headers[fid]={c:str(s[c+'1'].value)for c in cols};excluded=[];rows=[];changes=[]
  if fid=='PLAN':dateheaders={c:date_info(s[c+'1'],xml.get(c+'1',{}))for c in PLAN_COLS if c in PROFILE['PLAN']['daily']}
  for cells in s.iter_rows(min_row=2):
   row=cells[0].row
   def cell(c):return cells[openpyxl.utils.column_index_from_string(c)-1]
   wo_col=PROFILE[fid]['work_order'];wo,woinfo=clean_code(cell(wo_col).value)
   if not wo:excluded.append({'row':row,'reason':'work-order cell empty','locator':s.title+'!'+wo_col+str(row)});continue
   rawfields={wo_col:dict(woinfo,cell=wo_col+str(row))}
   rec={'record_id':meta[fid]['file_id']+':r'+str(row),'family_id':'plan-report','collection_scope':SCOPE,'record_kind':'PlanSnapshotRecord'if fid=='PLAN'else'ReportedProductionResultRecord','source':source(fid,meta[fid],row,cols),'work_order':wo,'identity_status':'UNRESOLVED_REAL_WORLD_IDENTITY','raw_fields':rawfields}
   codefields=PROFILE[fid]['code_fields']
   for c,name in codefields.items():
    clean,info=clean_code(cell(c).value);rec[name]=clean;rawfields[c]=dict(info,cell=c+str(row))
    if info['changed']:changes.append({'record_id':rec['record_id'],'cell':c+str(row),'field':name})
   if woinfo['changed']:changes.append({'record_id':rec['record_id'],'cell':wo_col+str(row),'field':'work_order'})
   dc=PROFILE[fid]['date'];di=date_info(cell(dc),xml.get(dc+str(row),{}));rawfields[dc]=dict(di,cell=dc+str(row));rec['pst']=di['date'];rec['pst_datetime']=di['datetime']
   qtymap=PROFILE[fid]['quantities']
   for c,name in qtymap.items():
    n=numeric(cell(c),xml.get(c+str(row),{}));rec[name]=n['decimal'];rawfields[c]=dict(n,cell=c+str(row))
   if fid=='PLAN':
    rec['org']=None;rec['org_status']='UNRESOLVED; no ORG column in this plan source';rec['model_suffix']=rec['model']+'.'+rec['suffix']if rec['model']and rec['suffix']else None;rec['model_suffix_composition']='model + literal dot + suffix; declared source-key representation, not entity equivalence'
    rec['daily_quantities']=[]
    for c,dh in dateheaders.items():
     n=numeric(cell(c),xml.get(c+str(row),{}));rec['daily_quantities'].append({'column':c,'header_cell':c+'1','date':dh['date'],'cell':c+str(row),'quantity':n['decimal'],'raw_numeric_lexical':n['raw_numeric_lexical'],'raw_value':n['raw_value'],'status':n['status'],'formula':n['formula']})
   else:rec['quantity_role']='reported row Quantity, distinct from plan snapshot Result Qty'
   rows.append(rec)
  records[fid]=rows;stats[fid]={'included_records':len(rows),'worksheet_max_row':s.max_row,'excluded_empty_wo_rows':excluded,'code_cleaning_changes':changes,'record_selection':'Every row >=2 with nonempty work-order after whitespace trim; invalid other fields are retained, not excluded'}
  w.close()
 return records,stats,headers,dateheaders

