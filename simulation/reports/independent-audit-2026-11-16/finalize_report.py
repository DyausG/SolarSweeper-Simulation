"""Render absolute source links and verify that all referenced evidence exists."""
from pathlib import Path
import json
import re

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
report_path=OUT/'INDEPENDENT_AUDIT.md'
report=report_path.read_text('utf-8')
references=[]
def link(match):
    rel,line=match.group(1),int(match.group(2))
    target=ROOT/rel
    if not target.is_file():
        raise ValueError('Missing evidence: '+str(target))
    text=target.read_text('utf-8-sig')
    if not 1 <= line <= len(text.splitlines()):
        raise ValueError('Invalid line: '+rel+':'+str(line))
    references.append({'path':rel,'line':line})
    return '['+rel+':'+str(line)+'](<'+target.as_posix()+':'+str(line)+'>)'
report=re.sub(r'\[\[([^\]]+):(\d+)\]\]',link,report)
report_path.write_text(report,'utf-8')
counts={severity:len(re.findall(r'^\*\*[HML]\d+ — '+severity+r',',report,re.M))
        for severity in ['HIGH','MEDIUM','LOW']}
probes=json.loads((OUT/'adversarial_results.json').read_text('utf-8'))
integrity=json.loads((OUT/'integrity_after.json').read_text('utf-8'))
summary={
  'verdict':'FAIL against full-system hardware-faithful verification claims; useful partially closed-loop behavioral prototype',
  'audit_date_local':'2026-11-16','timezone':'Asia/Calcutta',
  'findings':dict(CRITICAL=0,**counts),
  'locked_manifest':{k:integrity[k] for k in ['manifest_entries','matched','missing','mismatched']},
  'protected_tree_preservation':integrity['preservation_summary'],
  'git_status':'Unavailable: root is not a Git repository',
  'unittest':{'methods':5,'passed':5,'wall_s':26.539},
  'scenarios':{'total':21,'passed':21,'wall_s':24.24},
  'adversarial_observations':len(probes),
  'native_engines':{'mujoco':'3.3.7 compiled MJCF; URDF compiled after in-memory import path adapter',
                    'pybullet':'Not run: package build requires unavailable Microsoft C++ compiler',
                    'webots_gazebo_isaac':'Not run; source/export inspection only'},
  'browser':'OBJ rendering and Start/E-stop observed; temporary server stopped',
  'reference_count':len(references),
  'report_words':len(report.split())
}
(OUT/'audit_summary.json').write_text(json.dumps(summary,indent=2),'utf-8')
(OUT/'evidence_references.json').write_text(json.dumps(references,indent=2),'utf-8')
print(json.dumps(summary,indent=2))
