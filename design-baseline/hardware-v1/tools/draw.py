"""Dimensioned engineering layouts: vector SVG + one A3 PDF. No native CAD is implied."""
import math,json,textwrap
from pathlib import Path
from html import escape
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from geometry import model,faces
R=Path(__file__).resolve().parents[1];D=R/'drawings'
FONT='Helvetica';BOLD='Helvetica-Bold'
if Path('C:/Windows/Fonts/arial.ttf').exists():
    pdfmetrics.registerFont(TTFont('SSArial','C:/Windows/Fonts/arial.ttf'))
    pdfmetrics.registerFont(TTFont('SSArialBold','C:/Windows/Fonts/arialbd.ttf'))
    FONT='SSArial';BOLD='SSArialBold'
NAVY='#142c42';TEAL='#087c83';ORANGE='#b45a15';GREY='#657586';LIGHT='#eaf1f5';GREEN='#cfebe2'
P={k:v['value'] for k,v in json.loads((R/'parameters.json').read_text())['parameters'].items()}
class Sheet:
    def __init__(self,c,n,title,subtitle):
        self.c=c;self.n=n;self.title=title;self.s=[]
        self.rect(8,8,404,281,stroke=NAVY)
        self.text(14,17,f'SOLARSWEEPER  /  D{n:02}  /  {title}',5,NAVY,True)
        self.text(14,24,subtitle,2.8,GREY)
        self.line(14,28,406,28,color=GREY)
        self.line(8,275,412,275,color=NAVY)
        self.text(14,281,'HW-V1-A / EC01 | 2026-11-01 | mm | ENGINEERING LAYOUT - NOT FOR FABRICATION',2.8,ORANGE,True)
        self.text(14,286,'HOLD = supplier or measurement input. Do not scale this drawing. Read linked specification and validation gates.',2.5,GREY)
        self.text(395,283,f'{n}/10',3,NAVY)
    def line(self,x1,y1,x2,y2,color=NAVY,w=.35,dash=False):
        c=self.c;c.setStrokeColor(color);c.setLineWidth(w*mm);c.setDash([2*mm,1*mm] if dash else [])
        c.line(x1*mm,(297-y1)*mm,x2*mm,(297-y2)*mm)
        self.s.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{w}"'+(' stroke-dasharray="2 1"' if dash else '')+'/>')
    def rect(self,x,y,w,h,fill=None,stroke=NAVY):
        c=self.c;c.setStrokeColor(stroke);c.setLineWidth(.3*mm);c.setDash([])
        if fill:c.setFillColor(fill)
        c.rect(x*mm,(297-y-h)*mm,w*mm,h*mm,stroke=1,fill=int(bool(fill)))
        self.s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill or "none"}" stroke="{stroke}" stroke-width="0.3"/>')
    def circ(self,x,y,r,fill=None,stroke=NAVY):
        c=self.c;c.setStrokeColor(stroke);c.setLineWidth(.3*mm);c.setDash([])
        if fill:c.setFillColor(fill)
        c.circle(x*mm,(297-y)*mm,r*mm,stroke=1,fill=int(bool(fill)))
        self.s.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill or "none"}" stroke="{stroke}" stroke-width="0.3"/>')
    def text(self,x,y,t,size=3,color=NAVY,bold=False):
        c=self.c;c.setFillColor(color);c.setFont(BOLD if bold else FONT,size*mm);c.drawString(x*mm,(297-y)*mm,t)
        self.s.append(f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}"'+(' font-weight="bold"' if bold else '')+f'>{escape(t)}</text>')
    def note(self,x,y,t,width=90,size=2.8,color=NAVY):
        words=t.split();line='';lines=[]
        for word in words:
            test=(line+' '+word).strip()
            if stringWidth(test,FONT,size*mm)>width*mm:
                lines.append(line);line=word
            else:line=test
        if line:lines.append(line)
        for i,l in enumerate(lines):self.text(x,y+i*size*1.5,l,size,color)
        return y+len(lines)*size*1.5
    def arrow(self,x1,y1,x2,y2,color=TEAL):
        self.line(x1,y1,x2,y2,color,.5);a=math.atan2(y2-y1,x2-x1)
        for b in [-.45,.45]:self.line(x2,y2,x2-3*math.cos(a+b),y2-3*math.sin(a+b),color,.5)
    def dh(self,x1,x2,y,label,fromy=None):
        if fromy is not None:
            self.line(x1,fromy,x1,y+2,GREY,.2);self.line(x2,fromy,x2,y+2,GREY,.2)
        self.line(x1,y,x2,y,GREY,.2)
        for x in [x1,x2]:self.line(x-1.5,y-1.5,x+1.5,y+1.5,GREY,.2)
        tw=stringWidth(label,FONT,2.8*mm)/mm
        self.rect((x1+x2-tw)/2-1,y-4.5,tw+2,4.3,'#ffffff','#ffffff');self.text((x1+x2-tw)/2,y-1,label,2.8)
    def dv(self,x,y1,y2,label):
        self.line(x,y1,x,y2,GREY,.2)
        for y in [y1,y2]:self.line(x-1.5,y-1.5,x+1.5,y+1.5,GREY,.2)
        self.text(x+3,(y1+y2)/2,label,2.8)
    def box(self,x,y,w,h,title,detail='',fill=LIGHT):
        self.rect(x,y,w,h,fill);self.text(x+3,y+6,title,3,NAVY,True)
        if detail:self.note(x+3,y+12,detail,w-6,2.6)
    def poly(self,points,fill=LIGHT):
        c=self.c;c.setFillColor(fill);c.setStrokeColor(GREY);c.setLineWidth(.1*mm);c.setDash([])
        p=c.beginPath();p.moveTo(points[0][0]*mm,(297-points[0][1])*mm)
        for x,y in points[1:]:p.lineTo(x*mm,(297-y)*mm)
        p.close();c.drawPath(p,fill=1,stroke=1)
        self.s.append('<polygon points="'+' '.join(f'{x:.3f},{y:.3f}' for x,y in points)+f'" fill="{fill}" stroke="{GREY}" stroke-width="0.1"/>')
    def finish(self):
        (D/f'D{self.n:02}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297">\n'+'\n'.join(self.s)+'\n</svg>',encoding='utf-8')
        self.c.showPage()
