# ESP32-WROOM scale sketch

The owner uploads and operates this firmware manually in Arduino IDE. The source has been locally compiled against the installed ESP32 Arduino core; compilation does not establish wiring, Wi-Fi, load-cell or physical behavior. Codex does not flash the board.

## Sketch contents

Open the sketch directory `firmware/esp32-scale/esp32_scale/` in Arduino IDE. The sketch file must remain named `esp32_scale.ino`; keep `scale_logic.hpp` and `scale_controller.hpp` beside it. It uses the ESP32 Arduino core, including Preferences, WiFi, HTTPClient and the core's PSA Crypto HMAC support; no new library is required.

The reported target is an ESP32-WROOM-32 scale controller with an HX711 and 5 kg load cell. GPIO32 DOUT and GPIO33 SCK are candidates from the plan only. Verify the exact board/module, carrier power and logic levels, and physical wiring before selecting the matching board entry or connecting the sensor. Do not infer the board profile or wiring from this generic source.

The owner-measured factor is configured in `scale_logic.hpp` as `432.413452` signed HX711 counts per gram. Firmware computes `gross_g = (filtered_counts - zero_reference_counts) / counts_per_gram`; a positive factor expects counts to rise as load increases. `CAL SPAN` and `CAL CHECK` validate this configured factor against two distinct known masses before saving. Persistent Preferences storage retains the device-bound zero, span/check counts, masses, date, version and checksum; restore applies the configured factor and rechecks both masses. A changed or incompatible factor leaves the old record untouched and reports calibration invalid.

## Manual owner workflow

1. Inspect readable labels and revisions on the actual controller and HX711 carrier. Verify the load-cell pin mapping and safe logic voltage from their documentation.
2. In Arduino IDE, open `firmware/esp32-scale/esp32_scale/` and select only a board entry that matches the identified hardware. Use the already installed ESP32 Arduino core and matching flash settings. If the matching core is absent, stop rather than installing it automatically.
3. Compile `esp32_scale.ino` and record the board/core versions and any errors. A successful compile is source/build evidence only.
4. Preserve the existing firmware recovery route and confirm the intended COM port and wiring. Keep **Erase All Flash Before Sketch Upload** disabled so the Preferences calibration record is retained. Upload manually; Codex does not invoke flashing tools.
5. Open Serial Monitor at 115200 baud with newline termination. Send `STATUS`; check that the calibration state and version match the expected record before using the app.

## Private Wi-Fi configuration

Wi-Fi is disabled until a local `scale_secrets.h` exists and contains complete values. Copy the tracked template and fill it on the owner's machine:

```powershell
Copy-Item firmware/esp32-scale/esp32_scale/scale_secrets.example.h firmware/esp32-scale/esp32_scale/scale_secrets.h
```

Set the 2.4 GHz SSID/password, laptop's reserved private IPv4 address, backend port `8000`, and a unique 32-byte HMAC key represented by 64 hexadecimal characters. Generate a key locally with `python -c "import secrets; print(secrets.token_hex(32))"`; place the same key in the laptop environment variable `SMARTNUTRI_SCALE_SECRET`. The actual header is ignored by Git. Never commit Wi-Fi credentials or the HMAC key. The Wi-Fi task submits only the latest reading and reconnects with bounded backoff; HX711 sampling and USB serial calibration/recovery remain available when the network is down.

During the physical LAN test, the ESP32 is powered from its wall adapter with its data cable disconnected. Pair the ID recorded during firmware setup in Flutter after the laptop API is running. The phone connects to the laptop's private address; see the [LAN setup and test procedure](../../docs/architecture/lan-scale-transport.md).

## Owner calibration and tare

Use a single local USB serial monitor at 115200 baud with newline termination. Close the host reader first. Keep the device identifier private. Record the readings, masses, date and previous calibration details before overwriting anything. The example masses below must match real verified references. Respect the actual assembly capacity including fixtures and plate. The software limit of 5000 g cannot protect a load cell from overload.

1. Send `STATUS` to inspect the saved stage/version. Send `RESET SESSION` to clear any prior session tare; this leaves calibration intact.
2. Remove the plate and all loads. Send `CAL BEGIN`; expect `remove_all_loads` (stage 4). Wait for settled readings before each reference. Retry after `need_fresh_sample` or `wait_for_settling`.
3. With the platform empty, send `CAL ZERO EMPTY YYYYMMDD` using the actual date. Expect `zero_recorded` (stage 1).
4. Place a verified whole-gram reference. For 500 g send `CAL SPAN 500`; expect `span_recorded` (stage 2). With factor 432.413452, the expected raw-count rise is about 216,207 counts.
5. Replace it with a different known mass. For 1000 g send `CAL CHECK 1000`; expect `check_passed` (stage 3) only when the configured factor agrees with both reference masses within the firmware tolerance. The expected raw-count rise is about 432,413 counts. On mismatch, check polarity, units, references and mounting; send `CAL CANCEL` to discard the pending record.
6. With the check mass still settled, send `CAL SAVE`. Require `saved` after readback. On write/readback failure, stop and verify the references and storage. Restart and check the version, empty zero, additional known masses, repeatability and return to zero.
7. Put only the confirmed empty plate on the platform. Wait for stable gross grams and tap **Tare empty plate** in the connected app. The host sends one `TARE EMPTY` command and waits for acknowledgement and a stable reading within 0.5 g of zero. Session tare changes only the session offset; it does not change the configured factor or persistent calibration. Never tare a loaded plate. Weight alone cannot verify that the plate is empty.
8. Send `RESET SESSION` after the scan. Reopening the serial port may reboot the board and clears session tare; it does not erase the calibration record. Recheck boot identity and calibration version after reconnect.

## Verification

Run `./scripts/test-scale-logic.ps1` from the project root with the existing Windows NDK and Node. It checks only the portable headers using simulated counts and storage. It does not exercise Arduino, Preferences, flash, timing, wiring or serial hardware. The [serial contract](../../docs/hardware/scale-protocol.md) lists provisional limits. Bench checks still include disconnected or stuck DOUT, reboot persistence, drift, plate removal, timing and USB reconnect. Camera acquisition remains on the laptop.


## External calibration handoff

The firmware uses the owner-measured factor as signed counts per gram and calculates
gross grams as `(counts - zero_counts) / 432.413452`. The factor matches the firmware
method when the calibration sketch uses `(loaded_counts - zero_counts) / known_grams`
and its reported number is counts per gram. A negative slope is supported by the
generic formula, but this configured positive value expects counts to rise with load.
A grams-per-count value is the reciprocal and must not be entered here unchanged.

The owner reported completing the physical calibration and supplied factor 432.413452.
The source sketch/formula was not included, so the source convention is interpreted
as counts per gram per the equations above. The target device still needs its own
stable unloaded zero and two mass checks recorded in Preferences. Use the same HX711
gain and wiring; compare the measured counts with the configured factor before saving.
Keep session tare separate and confirm it using the empty plate.
