# Scale observation and serial protocol

## Device records

The ESP32 sketch emits newline-framed JSON over USB serial at 115200 baud, 8-N-1. Samples are limited to 10 Hz. Each schema v1 event carries a device identifier derived from the chip ID, a random boot ID, increasing sequence and extended device uptime in milliseconds. Keep hardware identifiers out of published logs.

The same schema-v1 weight event is also sent to the explicit private-LAN transport at up to 4 Hz using latest-value sampling. See the [LAN transport contract](../architecture/lan-scale-transport.md) for the challenge, per-device HMAC, signed response, pairing, and one fixed tare operation. The telemetry JSON fields and gram/calibration semantics are identical over serial and Wi-Fi; transport headers carry authentication and tare request acknowledgements.

- A successful sample has `status=ok`, null error, signed 24-bit raw counts and filtered counts after median-of-five and EMA warmup (alpha 0.25).
- Before calibration, during setup or while tare confirmation is pending, grams and calibration version are null and stability is unknown. Invalid storage is flagged. Only valid calibrated readings carry grams and a version. Grams are gross until a confirmed session tare, then net.
- A stable window requires 1500 ms within 0.5 g total excursion. Exit hysteresis adds 0.25 g. An instantaneous deviation above 0.5 g from the filter resets stability. More than 400 ms without a sample clears session state. A 1500 ms readiness timeout, stuck-low output, rail count or invalid load/zero produces an error event. Repeated errors are suppressed until recovery.
- Calibration uses settled counts within 200 counts over 1500 ms, a positive span above 1000 counts, and two different whole-gram references from 1 to 5000. The factor is derived only from the empty zero and first span; the second reference validates it using 0.5 g plus 0.5% of the check mass. `CAL SAVE` is allowed only after `check_passed`. These limits await bench characterization.
- The Preferences namespace `sn-scale` stores key `refs` only on explicit save. Format 2 stores the derived factor in micro-counts/gram and rederives it from the first reference on restore before checking both masses. Format 1 is rejected because it lacks the factor; no migration or silent reinterpretation occurs. Chip, calendar date, version, counts, masses and checksum are also checked. The checksum detects accidental corruption and provides no authentication. Repeat calibration after changing the sensor or mounting.

## Owner commands

See the [manual procedure](../../firmware/esp32-scale/README.md). ASCII commands are case-sensitive, limited to 63 printable characters and terminated by CR or LF within two seconds. Calibration expires five minutes after begin or zero. Replies contain `reply`, device ID, stage, saved date and version. They are maintenance responses and must never enter the weight stream.

## Host boundary

`UsbSerialScaleSource` defaults to read-only operation, uses one explicit COM port and expected ID, and bounds lines to 2048 bytes by default. Host UTC receipt time is distinct from device uptime. Reject malformed records, sequence replay, device changes and firmware errors. A new boot requires a new scan. The adapter marks relative queue delay above 400 ms stale using elapsed intervals within a boot. It cannot detect an initially delayed first line. Host receipt time alone cannot prove freshness of queued USB samples. Validate buffering and reconnect behavior on the actual device before production use.

`MealScanPipeline` requires stable calibrated tared weight and rejects identity or calibration changes during capture. Its provisional change trigger is greater than 0.5 g from baseline. `FixtureScaleSource` is for deterministic tests only. The [live runner](../architecture/live-scale-scan.md) alone opts into the fixed tare command. Production still rejects mobile-submitted weights and detection frames. No physical measurements are established by portable tests.
