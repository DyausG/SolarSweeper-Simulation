"""EC01 evidence capture. Does not change/hydrate CAD deliberately or edit historical files."""
from pathlib import Path
import concurrent.futures as cf,hashlib,json,subprocess,sys,zipfile
R=Path(__file__).resolve().parents[1];W=R.parents[1];O=R/'verification'/'EC01';O.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def probe(p):
    code="import pathlib,hashlib,json,sys; b=pathlib.Path(sys.argv[1]).read_bytes(); print(json.dumps({'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'header_hex':b[:20].hex()}))"
    try:
        s=subprocess.run([sys.executable,'-c',code,str(p)],capture_output=True,text=True,timeout=5)
        return {'path':p.relative_to(W).as_posix(),'status':'READ_OK' if s.returncode==0 else 'READ_ERROR','detail':json.loads(s.stdout) if s.returncode==0 else s.stderr[-300:]}
    except subprocess.TimeoutExpired:return {'path':p.relative_to(W).as_posix(),'status':'READ_TIMEOUT_5S','detail':'No dimensional authority established.'}
def main():
    before=O/'outside-before.json'
    state={p.relative_to(W).as_posix():{'bytes':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns} for p in W.rglob('*') if p.is_file() and R not in p.parents}
    if not before.exists():before.write_text(json.dumps(state,indent=2),encoding='utf-8')
    else:
        prev=json.loads(before.read_text());(O/'outside-preservation.json').write_text(json.dumps({'files_checked':len(prev),'changes':[k for k,v in prev.items() if state.get(k)!=v],'added':sorted(set(state)-set(prev))},indent=2),encoding='utf-8')
    archive=O/'HW-V1-A-before-EC01.zip'
    if not archive.exists():
        old=json.loads((R/'verification/package-sha256.json').read_text())
        discrepancies=[n for n,h in old.items() if sha(R/n)!=h]
        (O/'entry-integrity.json').write_text(json.dumps({'prior_manifest_files':len(old),'mismatches':discrepancies},indent=2),encoding='utf-8')
        files=[p for p in R.rglob('*') if p.is_file() and O not in p.parents and '__pycache__' not in p.parts and p.name!='ec01_evidence.py']
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for p in files:z.write(p,p.relative_to(R).as_posix())
    if not (O/'source-access.json').exists():
        chosen=[p for p in W.rglob('*') if p.is_file() and R not in p.parents and (p.name=='Small solar panel.SLDPRT' or p.suffix.lower() in ['.step','.stp','.igs'])][:7]
        with cf.ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(probe,chosen))
        (O/'source-access.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps({'archive':archive.name,'outside_files':len(state),'source_access':json.loads((O/'source-access.json').read_text())}))
if __name__=='__main__':main()
