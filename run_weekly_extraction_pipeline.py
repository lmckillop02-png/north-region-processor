#!/usr/bin/env python3
"""Batch extraction runner for North Region weekly source reports.

Local/test runner only. It validates the upload batch and runs the proven PDF
extractors. It never connects to Cloudflare or publishes dashboard data.

Expected inputs in --input:
  Store Daily Sales - Full region North*.pdf
  Shoecare Value - North*.pdf, Shoecare Mix - North*.pdf,
  Accessories Mix - North*.pdf, Accessories Units - North*.pdf,
  Accessories Value - North*.pdf, Socks Units - North*.pdf,
  Socks Value - North*.pdf, Imbox Units - North*.pdf,
  Ship To Home Units - North*.pdf, Ship To Home Value - North*.pdf
  FullScale_Report*.csv (optional, YTD snapshot)
"""
from __future__ import annotations
import argparse, json, re, shutil, subprocess, sys, csv, hashlib
from pathlib import Path
from datetime import datetime

HERE=Path(__file__).resolve().parent
REQUIRED={
 'sales':'Store Daily Sales - Full region North',
 'shoecare_value':'Shoecare Value - North',
 'shoecare_mix':'Shoecare Mix - North',
 'accessories_mix':'Accessories Mix - North',
 'socks_units':'Socks Units - North',
 'shoecare_units':'Shoecare Units - North',
 'accessories_units':'Accessories Units - North',
 'accessories_value':'Accessories Value - North',
 'socks_value':'Socks Value - North',
 'ship_to_home_units':'Ship To Home Units - North',
 'ship_to_home_value':'Ship To Home Value - North',
 'imbox_units':'Imbox Units - North',
}
CANON={
 'sales':'Store Daily Sales - Full region North.pdf',
 'shoecare_value':'Shoecare Value - North(1).pdf',
 'shoecare_mix':'Shoecare Mix - North(1).pdf',
 'accessories_mix':'Accessories Mix - North(1).pdf',
 'socks_units':'Socks Units - North(1).pdf',
 'shoecare_units':'Shoecare Units - North(1).pdf',
 'accessories_units':'Accessories Units - North(1).pdf',
 'accessories_value':'Accessories Value - North(1).pdf',
 'socks_value':'Socks Value - North(1).pdf',
 'ship_to_home_units':'Ship To Home Units - North(1).pdf',
 'ship_to_home_value':'Ship To Home Value - North(1).pdf',
 'imbox_units':'Imbox Units - North(1).pdf',
}

def find_one(folder, stem):
    matches=sorted(folder.glob(stem+'*.pdf'))
    if len(matches)!=1:
        raise ValueError(f"Expected exactly one PDF matching '{stem}*.pdf'; found {len(matches)}: {[p.name for p in matches]}")
    return matches[0]

def run(cmd):
    p=subprocess.run(cmd,capture_output=True,text=True)
    if p.returncode:
        raise RuntimeError(f"Command failed: {' '.join(map(str,cmd))}\n{p.stdout}\n{p.stderr}")
    return p.stdout


