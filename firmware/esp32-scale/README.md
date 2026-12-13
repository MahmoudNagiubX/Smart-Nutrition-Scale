# ESP32-WROOM scale sketch

The owner uploads and operates this firmware manually in Arduino IDE. The calibration-correction batch compiled the sketch with Arduino CLI 1.6.0 and ESP32 core 4.0.0 for `esp32:esp32:esp32`; it did not flash the board. Portable scale-logic checks and compilation do not establish wiring, Wi-Fi, load-cell, or physical behavior.

## Sketch contents

Open the sketch directory `firmware/esp32-scale/esp32_scale/` in Arduino IDE. The sketch file must remain named `esp32_scale.ino`; keep `scale_logic.hpp` and `scale_controller.hpp` beside it. It uses the ESP32 Arduino core, including Preferences, WiFi, HTTPClient and the core's PSA Crypto HMAC support; no new library is required.

The owner reports a 38-pin ESP32-WROOM-32, 5 kg load cell, HX711 on 3.3 V, HX711 DOUT on GPIO32 and SCK on GPIO33, with the ESP32 powered by an external regulated 5 V adapter. This records the requested configuration; it does not verify the carrier's regulator/DVDD routing, DOUT logic level, physical wiring, or board revision. Check the actual labels and electrical levels before wiring or upload.

The active factor is derived during the explicit calibration procedure; there is no fixed runtime calibration constant. The firmware uses the signed equation `weight_grams = (filtered_raw_counts - zero_offset_counts) / calibration_factor`. `CAL SPAN` derives a positive counts-per-gram factor from the stable empty zero and first known mass only. `CAL CHECK` evaluates a second, different known mass against that unchanged factor, using the existing tolerance of 0.5 g plus 0.5% of the check mass. It does not refit the factor. Only `check_passed` permits `CAL SAVE`.

Preferences format 2 stores the first-span-derived factor as integer micro-counts/gram along with device-bound zero/span/check counts, masses, date, version and checksum. Restore independently derives that factor again from the stored first reference, requires an exact fixed-point match, and rechecks both masses. Format 1 records did not store the factor and are explicitly rejected; they are not migrated or silently reinterpreted. Calibration is never auto-saved, and tare does not alter it.

## Manual owner workflow

1. Inspect readable labels and revisions on the actual controller and HX711 carrier. Verify the load-cell pin mapping and safe logic voltage from their documentation.
2. In Arduino IDE, open `firmware/esp32-scale/esp32_scale/` and select **ESP32 Dev Module** (`esp32:esp32:esp32`) from the already installed ESP32 Arduino core 4.0.0, with matching flash settings. If the actual board label or installed core differs, stop and match those details before building; do not install a core automatically.
3. Compile `esp32_scale.ino` and record the board/core versions and any errors. A successful compile is source/build evidence only.
4. Preserve the existing firmware recovery route and confirm the intended COM port and wiring. Keep **Erase All Flash Before Sketch Upload** disabled so the Preferences calibration record is retained. Upload manually; Codex does not invoke flashing tools.
5. For initial setup/calibration diagnostics only, open Serial Monitor at 115200 baud with newline termination and send `STATUS`. Close Serial Monitor and any serial-acquisition process before live acceptance. Live telemetry, tare, acknowledgement, and status use Wi-Fi through FastAPI; the USB connection is power only for today's test and is not an application transport.

## Private Wi-Fi configuration

Wi-Fi is disabled until a local `scale_secrets.h` exists and contains complete values. Use the repository helper to enter credentials locally and generate the ignored header with the existing HMAC key:

```powershell
& .\scripts\configure-scale-wifi.ps1 -ReplaceGeneratedConfig
```

The helper uses the dedicated `Galaxy` SSID, prompts locally for its password, reads the existing 64-hex-character `SMARTNUTRI_SCALE_SECRET` without displaying it, and writes the current laptop Wi-Fi IPv4 plus matching HMAC into the ignored firmware header. It records only the `Galaxy` SSID in the local allowlist. The generated `scale_secrets.h` is ignored by Git; never commit or share it. Firmware connects directly to that IPv4 on TCP 8000. If the laptop IP changes, rerun the helper and upload the sketch again.