def assembly(c):
    s=Sheet(c,1,'GENERAL ARRANGEMENT','Plan projection; nominal layout at mid travel. Actual module outline/ROI is HOLD. X longitudinal, Y transverse, Z up.')
    X=lambda v:24+.16*v;Y=lambda v:42+.16*(v+560)
    s.rect(X(0),Y(-460),1760*.16,920*.16,None,GREY)
    for x,w in [(0,920),(750,1000),(1500,920),(1760,920)]:s.line(X(x),Y(-w/2),X(x),Y(w/2),GREY,2)
    for y in [-480,480]:s.rect(X(750)-1.6,Y(y)-3.2,3.2,6.4,LIGHT)
    for y in [-390,390]:s.rect(X(0),Y(y)-1.6,240,3.2,LIGHT)
    for y in [-420,420]:s.line(X(30),Y(y),X(1470),Y(y),TEAL,.8)
    s.rect(X(150),Y(-325),1200*.16,650*.16,'#fff7ed',ORANGE)
    s.text(X(250),Y(250),'Target work region only - actual module unidentified',2.6,ORANGE)
    s.rect(X(750)-1.6,Y(-430),3.2,860*.16,LIGHT)
    for y in [-390,390]:s.rect(X(650),Y(y)-7,32,14,None)
    s.rect(X(725),Y(-315),8,630*.16,GREEN,TEAL)
    s.line(X(785),Y(-315),X(785),Y(315),TEAL,1)
    s.rect(X(1505),Y(-420),250*.16,300*.16,LIGHT)
    s.text(X(1515),Y(-420)+7,'DRY / POWER',2.7)
    s.rect(X(1530),Y(-110),151*.16,65*.16,LIGHT);s.text(X(1530),Y(-110)+7,'AGM',2.6)
    s.rect(X(1510),Y(0),240*.16,360*.16,'#f3f8ff');s.text(X(1515),Y(0)+7,'WET / TRAY',2.7)
    s.rect(X(0),Y(-560),70*.16,100*.16,LIGHT);s.text(X(80),Y(-525),'Stationary motor / guard',2.7)
    s.circ(X(750),Y(0),5,fill='#ffffff');s.text(X(790),Y(-40),'Camera above Z1100',2.7)
    s.dh(X(0),X(1500),225,'1500 guides',Y(430));s.dh(X(150),X(1350),238,'1200 nominal stroke')
    s.dh(X(0),X(1760),252,'1760 datum span; structure approx1780 overall')
    s.dv(312,Y(-390),Y(390),'780')
    y=39
    for t in ['SELECTED: independent horizontal fixture; no carriage, battery or tank weight supported by PV glass.',
              'Guide CL: Y +/-390, Z100. Belt CL: Y +/-420. Bridge860, centreZ150. Roller630 active, approximately50 OD.',
              'Carriage centre absoluteX150..1350 = logical0..1200. Head pivot offset is+60X from roller. Service carrier runs outside glass.',
              'Actual glass must fit630 sleeve plus10 each side. Longitudinal roller-centre keepout initially25; applicator footprint separately bounded.',
              'Utility shelf260 retained. Fixed supports920/1000 below planeZ-60; side-web rail mounts. Y envelope approx-560..500.',
              'Camera postsY+/-480, length1260; upper1000 member. Positive bench anchorage required. Actual module geometry remains null.']:
        y=s.note(330,y,t,72,2.7)+5
    s.arrow(25,264,55,264);s.text(58,265,'+X',3);s.arrow(85,243,85,264);s.text(88,265,'+Y (plan)',2.7)
    s.finish()
