"""Reproducible engineering estimates. No physical result is implied."""
import csv,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def calculate():
    source=json.loads((ROOT/'parameters.json').read_text(encoding='utf-8'))
    p={k:v['value'] for k,v in source['parameters'].items()}
    pi=math.pi;g=9.81
    lead=p['belt_pitch_mm']*p['drive_pulley_teeth'];r=lead/(2*pi)
    drag=p['rolling_drag_assumed_N']+p['hose_drag_assumed_N']+p['head_drag_assumed_N']+p['moving_mass_limit_kg']*p['acceleration_mm_s2']/1000
    I=pi*(p['roller_core_OD_mm']**4-(p['roller_core_OD_mm']-2*p['roller_core_wall_mm'])**4)/64
    J=pi*p['sync_shaft_diameter_mm']**4/32
    torque=p['design_drawbar_N']*(r/1000)/p['transmission_eta']
    phi=(torque*1000*p['belt_spacing_mm'])/(p['steel_G_N_mm2']*J)
    W=p['head_mass_assumed_kg']*g
    effective_W=W*(p['head_pivot_arm_mm']-p['head_cg_x_assumed_mm'])/p['head_pivot_arm_mm']
    extension=(effective_W-p['contact_target_N']-2*p['spring_initial_tension_each_N'])/(2*p['spring_rate_each_N_mm'])
    Q=p['pump_nominal_mL_min']*1e-6/60;D=p['pump_line_ID_mm']/1000;L=p['pump_line_length_mm']/1000
    loss=128*.001*L*Q/(pi*D**4)
    A=pi*(p['emitter_hole_mm']/1000)**2/4
    orifice=(Q/p['emitter_count_per_zone']/p['emitter_Cd']/A)**2*1000/2
    prime=pi*(p['pump_line_ID_mm']/2)**2*p['pump_line_length_mm']/1000*p['pump_count']
    pass_s=p['travel_mm']/p['speed_mm_s']
    motor_r=p['roller_finished_OD_mm']/2000
    oldN=10*g*math.cos(math.radians(10))-15
    avg=p['compute_typ_W']+p['logic_typ_W']+p['relay_coil_W']+p['stepper_input_budget_W']+5+3*p['pump_design_W_each']*.2
    peak=p['compute_peak_W']+p['logic_typ_W']+p['relay_coil_W']+p['stepper_input_budget_W']+12*p['roller_current_limit_A']+3*p['pump_design_W_each']
    battWh=p['battery_nominal_V']*p['battery_nominal_Ah']
    result={'revision':source['revision'],'status':'ANALYTICAL_ESTIMATES_NOT_PHYSICAL_TESTS',
      'drive':{'lead_mm_rev':lead,'pitch_radius_mm':r,'rpm':60*p['speed_mm_s']/lead,'pulse_rate_Hz':p['speed_mm_s']/lead*p['stepper_steps_rev']*p['microsteps'],
        'microstep_mm':lead/p['stepper_steps_rev']/p['microsteps'],'assumed_drag_N':drag,'design_pull_N':p['design_drawbar_N'],'load_budget_ratio':p['design_drawbar_N']/drag,
        'required_operating_torque_Nm':torque,'belt_max_tight_N_one_side_takes_full_load':p['belt_pretension_N']+p['design_drawbar_N']/2,
        'belt_min_slack_N_one_side_takes_full_load':p['belt_pretension_N']-p['design_drawbar_N']/2,
        'supplier_tension_requirement_over_tight_ratio':p['belt_working_tension_min_N']/(p['belt_pretension_N']+p['design_drawbar_N']/2),
        'open_belt_cut_length_mm_each':2*(p['pulley_centres_x_mm'][1]-p['pulley_centres_x_mm'][0])+lead+2*p['belt_tail_grip_mm'],
        'sync_shaft_J_mm4':J,'worst_twist_deg':phi*180/pi,'worst_elastic_edge_skew_mm':phi*r,
        'short_bearing_span_deflection_mm_at30N':30*60**3/(48*p['steel_E_N_mm2']*(J/2)),
        'shaft_midspan_selfweight_sag_mm':5*(7850*pi*(.008**2)/4*g/1000)*p['sync_inner_support_spacing_mm']**4/(384*p['steel_E_N_mm2']*(J/2))},
      'structure':{'bridge_deflection_mm':p['bridge_check_load_N']*p['guide_spacing_mm']**3/(48*p['extrusion_E_N_mm2']*p['extrusion_I_min_mm4']),
        'rail_deflection_mm_per_750span_at25N':25*p['rail_support_span_mm']**3/(48*p['extrusion_E_N_mm2']*p['extrusion_I_min_mm4']),
        'bridge_stress_MPa_at50N':(50*p['guide_spacing_mm']/4)*20/p['extrusion_I_min_mm4'],
        'roller_core_I_mm4':I,'roller_core_deflection_mm_6N_distributed':5*6*p['roller_core_length_mm']**3/(384*p['extrusion_E_N_mm2']*I),
        'roller_core_deflection_mm_6N_central_670span':6*p['roller_bearing_span_mm']**3/(48*p['extrusion_E_N_mm2']*I),
        'roller_core_mass_kg':pi/4*(40**2-37**2)*630*2700e-9,
        'rigid_core_nominal_glass_clearance_mm':p['roller_downstop_z_mm']-p['roller_core_OD_mm']/2},
      'contact':{'assumed_head_weight_N':W,'effective_unbalanced_contact_N':effective_W,'required_spring_extension_mm_ignoring_initial_tension':extension,
        'force_change_per_mm_approx_N':2*p['spring_rate_each_N_mm'],'force_at_5mm_up_approx_N':p['contact_target_N']+2*p['spring_rate_each_N_mm']*p['roller_upstroke_mm'],
        'contact_with_shear_nominal_lower_N':p['contact_target_N']/(1+p['coupon_friction_coefficient']*p['roller_axis_z_mm']/p['head_pivot_arm_mm']),
        'contact_with_shear_nominal_upper_N':p['contact_target_N']/(1-p['coupon_friction_coefficient']*p['roller_axis_z_mm']/p['head_pivot_arm_mm']),
        'contact_with_shear_up5_upper_N':(p['contact_target_N']+2*p['spring_rate_each_N_mm']*p['roller_upstroke_mm'])/(1-p['coupon_friction_coefficient']*(p['roller_axis_z_mm']-p['roller_upstroke_mm'])/p['head_pivot_arm_mm']),
        'contact_with_shear_down1_lower_N':(p['contact_target_N']-2*p['spring_rate_each_N_mm']*(p['roller_axis_z_mm']-p['roller_downstop_z_mm']))/(1+p['coupon_friction_coefficient']*p['roller_downstop_z_mm']/p['head_pivot_arm_mm']),
        'estimated_roller_torque_Nm_mu06_6N':p['coupon_friction_coefficient']*p['contact_max_N']*motor_r+.01,
        'required_motor_torque_Nm_with_reduction':(p['coupon_friction_coefficient']*p['contact_max_N']*motor_r+.01)/(p['roller_drive_ratio']*.85),
        'roller_surface_speed_m_s':pi*p['roller_finished_OD_mm']/1000*p['roller_rpm']/60,
        'lift_pivot_rotation_deg':math.degrees(math.asin(p['roller_manual_lift_mm']/p['head_pivot_arm_mm']))},
      'fluid':{'pass_s':pass_s,'nominal_full_three_zone_pass_mL':p['pump_nominal_mL_min']*3*pass_s/60,'nominal_prime_mL':prime,
        'nominal_available_mL_after_reserve_and_prime':p['reservoir_working_fill_mL']-p['low_water_reserve_mL']-prime,
        'tube_Re':4*(Q*1000)/(pi*D*.001),'tube_loss_kPa':loss/1000,'orifice_loss_kPa':orifice/1000,
        'hydrostatic_lift_kPa':1000*g*p['outlet_lift_mm']/1000/1000,'total_required_pressure_kPa_estimate':(loss+orifice+1000*g*p['outlet_lift_mm']/1000)/1000,
        'nominal_old_tank_internal_L':(.194*.094*.049-3*(.094*.049-.010*.010)*.003)*1000,
        'installed_flow_verified':False,'nominal_zone_centres_mm':[105,315,525],
        'emitters_y_mm':[17.5+35*n for n in range(18)]},
      'power':{'phase_peak_A':p['stepper_run_A_rms']*math.sqrt(2),'stepper_copper_loss_cold_estimate_W':2*p['stepper_run_A_rms']**2*p['stepper_phase_R_ohm'],
        'regulated12V_design_A':p['pump_count']*p['pump_design_W_each']/12+p['roller_current_limit_A']+p['relay_coil_W']/12+12/p.get('bleeder_R_ohm',1000)+3*p.get('opto_input_design_A',.006),
        'regulated12V_converter_nominal_headroom_ratio':2.5/(p['pump_count']*p['pump_design_W_each']/12+p['roller_current_limit_A']+p['relay_coil_W']/12+12/p.get('bleeder_R_ohm',1000)+3*p.get('opto_input_design_A',.006)),
        'average_output_budget_W':avg,'simultaneous_peak_output_budget_W':peak,'battery_peak_input_A_at_minV_eta085':peak/(p['battery_run_min_V']*.85),
        'battery_nameplate_Wh':battWh,'illustrative_usable_load_Wh':battWh*p['battery_energy_fraction']*p['overall_conversion_eta'],
        'illustrative_runtime_min':60*battWh*p['battery_energy_fraction']*p['overall_conversion_eta']/avg,
        'battery_ADC_V_at15V':15*22/(100+22),'roller_current_limit_A_nominal':(3.3*15/(10+15))/(2490*.001),
        'main_wire_drop_V_16AWG_1m_loop_at_peak':.01317*peak/(p['battery_run_min_V']*.85)},
      'timing':{'controlled_decel_distance_mm':p['speed_mm_s']**2/(2*p['acceleration_mm_s2']),
        'travel_before_WD_disable_bound_mm':p['speed_mm_s']*(p['external_watchdog_max_ms']+p['relay_release_budget_ms'])/1000,
        'lease_plus_controlled_decel_scenario_mm':p['speed_mm_s']*p['command_lease_ms']/1000+p['speed_mm_s']**2/(2*p['acceleration_mm_s2']),
        'power_cut_coast_distance_mm':None,'power_cut_coast_note':'Must measure; commanded deceleration does not apply after power interruption'},
      'camera':{'footprint_X_mm':2*p['camera_height_mm']*math.tan(math.radians(p['camera_HFOV_deg']/2)),
        'footprint_Y_mm':2*p['camera_height_mm']*math.tan(math.radians(p['camera_VFOV_deg']/2))},
      'historical_reconciliation':{'old_traction_ratio_with_roller':.3*oldN/(10*g*math.sin(math.radians(10))+.047*oldN+.45*15),
        'frame_formula_load_per_side_N':4*145*2579.6/2000,'old_frame_capacity_approved':False},
      'unknowns':[k for k,v in source['parameters'].items() if v['value'] is None]}
    return source,result
def main():
    source,result=calculate();out=ROOT/'calculations';out.mkdir(exist_ok=True)
    (out/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    with (ROOT/'parameter-register.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['parameter','value','unit','status','source'])
        for key,r in source['parameters'].items():w.writerow([key,json.dumps(r['value']),r['unit'],r['status'],r['source']])
    lines=['# Calculated results','',f'Revision {source["revision"]}. Every result below is analytical. Inputs: [parameter register](../parameter-register.csv). Recompute with `python tools/calculate.py` from this package directory.','']
    for group,values in result.items():
        if not isinstance(values,dict):continue
        lines += [f'## {group.replace("_"," ").title()}','','| Quantity | Result |','|---|---|']
        for key,value in values.items():
            if isinstance(value,float):value=f'{value:.6g}'
            lines.append(f'| {key} | {value} |')
        lines.append('')
    (out/'results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'revision':source['revision'],'drawbar_torque_Nm':result['drive']['required_operating_torque_Nm'],'power_peak_W':result['power']['simultaneous_peak_output_budget_W'],'unknowns':len(result['unknowns'])}))
if __name__=='__main__':main()
