"""Run the broad suite in a disposable workspace, never regenerate original assets.

Usage: python simulation/tests/run_p0_a_verification.py --artifacts-dir NEW_DIR
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts-dir', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    out = args.artifacts_dir.resolve()
    if out.exists():
        parser.error('Use a new artifact directory; existing evidence is never replaced.')
    if not out.is_relative_to(root / 'simulation' / 'reports' / 'remediation'):
        parser.error('Artifacts must be under simulation/reports/remediation.')
    out.mkdir(parents=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    env.pop('P0A_TRACE_DIR', None)
    with tempfile.TemporaryDirectory(prefix='solarsweeper-p0a-verification-') as tmp:
        checkout = Path(tmp)
        shutil.copytree(root / 'simulation', checkout / 'simulation',
                        ignore=shutil.ignore_patterns('reports', '__pycache__'))
        shutil.copytree(root / 'design-baseline' / 'hardware-v1',
                        checkout / 'design-baseline' / 'hardware-v1')
        command = [sys.executable, '-m', 'unittest', 'discover', '-s', 'simulation/tests', '-v']
        result = subprocess.run(command, cwd=checkout, env=env, capture_output=True,
                                encoding='utf-8', errors='replace')
        (out / 'full_suite.log').write_text(result.stdout + result.stderr, encoding='utf-8')
        summary = {'command': command, 'python': sys.version, 'exit_code': result.returncode,
                   'scope': 'Disposable copy: all tests, CAD export and report/cache mutations are isolated',
                   'original_baseline_or_audit_writers_invoked': False,
                   'temporary_workspace_retained': False}
        (out / 'verification_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))
    print((out / 'full_suite.log').read_text(encoding='utf-8')[-10000:])
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
