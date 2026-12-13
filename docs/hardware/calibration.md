# Scale filtering, calibration and tare

The calibration controller now derives its active factor from a stable empty zero and the first known mass. This change follows owner-provided bench observations from device `scale-e013343b015c` on 2026-12-13: approximate filtered counts were -311180 empty, -274870 at 84 g, -311178 after unloading, and -210870 at 231 g. The two loaded samples imply about 432.26 counts/g and the check differs from 231 g by about 1.06 g, within the existing 1.655 g tolerance. These were approximate live readings, not the exact stored command samples; they are regression evidence only. The device replied `reference_mismatch`, and no `CAL SAVE` was sent. Therefore this is not a passed or saved hardware calibration. Loaded accuracy, zero return, drift, repeatability, settling time, corner loading and mechanical fit remain unverified.

## Software representation

The firmware uses signed 24-bit conversion, median-of-five plus EMA output, finite/range checks and independent session tare. A positive factor assumes counts increase as load increases. `CAL SPAN` derives `K = (R_span - R_zero) / M_span` from the stable zero and first known mass. `CAL CHECK` measures a second, different known mass using that fixed `K`; it does not participate in fitting. The existing tolerance is `0.5 g + 0.5%` of the check mass. Format 2 storage contains the derived factor in micro-counts/gram and device-bound zero/span/check counts, masses, date, version and checksum. On reboot, the factor is independently recomputed from the stored first reference, compared with the stored fixed-point value, and both masses are validated before calibrated grams are enabled. Legacy format 1 is rejected explicitly because it does not contain the derived factor; no automatic migration occurs. Raw counts remain beside `filtered_counts`; the latter is null until five samples arrive. EMA alpha 0.25 and stability limits remain provisional until bench characterization. The equations are:

```text
K = (R_span - R_zero) / M_span
W = (R - R_zero) / K
W_session = W - W_tare_session
```

Both reference masses must be whole grams from 1 to 5000 and must differ. The first span must have positive polarity and exceed 1000 counts. A zero, nonfinite, negative or out-of-range factor cannot produce calibrated grams. A failed second check cannot be saved; calibration is persisted only after explicit `CAL SAVE` following `check_passed`. The serial reply reports the derived factor and, for a check, the measured mass and signed error without exposing secrets. Empty-plate tare subtracts a session offset in grams and does not change `K` or the stored zero/span/check references; tare is not restored on boot. Firmware reports raw counts with `calibrated_grams=null` until a valid reference record is present.

Only the Flutter live weight display applies a ±0.3 g visual deadband. Firmware telemetry, backend state, tare verification, and signed mass calculations retain the actual signed measurement; significant negative readings are not clamped to zero.

The EMA alpha, stable delta, hysteresis, stable duration and stale timeout require explicit configuration and bench characterization. The generic build uses only a provisional no-ready timeout to bound stale detection; it does not claim stability. No automatic boot tare or loaded-plate tare exists.

## Owner-supervised future procedure

After confirming exact load-cell and HX711 carrier documentation, mechanical mounting, supply and GPIO levels, and an explicitly authorized test session:

1. Keep the platform empty and unloaded; inspect wiring and current-limited supply with power off.
2. Capture raw signed counts during warm-up and empty-plate drift. Record time and temperature if available.
3. Apply two distinct known whole-gram masses verified on the reference kitchen scale, within rated/mechanical limits. Derive the factor from the first mass only, validate the second within the stated tolerance, and save only after `check_passed`. Repeat at additional loads, the center and corners; calculate error, repeatability, drift, settling and minimum reliable increment.
4. Exercise explicit session tare only on a confirmed empty stable plate. Verify that tare changes the session reading to stable zero while preserving calibration factor, calibration version and zero reference.
5. Test removal for signed negative changes and reconnect for boot/sequence reset handling.

Do not proceed until the owner supplies the module labels and exact intended power/port setup and authorizes the specific physical test operations. Blank physical evidence rows remain in [Phase 01 evidence](../evaluation/phase01-evidence.md).
