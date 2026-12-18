"""Thin distribution launcher for retained S1/S2 workers. NOT run for this release.

Fail closed: Linux x86-64 + Landlock ABI >= 6. No unisolated fallback.
Source workbooks, binding and evaluator are never worker inputs.
"""
from pathlib import Path
import argparse, hashlib, json, os, re, shutil, sys
REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'src'))
from isolation import launch

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save_result(out,cp):
    (out/'stdout.log').write_text(cp.stdout);(out/'stderr.log').write_text(cp.stderr)
    (out/'exit.json').write_text(json.dumps({'returncode':cp.returncode})+'\n')
    if cp.returncode: raise RuntimeError('Isolated command failed; logs retained. No unsandboxed fallback.')

def main(action,study,work,binding,run_name):
    os.umask(0o077)
    if not re.fullmatch(r'[A-Za-z0-9_-]+',run_name): raise ValueError('Simple run name required')
    cfg=json.loads((work/'inputs/run_config.json').read_text())
    if cfg['study']!=study: raise ValueError('Study and prepared work area differ')
    # Protect against literal interpolation in the retained S2 SQL validator.
    if not re.fullmatch(r'[A-Za-z0-9_.:-]+',cfg['scope']): raise ValueError('Invalid local scope token')
    runtime=Path(sys.prefix)
    if runtime==Path(sys.base_prefix): raise ValueError('Use a dedicated virtual environment')
    if action=='oracle':
        if binding is None: raise ValueError('--binding required for original-workbook oracle')
        data=json.loads(binding.read_text())
        if data['study']!=study or data['scope']!=cfg['scope']: raise ValueError('Binding mismatch')
        out=work/'evaluator';out.mkdir(exist_ok=False)
        script=REPO/f'validation/oracle_{study.lower()}.py'
        ro=[runtime,script,binding]+[Path(s['source_path']) for s in data['sources'].values()]
        if Path('/etc/mime.types').exists():ro.append(Path('/etc/mime.types'))
        cp=launch([sys.executable,'-B',script,out/'answers'],read_only=ro,read_write=[out],
                  forbidden=[work/'inputs',work/'runs',REPO/'src/mapping.py',REPO/'src/source_reader.py'],
                  env={'MFG_BINDING':str(binding)},timeout=600)
        save_result(out,cp);return
    if not (work/'evaluator/answers/expected.json').is_file():
        raise FileNotFoundError('Generate independent expected IDs before running workers')
    code_files=[p for folder in ['src','experiments','validation','queries','ontology'] for p in (REPO/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    inputs=list((work/'inputs').glob('*'))
    snap={'repository':{str(p.relative_to(REPO)):sha(p) for p in code_files},
          'inputs':{str(p.relative_to(work)):sha(p) for p in inputs if p.is_file()},
          'expected_sha256':sha(work/'evaluator/answers/expected.json')}
    freeze=work/'freeze.json'
    if freeze.exists():
        if json.loads(freeze.read_text())!=snap: raise ValueError('Frozen code/input/answer changed')
    else:freeze.write_text(json.dumps(snap,indent=2)+'\n')
    out=work/'runs'/run_name;out.mkdir(parents=True,exist_ok=False)
    worker=REPO/f'experiments/{study}/worker.py'
    modes=json.loads((REPO/f'experiments/{study}/design.json').read_text())['methods']
    port=int(os.environ.get('PGPORT','5432'));schema=os.environ.get('MFG_PGSCHEMA','')
    if not re.fullmatch(r'[a-z][a-z0-9_]*',schema): raise ValueError('Set MFG_PGSCHEMA to the loaded schema')
    user=os.environ.get('PGUSER','');db=os.environ.get('PGDATABASE','')
    if not user or not db:raise ValueError('Set PGUSER (SELECT-only reader) and PGDATABASE')
    psql=shutil.which('psql')
    if not psql:raise FileNotFoundError('psql required')
    for mode in modes:
        d=out/mode;d.mkdir()
        ro=[runtime,worker,REPO/'queries/sparql/cq',REPO/'validation/shapes.ttl',
            work/'inputs/query_names.json',work/'inputs/sql_queries.json',work/'inputs/path_query.rq']
        sql_mode=mode in ['B0','SQL']
        if sql_mode:ro.append(Path(psql))
        else:ro.append(work/'inputs/asserted.ttl')
        env={'MFG_WORKDIR':str(work),'MFG_PSQL':psql,'MFG_PGPORT':str(port),'MFG_PGUSER':user,
             'MFG_PGDATABASE':db,'MFG_PGSCHEMA':schema,'MFG_SCOPE':cfg['scope'],
             'PGSSLMODE':'disable','PGGSSENCMODE':'disable'}
        # Optional standard password file: allow only this explicit local file.
        if sql_mode and os.environ.get('PGPASSFILE'):
            pf=Path(os.environ['PGPASSFILE']).resolve();ro.append(pf);env['PGPASSFILE']=str(pf)
        cp=launch([sys.executable,'-B',worker,mode,d],read_only=ro,read_write=[d],
                  forbidden=[work/'evaluator'],tcp_port=port if sql_mode else None,env=env,timeout=600)
        save_result(d,cp)
    if study=='S1':
        d=out/'PATH';d.mkdir();script=REPO/'experiments/S1/path_control.py'
        cp=launch([sys.executable,'-B',script,d],read_only=[runtime,script,work/'inputs/asserted.ttl'],
                  read_write=[d],forbidden=[work/'evaluator'],env={'MFG_WORKDIR':str(work)},timeout=600)
        save_result(d,cp)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['oracle','methods']);p.add_argument('--study',choices=['S1','S2'],required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--binding',type=Path)
    p.add_argument('--run-name',default='run_001');a=p.parse_args()
    main(a.action,a.study,a.work.resolve(),a.binding.resolve() if a.binding else None,a.run_name)
