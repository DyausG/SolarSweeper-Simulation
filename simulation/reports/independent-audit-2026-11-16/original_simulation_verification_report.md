# SolarSweeper Digital Twin & SIL Verification Report

- **Baseline Source:** `HW-V1-A` (HW-V1-A / EC01)
- **Total Scenarios:** 21
- **Passed:** 21
- **Failed:** 0
- **Total Wall Time:** 22.42 s

> [!NOTE]
> Empirical cleaning rates, adhesion coefficients, and visual noise terms in this simulation are parameterized assumptions grounded against the HW-V1-A / EC01 architectural baseline and require physical hardware validation.

## Scenario Matrix (Groups A–F)

| ID | Group | Name | Status | Final FSM | Pico State | Boot ID | Cleanliness (%) | Overall Removed (%) | Water (mL) | PR (Est.) | Latched Faults | Notes |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---|---|
| SCN-A01 | A | Nominal Baseline Clean | **PASS** | `COMPLETED` | `DISARMED` | 1 | 100.0 | 100.0 | 0.0 | 1.0000 | none | All checks satisfied |
| SCN-A02 | A | Uniform Light Atmospheric Dust | **PASS** | `COMPLETED` | `DISARMED` | 1 | 100.0 | 99.8 | 0.0 | 0.9998 | none | All checks satisfied |
| SCN-A03 | A | Heavy Dust + Localized Zone B Bio-Matter | **PASS** | `COMPLETED` | `DISARMED` | 1 | 98.4 | 97.9 | 2.3 | 0.9941 | none | All checks satisfied |
| SCN-A04 | A | Multi-Pass Progressive Cleaning | **PASS** | `COMPLETED` | `DISARMED` | 1 | 97.2 | 96.6 | 4.6 | 0.9895 | none | All checks satisfied |
| SCN-B01 | B | Sun Glare & Diagonal Reflection | **PASS** | `COMPLETED` | `DISARMED` | 1 | 99.9 | 99.8 | 0.0 | 0.9997 | none | All checks satisfied |
| SCN-B02 | B | Partial Tree Shadow Cast | **PASS** | `COMPLETED` | `DISARMED` | 1 | 100.0 | 100.0 | 0.0 | 1.0000 | none | All checks satisfied |
| SCN-B03 | B | Camera Lens Dust Occlusion | **PASS** | `COMPLETED` | `DISARMED` | 1 | 70.5 | 1.7 | 0.0 | 0.8878 | none | All checks satisfied |
| SCN-C01 | C | Mid-Span Mechanical Obstruction | **PASS** | `ERROR` | `FAULT` | 1 | 84.5 | 48.4 | 0.0 | 0.9411 | DRIVER | All checks satisfied |
| SCN-C02 | C | Timing Belt Tooth Slip / Skip | **PASS** | `ERROR` | `FAULT` | 1 | 79.8 | 32.7 | 0.0 | 0.9232 | BELT_SKEW | All checks satisfied |
| SCN-C03 | C | Roller Brush Jam | **PASS** | `ERROR` | `FAULT` | 1 | 72.2 | 7.5 | 0.0 | 0.8944 | ROLLER_JAM | All checks satisfied |
| SCN-C04 | C | Home Limit Switch Wire Break | **PASS** | `ERROR` | `FAULT` | 1 | 70.0 | 0.0 | 0.0 | 0.8859 | LIMIT | All checks satisfied |
| SCN-D01 | D | Reservoir Depletion During Cleaning | **PASS** | `COMPLETED` | `DISARMED` | 1 | 99.1 | 97.7 | 1.5 | 0.9964 | none | All checks satisfied |
| SCN-D02 | D | Fluid Line Rupture / Tray Leakage | **PASS** | `ERROR` | `FAULT` | 1 | 60.6 | 1.7 | 0.0 | 0.8504 | LEAK | All checks satisfied |
| SCN-D03 | D | Clogged Applicator Orifice (Zone A) | **PASS** | `COMPLETED` | `DISARMED` | 1 | 99.5 | 95.7 | 0.0 | 0.9983 | none | All checks satisfied |
| SCN-E01 | E | Battery Voltage Brownout Under Load | **PASS** | `ERROR` | `FAULT` | 1 | 65.0 | 0.0 | 0.0 | 0.8669 | RAIL | All checks satisfied |
| SCN-E02 | E | Host-to-Pico Command Lease Expiry | **PASS** | `ERROR` | `FAULT` | 1 | 69.2 | 12.1 | 0.0 | 0.8829 | LEASE | All checks satisfied |
| SCN-E03 | E | TPS3431 Hardware Watchdog Timeout | **PASS** | `ERROR` | `DISARMED` | 2 | 67.8 | 8.0 | 0.0 | 0.8775 | WATCHDOG_RESET | All checks satisfied |
| SCN-E04 | E | USB CDC Packet CRC Corruption | **PASS** | `COMPLETED` | `DISARMED` | 1 | 99.9 | 99.8 | 0.0 | 0.9998 | none | All checks satisfied |
| SCN-F01 | F | Network Drop & Disk-Backed Telemetry Cache | **PASS** | `COMPLETED` | `DISARMED` | 1 | 99.9 | 99.8 | 0.0 | 0.9998 | none | All checks satisfied |
| SCN-F02 | F | Supervisory Dashboard Emergency Stop | **PASS** | `EMERGENCY_STOP` | `DISARMED` | 1 | 73.4 | 11.5 | 0.0 | 0.8990 | none | All checks satisfied |
| SCN-F03 | F | Multi-Robot Fleet Stress (50 Nodes) | **PASS** | `DRY_CLEANING` | `MOVING` | 1 | 80.9 | 23.6 | 0.0 | 0.9273 | none | All checks satisfied |

