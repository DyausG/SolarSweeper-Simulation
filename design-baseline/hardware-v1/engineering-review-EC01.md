# Engineering closure review - HW-V1-A / EC01

Architecture remains active: full independently supported frame,630 cleaning target,1200 stroke, one common-shaft twin-belt stepper drive, eight passive guide wheels, floating powered roller, three peristaltic zones, stationary battery/reservoir and retained260 shelf. No budget redesign or miniaturized branch. Original files and the earlier audit remain historical evidence.

## Resolved on engineering evidence

| Issue | EC01 decision / verification | What this does not prove |
|---|---|---|
| Actual-module identity | User confirmed unidentified/unmeasured; every actual geometry field remains null.2000x1000 retired as a dimensional input;630 stays a selected cleaning target. | No module fit/contact release. |
| Under-rail/support collision | Fixed crossmembers topZ-60; outboard160 side posts/web brackets; inboard carriages. No fixed member crosses lower running track/cleaning plane in selected envelopes. | Actual V-profile/wheel/guard/bolt fit. |
| Camera obstruction | Outboard postsY480 with920/1000 fixed supports; camera upper1000,posts1260, opticalZ1100. Moving860 bridge and260 shelf retained. | Mast stability/real camera crop. |
| Head plane/motor clearance | Fixed drop platesY350 versus movinghead335;40 pivot stubs. Bodyinboard+Y; leftplate notch and controlled motor envelope. | Delivered motor geometry, shaft projection, fasteners or physical clearance. |
| Driver ambiguity | Lock reference to BTTTMC2209V1.3; official SCH/outline recovered/inspected. R110;P1A5/RX routesPDN;TX pad may beNC. | Delivery identity/continuity/current/thermal tests. |
| Motor winding evidence | Current manufacturer listing1.6ohm vs earlier1.4. Calculation updated3.2W cold at1A, conservative hot/resistance sensitivity retained; revision confirmation required. | Dynamic torque at11V/current setting. |
|20N versus maximum force |20N is operating total resistance. Abnormal100N is a planning case, not a bound. New yaw/lateral/clamp/barrier proof requirements replace inadequate50N lateral screen. | Maximum jam force, vendor load rating or structural proof. |
| Belt position accuracy | ConservativeEA requirement29.4kN and0.9606mm skew allocation; no microstep-as-accuracy claim. | Real belt elasticity, tooth jump or clamp slip. |
| Roller bending | Piecewise tube+shortshaft FE cross-checked against uniform closed form;6N result0.01091mm under rigid-hub assumption. | Hub stiffness/assembly runout/contact safety. |
| Bridge load completeness | New1Nm normal/5Nm abnormal torsion planning cases; torsionJ not interchangeable with bending/polarI. Direct twist test or supplier torsion evidence required. | Stiffness of actual joints/profile. |
| Watchdog restart | WD_HEALTH also resetsPicoRUN inRUN mode; guardedPROGRAM openscoil and disconnects reset for flashing. Fresh session/reset still required. | Measured reset/coil/coast performance or safety certification. |
| Coil negative transients |30VDC inductive switch requirement and antiparallel protection on opto LEDs. Bleeders/aggregateC criterion yields711ms analytical decay. | Actual overshoot/decay/interruption. |
| Reservoir height | Underslung wetbay, workingwaterZ<=-40; upper-deck reservoir placement is prohibited. | Actual fill-height curve/flow/siphon behavior. |

## Evidence and status

Current mathematical checks are in [engineering calculations](calculations/engineering-checks.md); [geometry checks](cad/geometry-checks.json) concern purchase envelopes. Historical seven-file CAD retries timed out. Prior package51 hashes matched on entry and was archived; current preservation checks record outside-package files separately.

Supplier interfaces are individually tracked in [the register](supplier-interfaces.csv). The exact reference PCB interface can be closed on documentation while delivered hardware remains unverified. Profile/kit/web-mount strength, actual maximum drive pull, effective beltEA/tooth capacity, module geometry, electrical exact OVP/charger and physical tests remain open. No compiler/SDK/firmware binary or real test evidence has been supplied; protocol/reference tools are not Pico implementation.

The corrected BOM includes rail-support assemblies, camera/side-post stock and positive bench anchors. The updated planning total is generated in [budget](budget.json), with tax/freight/contingency. Funding remains a procurement hold; it is not used to replace this architecture. No purchases/fabrication were performed.

## Readiness

Design verification has advanced: datum conflicts corrected, calculations rechecked, board interface documented and measurable tests prepared. G0 remains partial because supplier/native-solid/review inputs are absent. G1/G2 are **not released and not run**. Actual-module contact, outdoor use and inclination remain blocked.

Next executable engineering work is the locked-interface Pico C++ traverse-only implementation/build review and supplier-matched native CAD/harness completion in [the bench procedure](bench/README.md), followed only after approval/as-built checks by electrical safe-boot/reset tests and full-frame head-up/water-disconnected motion with measured stops/local logs. No alternate PoC is authorized by this sequence.
