"""Independent audit probes. Observations reproduce gaps; no product source is edited.

Run from workspace root with Python 3.12 and PYTHONDONTWRITEBYTECODE=1.
"""
from __future__ import annotations
import binascii
from collections import Counter
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import numpy as np
from simulation.sim.config import load_baseline_config, validate_telemetry_record
from simulation.sim.scenarios import ScenarioSpec, SCENARIO_CATALOGUE, build_simulation_stack
from simulation.sim.pico_sil import *
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.sensors_actuators import HardwarePlant
from simulation.sim.environment import SolarPanelEnvironment
from simulation.edge.daemon import EdgeDaemon
from simulation.cloud.broker_backend import create_server, InProcessMQTTBroker
from simulation.cad_assets.export_cad import verify_watertight, _make_box_mesh
import protocol

cfg = load_baseline_config()
observations = {}

def observe(name, fn):
    try:
        value = fn()
        observations[name] = value
        print(name + ': ' + json.dumps(value, default=str), flush=True)
    except Exception as exc:
        observations[name] = {'probe_error': type(exc).__name__, 'message': str(exc)}
        print(name + ': PROBE ERROR ' + repr(exc), flush=True)

def stack():
    s = build_simulation_stack(ScenarioSpec('AUDIT', 'X', 'Audit', 'Independent probe'), cfg)
    s[3].faults.sensor_noise_enabled = False
    return s

def bind(p, session=77, seq=1):
    return protocol.decode(p.handle_frame(protocol.encode(OP_SESSION_BIND, {}, boot=p.boot_id, session=session, seq=seq, lease=0)))

def cmd(p, op, payload=None, seq=None, lease=180, kind=0):
    return protocol.decode(p.handle_frame(protocol.encode(op, payload or {}, boot=p.boot_id, session=p.session_id,
                                                         seq=p.last_seq + 1 if seq is None else seq, lease=lease, kind=kind)))

def ready(p):
    bind(p)
    cmd(p, OP_ARM_PREPARE)
    p.trigger_physical_reset_edge()
    # Explicit fixture setup for isolated referenced-command tests, not evidence of homing.
    p.state = 'READY_HOMED'
    p.reference_valid = True

def physical_checks():
    env = SolarPanelEnvironment(cfg)
    env.reset(uniform_dust=1, dust_noise=0)
    band = np.abs(env.x_centers - 500) <= 15
    before = float(env.dust_grid[band].sum())
    for _ in range(500):
        env.step_cleaning(500, 0, 3, False, 0, [0, 0, 0], .02)
    after = float(env.dust_grid[band].sum())
    lifted = SolarPanelEnvironment(cfg)
    lifted.reset(uniform_dust=1, dust_noise=0)
    mass = float(lifted.dust_grid.sum())
    lifted.step_cleaning(500, 25, 0, True, 0, [0, 0, 0], 10)
    return {'stationary_zero_rpm_zero_flow_band_removal_pct': 100*(1-after/before),
            'lifted_zero_force_mass_change': mass-float(lifted.dust_grid.sum())}
observe('stationary_cleaning', physical_checks)

def acceleration():
    p = GantryPhysics3D(cfg)
    p.reset(100)
    p.step(25, 0, True, True, .02)
    return {'v_mm_s': p.v_mm_s, 'reported_a_mm_s2': p.a_mm_s2,
            'actual_dv_dt_mm_s2': p.v_mm_s/.02, 'baseline_limit': cfg.acceleration_mm_s2}
observe('acceleration_integration', acceleration)

def lift_geometry():
    theta = -math.asin(cfg.roller_manual_lift_mm/cfg.head_pivot_arm_mm)
    # Standard right-handed +Y rotation, used in WebGL Mat4.rotateY and URDF axis=0,1,0.
    z = cfg.roller_axis_z_mm - math.sin(theta)*(-cfg.head_pivot_arm_mm)
    return {'head_pivot_deg': math.degrees(theta), 'exported_roller_axis_z_mm': z,
            'expected_raised_axis_z_mm': cfg.roller_axis_z_mm+cfg.roller_manual_lift_mm}
observe('lift_rotation_sign', lift_geometry)

