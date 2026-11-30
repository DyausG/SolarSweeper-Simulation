"""Read-only checks against original snapshots and the supplied implementation diff."""
from pathlib import Path
import collections
import difflib
import hashlib
import json
import re
import zipfile

ROOT=Path(__file__).resolve().parents[5]
OUT=Path(__file__).resolve().parent
ORIGINAL=OUT.with_name('2026-11-17-run1')
def read(p): return p.read_text(encoding='utf-8')
def changes(files):
    return [r for r,h in files.items() if not (ROOT/r).is_file() or hashlib.sha256((ROOT/r).read_bytes()).hexdigest()!=h]
start=json.loads(read(OUT/'review_start_sha256.json'))
before=json.loads(read(ORIGINAL/'preservation_before.json'))
manifest=json.loads(read(ROOT/'design-baseline/hardware-v1/verification/package-sha256.json'))
expected=[]; diff_files=[]
with zipfile.ZipFile(ORIGINAL/'pre_implementation_checkpoint.zip') as z:
    oldnames=set(z.namelist())
    files=sorted(p for p in (ROOT/'simulation').rglob('*') if p.is_file() and p.suffix in ('.py','.js','.html','.md') and 'reports' not in p.relative_to(ROOT/'simulation').parts and '__pycache__' not in p.parts)
    for p in files:
        rel=p.relative_to(ROOT).as_posix(); old=z.read(rel) if rel in oldnames else b''; new=p.read_bytes()
        if old==new: continue
        diff_files.append(rel)
        a=old.decode('utf-8-sig').replace('\r\n','\n'); b=new.decode('utf-8-sig').replace('\r\n','\n')
        expected.extend(difflib.unified_diff(a.splitlines(keepends=True),b.splitlines(keepends=True),fromfile='before/'+rel if rel in oldnames else '/dev/null',tofile='after/'+rel))
tech=read(ROOT/'simulation/plans/independent-audit-remediation/TECHNICAL_REMEDIATION_PLAN.md')
plain=read(ROOT/'simulation/plans/independent-audit-remediation/PLAIN_ENGLISH_FIX_ROADMAP.md')
ids=re.findall(r'^\| ([HML]\d{2}) \|',tech,re.M)
pids=[i for g in re.findall(r'\*\*Audit IDs:\*\* ([^\n]+)',plain) for i in re.findall(r'[HML]\d{2}',g)]
tm=dict(re.findall(r'^\| (P[012]-[A-D] — [^|]+?) \| ([^|]+?) \|',tech,re.M))
pm=dict(re.findall(r'^\| \d+ \| (P[012]-[A-D] — [^|]+?) \| ([^|]+?) \|',plain,re.M))
r={'evidence_files_checked':len(start['evidence_files']),'evidence_changed':changes(start['evidence_files']),
   'source_files_checked':len(start['source_files']),'source_changed_during_review':changes(start['source_files']),
   'original_p0a_protected_files_checked':len(before['protected_files']),'original_p0a_protected_changes':changes(before['protected_files']),
   'locked_manifest_entries':len(manifest),'locked_manifest_errors':[rel for rel,h in manifest.items() if hashlib.sha256((ROOT/'design-baseline/hardware-v1'/rel).read_bytes()).hexdigest()!=h],
   'implementation_diff_reproduces_current_source':read(ORIGINAL/'implementation.diff')==''.join(expected),
   'diff_files':diff_files,'technical_matrix_unique_ids':len(set(ids)),'plain_english_unique_ids':len(set(pids)),
   'matching_id_coverage':collections.Counter(ids)==collections.Counter(pids),'matching_milestone_statuses':tm==pm,
   'browser_acceptance':'Not completed: computer use stopped because URL policy enforcement is unsupported for the Windows browser; no bypass attempted',
   'network_notes':'Initial separate-process local TCP attempt denied in sandbox (WinError 10013); elevated cross-sandbox client timed out. Same-process isolated server/client with approved loopback access succeeded.'}
(OUT/'review_integrity.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
print(json.dumps(r,indent=2))
assert not any((r['evidence_changed'],r['source_changed_during_review'],r['original_p0a_protected_changes'],r['locked_manifest_errors']))
assert r['implementation_diff_reproduces_current_source']
assert r['matching_id_coverage'] and r['matching_milestone_statuses'] and len(set(ids))==34
