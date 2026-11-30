"""Independent stdlib-only checks of retained P0-A raw traces and preservation."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def analyze(run: Path, root: Path):
    traces = {}
    for file in sorted((run / 'after_traces').glob('*.json')):
        traces.update(json.loads(file.read_text('utf-8')))
    results = {}
    # STOP with a renewed ready lease deliberately retains ARM; it is tested
    # separately from DISARM, fault inhibition and physical settling.
    for name, rows in traces.items():
        if not isinstance(rows, list) or not rows or 't_ms' not in rows[0] or name == 'stop':
            continue
        def inhibited(r):
            return (not r['arm'] and not r['k1'] and not r['stepper_enabled']
                    and r['cmd_rpm'] == 0 and r['wet_mask'] == 0 and all(f == 0 for f in r['flows']))
        off = next((r for r in rows if inhibited(r)), None)
        fault = next((r for r in rows if r['faults']), None)
        low_rail = next((r for r in rows if off and r['t_ms'] >= off['t_ms'] and r['rail_mV'] < 1000), None)
        after_off = [r for r in rows if off and r['t_ms'] >= off['t_ms']]
        final = rows[-1]
        terminal = next((r for r in rows if r['state'] in ('FAULT', 'DISARMED')), None)
        tail = rows[-6:]
        checks = {
            'at_least_2_seconds_observed': final['t_ms']-rows[0]['t_ms'] >= 2000,
            'at_least_2_seconds_after_applied_terminal': bool(terminal and final['t_ms']-terminal['t_ms'] >= 2000),
            'final_outputs_inhibited': inhibited(final),
            'no_reactivation_after_inhibit': bool(after_off) and all(inhibited(r) for r in after_off),
            'reference_invalid': not final['reference'],
            'quiet_for_at_least_100ms': (tail[-1]['t_ms']-tail[0]['t_ms'] >= 100
                and all(abs(r['v_mm_s']) <= 0.1 and abs(r['roller_rpm']) <= 0.2
                        and all(f == 0 for f in r['flows']) for r in tail)),
            'rail_below_1V_within_1s_of_inhibit': bool(off and low_rail and low_rail['t_ms']-off['t_ms'] <= 1000),
            'rail_monotonic_after_inhibit': bool(after_off) and all(b['rail_mV'] <= a['rail_mV'] for a,b in zip(after_off,after_off[1:])),
        }
        results[name] = dict(checks=checks, passed=all(checks.values()), samples=len(rows),
                            observation_ms=final['t_ms']-rows[0]['t_ms'],
                            first_fault_ms=fault['t_ms'] if fault else None,
                            outputs_inhibited_ms=off['t_ms'] if off else None,
                            rail_decay_to_1V_ms=low_rail['t_ms']-off['t_ms'] if off and low_rail else None,
                            final_v_mm_s=final['v_mm_s'], final_roller_rpm=final['roller_rpm'],
                            final_rail_mV=final['rail_mV'])
        if name.startswith('disarm_'):
            direction = 1 if name == 'disarm_1' else -1
            results[name]['stopping_distance_mm'] = direction*(final['x_mm']-rows[0]['x_mm'])
    acceleration = traces['acceleration']
    limits = {'maximum_measured_powered_acceleration_mm_s2': max(abs(r['measured_a']) for r in acceleration),
              'reported_derivative_max_error': max(abs(r['measured_a']-r['a_mm_s2']) for r in acceleration)}
    before = json.loads((run/'preservation_before.json').read_text('utf-8'))
    modified_protected=[]; missing_protected=[]
    for rel, digest in before['protected_files'].items():
        p=root/rel
        if not p.is_file(): missing_protected.append(rel)
        elif hashlib.sha256(p.read_bytes()).hexdigest()!=digest: modified_protected.append(rel)
    base=root/'design-baseline/hardware-v1'
    manifest=json.loads((base/'verification/package-sha256.json').read_text('utf-8'))
    mismatches=[rel for rel,digest in manifest.items() if not (base/rel).is_file()
                or hashlib.sha256((base/rel).read_bytes()).hexdigest()!=digest]
    changed_simulation=[rel for rel,digest in before['simulation_files'].items()
                        if not (root/rel).is_file() or hashlib.sha256((root/rel).read_bytes()).hexdigest()!=digest]
    source_hashes={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in (root/'simulation').rglob('*') if p.is_file() and p.suffix in ('.py','.js','.html','.md')
                   and 'reports' not in p.relative_to(root/'simulation').parts and '__pycache__' not in p.parts}
    summary={'source':'independent raw JSON trace analysis; no production settling predicate reused',
             'trace_checks':results,'healthy_motion_checks':limits,
             'preservation':{'protected_files_checked':len(before['protected_files']),
                             'modified_protected_files':modified_protected,'missing_protected_files':missing_protected,
                             'baseline_manifest_entries':len(manifest),'baseline_manifest_mismatches':mismatches,
                             'changed_existing_simulation_files':changed_simulation},
             'physical_hardware_validated':False,
             'all_trace_checks_passed':bool(results) and all(r['passed'] for r in results.values())}
    (run/'trace_verification.json').write_text(json.dumps(summary,indent=2),'utf-8')
    (run/'verified_source_sha256.json').write_text(json.dumps(source_hashes,indent=2),'utf-8')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    run=args.run.resolve()
    if not run.is_relative_to(root/'simulation/reports/remediation/P0-A'):
        parser.error('Use an existing P0-A artifact directory')
    result=analyze(run,root)
    print(json.dumps(result,indent=2))
    return int(not result['all_trace_checks_passed'] or bool(result['preservation']['modified_protected_files'])
               or bool(result['preservation']['missing_protected_files'])
               or bool(result['preservation']['baseline_manifest_mismatches']))


if __name__=='__main__':
    raise SystemExit(main())