def protocol_permissions():
    _, _, _, hw, p, _ = stack()
    bind(p)
    ack_kind = cmd(p, OP_ARM_PREPARE, kind=KIND_ACK)
    p.trigger_physical_reset_edge()
    boot = {'uptime_ms': p.uptime_ms, 'arm_cmd': p.arm_cmd, 'state': p.state}
    p.state = 'READY_HOMED'; p.reference_valid = True
    bad_cal = cmd(p, OP_WET_ZONES, {'mask': 7, 'ms': 1000, 'cal': 'never-approved'})
    bool_command = cmd(p, OP_ROLLER, {'rpm': True, 'max_ms': True, 'unknown_mandatory': 1})
    return {'ack_kind_request_accepted': ack_kind['kind'] == KIND_ACK, 'zero_uptime_arm': boot,
            'unapproved_calibration_response': bad_cal, 'boolean_and_unknown_field_response': bool_command}
observe('protocol_permissions', protocol_permissions)

def sequence_rebind():
    _, _, _, _, p, _ = stack()
    zero = bind(p, seq=0)
    cmd(p, OP_STATUS, {'page': 0}, seq=100, lease=0)
    repeated = bind(p, session=77, seq=1)
    return {'sequence_zero_bind_accepted': zero['kind'] == KIND_ACK,
            'same_session_old_bind_accepted': repeated['kind'] == KIND_ACK, 'last_seq_after_rebind': p.last_seq}
observe('session_sequence_validation', sequence_rebind)

def nonfinite():
    raw = b'{"unknown":1e999}'
    data = protocol.H.pack(1, 0, OP_HELLO, 0, 0, 0, 1, 0, len(raw)) + raw
    frame = protocol.cobs_encode(data + struct.pack('<H', binascii.crc_hqx(data, 0xffff))) + b'\0'
    _, _, _, _, p, _ = stack()
    return {'decoded_infinite': math.isinf(protocol.decode(frame)['payload']['unknown']),
            'hello_accepted': protocol.decode(p.handle_frame(frame))['kind'] == KIND_ACK}
observe('infinite_json_exponent', nonfinite)

def fault_output(code):
    _, _, phys, hw, p, _ = stack()
    ready(p)
    p.step(.02)
    if code == 'LEAK':
        hw.faults.leak_detected = True
    elif code == 'ROLLER_JAM':
        cmd(p, OP_ROLLER, {'rpm': 25, 'max_ms': 1000})
        phys.faults.roller_jammed = True
    else:
        cmd(p, OP_MOVE_ABS, {'x_um': 900000, 'v_um_s': 25000, 'a_um_s2': 100000}, lease=40)
    for _ in range(7): p.step(.02)
    return {'state': p.state, 'faults': sorted(p.latched_faults), 'arm': p.arm_cmd,
            'k1': hw.k1_energized, 'reference_valid': p.reference_valid,
            'v': phys.v_mm_s, 'wet_mask': p.cmd_wet_mask, 'roller_cmd': p.cmd_roller_rpm}
for code in ['LEAK', 'ROLLER_JAM', 'LEASE']:
    observe('fault_output_'+code, lambda c=code: fault_output(c))

def rearm_leak():
    _, _, _, hw, p, _ = stack()
    ready(p); p.step(.02)
    hw.faults.leak_detected = True
    p.step(.02)
    ack = cmd(p, OP_FAULT_ACK, {'fault_id': 'ALL'}, lease=0)
    arm = cmd(p, OP_ARM_PREPARE)
    p.trigger_physical_reset_edge()
    return {'leak_still_present': hw.faults.leak_detected, 'fault_ack': ack['payload'],
            'arm_response': arm['payload'], 'state_after_reset': p.state, 'arm_cmd': p.arm_cmd,
            'latched_faults_after_reset': sorted(p.latched_faults)}
observe('rearm_uncleared_leak', rearm_leak)

def wet_while_moving():
    _, _, phys, hw, p, _ = stack()
    ready(p); p.step(.02)
    wet = cmd(p, OP_WET_ZONES, {'mask': 1, 'ms': 2000, 'cal': 1})
    move = cmd(p, OP_MOVE_ABS, {'x_um': 900000, 'v_um_s': 25000, 'a_um_s2': 100000})
    p.step(.02); p.step(.02)
    return {'wet_accepted': wet['kind']==KIND_ACK, 'move_accepted':move['kind']==KIND_ACK,
            'state':p.state, 'velocity_mm_s':phys.v_mm_s, 'pump_flows':hw.pump_flows_mL_s}
observe('wet_then_move_interlock', wet_while_moving)

