# Next milestone: full-frame synchronized traverse bench

**HW-V1-A / EC01. Prepared, NOT RELEASED, NOT RUN.** This is the selected full-size frame/860 bridge/1200 stroke/260 utility shelf, not a smaller PoC. No procurement/fabrication is authorized. The actual module is not needed for raised-head motion; actual-module geometry remains a separate release input.

## Required configuration

Head positively pinned10 mm up with both retained pins, actual lowest moving clearance inspected; no lift sensor is assumed. Reservoir/pumps remain part of the architecture but water lines are drained/disconnected and pump/roller electrical connectors andF6-F9 removed. Guard belts, shaft, returns and clamps. Positive frame anchors installed/reviewed. No tilt or PV contact. Use the selected Pico H, one17HS19 motor, confirmed BTTV1.3 driver, two belts/common shaft, fourNC hard switches/twohomes, physical E-stop, watchdog-toRUN and deliberate reset. Fixed Pi/local USB host collects real records; network is irrelevant to stop authority.

The [commissioning profile](commissioning-profile.json) is a design input, not a firmware binary or an as-built signoff. Firmware has not been implemented/build-verified here; no Pico SDK or ARM compiler was found onPATH. [Telemetry schema](telemetry-schema.json) describes host-merged samples. [Passive capture](capture-telemetry.ps1) receives bytes only; it cannot arm/move anything. [Stop evaluator](evaluate_stops.py) evaluates imported measurements; its self-test is explicitly synthetic.

## Work package before any energized travel

1. Resolve supplier guide/profile/side-web mounting, belt stiffness/tooth/clamp ratings, delivered driver/Rsense/UART and motor revision/phase resistance. Build supplier-matched native solids/production template/harness from the full envelope model; close guard/capture/bolt/pivot/utility details. No machine cutting fromDXF envelopes. Confirm bench/anchors and instrument access. Record explicit procurement/fabrication approval before those actions.
2. Implement Pico C++ with this pin map/driver terminal map and versionedUSB contract. Required modules: bounded nonblocking framing/parser; boot/session/sequence/lease authority; safe-output state machine; fixed16microstep generator; TMCUARTCRC/readback; dual-home; bounded acceleration/stop; sensor sampling/validity; externalWDI; nonblocking telemetry. Build with pinned official SDK/toolchain and retain build log/UF2/hash. Host/reference tests do not replace this build.
3. Firmware bench profile permanently NACKs nonzeroROLLER/WET_ZONES and holdsGP5/10/11/12LOW. ENN defaultsHIGH andARMLOW before USB/sensors; no unbounded jog or queued action after fault. First WDI pulses with outputs inhibited must meet external170 ms minimum startup window;>=500 ms ARM inhibit is nonblocking. USB/TX/I2C/driver timeouts must not stall safety servicing. STEP2us high andDIR2us setup are conservative initial timing requirements, later scope-verified.1ms safety scheduler target, no loop section>5ms; externalWDI20ms nominal only after completed control work.
4. Persistent boot-ID journal/atomicity must be reviewed against actual flash timing. No flash erase inRUN. PROGRAM disconnectsWDreset and openscoil;F3/F4 physically removed while flashing. NormalRUN reconnects WD_HEALTH toPicoRUN30. Do not accidentally defeat watchdog for motion.
5. Independently review exact electrical circuit: phase pairs, board pins and VIO3.3, current readback, output caps/bleeders/TVS, protected optos,30VDCinductiveNC contacts, relay/socket/DCbreaking, reset pulse, service poles, fuse/wire coordination and no input backfeed. Verify motor direction with drive uncoupled/secured before setting the positive-direction profile; no unhomed public jog is added. Direction polarity remains an as-built input.

## G1 electrical and drive qualification

All actuators disconnected initially, current-limited source/dummy loads first. Observe boot/reset/USB/power transitions with scope; zero uncommandedSTEP/pump/roller outputs. K1 stays off until valid session/healthy causes/fresh physical reset. Ten repetitions each heldreset atboot, WDI freeze, serial lease expiry, Pi/USB loss, brownout and eachNC trip. Watchdog must both drop K1 and resetRP2040 inRUN; captureGP17/ENN/RUN/K1/VM. No restart when WDO recovers or button stays held. PROGRAM mode coil must remain physically open; program/test switch verified before returningRUN.

