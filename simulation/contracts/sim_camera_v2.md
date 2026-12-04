# Simulation Camera Socket Wire Contract (`SIM2`)

## Transport
- Unix domain stream socket (`AF_UNIX`, `SOCK_STREAM`).
- Default path: `/tmp/solar_sim_cam.sock` (configurable via `camera.sim_socket_path`).

## Frame Format (`SIM2` v2, 44-byte little-endian header)

| Offset | Size | Type | Field | Description |
| --- | --- | --- | --- | --- |
| 0 | 4 | `uint32_le` | `magic` | `0x53494D32` (`"SIM2"` in LE) |
| 4 | 4 | `uint32_le` | `width` | Frame width in pixels (e.g. `640` for EC01, `1280` for Option A R1) |
| 8 | 4 | `uint32_le` | `height` | Frame height in pixels (e.g. `368` for EC01, `720` for Option A R1) |
| 12 | 8 | `uint64_le` | `frame_id` | Monotonic frame sequence counter |
| 20 | 8 | `uint64_le` | `sim_time_ns` | Simulation clock timestamp in nanoseconds |
| 28 | 8 | `uint64_le` | `capture_monotonic_ns` | Host `CLOCK_MONOTONIC` capture timestamp in nanoseconds |
| 36 | 4 | `uint32_le` | `calibration_id` | Camera/profile calibration ID |
| 40 | 4 | `uint32_le` | `payload_bytes` | Must equal `width * height * 3` |

Total header size: **44 bytes** (little-endian), followed immediately by `payload_bytes` of `RGB24` pixel data.

- **Payload:** `payload_bytes` of tightly packed `RGB24` (`width * height * 3` bytes).
- **Drain-to-latest:** The consumer (`SimSocketCameraSource`) drains queued complete frames in non-blocking mode so inference always runs on the freshest frame.
- **Staleness Rejection:** Frames older than `vision.max_frame_age_ms` (default `500 ms` against `capture_monotonic_ns`) are dropped.
- **Virtual optical faults:** The EC01 simulator reserves the high bit of
  `calibration_id` for explicitly injected glare or lens occlusion. The
  patched daemon with the simulator camera enabled treats the frame as
  unavailable for cleaning. The lower 31 bits still carry the calibration ID.

## Backward Compatibility (`SIMF` v1, 24-byte header)
`magic = 0x53494D46`, `width_u32`, `height_u32`, `timestamp_us_u64`, `payload_bytes_u32` + `RGB24`.
