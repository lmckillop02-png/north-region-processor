#!/usr/bin/env python3
"""Extract Week 50 store KPI reports into a test-only normalized JSON/XLSX pack.
No publishing or Cloudflare calls are made. Requires pdftotext and openpyxl.
"""
import re, subprocess, json, argparse
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ROW = re.compile(r'^\s*(\d{1,3})\s+(.+?)\s{2,}(.+)$')
TOK = re.compile(r'-?\d[\d,]*(?:\.\d+)?%?')
PERIODS = {'wtd':21,'mtd':24,'ytd':27}
DISTRICTS = {
 1001:[1,95,165],
 76:[9,24,26,37,55,56,68,76,96,117,140,143,152,157,161,162],
 70:[15,17,18,21,31,66,70,71,123,125,129,134,135,145,146,154],
 40:[40,42,51,106,121,141],
 159:[43,50,53,159],
 83:[83,92,110,151,166],
 149:[28,61,114,133,149],
 73:[23,73,113,120],
 148:[32,34,142,148],
}
STORE_DISTRICT={sid:district for district,ids in DISTRICTS.items() for sid in ids}
FILES = {
 'shoecare_value': ('Shoecare Value - North(1).pdf','currency'),
 'shoecare_mix': ('Shoecare Mix - North(1).pdf','percent'),
 'accessories_mix': ('Accessories Mix - North(1).pdf','percent'),
 'socks_units': ('Socks Units - North(1).pdf','units'),
 'shoecare_units': ('Shoecare Units - North(1).pdf','units'),
 'accessories_units': ('Accessories Units - North(1).pdf','units'),
 'accessories_value': ('Accessories Value - North(1).pdf','currency'),
 'socks_value': ('Socks Value - North(1).pdf','currency'),
 'ship_to_home_units': ('Ship To Home Units - North(1).pdf','units'),
 'ship_to_home_value': ('Ship To Home Value - North(1).pdf','currency'),
 'imbox_units': ('Imbox Units - North(1).pdf','units'),
}

def parse_token(x):
    if x.endswith('%'): return float(x[:-1])
    return int(x.replace(',',''))

def extract(path, metric, unit):
    txt=subprocess.run(['pdftotext','-layout',str(path),'-'],check=True,capture_output=True,text=True).stdout
    rows={}
    for line in txt.splitlines():
        m=ROW.match(line)
        if not m: continue
        sid,name,tail=m.groups(); tokens=TOK.findall(tail)
        if len(tokens)!=30: continue
        v=[parse_token(x) for x in tokens]
        rows[int(sid)]={'store':int(sid),'storeName':name.strip(),'metric':metric,'unit':unit,
          'wtd':{'ty':v[21],'ly':v[22],'changePct':v[23]},
          'mtd':{'ty':v[24],'ly':v[25],'changePct':v[26]},
          'ytd':{'ty':v[27],'ly':v[28],'changePct':v[29]}}
    if len(rows)!=63: raise ValueError(f'{path.name}: expected 63 stores, got {len(rows)}')
    return rows

def main(src,out):
    metrics={}
    for key,(fn,unit) in FILES.items():
        metrics[key]=extract(src/fn,key,unit)
    ids=set.intersection(*(set(x) for x in metrics.values()))
    if len(ids)!=63: raise ValueError(f'Cross-report store intersection is {len(ids)}')
    if set(ids)!=set(STORE_DISTRICT): raise ValueError('Store-to-district map does not cover exactly the 63 stores')
    stores=[]
    for sid in sorted(ids):
        first=next(iter(metrics.values()))[sid]
        stores.append({'store':sid,'storeName':first['storeName'],'district':STORE_DISTRICT[sid],'metrics':{k:v[sid] for k,v in metrics.items()}})
    data={'schemaVersion':1,'status':'TEST_ONLY_NOT_PUBLISHED','week':'2026-W50','periodEnding':'2026-12-13',
      'sourceFiles':{k:v[0] for k,v in FILES.items()},'storeCount':len(stores),'metricCount':len(metrics),
      'validation':{'uniqueStoresPerReport':{k:len(v) for k,v in metrics.items()},'commonStores':len(ids),'districtCount':len(DISTRICTS),'allStoresMapped':True,'allReportsWeek50':True},'stores':stores}
    out.mkdir(parents=True,exist_ok=True)
    (out/'week50_kpi_test.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    wb=Workbook(); summary=wb.active; summary.title='Validation'
    summary.append(['Validation','Result']); summary.append(['Week','2026-W50']); summary.append(['Stores in each report','63']); summary.append(['Common stores across reports',len(ids)]); summary.append(['Metric reports extracted',len(metrics)]); summary.append(['Publish status',data['status']])
    for c in summary[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='17365D')
    for k,rows in metrics.items():
        ws=wb.create_sheet(k[:31]); ws.append(['Store','Store Name','District','WTD TY','WTD LY','WTD Change %','MTD TY','MTD LY','MTD Change %','YTD TY','YTD LY','YTD Change %'])
        for sid in sorted(rows):
            r=rows[sid]; ws.append([sid,r['storeName'],STORE_DISTRICT[sid],r['wtd']['ty'],r['wtd']['ly'],r['wtd']['changePct']/100,r['mtd']['ty'],r['mtd']['ly'],r['mtd']['changePct']/100,r['ytd']['ty'],r['ytd']['ly'],r['ytd']['changePct']/100])
        ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
        for c in ws[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='17365D')
        for row in ws.iter_rows(min_row=2):
            for i in (5,8,11): row[i-1].number_format='0.0%'
        for i,w in enumerate([10,25,12,14,14,15,14,14,15,14,14,15],1): ws.column_dimensions[get_column_letter(i)].width=w
    wb.save(out/'week50_kpi_test.xlsx')
    print(json.dumps({'json':str(out/'week50_kpi_test.json'),'xlsx':str(out/'week50_kpi_test.xlsx'),'stores':len(ids),'metrics':list(metrics)},indent=2))
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--source',type=Path,default=Path(__file__).parent); ap.add_argument('--out',type=Path,default=Path(__file__).parent); a=ap.parse_args(); main(a.source,a.out)
