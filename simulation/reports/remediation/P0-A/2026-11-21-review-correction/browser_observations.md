# Live browser checks, 21 November 2026

The Codex in-app browser opened the dashboard served on loopback from a disposable copy of the simulator. The browser checks read the rendered accessibility tree and matched visible text. The simulator used SCN-A01.

| Action | Visible result | Status |
|---|---|---|
| Start Cleaning | FSM showed `HOMING` and the HUD showed `Stop: not requested · Model settling: not yet established (synthetic)`. | Passed |
| E-STOP | FSM showed `EMERGENCY_STOP`, Pico showed `DISARMED`, and the HUD showed `Stop: outputs off confirmed by serial · Model settling: quiet for 100 ms (synthetic)`. | Passed |
| Pause after confirmation | The clock showed `world paused`, the stop-related FSM label showed `STALE`, and both HUD observations showed `stale` even while the server could keep returning the paused snapshot. | Passed |
| Start Cleaning again to resume simulation time | The HUD again showed fresh serial confirmation and synthetic settling. | Passed |
| Stop the isolated HTTP server | The HUD replaced both affirmative observations with `stale`. | Passed |
| Fleet-request failures, delayed/hung responses and the exact 500 ms boundary | These conditions ran in the deterministic JavaScript harness. | Browser Not tested |

The browser tab and disposable server were closed after the checks. The browser run confirms visible transitions. The automated tests check the 500 ms expiry boundary with a controlled clock.