def belts(c):
    s=Sheet(c,2,'SYNCHRONIZED DRIVE / TRAVEL','Nominal drive plan; schematic transverse spacing. Positive belts supply drawbar force, guide wheels are passive.')
    X=lambda v:28+.16*v
    for y in [75,175]:
        for x in [30,1470]:s.circ(X(x),y,4.8,fill=LIGHT)
        s.line(X(30),y-4.8,X(1470),y-4.8,TEAL,.7);s.line(X(30),y+4.8,X(1470),y+4.8,TEAL,.7)
        s.rect(X(750)-12,y-7,24,14,GREEN);s.text(X(750)-9,y+1,'CLAMP',2.6)
        s.line(X(750)-5,y-4.8,X(750)+5,y-4.8,'#ffffff',1.4)
    s.line(X(30),50,X(30),200,NAVY,1)
    for y in [69,81,169,181]:s.rect(X(30)-4,y-2,8,4,LIGHT)
    s.box(15,34,34,14,'MOTOR','5-to-8 coupling')
    s.line(X(30),48,X(30),50)
    s.dh(X(30),X(1470),209,'1440 pulley centres')
    s.dh(X(0),X(1500),223,'1500 rail datum')
    s.text(75,44,'8 mm sync shaft, four supports; drive pulleys between local bearing pairs',2.9)
    s.text(75,53,'20T x3 mm pitch =60 mm/rev;25 rpm at25 mm/s',2.9,TEAL,True)
    s.text(75,62,'Each open belt ends at its own carriage.12 teeth /36 mm grip per end.',2.8)
    s.box(30,238,265,24,'ABSOLUTE BRIDGE-CENTRE STATIONS','Barrier100 | hard135 | home150 | normal150..1350 | hard1365 | barrier1400. Hard-to-barrier35. Both rail home switches at150.')
    y=40
    for t in ['BELTS:2 loops,9mmHTD3M, nominal3012 incltails. Require working>=200N and effectiveEA>=29.4kN; vendor proof pending.',
              '15N/span is for operating20N, tight/slack25/5.125N clamp proof.100N abnormal planning case can slack a span; it is NOT a motor force cap.',
              'SHAFT:8x940. Y supports -440,-380,+380,+440; pulleys -420,+420; shaft nominalends -480,+460. Local bearing span60.',
              'Returns: X1470,8x50 shafts,2 bearings each, +/-10 mm adjustment. Drive axisX30,Z60. Pulley planes outside guide plates.',
              '20 N design pull ->0.225 Nm at85% assumed transmission efficiency. Validate atVM11.0 V minimum /1 A RMS. Holding torque is not running torque.',
              '4 NC hard trips open coil chain. Mechanical padded barriers retain carriage. Guard all pulleys, shaft and clamp nips. Power-cut coast is NOT KNOWN.']:
        y=s.note(312,y,t,90,2.8)+5
    s.finish()
