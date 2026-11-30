
# SolarSweeper hardware baseline - HW-V1-A / EC01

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
