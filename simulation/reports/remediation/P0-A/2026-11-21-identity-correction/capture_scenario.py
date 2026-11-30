"""Exercise the corrected publication contract with real in-memory simulator states."""
import json
from pathlib import Path
import sys

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[4]))
from simulation.cloud.broker_backend import DigitalTwinOrchestrator

orch = DigitalTwinOrchestrator('SCN-A01')


def state():
    payload = orch.get_state_payload(include_camera=False)
    for optional in ('heatmap', 'camera_b64', 'vision', 'telemetry'):
        payload.pop(optional)
    return payload


def identity(snapshot):
    return {key: snapshot['safety_snapshot'][key] for key in ('boot_id', 'session_id')}


def stop_and_settle():
    orch.start()
    for _ in range(30):
        orch.step_once()
    orch.trigger_estop()
    for _ in range(140):
        orch.step_once()
    s = state()
    assert s['stop_status']['outputs_confirmed'] and s['settling']['physical_settled']
    assert identity(s) == s['stop_status']['observation_identity']
    return s


observations = [stop_and_settle()]
orch.inject_fault('watchdog_hang')
for _ in range(60):
    orch.step_once()
    observations.append(state())
index = next(i for i, s in enumerate(observations) if s['boot_id'] != observations[0]['boot_id'])
prior, reboot = observations[index - 1:index + 1]
assert reboot['stop_status']['outputs_confirmed'], 'Retain the raw previous-boot controller report for the UI regression'
assert reboot['stop_status']['observed_at_ms'] == prior['stop_status']['observed_at_ms']
assert reboot['stop_status']['observation_identity'] == identity(prior) != identity(reboot)
assert not reboot['settling']['physical_settled']
assert reboot['settling']['quiet_for_ms'] == 0
orch.reset()
orch.start()
for _ in range(15):
    orch.step_once()
restarted = state()
assert not restarted['stop_status']['requested']
assert identity(restarted) != identity(prior)
assert restarted['safety_snapshot']['world'] == prior['safety_snapshot']['world'] + 1
orch.trigger_estop()
for _ in range(140):
    orch.step_once()
recovered = state()
assert identity(recovered) == identity(restarted) == recovered['stop_status']['observation_identity']
assert recovered['stop_status']['outputs_confirmed'] and recovered['settling']['physical_settled']
samples = {'before_watchdog':prior, 'after_watchdog':reboot, 'restarted':restarted, 'recovered':recovered}
publications = [s['safety_snapshot'] for s in samples.values()]
assert len({s['publisher'] for s in publications}) == 1
assert all(a['revision'] < b['revision'] for a,b in zip(publications,publications[1:]))
(out/'scenario_samples.json').write_text(json.dumps(samples,indent=2),encoding='utf-8')
for name,s in samples.items():
    print(name, s['safety_snapshot'], s['stop_status']['observation_identity'], s['settling']['physical_settled'])
