# Readiness and validation - HW-V1-A / EC01

Architecture selected and retained. **G0 partial/design-review-ready; G1/G2 NOT RELEASED and NOT RUN.** No procurement/fabrication authorization executed. [Readiness JSON](readiness.json), [bench procedure](bench/README.md) and [supplier register](supplier-interfaces.csv) are current. Design calculations, document checks and synthetic reference tests are distinct from physical validation.

| Blocker | Evidence needed | Scope blocked |
|---|---|---|
| B01 actual module | Maker/model, overall/glass/recess/rear/Jbox, mounting/cleaning instructions and measuredROI. User confirms all unknown. | Actual-module fit/contact; not raised-head full-frame engineering. |
| B02 purchased mechanics/nativeCAD | Exact railI/S/slots/torsion, matched4-wheel template/contact/rating, web brackets/bolts, beltEA/tooth capacity/clamps, swept native-solid assembly/production drawings. | Fabrication/retained motion release. EnvelopeDXF is not production CAD. |
| B03 motor and force | DeliveredR1.4/1.6 revision, phase pairs/direction, carrierR110/continuity, actual20N/25mm/s/VM11..13 operating point and maximum cold/high-input pull. | Torque/current/mechanical fault load freeze.100N abnormalcase is not a force cap. |
| B04 full assembly loads | Actual moving/head mass/CG/reaction, joint/sag/torsion/rail alignment, anchor/bench strength, guide proof and clearances. | Powered full-frame motion; head force/contact separately later. |
| B05 electrical | Exact OVP/charger/relay/DCswitch/fuse parts, correctedWD-toRUN/service/opto/bleeder wiring, startup/backfeed/current/thermal/transient/reset review and tests. | Any energized bench. |
| B06 stop/capture | Scope plus independent motion/reference measurements, all hard/WD/lease faults, heldreset and brownout; worst travel+uncertainty+10<35mm. | Operating safety/stopping claim. |
| B07 wet/contact | Complete-headforce map, actual module compatibility, exactpump/duty/installedflow/footprint/drip/siphon, reservoir fill-height curve/containment. | G3 and actual PV use. |
| B08 finance/authorization | Itemized landed quotes incltax/freight/duty/fabrication; explicit spending/fabrication approval. Planning97,012.18, not a quote. | Procurement/fabrication only; no architecture budget redesign selected. |
| B09 implementation | Versioned PicoC++/SDK/toolchain/build, parser/state/timing/HIL evidence; local telemetry and later actualPi benchmark/CSEDsource. | Real motor control/integration. Existing reference codec is not firmware. |

| Gate | Measurable exit | Current status |
|---|---|---|
| G0 design/documents | Consistent datums/quantities/circuits; numerical beam crosscheck, selected-envelope/stock checks; rendered drawings; reviewed supplier/native inputs and responsibilities. | Arithmetic/envelope/reference checks available; supplier/native/reviewer holds OPEN. |
| G1 electrical/drive | Exact parts/wiring reviewed;10 repeated boot/heldreset/WD/lease/USB/Pi/brownout/NC cases. No spontaneous actuation/restart. Current0.95..1.05ARMS; measured operating torque/pull;30min representative thermal test at<=60Ccase or lower vendor bound. VM<26V,Qdrain<=27V,optoLEDreverse<=1V,relayopen<=20ms,rail<1Vwithin1s. WD resetsPico inRUN;PROGRAM physically inhibitscoil. | NOT RUN |
| G2 full-frame travel | Same full frame/shelf,head pinned up,water/roller/pumps disconnected. Qualified capture/web/anchors;100Noperating lateral and fault-derived provisional410N lateral/125N clamp/barrier proof under approved setup.1Nm bridge twist<=0.25deg;5Nm abnormalcase reviewed.20out/back5then25mm/s;endpoint<=1mm,skew+u<=1mm,dualhome<=0.5mm.10faultstops/case/end;displacement+u+10<35;no routinebarrierimpact. | NOT RUN |
| G3 contact/fluid | Measured wet/dry headmass/unbalancedreaction/CG, spring initialtension, force2..6N coupon range,>=2mm hardgap, bothdirections/stroke. Controlled paired cleaning/abrasion trials. Pump10/30/60s x5,qualifieddoseCV<=10%,no30minoff-siphon/leak,measuredfootprint/spill/drip. ActualPV only withB01 compatibility. | NOT RUN |
| G4 CSED integration | Five repeatable inspection->boundedaction->verification->storedrecord cycles;calibratedtargetingerror+wetspread fitsROI;USBcorruption/replay/flood/Pi/network-loss tests. No stale resume or model override. Physical/estimated/null values distinguished. | NOT RUN |
| G5 battery/untethered | Five coldstarts/fulljobs, representative endurance toprotected11.5V cutoff,actualterminalV/current/Wh/water/temp/logs;noRUNcharging,repeatablelow-batterystops. No endurance claim from illustrative68.85min. | NOT RUN |

Test counts/loads are initial engineering qualification requirements, not certification or statistically powered efficacy proof. Calibrate instruments; retain uncertainty and failures. Stop for binding, skew, uncommanded outputs, rail/transient faults, overheating, unexpected force/drip or lost reference. Calculated load tests need approved fixtures; targets do not authorize unsafe force application.

Suggested accountable functions to assign: mechanical integrator, electrical reviewer/integrator, embedded owner, CSED owner and lab supervisor. Do not assume unaccepted assignments. Every record includes hardware/drawing/BOM/config/firmware IDs, source/load/mass/temperature, calibration, rawscope/position/video and fault outcome. Commanded stop, power cut and physical rest are different events.

**Exact next executable engineering milestone:** implement/review/build the Pico full-frame raised-head traverse profile and complete supplier-matched native CAD/harness/electrical review. Then, only after explicit approval/as-built checks, execute G1 followed byG2 on the retained full fixture with physical E-stop and local logs. No procurement/fabrication has started. Architecture HW-V1-A remains active; contact/outdoor/incline releases remain blocked.
