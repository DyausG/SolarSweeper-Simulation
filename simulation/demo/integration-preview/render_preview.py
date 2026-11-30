"""Render a mentor preview from an actual SCN-A03 run, with an editorial camera rig."""
from __future__ import annotations

import argparse
import base64
from bisect import bisect_right
import io
import json
from math import cos, sin
from pathlib import Path
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from simulation.cloud.broker_backend import DigitalTwinOrchestrator

W, H = 1920, 1080
DURATION = 88
FPS = 24
BG, CARD, EDGE = '#0a1421', '#101f31', '#25415a'
WHITE, SOFT, MINT, AMBER = '#f1f7ff', '#9ab1c9', '#69ebcb', '#ffd279'


def font(size, bold=False):
    fonts = Path('C:/Windows/Fonts')
    path = fonts / ('segoeuib.ttf' if bold else 'segoeui.ttf')
    return ImageFont.truetype(str(path), size) if path.exists() else ImageFont.load_default(size=size)


FONT = {(n, b): font(n, b) for n in (17, 19, 21, 23, 27, 30, 38, 48, 65) for b in (False, True)}


def label(draw, pos, word, size=21, color=WHITE, bold=False):
    draw.text(pos, word, font=FONT[size, bold], fill=color)


def mesh(path):
    v, f = [], []
    for row in path.read_text().splitlines():
        fields = row.split()
        if not fields:
            continue
        if fields[0] == 'v':
            v.append(tuple(map(float, fields[1:4])))
        if fields[0] == 'f':
            indices = [int(field.split('/')[0]) - 1 for field in fields[1:]]
            f.extend([indices[0], indices[i], indices[i+1]] for i in range(1, len(indices)-1))
    return np.array(v)[f]


def box(center, size):
    corners = np.array([[x,y,z] for z in (-1,1) for y in (-1,1) for x in (-1,1)])
    corners = corners * np.asarray(size) / 2 + center
    return corners[[[0,2,3],[0,3,1],[4,5,7],[4,7,6],[0,1,5],[0,5,4],
                    [2,6,7],[2,7,3],[0,4,6],[0,6,2],[1,3,7],[1,7,5]]]


def ry(a):
    return np.array([[cos(a),0,sin(a)],[0,1,0],[-sin(a),0,cos(a)]])


def sample_run():
    print('Capturing SCN-A03 at 5 Hz', flush=True)
    rig = DigitalTwinOrchestrator('SCN-A03')
    inspection = [None]
    inspect = rig.daemon.vision.inspect

    def capture_inspection(frame, x, uptime):
        report = inspect(frame, x, uptime)
        inspection[0] = (Image.fromarray(frame.copy()), report.to_dict())
        return report

    rig.daemon.vision.inspect = capture_inspection
    first = Image.open(io.BytesIO(base64.b64decode(rig.daemon.last_camera_b64.split(',', 1)[1]))).convert('RGB')
    frames = []
    def keep(t, rgb):
        data = rig.get_state_payload(False)
        fields = ('physics','hardware','environment','fsm_state','pico_state','cmd_wet_mask','stop_status','settling')
        frames.append((t, {k:data[k] for k in fields}, rgb.copy(),
                       (rig.env.dust_grid[::2,::2].T.copy(), rig.env.stubborn_grid[::2,::2].T.copy(),
                        rig.env.water_grid[::2,::2].T.copy()), inspection[0]))
    keep(0, first)
    rig.start()
    terminal = None
    for tick in range(8500):
        rig.step_once(0.02)
        if tick % 10 == 9:
            rgb = Image.open(io.BytesIO(base64.b64decode(rig.daemon.last_camera_b64.split(',', 1)[1]))).convert('RGB')
            keep((tick+1)*.02, rgb)
        if terminal is None and rig.daemon.fsm_state in ('COMPLETED','ERROR','EMERGENCY_STOP'):
            terminal = (tick+1)*.02
        if terminal is not None and (tick+1)*.02 >= terminal + 2:
            break
    if frames[-1][1]['fsm_state'] != 'COMPLETED' or not frames[-1][1]['stop_status']['outputs_confirmed']:
        raise RuntimeError('Expected completed SCN-A03 and confirmed actuator disable')
    camera = rig.daemon.camera
    alignment = (camera.x_min_world, camera.x_max_world, camera.y_min_world, camera.y_max_world)
    rig.repo.conn.close()
    return frames, alignment


