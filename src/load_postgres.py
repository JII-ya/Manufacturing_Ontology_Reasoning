"""Load unchanged SQL rules into a NEW schema in an operator-provided local DB.

Distribution wrapper, not run for this release. Does not install/start/stop a DB.
Uses local libpq authentication; credentials are never embedded in this file.
"""
from pathlib import Path
import argparse, json, os, re, shutil, subprocess
REPO=Path(__file__).resolve().parents[1]

def main(work,schema,reader):
    if not re.fullmatch(r'[a-z][a-z0-9_]*',schema) or not re.fullmatch(r'[a-z][a-z0-9_]*',reader):
        raise ValueError('Schema and pre-existing reader role must be simple lowercase identifiers')
    if os.environ.get('PGHOST') != '127.0.0.1':
        raise ValueError('Set PGHOST=127.0.0.1; this wrapper loads only a local DB')
    exe=shutil.which('psql')
    if not exe: raise FileNotFoundError('Install/provide psql before loading')
    if "'" in str(work) or '\n' in str(work): raise ValueError('Unsupported quote/newline in work path')
    inp=work/'inputs'
    for t in ['plan','report','daily']:
        if not (inp/f'{t}.csv').is_file(): raise FileNotFoundError('Run prepare first')
    script=f'BEGIN;\nCREATE SCHEMA {schema};\nSET search_path={schema};\n'
    script+=(REPO/'queries/sql/schema.sql').read_text()
    for t in ['plan','report','daily']:
        script+=f"\n\\copy {t} FROM '{inp/t}.csv' WITH (FORMAT csv)\n"
    script+=f'\nGRANT USAGE ON SCHEMA {schema} TO {reader};\nGRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {reader};\nANALYZE;\nCOMMIT;\n'
    log=work/'database_load';log.mkdir(exist_ok=False)
    (log/'load.sql').write_text(script)
    cp=subprocess.run([exe,'-X','-w','-v','ON_ERROR_STOP=1','-f',str(log/'load.sql')],capture_output=True,text=True)
    (log/'stdout.log').write_text(cp.stdout);(log/'stderr.log').write_text(cp.stderr)
    (log/'exit.json').write_text(json.dumps({'returncode':cp.returncode})+'\n')
    if cp.returncode: raise RuntimeError('Load failed; private logs retained. No retry into an existing schema.')
    print('New local schema loaded. Use the SELECT-only reader for evaluation.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--schema',required=True);p.add_argument('--reader',required=True)
    a=p.parse_args();main(a.work.resolve(),a.schema,a.reader)