def deadlines():
    _, _, _, hw, p, _ = stack()
    ready(p); p.step(.02)
    cmd(p, OP_WET_ZONES, {'mask': 1, 'ms': 1, 'cal': 1})
    water = hw.reservoir_mL
    p.step(.02)
    return {'requested_pulse_ms':1, 'sim_step_ms':20, 'actual_pumped_mL':water-hw.reservoir_mL,
            'nominal_one_ms_mL':cfg.pump_nominal_mL_min/60/1000,
            'mask_after_step':p.cmd_wet_mask, 'reported_flow_after_step':hw.pump_flows_mL_s}
observe('action_deadline_overshoot', deadlines)

def frozen_encoder():
    _, _, phys, hw, p, _ = stack()
    ready(p); p.step(.02)
    original = hw.step
    def freeze(*args, **kwargs):
        original(*args, **kwargs)
        hw.as5600_estimated_um = -999999
    hw.step = freeze
    cmd(p, OP_MOVE_ABS, {'x_um': 100000, 'v_um_s': 25000, 'a_um_s2': 100000})
    seqs = 0
    for i in range(300):
        if i % 3 == 0: cmd(p, OP_KEEPALIVE)
        p.step(.02)
        if p.state == 'READY_HOMED': break
    return {'state':p.state, 'actual_mm':phys.x_mm, 'encoder_um':hw.as5600_estimated_um,
            'latched_faults':sorted(p.latched_faults), 'steps':i+1}
observe('motion_with_false_encoder', frozen_encoder)

def watchdog():
    _, _, phys, hw, p, _ = stack()
    # No WDI edges whatsoever; pure hardware must time out regardless of an injection flag.
    hw.step(phys, False, 0, False, 1.0)
    no_pulse = {'wd_health':hw.wd_health, 'wd_timer_ms':hw.wd_timer_ms}
    ready(p); hw.faults.watchdog_hang_at_s=0
    boot_ids=[]
    for _ in range(20):
        p.step(.02)
        boot_ids.append(p.boot_id)
    return {'hardware_after_1s_without_WDI':no_pulse, 'boot_ids_over_400ms':boot_ids,
            'uptime_after_resets_ms':p.uptime_ms, 'event_queue_length':len(p.event_queue)}
observe('watchdog_timebase_and_reset', watchdog)

def snapshot_poll():
    _, _, _, _, p, d = stack()
    bind(p)
    a=cmd(p, OP_STATUS, {'page':0}, lease=0)['payload']
    p.step(.05)
    b=cmd(p, OP_STATUS, {'page':0}, lease=0)['payload']
    d.boot_id=p.boot_id; d.session_id=p.session_id; d.seq=p.last_seq
    rec=d._poll_paginated_telemetry()
    nonzero=dict(rec, applied_wet_mask=7, applied_roller_rpm=25, device_uid=123, x_actual_um='bad')
    return {'page0_first_id':a['id'], 'page0_50ms_id':b['id'], 'first_up':a['up'], 'second_up':b['up'],
            'real_schema_const_values':{k:cfg.telemetry_schema['properties'][k] for k in ['applied_wet_mask','applied_roller_rpm']},
            'invalid_record_errors_from_validator':validate_telemetry_record(nonzero)}
observe('status_and_schema', snapshot_poll)

def foreign_page_merge():
    _, _, _, _, p, d = stack()
    bind(p); d.boot_id=p.boot_id; d.session_id=p.session_id; d.seq=p.last_seq
    original=d._send_cmd
    def corrupt_identity(op, payload, lease_ms=180):
        resp=original(op,payload,lease_ms)
        resp['boot']=9988; resp['session']=9999; resp['sequence']=0
        resp['payload']['up']=payload['page']*1000
        return resp
    d._send_cmd=corrupt_identity
    rec=d._poll_paginated_telemetry()
    return {'merged_foreign_headers_and_mismatched_uptimes':rec is not None,
            'stored_boot':rec['boot_id'] if rec else None}
observe('telemetry_identity_merge', foreign_page_merge)

