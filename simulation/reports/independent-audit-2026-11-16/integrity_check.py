"""Read-only audit of locked inputs; never invokes baseline entry points."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
BASE = ROOT / 'design-baseline' / 'hardware-v1'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def snapshot():
    return {p.relative_to(ROOT).as_posix(): sha(p)
            for folder in (BASE, ROOT / 'audits')
            for p in sorted(folder.rglob('*')) if p.is_file()}

manifest = json.loads((BASE / 'verification/package-sha256.json').read_text('utf-8'))
checks = []
for rel, expected in manifest.items():
    path = BASE / rel
    actual = sha(path) if path.is_file() else None
    checks.append(dict(path=rel, expected=expected, actual=actual, matched=expected == actual))
mode = sys.argv[1] if len(sys.argv) > 1 else 'before'
current = snapshot()
result = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), manifest_entries=len(checks), matched=sum(x['matched'] for x in checks),
              missing=[x['path'] for x in checks if x['actual'] is None],
              mismatched=[x['path'] for x in checks if not x['matched']], checks=checks,
              protected_tree_snapshot=current)
if mode == 'after':
    previous = json.loads((OUT / 'integrity_before.json').read_text('utf-8'))['protected_tree_snapshot']
    result['protected_tree_changes'] = [p for p in sorted(set(current) | set(previous))
                                        if current.get(p) != previous.get(p)]
    result['added_files'] = sorted(set(current)-set(previous))
    result['removed_files'] = sorted(set(previous)-set(current))
    result['modified_existing_files'] = sorted(p for p in set(previous)&set(current) if previous[p]!=current[p])
    result['preservation_summary'] = dict(original_files=len(previous), unchanged_original_files=sum(current.get(p)==s for p,s in previous.items()),
                                          added=len(result['added_files']), removed=len(result['removed_files']),
                                          modified=len(result['modified_existing_files']))
(OUT / f'integrity_{mode}.json').write_text(json.dumps(result, indent=2), 'utf-8')
print(json.dumps({k: v for k, v in result.items() if k not in ('checks', 'protected_tree_snapshot', 'protected_tree_changes','added_files','removed_files','modified_existing_files')}))
