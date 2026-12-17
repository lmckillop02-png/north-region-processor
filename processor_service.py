"""Authenticated HTTP wrapper for the North Region local extraction pipeline.
Deploy as a private container service; it does not publish to Cloudflare/R2.
"""
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.responses import JSONResponse
from pathlib import Path
import tempfile, shutil, os, re, subprocess, json

app=FastAPI(title='North Region Report Processor',version='0.1.0')
TOKEN=os.environ.get('PROCESSOR_TOKEN','')
ROOT=Path(__file__).resolve().parent

@app.get('/health')
def health():
    return {'ok':True,'service':'north-region-report-processor','publishes':False}

@app.post('/process-week')
async def process_week(week:str=Form(...), files:list[UploadFile]=File(...), authorization:str|None=Header(default=None)):
    if not TOKEN or authorization != f'Bearer {TOKEN}':
        raise HTTPException(401,'Unauthorised processor request')
    if not re.fullmatch(r'\d{4}-W(?:0[1-9]|[1-4]\d|5[0-3])',week):
        raise HTTPException(400,'Invalid company trading week')
    if len(files)>20: raise HTTPException(400,'Too many files in one batch')
    with tempfile.TemporaryDirectory(prefix='north-region-') as td:
        base=Path(td); src=base/'input'; out=base/'output'; src.mkdir()
        total=0
        for f in files:
            name=Path(f.filename or 'upload.bin').name
            if Path(name).suffix.lower() not in {'.pdf','.csv','.xlsx','.xls'}:
                raise HTTPException(400,f'Unsupported file type: {name}')
            dest=src/name
            data=await f.read(); total+=len(data)
            if len(data)>10*1024*1024 or total>100*1024*1024:
                raise HTTPException(413,'Batch exceeds file or total upload size limit')
            dest.write_bytes(data)
        fullscale=next(iter(src.glob('FullScale_Report*.csv')),None)
        cmd=['python','run_weekly_to_review_dataset.py','--input',str(src),'--out',str(out),'--week',week,'--dashboard-html',str(ROOT/'North_Region_Performance_Hub_Week50_CONNECTED.html')]
        if fullscale: cmd += ['--fullscale',str(fullscale)]
        p=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
        if p.returncode:
            raise HTTPException(422,detail={'message':'Extraction or validation failed','stdout':p.stdout[-4000:],'stderr':p.stderr[-8000:]})
        dataset=out/'dashboard_dataset_REVIEW_ONLY.json'
        summary=out/'run_summary.json'
        return JSONResponse({'ok':True,'status':'REVIEW_ONLY_NOT_PUBLISHED','dataset':json.loads(dataset.read_text()),'summary':json.loads(summary.read_text())})
