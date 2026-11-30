"""Review-only adversarial cases. Production source is read, never modified."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[5]
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location('p0a_fixture',ROOT/'simulation/tests/test_remediation_p0_a.py')
fixture=importlib.util.module_from_spec(spec); spec.loader.exec_module(fixture)
from simulation.sim.pico_sil import OP_DISARM, OP_KEEPALIVE, OP_MOVE_ABS, OP_ROLLER, OP_WET_ZONES, OP_HOME

results={}; traces={}
def row(p,hw,ph):
    return {'t':p.uptime_ms,'state':p.state,'arm':p.arm_cmd,'en':p.stepper_enabled,
            'k1':hw.k1_energized,'cv':p.cmd_v_mm_s,'cr':p.cmd_roller_rpm,'wm':p.cmd_wet_mask,
            'v':ph.v_mm_s,'rpm':ph.roller_rpm,'flow':list(hw.pump_flows_mL_s),
            'rail':hw.rail12act_mV,'x':ph.x_mm,'ref':p.reference_valid}
def off(r): return not r['arm'] and not r['en'] and not r['k1'] and r['cr']==0 and r['wm']==0 and not any(r['flow'])

test=fixture.TestP0A(); test.setUp()
for direction in (1,-1):
    _,ph,hw,p,d=test.moving(direction=direction)
    start=row(p,hw,ph)
    d._send_cmd(OP_DISARM,{},lease_ms=0)
    # Increasing-sequence work commands during controlled stop must be rejected.
    replies=[]
    for op,payload in ((OP_MOVE_ABS,{'x_um':600000,'v_um_s':25000,'a_um_s2':100000}),
                       (OP_ROLLER,{'rpm':25,'max_ms':1000}),
                       (OP_WET_ZONES,{'mask':7,'ms':1000,'cal':'synthetic-fixture'}),(OP_HOME,{})):
        reply=d._send_cmd(op,payload,lease_ms=180)
        replies.append({'op':op,'kind':reply['kind'],'payload':reply['payload']})
        assert reply['kind']==2
    samples=[start,row(p,hw,ph)]
    for i in range(160):
        # Keepalive is adversarial here: it must not cancel the pending DISARM.
        if i<10: d._send_cmd(OP_KEEPALIVE,{},lease_ms=180)
        if i%3==0: d._send_cmd(OP_DISARM,{},lease_ms=0)
        p.step(.02); samples.append(row(p,hw,ph))
    first_off=next(i for i,r in enumerate(samples) if off(r))
    assert all(off(r) and not r['ref'] for r in samples[first_off:])
    assert all(abs(r['v'])<=.1 and abs(r['rpm'])<=.2 for r in samples[-6:])
    dist=direction*(samples[-1]['x']-start['x'])
    assert abs(dist-3.125)<.03
    for a,b in zip(samples[1:],samples[2:]):
        assert abs((b['v']-a['v'])/.02)<=100+1e-8
    traces[f'interrupted_disarm_{direction}']=samples
    results[f'interrupted_disarm_{direction}']={'passed':True,'rejected_commands':replies,'stop_distance_mm':dist}

# Freshness must be revoked even after a previously genuine confirmation.
_,ph,hw,p,d=test.moving(); d.trigger_remote_estop()
for _ in range(100): p.step(.02); d.step()
assert d.stop_status()['outputs_confirmed']
d.serial.disconnected=True
for _ in range(31): p.step(.02); d.step()
results['confirmed_then_link_lost']={'passed':not d.stop_status()['outputs_confirmed'],
                                    'state':d.fsm_state,'stop_status':d.stop_status()}
assert results['confirmed_then_link_lost']['passed']
assert d.fsm_state=='EMERGENCY_STOP_PENDING'

# Missing or wrong response identity/page cannot supply confirmation.
for broken in ('kind','opcode','sequence','boot','pg','en_missing'):
    _,ph,hw,p,d=test.moving()
    exchange=d.serial.exchange
    def alter(frame):
        response=exchange(frame)
        if response and response['opcode']==0x20:
            if broken=='en_missing': response['payload'].pop('en',None)
            elif broken=='pg': response['payload']['pg']=99
            else: response[broken]=response[broken]+1
        return response
    d.serial.exchange=alter; d.trigger_remote_estop()
    samples=[]
    for _ in range(140): p.step(.02); d.step(); samples.append(row(p,hw,ph))
    assert not d.stop_status()['outputs_confirmed'] and off(samples[-1])
    results[f'invalid_{broken}']={'passed':True,'stop_status':d.stop_status()}
    traces[f'invalid_{broken}']=samples

# Evaluate supplied raw samples independently; never call production settling code.
run=ROOT/'simulation/reports/remediation/P0-A/2026-11-17-run1'
raw={}
for f in (run/'after_traces').glob('*.json'): raw.update(json.loads(f.read_text()))
checks={}
for name,samples in raw.items():
    if name=='stop' or not isinstance(samples,list) or not samples or 't_ms' not in samples[0]: continue
    def inhibited(r): return not any((r['arm'],r['k1'],r['stepper_enabled'],r['cmd_rpm'],r['wet_mask'],*r['flows']))
    off_at=next(i for i,r in enumerate(samples) if inhibited(r))
    terminal=next(r for r in samples if r['state'] in ('FAULT','DISARMED'))
    assert samples[-1]['t_ms']-terminal['t_ms']>=2000
    assert all(inhibited(r) for r in samples[off_at:])
    assert samples[-1]['t_ms']-samples[-6]['t_ms']>=100
    assert all(abs(r['v_mm_s'])<=.1 and abs(r['roller_rpm'])<=.2 for r in samples[-6:])
    rail_off=samples[off_at]
    low=next(r for r in samples[off_at:] if r['rail_mV']<1000)
    assert low['t_ms']-rail_off['t_ms']<=1000
    checks[name]={'passed':True,'samples':len(samples),'post_terminal_ms':samples[-1]['t_ms']-terminal['t_ms'],
                  'rail_to_1V_ms':low['t_ms']-rail_off['t_ms']}
assert len(checks)==24
results['supplied_trace_review']={'passed':True,'traces':checks}
(OUT/'additional_raw_traces.json').write_text(json.dumps(traces,indent=2))
(OUT/'review_probes.json').write_text(json.dumps(results,indent=2))

print(json.dumps({name:r["passed"] for name,r in results.items()},indent=2))
