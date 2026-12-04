# EC01 with Docker Compose

Use Git and Docker with the Compose v2-compatible CLI and Linux containers.
Docker Desktop supplies Linux containers on Windows x64 and macOS. The target
architectures are Linux amd64 and arm64. The first build downloads pinned base
images and dependencies. The project images are built locally.

From the root of this repository:

```sh
git submodule update --init --recursive
docker compose up --build --wait
```

Open the [Capstone dashboard](http://127.0.0.1:8080/) with the local demo
credentials `admin@solarsweeper.com` and `admin123`. Use
[the workbench](http://127.0.0.1:8081/) for the camera, plant, and detailed stop
evidence. The default scenario is SCN-A03. The real C++ FSM and ONNX cascade
run against a virtual camera and Pico. Dashboard power readings are synthetic.
The dashboard’s **Stop latched** indicator reports the daemon’s
acknowledgment. The workbench separately reports Pico output inhibition and
modeled settling. Mosquitto is only reachable inside the Compose network.

```sh
docker compose ps
docker compose logs sim-edge dashboard mqtt
docker compose exec -T dashboard python /app/smoke.py
docker compose --profile tools run --rm --build ml-check
docker compose down
```

The smoke test runs an abort during motion, checks controller and plant
evidence, resets the controller, and runs a cycle through the dashboard. It
checks that the simulator wets only Zone B. Run it with a fresh simulator in
SCN-A03. The dashboard database is a named volume and survives
`docker compose down`.

## Qualification

Run the same build and smoke test on Windows x64 with Docker Desktop, Intel
and Apple Silicon macOS with Docker Desktop, and x64 Linux with Docker
Engine. Record the outputs of `git rev-parse HEAD`, `git submodule status`,
`docker compose images`, and the smoke test for each host. Both image
architectures use the same upstream revisions and model checksums.

To check clean, glare, and occlusion profiles, set `SOLAR_SIM_SCENARIO` to
`SCN-A01`, `SCN-B01`, or `SCN-B03` on the host, then run:

```sh
docker compose up -d --no-build --force-recreate --wait sim-edge
docker compose exec -T dashboard python /app/smoke.py --expect-clean
```

Use `export SOLAR_SIM_SCENARIO=SCN-A01` in a POSIX shell or
`$env:SOLAR_SIM_SCENARIO = 'SCN-A01'` in PowerShell. Clear the override and
recreate `sim-edge` to return to SCN-A03. Broker and dashboard restart checks
can be run with `docker compose restart mqtt` and
`docker compose restart dashboard`. Verify that the dashboard reconnects and
the run history persists.

## Dependency changes

Gitlinks in `integration/vendor/` pin the upstream sources. Integration
patches are applied during builds and can be checked with `git apply --check`
from the respective submodule. The Dockerfile pins the image manifests, the
Debian source file pins its package snapshot, and `integration/locks/` pins
Python distributions by hash. After changing a native dependency, update the
corresponding commit in the daemon patch. The NumPy, Pillow, and ONNX
inference used to generate the gate profile are separate from the C++
daemon's pinned ONNX Runtime SDK. Inspect the generated profile with
`docker compose exec -T sim-edge cat /opt/edge/vision-profile.json`.

The packaged desktop stack uses EC01 sector-stepped operation so the daemon
emits sector results and a finite cycle summary. Standalone simulator
commands keep their previous defaults. Physical interfaces and Raspberry Pi
qualification are outside this release.
