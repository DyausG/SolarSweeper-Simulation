# Mechanical specification - HW-V1-A / EC01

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