def guide(c):
    s=Sheet(c,3,'GUIDANCE / RETENTION','Functional sections only. Supplier-matched wheel/profile contact and hole templates are fabrication HOLD.')
    s.text(25,41,'RAIL SECTION Y-Z / NOT TO SCALE',3.3,NAVY,True)
    s.rect(77,91,40,80,LIGHT);s.text(81,128,'20 x40',2.7);s.text(80,135,'strong axis',2.5)
    for y in [72,190]:s.circ(97,y,18,fill='#ffffff');s.circ(97,y,3,fill=GREY)
    s.text(125,72,'Upper/lower wheel projection',2.7)
    s.text(125,79,'Actual V profile and axle Y/Z: HOLD',2.7,ORANGE)
    s.line(56,84,56,178,NAVY,2);s.line(56,84,126,84,NAVY,2);s.line(56,178,126,178,NAVY,2)
    s.text(20,220,'C lipsX+/-90,16long; wheel stations+/-65 (different sections).',2.8)
    s.text(20,227,'Captured guide must remain retained with one wheel loosened.',2.8)
    s.dv(42,91,171,'40');s.dh(77,117,241,'20 nominal')
    s.text(126,165,'Lip clearance0.5-1.0 measured',2.7,TEAL)
    s.text(126,172,'without running friction',2.7,TEAL)
    s.text(225,41,'CARRIAGE BLANK / X-Z VIEW',3.3,NAVY,True)
    s.rect(226,59,160,72,LIGHT)
    s.rect(296.4,59,19.2,13.6,'#ffffff','#ffffff');s.line(296.4,59,296.4,72.6);s.line(296.4,72.6,315.6,72.6);s.line(315.6,59,315.6,72.6)
    for x in [254,358]:
        for y in [74,116]:s.circ(x,y,4,stroke=ORANGE)
    s.line(306,52,306,139,GREY,.2,True)
    s.dh(226,386,147,'200 blank')
    s.dh(254,358,161,'130 wheel station spacing - reference only')
    s.dv(397,59,131,'90')
    y=180
    for t in ['2 x6061-T6 plates200x90x4. Four passive wheels per side, eight total. Two eccentric adjustments each kit. No driven guide wheels.',
              'Orange holes are location indicators, NOT a drill template. Wheel diameter, offsets, slots, bolt engagement, rail profile and lip contour must match vendor drawing.',
              'InboardplateY375; centre bridge notch24wide/17deep. Up50N separate; lateral100Noperating/410N provisionalfault. Actual drive-force bound required.',
              'Outboard rail-web supports avoid wheel tracks; fixed crossmembers topZ-60. I>=40000 required; actual slot/profile/fasteners HOLD.']:
        y=s.note(225,y,t,176,2.7)+3
    s.finish()
def head(c):
    s=Sheet(c,4,'FLOATING ROLLER / SUSPENSION','Side view X-Z at nominal coupon plane; forces and fit at actual module remain HOLD. Head assembly moves as one body.')
    X=lambda x:75+x;Z=lambda z:213-z
    s.line(20,Z(0),205,Z(0),ORANGE,.6);s.text(20,224,'Z0 reference coupon / glass',2.8,ORANGE)
    s.rect(X(-10),Z(170),20,40,LIGHT)
    s.rect(X(-5),Z(135),90,3,LIGHT)
    s.rect(X(40),Z(180),45,170,None,GREY)
    s.rect(X(-20),Z(100),100,90,None,TEAL)
    s.circ(X(0),Z(24),25,GREEN,TEAL);s.circ(X(0),Z(24),20,stroke=GREY)
    s.circ(X(0),Z(24),4);s.circ(X(60),Z(24),4)
    s.circ(X(0),Z(85.3),20,LIGHT);s.circ(X(0),Z(85.3),9.55)
    s.line(X(-9.55),Z(85.3),X(-14.32),Z(24),NAVY,.8);s.line(X(9.55),Z(85.3),X(14.32),Z(24),NAVY,.8)
    s.text(22,40,'Bridge centreZ150',2.8);s.text(100,68,'90x45x3 shelf',2.7)
    s.text(132,88,'170x45x3 drop',2.7);s.text(134,96,'Attachment HOLD',2.7,ORANGE)
    s.dh(X(0),X(60),244,'60 roller-to-pivot')
    s.arrow(32,158,32,140);s.text(17,134,'Up5 / lift10',2.7)
    s.text(110,201,'PivotX60,Z24',2.7)
    s.text(25,257,'Nominal axisZ24; downstop>=23; hard clearance>=2 measured.',2.7,TEAL)
    # Spring shown in a separate projected Y plane so its path is not hidden by motor.
    s.line(35,85,35,121,TEAL,.5);s.line(35,85,75,85,TEAL,.4,True)
    pts=[(35,121)]+[(35+(-2 if i%2 else 2),125+i*4) for i in range(15)]+[(35,189)]
    for (a,b),(d,e) in zip(pts,pts[1:]):s.line(a,b,d,e,TEAL,.5)
    s.line(35,189,75,189,TEAL,.4,True)
    s.text(40,100,'Spring projection',2.6,TEAL);s.text(40,107,'Y +/-300; hookX0',2.6,TEAL)
    s.text(224,41,'HEAD / TRANSVERSE STACK',3.2,NAVY,True)
    s.line(234,76,391,76,NAVY,1);s.rect(247,67,131,18,GREEN)
    s.rect(241,65,4,22,LIGHT);s.rect(380,65,4,22,LIGHT)
    s.text(244,58,'Bearing CL -335 / +335',2.8)
    s.dh(247,378,99,'630 active core / sleeve')
    s.dh(234,391,113,'740 shaft; core ends +/-315')
    y=130
    for t in ['CoreOD40 wall1.5; approximate finishedOD50. Shaft8; bearing span670. Clamped hubs,608-2RS.20T motor /30T roller,HTD3M9 belt198, motor centre61.3 +/-3.',
              'Two retained extension springs0.15 N/mm nearroller,Y +/-300. Adjustable upper anchors30 mm range; measure complete wet head mass AND unbalanced moment.',
              f'Analytical head mass{P["head_mass_assumed_kg"]} kg, CG20: zero-spring reaction8.502 N. Static coupon start3 N ->18.34 mm spring extension only if initial tension iszero.',
              'Working force depends on stroke and brush drag.2-6 N is a coupon test range, not a panel-safe limit. Map both rotation directions and wet sleeve mass.',
              'Fixed dropY350/headY335,12facegap,8x40pivotstubs. Motor bodyinboard+Y; leftplate notch. Supplier envelope/fasteners and sweep HOLD.']:
        y=s.note(224,y,t,178,2.7)+3
    s.finish()
