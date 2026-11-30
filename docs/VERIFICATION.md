# Standalone clean-clone verification

30 November 2026 Â· Windows x64 Â· Python 3.12.1 Â· Node.js 24.18.1 Â· Microsoft Edge 158.0.4370.45

The verification began with a fresh authenticated GitHub clone of commit [f4031b3](https://github.com/DyausG/SolarSweeper-Simulation/commit/f4031b39c33714c74a02f8a17cb4739f8b2f7bf9) in a separate temporary directory. No assets were copied from the Capstone workspace into this clone. The GitHub API reported the repository private and owned by `DyausG`.

## Commands and outcomes

The Windows `python` below was an installed Python 3.12.1 interpreter. Git authenticated through the active GitHub CLI account. The verification used its own virtual environment.

```powershell
git clone https://github.com/DyausG/SolarSweeper-Simulation.git
cd SolarSweeper-Simulation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-demo.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools/verify_import.py
.\.venv\Scripts\python.exe simulation/run_simulation.py --list-scenarios
.\.venv\Scripts\python.exe simulation/run_simulation.py --scenario SCN-A03
.\.venv\Scripts\python.exe simulation/tests/run_p0_a_verification.py --artifacts-dir simulation/reports/remediation/local-p0a-01
node --test simulation/tests/test_dashboard_stop_freshness.cjs
node --test simulation/reports/remediation/P0-A/2026-11-21-identity-correction/review_probe.cjs
.\.venv\Scripts\python.exe tools/verify_video.py simulation/demo/integration-preview/SolarSweeper_Simulation_Demo.mp4
.\.venv\Scripts\python.exe simulation/demo/integration-preview/render_preview.py --output .artifacts/reproduced-demo.mp4
.\.venv\Scripts\python.exe tools/verify_video.py .artifacts/reproduced-demo.mp4
```

| Check | Result |
|---|---|
| Dependency installation | NumPy 2.2.6, SciPy 1.15.3, Pillow 13.0.0 and imageio-ffmpeg 0.8.2 installed from pinned manifests. `pip check` passed |
| Repository integrity | All 305 imported inputs and 100 locked EC01 manifest entries matched. The 424 checkable local Markdown path targets resolved. The [four preserved historical references](PROVENANCE.md#excluded-material-and-historical-references) remain outside the standalone scope |
| Standalone scenario | Catalogue listed 21 scenarios. SCN-A03 returned `passed: true` and `COMPLETED` |
| Isolated Python suite | 25/25 tests in 31.107 s, including all 21 scenario subcases and tests for CAD, protocol, backend and P0-A behavior |
| Dashboard automation | 15/15 JavaScript regressions and 2/2 tests replaying captured simulator snapshots |
| Video | Cloned MP4 and independent render each decoded 2,112 frames in 88 s at 1920Ã—1080 / 24 fps, with no decode failures or blank runs. Both files had SHA-256 `3756fef17106afccff13f5faa5314bdb21b00fed8781aa90cf439d81dcefe3c4` |
| Private release | The authenticated IPv4 GitHub asset API download returned HTTP 200 and 25,406,061 bytes with the same SHA-256. The CLI's CDN transfer timed out from the verification host. The checked-in MP4 is also available to repository viewers. [Release](https://github.com/DyausG/SolarSweeper-Simulation/releases/tag/ec01-demo-v1) |
| Original workspace | All 305 imported original inputs matched the pre-import hashes. A separate check against the prior P0-A preservation records found zero mismatches across 510 historical paths |

## Browser smoke test

The clone launched with the documented simulator entry point on a separate loopback port.

```powershell
.\.venv\Scripts\python.exe -u simulation/run_simulation.py --serve --host 127.0.0.1 --port 18841
```

Once the server responded, an isolated headless Edge profile used software WebGL and the real dashboard. The browser received HTTP 200 for the page, JavaScript, state, scenario and fleet requests and all seven OBJ files. The interface populated 21 scenarios and six fleet rows. Clicking **Start Cleaning** moved the FSM to `HOMING` at 0.2 s. Clicking **E-STOP** made the dashboard show `Stop: outputs off confirmed by serial Â· Model settling: quiet for 100 ms (synthetic)`. Both control requests returned HTTP 200. The browser reported zero uncaught JavaScript exceptions. The first attempt navigated before the server was ready. Waiting for HTTP readiness resolved that startup race.

This verification covers portability of the EC01 reference stack on Windows and basic live dashboard operation. It does not resolve the previous geometry audit findings, qualify physical hardware, or provide independent P0-A sign-off. macOS and Linux, optional native physics integrations and teammate services were outside this check. See [current status](../STATUS.md).
