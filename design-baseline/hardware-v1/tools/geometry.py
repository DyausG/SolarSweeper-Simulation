"""HW-V1-A full-frame datum/envelope model, not supplier solids or production CAD."""
from pathlib import Path
import json,math
R=Path(__file__).resolve().parents[1]
def model():
    p={k:v['value'] for k,v in json.loads((R/'parameters.json').read_text(encoding='utf-8'))['parameters'].items()}
    parts=[]
    def box(id,lo,hi,group='fixed',note='Selected rectangular envelope, not actual slotted section'):
        parts.append(dict(id=id,kind='box',lo=lo,hi=hi,group=group,note=note))
    def cyl(id,x,z,r,y0,y1,group='moving',note='Controlled envelope; delivered component geometry held'):
        parts.append(dict(id=id,kind='cylinder_Y',x=x,z=z,r=r,y0=y0,y1=y1,group=group,note=note))
    for side in [-1,1]:
        y=side*410
        box(f'base_{side}',[0,y-10,-320],[1500,y+10,-280])
        box(f'shelf_base_{side}',[1500,y-10,-320],[1760,y+10,-280])
        for x in [0,750,1500,1760]:box(f'leg_{side}_{x}',[x-10,y-20,-280],[x+10,y+20,-100])
    for x,w in [(0,920),(750,1000),(1500,920),(1760,920)]:box(f'cross_{x}',[x-10,-w/2,-100],[x+10,w/2,-60])
    for side in [-1,1]:
        y=side*390
        box(f'rail_{side}',[0,y-10,80],[1500,y+10,120])
        for x in [0,750,1500]:
            a,b=sorted([side*440,side*460]);box(f'side_riser_{side}_{x}',[x-20,a,-60],[x+20,b,100])
            a,b=sorted([side*400,side*450]);box(f'rail_arm_{side}_{x}',[x-20,a,100],[x+20,b,106])
            a,b=sorted([side*400,side*406]);box(f'rail_face_{side}_{x}',[x-20,a,83],[x+20,b,117],note='Two side-web slot mounts; supplier template/fasteners HOLD')
        y=side*480;box(f'camera_post_{side}',[740,y-20,-60],[760,y+20,1200])
    box('camera_upper',[740,-500,1200],[760,500,1240])
    box('dry_enclosure',[1505,-420,-40],[1755,-120,80],note='Nominal purchased enclosure250X x300Y x120Z; exact feet/glands HOLD')
    box('battery_envelope',[1530,-110,-40],[1681,-45,59],note='GP1272 nominal envelope; restraint and terminal cover required')
    box('utility_tray_envelope',[1510,0,-200],[1750,360,-165],note='Containment envelope only; must measure >=2.2L; reservoir itself NOT modelled')
    # Dynamic geometry is expressed relative to carriage/roller centre X=0.
    box('bridge',[-10,-430,130],[10,430,170],'moving')
    for side in [-1,1]:
        ya,yb=sorted([side*410,side*430]);box(f'belt_drop_{side}',[-3,ya,60+30/math.pi],[3,yb,124],'moving',note='6mm x20mm drop arm;actual bridge/flange fastening HOLD')
        ya,yb=sorted([side*390,side*430]);box(f'belt_drop_flange_{side}',[-10,ya,124],[10,yb,130],'moving')
        y=side*375
        box(f'cart_left_{side}',[-100,y-2,55],[-12,y+2,145],'moving')
        box(f'cart_right_{side}',[12,y-2,55],[100,y+2,145],'moving')
        box(f'cart_lower_{side}',[-12,y-2,55],[12,y+2,128],'moving',note='24mm central bridge-clearance notch; no axle drill template')
        for x in [-65,65]:
            for z in [68,132]:cyl(f'wheel_envelope_{side}_{x}_{z}',x,z,12,side*390-6,side*390+6,note='Maximum24OD/12wide planning wheel envelope; actual engagement/vendor offsets HOLD')
        y=side*350;box(f'fixed_drop_{side}',[40,y-1.5,10],[85,y+1.5,180],'moving')
        y=side*335
        if side==-1:
            box('head_left_lower',[-20,y-1.5,10],[22,y+1.5,63],'head')
            box('head_left_right',[22,y-1.5,10],[80,y+1.5,100],'head')
        else:box('head_right',[-20,y-1.5,10],[80,y+1.5,100],'head')
    cyl('roller',0,24,25,-315,315,'head',note='Approximate50OD pile, no claim of actual contact geometry')
    cyl('roller_motor_body',0,p['roller_motor_axis_z_mm'],20,-345,-245,'head',note='40ODx100 max purchase envelope, body inboard; NOT manufacturer dimensions')
    return p,parts