## Subsystem Verification Details

### SCN-A01: Nominal Baseline Clean (PASS)

- **Group:** A
- **Runtime:** 8.42 s simulated in 0.281 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=488, Telemetry=86, Retries=0, CorruptedTX=0, MQTTDelivered=86, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.54 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.48 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=0.0
- **Vision Report:** WetMask=`0`, EstDust=`0.0`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-A02: Uniform Light Atmospheric Dust (PASS)

- **Group:** A
- **Runtime:** 105.64 s simulated in 1.294 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6009, Telemetry=1058, Retries=0, CorruptedTX=0, MQTTDelivered=1058, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.0`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-A03: Heavy Dust + Localized Zone B Bio-Matter (PASS)

- **Group:** A
- **Runtime:** 108.80 s simulated in 1.764 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6186, Telemetry=1089, Retries=0, CorruptedTX=0, MQTTDelivered=1089, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=997.7 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.008`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-A04: Multi-Pass Progressive Cleaning (PASS)

- **Group:** A
- **Runtime:** 112.04 s simulated in 1.701 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6373, Telemetry=1122, Retries=0, CorruptedTX=0, MQTTDelivered=1122, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=995.4 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.016`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-B01: Sun Glare & Diagonal Reflection (PASS)

- **Group:** B
- **Runtime:** 105.64 s simulated in 1.373 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6009, Telemetry=1058, Retries=0, CorruptedTX=0, MQTTDelivered=1058, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.062`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-B02: Partial Tree Shadow Cast (PASS)

- **Group:** B
- **Runtime:** 8.42 s simulated in 0.408 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=488, Telemetry=86, Retries=0, CorruptedTX=0, MQTTDelivered=86, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.54 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.48 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=0.0
- **Vision Report:** WetMask=`0`, EstDust=`0.006`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-B03: Camera Lens Dust Occlusion (PASS)

- **Group:** B
- **Runtime:** 8.42 s simulated in 0.376 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=488, Telemetry=86, Retries=0, CorruptedTX=0, MQTTDelivered=86, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.54 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.48 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=0.0
- **Vision Report:** WetMask=`0`, EstDust=`0.555`, Action=`DRY_CLEAN`, Abstain=`True`
- **Assertions:** All checks satisfied

### SCN-C01: Mid-Span Mechanical Obstruction (PASS)

- **Group:** C
- **Runtime:** 32.34 s simulated in 0.628 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=1841, Telemetry=324, Retries=0, CorruptedTX=0, MQTTDelivered=324, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.38 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=594.10 mm, YawSkew=0.003 deg, Contact=3.00 N, RollerRPM=25.0
- **Vision Report:** WetMask=`0`, EstDust=`0.553`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-C02: Timing Belt Tooth Slip / Skip (PASS)

- **Group:** C
- **Runtime:** 24.56 s simulated in 0.513 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=1398, Telemetry=246, Retries=0, CorruptedTX=0, MQTTDelivered=246, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.44 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=400.60 mm, YawSkew=0.615 deg, Contact=3.36 N, RollerRPM=25.0
- **Vision Report:** WetMask=`0`, EstDust=`0.553`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-C03: Roller Brush Jam (PASS)

- **Group:** C
- **Runtime:** 12.06 s simulated in 0.439 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=689, Telemetry=121, Retries=0, CorruptedTX=0, MQTTDelivered=121, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.38 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=88.10 mm, YawSkew=0.001 deg, Contact=3.36 N, RollerRPM=0.0
- **Vision Report:** WetMask=`0`, EstDust=`0.553`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-C04: Home Limit Switch Wire Break (PASS)

- **Group:** C
- **Runtime:** 0.02 s simulated in 0.029 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=7, Telemetry=1, Retries=0, CorruptedTX=0, MQTTDelivered=1, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.55 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=15.00 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=0.0
- **Assertions:** All checks satisfied

### SCN-D01: Reservoir Depletion During Cleaning (PASS)