Accept actual current0.95-1.05 A RMS initial target and selected current-register/Rsense readback; do not estimate input current as phase current. Start with lower current during wiring checks. DriverVM tested11.0..13.0, externalSMBJ15A retained despite boardSMF28A. ScopeVM<26V, MOSFETdrain<=27V, optoLED reverse<=1V, switched rails<1V within1s, measured relay opening<=20ms fromcoil interruption. Aggregate nominal switchedC<=220uF for the stated decay model. Actual ratings/deratings take precedence; any failure blocks travel.

Running20N equivalent resistance at25mm/s means0.2247Nm at85% assumed efficiency; measure the operating point, not holding torque. In the full carriage brake test, total resisting force is measured fixture drag+externalbrake+ma; lower bound including uncertainty must reach20N. No-load head-up drag allocation<=6N excluding acceleration. Full contact budget9.3N remains later evidence. Measure cold13V maximum pull/jam under approved current/fault configuration to check the provisional100N abnormal structural case. Do not deliberately jam an unqualified guide assembly; first characterize on a secured/approved drive fixture within the full-frame commissioning work package.

Thirty-minute representative drive/coil/converter thermal test, actual case/ambient measurements; initial case ceiling60C or lower vendor limit, no unreported diagnostic faults or current drift. No inference of winding temperature from case alone. Converter all-load tests for future wet stage remain separate if wet branches are isolated. Any source limitation/brownout is a failure, not a passed stop.

## G2 retained synchronized motion

Hand sweep and approved capture/load tests precede power. Normal lateral100N percarriage; provisional abnormal410N percarriage and125N clamp/barrier proof depend on confirmed fault load/vendor interfaces. Bridge twist<=0.25degree at1Nm planning load (or documented equivalent torsional stiffness);5Nm abnormal case needs review. No permanent set/loose fasteners. Do not confuse a large proof target with permission to apply it unsafely.

Start5mm/s, then25mm/s only after stops pass. Twenty out/back cycles atdeclared mass/drag; measured initial square<=0.25mm, dualhome edge difference<=0.5mm, endpoint repeatability<=1mm and left/right skew+uncertainty<=1mm. Use independent left/right references (e.g. dial indicators/linear scale/video calibrated appropriately), not just common-shaft encoder. Encoder x is estimated; actual x staysnull in telemetry unless an independent sensor provides it. Invalidate reference after manual movement, reset, hard trip, jam or unexplained mismatch.

Ten fault-stop repetitions percondition/end atworst approved input/load. Define commonDAQ/video timing and uncertainty beforehand. For hard-trip reserved travel35mm, require **measured displacement fromfault tophysicalrest +position uncertainty +10mm <35mm**. Watchdog total includes230ms detection+relay delay+coast; lease-controlled3.125mm deceleration is not power-cut coast. Capture coil interruption, K1 opening, rail voltage and physical rest separately. No routine barrier strike. If margin fails, lower operating speed/review stop mechanics within HW-V1-A before any further motion.

## Local records and exit evidence

Store identity/config/firmware hashes, exact delivered parts and instruments, fixture/anchor photos, measured mass, sourceV/temperature, calibration, allframe data/rawscope/video, commanded/applied state, reference validity and failure reason. Use [stop template](stop-results-template.csv), then evaluate with the command below. No physical row is supplied; blank data must never pass. Controlled fault IDs are `physical_estop`, `hard_limit_LH1`, `hard_limit_LH2`, `hard_limit_RH1`, `hard_limit_RH2`, `external_watchdog`, `lease_expiry`, `usb_loss`, `pi_power_loss` and `brownout`; unknown IDs are rejected. A passed row is not a completed qualification campaign: the reviewer must still check required repetitions, both ends, loads, instrumentation and raw evidence.

```powershell
python bench/evaluate_stops.py bench/stop-results-template.csv
# After a real run, use its populatedCSV instead of the blank template.
# Capture only (does not send commands):
.\bench\capture-telemetry.ps1 -Port COM3 -Seconds 60 -RunName actual-run-id
```

Exit is a signed G1/G2 evidence bundle and measured operating envelope, not a cleaning/AI/PV-safety claim. G3 contact/fluid and later battery/CSED tests remain NOT RUN. Exact next executable engineering task is to implement/review/build this Pico traverse-only firmware and complete supplier-matched CAD/harness; only after approval/as-built review may the full-frame commissioning sequence be powered.
