# ESP32-WROOM scale sketch

The owner compiles, uploads, and operates this firmware manually in Arduino IDE. Codex prepares the source and instructions. This candidate has not been compiled or flashed.

## Sketch contents

Open the sketch directory `firmware/esp32-scale/esp32_scale/` in Arduino IDE. The sketch file must remain named `esp32_scale.ino`; keep `scale_logic.hpp` and `scale_controller.hpp` beside it. No third-party Arduino library is used by the source. It uses the ESP32 Arduino core including Preferences for nonvolatile storage.

The reported target is an ESP32-WROOM-32 scale controller with an HX711 and 5 kg load cell. GPIO32 DOUT and GPIO33 SCK are candidates from the plan only. Verify the exact board/module, carrier power and logic levels, and physical wiring before selecting the matching board entry or connecting the sensor. Do not infer the board profile or wiring from this generic source.

## Manual owner workflow

1. Inspect readable labels and revisions on the actual controller and HX711 carrier. Verify the load-cell pin mapping and safe logic voltage from their documentation.
2. In the owner's existing Arduino IDE, open the sketch directory and select only a board entry that matches the identified hardware. Use the owner's already available ESP32 Arduino core and its board-specific flash settings. If the matching core or driver is absent, stop; do not install it automatically.
3. Compile in Arduino IDE and record the selected board/core versions and any errors. A successful compile is source/build evidence only.
4. Before any upload, preserve the existing firmware/recovery route, confirm power/wiring and the intended serial port, and make the upload decision explicitly. Upload and operate manually; Codex does not invoke flashing tools.
5. For serial observation, use 115200 baud after the owner has safely connected the verified device. Do not infer calibration or stability from raw output.

## Owner calibration and tare

Use a single local USB serial monitor at 115200 baud with newline termination. Close the host reader first. Keep the device identifier private. Record the readings, masses, date and previous calibration details before overwriting anything. The example masses below must match real verified references. Respect the actual assembly capacity including fixtures and plate. The software limit of 5000 g cannot protect a load cell from overload.

1. Send `STATUS` to inspect the stage and saved version. Send `RESET SESSION` to end a previous tare or calibration attempt. This leaves the stored calibration intact.
2. Remove the plate and all removable loads. Send `CAL BEGIN` and expect `remove_all_loads` (stage 4). Wait for counts to settle before every reference. Retry after `need_fresh_sample` or `wait_for_settling`.
3. Send `CAL ZERO EMPTY YYYYMMDD` with the actual date, for example `CAL ZERO EMPTY 20261212`. Expect `zero_recorded` (stage 1).
4. Place a verified whole-gram reference on the platform. For 500 g send `CAL SPAN 500`. Expect `span_recorded` (stage 2).
5. Replace it with a different known mass. For 1000 g send `CAL CHECK 1000`. Expect `check_passed` (stage 3). On mismatch, check the references and mounting. Use `CAL CANCEL` to discard a pending calibration.
6. With the check mass still settled, send `CAL SAVE` only to replace calibration. Require `saved` after readback. On write or readback failure stop and verify storage and references again. After restart, verify the version, unloaded zero, multiple additional known masses, repeatability and return to zero before relying on measurements.
7. Place the confirmed empty plate, wait for stable gross weight, and send `TARE EMPTY` once. Keep it untouched through `tare_pending_zero` until a stable, valid, tared sample reads within 0.5 g of zero. Only then add food. Never tare a loaded plate. The sensor cannot verify contents or detect equal-mass swaps.
8. End with `RESET SESSION`. Reopening the serial port may reboot the board. Recheck boot identity and tare after every connection or fault. No tare is restored on boot.

## Verification

Run `./scripts/test-scale-logic.ps1` from the project root with the existing Windows NDK and Node. It checks only the portable headers using simulated counts and storage. It does not exercise Arduino, Preferences, flash, timing, wiring or serial hardware. The [serial contract](../../docs/hardware/scale-protocol.md) lists provisional limits. Bench checks still include disconnected or stuck DOUT, reboot persistence, drift, plate removal, timing and USB reconnect. Camera acquisition remains on the laptop.


## External calibration handoff

This sketch derives the signed counts per gram as `(loaded_counts - zero_counts) / known_grams`.
It calculates gross grams as `(counts - zero_counts) / counts_per_gram`. A negative slope
is valid for reversed sensor polarity. A factor expressed in grams per count is the
reciprocal. HX711 library factors may depend on the weight unit, offset or averaging.
Provide the exact sketch or formula before converting a library factor.

From a verified ESP32-WROOM-32 board profile and its USB COM port in Arduino IDE,
record the measured factor and units, stable unloaded counts, stable counts and
actual grams for one span mass, and stable counts and actual grams for a different
check mass. Include the date and whether the platform or any fixture was present
at zero. Use the same gain and wiring in both sketches. The factor alone cannot
be imported. Use the procedure above to record the references on the target device,
check the resulting slope and verification mass, then save. Keep session tare
separate and confirm it using the empty plate.
