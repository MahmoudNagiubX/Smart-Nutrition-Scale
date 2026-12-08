# Scale observation and serial protocol

## Current firmware output

The conditional ESP32 scale sketch emits newline-terminated UTF-8 JSON records at 115200 baud using the default 8-N-1 serial framing. Each complete line is one record. The sketch currently reports:

- `schema_version`, `device_id`, a random `boot_id`, increasing per-boot `sequence`, and `device_monotonic_ms`;
- signed raw HX711 counts and a filtered count value (or `null` while the filter warms up);
- `calibrated_grams: null`, `stability_state: "unknown"`, `calibration_status: "missing"`, `calibration_version: null`, and `tare_status: "not_tared"`;
- a status/error line after the HX711 readiness timeout.

This is not calibrated weight evidence. Filtered counts must never be treated as grams. The source has not been compiled, flashed, or checked against physical hardware in this workspace.

## Host adapter requirements

The future serial adapter must be explicitly configured with one COM port and must not scan or open ports automatically. Use a bounded line reader (maximum 32 KiB, matching the metadata contract), strict UTF-8 and JSON validation, and newline framing. Ignore no malformed record silently: surface a typed source error with a bounded reason and preserve diagnostics without logging secrets.

The existing `parse_weight_json` contract expects a timezone-aware `host_received_at`. The current firmware does not send that field. The host must stamp the record at receipt using its UTC wall clock before validating it; retain `device_monotonic_ms` separately and do not compare it to host monotonic time. Error records become typed acquisition errors, not weight samples.

Reject duplicate or decreasing sequences within a `boot_id`. A changed `boot_id` starts a new device sequence epoch and must be visible as a reconnect in source health. On disconnect, discard any partial line; reconnect only on explicit policy, then require a complete valid record before reporting the scale ready. Preserve the device ID, boot ID, sequence, raw counts, filtered counts, calibration state/version, tare state, and host receipt timestamp in every accepted observation.

When calibration is later approved and performed by the owner, a versioned firmware/host contract may report calibrated grams and stability. Until then, grams remain `null`, tare is unconfirmed, and any production meal transition that needs stable calibrated mass must remain blocked.

## Offline adapter status

`FixtureScaleSource` replays typed `WeightObservation` records in deterministic order and signals end-of-fixture explicitly. It is for tests and explicitly labeled demos; it does not write to a production diary or establish physical calibration. A serial adapter is not included because the owner performs hardware operation manually and the current firmware emits uncalibrated measurements only.