def checks(p):
    a=p['head_pivot_arm_mm'];theta=-math.asin(p['roller_manual_lift_mm']/a)
    # Exact planar rigid-head motion for motor axis at manual lift.
    dx=-a;dz=p['roller_motor_axis_z_mm']-p['roller_axis_z_mm']
    mz=p['roller_axis_z_mm']+dx*math.sin(theta)+dz*math.cos(theta)
    values={
      'post_to_bridge_lateral_mm':p['camera_post_spacing_mm']/2-20-p['bridge_length_mm']/2,
      'belt_to_side_riser_mm':p['rail_side_riser_y_mm']-10-(p['belt_spacing_mm']/2+p['belt_width_mm']/2),
      'moving_guide_to_crossmember_vertical_mm':55-(p['support_crossmember_centre_z_mm']+20),
      'cleaning_plane_to_crossmember_mm':-(p['support_crossmember_centre_z_mm']+20),
      'moving_to_fixed_head_plate_face_gap_mm':p['fixed_pivot_plate_y_mm']-335-3,
      'motor_body_to_rail_inboard_mm':-345-(-380),
      'motor_to_bridge_at10mm_lift_mm':(p['bridge_centre_z_mm']-20)-(mz+20),
      'motor_to_notch_floor_mm':p['roller_motor_axis_z_mm']-20-63,
      'carriage_notch_side_mm':12-10,'carriage_notch_bottom_mm':130-128,
      'camera_lens_drop_mm':p['camera_post_bottom_z_mm']+p['camera_post_length_mm']-p['camera_height_mm'],
      'reservoir_water_below_outlet_min_mm':p['applicator_outlet_z_mm']-p['reservoir_working_level_max_z_mm'],
      'capture_to_wheel_longitudinal_mm':p['capture_station_mm']-8-(65+12),
      'manual_lift_sleeve_clearance_nominal_mm':p['roller_axis_z_mm']+p['roller_manual_lift_mm']-p['roller_finished_OD_mm']/2,
      'reference_module':'NOT_MODELLED_UNIDENTIFIED',
      'physical_validation':'NOT RUN'}
    limits={'post_to_bridge_lateral_mm':20,'belt_to_side_riser_mm':10,'moving_guide_to_crossmember_vertical_mm':10,'cleaning_plane_to_crossmember_mm':50,'moving_to_fixed_head_plate_face_gap_mm':5,'motor_body_to_rail_inboard_mm':10,'motor_to_bridge_at10mm_lift_mm':5,'motor_to_notch_floor_mm':2,'carriage_notch_side_mm':2,'carriage_notch_bottom_mm':2,'reservoir_water_below_outlet_min_mm':50,'capture_to_wheel_longitudinal_mm':5}
    return {'values':values,'checks':[{'name':k,'value':values[k],'minimum':v,'pass':values[k]>=v-1e-8} for k,v in limits.items()],'limitations':'Envelope checks only, at selected purchase bounds. Not supplier-solid interference, profile fit, as-built clearance or actual-module fit.'}
def faces(o,travel=750,lift=False):
    if o['kind']=='box':
        x0,y0,z0=o['lo'];x1,y1,z1=o['hi'];v=[[x,y,z] for x,y,z in [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]]
        idx=[(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]
    else:
        n=24;v=[]
        for y in [o['y0'],o['y1']]:
            v += [[o['x']+o['r']*math.cos(2*math.pi*i/n),y,o['z']+o['r']*math.sin(2*math.pi*i/n)] for i in range(n)]
        idx=[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
        for j in [0,n]:idx += [(j,j+i,j+i+1,j+i+1) for i in range(1,n-1)]
    if o['group'] in ['moving','head']:
        if o['group']=='head' and lift:
            t=-math.asin(10/60)
            v=[[60+(x-60)*math.cos(t)-(z-24)*math.sin(t),y,24+(x-60)*math.sin(t)+(z-24)*math.cos(t)] for x,y,z in v]
        v=[[x+travel,y,z] for x,y,z in v]
    return [[v[i] for i in q] for q in idx]
def main():
    p,parts=model();out=R/'cad';out.mkdir(exist_ok=True)
    meta={'architecture':'HW-V1-A','change':'EC01','units':'mm','scope':'DATUM_AND_PURCHASE_ENVELOPES_NOT_PRODUCTION_CAD','module':None,'dynamic_X_absolute':[150,1350],'parts':parts,'not_modelled':['Actual V-profile/wheel contact surfaces','Bolts/gussets/final capture lip contours','Belt routing/clamps and selected vendor shaft supports','Bracing end templates','Actual reservoir and PV module'],'limitations':'This model closes selected datum/envelope conflicts, not native-solid assembly or manufacturing release.'}
    (out/'assembly-envelopes.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    # AutoCAD-compatible ASCII DXF with 3DFACE envelopes, head pinned10mm up.
    lines=['0','SECTION','2','HEADER','9','$ACADVER','1','AC1015','9','$INSUNITS','70','4','0','ENDSEC','0','SECTION','2','TABLES','0','TABLE','2','LTYPE','70','1','0','LTYPE','2','CONTINUOUS','70','0','3','Solid line','72','65','73','0','40','0.0','0','ENDTAB','0','TABLE','2','LAYER','70',str(len(parts))]
    for o in parts:lines += ['0','LAYER','2',o['id'],'70','0','62','7','6','CONTINUOUS']
    lines+=['0','ENDTAB','0','ENDSEC','0','SECTION','2','ENTITIES']
    nf=0
    for o in parts:
        for f in faces(o,lift=True):
            lines += ['0','3DFACE','100','AcDbEntity','8',o['id'],'100','AcDbFace'];nf+=1
            for i,(x,y,z) in enumerate(f):lines += [str(10+i),f'{x:.6f}',str(20+i),f'{y:.6f}',str(30+i),f'{z:.6f}']
    lines += ['0','ENDSEC','0','EOF'];(out/'HW-V1-A-EC01-envelopes.dxf').write_text('\n'.join(lines)+'\n',encoding='ascii')
    report=checks(p);report['parts']=len(parts);report['dxf_faces']=nf
    (out/'geometry-checks.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'parts':len(parts),'faces':nf,'clearance_checks':len(report['checks']),'failed':[v['name'] for v in report['checks'] if not v['pass']]}))
if __name__=='__main__':main()