def cache_restart():
    _, env, phys, hw, p, d=stack()
    bind(p); d.boot_id=p.boot_id; d.session_id=p.session_id; d.seq=p.last_seq
    cache=OUT/'probe_offline.jsonl'
    d.cache_path=cache; d.network_outage=True
    d._poll_paginated_telemetry()
    bytes_before=cache.stat().st_size
    delivered=[]
    restarted=EdgeDaemon(cfg,p,d.camera,d.vision,env,telemetry_callback=delivered.append,cache_path=cache)
    restarted.boot_id=p.boot_id; restarted.session_id=p.session_id; restarted.seq=p.last_seq
    restarted._poll_paginated_telemetry()
    result={'cache_bytes':bytes_before, 'restarted_offline_buffer_length':len(restarted.offline_buffer),
            'replayed_count':restarted.metrics.replayed_telemetry_count,'published_count':len(delivered),
            'old_cache_still_exists':cache.exists()}
    cache.unlink(missing_ok=True)
    return result
observe('disk_cache_restart', cache_restart)

def reinspection_abstention():
    _, _, _, hw, p, d=stack()
    ready(p); hw.water_ok=True
    from simulation.edge.vision import VisionReport, DetectionBox
    rep=VisionReport(1,20,.1,.9,.5,0,True,True,'WET_AND_DRY_CLEAN',1,
                     [(300,1)],[DetectionBox(300,0,320,30,'stubborn_bio',.9,0)])
    d.fsm_state='REINSPECTION'; d._pass_index=1; d._max_passes=2
    d._run_vision_inspection=lambda: setattr(d,'last_vision',rep)
    d.step()
    return {'report_abstain':rep.abstain, 'fsm_after_reinspection':d.fsm_state,
            'pending_wet_stations':d._wet_stations_queue}
observe('abstention_on_reinspection', reinspection_abstention)

def vision_independence():
    _, env, phys, _, _, d=stack()
    env.reset(uniform_dust=.75, dust_noise=0)
    rgb=d.camera.capture(env,phys)
    before=d.vision.inspect(rgb,15,100).to_dict()
    env.reset(uniform_dust=0)
    after=d.vision.inspect(rgb,15,100).to_dict()
    before.pop('inference_latency_ms'); after.pop('inference_latency_ms')
    return {'image_dtype':str(rgb.dtype),'image_shape':list(rgb.shape),
            'same_fixed_pixels_after_ground_truth_change':before==after,
            'estimated_dust_level':after['estimated_dust_level']}
observe('vision_fixed_image_no_ground_truth', vision_independence)

def failed_serial_supervision():
    _, _, _, _, p,d=stack()
    ready(p); d.boot_id=p.boot_id; d.session_id=p.session_id; d.seq=p.last_seq
    p.state='READY_HOMED'; d.fsm_state='DRY_CLEANING'; d._dry_subphase='START_PASS'
    d.serial.disconnected=True
    d.step(); first=d._dry_subphase
    d.step(); second=d._dry_subphase
    return {'pico_state':p.state,'subphase_after_failed_commands':first,
            'subphase_next_tick':second,'daemon_state':d.fsm_state,'commands':d.metrics.command_count}
observe('ignored_command_failures',failed_serial_supervision)

def meshes():
    results={}
    for path in sorted((ROOT/'simulation/cad_assets/meshes').glob('*.obj')):
        vertices=[]; faces=[]
        for line in path.read_text().splitlines():
            if line.startswith('v '): vertices.append([float(x) for x in line.split()[1:]])
            if line.startswith('f '): faces.append([int(x)-1 for x in line.split()[1:]])
        v=np.array(vertices); f=np.array(faces)
        edges=Counter(tuple(sorted((int(a),int(b)))) for tri in f for a,b in zip(tri,np.roll(tri,-1)))
        parent=list(range(len(v)))
        def find(a):
            while parent[a]!=a:
                parent[a]=parent[parent[a]]; a=parent[a]
            return a
        for a,b in edges: parent[find(a)]=find(b)
        comp_count=len({find(i) for i in range(len(v))})
        area=np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)
        stl=path.with_suffix('.stl').read_bytes(); n=struct.unpack('<I',stl[80:84])[0]
        stl_v=np.array([struct.unpack('<12fH',stl[84+50*i:134+50*i])[3:12] for i in range(n)]).reshape(-1,3)
        results[path.stem]={'vertices':len(v),'triangles':len(f),'components':comp_count,
                            'all_index_edges_two_incident_faces':all(n==2 for n in edges.values()),
                            'degenerate_triangles':int(np.sum(area<1e-12)),
                            'min_m':v.min(axis=0).tolist(),'max_m':v.max(axis=0).tolist(),
                            'stl_triangle_count':n,'stl_size_valid':len(stl)==84+50*n,
                            'obj_stl_triangle_max_delta_m':float(np.max(np.abs(v[f].reshape(-1,3)-stl_v)))}
    v,f=_make_box_mesh([0,0,0],[1,1,1],scale=1)
    results['verifier_accepts_duplicated_box_faces']=verify_watertight(v,np.vstack([f,f]))
    return results
