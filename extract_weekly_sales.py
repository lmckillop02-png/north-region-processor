#!/usr/bin/env python3
"""Week 50 proof-of-concept: extract regional store sales from the Store Daily Sales PDF.
Requires poppler's pdftotext. Test-only: it does not publish to Cloudflare.
"""
import argparse, json, re, subprocess
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

ROW_RE = re.compile(r'^\s*(\d{1,3})\s+(.+?)\s{2,}(.+)$')
NUM_RE = re.compile(r'-?\d[\d,]*(?:\.\d+)?%?')

def num(token):
    token = token.replace(',', '')
    return float(token[:-1]) if token.endswith('%') else int(token)

def extract(pdf_path):
    text = subprocess.run(['pdftotext', '-layout', str(pdf_path), '-'], check=True, capture_output=True, text=True).stdout
    lines = text.splitlines()
    # The regional store list ends before the first regional grand-total block.
    stop = next((i for i, line in enumerate(lines) if 'G. Total TY' in line), None)
    if stop is None:
        raise ValueError('Could not find regional G. Total TY control row')
    stores = []
    for line in lines[:stop]:
        m = ROW_RE.match(line)
        if not m:
            continue
        store_id, store_name, tail = m.groups()
        tokens = NUM_RE.findall(tail)
        if len(tokens) != 30:
            continue
        v = [num(x) for x in tokens]
        stores.append({
            'store': int(store_id), 'storeName': store_name.strip(),
            'sales': {
                'wtd': {'ty': int(v[21]), 'ly': int(v[22]), 'changePct': v[23]},
                'mtd': {'ty': int(v[24]), 'ly': int(v[25]), 'changePct': v[26]},
                'ytd': {'ty': int(v[27]), 'ly': int(v[28]), 'changePct': v[29]},
            },
            # Store 95 appears after the LFL subtotal due to PDF page flow; its
            # value, with 165 and 166, reconciles to the Not LFL subtotal.
            'likeForLikeStatus': 'Not LFL' if int(store_id) in {95, 165, 166} else 'LFL'
        })
    if len(stores) != 63 or len({x['store'] for x in stores}) != 63:
        raise ValueError(f'Expected 63 unique regional stores; found {len(stores)}')
    # Extract report-level control totals from the first regional G. Total block.
    controls = {}
    for period, pos in [('wtd', 21), ('mtd', 24), ('ytd', 27)]:
        pass
    control_lines = lines[stop:stop+3]
    parsed = {}
    for label, key in [('G. Total TY', 'ty'), ('G. Total LY', 'ly')]:
        line = next((x for x in control_lines if label in x), None)
        if not line:
            raise ValueError(f'Missing {label} control row')
        values = [num(x) for x in NUM_RE.findall(line.split(label,1)[1])]
        if len(values) < 10:
            raise ValueError(f'Could not parse {label} control row: {values}')
        parsed[key] = {'wtd': int(values[7]), 'mtd': int(values[8]), 'ytd': int(values[9])}
    for p in ('wtd','mtd','ytd'):
        controls[p] = {'ty': parsed['ty'][p], 'ly': parsed['ly'][p]}
    reconciliation = {}
    for p in controls:
        reconciliation[p] = {}
        for k in ('ty','ly'):
            store_sum = sum(s['sales'][p][k] for s in stores)
            reconciliation[p][k] = {
                'storeSum': store_sum,
                'reportTotal': controls[p][k],
                'variance': store_sum - controls[p][k]
            }
    return {
        'schemaVersion': 1,
        'status': 'TEST_ONLY_NOT_PUBLISHED',
        'report': 'Store Daily Sales - Full region North',
        'week': '2026-W50',
        'periodEnding': '2026-12-13',
        'currency': 'GBP',
        'storeCount': len(stores),
        'stores': stores,
        'regionalControls': controls,
        'reconciliation': reconciliation
    }

def write_xlsx(data, path):
    wb = Workbook()
    ws = wb.active; ws.title = 'Store Sales'
    headers = ['Store','Store Name','WTD TY (£)','WTD LY (£)','WTD Change %','MTD TY (£)','MTD LY (£)','MTD Change %','YTD TY (£)','YTD LY (£)','YTD Change %','LFL Status']
    ws.append(headers)
    for s in data['stores']:
        ws.append([s['store'],s['storeName'],s['sales']['wtd']['ty'],s['sales']['wtd']['ly'],s['sales']['wtd']['changePct']/100,
                   s['sales']['mtd']['ty'],s['sales']['mtd']['ly'],s['sales']['mtd']['changePct']/100,
                   s['sales']['ytd']['ty'],s['sales']['ytd']['ly'],s['sales']['ytd']['changePct']/100,s['likeForLikeStatus']])
    ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    for c in ws[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='17365D')
    for row in ws.iter_rows(min_row=2):
        for idx in (5,8,11): row[idx-1].number_format='0.0%'
        for idx in (3,4,6,7,9,10): row[idx-1].number_format='£#,##0;[Red]-£#,##0'
    widths=[10,24,15,15,14,15,15,14,17,17,14,28]
    for i,w in enumerate(widths,1): ws.column_dimensions[get_column_letter(i)].width=w
    rec=wb.create_sheet('Reconciliation')
    rec.append(['Period','Measure','Sum of 63 stores (£)','Report control (£)','Variance (£)'])
    for p in ('wtd','mtd','ytd'):
        for k in ('ty','ly'):
            x=data['reconciliation'][p][k]
            rec.append([p.upper(),k.upper(),x['storeSum'],x['reportTotal'],x['variance']])
    rec.append([]); rec.append(['Validation','Result']); rec.append(['Unique stores',data['storeCount']]); rec.append(['Publish status',data['status']]); rec.append(['LFL classification','60 LFL / 3 Not LFL; inferred from report grouping and subtotal reconciliation'])
    for c in rec[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='17365D')
    for col,w in {'A':20,'B':18,'C':25,'D':22,'E':16}.items(): rec.column_dimensions[col].width=w
    for row in rec.iter_rows(min_row=2,max_col=5):
        for cell in row[2:5]: cell.number_format='£#,##0;[Red]-£#,##0'
    wb.save(path)

if __name__ == '__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('pdf'); ap.add_argument('--outdir',default='.'); args=ap.parse_args()
    out=Path(args.outdir); out.mkdir(parents=True,exist_ok=True)
    data=extract(args.pdf)
    (out/'week50_sales_test.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    write_xlsx(data,out/'week50_sales_test.xlsx')
    print(json.dumps({'stores':data['storeCount'],'reconciliation':data['reconciliation'],'json':str(out/'week50_sales_test.json'),'xlsx':str(out/'week50_sales_test.xlsx')},indent=2))
