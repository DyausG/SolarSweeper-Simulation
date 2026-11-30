# EC01 engineering verification

ANALYTICAL_AND_NUMERICAL_DESIGN_VERIFICATION_NOT_PHYSICAL_TESTS

## roller_bending

| Quantity | Analytical result |
|---|---|
| piecewise_tube_rigid_hubs_short8mm_stubs_6N_contact_mm | 0.01091414 |
| same_model_abs_load_13N_mm | 0.0236473 |
| uniform_tube_FE_mm | 0.008409507 |
| uniform_tube_closed_form_mm | 0.008409507 |
| FE_relative_error | 1.842171e-11 |
| hub_coupling | Rigid moment transfer assumed; not verified. 13N is an absolute-load sensitivity, not measured force. |

## side_support

| Quantity | Analytical result |
|---|---|
| cantilever_I_mm4 | 720 |
| 50N_at50mm_deflection_mm | 0.04193505 |
| 50N_bending_stress_MPa | 10.41667 |
| bolt_moment_pair_N_20mm_spacing | 125 |
| note | Joint/gusset/Tnut compliance and actual slot pullout unverified |

## bridge_torsion_and_belt_drop

| Quantity | Analytical result |
|---|---|
| normal_torsion_test_Nm | 1 |
| abnormal_torsion_case_Nm | 5 |
| normal_twist_limit_deg | 0.25 |
| conservative_Jt_for1Nm_full780span_mm4 | 6875.494 |
| belt_strand_z_mm | 69.5493 |
| belt_drop_effective_L_mm | 60.4507 |
| drop_20N_deflection_mm | 0.05928724 |
| note | TorsionalJ is not polarI or bendingI.1Nm/5Nm are planning cases; vendor torsion data or full assembly load test required. Drop-arm joints/bolts not qualified. |

## racking

| Quantity | Analytical result |
|---|---|
| one_sided20N_yaw_Nm | 8.4 |
| one_carriage_operating_lateral_N | 64.61538 |
| abnormal100N_yaw_Nm | 42 |
| one_carriage_abnormal_lateral_N | 323.0769 |
| proof_with1p25_factor_N | 403.8462 |
| fault_load_is_bound | False |

## belt

| Quantity | Analytical result |
|---|---|
| EA_min_for0p5mm_N | 29400 |
| skew_budget_total_mm | 0.9605678 |
| note | k>=4EA/L is conservative linear elastic model; vendor stiffness and tooth-jump capacity still required |

## current_and_voltage

| Quantity | Analytical result |
|---|---|
| nominal_IRUN_A_rms | 0.9943689 |
| nominal_IHOLD_A_rms | 0.2762136 |
| IRUN_register | 17 |
| IHOLD_register | 4 |
| cold_1p6ohm_copper_W | 3.164062 |
| maxR25_ohm | 1.76 |
| hot60C_winding_at1A_W | 4.004176 |
| L_over_R_sensitivity_ms | [1.3636363636363635, 2.857142857142857] |
| terminal_motor_coil_rating_V | 3.2 |
| note | 11..13V chopper bus compatible in voltage class; backEMF and actual running torque unknown |

## interruption

| Quantity | Analytical result |
|---|---|
| bleeder_13V_each_W | 0.1778947 |
| maxC_F | 0.000264 |
| worst_RC_decay_13V_to1V_ms | 711.004 |
| windings_energy_conservative_two_phase_peak_J | 0.007938 |
| kinetic3kg25mm_s_J | 0.0009375 |
| open_NC_contact_nominal_transient_V | 24.8 |
| coil_opto_reverse_protection | Antiparallel1N4148 required; scope actual transient |

## nesting

| Quantity | Analytical result |
|---|---|
| stock_bars_3000mm | 7 |
| stock_total_mm | 21000 |
| finished_mm | 18060 |
| assumed_kerf_mm_each | 3 |
| assumed_endtrim_mm_eachbar | 10 |
