# Scale filtering, calibration and tare

## Owner-reported calibration input

The owner supplied `432.413452` as the load-cell calibration factor on 2026-12-13. This is recorded as a reported value, not a verified measurement. The firmware represents this quantity as signed `counts_per_gram`; that unit is assumed here and needs correction if the supplied value uses another convention.

The factor has not been applied to firmware or a device. The current firmware accepts a device-bound calibration record built from an unloaded zero, two distinct known-mass readings, a separate check reading, and a date. The factor alone does not provide those raw-count references or verify that it matches this assembled load cell.

No raw scale readings, zero point, known-mass/check results, drift, repeatability, minimum increment, settling time, or load-cell fit have been verified. Calibration and physical stability remain **NOT RUN**.

## Software representation

The firmware logic contains a signed 24-bit conversion, fixed median-of-five plus configured EMA output, finite/nonzero calibration checks, and an independent session-tare object. Raw counts are always retained beside `filtered_counts`; that filtered field is null until five samples arrive. The selected alpha 0.25 is an explicit provisional build setting, not a measured optimum, and must be characterized before physical stability decisions. The equations are:

```text
K = (R_known - R_zero) / M_known
W = (R - R_zero) / K
W_session = W - W_tare_session
```

`K` may be signed because polarity depends on verified load-cell wiring. `M_known` must be finite and positive. A zero, nonfinite or invalid factor cannot produce calibrated grams. No calibration or tare is persisted or applied automatically. Firmware output remains signed raw counts, `calibration_status=missing`, `calibrated_grams=null`, and `tare_status=not_tared` until a separately reviewed implementation has physical calibration evidence.

The EMA alpha, stable delta, hysteresis, stable duration and stale timeout require explicit configuration and bench characterization. The generic build uses only a provisional no-ready timeout to bound stale detection; it does not claim stability. No automatic boot tare or loaded-plate tare exists.

## Owner-supervised future procedure

After confirming exact load-cell and HX711 carrier documentation, mechanical mounting, supply and GPIO levels, and an explicitly authorized test session:

1. Keep the platform empty and unloaded; inspect wiring and current-limited supply with power off.
2. Capture raw signed counts during warm-up and empty-plate drift. Record time and temperature if available.
3. Apply traceable known masses within the rated load and verified mechanical range. Record raw readings and repeat for each mass. Validate the owner-reported factor against these readings; do not assume it is correct for the assembled scale.
4. Fit `K` using measured empty reference and known mass, then repeat across the intended range, center and corners. Keep all samples and calculate error, repeatability, drift, settling and minimum reliable increment.
5. Exercise explicit session tare only on a confirmed empty stable plate. Verify that clearing session tare preserves calibration.
6. Test removal for signed negative changes and reconnect for boot/sequence reset handling.

Do not proceed until the owner supplies the module labels and exact intended power/port setup and authorizes the specific physical test operations. Blank physical evidence rows remain in [Phase 01 evidence](../evaluation/phase01-evidence.md).
