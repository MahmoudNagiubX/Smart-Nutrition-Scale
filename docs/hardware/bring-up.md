# Hardware bring-up checklist

**Phase 01 physical gate: BLOCKED / NOT RUN.** The owner reports a 38-pin ESP32-WROOM-32 and the intended GPIO32/33 HX711 configuration. No board/carrier photo or readable label was inspected; safe serial enumeration returned no ports. No COM port was selected, no wiring was made, and nothing was powered, flashed, or calibrated.

## Smallest owner input set

1. Clear photographs of both sides of the controller, camera board and HX711 carrier to verify their actual labels/revisions against the owner-reported configuration.
2. Load-cell label and datasheet/link, connector labels or continuity-confirmed pin mapping, rated load, dimensions and mounting sketch; do not send guessed wire-color assignments.
3. NanoCam board revision/sensor label and the actual camera lens-to-plate geometry target.
4. Intended Windows COM port shown by the owner after safe USB connection, if a device is present. Do not send USB serial numbers in shared documents.
5. Exact operations to authorize later (for example, USB enumeration only, supervised power-on, capture, scale readings, calibration, or firmware upload). A general hardware description is not authorization to alter device state.

## Procedure after confirmation

Power stays disconnected until the board, carrier power topology, IO voltage, and wiring are checked against their exact references. First preserve any existing firmware identity/recovery route. Build-only evidence never substitutes for permission to flash. Then, one device at a time, capture boot/error logs and raw observations with explicit selected port and bounded timeout. Camera samples must report their denominator and mode; scale samples must retain signed counts and known-mass provenance. Report physical measurements separately from fixtures and compile results.

No trainer, dataset, external camera, or alternate controller was introduced. Do not infer mechanical suitability, camera coverage, or stable calibrated mass from the plan or vendor maximum specifications.
