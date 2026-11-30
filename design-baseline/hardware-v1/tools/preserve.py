"""Snapshot metadata without hydrating cloud CAD; hash only already readable reports."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT.parents[1]
OUT=ROOT/'verification'
def snapshot():
    rows={}
    for f in WORK.rglob('*'):
        if not f.is_file() or ROOT in f.parents: continue
        s=f.stat();rows[f.relative_to(WORK).as_posix()]={'bytes':s.st_size,'mtime_ns':s.st_mtime_ns}
    hashes={}
    for name in ['Copy of Captone Report - Mech.docx.pdf','TechnicalReport_CPG77.pdf','SolarSweeper_Codex_Design_Audit_and_Forward_Plan.md']:
        hashes[name]=hashlib.sha256((WORK/name).read_bytes()).hexdigest()
    return {'metadata':rows,'sha256':hashes,'limitation':'Cloud CAD content not hydrated or hash verified; size/mtime comparison only for those files.'}
if __name__=='__main__':
    OUT.mkdir(exist_ok=True);before=OUT/'historical-before.json'
    now=snapshot()
    if not before.exists():
        before.write_text(json.dumps(now,indent=2),encoding='utf-8');print('Historical snapshot saved:',len(now['metadata']))
    else:
        old=json.loads(before.read_text(encoding='utf-8'))
        changes=[k for k,v in old['metadata'].items() if now['metadata'].get(k)!=v]
        result={'checked_historical_files':len(old['metadata']),'metadata_changes':changes,'hash_changes':[k for k,v in old['sha256'].items() if now['sha256'].get(k)!=v],'added_outside_package':sorted(set(now['metadata'])-set(old['metadata'])),'limitation':now['limitation']}
        (OUT/'historical-preservation.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
