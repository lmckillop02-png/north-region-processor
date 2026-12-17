import json,re
from pathlib import Path
B=Path(__BASE_DIR__); OUT=B/'dashboard_dataset_REVIEW_ONLY.json'
HTML=Path(__DASHBOARD_HTML__)
base=json.loads(re.search(r'const FALLBACK_DATA=(\{.*?\});\s*let DATA',HTML.read_text()).group(1))
sales=json.load(open(B/'sales_extraction.json')); kpis=json.load(open(B/'kpi_extraction.json')); ctl=json.load(open(B/'regional_district_controls_TEST_ONLY.json'))
fs_path=B/'fullscale_ytd_validation_TEST_ONLY.json'
fs=json.load(open(fs_path)) if fs_path.exists() else None
# Update regional sales from fresh report controls.
for p in ('wtd','mtd','ytd'):
 c=ctl['regionalControls']['sales'][p]; base['region'][f'{p}_ty']=int(c['ty']); base['region'][f'{p}_ly']=int(c['ly']); base['region'][f'{p}_growth']=round((c['ty']/c['ly']-1)*100,1)
# Update regional KPI totals directly from each report's printed G. Total control.
for metric,alias in [('shoecare_value','shoecare_value'),('shoecare_units','shoecare_units'),('accessories_value','accessories_value'),('accessories_units','accessories_units'),('socks_value','socks_value'),('socks_units','socks_units'),('imbox_units','imbox_units'),('ship_to_home_value','s2h_value'),('ship_to_home_units','s2h_units')]:
 for p in ('wtd','mtd','ytd'):
  c=ctl['regionalControls'][metric][p]; base['region'][f'{alias}_{p}_ty']=int(c['ty']); base['region'][f'{alias}_{p}_ly']=int(c['ly']); base['region'][f'{alias}_{p}_growth']=round((c['ty']/c['ly']-1)*100,1) if c['ly'] else None
for metric,alias in [('shoecare_mix','shoecare'),('accessories_mix','accessories')]:
 for p in ('wtd','mtd','ytd'):
  c=ctl['regionalControls'][metric][p]; base['region'][f'{alias}_{p}']=round(c['ty'],2)
# Refresh every store-level field from THIS batch before district rollups.
# This is deliberately separate from the HTML fallback: fallback values must never
# survive into a new week's staged dataset merely because a field was not replaced.
storemap={int(x['id']):x for x in base['stores']}
salesmap={int(x['store']):x for x in sales['stores']}
kpimap={int(x['store']):x for x in kpis['stores']}
assert set(storemap)==set(salesmap)==set(kpimap), 'Store IDs differ between dashboard schema and extracted reports'
metric_alias={
 'shoecare_value':'shoecare_value','shoecare_mix':'shoecare','accessories_mix':'accessories',
 'socks_units':'socks_units','shoecare_units':'shoecare_units','accessories_units':'accessories_units',
 'accessories_value':'accessories_value','socks_value':'socks_value',
 'ship_to_home_units':'s2h_units','ship_to_home_value':'s2h_value','imbox_units':'imbox_units'
}
for sid, target in storemap.items():
    sr=salesmap[sid]; kr=kpimap[sid]
    target['name']=sr.get('storeName',target.get('name'))
    target['like_for_like_status']=sr.get('likeForLikeStatus')
    for period in ('wtd','mtd','ytd'):
        b=sr['sales'][period]
        target[f'{period}_ty']=b.get('ty'); target[f'{period}_ly']=b.get('ly'); target[f'{period}_growth']=b.get('changePct')
    for metric, alias in metric_alias.items():
        block=kr['metrics'][metric]
        for period in ('wtd','mtd','ytd'):
            vals=block.get(period) or {}
            if alias in ('shoecare','accessories'):
                target[f'{alias}_{period}']=vals.get('ty')
            else:
                target[f'{alias}_{period}_ty']=vals.get('ty')
                target[f'{alias}_{period}_ly']=vals.get('ly')
                target[f'{alias}_{period}_growth']=vals.get('changePct')
# District values built solely from the refreshed 63 store records; mix is weighted by summed value / summed sales.
dmap={x['district']:x for x in ctl['districts']}
for d in base['districts']:
 src=dmap[int(d['district'])]
 for p in ('wtd','mtd','ytd'):
  d[f'{p}_ty']=src['sales'][p]['ty']; d[f'{p}_ly']=src['sales'][p]['ly']; d[f'{p}_growth']=src['sales'][p]['changePct']
  for metric,alias in [('shoecare_value','shoecare_value'),('shoecare_units','shoecare_units'),('accessories_value','accessories_value'),('accessories_units','accessories_units'),('socks_value','socks_value'),('socks_units','socks_units'),('imbox_units','imbox_units'),('ship_to_home_value','s2h_value'),('ship_to_home_units','s2h_units')]:
   b=src['metrics'][metric][p]; d[f'{alias}_{p}_ty']=b['ty']; d[f'{alias}_{p}_ly']=b['ly']
  d[f'shoecare_{p}']=src['metrics']['shoecare_mix'][p]['ty']; d[f'accessories_{p}']=src['metrics']['accessories_mix'][p]['ty']