- **Group:** D
- **Runtime:** 108.80 s simulated in 1.546 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6186, Telemetry=1089, Retries=0, CorruptedTX=0, MQTTDelivered=1089, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=200.0 mL, WaterOK=False, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.006`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-D02: Fluid Line Rupture / Tray Leakage (PASS)

- **Group:** D
- **Runtime:** 8.02 s simulated in 0.098 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=460, Telemetry=81, Retries=0, CorruptedTX=0, MQTTDelivered=81, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.47 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.84 mm, YawSkew=0.001 deg, Contact=2.71 N, RollerRPM=0.0
- **Assertions:** All checks satisfied

### SCN-D03: Clogged Applicator Orifice (Zone A) (PASS)

- **Group:** D
- **Runtime:** 209.16 s simulated in 2.656 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=11887, Telemetry=2093, Retries=0, CorruptedTX=0, MQTTDelivered=2093, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.48 V, Reservoir=995.4 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.008`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-E01: Battery Voltage Brownout Under Load (PASS)

- **Group:** E
- **Runtime:** 0.02 s simulated in 0.030 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=7, Telemetry=1, Retries=0, CorruptedTX=0, MQTTDelivered=1, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=9.65 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=15.00 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=0.0
- **Assertions:** All checks satisfied

### SCN-E02: Host-to-Pico Command Lease Expiry (PASS)

- **Group:** E
- **Runtime:** 14.36 s simulated in 0.359 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`FAULT`, `boot_id=1`
- **Telemetry & Comms:** Commands=802, Telemetry=141, Retries=0, CorruptedTX=0, MQTTDelivered=141, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.52 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=141.60 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=6.6
- **Vision Report:** WetMask=`0`, EstDust=`0.619`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-E03: TPS3431 Hardware Watchdog Timeout (PASS)

- **Group:** E
- **Runtime:** 12.24 s simulated in 0.393 s wall time
- **Terminal States:** Edge FSM=`ERROR`, Pico=`DISARMED`, `boot_id=2`
- **Telemetry & Comms:** Commands=700, Telemetry=123, Retries=0, CorruptedTX=0, MQTTDelivered=123, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.55 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=False
- **Physics Snapshot:** X=92.60 mm, YawSkew=0.001 deg, Contact=3.36 N, RollerRPM=25.0
- **Vision Report:** WetMask=`0`, EstDust=`0.619`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-E04: USB CDC Packet CRC Corruption (PASS)

- **Group:** E
- **Runtime:** 105.64 s simulated in 1.577 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6009, Telemetry=1058, Retries=1514, CorruptedTX=1514, MQTTDelivered=1058, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.0`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-F01: Network Drop & Disk-Backed Telemetry Cache (PASS)

- **Group:** F
- **Runtime:** 105.64 s simulated in 1.831 s wall time
- **Terminal States:** Edge FSM=`COMPLETED`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=6009, Telemetry=1058, Retries=0, CorruptedTX=0, MQTTDelivered=1058, Cached=120, Replayed=120, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.50 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=0.14 mm, YawSkew=0.000 deg, Contact=3.00 N, RollerRPM=17.9
- **Vision Report:** WetMask=`0`, EstDust=`0.0`, Action=`ABSTAIN_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-F02: Supervisory Dashboard Emergency Stop (PASS)

- **Group:** F
- **Runtime:** 14.02 s simulated in 0.490 s wall time
- **Terminal States:** Edge FSM=`EMERGENCY_STOP`, Pico=`DISARMED`, `boot_id=1`
- **Telemetry & Comms:** Commands=804, Telemetry=141, Retries=0, CorruptedTX=0, MQTTDelivered=141, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.55 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=136.60 mm, YawSkew=0.000 deg, Contact=3.36 N, RollerRPM=21.2
- **Vision Report:** WetMask=`0`, EstDust=`0.553`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied

### SCN-F03: Multi-Robot Fleet Stress (50 Nodes) (PASS)

- **Group:** F
- **Runtime:** 20.00 s simulated in 4.607 s wall time
- **Terminal States:** Edge FSM=`DRY_CLEANING`, Pico=`MOVING`, `boot_id=1`
- **Telemetry & Comms:** Commands=1139, Telemetry=200, Retries=0, CorruptedTX=0, MQTTDelivered=200, Cached=0, Replayed=0, SchemaErrors=0
- **Hardware Snapshot:** VBATT_PROT=12.44 V, Reservoir=1000.0 mL, WaterOK=True, ChainOK=True
- **Physics Snapshot:** X=286.60 mm, YawSkew=0.001 deg, Contact=3.36 N, RollerRPM=25.0
- **Vision Report:** WetMask=`0`, EstDust=`0.477`, Action=`DRY_CLEAN`, Abstain=`False`
- **Assertions:** All checks satisfied