CAD = ROOT/'simulation/cad_assets'
MANIFEST = json.loads((CAD/'cad_scene_manifest.json').read_text())
PARTS = {k: mesh(CAD/v['mesh']) for k,v in MANIFEST['parts'].items()}
COLORS = {
    'fixed_frame': (125,153,177), 'solar_panel': (43,80,120), 'sync_shaft': (139,164,181),
    'moving_bridge': (184,212,229), 'cleaning_head': (109,137,157),
    'roller_brush': (245,173,60), 'applicator_bar': (47,184,198),
}
RIG = [(box([.75,.62,.55],[.029,.029,1.13]),(96,125,152)),
       (box([.75,.31,1.12],[.028,.64,.025]),(96,125,152)),
       (box([.75,0,1.092],[.111,.083,.05]),(74,119,150)),
       (box([.75,0,1.06],[.055,.051,.02]),(42,174,174))]
PANEL = np.array([[.15,-.315,.001],[1.35,-.315,.001],[1.35,.315,.001],[.15,.315,.001]])


def scene(frame, data, grids, t):
    # Time the cinema camera independently of simulator observables.
    intro = 6.5 <= t < 13
    detail = 34 < t < 46
    az = 0.87 + .22 * sin(t*.13) + (.35 if detail else 0)
    focus = np.array([.75,0,.03])
    radius, alt = (1.76,.95)
    if intro:
        focus = np.array([.75,.08,.47])
        radius, alt = 2.38, 1.06
    elif detail:
        blend = min(1,(t-34)/2,(46-t)/2)
        focus[0] = .75 * (1-blend) + (.15 + data['physics']['x_mm']/1000)*blend
        radius -= .47*blend
        alt -= .45*blend
    eye = focus + [radius*cos(az),-radius*sin(az),alt]
    view = focus-eye
    view /= np.linalg.norm(view)
    right = np.cross(view,[0,0,1]); right /= np.linalg.norm(right)
    up = np.cross(right,view)
    view_matrix = np.stack((right,up,view),axis=1)

    def project(p):
        q = (p-eye)@view_matrix
        return np.stack((608+1120*q[...,0]/q[...,2], 390-1120*q[...,1]/q[...,2]),axis=-1), q[...,2]

    img = Image.new('RGB',(1216,775),'#112337')
    d = ImageDraw.Draw(img)
    for i in np.arange(-1.0,2.6,.125):
        q,_ = project(np.array([[i,-.95,-.14],[i,.95,-.14]]))
        d.line([tuple(x) for x in q],fill='#192f44',width=1)
    for j in np.arange(-.95,1,.125):
        q,_ = project(np.array([[-.9,j,-.14],[2.4,j,-.14]]))
        d.line([tuple(x) for x in q],fill='#192f44',width=1)
    ph = data['physics']
    x = .15 + ph['x_mm'] / 1000
    pivot = np.array(MANIFEST['head_pivot_local_m']) + [x,0,0]
    angle = ry(np.deg2rad(ph['head_pivot_deg']))
    tris, colors = [], []
    def part(v, color):
        normal = np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])
        length = np.linalg.norm(normal,axis=1)
        normal /= np.maximum(length[:,None],1e-10)
        front = (normal * (eye-v[:,0])).sum(axis=1) > 0
        shade = .58 + .38 * np.maximum(0, normal @ np.array([-.42,-.28,.86]))
        tris.append(v[front])
        colors.append((np.asarray(color) * shade[front,None]).astype(int))
    for name,v in PARTS.items():
        # The textured plane replaces the opaque simplified panel mesh.
        if name == 'solar_panel':
            continue
        if name == 'sync_shaft':
            v = v + MANIFEST['sync_shaft_world_m']
        elif name in ('moving_bridge','applicator_bar'):
            v = v + [x,0,0]
        elif name == 'cleaning_head':
            v = v@angle.T + pivot
        elif name == 'roller_brush':
            v = (v@ry(ph['roller_angle_rad']).T + MANIFEST['roller_offset_from_pivot_m'])@angle.T + pivot
        part(v,COLORS[name])
    for y in (-.325,.325):
        part(box([.75,y,-.006],[1.238,.018,.016]),(126,151,174))
    for end in (.13,1.37):
        part(box([end,0,-.006],[.019,.668,.016]),(126,151,174))
    # Add animated roller markings to reveal rotation on an otherwise symmetric mesh.
    for mark in range(5):
        theta = ph['roller_angle_rad'] + 2*np.pi*mark/5
        radius_b = .0246
        c = np.array([[radius_b*sin(a),y,radius_b*cos(a)] for a,y in
                      ((theta,-.300),(theta,.300),(theta+.12,.300),(theta+.12,-.300))])
        v = (c[[[0,2,1],[0,3,2]]] + MANIFEST['roller_offset_from_pivot_m'])@angle.T + pivot
        part(v,(131,79,34))
    if intro:
        for v,col in RIG:
            part(v,col)
    verts, rgb = np.concatenate(tris), np.concatenate(colors)
    p, z = project(verts)
    depths = z.mean(axis=1)
    order = np.argsort(-depths)
    # A polygon-mapped panel texture uses the actual soil and water fields.
    c,_ = project(PANEL)
    mask = Image.new('L',img.size)
    ImageDraw.Draw(mask).polygon([tuple(k) for k in c],fill=255)
    soil, deposit, water = grids
    row, col = np.indices(soil.shape)
    lines = (col % 12 == 0) | (row % 10 == 0)
    cell = np.zeros((*soil.shape,3),np.float32) + np.array([25,54,97])
    cell += ((col % 12)/11*12)[...,None]
    cell[lines] = (91,125,154)
    mix = np.clip(soil*.76,0,.74)[...,None]
    cell = cell*(1-mix)+np.array([175,144,99])*mix
    patch = np.clip(deposit*.76,0,.75)[...,None]
    cell = cell*(1-patch)+np.array([177,96,45])*patch
    cell += np.clip(water*5800,0,1)[...,None]*np.array([2,30,41])
    tex = Image.fromarray(np.clip(cell,0,255).astype('uint8')).resize((480,252),Image.Resampling.BILINEAR)
    system, targets = [], []
    for (a,b),(u,v) in zip(c, ((0,0),(479,0),(479,251),(0,251))):
        system.extend(([a,b,1,0,0,0,-u*a,-u*b],[0,0,0,a,b,1,-v*a,-v*b]))
        targets.extend((u,v))
    tex = tex.transform(img.size,Image.Transform.PERSPECTIVE,np.linalg.solve(system,targets),Image.Resampling.BILINEAR)
    for k in order:
        if verts[k,:,2].max() <= .001:
            d.polygon([tuple(q) for q in p[k]],fill=tuple(rgb[k]))
    img.paste(tex,(0,0),mask)
    for k in order:
        if verts[k,:,2].max() > .001:
            d.polygon([tuple(q) for q in p[k]],fill=tuple(rgb[k]))
    if intro:
        cam, _ = project(np.array([.75,0,1.06]))
        for q in c:
            d.line([tuple(cam),tuple(q)],fill='#66c8d5',width=2)
        d.line([*map(tuple,c),tuple(c[0])],fill='#66c8d5',width=2)
        label(d,(28,676),'Provisional overhead camera',27,WHITE,True)
        label(d,(29,714),'Sightlines show the inspection area',19,SOFT)
    if data['cmd_wet_mask']:
        for zone in range(3):
            if data['hardware']['pump_flows_mL_s'][zone] <= 0:
                continue
            for n in range(6):
                yy = -.315 + zone*.21 + (n+.5)*.035
                z0 = .044 - (n*.011 + t*.24) % .04
                pdrop,_ = project(np.array([[x+.035,yy,z0],[x+.035,yy,max(.002,z0-.013)]]))
                d.line([tuple(q) for q in pdrop],fill='#70e9ff',width=3)
    frame.paste(img,(43,182))


