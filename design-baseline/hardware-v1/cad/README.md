# Controlled datum/envelope CAD - HW-V1-A / EC01

[AutoCAD-compatible DXF](HW-V1-A-EC01-envelopes.dxf), [assembly JSON](assembly-envelopes.json), [clearance checks](geometry-checks.json). Generate with `python tools/geometry.py` from this package. The DXF contains millimetre3DFACE envelopes, full frame and retained utility shelf, carriage atmidstroke and head lifted10 mm. It is new reference geometry; original CAD is untouched.

This is **not supplier-solid/native manufacturing CAD**. Profile slots, real V-contact, fasteners/gussets, shaft-support shapes, bracing ends, belt clamps/capture lips, actual reservoir and actual PV module remain excluded or purchase envelopes. The module object is explicitly null. Do not infer mass, inertia, native interference clearance or fabrication holes from rectangular/cylindrical proxies.

EC01 closes the following datum conflicts analytically:

- Fixed transverse members topZ-60 clear the cleaning workplane. Direct under-track supports were incompatible with lower wheels; rail web is now supported outboard while carriage plates run inboard.
-920/1000 fixed supports, outboard side postsY450 and camera postsY480 clear belt/bridge travel. The bridge remains860 and guide centres780.
- BaseZ-300/180standoffs/supportZ-80 stack is explicit. Camera posts1260 put upper member bottomZ1200 and lensZ1100 on a100 drop mount.
- Central carriage notch gives2 mm nominal clearance around the bridge; fixed/moving head plates have12 mm face gap. Motor body is inboard, with a specified left-head-plate notch.
- Reservoir working-level constraint is below outlets; actual container geometry is not fabricated. Utility tray and dry/battery envelopes remain on the retained260 shelf.

The generated12 clearance checks evaluate selected envelopes and exact rigid-head motion atmanual lift. They do not close supplier interface/guard/bolt/template or as-built tests. Any delivered item outside its envelope reopens the affected calculation/model. Native CAD release requires actual profiles/components, constraints/joints, swept-volume checks, fastener accessibility, accurate mass/CG and production drawings with no unresolved HOLD at manufactured interfaces.

Historical source retries: seven selected module/STEP/IGES reads again timed out after5 s; see [access evidence](../verification/EC01/source-access.json). File metadata does not establish geometry. The prior package is preserved in [pre-EC01 archive](../verification/EC01/HW-V1-A-before-EC01.zip).

The DXF has not been opened or audited by an independent native CAD reader. `audit-readonly.scr` is an optional AutoCAD AUDIT-without-repair script and was not executed. Export generation and JSON envelope checks do not establish native-reader compatibility.