def fluid(c):
    s=Sheet(c,5,'THREE-ZONE FLUID DELIVERY','Independent low-pressure peristaltic channels; these are drip applicators, not fan spray. First action is stationary dosing.')
    s.box(22,44,100,55,'VENTED HDPE2 L','1L workingfill;200mLreserve. Underslung shelf trayZ-200;1L waterlevelZ<=-40. Actual container geometry HOLD;tray>=2.2L.')
    for i,y in enumerate([125,166,207]):
        s.box(144,y,75,27,f'PUMP {chr(65+i)} / BIT{i}','NKP12V Lmount S08')
        col=[TEAL,NAVY,ORANGE][i];feedx=42+i*24
        s.line(feedx,99,feedx,y+13,col);s.arrow(feedx,y+13,144,y+13,col)
        s.arrow(219,y+13,251,y+13)
        s.box(251,y,132,27,f'ZONE {chr(65+i)} /210 mm','Six0.5 mm holes,35 pitch; feed line3x5 mm')
        for k in range(6):s.circ(260+k*20,y+22,.7,fill=TEAL)
    s.text(120,113,'Separate pickups / no joined feed manifold',2.5)
    s.note(22,229,'Tube at pump2.5 IDx4.5 OD. Six barbed transition sets. Nominal three1.5 m moving feeds3 IDx5 OD; measure routing and bend radius.',103,2.7)
    s.text(144,246,'Transverse hole coordinates fromleft sleeve edge:17.5+35n, n0..17.',2.9)
    s.text(144,253,'Zone centres105 /315 /525. Applicator35 ahead in+X, outletZ10 nominal.',2.9)
    s.text(144,260,'Installed flow, footprint, cross-zone spread and residual drip: MEASUREMENT REQUIRED.',2.8,ORANGE,True)
    s.note(146,44,'Reference55 mL/min atzero pressure is not installed flow. Estimated routing demand4.48 kPa includes300 mm rise; qualify actual pump/tube/duty. No fan-coverage assertion.',250,3)
    s.note(146,76,'Low-level/wire break inhibits wetting. Leak latches actuator stop. Peristaltic head is not certified anti-siphon; test30 min off-state and collect post-cutoff discharge.',250,3)
    s.finish()