def camera_card(frame, raw, report, align, just_inspection, enlarged=False):
    xx, yy, ww = (275,175,1370) if enlarged else (1293,238,582)
    hh = round(ww*raw.height/raw.width)
    im = raw.resize((ww,hh),Image.Resampling.BILINEAR)
    d = ImageDraw.Draw(im)
    if report:
        x0,x1,y0,y1 = align
        for box_ in report['detections']:
            x = [(box_[f'x{i}_mm']+150-x0)/(x1-x0)*ww for i in (0,1)]
            y = [(box_[f'y{i}_mm']-315-y0)/(y1-y0)*hh for i in (0,1)]
            d.rectangle((min(x),min(y),max(x),max(y)),outline=AMBER,width=4)
            d.rounded_rectangle((min(x),min(y)-28,min(x)+133,min(y)+1),radius=3,fill='#332913')
            label(d,(min(x)+6,min(y)-26),f'Zone {box_["zone"]} deposit',17,AMBER,True)
    frame.paste(im,(xx,yy))
    d = ImageDraw.Draw(frame)
    if enlarged:
        label(d,(xx+22,yy+14),'SYNTHETIC CAMERA VIEW',23,WHITE,True)
    else:
        label(d,(xx,yy+hh+8),f'Heuristic inspection  ·  {report["timestamp_ms"]/1000:.1f} sim s' if just_inspection else
              'Simulated camera frames',17,SOFT)


