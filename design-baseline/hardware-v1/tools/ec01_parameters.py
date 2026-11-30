"""Apply controlled engineering change EC01 to the same HW-V1-A architecture."""
from pathlib import Path
import json
R=Path(__file__).resolve().parents[1]
def main():
    path=R/'parameters.json';d=json.loads(path.read_text(encoding='utf-8'));p=d['parameters'];d['engineering_change']='EC01';d['architecture_status']='HW-V1-A_ACTIVE_FULL_FRAME_AND_UTILITY_SHELF'
    def put(k,v,u,status,source):p[k]={'value':v,'unit':u,'status':status,'source':source}
    put('stepper_phase_R_ohm',1.6,'ohm at25C','manufacturer specified','S22 current manufacturer page; old S01 drawing reported1.4; delivered revision and measured winding R required')
    put('fixture_width_envelope_mm',1060,'mm','analytical assumption','EC01 motor guardY-560 to outboard camera supportY+500; actual supplier envelope still held')
    put('belt_working_tension_min_N',200,'N','selected','EC01 abnormal100N planning load; vendor tooth/cord/clamp capacity required, not a proven rating')
    put('head_cg_x_assumed_mm',20,'mm toward+X pivot','analytical assumption','Measure complete head; +X pivot is not called rear')
    additions=[
      ('guide_wheel_station_span_mm',130,'mm','selected','D03 X+/-65; verify actual vendor arrangement'),
      ('abnormal_axial_load_N',100,'N','analytical assumption','Abnormal structural planning case, NOT a motor force bound; measure maximum pull/jam before release'),
      ('belt_clamp_proof_N',125,'N perclamp','selected','1.25 times100N abnormal planning load; no slip/permanent set'),
      ('barrier_static_proof_N',125,'N','selected','Separate from impact/stop qualification; actual drive force may require larger value'),
      ('guide_lateral_operating_proof_N',100,'N percarriage','selected','One-sided20N creates8.4Nm yaw; one carriage may take64.6N side couple; old50N lateral screen insufficient'),
      ('guide_lateral_abnormal_proof_N',410,'N percarriage','selected','1.25*100N*420/130=403.85N rounded up; conditional on actual bounded fault load<=100N'),
      ('belt_elastic_skew_budget_mm',0.5,'mm','selected','Conservative fixed-loop compliance allocation; excludes clamp slip and tooth jump'),
      ('initial_square_budget_mm',0.25,'mm','selected','Manual squaring before homing; common shaft cannot independently square rails'),
      ('joint_skew_budget_mm',0.1,'mm','analytical assumption','Guide/coupling play allocation; physical measurement required'),
      ('skew_measurement_uncertainty_mm',0.05,'mm','selected','Required independent instrument uncertainty for skew budget closure'),
      ('maximum_skew_mm',1,'mm','selected','Measured differential position target, with uncertainty included'),
      ('home_agreement_mm',0.5,'mm','selected','EC01 tighter dual-home edge agreement; not automatic axis squaring'),
      ('home_backoff_mm',5,'mm','selected','BothNC homes must clear; then reapproach1mm/s; no hard-chain bypass'),
      ('stepper_sense_R_ohm',0.11,'ohm','manufacturer specified','S23 BTT V1.3 R3/R5=0R11 schematic; delivered carrier must match'),
      ('stepper_current_scale',17,'registervalue','selected','UART vsense0 I_scale_analog0; nominal0.994A RMS at0.11ohm'),
      ('stepper_hold_scale',4,'registervalue','selected','Nominal0.276A RMS; no incline-hold claim'),
      ('stepper_L_mH',3,'mH','manufacturer specified','S22 +/-20%; not a back-EMF/torque model'),
      ('copper_alpha_per_K',0.00393,'1/K','analytical assumption','Copper resistance temperature sensitivity; actual winding temperature is not case temperature'),
      ('stepper_R_delivered_ohm',None,'ohm atknownT','measurement required','Distinguish1.4/1.6 revision and lead resistance'),
      ('driver_fallback_VREF_V',1.2,'V +/-0.05','selected','Safe analog fallback setting; not the UART current formula'),
      ('post_switch_cap_max_uF',220,'uF nominal','selected','Per switched rail aggregate, including carrier capacitors; actual tolerance<=+20%'),
      ('bleeder_R_ohm',1000,'ohm +/-5%','selected','Each VM_STEP and12_ACT toGND;0.5W resistor, no unconditional physical-rest claim'),
      ('opto_input_design_A',0.006,'A each','analytical assumption','Three12V opto inputs with1.8kohm;actualLED/resistor/supply tolerance measured'),
      ('rail_decay_limit_ms',1000,'ms to<1V','selected','After K1 opens; verify actual capacitance and scope waveforms'),
      ('camera_post_spacing_mm',960,'mm','selected','PostsY+/-480 clear moving bridge ends+/-430; earlier implicit inboard posts would obstruct travel'),
      ('camera_support_crossmember_mm',1000,'mm','selected','Fixed X750 station; other supports920; moving bridge remains860'),
      ('camera_post_length_mm',1260,'mm','selected','BottomZ-60/top1200; upper member bottom1200, lens1100 on100mm drop mount'),
      ('camera_post_bottom_z_mm',-60,'mm','selected','Fixed transverse support top BELOW reference workplane; module rear clearance remains open'),
      ('camera_upper_crossmember_mm',1000,'mm','selected','EC01 camera member only; original860 was too short for outboard posts'),
      ('base_centre_z_mm',-300,'mm','selected','Base top-280;180standoffs top-100;crossmember top-60;side posts/brackets carry guide atZ100'),
      ('support_crossmember_mm',920,'mm','selected','Supports atX0/1500/1760;side risersY+/-450 clear beltY+/-420'),
      ('support_crossmember_centre_z_mm',-80,'mm','selected','Top-60 below entire cleaning workplane; direct under-rail supports rejected'),
      ('rail_side_riser_y_mm',450,'mm absoluteY','selected','RiserY440..460;belt envelope<=424.5;outboard mounting arm to railfaceY400'),
      ('rail_side_riser_length_mm',160,'mm','selected','Six20x40 posts fromZ-60to100 outside moving belt and carriage envelopes'),
      ('rail_side_bracket_t_mm',6,'mm','selected','6061-T6 bracket ideal cantilever thickness;actual gussets/bolt template held'),
      ('rail_side_bracket_b_mm',40,'mm alongX','selected','50mm nominal lateral cantilever;no obstruction below rail'),
      ('rail_side_bracket_L_mm',50,'mm','selected','Outboard riserY450 to railouterfaceY400'),
      ('carriage_plate_y_mm',375,'mm absoluteY','selected','Inboard ofrailCL390;outboard web support remains clear'),
      ('capture_station_mm',90,'mm absoluteX fromcarriage','selected','16mm-long lips at+/-90 clear24mm wheel envelopes at+/-65'),
      ('utility_tray_floor_z_mm',-200,'mm','selected','Underslung within retained260mm utility shelf; hanger detail and actual container held'),
      ('reservoir_working_level_max_z_mm',-40,'mm','selected','Measured1L fill level must stay below outletZ10; do not place reservoir on upper dry deck'),
      ('fixed_pivot_plate_y_mm',350,'mm absoluteY','selected','Separate from moving head plateY+/-335; nominal12mm face gap'),
      ('pivot_stub_length_mm',40,'mm','selected','Replaces30mm stub; supports15mm plane offset plus bearing/collar engagement'),
      ('roller_motor_body_max_mm',[40,100],'diameter,length mm','selected','Purchase envelope, NOT measured FIT0492-B dimensions; motor body inboard +Y'),
      ('roller_motor_face_y_mm',-345,'mm','selected','Motor shaft faces-Y, motor/pulley plane atY-355; usable shaft projection>=15mm supplier requirement'),
      ('roller_motor_axis_z_mm',85.3,'mm','selected','24+61.3 nominal belt-centre separation'),
      ('frame_anchor_count',4,'anchors','selected','Positive bench clamps/anchors, each lateral rating>=500N; actual bench attachment reviewed'),
      ('measured_maximum_drive_pull_N',None,'N','measurement required','Cold13V and selected current; holding torque is neither running proof nor a certified upper force bound'),
      ('module_identity',None,'manufacturer/model','measurement required','User explicitly confirmed unidentified/unmeasured during EC01; no historical dimensions adopted')]
    for a in additions:put(*a)
    path.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
    (R/'module-release-inputs.json').write_text(json.dumps({'architecture':'HW-V1-A','change':'EC01','evidence':'Explicit user confirmation: actual module not yet identified or physically measured','manufacturer':None,'model':None,'overall_L_mm':None,'overall_W_mm':None,'glass_L_mm':None,'glass_W_mm':None,'glass_recess_mm':None,'frame_profile':None,'cleaning_instructions':None,'historical_2000x1000':'UNVERIFIED_HISTORICAL_ASSUMPTION','cleaning_span_630':'SELECTED_TARGET_NOT_A_MODULE_MEASUREMENT','release':'Actual-module fit and contact blocked; full-frame raised-head bench can be engineered independently'},indent=2)+'\n',encoding='utf-8')
    print('HW-V1-A/EC01 parameters updated; actual module dimensions remain null.')
if __name__=='__main__':main()
