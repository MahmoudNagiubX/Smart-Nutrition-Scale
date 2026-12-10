# Local acquisition observation contract

Status: Host frame/scale contracts implemented. Active camera hardware is the owner-selected AUSDOM AW615 USB webcam; physical capture and mode qualification remain pending an explicit OpenCV device index.

## Active AW615 host capture path — 2026-12-10

- The camera connects directly to the Windows laptop. `OpenCVCameraSource` in `computer_vision/acquisition/sources.py` requires an explicit index and backend and touches the device only after `open()`; the diagnostic CLI requires both values. There is no index probing, device substitution, or background capture.
- The default requested mode is 1920x1080 at 30 FPS with MJPEG. The source reports actual backend properties and validates decoded frame dimensions; the CLI measures host-return FPS, warm-up, read/delivery delay, quality indicators, histogram, and ROI output. It never silently falls back to 720p.
- A dedicated capture worker drains continuously into a one-frame latest-value queue. Replaced queued frames are counted; consumer waits are bounded. Frame timestamps are assigned on the host when OpenCV returns a frame and are not sensor timestamps. The worker releases capture on stop/disconnect and reports shutdown timeout if it cannot stop within its bound.
- `scripts/diagnose-camera.py` saves an original frame, processed ROI, side-by-side comparison, and JSON measurements under ignored `outputs/` (or outside the repository). The owner must visually confirm that the selected index is the AW615. Focus and field of view remain unqualified until checked with the real unit at the intended plate height.
- The JSON camera observation described below is the legacy ESP32 camera transport contract and is not the active camera path. Keep it only for historical compatibility; the active webcam emits the shared host `FramePacket` contract.

This versioned internal interface carries observations from the scale and camera to a future local host adapter. It is not the future REST API. The device clock is monotonic and is never compared across devices. The host adapter adds an RFC 3339 `host_received_at` timestamp at receipt; that field must not be backdated from device time.

## Weight observation, schema version 1

Successful JSON contains exactly these fields:

| Field | Type and rule |
|---|---|
| `schema_version` | Integer `1`; booleans are not integers here. |
| `device_id`, `boot_id` | Bounded ASCII identifiers. `boot_id` changes after a device restart. |
| `sequence` | Nonnegative, strictly increasing per device and boot. Do not wrap. |
| `device_monotonic_ms` | Nonnegative milliseconds since boot, strictly increasing with sequence. |
| `host_received_at` | Timezone-aware RFC 3339/ISO timestamp assigned by the host. |
| `raw_counts` | Signed HX711 24-bit value, from -8,388,608 through 8,388,607. |
| `filtered_counts` | Finite median-of-five plus configured EMA output, or `null` during the first four samples. The raw field is never replaced. |
| `calibrated_grams` | Finite signed number when calibration is valid; otherwise `null`. Negative values are preserved. |
| `stability_state` | `stable`, `unstable`, `unknown`, `warming`, or `stale`. |
| `calibration_status` | `valid`, `missing`, or `invalid`. Only `valid` may have grams and a non-null `calibration_version`. |
| `calibration_version` | Bounded ID when calibration is valid; otherwise `null`. |
| `tare_status` | `tared`, `not_tared`, or `unknown`. Session tare never replaces calibration. |
| `status`, `error` | Success is exactly `ok` and `null`. Device errors use `status=error` with a bounded `{code,message}` object and are never returned as an observation. |

## Frame observation, schema version 1

Successful metadata JSON has exactly these fields: `schema_version`, `device_id`, `boot_id`, `sequence`, `capture_id`, `request_id`, `device_monotonic_ms`, `host_received_at`, `width`, `height`, `encoding`, `byte_length`, `status`, and `error`. The JPEG bytes travel as a separate bounded payload, not base64 inside JSON.

`FrameSourceConfig` names the supported source modes: deterministic local `file`, explicitly indexed `usb_webcam`, and `mobile_upload` ingress. The mobile mode reuses this metadata contract but requires authenticated API ownership and request correlation before accepting a frame; no mobile camera plugin or HTTP route is implemented yet.

`capture_id` must equal `boot_id:sequence`. `request_id` must match a currently outstanding request. Payloads must contain 1 byte to 6 MiB, use JPEG encoding, decode completely, and agree exactly with declared dimensions. The validator caps frames at 1600 x 1200, reflecting the published GC2145 driver maximum; it does not claim that this project board can capture that mode. A stale response to an older request is rejected.

## Host implementation and reset behavior

`computer_vision/acquisition/contracts.py` enforces exact successful field sets, required types, finite numbers, timezone-aware timestamps, supported version, signed range, calibration consistency, payload size, JPEG decode and dimensions, request correlation, and sequence ordering. Error-status messages raise `DeviceReportedError`; malformed messages raise `ObservationValidationError`. Duplicate JSON keys and non-standard NaN/Infinity constants are rejected.

`SequenceGuard` tracks order for at most 16 devices, rejects repeated completed frame request IDs, and retains at most 1024 request IDs per device. A new boot ID is an explicit reset boundary; a previously retired boot ID cannot return. The bounded retired-ID history fails closed after 64 boot changes for one device until the caller explicitly resets its host session. Full histories fail closed until explicit reset, avoiding unbounded replay-state growth. A transport reconnect alone does not reset the guard.

This contract has no authentication, network listener, fusion logic, food classifier, or persistent store. A future transport adapter must use explicit endpoints, timeouts, and request IDs and must preserve host receipt time.