# Refresh feedback only when a FullScale YTD file is supplied. Never carry
# forward old survey values into a new week's dataset when the source is absent.
if fs:
 by={x['metric']:x for x in fs['regional_metrics']}
 for key,metric in [('satisfaction','Overall Satisfaction'),('friendliness','Friendliness of Colleagues'),('checkout','Speed of Checkout'),('assistance','Availability of Assistance')]:
  item=by.get(metric)
  base['survey'][key]=round(item['highly_satisfied_pct']*100,4) if item and item.get('highly_satisfied_pct') is not None else None
 base['survey']['count']=by.get('Overall Satisfaction',{}).get('responses')
 base['survey']['period']=fs['period']
 base['survey']['metrics']=[]; base['survey']['all_metrics']=[]
 for item in fs['regional_metrics']:
  metric={'name':item['metric'],'responses':item['responses'],'highly_satisfied_pct':round(item['highly_satisfied_pct']*100,4) if item.get('highly_satisfied_pct') is not None else None,'highly_satisfied_count':item.get('highly_satisfied_count_approx'),'response_type':item['type']}
  base['survey']['all_metrics'].append(metric)
  if item['type']=='rating': base['survey']['metrics'].append(metric)
else:
 for key in ('satisfaction','friendliness','checkout','assistance','count','period'):
  base['survey'][key]=None
 base['survey']['metrics']=[]; base['survey']['all_metrics']=[]
base['week']=sales['week']; base['reporting_date']=sales.get('periodEnding','')
blockers=[{'code':'RECONCILIATION_OVER_TOLERANCE','report':x['report'],'period':x['period'].upper(),'side':x['side'].upper(),'variance':x['variance'],'tolerance':x['tolerance']} for x in ctl['reconciliation'] if x['status']!='PASS']
base['validation']={'status':'TEST_ONLY_NOT_PUBLISHED','week':sales['week'],'store_count':len(base['stores']),'district_count':len(base['districts']),'fresh_regional_controls':True,'fresh_district_rollups':True,'fullscale_period':fs['period'] if fs else None,'fullscale_present':bool(fs),'blockers':blockers,'warnings':['District KPI values are calculated from store records; no district KPI totals are printed in these KPI PDFs.','Mix is weighted from summed metric value divided by summed sales.','FullScale is a YTD snapshot, not a Week 50-only result.' if fs else 'No FullScale file supplied; survey fields are blank rather than carried forward from an earlier week.']}
base['data_notes']=['TEST ONLY — not published.','Regional control totals freshly extracted from each source PDF G. Total TY/LY rows.','District sales and KPI rollups freshly calculated from the 63 store records and validated district mapping.','No store values have been adjusted to force reconciliation.',('FullScale is a YTD snapshot through 13 December 2026; Greeting is not present in the supplied file.' if fs else 'No FullScale CSV supplied in this batch; survey metrics are intentionally blank.')]
assert len(base['stores'])==63 and len(base['districts'])==9
assert sum(d['stores'] for d in base['districts'])==63
assert all(d['wtd_ty'] is not None for d in base['districts'])
# Store-level figures must exactly match this batch's extracted JSON, not fallback values.
for sid, target in storemap.items():
    sr=salesmap[sid]; kr=kpimap[sid]
    for period in ('wtd','mtd','ytd'):
        assert target[f'{period}_ty']==sr['sales'][period]['ty']
        assert target[f'{period}_ly']==sr['sales'][period]['ly']
    for metric, alias in metric_alias.items():
        for period in ('wtd','mtd','ytd'):
            vals=kr['metrics'][metric][period]
            field=f'{alias}_{period}' if alias in ('shoecare','accessories') else f'{alias}_{period}_ty'
            assert target[field]==vals['ty'], (sid,field,target.get(field),vals['ty'])
base['validation']['store_level_source']='Freshly extracted Week 50 sales and KPI JSON; fallback store figures overwritten.'
base['validation']['store_level_records_verified']=63
OUT.write_text(json.dumps(base,indent=2))
print(json.dumps({'output':str(OUT),'bytes':OUT.stat().st_size,'stores':len(base['stores']),'districts':len(base['districts']),'region_wtd':base['region']['wtd_ty'],'district_1001_wtd':next(x['wtd_ty'] for x in base['districts'] if x['district']==1001),'warnings':base['validation']['warnings']},indent=2))
