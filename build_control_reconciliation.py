#!/usr/bin/env python3
"""Extract printed regional controls and build district rollups for test-only weekly data."""
import argparse, json, re, subprocess
from pathlib import Path

REPORTS={
 'sales':'Store Daily Sales - Full region North',
 'shoecare_value':'Shoecare Value - North','shoecare_mix':'Shoecare Mix - North',
 'accessories_mix':'Accessories Mix - North','socks_units':'Socks Units - North',
 'shoecare_units':'Shoecare Units - North','accessories_units':'Accessories Units - North',
 'accessories_value':'Accessories Value - North','socks_value':'Socks Value - North',
 'ship_to_home_units':'Ship To Home Units - North','ship_to_home_value':'Ship To Home Value - North',
 'imbox_units':'Imbox Units - North'}
PERIODS=['wtd','mtd','ytd']

def pdf_text(p):
 return subprocess.run(['pdftotext','-layout',str(p),'-'],check=True,capture_output=True,text=True).stdout

def nums(s):
 return [float(x.replace(',','')) for x in re.findall(r'(?<![\w.])-?\d[\d,]*(?:\.\d+)?',s)]

def control_from_line(lines,label):
 for line in lines:
  if re.search(r'^\s*G\.\s*Total\s+'+label+r'\b',line,re.I):
   n=nums(line.split(label,1)[1])
   if len(n)>=10: return {'daily':n[:7],'wtd':n[7],'mtd':n[8],'ytd':n[9]}
 raise ValueError(f'Missing G. Total {label} control')

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--input',type=Path,required=True); ap.add_argument('--out',type=Path,required=True); a=ap.parse_args()
 out=a.out; inp=a.input
 sales=json.load(open(out/'sales_extraction.json')); kpis=json.load(open(out/'kpi_extraction.json'))
 controls={}
 for key,stem in REPORTS.items():
  matches=sorted(inp.glob(stem+'*.pdf'))
  if len(matches)!=1: raise ValueError(f'{key}: expected exactly one file, found {[p.name for p in matches]}')
  txt=pdf_text(matches[0]); lines=txt.splitlines()
  ty=control_from_line(lines,'TY'); ly=control_from_line(lines,'LY')
  controls[key]={'source_file':matches[0].name,'wtd':{'ty':ty['wtd'],'ly':ly['wtd']},'mtd':{'ty':ty['mtd'],'ly':ly['mtd']},'ytd':{'ty':ty['ytd'],'ly':ly['ytd']}}
 # district mapping comes from already validated store metadata in KPI extraction
 district_map={}
 for s in kpis['stores']: district_map.setdefault(str(s['district']),[]).append(s['store'])
 districts=[]
 sales_by={s['store']:s for s in sales['stores']}
 kpi_by={s['store']:s for s in kpis['stores']}
 for did,ids in sorted(district_map.items(),key=lambda z:int(z[0])):
  rec={'district':int(did),'storeCount':len(ids),'stores':sorted(ids),'sales':{},'metrics':{}}
  for p in PERIODS:
   rec['sales'][p]={}
   for side in ['ty','ly']:
    rec['sales'][p][side]=sum(sales_by[i]['sales'][p][side] for i in ids)
   rec['sales'][p]['changePct']=round((rec['sales'][p]['ty']/rec['sales'][p]['ly']-1)*100,1) if rec['sales'][p]['ly'] else None
  for metric in kpis['stores'][0]['metrics']:
   unit=kpis['stores'][0]['metrics'][metric]['unit']; rec['metrics'][metric]={'unit':unit}
   for p in PERIODS:
    if unit=='percent':
     # Mix is a ratio: use summed metric value divided by the matching sales denominator.
     value_metric={'shoecare_mix':'shoecare_value','accessories_mix':'accessories_value'}[metric]
     ty=sum(kpi_by[i]['metrics'][value_metric][p]['ty'] for i in ids)
     ly=sum(kpi_by[i]['metrics'][value_metric][p]['ly'] for i in ids)
     sales_ty=sum(sales_by[i]['sales'][p]['ty'] for i in ids); sales_ly=sum(sales_by[i]['sales'][p]['ly'] for i in ids)
     rec['metrics'][metric][p]={'ty':round(ty/sales_ty*100,2) if sales_ty else None,'ly':round(ly/sales_ly*100,2) if sales_ly else None}
    else:
     ty=sum(kpi_by[i]['metrics'][metric][p]['ty'] for i in ids); ly=sum(kpi_by[i]['metrics'][metric][p]['ly'] for i in ids)
     rec['metrics'][metric][p]={'ty':ty,'ly':ly,'changePct':round((ty/ly-1)*100,1) if ly else None}
  districts.append(rec)
 # Compare sums of districts to regional controls; percentage controls compared as reported, additive metrics as store sums.
 checks=[]
 for key,c in controls.items():
  if key.endswith('_mix'): continue
  for p in PERIODS:
   for side in ['ty','ly']:
    if key=='sales': actual=sum(d['sales'][p][side] for d in districts)
    else: actual=sum(d['metrics'][key][p][side] for d in districts)
    expected=c[p][side]; variance=actual-expected
    tolerance=5 if 'value' in key or key=='sales' else 0
    checks.append({'report':key,'period':p,'side':side,'districtSum':actual,'printedRegionalControl':expected,'variance':variance,'tolerance':tolerance,'status':'PASS' if abs(variance)<=tolerance else 'REVIEW'})
 # Sales districts have printed regional controls at top level; validate region and sales controls explicitly.
 sales_checks=[]
 for p in PERIODS:
  for side in ['ty','ly']:
   actual=sum(d['sales'][p][side] for d in districts); expected=controls['sales'][p][side]
   sales_checks.append({'period':p,'side':side,'districtSum':actual,'printedRegionalControl':expected,'variance':actual-expected,'status':'PASS' if abs(actual-expected)<=5 else 'REVIEW'})
 result={'status':'TEST_ONLY_NOT_PUBLISHED','week':sales['week'],'regionalControls':controls,'districts':districts,'reconciliation':checks,'salesDistrictReconciliation':sales_checks,'summary':{'districtCount':len(districts),'storeCount':sum(d['storeCount'] for d in districts),'additiveChecks':len(checks),'reviewCount':sum(x['status']=='REVIEW' for x in checks),'salesDistrictReviewCount':sum(x['status']=='REVIEW' for x in sales_checks)}}
 (out/'regional_district_controls_TEST_ONLY.json').write_text(json.dumps(result,indent=2))
 print(json.dumps(result['summary'],indent=2)); print('Sales district checks:',json.dumps(sales_checks,indent=2)); print('Review checks:',json.dumps([x for x in checks if x['status']=='REVIEW'],indent=2))
if __name__=='__main__': main()
