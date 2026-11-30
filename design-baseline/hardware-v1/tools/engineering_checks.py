"""Independent EC01 structural/electrical estimates; NumPy FE only, no physical validation."""
from pathlib import Path
import csv,json,math
import numpy as np
R=Path(__file__).resolve().parents[1]
def beam(nodes,EI,q):
    n=len(nodes);K=np.zeros((2*n,2*n));F=np.zeros(2*n)
    for i,(a,b) in enumerate(zip(nodes,nodes[1:])):
        L=b-a;v=EI[i]/L**3*np.array([[12,6*L,-12,6*L],[6*L,4*L*L,-6*L,2*L*L],[-12,-6*L,12,-6*L],[6*L,2*L*L,-6*L,4*L*L]])
        ix=np.arange(2*i,2*i+4);K[np.ix_(ix,ix)]+=v;F[ix]+=q[i]*L/2*np.array([1,L/6,1,-L/6])
    free=[i for i in range(2*n) if i not in [0,2*n-2]];u=np.zeros(2*n);u[free]=np.linalg.solve(K[np.ix_(free,free)],F[free]);return float(max(abs(u[::2])))
def main():
    p={k:v['value'] for k,v in json.loads((R/'parameters.json').read_text(encoding='utf-8'))['parameters'].items()};pi=math.pi
    Icore=pi*(40**4-37**4)/64;Istub=pi*8**4/64
    nodes=np.r_[0,np.linspace(20,650,43),670]
    EI=[193000*Istub if i in [0,len(nodes)-2] else 69000*Icore for i in range(len(nodes)-1)]
    q=[0 if i in [0,len(nodes)-2] else 6/630 for i in range(len(nodes)-1)]
    fe=beam(nodes,EI,q)
    # Meaningful numerical cross-check against a separate closed-form UDL solution.
    x=np.linspace(0,630,43);const=beam(x,[69000*Icore]*42,[6/630]*42);closed=5*6*630**3/(384*69000*Icore)
    totalfree=2*(1470-30)+60;EA=20*totalfree/(4*p['belt_elastic_skew_budget_mm'])
    F=p['abnormal_axial_load_N'];arm=p['belt_spacing_mm']/2;span=p['guide_wheel_station_span_mm']
    irun=(p['stepper_current_scale']+1)/32*.325/(p['stepper_sense_R_ohm']+.020)/math.sqrt(2)
    ihold=(p['stepper_hold_scale']+1)/32*.325/(p['stepper_sense_R_ohm']+.020)/math.sqrt(2)
    Ib=p['rail_side_bracket_b_mm']*p['rail_side_bracket_t_mm']**3/12
    C=p['post_switch_cap_max_uF']*1.2*1e-6;Rb=p['bleeder_R_ohm']*1.05
    maxR=1.6*1.1
    # First-fit-decreasing stock nesting includes3mm kerf per cut and10mm end trim perbar.
    cuts=[]
    with (R/'cut-list.csv').open(encoding='utf-8') as f:
        for v in csv.DictReader(f):
            if v['id'].startswith('R'):cuts.extend([(v['id'],int(v['finished_length_mm']))]*int(v['quantity']))
    bars=[]
    for id,L in sorted(cuts,key=lambda x:-x[1]):
        for b in bars:
            if b['remaining_mm']>=L+3:break
        else:b={'remaining_mm':2990,'cuts':[]};bars.append(b)
        b['cuts'].append([id,L]);b['remaining_mm']-=L+3
    result={
      'scope':'ANALYTICAL_AND_NUMERICAL_DESIGN_VERIFICATION_NOT_PHYSICAL_TESTS',
      'roller_bending':{'piecewise_tube_rigid_hubs_short8mm_stubs_6N_contact_mm':fe,'same_model_abs_load_13N_mm':fe*13/6,'uniform_tube_FE_mm':const,'uniform_tube_closed_form_mm':closed,'FE_relative_error':abs(const/closed-1),'hub_coupling':'Rigid moment transfer assumed; not verified. 13N is an absolute-load sensitivity, not measured force.'},
      'side_support':{'cantilever_I_mm4':Ib,'50N_at50mm_deflection_mm':50*50**3/(3*69000*Ib),'50N_bending_stress_MPa':50*50*3/Ib,'bolt_moment_pair_N_20mm_spacing':50*50/20,'note':'Joint/gusset/Tnut compliance and actual slot pullout unverified'},
      'bridge_torsion_and_belt_drop':{'normal_torsion_test_Nm':1,'abnormal_torsion_case_Nm':5,'normal_twist_limit_deg':.25,'conservative_Jt_for1Nm_full780span_mm4':1000*780/(26000*math.radians(.25)),'belt_strand_z_mm':60+30/pi,'belt_drop_effective_L_mm':130-(60+30/pi),'drop_20N_deflection_mm':20*(130-(60+30/pi))**3/(3*69000*(20*6**3/12)),'note':'TorsionalJ is not polarI or bendingI.1Nm/5Nm are planning cases; vendor torsion data or full assembly load test required. Drop-arm joints/bolts not qualified.'},
      'racking':{'one_sided20N_yaw_Nm':20*arm/1000,'one_carriage_operating_lateral_N':20*arm/span,'abnormal100N_yaw_Nm':F*arm/1000,'one_carriage_abnormal_lateral_N':F*arm/span,'proof_with1p25_factor_N':1.25*F*arm/span,'fault_load_is_bound':False},
      'belt':{'EA_min_for0p5mm_N':EA,'skew_budget_total_mm':p['initial_square_budget_mm']+p['joint_skew_budget_mm']+0.0605678+p['belt_elastic_skew_budget_mm']+p['skew_measurement_uncertainty_mm'],'note':'k>=4EA/L is conservative linear elastic model; vendor stiffness and tooth-jump capacity still required'},
      'current_and_voltage':{'nominal_IRUN_A_rms':irun,'nominal_IHOLD_A_rms':ihold,'IRUN_register':p['stepper_current_scale'],'IHOLD_register':p['stepper_hold_scale'],'cold_1p6ohm_copper_W':2*irun**2*1.6,'maxR25_ohm':maxR,'hot60C_winding_at1A_W':2*maxR*(1+p['copper_alpha_per_K']*35),'L_over_R_sensitivity_ms':[2.4/1.76,3.6/1.26],'terminal_motor_coil_rating_V':3.2,'note':'11..13V chopper bus compatible in voltage class; backEMF and actual running torque unknown'},
      'interruption':{'bleeder_13V_each_W':13**2/(p['bleeder_R_ohm']*.95),'maxC_F':C,'worst_RC_decay_13V_to1V_ms':Rb*C*math.log(13)*1000,'windings_energy_conservative_two_phase_peak_J':.5*.0036*2*(math.sqrt(2)*1.05)**2,'kinetic3kg25mm_s_J':.5*3*.025**2,'open_NC_contact_nominal_transient_V':12+12+.8,'coil_opto_reverse_protection':'Antiparallel1N4148 required; scope actual transient'},
      'nesting':{'stock_bars_3000mm':len(bars),'stock_total_mm':3000*len(bars),'finished_mm':sum(L for id,L in cuts),'assumed_kerf_mm_each':3,'assumed_endtrim_mm_eachbar':10,'bars':bars},
      'unresolved':['Actual module identity/dimensions','Matched profile/wheels/slot and fastener ratings','Delivered motor revision andR','Actual torque/pull/stall force','Actual clearances/mass/forces','Stop/reset/thermal/power validation']}
    O=R/'calculations';(O/'engineering-checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    lines=['# EC01 engineering verification','',result['scope'],'']
    for k,v in result.items():
        if isinstance(v,dict):
            lines += [f'## {k}','','| Quantity | Analytical result |','|---|---|']
            for key,val in v.items():
                if key=='bars':continue
                lines.append(f'| {key} | {val:.7g} |' if isinstance(val,float) else f'| {key} | {val} |')
            lines.append('')
    (O/'engineering-checks.md').write_text('\n'.join(lines),encoding='utf-8')
    assert result['roller_bending']['FE_relative_error']<1e-6
    assert len(bars)<=7
    print(json.dumps({'roller_piecewise_mm':fe,'EA_requirement_N':EA,'racking_proof_N':1.25*F*arm/span,'IRUN_A_rms':irun,'stock_bars':len(bars),'decay_ms':result['interruption']['worst_RC_decay_13V_to1V_ms']}))
if __name__=='__main__':main()
