FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS python-base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY integration/debian.sources /etc/apt/sources.list.d/debian.sources

FROM python-base AS edge-build
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake git libssl-dev linux-libc-dev patch pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /src/daemon
COPY integration/vendor/daemon/ .
COPY integration/patches/daemon.patch /tmp/daemon.patch
COPY integration/patches/native-cycle.patch /tmp/native-cycle.patch
COPY integration/apply_vendor_patches.sh /tmp/apply_vendor_patches.sh
RUN sh /tmp/apply_vendor_patches.sh /tmp/daemon.patch /tmp/native-cycle.patch
COPY integration/vendor/edge-inference/edge_inference/models/*.onnx models/
COPY integration/stage_onnxruntime.py /tmp/stage_onnxruntime.py
RUN sha256sum -c models/SHA256SUMS && python /tmp/stage_onnxruntime.py "${TARGETARCH}" /opt/ort
RUN cmake -S . -B /build -DCMAKE_BUILD_TYPE=Release -DFETCHCONTENT_SOURCE_DIR_ONNXRUNTIME_BIN=/opt/ort -DCMAKE_INSTALL_PREFIX=/opt/edge
RUN cmake --build /build -j 2 && ctest --test-dir /build --output-on-failure && cmake --install /build
RUN mkdir /opt/edge/build && ln -s ../bin/solar_edge_daemon /opt/edge/build/solar_edge_daemon

FROM python-base AS model-profile
WORKDIR /project
COPY integration/locks/models.txt /tmp/models.txt
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/models.txt
COPY simulation/ ./simulation/
COPY design-baseline/hardware-v1/ ./design-baseline/hardware-v1/
COPY integration/model_check.py ./integration/model_check.py
COPY integration/vendor/edge-inference/edge_inference/models/*.onnx /models/
COPY integration/vendor/daemon/models/SHA256SUMS /tmp/models.sha256
RUN (cd / && sha256sum -c /tmp/models.sha256) && python integration/model_check.py --models /models --profile /vision-profile.json

FROM python-base AS sim-edge
WORKDIR /project
RUN apt-get update && apt-get install -y --no-install-recommends libssl3 libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY integration/locks/sim.txt /tmp/sim.txt
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/sim.txt
COPY --from=edge-build /opt/edge/ /opt/edge/
COPY --from=model-profile /vision-profile.json /opt/edge/vision-profile.json
COPY simulation/ ./simulation/
COPY design-baseline/hardware-v1/ ./design-baseline/hardware-v1/
CMD ["python", "simulation/run_simulation.py", "--serve", "--host", "0.0.0.0", "--port", "8081", "--daemon-mode", "cpp", "--camera-backend", "synth", "--mqtt-host", "mqtt", "--mqtt-port", "1883", "--native-operation-mode", "sector_stepped", "--vision-profile", "/opt/edge/vision-profile.json"]

FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS dashboard-build
WORKDIR /app
COPY --from=python-base /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY integration/debian.sources /etc/apt/sources.list.d/debian.sources
RUN apt-get update && apt-get install -y --no-install-recommends patch && rm -rf /var/lib/apt/lists/*
COPY integration/vendor/dashboard/package.json integration/vendor/dashboard/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY integration/vendor/dashboard/ ./
COPY integration/patches/dashboard.patch /tmp/dashboard.patch
COPY integration/apply_vendor_patches.sh /tmp/apply_vendor_patches.sh
RUN sh /tmp/apply_vendor_patches.sh /tmp/dashboard.patch && npm run build

FROM python-base AS dashboard
WORKDIR /app
COPY integration/locks/dashboard.txt /tmp/dashboard.txt
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/dashboard.txt
COPY integration/vendor/dashboard/backend/*.py integration/vendor/dashboard/backend/demo.json ./backend/
COPY integration/vendor/dashboard/backend/datasets ./backend/datasets/
COPY --from=dashboard-build /app/dist ./dist/
COPY integration/ec01-registry.json integration/smoke.py ./
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM eclipse-mosquitto:2@sha256:fa12172a051310efe5bcb7a6a11b77bd5faacb82cbacd7742aa758bf024fd8e4 AS mqtt
COPY integration/mosquitto.conf /mosquitto/config/mosquitto.conf

FROM model-profile AS ml-check
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
COPY integration/locks/ml.txt /tmp/ml.txt
RUN python -m pip install --no-cache-dir --require-hashes --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/ml.txt
COPY integration/vendor/ml-reference/ /ml-reference/
CMD ["python", "integration/model_check.py", "--models", "/models", "--profile", "/tmp/vision-profile.json", "--reference", "/ml-reference"]