def power(c):
    s=Sheet(c,6,'POWER DISTRIBUTION','Functional circuit with controlled net names; see electrical-netlist.csv and wire-fuse-schedule.csv for full terminations.')
    s.box(18,40,66,28,'BATTERY','GP1272 AGM12V7.2Ah')
    s.box(104,40,73,28,'F0 + RUN/OFF/CHG','7.5A <=100mm;2-pole')
    s.arrow(84,54,104,54)
    s.box(197,40,91,28,'QRP + SHUNT','IRF4905 Dbat /Sload;0.01ohm')
    s.arrow(177,54,197,54)
    s.box(311,40,89,28,'RAW APPROX11-13 V','Measured bus / INA226 /star0')
    s.arrow(288,54,311,54)
    s.line(355,68,405,68,NAVY,.5);s.line(405,68,405,172,NAVY,.5)
    for y,target in [(78,85),(123,130),(172,179)]:
        s.line(405,y,62,y,TEAL,.5);s.arrow(62,y,62,target)
    s.box(22,85,80,32,'F1 5A ->5VBUCK','Overhead D24V50F5')
    s.box(121,85,85,32,'OVP + F1B 5A','Trip<=5.25V;short18AWG')
    s.arrow(102,103,121,103)
    s.box(226,85,94,32,'PI5 -> USB -> PICO','ProtectedGPIO5V;noUSB-Cparallel')
    s.arrow(206,103,226,103)
    s.box(22,130,80,32,'F3 2A -> K1pole1','RAW switched /VM_STEP')
    s.box(121,130,85,32,'BTT TMC2209V1.3','R110;P1A5/RX;externalTVS+bleeder')
    s.arrow(102,149,121,149)
    s.box(226,130,94,32,'STEPPER','17HS19;1 A RMS initial')
    s.arrow(206,149,226,149)
    s.box(22,179,80,32,'F2 3A ->12VBUCKBOOST','S13V25F12 /12_CTRL')
    s.box(121,179,85,32,'F4 3A ->K1pole2','12_ACT;100uF+TVS')
    s.arrow(102,198,121,198)
    s.box(226,179,94,32,'ROLLER +3 PUMPS','F6..F9 1 A each;DRV+MOSFETs')
    s.arrow(206,198,226,198)
    s.text(24,229,'12_CTRL ->F5 0.5 A ->physical NC chain /K1 coil (D07). Always-on logic remains powered during E-stop.',2.9,TEAL,True)
    s.text(24,238,'1k0.5W bleeders bothswitchedrails;totalC<=220uFnominal;measure<1Vwithin1s. Independent returns toSTAR0.',2.9)
    s.text(24,247,'Charger selectedAGM1 A;14.4V absorption/13.65V float at25C. RUN/CHARGE physically exclusive;FCHG2 A.',2.9)
    s.text(24,256,'Qualification holds: fuse DC breaking, relay inductive load, OVP circuit, compute transients, converter thermals and reverse polarity.',2.8,ORANGE)
    s.finish()
def stop(c):
    s=Sheet(c,7,'HARD INTERRUPTION / EDGE RESET','Logical connections; no safety certification. General-purpose relay contact welding is not covered by coil feedback.')
    s.box(18,40,65,24,'12_CTRL /F5','0.5 A coil fuse')
    s.box(101,40,103,24,'SERVICE +E-STOP +4 LIMITS','NCseries;PROGRAM openscoil')
    s.arrow(83,52,101,52)
    s.box(224,40,82,24,'CHAIN_OUT','Opto->GP13;LOWhealthy')
    s.arrow(204,52,224,52)
    s.line(306,52,330,52);s.line(330,52,330,82)
    s.box(260,82,63,25,'K1 31-34 NO','Seal-in path')
    s.box(335,82,65,25,'AQY212EH','Reset pulse contact')
    s.line(330,82,290,82);s.line(330,82,365,82)
    s.line(290,107,290,121);s.line(365,107,365,121);s.line(290,121,365,121)
    s.box(292,135,90,25,'K1 COIL A1 / A2','55.33 DC12V1W')
    s.arrow(336,121,336,135)
    s.box(292,175,90,24,'Q_WD inseries Q_ARM','AO3400A;47k gate pulls')
    s.arrow(336,160,336,175);s.line(336,199,336,212);s.text(338,211,'STAR0',2.8)
    s.text(249,205,'Q_ARM gate:GP17',2.5,TEAL)
    s.box(20,83,188,33,'WATCHDOG -> K1 AND PICO RUN','TPS3431 fixed200ms;GP20WDI. WD_HEALTH->Q_WD andPicoRUN30 viaRUN/PROGRAMpole1;PROGRAM also openscoil.')
    s.arrow(208,102,238,102);s.line(238,102,238,181);s.arrow(238,181,292,181)
    s.box(20,130,188,35,'EDGE RESET / NO MAINTAINED BYPASS','NOpress ->74HC123 B (A=GND,nCLR power-on reset).100k/1u timing;30-100ms measured Qpulse ->2N3904 ->270ohm/AQYLED.')
    # Dashed line is the isolated LED-control input, never a connection to contact output.
    for x1,y1,x2,y2 in [(208,148,249,148),(249,148,249,116),(249,116,405,116),(405,116,405,95),(405,95,400,95)]:
        s.line(x1,y1,x2,y2,ORANGE,.4,True)
    s.text(385,112,'LED',2.5,ORANGE)
    s.note(20,180,'One-shot remains powered during watchdog fault. Held RESET must not retrigger after WDO auto-recovers. Physical secondNO contact ->GP22. Firmware ARMLOW >=500ms atboot and requires fresh release/press.',218,2.8)
    s.text(20,222,'K1 pole1 interrupts raw traverse; pole2 interrupts12_ACT. Physical chain cannot be bypassed by seal/reset.',2.9,TEAL,True)
    s.text(20,231,'Coil diode+12VZener;scopeQdrain<=27V. OptoLED antiparallel1N4148;NC contacts>=30VDCinductive.',2.9)
    s.text(20,240,'230ms watchdog max +20ms release means6.25mm travel BEFORE cut at25mm/s. Subsequent coast is unmeasured.',2.9,ORANGE)
    s.text(20,249,'Failure tests: held reset, Pi kill/USB loss, MCU freeze, brownout, eachNC trip, output rail afterstop and no automatic restart.',2.8)
    s.text(20,258,'Bench review HOLD: exact IC/socket pins, pulse tolerance, DC inductive breaking, suppression and feedback wiring.',2.8,ORANGE)
    s.finish()
