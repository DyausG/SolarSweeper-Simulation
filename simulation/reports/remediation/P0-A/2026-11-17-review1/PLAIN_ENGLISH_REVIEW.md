# P0-A review in plain English — PARTIAL

The stopping repair works in the virtual controller cases checked. Leaks and jams remove actuator permission; healthy DISARM and command loss slow the carriage before power is disabled. The virtual world continues after a job ends, exposing remaining movement and electrical decay. The backend waits for suitable controller messages before confirming outputs are off, and checks virtual physical settling separately.

One display problem prevents full sign-off. Once the dashboard has shown **“outputs off confirmed by serial”**, losing the dashboard connection can leave that reassuring message on screen indefinitely. Even a failure fetching the fleet table can hide fresh information that says a stop is pending. The separate “quiet” message can also remain stale.

The needed correction is small: make those stop and settling messages expire when fresh data stops arriving, and let a fleet-table failure leave stop reporting operational. This does not require starting P0-B or rebuilding the dashboard.

The full suite passed all 25 tests again. Nine additional adversarial conditions and independent checks of 24 recorded stop traces passed. A real local HTTP test also showed pending-to-confirmed stopping and continued simulation time after completion. A new JavaScript test reproduces the stale-display defect and fails acceptance. Browser visual testing could not finish because the computer-use tool stopped on an unsupported browser policy configuration.

The locked baseline, original audit and earlier P0-A evidence remain unchanged. No physical hardware was operated. The simulated stopping distances and voltage decay still depend on assumptions; they do not prove how the real robot will stop.

**Recommendation: keep the working repairs, fix the stale stop messages, then review that evidence before authorizing P0-B.** The detailed findings and supporting links are in the [technical review](REVIEW.md).