observe('independent_mesh_checks', meshes)

def parameter_fidelity():
    expected={k:getattr(cfg,k) for k in ['travel_mm','cleaning_width_mm','rail_length_mm','home_absolute_x_mm',
              'belt_spacing_mm','lead_mm_rev','sync_shaft_diameter_mm','sync_shaft_length_mm','head_pivot_arm_mm',
              'applicator_x_offset_mm','low_water_reserve_mL','command_lease_ms','external_watchdog_max_ms']}
    phys=GantryPhysics3D(cfg); phys.reset(100); phys.step(25,25,True,True,.02)
    expected['emitters_y_mm']=cfg.emitters_y_mm
    expected['forward_contact_N']=phys.normal_contact_N
    expected['baseline_forward_shear_upper_N']=cfg.calculations['contact']['contact_with_shear_nominal_upper_N']
    expected['microstep_counter_velocity_test']={'physical_mm':phys.x_mm-100,
         'step_count_mm':(phys.step_count_commanded-round(100/.01875))*.01875}
    return expected
observe('parameter_fidelity',parameter_fidelity)

def real_http():
    server,orch=create_server(port=0,initial_scenario='SCN-A02')
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    url='http://127.0.0.1:'+str(server.server_port)
    def get(path):
        with urllib.request.urlopen(url+path,timeout=5) as r: return r.status,r.read()
    def post(path,body):
        request=urllib.request.Request(url+path,json.dumps(body).encode(),{'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=5) as r: return json.loads(r.read())
    try:
        html_status,html=get('/')
        assets={}
        for path in ['/static/app.js','/static/styles.css','/cad_assets/cad_scene_manifest.json','/cad_assets/meshes/moving_bridge.obj']:
            status,content=get(path); assets[path]={'status':status,'bytes':len(content)}
        post('/api/control/start',{})
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            state=json.loads(get('/api/state')[1])
            if state['db_records']>0: break
            time.sleep(.05)
        t0=time.perf_counter(); estop=post('/api/control/estop',{}); elapsed=(time.perf_counter()-t0)*1000
        after=json.loads(get('/api/state')[1])
        fleet=json.loads(get('/api/fleet')[1])
        records=json.loads(get('/api/telemetry')[1])['records']
        return {'transport':'real loopback TCP socket','html_status':html_status,'assets':assets,
                'mqtt_published':state['mqtt_published'],'sqlite_records':state['db_records'],
                'estop_response_wall_ms':elapsed,'estop':estop,'state_after_estop':after['fsm_state'],
                'k1_after_estop':after['hardware']['k1_energized'],
                'fleet_units':len(fleet['units']), 'fleet_entries_without_synthetic_flag':sum('synthetic' not in u for u in fleet['units']),
                'records_returned':len(records)}
    finally:
        orch.stop_background_loop(); server.shutdown(); server.server_close(); thread.join(2)
        orch.repo.conn.close()
observe('real_http_integration', real_http)

def catalogue_summary():
    r=json.loads((ROOT/'simulation/reports/simulation_verification_report.json').read_text())
    return {x['scenario_id']:{'passed':x['passed'],'fsm':x['final_fsm_state'],'duration_s':x['sim_duration_s'],
        'passes':x['daemon_metrics']['passes_completed'],'stubborn_removed_pct':x['env_metrics']['stubborn_removed_pct'],
        'overall_removed_pct':x['env_metrics']['overall_removed_pct'],'k1':x['hw_snapshot']['k1_energized'],
        'faults':x['latched_faults'],'extra':x['extra']} for x in r['scenarios']}
observe('scenario_details',catalogue_summary)

(OUT/'adversarial_results.json').write_text(json.dumps(observations,indent=2,default=str),'utf-8')
errors=[k for k,v in observations.items() if isinstance(v,dict) and 'probe_error' in v]
print('PROBE_ERRORS='+json.dumps(errors))
raise SystemExit(bool(errors))