def parts(c):
    s=Sheet(c,8,'FABRICATED PART DETAILS','Dimensioned blanks and reference geometry. Orange/interface features remain HOLD; final native assembly and shop drawings required.')
    s.text(20,40,'HEAD PLATE x2 /6061-T6 /3 THICK',3.1,NAVY,True)
    # Plate actual100x90, plotted1:1.
    s.rect(32,58,100,90,LIGHT)
    s.rect(32,58,42,37,'#ffffff','#ffffff');s.line(74,58,74,95);s.line(32,95,74,95)
    for x in [52,112]:s.circ(x,134,12,stroke=TEAL);s.line(x-15,134,x+15,134,GREY,.2,True)
    s.dh(32,132,160,'100');s.dv(18,58,148,'90')
    s.dh(52,112,174,'60 centres');s.text(34,184,'2x24 +0.2 clearance ports',2.8)
    s.text(34,191,'Centres fromlower-left:20/14 and80/14.',2.6)
    s.text(34,198,'Left notch42x37 shown;right omit. Bolts/motor HOLD.',2.6,ORANGE)
    s.text(174,40,'HUB x2 /CLAMPED - NO PRESS FIT',3.1,NAVY,True)
    s.rect(183,65,52,35,LIGHT);s.rect(235,61,17,43,LIGHT)
    s.line(176,82.5,264,82.5,GREY,.2,True)
    s.rect(183,78,69,9,None,TEAL)
    s.dh(183,235,120,'15 pilot');s.dh(235,252,134,'5 flange')
    s.note(174,150,'Pilot diameter = measured tubeID minus0.05..0.15 diametral clearance. FlangeOD<=40. Shaft8 split clamp. Fastener pattern held; verify moment transfer/runout.',105,2.7)
    s.text(300,40,'SHAFT /STOCK SCHEDULE',3.1,NAVY,True)
    y=56
    for t in ['Sync:8x940 (1), straightness<=0.2 overall.', 'Roller:8x740 (1), bearingCL+/-335, coreends+/-315.', 'Returns:8x50 (2), two bearings perstub.', 'Pivots:8x40 (2);fixed/headplanesY350/335.', '304 stainless; burr-free journals. Measured bearing sliding clearance0..0.015; no assumed ISO pressfit.', 'Core:40OD/37ID x630. Sleeve630active, approximateOD50; actual pile/runout measured.']:
        y=s.note(300,y,t,100,2.8)+4
    s.box(20,219,180,43,'SUSPENSION / RAIL SUPPORT BLANKS','Drop170x45x3,shelf90x45x3. Railweb6mmbracket40wide/50cantilever on160sidepost. Slots/bolts/gussets and native-solid sweep HOLD.')
    s.box(218,219,183,43,'ASSEMBLY ACCEPTANCE','Rails parallel<=0.5/1500; relativeheight<=0.3; rollerend height<=0.5; sleeveTIR<=0.5 initial targets. Verify>=2 mm actual rigid clearance and coupon force map. No unverified PV-safe tolerance.')
    s.finish()
