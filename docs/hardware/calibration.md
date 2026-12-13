# Scale filtering, calibration and tare

The latest owner-reported calibration factor is `395.401978` positive HX711 counts per gram. The owner also reports preliminary empty-platform readings between `-0.10 g` and `+0.08 g`; these have not been reproduced or independently checked here. The calibration sketch and original raw reference readings were not provided. Loaded accuracy, zero return, drift, repeatability, minimum increment, settling time, corner loading and mechanical fit still require device-side evidence.

## Software representation

The firmware configures `K = 395.401978` counts per gram in one authoritative constant and uses signed 24-bit conversion, median-of-five plus EMA output, finite/nonzero checks and independent session tare. A positive factor assumes counts increase as load increases. `CAL SPAN` and `CAL CHECK` verify the configured factor against two different known masses; the saved NVS record keeps device-bound zero/span/check counts, masses, date, version and checksum. On reboot, both references are checked against the active factor before calibrated grams are reported. A record from the superseded `432.413452` factor remains stored but is rejected when its reference masses do not match the new configuration. Raw counts remain beside `filtered_counts`; the latter is null until five samples arrive. EMA alpha 0.25 and the stability limits remain provisional until bench characterization. The equations are:

```text
K = (R_known - R_zero) / M_known
W = (R - R_zero) / K
W_session = W - W_tare_session
```

`M_known` must be finite and positive. A zero, nonfinite or invalid factor cannot produce calibrated grams. Calibration is persisted only after explicit `CAL SAVE`. Empty-plate tare subtracts a session offset in grams and does not change `K` or the stored zero/span/check references; tare is not restored on boot. Firmware reports raw counts with `calibrated_grams=null` until a valid reference record is present.

Only the Flutter live weight display applies a ±0.3 g visual deadband. Firmware telemetry, backend state, tare verification, and signed mass calculations retain the actual signed measurement; significant negative readings are not clamped to zero.

The EMA alpha, stable delta, hysteresis, stable duration and stale timeout require explicit configuration and bench characterization. The generic build uses only a provisional no-ready timeout to bound stale detection; it does not claim stability. No automatic boot tare or loaded-plate tare exists.

## Owner-supervised future procedure

After confirming exact load-cell and HX711 carrier documentation, mechanical mounting, supply and GPIO levels, and an explicitly authorized test session:

1. Keep the platform empty and unloaded; inspect wiring and current-limited supply with power off.
2. Capture raw signed counts during warm-up and empty-plate drift. Record time and temperature if available.
3. Apply two distinct known masses weighed on the reference kitchen scale, within rated/mechanical limits. Record raw counts and verify `395.401978` against both readings before explicitly saving. Repeat at additional loads, the center and corners; calculate error, repeatability, drift, settling and minimum reliable increment.
4. Exercise explicit session tare only on a confirmed empty stable plate. Verify that tare changes the session reading to stable zero while preserving calibration factor, calibration version and zero reference.
5. Test removal for signed negative changes and reconnect for boot/sequence reset handling.

Do not proceed until the owner supplies the module labels and exact intended power/port setup and authorizes the specific physical test operations. Blank physical evidence rows remain in [Phase 01 evidence](../evaluation/phase01-evidence.md).
