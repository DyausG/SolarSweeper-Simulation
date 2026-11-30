"""Native MuJoCo compile/import and independent welded mesh/schema validation."""
from pathlib import Path
import json
import math
import sys
from collections import Counter
import numpy as np
import trimesh
import mujoco
import jsonschema

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
CAD=ROOT/'simulation/cad_assets'
result={'versions':{'python':sys.version,'mujoco':mujoco.__version__,'trimesh':trimesh.__version__}}
meshes={}
for path in sorted((CAD/'meshes').glob('*.stl')):
    m=trimesh.load(path,force='mesh')
    edges=Counter(tuple(sorted(map(int,e))) for face in m.faces for e in zip(face,np.roll(face,-1)))
    meshes[path.stem]={'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),
                       'is_volume':bool(m.is_volume),'welded_vertices':len(m.vertices),'faces':len(m.faces),
                       'edges_not_exactly_two_faces':sum(n!=2 for n in edges.values()),
                       'max_edge_incidence':max(edges.values()),'volume_m3':float(m.volume)}
result['welded_stl_meshes']=meshes

for name in ['solarsweeper_mjcf.xml','solarsweeper.urdf']:
    try:
        model=mujoco.MjModel.from_xml_path(str(CAD/name))
        data=mujoco.MjData(model)
        mujoco.mj_forward(model,data)
        info={'compiled':True,'nq':model.nq,'nv':model.nv,'neq':model.neq,'ngeom':model.ngeom,
              'body_masses_kg':{mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_BODY,i):float(model.body_mass[i])
                                for i in range(model.nbody)}}
        if name.endswith('.xml'):
            xid=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,'x_slider')
            sid=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,'shaft_rot')
            hid=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,'head_lift')
            rid=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,'roller_brush')
            data.qpos[model.jnt_qposadr[xid]]=.5
            data.qpos[model.jnt_qposadr[hid]]=-math.asin(10/60)
            mujoco.mj_forward(model,data)
            info['roller_axis_z_mm_at_reported_lift_angle']=float(data.xpos[rid,2]*1000)
            info['shaft_angle_after_slider_moved_half_meter']=float(data.qpos[model.jnt_qposadr[sid]])
            info['x_encoder_expected_angle_rad']=.5/(.06/(2*math.pi))
            info['initial_contacts']=data.ncon
            mujoco.mj_resetData(model,data)
            for _ in range(250): mujoco.mj_step(model,data)
            info['after_half_second_at_zero_ctrl']={'qpos':data.qpos.tolist(),'finite':bool(np.isfinite(data.qpos).all()),
                                                     'contact_count':data.ncon,'warnings':data.warning.number.tolist()}
        result[name]=info
    except Exception as exc:
        result[name]={'compiled':False,'error':str(exc),'exception':type(exc).__name__}

# A read-only import adapter isolates MuJoCo's URDF path handling from URDF syntax.
try:
    text=(CAD/'solarsweeper.urdf').read_text()
    text=text.replace('<robot name="solarsweeper_hw_v1_a">',
        '<robot name="solarsweeper_hw_v1_a"><mujoco><compiler meshdir="'+CAD.as_posix()+'" strippath="false"/></mujoco>')
    adapted=mujoco.MjModel.from_xml_string(text)
    result['urdf_with_memory_only_mesh_path_adapter']={'compiled':True,'nq':adapted.nq,
        'body_masses_kg':{mujoco.mj_id2name(adapted,mujoco.mjtObj.mjOBJ_BODY,i):float(adapted.body_mass[i])
                          for i in range(adapted.nbody)}}
except Exception as exc:
    result['urdf_with_memory_only_mesh_path_adapter']={'compiled':False,'error':str(exc)}

schema=json.loads((ROOT/'design-baseline/hardware-v1/bench/telemetry-schema.json').read_text())
record={'schema_version':'ss.hw.v1.ec01','device_uid':'audit','boot_id':1,'session_id':77,'sample_id':1,
        'host_received_ns':1,'synthetic':True,'position_source':'drive_shaft','reference_valid':True,
        'x_actual_um':None,'faults':[],'applied_wet_mask':7,'applied_roller_rpm':25}
result['schema_nonzero_actuation_errors']=[{'path':list(e.path),'message':e.message}
                                         for e in jsonschema.Draft202012Validator(schema).iter_errors(record)]
(OUT/'engine_results.json').write_text(json.dumps(result,indent=2),'utf-8')
print(json.dumps(result,indent=2))