def enclosure(c):
    s=Sheet(c,9,'ENCLOSURES / SENSOR INTERFACES','Stationary dry utility bay and overhead compute; connector pin assignments and fuses in linked CSV schedules.')
    s.rect(20,46,210,175,LIGHT);s.text(25,55,'BASE DRY ENCLOSURE300x250x120 NOMINAL',3.1,NAVY,True)
    s.box(28,64,54,71,'POWER','S0/fuses/QRP;U12;protectedentries')
    s.box(97,64,54,71,'ACTUATORS','K1/socket;TMC;DRV;pumpFETs')
    s.box(166,64,54,71,'LOGIC','Pico;WD/reset;INA/ADS;opto')
    s.box(28,155,192,23,'KEYED TERMINAL ROW','No motor current throughlogicground. Route twistedmotor wires awayfromsensors.')
    s.text(28,195,'>=20 separation power /logic;exact footprints HOLD.',2.8)
    s.text(28,204,'Glands /drip loops;floor abovefluidtray;ventdriverheat.',2.8)
    s.box(253,46,148,44,'OVERHEAD DRY COMPUTE','Pi5+cooler+C3;D24V50F5+OVP+F1B besidePi. Short150mm5V leads;200mmCSI cable. RAW18AWG mastfeed;protected sensepair returns.')
    s.box(253,103,148,61,'PICO3.3V SENSOR BUS','I2C100kHz;AS5600 0x36 /INA226 0x40 /ADS1115 0x48. Shaft encoder is not carriage encoder. Four switched rail dividers avoid power-off backfeed. ADC: batteryGP26;rollercurrentGP27;leakGP28. HalltachGP21,waterNCGP19.')
    s.box(253,177,148,44,'BOUNDARIES','PhysicalNC chain ->K1;USBserial ->Pico only. Model/daemon/network cannot bypass hardware. No5V pullups,dualPico supplies orparallelPiUSB-C power.')
    s.text(20,239,'Battery fixed externally with covered terminals and ventilation. Reservoir fixed in separate>=2.2L tray below electrical bays.',2.9,TEAL,True)
    s.text(20,248,'Always-on control remains alive afterE-stop;K1 switches only actuator energy. Measure rail decay, physical coast and residual water.',2.9)
    s.text(20,257,'Not an outdoor enclosure or production PCB. Release requires purchased footprints, routing/clearance review and actual thermal tests.',2.8,ORANGE)
    s.finish()
def envelope_view(c):
    s=Sheet(c,10,'EC01 FULL FRAME / DATUM MODEL','Isometric purchase envelopes fromthe newDXF/JSON. No actual PV module or supplier-solid assembly is represented.')
    p,parts=model()
    project=lambda v:(145+.105*(v[0]-880)+.065*v[1],220-.03*(v[0]-880)+.03*v[1]-.11*(v[2]+320))
    polys=[]
    for o in parts:
        fill=GREEN if o['group']=='head' else ('#b9d9dc' if o['group']=='moving' else LIGHT)
        if o['id'].startswith('rail_'):fill='#c1d3e3'
        for f in faces(o,lift=True):polys.append((sum(v[0]-v[1]+v[2]*.1 for v in f)/4,f,fill))
    for _,f,col in sorted(polys,key=lambda v:v[0]):s.poly([project(v) for v in f],col)
    y=40
    for t in ['FULL FRAME/SHELF RETAINED: guide1500,stroke1200,bridge860,utility260. WorkplaneZ0 is a datum; module remains unidentified.',
              'Fixed transverse920/1000,topZ-60. Six160 sidepostsY450 support outer railweb. CarriageplatesY375 inboard; no under-track support.',
              'Camera postsY480,length1260,upper1000 member; optical1100 on100drop. Positive bench anchoring required.',
              'BasecentreZ-300;180standoffs;supportcentreZ-80. TrayZ-200;highest1LwaterZ<=-40 belowoutlets10.',
              'Head shown10mm lifted; nominal sleeve gap9. Fixed/headplatesY350/335; motorbodyinboard; bridge and motor notches selected.',
              '12 numerical clearance checks PASS only for these envelopes. ActualVcontact, bolts/gussets, guards/capture, belt paths and purchased components remain HOLD.',
              'Native-solid assembly, physical fit/mass/loads/stopping and actualmodule compatibility are NOT validated. Do not fabricate fromthese proxies.']:
        y=s.note(290,y,t,110,2.8)+5
    s.text(23,264,'Generated envelope CAD +12 clearance checks; originalCAD unchanged. See cad/README.md and supplier register.',2.8,TEAL,True)
    s.finish()
def main():
    D.mkdir(exist_ok=True)
    c=canvas.Canvas(str(D/'hardware-drawings.pdf'),pagesize=(420*mm,297*mm),pageCompression=1)
    c.setTitle('SolarSweeper HW-V1-A engineering layout drawings - not for fabrication')
    for fn in [assembly,belts,guide,head,fluid,power,stop,parts,enclosure,envelope_view]:fn(c)
    c.save();print('Created10 SVG sheets and1 ten-page A3 PDF, HW-V1-A/EC01.')
if __name__=='__main__':main()
