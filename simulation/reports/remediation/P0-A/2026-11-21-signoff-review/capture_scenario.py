"""Capture targeted, in-memory simulator states for the dashboard review."""
import json
from pathlib import Path
import sys

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[4]))
from simulation.cloud.broker_backend import DigitalTwinOrchestrator

orch = DigitalTwinOrchestrator('SCN-A01')
orch.start()
while orch.pico.uptime_ms < 600:
    orch.step_once()
orch.trigger_estop()
for _ in range(140):
    orch.step_once()
pre = orch.get_state_payload(include_camera=False)
assert pre['stop_status']['outputs_confirmed'] and pre['settling']['physical_settled']
orch.inject_fault('watchdog_hang')
samples = [pre]
for _ in range(60):
    orch.step_once()
    samples.append(orch.get_state_payload(include_camera=False))
index = next(i for i,s in enumerate(samples) if s['boot_id'] != pre['boot_id'])
prior, switched = samples[index-1:index+1]
assert switched['session_id'] == 0
assert switched['stop_status']['outputs_confirmed']
assert prior['stop_status']['observed_at_ms'] == switched['stop_status']['observed_at_ms']
expired = next(s for s in samples if not s['stop_status']['outputs_confirmed'])
orch.reset()
orch.start()
for _ in range(15):
    orch.step_once()
restarted = orch.get_state_payload(include_camera=False)
assert not restarted['stop_status']['requested']
assert restarted['session_id'] != pre['session_id']
payload = {'before_watchdog':prior, 'after_watchdog':switched, 'after_expiry':expired, 'restarted':restarted}
for s in payload.values():
    # The heatmap and camera are immaterial to the safety observations.
    for field in ('heatmap', 'camera_b64', 'vision', 'telemetry'):
        s.pop(field)
(out/'scenario_samples.json').write_text(json.dumps(payload,indent=2),encoding='utf-8')
for name,s in payload.items():
    print(name, s['sim_time_s'], s['boot_id'], s['fsm_state'], s['stop_status'])