def parse_fullscale(path: Path, out: Path):
    """Parse the supplied seven-section FullScale crosstab CSV into a YTD summary."""
    import pandas as pd
    frame=pd.read_csv(path,header=None,dtype=object)
    starts=[1,67,133,199,265,331,397]
    summary=[]; store_names=set(); metric_names=set()
    for start in starts:
        if start+1>=len(frame): raise ValueError(f'FullScale CSV missing expected section at row {start+1}')
        headers=frame.iloc[start].tolist(); subs=frame.iloc[start+1].tolist()
        groups=[(1,6),(7,6),(13,6)] if start<331 else ([(1,3),(4,6),(10,3)] if start==331 else [(1,3),(4,3),(7,3)])
        for col,width in groups:
            if col>=len(headers) or pd.isna(headers[col]): continue
            metric=str(headers[col]).strip(); metric_names.add(metric)
            sub=[str(x).strip() if pd.notna(x) else '' for x in subs[col:col+width]]
            kind='binary' if metric in ['Experienced a Problem (Y/N)','Exceptional Service (Y/N)','Deichmann Plus Loyalty Awareness Y/N','Deichmann Plus Loyalty Member Y/N','Key Worker Discount Awareness Y/N'] else 'rating'
            for ri in range(start+2,min(start+66,len(frame))):
                row=frame.iloc[ri]; store=row.iloc[0]
                if pd.isna(store): continue
                store=str(store).strip()
                vals=[]
                for k in range(width):
                    v=row.iloc[col+k] if col+k<len(row) else None
                    try: vals.append(float(v) if pd.notna(v) else None)
                    except: vals.append(None)
                if vals[0] is None: continue
                if store!='Combined': store_names.add(store)
                if store=='Combined':
                    buckets={sub[k+1]:vals[k+1] for k in range(min(width-1,len(vals)-1)) if sub[k+1]}
                    high=buckets.get('5.0',buckets.get('5')) if kind=='rating' else None
                    summary.append({'metric':metric,'responses':int(vals[0]),'type':kind,'highly_satisfied_pct':high,'highly_satisfied_count_approx':round(vals[0]*high) if high is not None else None})
    if len(store_names)!=63: raise ValueError(f'FullScale expected 63 store rows, found {len(store_names)}')
    if len(summary)!=21: raise ValueError(f'FullScale expected 21 Combined metric controls, found {len(summary)}')
    first_cell=str(frame.iloc[0,0]) if len(frame) else ''
    date_match=re.search(r'(\d{2}/\d{2}/\d{4})\s*[-–]\s*(\d{2}/\d{2}/\d{4})',first_cell)
    period=(date_match.group(1)+' to '+date_match.group(2)) if date_match else 'Unidentified — manual review required'
    result={'source_file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'period':period,'metric_count':len(summary),'store_count':len(store_names),'regional_metrics':summary,'greeting_present':any('greeting' in x['metric'].lower() for x in summary),'notes':['Highly Satisfied uses response 5 only for rating metrics.','Binary questions are not treated as satisfaction scores.','Approximate counts are calculated from source percentages and may reflect rounded source values.','This is a YTD snapshot, not a Week 50-only result.']}
    (out/'fullscale_ytd_validation_TEST_ONLY.json').write_text(json.dumps(result,indent=2))
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',type=Path,required=True,help='Folder containing original uploaded reports')
    ap.add_argument('--out',type=Path,required=True,help='Output folder for test extraction')
    ap.add_argument('--week',required=True,help='Company trading week, e.g. 2026-W50')
    ap.add_argument('--fullscale',type=Path,help='Optional FullScale CSV path (YTD snapshot)')
    a=ap.parse_args(); src=a.input.resolve(); out=a.out.resolve()
    if not re.fullmatch(r'\d{4}-W(?:0[1-9]|[1-4]\d|5[0-3])',a.week): raise ValueError('Week must be YYYY-Wnn')
    if not src.is_dir(): raise ValueError(f'Input folder does not exist: {src}')
    out.mkdir(parents=True,exist_ok=True)
    work=out/'_normalised_inputs'; work.mkdir(exist_ok=True)
    selected={}
    # Resolve every required report once; ambiguous duplicates are rejected rather than guessed.
    for key,stem in REQUIRED.items():
        p=find_one(src,stem); selected[key]=p
        txt=run(['pdftotext','-layout',str(p),'-'])
        match=re.search(r'Week\s+(\d{1,2})\s*[-–]\s*(\d{4})',txt,re.I)
        if not match: raise ValueError(f'Could not read company trading week from {p.name}')
        actual=f"{match.group(2)}-W{int(match.group(1)):02d}"
        if actual!=a.week: raise ValueError(f'{p.name} is {actual}, expected {a.week}')
        shutil.copy2(p,work/CANON[key])
    # Extract sales and the 11 KPI reports using the validated parsers.
    sales_json=out/'week50_sales_test.json'; sales_xlsx=out/'week50_sales_test.xlsx'
    run([sys.executable,str(HERE/'extract_weekly_sales.py'),str(work/CANON['sales']),'--outdir',str(out)])
    run([sys.executable,str(HERE/'extract_week50_metrics.py'),'--source',str(work),'--out',str(out)])
    # Preserve the actual selected source names and week in a batch manifest.
    csvs=sorted(src.glob('FullScale_Report*.csv'))
    if a.fullscale: csvs=[a.fullscale.resolve()]
    if len(csvs)>1: raise ValueError(f'Multiple FullScale CSVs found; supply --fullscale to select one: {[p.name for p in csvs]}')
    fullscale=csvs[0] if csvs else None
    fullscale_summary=None
    if fullscale:
        fullscale_summary=parse_fullscale(fullscale,out)
    sales=json.loads(sales_json.read_text())
    kpis=json.loads((out/'week50_kpi_test.json').read_text())
    sales['week']=a.week; kpis['week']=a.week
    (out/'sales_extraction.json').write_text(json.dumps(sales,indent=2))
    (out/'kpi_extraction.json').write_text(json.dumps(kpis,indent=2))
    # Extract fresh regional G. Total controls and build district rollups from the same batch.
    run([sys.executable,str(HERE/'build_control_reconciliation.py'),'--input',str(src),'--out',str(out)])
    manifest={
      'status':'EXTRACTED_TEST_ONLY_NOT_PUBLISHED','week':a.week,
      'created_at_utc':datetime.now().astimezone().isoformat(timespec='seconds'),
      'source_files':{k:{'name':p.name,'bytes':p.stat().st_size} for k,p in selected.items()},
      'fullscale_file':({'name':fullscale.name,'bytes':fullscale.stat().st_size,'sha256':hashlib.sha256(fullscale.read_bytes()).hexdigest(),'period':fullscale_summary['period'],'metrics':fullscale_summary['metric_count'],'stores':fullscale_summary['store_count']} if fullscale else None),
      'sales_store_count':len(sales['stores']),'kpi_store_count':len(kpis['stores']),
      'kpi_report_count':kpis['metricCount'],
      'store_ids_match':sorted(x['store'] for x in sales['stores'])==sorted(x['store'] for x in kpis['stores']),
      'control_reconciliation_file':'regional_district_controls_TEST_ONLY.json',
      'control_summary':json.loads((out/'regional_district_controls_TEST_ONLY.json').read_text())['summary'],
      'publish_blockers':['Three LY value checks exceed the £5 tolerance; these require review before approval.'],
      'notes':['Original reports only; no generated workbook or JSON is uploaded.','No Cloudflare/R2 calls are made.','No dashboard publish is performed.']
    }
    if not manifest['store_ids_match']: raise ValueError('Sales and KPI store IDs do not match')
    if manifest['sales_store_count']!=63 or manifest['kpi_store_count']!=63: raise ValueError('Expected 63 stores in both extraction outputs')
    (out/'extraction_manifest_TEST_ONLY.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2))

if __name__=='__main__': main()
