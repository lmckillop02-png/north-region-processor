#!/usr/bin/env python3
"""Run the validated weekly extraction and build a review-only dashboard JSON.

This is a local runner. It does not call Cloudflare, upload files, stage data,
or publish to the live dashboard.
"""
import argparse, json, subprocess, sys, shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
DEFAULT_HTML=Path('/mnt/data/North_Region_Performance_Hub_Week50_CONNECTED.html')

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',required=True,type=Path,help='Folder containing original PDFs and optional FullScale CSV')
    ap.add_argument('--out',required=True,type=Path,help='New output folder')
    ap.add_argument('--week',required=True,help='Company trading week, e.g. 2026-W50')
    ap.add_argument('--fullscale',type=Path,help='Optional exact FullScale CSV')
    ap.add_argument('--dashboard-html',type=Path,default=DEFAULT_HTML)
    a=ap.parse_args(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    if not a.dashboard_html.is_file(): raise SystemExit(f'Dashboard HTML schema source not found: {a.dashboard_html}')
    # 1. Extract source reports and fresh controls into the output directory.
    cmd=[sys.executable,str(HERE/'run_weekly_extraction_pipeline.py'),'--input',str(a.input.resolve()),'--out',str(out),'--week',a.week]
    if a.fullscale: cmd += ['--fullscale',str(a.fullscale.resolve())]
    subprocess.run(cmd,check=True)
    # 2. Build the live-dashboard-compatible data shape, using fresh store rows,
    # regional report controls, district rollups and the current FullScale extract.
    adapter=out/'build_review_dataset.py'
    source=(HERE/'build_review_dataset_template.py').read_text()
    source=source.replace('__BASE_DIR__',repr(str(out))).replace('__DASHBOARD_HTML__',repr(str(a.dashboard_html.resolve())))
    adapter.write_text(source)
    subprocess.run([sys.executable,str(adapter)],check=True)
    # 3. Enforce a review-only output contract.
    dataset=json.loads((out/'dashboard_dataset_REVIEW_ONLY.json').read_text())
    assert dataset['week']==a.week
    assert len(dataset['stores'])==63 and len(dataset['districts'])==9
    assert dataset['validation']['blockers'] is not None
    dataset['validation']['status']='REVIEW_ONLY_NOT_PUBLISHED'
    dataset['data_notes'].insert(0,'REVIEW ONLY — generated locally; not uploaded or published.')
    (out/'dashboard_dataset_REVIEW_ONLY.json').write_text(json.dumps(dataset,indent=2))
    report={'status':'REVIEW_ONLY_NOT_PUBLISHED','week':a.week,'stores':63,'districts':9,'blockers':len(dataset['validation']['blockers']),'output':'dashboard_dataset_REVIEW_ONLY.json','cloudflare_contacted':False,'live_dashboard_changed':False}
    (out/'run_summary.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=='__main__': main()
