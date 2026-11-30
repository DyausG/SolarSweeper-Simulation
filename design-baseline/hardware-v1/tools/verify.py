"""Package consistency, independent arithmetic and interface checks; no hardware tests."""
import csv,hashlib,json,math,re,sys
from pathlib import Path
from urllib.parse import unquote
sys.dont_write_bytecode=True
from calculate import calculate
from protocol import self_test
R=Path(__file__).resolve().parents[1]
def main():
    errors=[];checks=[]
    def check(label,ok):
        checks.append({'check':label,'pass':bool(ok)})
        if not ok:errors.append(label)
    def rows(name):
        with (R/name).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
    source,result=calculate();p={k:v['value'] for k,v in source['parameters'].items()}
    generated=json.loads((R/'calculations/results.json').read_text())
    check('Generated calculations current',result==generated)
    check('Every parameter evidence-classified',all(v['status'] in {'selected','analytical assumption','manufacturer specified','measurement required'} and v['unit'] and v['source'] for v in source['parameters'].values()))
    check('Measured inputs remain unknown',p['measured_coast_mm'] is None and p['panel_permitted_contact_N'] is None and p['stepper_operating_torque_minbus_Nm'] is None)
    check('Independent work-per-revolution torque equals drive result',math.isclose(result['drive']['required_operating_torque_Nm'],20*.060/(2*math.pi*.85)))
    check('Bridge lead and envelope reconcile',p['bridge_length_mm']==p['guide_spacing_mm']+80 and p['belt_spacing_mm']==840 and p['travel_mm']+2*p['home_absolute_x_mm']==p['rail_length_mm'])
    check('Hard trip fits barrier allowance',p['home_absolute_x_mm']-p['hard_limit_offset_mm']-p['carriage_length_mm']/2==p['barrier_coast_allowance_mm'])
    check('Operating travel speed only25',p['speed_mm_s']==25 and p['acceleration_mm_s2']==100)
    check('12V rail capacity is conditional small reserve',1<result['power']['regulated12V_converter_nominal_headroom_ratio']<1.2)
    check('Nominal clearance exceeds selected minimum before tolerances',result['structure']['rigid_core_nominal_glass_clearance_mm']>p['minimum_rigid_clearance_mm'])
    check('Friction/stroke estimate fits coupon test range, not a safety proof',result['contact']['contact_with_shear_up5_upper_N']<=p['contact_max_N'] and result['contact']['contact_with_shear_down1_lower_N']>=p['contact_min_N'])
    check('Leading applicator sign matches+X traversal',p['applicator_x_offset_mm']==35)
    check('Zone outlet pitch covers18 named outlets',len(result['fluid']['emitters_y_mm'])==18 and result['fluid']['emitters_y_mm'][0]==17.5 and result['fluid']['emitters_y_mm'][-1]==612.5)
    check('Tank correction remains sub1L',.85<result['fluid']['nominal_old_tank_internal_L']<.86)
    check('Unpowered stopping is not replaced by deceleration estimate',result['timing']['power_cut_coast_distance_mm'] is None)
    check('Physical reset pulse expires before minimum external watchdog timeout',p['reset_pulse_ms'][1]<170)
    pins=rows('pico-pin-map.csv');gp=[v['gpio'] for v in pins];physical=[v['physical_pin'] for v in pins]
    check('GPIO and physical pins unique',len(set(gp))==len(gp) and len(set(physical))==len(physical))
    check('All26 exposed PicoGPIO allocated once',len(pins)==26 and set(gp)=={f'GP{i}' for i in list(range(23))+[26,27,28]})
    bom=rows('bom.csv');ids=[v['id'] for v in bom];cost=json.loads((R/'budget.json').read_text())
    check('BOM76 unique lines',len(bom)==76 and len(set(ids))==len(bom))
    check('BOM extensions and source/substitution evidence',all(math.isclose(float(v['quantity'])*float(v['unit_planning_INR']),float(v['extended_INR'])) and v['source'] and v['substitution_rule'] for v in bom))
    check('Cost rollup equals BOM',math.isclose(sum(float(v['extended_INR']) for v in bom),cost['planning_subtotal']))
    total=round((cost['planning_subtotal']*1.18+cost['freight_allowance'])*1.15,2)
    check('Tax freight contingency included',total==cost['planning_total'])
    check('Budget blocked and landed price explicitly unknown',cost['status']=='BUDGET_RELEASE_BLOCKED' and cost['fully_landed_verified_total'] is None and not cost['quote_complete'] and total>30000)
    b={v['id']:v for v in bom}
    check('Drive and fluids quantities match architecture',float(b['F01']['quantity'])==p['pump_count']==3 and float(b['M09']['quantity'])==4 and float(b['M11']['quantity'])==4 and float(b['E11']['quantity'])==6 and float(b['H05']['quantity'])==4)
    cuts=rows('cut-list.csv');length=sum(float(v['quantity'])*float(v['finished_length_mm']) for v in cuts if v['id'].startswith('R'))
    check('Extrusion cut list fits costed stock with kerf allowance',length==18060 and float(b['M01']['quantity'])*1000==21000 and float(b['M01']['quantity'])*1000-length>=500)
    geo=json.loads((R/'cad/geometry-checks.json').read_text(encoding='utf-8'));eng=json.loads((R/'calculations/engineering-checks.json').read_text(encoding='utf-8'))
    check('12 selected-envelope clearances pass; no module invented',len(geo['checks'])==12 and all(v['pass'] for v in geo['checks']) and json.loads((R/'cad/assembly-envelopes.json').read_text(encoding='utf-8'))['module'] is None)
    components=json.loads((R/'cad/assembly-envelopes.json').read_text(encoding='utf-8'))['parts']
    profile_parts=[o for o in components if o['kind']=='box' and (o['id'].startswith(('base_','shelf_base_','leg_','cross_','side_riser_','camera_post_')) or o['id'] in ['rail_-1','rail_1','camera_upper','bridge'])]
    check('Envelope stock sections match20x40 cut-list material',all(sorted(b-a for a,b in zip(o['lo'],o['hi']))[:2]==[20,40] for o in profile_parts))
    check('Variable-EI solver checked against independent closed form',eng['roller_bending']['FE_relative_error']<1e-6)
    check('Seven-bar nesting includes trim/kerf and agrees with BOM',eng['nesting']['stock_bars_3000mm']<=7 and eng['nesting']['finished_mm']==length and all(v['remaining_mm']>=0 for v in eng['nesting']['bars']))
    check('Lateral proof target exceeds derived yaw requirement',p['guide_lateral_abnormal_proof_N']>=eng['racking']['proof_with1p25_factor_N'] and eng['racking']['fault_load_is_bound'] is False)
    check('Belt compliance/current/decay design criteria reconcile',eng['belt']['skew_budget_total_mm']<=1 and .95<eng['current_and_voltage']['nominal_IRUN_A_rms']<1.05 and eng['interruption']['worst_RC_decay_13V_to1V_ms']<1000)
    module=json.loads((R/'module-release-inputs.json').read_text(encoding='utf-8'))
    check('User-confirmed module inputs remain null',all(module[k] is None for k in ['manufacturer','model','overall_L_mm','overall_W_mm','glass_L_mm','glass_W_mm','glass_recess_mm']))
    profile=json.loads((R/'bench/commissioning-profile.json').read_text(encoding='utf-8'))
    check('Bench retains full frame/shelf and disables wet/roller actions',profile['full_frame_required'] and profile['utility_shelf_required'] and not profile['actuators']['roller'] and profile['actuators']['peristaltic_mask_allowed']==0)
    sys.path.insert(0,str(R/'bench'));from evaluate_stops import self_test as stop_test,evaluate
    check('Synthetic stop oracle rejects boundary/empty data',bool(stop_test()) and not evaluate({})['pass'])
    ec01=R/'verification/EC01/checks.json'
    if not ec01.exists():ec01.write_text(json.dumps({'scope':'DESIGN_VERIFICATION_ONLY','status':'IN_PROGRESS','physical_runs':0}),encoding='utf-8')
    links=[]
    for f in R.rglob('*.md'):
        for target in re.findall(r'\]\(([^)]+)\)',f.read_text(encoding='utf-8')):
            if target.startswith(('http:','https:','#')):continue
            path=(f.parent/unquote(target.split('#')[0])).resolve()
            if not path.exists():links.append(f'{f.relative_to(R)} -> {target}')
    check('All local Markdown links resolve',not links)
    json_errors=[];csv_errors=[]
    for f in R.rglob('*.json'):
        try:json.loads(f.read_text(encoding='utf-8'))
        except Exception as e:json_errors.append(str(f)+':'+str(e))
    for f in R.glob('*.csv'):
        with f.open(encoding='utf-8',newline='') as h:
            data=list(csv.reader(h));n=len(data[0]);
            if any(len(v)!=n for v in data):csv_errors.append(f.name)
    check('JSON parses / CSV field counts agree',not json_errors and not csv_errors)
    check('Framing known-answer / rejection checks',bool(self_test()))
    pdf_metadata={}
    try:
        from pypdf import PdfReader
        pdf=PdfReader(R/'drawings/hardware-drawings.pdf');pdf_metadata={'pages':len(pdf.pages),'size_pt':[float(pdf.pages[0].mediabox.width),float(pdf.pages[0].mediabox.height)]}
        check('PDF10 A3 pages',len(pdf.pages)==10 and abs(float(pdf.pages[0].mediabox.width)-420*72/25.4)<.1)
        check('Each drawing carries release restriction',all('NOT FOR FABRICATION' in v.extract_text() for v in pdf.pages))
    except ImportError:errors.append('pypdf missing - use bundled Python')
    check('10 editableSVGs and10 current renderedPNGs',len(list((R/'drawings').glob('D??.svg')))==10 and len(list((R/'verification/render-EC01').glob('sheet-*.png')))==10)
    # Repeated published totals must stay current after BOM changes.
    for name in ['README.md','budget.md','decisions.md','validation.md']:
        s=(R/name).read_text(encoding='utf-8');check(name+' cost mentions current',f'{cost["planning_total"]:,.2f}' in s)
    report={'revision':source['revision'],'scope':'DOCUMENTATION_AND_HOST_REFERENCE_ONLY','checks':checks,'errors':errors,'local_link_errors':links,'json_errors':json_errors,'csv_errors':csv_errors,'pdf':pdf_metadata,'physical_engineering_tests':'NOT RUN','visual_review':'See drawing-review.md; human/agent visual inspection separate from structural checks','release':'NOT_FOR_PROCUREMENT_OR_FABRICATION'}
    V=R/'verification';V.mkdir(exist_ok=True);(V/'documentation-checks.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    lines=['# Documentation checks','',f'HW-V1-A. {sum(v["pass"] for v in checks)}/{len(checks)} checks passed. Physical engineering tests: **NOT RUN**.','', '| Check | Result |','|---|---|']
    lines += [f'| {v["check"]} | {"PASS" if v["pass"] else "FAIL"} |' for v in checks]
    lines += ['','These checks cover arithmetic, quantities, metadata, links, pin uniqueness, PDF structure and a host framing reference. They do not exercise MCU authority, timing, relay contacts, guide capture, motor performance, contact, wetting, thermal endurance or CSED deployment. See [drawing review](drawing-review.md), [preservation](historical-preservation.json) and [release blockers](../validation.md).','']
    (V/'documentation-checks.md').write_text('\n'.join(lines),encoding='utf-8')
    ec01.write_text(json.dumps({'architecture':'HW-V1-A','engineering_change':'EC01','scope':'DESIGN_AND_HOST_REFERENCE_VERIFICATION_ONLY','checks_passed':sum(v['pass'] for v in checks),'checks_total':len(checks),'errors':errors,'envelope_checks':geo['checks'],'uniform_beam_solver_relative_error':eng['roller_bending']['FE_relative_error'],'stock_bars':eng['nesting']['stock_bars_3000mm'],'stop_oracle':stop_test(),'physical_runs':0,'firmware_build':'NOT IMPLEMENTED_OR_BUILT','supplier_native_solids':'OPEN','module_geometry':'USER_CONFIRMED_UNKNOWN','release':'NOT_FOR_PROCUREMENT_FABRICATION_OR_POWERED_TRAVEL'},indent=2),encoding='utf-8')
    manifest={f.relative_to(R).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in R.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name not in ['package-sha256.json','documentation-checks.json','documentation-checks.md']}
    (V/'package-sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({'checks':len(checks),'passed':sum(v['pass'] for v in checks),'errors':errors,'link_errors':links,'files_hashed':len(manifest)}))
    if errors:sys.exit(1)
if __name__=='__main__':main()
