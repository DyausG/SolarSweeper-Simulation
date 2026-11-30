# Drawing index / HW-V1-A

[Ten-sheet A3 PDF](hardware-drawings.pdf), updatedHW-V1-A/EC01. All are engineering layouts, **not production CAD or fabrication release**. SVGs preserve the same content;D10 shows the full-frame envelope model. Original CAD is unchanged. Native solids, vendor contact/fastener templates, actual module and as-built clearances remain held.

| Sheet | Content | Editable |
|---|---|---|
| D01 | General arrangement, guides, stroke, utility bay and inspection coordinates | [SVG](D01.svg) |
| D02 | Twin belt routing, shaft supports, clamp lengths, travel limits and barriers | [SVG](D02.svg) |
| D03 | Functional guide/capture section and carriage blanks; vendor wheel template HOLD | [SVG](D03.svg) |
| D04 | Roller suspension, pivot, downstops/lift and transverse shaft stack | [SVG](D04.svg) |
| D05 | Three-zone pump/tube/applicator architecture | [SVG](D05.svg) |
| D06 | Power distribution, fuses, converters and independent actuator rails | [SVG](D06.svg) |
| D07 | NC physical chain, relay seal, watchdog and edge reset | [SVG](D07.svg) |
| D08 | Head-plate blank/clearance ports, hub, shafts and fabrication tolerances | [SVG](D08.svg) |
| D09 | Dry enclosure/overhead compute layout and sensor interfaces | [SVG](D09.svg) |
| D10 | Full retained frame/utility shelf datum-envelope model and EC01 clearance corrections | [SVG](D10.svg) |

Generate with ReportLab: `python tools/draw.py` using bundled Python. Current renders: `pdftoppm -r 100 -png drawings/hardware-drawings.pdf verification/render-EC01/sheet`. Page size420x297mm; schematic views must not be scaled. Dimensions/HOLDs govern. All ten current pages visually checked; see verification/drawing-review.md. Older nine-sheet renders remain historical and are not current release drawings.
