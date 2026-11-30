"""One-time EC01 authoritative-document migration. Do not rerun after later design changes."""
from pathlib import Path
import json
R=Path(__file__).resolve().parents[1]
SPEC='''# Mechanical specification - HW-V1-A / EC01

The active architecture remains the full independently supported horizontal gantry, 630 mm transverse cleaning target, 1,200 mm stroke and stationary260 mm utility shelf. No miniaturized PoC or budget-driven redesign is selected. This specification and [parameters](parameters.json), [cut list](cut-list.csv), [supplier interfaces](supplier-interfaces.csv), [envelope CAD](cad/README.md) and [engineering checks](calculations/engineering-checks.md) govern together. No fabrication release.

The user explicitly confirmed that the module is unidentified and unmeasured. [Module inputs](module-release-inputs.json) remain null. Historical2000x1000 is not adopted;630 is a selected cleaning target, not a verified glass width. Actual module fit, permitted contact and cleaning method remain blocked.

## Datum, frame and non-obstructing supports

X follows travel, Y crosses the roller, Z is up from a reference workplaneZ0. A measured laboratory surrogate can establish this datum without inventing a PV module. Carriage/roller centre absoluteX150..1350 equals logical0..1200. Guides1500 long, centresY+/-390/Z100; beltsY+/-420/Z60; moving bridge860 long/centreZ150/strong40 vertical. Six guide attachments atX0/750/1500.

EC01 corrects the earlier support interference: lower running wheels cannot cross a support directly below their track, and the cleaning head cannot cross a transverse bar aboveZ0. Fixed transverse members now have centreZ-80/topZ-60. Six160 mm outboard side posts atY+/-450 runZ-60..100. Each carries a6 mm6061 bracket,40 wide alongX and50 mm lateral cantilever to the rail outer web. Rail mounting face staysZ83..117, clear of upper/lower tracks. Actual profile slots/bolt template are supplier holds.

Carriage plates are inboard atY+/-375. Nominal lower carriage envelopeZ55 clears fixed supports by115 mm; belt-to-side-post lateral gap15.5 mm. These are controlled-envelope checks, not delivered-wheel fit. No fixed bracket may cross wheel, capture or belt paths. All clearances require as-built confirmation.

Fixed crossmembers920 atX0/1500/1760;1000 atX750. Camera postsY+/-480,1260 long, runZ-60..1200; upper1000 member occupiesZ1200..1240. Optical centreZ1100 on100 mm drop mount. Bridge-end/post-inner-face gap30 mm. Earlier860 camera/support members were incompatible with these clearances. Moving bridge860, guide spacing780, stroke1200 and utility shelf260 remain selected.

Base/shelf longitudinal members centreZ-300/top-280. Eight180 standoffs endZ-100 under40-high crossmembers. Feet/bench datum remains measured; require>=25 mm clearance below the lowest fixed member. Four positive bench anchors/clamps, each specified>=500 N lateral rating, supplement feet; friction is not anchorage. Mast/bracing/end templates and actual bench strength remain open. Approximate structural envelope1780X x1060Y, topZ1240; exact guards/feet/utility height still held.

The actual module needs its own maker-compatible cradle. Crossmember topZ-60 must clear its real rear surface/junction box/cables. Machine deadweight does not load PV glass; remaining roller reaction is not thereby safe. Compatibility requirements include at least650 exposed glass width for630 sleeve+10 each side, and typically overall width<=720 to retain>=10 mm from inboard guide plates. These are design constraints to check against the eventual module, not module measurements. Actual longitudinal ROI/frame-height/recess checks remain open.

## Carriage, capture, belts and limits

Each200x90x4 carriage blank spansX+/-100,Z55..145. Central top notchX-12..12,Z128..145 clears the20-wide bridge undersideZ130. Remaining side tabs require verified attachment brackets. Four wheel reference stationsX+/-65, nominal upper/lower envelope centresZ132/68, maximum24ODx12wide are purchase/clearance bounds, not a drill template or proof that generic V wheels fit. Require matched supplier profile/contact/eccentric/axle data.

Two bolted C-capture lips per rail atX+/-90,16 mm long, clear nominal wheel envelopes by5 mm. Measured running lip clearance0.5-1.0, no normal rubbing; no printed retention load path. Separate upward50 N screen remains provisional. Old50 N lateral screen is retired: one-sided20 N propulsion creates8.4 Nm yaw and64.6 N lateral reaction if one130 mm station couple takes it. Require100 N operating lateral proof per carriage. Provisional abnormal100 N axial load requires410 N lateral proof per carriage after1.25 factor. **100 N is not a verified maximum motor force.** Bound actual cold/high-supply pull and obtain supplier ratings before accepting fault proof loads; raise/revise them if actual force is higher. Do not improvise proof tests on an unapproved fixture.

Two9 mm HTD3M open loops, each both ends clamped to its carriage;20T drive pulleysX30/Y+/-420;20T returnsX1470. Common8x940 shaft, four support centresY-440/-380/+380/+440; return stubs8x50 with two bearings each. Stationary17HS19 motor,5-to-8 clamping coupling, guarded nips. Nominal3012 belt length each before actual clamp-gap/path/tension trim,7 m stock. At least12 teeth/36 mm per tail,125 N clamp proof. Return adjustment+/-10; equal15 N/span pretension, capped by vendor limit.

For operating20 N on one side, tight/slack25/5 N. At abnormal100 N this pretension cannot keep both spans taut: loss of positive drive/reference is possible, so capture/barriers remain independent. Require supplier belt working tension>=200 N, tooth capacity at20T and effectiveEA>=29,400 N for0.5 mm compliance allocation. These are purchase requirements, not verified ratings. Skew allocation0.25 initial square+0.10 joints+0.0606 shaft+0.50 belt+0.05 measurement=0.9606 mm against1 mm; actual stiffness/play must close it. Common shaft homing cannot independently square misassembled rails.

Two NC homes atabsoluteX150, one per rail. Seek5 mm/s,<=1300 mm total/270 s; edge agreement<=0.5 mm,5 mm backoff with both inputs clearing, reapproach1 mm/s. Failure to clear is a fault. Four NC hard tripsX135/1365 open coil chain; barriers centreX100/1400 leave35 mm. Barrier static proof125 N is separate from impact/coast testing. No software bypass of a held hard trip; isolate, inspect and manually move clear.

Traverse25 mm/s, commanded acceleration100 mm/s2. Design20 N means total equivalent translating resistance, including fixture drag.0.2247 Nm requires85% assumed transmission efficiency. Subtract measured guide/service drag when adding a brake load; an extra20 N external payload is a stronger, different test. Running torque atVM11.0 minimum/nominal1 A RMS is unmeasured. Holding torque is neither running proof nor an upper force limit. Current listing1.6 ohm differs from older1.4 ohm evidence; confirm delivered revision/R.

## Head and roller geometry

Tube630 active/40OD/1.5 wall6063; approximately50 finished sleeveOD.8x740304 shaft,608-2RS centresY+/-335, core ends+/-315. Clamped hubs must transfer bending moment to20 mm shaft stubs. Piecewise rigid-hub beam calculation0.01091 mm at6 N does not verify hub rigidity, sleeve/shaft selfweight, belt load or runout. No press-fit pressure claim retained.

Head platesY+/-335, fixed drop platesY+/-350 give12 mm face gap. Two8x40 pivot stubs replace30 mm stubs. PivotX+60,Z24 relative to rollerX0,Z24; shelves/drop attachments require a supplier-matched sweep. Coincident fixed/moving plate planes are prohibited.

Roller motor body points inboard(+Y) fromfaceY-345; shaft points-Y, pulleysY-355. Controlled body envelope<=40 diameter x100 long and useful shaft projection>=15 are supplier requirements, NOT measured FIT0492-B dimensions. Outboard body orientation risks rail intrusion. Left head plate has top-open notchX-20..22,Z63..100; actual motor fasteners/bracket held. Nominal body/rail gap35, notch-floor gap2.3, and>15 mm motor/bridge gap at10 mm head lift under selected envelopes. Terminals, belt guards and actual body must fit.

20T motor/30T roller,HTD3M9 belt198,centre61.3+/-3. Start20 rpm,coupon target60; bottom pile toward-X during+X cleaning. Hall1 pulse/rev needs timeout consistent with3 s/pulse at20 rpm.0.8 A current limit is not a contact torque safety limit. Manual10 lift/two retained pins; no lift motor/sensor. Operator must verify pins/clearance before bench travel. Return/inspection needs manual lift/park or explicit occlusion masking.

Two retained0.15 N/mm springs, nominal50 free hook length, initial tension<=1 N, rated extension>=30, independent30 adjustment. Measured complete wet/dry head reaction/CG governs, not assumed1.3 kg/CG20. Example zero-spring8.502 N and static coupon3 N imply18.34 extension only atzero initial tension. Rising toward overhead anchors SHORTENS springs; counterbalance falls and contact can increase. Earlier wording that upward motion stretches the springs was incorrect; the force-trend sign was already correct.2-6 N is a coupon range, not a PV-safe load; map both end forces, stroke, wet mass and directions.

Upward working5, pinned lift10, downstopaxis>=23. Nominal rigid-core gap3 before all errors cannot establish safety. Require>=2 mm measured hard clearance throughout actual allowed envelope, force map and broken-spring screen. Raised sleeve nominal9 mm gap above flat datum still needs actual guard/runout/obstacle inspection. No actual module contact is released.

## Fluid, retained utility shelf and perception

The260 shelf stays. Dry enclosure/battery above containment flood level, outside spill paths; separate underslung tray floorZ-200. Purchased vented2 L HDPE reservoir is not dimensioned until identified. Mark1 L by weighed fill/reserve200 mL; mount so highest working waterZ<=-40, at least50 below outletsZ10. Do not place reservoir on upper deck then claim it is below outlets. Two25x3x300 steel hanger blanks included; actual tray/fastener/feet clearance and>=2.2 L containment require review.

Three NKP12V L-mount siliconeS08 pumps, independent pickups,2.5x4.5 pump tube to3x5 extensions/barbs. Three nominal1500 runs; actual routing/prime losses required. Three210 applicators/six0.5 holes/35 pitch, zone centres105/315/525 fromsleeve-left, leading+35X,outletZ10. Stopped dosing first.55 mL/min zero-pressure and4.48 kPa routing estimate do not prove installed flow, selective coverage or no siphon. All wet connectors/power physically disconnected for traverse bench.

Pi5 2 GB/C3 standard/cooler remain overhead, optical1100,image horizontalaxisX;200 CSI and protected local5 V converter.1429x823 ideal footprint is analytical; mode/crop/distortion/occlusion and actual-module ROI need calibration. CSED hardware interfaces preserved; no software migration or physical performance claimed. Indoor horizontal only.
'''
MANUF='''# Manufacturing and assembly controls - HW-V1-A / EC01

No procurement/fabrication release. Full frame, moving bridge and260 shelf remain the build target. [Mechanical specification](mechanical-specification.md), [cut list](cut-list.csv), [supplier register](supplier-interfaces.csv), [envelope CAD](cad/README.md) and [bench procedure](bench/README.md) govern. Vendor templates/native solids remain required; DXF envelopes are not production CAD.

## Materials, cuts and interfaces

Plan seven3000 mm20x40 stock bars, strong40 vertical where calculated, certifiedI>=40000 mm4/S>=2000 mm3. Finished18,060 mm fits7 bars under generated nesting with3 mm cut kerf/10 mm trim perbar; actual usable stock/saw/nesting quote still needs confirmation. Fixed920/1000 supports,1260 camera posts and six160 rail side posts are included. Moving bridge remains860. Check actual profile/material/slot and wheel engagement, not envelope alone.

Carriage blanks200x90x4 6061-T6, central24 wide top notchZ128..145, inboardY+/-375. Wheel referenceX+/-65, captureX+/-90/16long; axle holes and lip contour HOLD to delivered kit/profile. Verify whole stroke past fixed supports. Six6 mm6061 brackets40wide/50cantilever on outboard risersY450 attach outer web without crossing tracks. Nominal two slot mountsZ90/110 are requirements, not a drill template. Ideal50 N cantilever sag0.0419/stress10.42 MPa excludes joints; require each rail-mount fastener/interface>=500 N in declared direction or a reviewed redistribution.

Head100x90x3, lower-leftX-20/Z10;2x24+0.2 clearance ports atlocal20/14,80/14, not bearing fits. Left plate top-open motor notchX-20..22,Z63..100. Fixed drop170x45x3 atY+/-350, movinghead+/-335;90x45x3 shelf attachments and motor fasteners HOLD. Pivot stubs8x40(2). No overlapping fixed/moving plates. Motor body inboard; delivered body/shaft/terminals fit required envelope.

Core40OD37IDx630; shafts8x740 roller,8x940sync,8x50returns. Hubs15pilot+5flange/OD<=40, pilot clearance0.05-0.15 toMEASURED tubeID.608 split seats22.00-22.03 after OD check; shaft actual sliding clearance0-0.015,Ra<=1.6 um target. Clamp/moment-transfer proof required; no unsupported press fit. Captures/anchors/barriers/guards mechanically retained; no printed safety load path.

Noncritical cut+/-0.5, plate outline+/-0.3, ordinary holes+/-0.2; HOLD overrides these. Initial rail parallelism<=0.5/1500,height<=0.3,square<=0.25,rollerendheight<=0.5,sleeveTIR<=0.5. Actual force map and>=2 mm hard clearance govern contact release, not nominal tolerance arithmetic. Fastener torque comes from supplier data, not a guessed M5 torque.

## Assembly order after explicit approval

1. Confirm actual supplier interfaces/ratings, review envelope checks and issue native-solid assembly/production templates/neutral export. Actual module fit remains separately blocked. Do not edit historical CAD.
2. Assemble full base/shelf and below-plane supports; fit six outboard side posts/web brackets, then rails and outboard camera stand. Anchor to reviewed bench, measure level/twist and mast stability. No member crosses running tracks or cleaning volume.
3. Hand-fit both four-wheel carriages/inboard notched plates/bridge brackets/Ccapture/barriers. Sweep full stroke. Old50 N lateral test retired; qualify100 N operating and measured-fault-derived abnormal case under approved load fixture. Do not turn a paper proof target into an uncontrolled physical test.
4. Fit one stationary motor/common shaft/four bearings, two returns/two bearings each, clamps and equal tension belts. Square manually;125 N clamp proof and vendor stiffness/tooth evidence. Actual path verified before trimming.
5. Wire corrected circuit: physicalNC chain, protected optos,WD-toRUN,edge-reset,bleeders,drivers/fuses/gated sensing. Independent electrical review/continuity/polarity before power, actuators disconnected. No breadboard/Dupont motor power.
6. Execute G1/G2 on the SAME full frame: head pinned up, water/roller power physically disconnected, initial low speed then25. Independent position/cutoff/coast/local telemetry records. No routine barrier impacts.
7. Measure wet/dry head mass/reaction, hubs/springs/clearances, then coupon force/abrasion trials. Install underslung reservoir/tray and calibrate wet systems later. Actual-module use only after identity/instructions/geometry/contact evidence.

The [pre-EC01 archive](verification/EC01/HW-V1-A-before-EC01.zip) preserves the previous package. All physical gates remain NOT RUN. Shop drawings, supplier fit, exact bracket/guard/utility details, electrical review and explicit spending/fabrication approval remain required.
'''
def main():
    for n,s in [('mechanical-specification.md',SPEC),('manufacturing.md',MANUF)]: (R/n).write_text(s,encoding='utf-8')
    readme='''# SolarSweeper hardware baseline - HW-V1-A / EC01

**ACTIVE ARCHITECTURE | ENGINEERING BASELINE | NOT FOR PROCUREMENT OR FABRICATION**

Full independently supported horizontal gantry,630 mm cleaning target,1200 mm longitudinal travel,860 mm moving bridge, two synchronized belts/common shaft, eight passive guide wheels, floating powered roller, three peristaltic zones and stationary battery/reservoir on the retained260 mm utility shelf. Pico H owns actuation; overheadPi/C3 preserves CSED interfaces. No miniaturized PoC or budget-driven architecture replacement is selected.

The actual module remains unidentified/unmeasured by explicit user confirmation. **Design verification advanced; physical validation is NOT RUN.** Fixed support/camera/head datum conflicts were corrected without changing this architecture. The exact reference BTTV1.3 interface is documented; actual supplier fit, native solids, motor pull, electrical behavior and as-built performance remain open.

| Authority / deliverable | Purpose |
|---|---|
| [EC01 engineering review](engineering-review-EC01.md) and [readiness](readiness.json) | Resolved design decisions, genuine blockers and next milestone. |
| [Mechanical specification](mechanical-specification.md), [parameters](parameters.json), [parameter CSV](parameter-register.csv) | Selected dimensions, loads and evidence classes; actual-module fields staynull. |
| [Module release inputs](module-release-inputs.json), [supplier interfaces](supplier-interfaces.csv) | What can be closed on documentation and what needs a real part/measurement. |
| [Controlled CAD envelopes](cad/README.md) and [drawings](drawings/README.md) | New millimetreDXF/JSON datum model and dimensioned engineering PDF/SVGs; no original CAD modification or production-solid claim. |
| [Calculation methods](calculations/methods.md), [results](calculations/results.md), [EC01 checks](calculations/engineering-checks.md) | Drive, variable-EI roller, bracket, yaw, torsion, stiffness, current, decay and stock nesting. |
| [Electrical](electrical.md), [driver terminals](driver-interface.csv), [Pico pins](pico-pin-map.csv), [netlist](electrical-netlist.csv), [connectors](connectors.csv), [wire/fuses](wire-fuse-schedule.csv) | Exact reference board and corrected reset/transient/power interfaces. |
| [Interface contract](interfaces.md), [bench package](bench/README.md) | Pico implementation requirements, locked raised-head profile, passive logger, telemetry schema and measurement evaluator. No firmware binary/migration claimed. |
| [BOM](bom.csv), [cost record](budget.md), [cut list](cut-list.csv), [manufacturing](manufacturing.md) |76 lines including side supports/anchors, retained frame/shelf, materials and assembly controls. |
| [Decisions](decisions.md), [validation](validation.md), [sources](sources.md) | Reopening conditions, measurable gates and primary/historical evidence. |
| [Documentation checks](verification/documentation-checks.md), [EC01 checks](verification/EC01/checks.json), [prior archive](verification/EC01/HW-V1-A-before-EC01.zip) | Reproducibility, preservation and explicit scope of evidence. |

Current planning total **INR97,012.18**, including tax allowance/freight/contingency, exceeds the earlier30,000 ceiling. It is not a verified landed quote or affordability claim. Funding is a procurement hold, not a reason to alter this active architecture during EC01. No procurement/fabrication has occurred.

Recompute normal outputs from this directory (bundled Python required forNumPy/ReportLab/pypdf):

```powershell
python tools/calculate.py
python tools/build_tables.py
python tools/geometry.py
python tools/engineering_checks.py
python tools/protocol.py
python bench/evaluate_stops.py
python tools/verify.py
```

One-timeec01_parameters.py/ec01_docs.py are change migrations, not routine rebuild commands; do not rerun them over later decisions. Drawing render instructions are in the drawing index. Original CAD access again timed out; no original native mass/fit/interference result is claimed.

**Next executable engineering work:** implement/review/build Pico traverse-only firmware against the locked reference interface, complete supplier-matched native CAD/harness and electrical review. After explicit approval and as-built acceptance, commission the SAME full frame with head pinned up, water disconnected, independent physical E-stop, fault stopping and local telemetry. G1/G2 are not yet released. Actual-module contact remains separately blocked.
'''
    (R/'README.md').write_text(readme,encoding='utf-8')
    validation='''# Readiness and validation - HW-V1-A / EC01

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
'''
    (R/'validation.md').write_text(validation,encoding='utf-8')
    b=json.loads((R/'budget.json').read_text(encoding='utf-8'))
    lines=['# Cost record - HW-V1-A / EC01','','The user has directed that HW-V1-A, full frame and utility shelf remain active. No miniaturization, safety removal or architecture redesign to meet the earlier30,000 ceiling is selected. Cost is tracked as a procurement/authorization hold while engineering proceeds.','', '| Cost basis | INR |','|---|---:|']
    for name,key in [('76-line planning subtotal','planning_subtotal'),('Tax allowance18%,not HSN determination','tax_allowance_18percent_NOT_HSN_DETERMINATION'),('Freight allowance','freight_allowance'),('Contingency15%','contingency_15percent'),('Planning total','planning_total'),('Earlier ceiling','budget_ceiling'),('Planning excess','planning_excess')]:lines.append(f'| {name} | {b[key]:,.2f} |')
    lines += ['','Only Pi5 line has the earlier observed INR listing; all other INR entries remain unquoted allowances. Verified landed total is unknown. Blankettax may double-count an inclusive listing and does not establish GST/importduty; reconcile invoices/FX/freight before procurement. No discounts, donated inventory or free fabrication assumed. Calibrated lab instruments are assumed borrowed, access not confirmed.','', 'EC01 adds the physically required side-support assemblies/positive bench anchors and corrects stock/camera/riser quantities; fabrication/tray hanger allowance is explicit. These changes correct support/clearance/load-path problems within the active architecture. They are not budget optimization.','', 'No procurement or fabrication performed. Obtain exact supplier geometry/ratings and itemized landed quotes, confirm owned inventory, record full-build and incremental costs separately, and obtain explicit approval before spending/building. Do not remove the frame/shelf or substitute another PoC from this record.','']
    (R/'budget.md').write_text('\n'.join(lines),encoding='utf-8')
    d=(R/'decisions.md').read_text(encoding='utf-8').replace('74-line planning total91,448.48','76-line planning total97,012.18').replace('74-line planning total91,448.48','76-line planning total97,012.18')
    d+='''

## EC01 decisions (supersede conflicting earlier layout details)

| ID | Selected decision / reason | Evidence / confidence | Reopen when |
|---|---|---|---|
| D23 | RetainHW-V1-A/fullframe/260shelf; module remainsnull; no30k redesign. | Explicit user direction /high. | User supplies measurements or changes scope. |
| D24 | Below-plane fixedsupports, outboard side-web risers, inboard carriages, outboard camera; fixedlengths920/1000,posts1260; movingbridge860 unchanged. | Demonstrable wheel/head/support collisions in prior implicitlayout;12 envelope checks /medium. | Actual vendor/guard/bolts violate envelopes; native-solid review. |
| D25 | Separate fixed/headplate planesY350/335;40pivotstubs; inboard roller motor/notch. | Controlled-envelope clearance /medium. | Delivered motor/shaft/brackets or head sweep fail. |
| D26 | Exactreference BTTTMC2209V1.3/R110/P1A5RX; currentmanufacturer1.6ohm calculation. | Official schematic/outline and motorlisting /high fordocuments. | Deliveryrevision/continuity/Rsense/current differs. |
| D27 |20Noperating distinct from100Nprovisional abnormal;100Noperating/410Nfault lateral,125Nclamp/barrier, beltEA/tooth/torsion requirements. | Independent yaw/load/compliance calculations /medium. | Actualmaxpull>planningbound, vendorstrength or physical tests fail. |
| D28 | WD also resetsPicoRUN inRUN; guardedPROGRAM openscoil; opto reverse diodes/30VDCswitches/bleeders. | Primary interfaces and transient/RC analysis /medium. | Electricalreview/timing/backfeed/interruption/heldreset tests fail. |
| D29 | Reservoirunderslung,workingwaterZ<=-40; preserveupperdrybay andshelf. | Outletheight/siphonconstraint /high forlayout. | Actualcontainerfillcurve/containment/routing fails. |

No physical result is claimed by these closures. Earlier50N lateral screen, direct under-track rail supports, coincident head/drop planes, implied outboard roller motor and860 camera crossmember are superseded. Selected architecture remainsHW-V1-A; native/supplier/physical validation remains open.
'''
    (R/'decisions.md').write_text(d,encoding='utf-8')
    print('Updated mechanical/manufacturing authorities; architecture remains HW-V1-A.')
if __name__=='__main__':main()
