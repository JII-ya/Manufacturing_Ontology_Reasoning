"""Independent workbook-cell crosscheck. No RDF/OWL/SQL or mapping imports.

Uses openpyxl scalar values, nested row comparison and Decimal arithmetic.
Does not read prior gold, mapped JSON, RDF graphs, or engine outputs.
The reviewer/author is shared: this is computational independence, not blind adjudication.
"""
from pathlib import Path
from decimal import Decimal
import collections, hashlib, json, os, sys

import openpyxl

def main(out):
    cfg=json.loads(Path(os.environ['MFG_BINDING']).read_text()); meta=cfg['sources']; cols=cfg['columns']
    def ix(role, field):
        return openpyxl.utils.column_index_from_string(cols[role][field])-1
    def code(role, field):
        return openpyxl.utils.column_index_from_string(next(c for c,n in cols[role]['code_fields'].items() if n==field))-1
    def qty(field):
        return openpyxl.utils.column_index_from_string(next(c for c,n in cols['PLAN']['quantities'].items() if n==field))-1
    def read(fid, sheet):
        p = Path(meta[fid]['source_path'])
        assert hashlib.sha256(p.read_bytes()).hexdigest() == meta[fid]['sha256']
        book = openpyxl.load_workbook(p, read_only=True, data_only=False)
        rows = list(book[sheet].iter_rows(values_only=True)); book.close()
        return rows
    p=read('PLAN',meta['PLAN']['sheet']); r=read('REPORT',meta['REPORT']['sheet'])
    def clean(x): return '' if x is None else str(x).strip()
    plans = [(meta['PLAN']['file_id']+':r'+str(i), row) for i, row in enumerate(p[1:], 2) if clean(row[ix('PLAN','work_order')])]
    reports = [(meta['REPORT']['file_id']+':r'+str(i), row) for i, row in enumerate(r[1:], 2) if clean(row[ix('REPORT','work_order')])]
    pairs = []
    # Exhaustive pair comparison: no shared key hash/index implementation.
    for pid, a in plans:
        for rid, b in reports:
            if clean(a[code('PLAN','model')]) and clean(a[code('PLAN','suffix')]) and clean(a[ix('PLAN','work_order')]) == clean(b[ix('REPORT','work_order')]) and clean(a[code('PLAN','model')])+'.'+clean(a[code('PLAN','suffix')]) == clean(b[code('REPORT','model_suffix')]):
                pairs.append([pid, rid])
    mp = {x[0] for x in pairs}; mr = {x[1] for x in pairs}
    def number(x):
        assert type(x) in (int, float), 'Unresolved numeric cell cannot become a value'
        return Decimal(str(x))
    wo_diff, period_diff, diagnostics = [], [], []
    for pid, a in plans:
        d1 = number(a[qty('wo_qty')])-number(a[qty('remain_qty')])-number(a[qty('snapshot_result_qty')])
        d2 = number(a[qty('period_qty')])-sum((number(a[openpyxl.utils.column_index_from_string(c)-1]) for c in cols['PLAN']['daily'] if a[openpyxl.utils.column_index_from_string(c)-1] is not None), Decimal(0))
        if d1: wo_diff.append([pid])
        if d2: period_diff.append([pid])
        diagnostics.append({'id': pid, 'wo_difference': str(d1), 'displayed_period_difference': str(d2)})
    expected = {'all_records': [[x[0]] for x in plans+reports], 'plan_records': [[x[0]] for x in plans],
        'result_records': [[x[0]] for x in reports], 'candidate_pairs': pairs,
        'unmatched_plan': [[x[0]] for x in plans if x[0] not in mp],
        'unmatched_result': [[x[0]] for x in reports if x[0] not in mr],
        'wo_arithmetic_difference': wo_diff, 'period_arithmetic_difference': period_diff}
    expected = {k: sorted(v) for k, v in expected.items()}
    # Deterministic actual positive/negative witnesses, not new synthetic records.
    witnesses = {'positive_pairs': pairs[:5], 'unmatched_plan': expected['unmatched_plan'][:5],
        'unmatched_report': expected['unmatched_result'][:5], 'plan_source_headers': [p[0][openpyxl.utils.column_index_from_string(c)-1] for c in cols['PLAN']['selected_columns']],
        'report_source_headers': [r[0][openpyxl.utils.column_index_from_string(c)-1] for c in cols['REPORT']['selected_columns']], 'plan_org_column_present': any(clean(x).casefold() in {'org', 'organization'} for x in p[0]),
        'report_labels': dict(collections.Counter(clean(a[code('REPORT','plan_result')]) for _, a in reports)),
        'plan_unique_work_orders': len({clean(a[ix('PLAN','work_order')]) for _,a in plans}),
        'report_unique_work_orders': len({clean(a[ix('REPORT','work_order')]) for _,a in reports}),
        'matched_distinct_plan_records': len(mp), 'matched_distinct_report_records': len(mr)}
    assert not witnesses['plan_org_column_present']
    out.mkdir(parents=True, exist_ok=False)
    (out / 'expected.json').write_text(json.dumps(expected, indent=2)+'\n')
    (out / 'source_witnesses.json').write_text(json.dumps(witnesses, ensure_ascii=False, indent=2, default=str)+'\n')
    (out / 'arithmetic.json').write_text(json.dumps(diagnostics, indent=2)+'\n')
    print(json.dumps({k:len(v) for k,v in expected.items()}))

if __name__ == '__main__': main(Path(sys.argv[1]))
