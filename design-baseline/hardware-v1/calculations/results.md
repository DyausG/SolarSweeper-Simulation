# Calculated results

Revision HW-V1-A. Every result below is analytical. Inputs: [parameter register](../parameter-register.csv). Recompute with `python tools/calculate.py` from this package directory.

## Drive

| Quantity | Result |
|---|---|
| lead_mm_rev | 60 |
| pitch_radius_mm | 9.5493 |
| rpm | 25 |
| pulse_rate_Hz | 1333.33 |
| microstep_mm | 0.01875 |
| assumed_drag_N | 9.3 |
| design_pull_N | 20 |
| load_budget_ratio | 2.15054 |
| required_operating_torque_Nm | 0.224689 |
| belt_max_tight_N_one_side_takes_full_load | 25 |
| belt_min_slack_N_one_side_takes_full_load | 5 |
| supplier_tension_requirement_over_tight_ratio | 8 |
| open_belt_cut_length_mm_each | 3012 |
| sync_shaft_J_mm4 | 402.124 |
| worst_twist_deg | 0.363407 |
| worst_elastic_edge_skew_mm | 0.0605678 |
| short_bearing_span_deflection_mm_at30N | 0.00347894 |
| shaft_midspan_selfweight_sag_mm | 0.433326 |

## Structure

| Quantity | Result |
|---|---|
| bridge_deflection_mm | 0.179103 |
| rail_deflection_mm_per_750span_at25N | 0.0796111 |
| bridge_stress_MPa_at50N | 4.875 |
| roller_core_I_mm4 | 33666 |
| roller_core_deflection_mm_6N_distributed | 0.00840951 |
| roller_core_deflection_mm_6N_central_670span | 0.0161843 |
| roller_core_mass_kg | 0.308607 |
| rigid_core_nominal_glass_clearance_mm | 3 |

## Contact

| Quantity | Result |
|---|---|
| assumed_head_weight_N | 12.753 |
| effective_unbalanced_contact_N | 8.502 |
| required_spring_extension_mm_ignoring_initial_tension | 18.34 |
| force_change_per_mm_approx_N | 0.3 |
| force_at_5mm_up_approx_N | 4.5 |
| contact_with_shear_nominal_lower_N | 2.41935 |
| contact_with_shear_nominal_upper_N | 3.94737 |
| contact_with_shear_up5_upper_N | 5.55556 |
| contact_with_shear_down1_lower_N | 2.19512 |
| estimated_roller_torque_Nm_mu06_6N | 0.1 |
| required_motor_torque_Nm_with_reduction | 0.0784314 |
| roller_surface_speed_m_s | 0.15708 |
| lift_pivot_rotation_deg | 9.59407 |

## Fluid

| Quantity | Result |
|---|---|
| pass_s | 48 |
| nominal_full_three_zone_pass_mL | 132 |
| nominal_prime_mL | 31.8086 |
| nominal_available_mL_after_reserve_and_prime | 768.191 |
| tube_Re | 389.045 |
| tube_loss_kPa | 0.691636 |
| orifice_loss_kPa | 0.840869 |
| hydrostatic_lift_kPa | 2.943 |
| total_required_pressure_kPa_estimate | 4.4755 |
| nominal_old_tank_internal_L | 0.85301 |
| installed_flow_verified | False |
| nominal_zone_centres_mm | [105, 315, 525] |
| emitters_y_mm | [17.5, 52.5, 87.5, 122.5, 157.5, 192.5, 227.5, 262.5, 297.5, 332.5, 367.5, 402.5, 437.5, 472.5, 507.5, 542.5, 577.5, 612.5] |

## Power

| Quantity | Result |
|---|---|
| phase_peak_A | 1.41421 |
| stepper_copper_loss_cold_estimate_W | 3.2 |
| regulated12V_design_A | 2.16333 |
| regulated12V_converter_nominal_headroom_ratio | 1.15562 |
| average_output_budget_W | 32 |
| simultaneous_peak_output_budget_W | 61.6 |
| battery_peak_input_A_at_minV_eta085 | 6.30179 |
| battery_nameplate_Wh | 86.4 |
| illustrative_usable_load_Wh | 36.72 |
| illustrative_runtime_min | 68.85 |
| battery_ADC_V_at15V | 2.70492 |
| roller_current_limit_A_nominal | 0.795181 |
| main_wire_drop_V_16AWG_1m_loop_at_peak | 0.0829946 |

## Timing

| Quantity | Result |
|---|---|
| controlled_decel_distance_mm | 3.125 |
| travel_before_WD_disable_bound_mm | 6.25 |
| lease_plus_controlled_decel_scenario_mm | 9.375 |
| power_cut_coast_distance_mm | None |
| power_cut_coast_note | Must measure; commanded deceleration does not apply after power interruption |

## Camera

| Quantity | Result |
|---|---|
| footprint_X_mm | 1428.7 |
| footprint_Y_mm | 822.546 |

## Historical Reconciliation

| Quantity | Result |
|---|---|
| old_traction_ratio_with_roller | 0.886402 |
| frame_formula_load_per_side_N | 748.084 |
| old_frame_capacity_approved | False |