The Wi-Fi worker posts authenticated scale telemetry and the fixed guarded empty-plate tare acknowledgement; it does not accept calibration changes over LAN and does not fall back to USB serial. HX711 sampling and the existing serial calibration/recovery commands remain separate diagnostics. During today's acceptance, plug ESP32 USB for 5 V power only, close serial acquisition, and verify live records arrive through Wi-Fi.

For today's test, USB supplies power only; do not use ESP32 USB serial or phone USB/`adb reverse` for operational communication. Tomorrow, replace USB power with the external regulated 5 V adapter without changing the Wi-Fi architecture. Pair the `STATUS` device ID in Flutter after the laptop API is running. The phone reaches the laptop's private address; see the [LAN setup and test procedure](../../docs/architecture/lan-scale-transport.md).

## Owner calibration and tare

Use a single local USB serial monitor at 115200 baud with newline termination. Close the host reader first. Keep the device identifier private. Record the readings, masses, date and previous calibration details before overwriting anything. The example masses below must match real verified references. Respect the actual assembly capacity including fixtures and plate. The software limit of 5000 g cannot protect a load cell from overload.

1. Send `STATUS` to inspect the saved stage/version. Send `RESET SESSION` to clear any prior session tare; this leaves calibration intact.
2. Remove the plate and all loads. Send `CAL BEGIN`; expect `remove_all_loads` (stage 4). Wait for settled readings before each reference. Retry after `need_fresh_sample` or `wait_for_settling`.
3. With the platform empty, send `CAL ZERO EMPTY YYYYMMDD` using the actual date. Expect `zero_recorded` (stage 1).
4. Place a verified whole-gram reference and send `CAL SPAN <first_mass_g>`. The firmware derives its factor from only this mass and the stored stable zero; expect `span_recorded` (stage 2). The serial reply reports the derived factor in micro-counts/gram.
5. Replace it with a different verified whole-gram mass and send `CAL CHECK <different_mass_g>`. Expect `check_passed` (stage 3) only if the measured mass agrees within 0.5 g plus 0.5% of the check mass. A mismatch reply reports the measured check mass and signed error over USB; the first-span factor remains unchanged. Check polarity, units, reference masses and mounting, then send `CAL CANCEL` to discard the pending record.
6. With the check mass still settled, send `CAL SAVE`. Require `saved` after readback. On write/readback failure, stop and verify the references and storage. Restart and check the version, empty zero, additional known masses, repeatability and return to zero.
7. Put only the confirmed empty plate on the platform. Wait for stable gross grams and tap **Tare empty plate** in the connected app. The host sends one `TARE EMPTY` command and waits for acknowledgement and a stable reading within 0.5 g of zero. Session tare changes only the session offset; it does not change the configured factor or persistent calibration. Never tare a loaded plate. Weight alone cannot verify that the plate is empty.
8. Send `RESET SESSION` after the scan. Reopening the serial port may reboot the board and clears session tare; it does not erase the calibration record. Recheck boot identity and calibration version after reconnect.

## Verification

Run `./scripts/test-scale-logic.ps1` from the project root with the existing Windows NDK and Node. It checks only the portable headers using simulated counts and storage. It does not exercise Arduino, Preferences, flash, timing, wiring or serial hardware. The [serial contract](../../docs/hardware/scale-protocol.md) lists provisional limits. Bench checks still include disconnected or stuck DOUT, reboot persistence, drift, plate removal, timing and USB reconnect. Camera acquisition remains on the laptop.


## Calibration evidence boundary

The owner supplied approximate filtered counts of -311180 at empty, -274870 at
84 g, -311178 after unloading, and -210870 at 231 g. The implied positive factor
is about 432.26 counts/gram. These approximate readings motivated the regression
case; they were not exact calibration command samples. The device's `CAL CHECK
231` returned `reference_mismatch`, and no `CAL SAVE` was sent. The active factor
is now derived from the first known mass and independently checked against a
second mass. No physical calibration pass, saved record, loaded accuracy, return
to zero, repeatability, corner load, or drift result is claimed. Tare remains a
separate session offset.