def render(samples, alignment, t):
    # A deterministic edit: hold the camera introduction, slow the dose, then compress long traverses.
    times = [f[0] for f in samples]
    wet = [s[0] for s in samples if any(s[1]['hardware']['pump_flows_mL_s'])]
    first_wet, last_wet = wet[0],wet[-1]
    last = times[-1]
    timeline = [(0,0),(18,0),(25,8),(34,first_wet-.4),(44,last_wet+.4),
                (71,last-3.4),(76,last-1.8),(88,last)]
    sim = float(np.interp(t,*zip(*timeline)))
    i = max(0,min(len(samples)-1,bisect_right(times,sim)-1))
    _,s,rgb,grids,inspection = samples[i]
    if i+1<len(samples):
        frac=(sim-times[i])/(times[i+1]-times[i])
        s={**s,'physics':{**s['physics']}}
        for k in ('x_mm','roller_angle_rad','shaft_angle_rad'):
            s['physics'][k] = s['physics'][k]*(1-frac) + samples[i+1][1]['physics'][k]*frac
    phase = ('Overview' if t<6.5 else 'Camera placement' if t<13 else 'Camera viewpoint' if t<18 else
             'Start and home' if t<25 else 'Inspect and position' if t<34 else 'Zone B dose' if t<44 else
             'Brush traverse and return' if t<71 else 'Inspect and complete' if t<78 else 'Stopped at home')
    image = Image.new('RGB',(W,H),BG)
    d = ImageDraw.Draw(image)
    label(d,(44,31),'SolarSweeper',48,WHITE,True)
    label(d,(47,95),'Simulation demonstration  /  HW-V1-A · EC01 gantry',23,SOFT)
    d.rounded_rectangle((1350,42,1876,100),radius=12,fill='#123733',outline='#245a50',width=2)
    label(d,(1373,55),'Recorded simulator run  ·  SCN-A03',27,MINT,True)
    d.line((44,149,1876,149),fill=EDGE,width=2)
    if 13<=t<18:
        camera_card(image,rgb,None,alignment,False,enlarged=True)
    else:
        scene(image,s,grids,t)
        d=ImageDraw.Draw(image)
        d.rounded_rectangle((1275,182,1895,957),radius=16,fill=CARD,outline=EDGE,width=2)
        label(d,(1294,195),'Inspection camera',27,WHITE,True)
        use_inspection = inspection is not None and (25<=t<34 or
            (71<=t<85 and inspection[1]['timestamp_ms']/1000 > last-5))
        if use_inspection:
            camera_card(image,inspection[0],inspection[1],alignment,True)
        else:
            camera_card(image,rgb,None,alignment,False)
        d=ImageDraw.Draw(image)
        label(d,(1294,622),'RUN STATUS',19,MINT,True)
        fsm = s['fsm_state'].replace('_',' ').title()
        if t<18:
            fsm='Ready to start'
        label(d,(1294,648),fsm,38,WHITE,True)
        data = s['environment']
        hw, ph = s['hardware'], s['physics']
        rows = [(f'{ph["x_mm"]:.0f} mm','Travel'),(f'{ph["roller_rpm"]:.0f} rpm','Brush'),
                (f'{data["water_delivered_mL"]:.2f} mL','Water delivered'),
                (f'{data["cleanliness_pct"]:.1f}%','Model cleanliness')]
        for ix,(value,name) in enumerate(rows):
            xx = 1294 + ix%2*290
            yy = 715 + ix//2*88
            label(d,(xx,yy),name,19,SOFT)
            label(d,(xx,yy+25),value,30,WHITE,True)
        if t>=78 and s['stop_status']['outputs_confirmed']:
            label(d,(1294,900),'Outputs off confirmed by virtual serial',19,MINT,True)
        elif 18<=t<21:
            label(d,(1294,900),'Start Cleaning  →  simulator start()',19,MINT,True)
        elif s['cmd_wet_mask']:
            label(d,(1294,900),'Dose applied to center strip (Zone B)',19,AMBER,True)
        elif use_inspection:
            result = {'WET_AND_DRY_CLEAN':'Targeted dose + brush pass','DRY_CLEAN':'Dry brush pass','ABSTAIN_CLEAN':'No repeat pass requested'}
            label(d,(1294,900),result.get(inspection[1]['recommended_action'],'Inspection complete'),19,MINT,True)
    d=ImageDraw.Draw(image)
    d.rounded_rectangle((43,972,1895,1040),radius=10,fill=CARD,outline=EDGE)
    label(d,(61,985),phase,27,MINT,True)
    label(d,(668,991),'Time compressed  ·  Provisional mount  ·  Heuristic vision',21,SOFT)
    label(d,(1668,989),f'SIM {sim:06.1f} s',23,WHITE,True)
    d.rectangle((43,1059,1895,1063),fill=EDGE)
    d.rectangle((43,1059,43+1852*t/DURATION,1063),fill=MINT)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--still', type=float, help='Render one frame at the supplied video time')
    parser.add_argument('--output',type=Path, default=HERE/'SolarSweeper_Simulation_Demo.mp4')
    args = parser.parse_args()
    samples, alignment = sample_run()
    print('Sim phases:', ', '.join(dict.fromkeys(s['fsm_state'] for _,s,*_ in samples)), flush=True)
    print('Final:', samples[-1][0], samples[-1][1]['environment'], flush=True)
    if args.still is not None:
        render(samples,alignment,args.still).save(args.output)
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    command = [imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-y',
               '-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}','-framerate',str(FPS),
               '-i','pipe:0','-an','-c:v','libx264','-threads','4','-preset','fast','-crf','17',
               '-pix_fmt','yuv420p','-movflags','+faststart',str(args.output)]
    result = subprocess.Popen(command,stdin=subprocess.PIPE)
    try:
        for n in range(DURATION*FPS):
            t=n/FPS
            picture=render(samples,alignment,t)
            result.stdin.write(picture.tobytes())
            if n%240 == 0:
                print(f'Rendered {t:.0f}/{DURATION} s',flush=True)
    finally:
        result.stdin.close()
        status=result.wait()
    if status:
        raise RuntimeError(f'FFmpeg exited with status {status}')


if __name__ == '__main__':
    main()
