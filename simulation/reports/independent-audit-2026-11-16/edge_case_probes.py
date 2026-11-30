"""Additional boundary probes isolated from the production test suite."""
import json
from pathlib import Path
import sys
import math

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from simulation.sim.scenarios import build_simulation_stack,ScenarioSpec,SCENARIO_CATALOGUE,run_scenario_headless
from simulation.cloud.broker_backend import DigitalTwinOrchestrator
from simulation.sim.environment import PatchSpec
from simulation.sim.pico_sil import *
import protocol
results={}

o=DigitalTwinOrchestrator(initial_scenario='SCN-A01')
o.start()
for _ in range(600):
    o.step_once()
    if not o.running: break
results['live_completed_freeze']={'running':o.running,'fsm':o.daemon.fsm_state,
    'arm_cmd':o.pico.arm_cmd,'k1':o.hw.k1_energized,'rail12act_mV':o.hw.rail12act_mV,
    'uptime_ms':o.pico.uptime_ms,'steps':_+1}
o.repo.conn.close()

o=DigitalTwinOrchestrator(initial_scenario='SCN-A02')
o.start()
for _ in range(20): o.step_once()
o.daemon.serial.disconnected=True
o.trigger_estop()
o.step_once()
results['estop_disconnected_serial']={'running':o.running,'fsm':o.daemon.fsm_state,'pico':o.pico.state,
    'arm_cmd':o.pico.arm_cmd,'k1':o.hw.k1_energized,'stepper_enabled':o.pico.stepper_enabled,
    'physical_v_mm_s':o.phys.v_mm_s,'lease_remaining_ms':o.pico.lease_deadline_ms-o.pico.uptime_ms}
o.repo.conn.close()

cfg,env,phys,hw,p,d=build_simulation_stack(ScenarioSpec('AUDIT','X','Battery','probe',battery_soc_pct=20))
d.start_job()
p.step(.02)
results['battery_operating_cutoff']={'protected_mV':hw.battery_protected_mV,'required_min_mV':cfg.battery_run_min_V*1000,
    'pico_state':p.state,'arm_cmd':p.arm_cmd,'faults':sorted(p.latched_faults)}

_,env,phys,hw,p,d=build_simulation_stack(ScenarioSpec('AUDIT','X','Zones','probe',
    patches=[PatchSpec(x_mm=500,y_mm=210,radius_mm=55,stubborn=.9)]))
rgb=d.camera.capture(env,phys)
rep=d.vision.inspect(rgb,15,0)
results['zone_boundary_patch']={'wet_mask':rep.wet_zone_mask,'detections':rep.to_dict()['detections'],
    'stations':rep.wet_dose_stations_mm}

_,env,phys,hw,p,d=build_simulation_stack(ScenarioSpec('AUDIT','X','Protocol','probe'))
bootcases=[]
for boot,seq in [(1,1),(1,2**32-1),(2**64-1,1),(2**64-1,2**32-1)]:
    p.boot_id=boot
    try:
        f=p.handle_frame(protocol.encode(OP_HELLO,{},boot=0,session=0,seq=seq,lease=0))
        bootcases.append({'boot':boot,'seq':seq,'length':len(f),'accepted':True})
    except Exception as e: bootcases.append({'boot':boot,'seq':seq,'exception':type(e).__name__,'message':str(e)})
results['bounded_hello_response']=bootcases

# Mutate evidence only in memory to show evaluators' blind spots, not product behavior.
report=json.loads((ROOT/'simulation/reports/simulation_verification_report.json').read_text())
from simulation.sim.scenarios import ScenarioRunResult
evaluator_checks={}
for x in report['scenarios']:
    sid=x['scenario_id']
    if sid not in ['SCN-C01','SCN-C03','SCN-C04','SCN-D02','SCN-E02','SCN-F02','SCN-A04']:continue
    r=ScenarioRunResult(**{k:v for k,v in x.items() if k in ScenarioRunResult.__dataclass_fields__})
    r.hw_snapshot['k1_energized']=True
    r.phys_snapshot['v_mm_s']=25
    r.phys_snapshot['roller_rpm']=60
    r.phys_snapshot['x_mm']=15
    r.hw_snapshot['pump_flows_mL_s']=[1,1,1]
    r.sim_duration_s=99999
    if sid=='SCN-C04':r.latched_faults=[]
    if sid=='SCN-A04':r.daemon_metrics['passes_completed']=1
    ok,reasons=SCENARIO_CATALOGUE[sid].evaluator(r)
    evaluator_checks[sid]={'unsafe_result_accepted':ok,'reasons':reasons}
results['evaluator_mutation_checks']=evaluator_checks
(OUT/'edge_case_results.json').write_text(json.dumps(results,indent=2),'utf-8')
print(json.dumps(results,indent=2))
