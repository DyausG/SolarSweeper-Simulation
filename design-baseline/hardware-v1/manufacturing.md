# Manufacturing and assembly controls - HW-V1-A / EC01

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
