# ESP32-WROOM scale sketch

The owner uploads and operates this firmware manually in Arduino IDE. The source has been locally compiled against the installed ESP32 Arduino core; compilation does not establish wiring, Wi-Fi, load-cell or physical behavior. Codex does not flash the board.

## Sketch contents

Open the sketch directory `firmware/esp32-scale/esp32_scale/` in Arduino IDE. The sketch file must remain named `esp32_scale.ino`; keep `scale_logic.hpp` and `scale_controller.hpp` beside it. It uses the ESP32 Arduino core, including Preferences, WiFi, HTTPClient and the core's PSA Crypto HMAC support; no new library is required.

The owner reports a 38-pin ESP32-WROOM-32, 5 kg load cell, HX711 on 3.3 V, HX711 DOUT on GPIO32 and SCK on GPIO33, with the ESP32 powered by an external regulated 5 V adapter. This records the requested configuration; it does not verify the carrier's regulator/DVDD routing, DOUT logic level, physical wiring, or board revision. Check the actual labels and electrical levels before wiring or upload.

The latest owner-reported factor is configured once in `scale_logic.hpp` as `constexpr float CALIBRATION_FACTOR = 395.401978f`, in signed HX711 counts per gram. Firmware computes `weight_grams = (filtered_raw_counts - zero_offset_counts) / calibration_factor`; the positive factor expects counts to rise as load increases. `CAL SPAN` and `CAL CHECK` verify the configured value against two distinct known masses before an explicit `CAL SAVE`. Persistent Preferences storage retains device-bound zero, span/check counts, masses, date, version and checksum; restore applies the configured factor and rechecks both references. A record made with the superseded `432.413452` factor remains untouched but fails validation under the new factor and must not report calibrated grams. Calibration is never auto-saved.

For a future physical recalibration, update this single firmware constant with the newly measured counts-per-gram value, rebuild, and repeat the explicit two-reference check and owner-run `CAL SAVE`. No duplicate factor setting or automatic recalibration is used; tare does not alter the factor.

## Manual owner workflow

1. Inspect readable labels and revisions on the actual controller and HX711 carrier. Verify the load-cell pin mapping and safe logic voltage from their documentation.
2. In Arduino IDE, open `firmware/esp32-scale/esp32_scale/` and select **ESP32 Dev Module** (`esp32:esp32:esp32`) from the already installed ESP32 Arduino core 4.0.0, with matching flash settings. If the actual board label or installed core differs, stop and match those details before building; do not install a core automatically.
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
4. Place a verified whole-gram reference. For 500 g send `CAL SPAN 500`; expect `span_recorded` (stage 2). With factor 395.401978, the expected raw-count rise is about 197,701 counts.
5. Replace it with a different known mass. For 1000 g send `CAL CHECK 1000`; expect `check_passed` (stage 3) only when the configured factor agrees with both reference masses within the firmware tolerance. The expected raw-count rise is about 395,402 counts. On mismatch, check polarity, units, references and mounting; send `CAL CANCEL` to discard the pending record.
6. With the check mass still settled, send `CAL SAVE`. Require `saved` after readback. On write/readback failure, stop and verify the references and storage. Restart and check the version, empty zero, additional known masses, repeatability and return to zero.
7. Put only the confirmed empty plate on the platform. Wait for stable gross grams and tap **Tare empty plate** in the connected app. The host sends one `TARE EMPTY` command and waits for acknowledgement and a stable reading within 0.5 g of zero. Session tare changes only the session offset; it does not change the configured factor or persistent calibration. Never tare a loaded plate. Weight alone cannot verify that the plate is empty.
8. Send `RESET SESSION` after the scan. Reopening the serial port may reboot the board and clears session tare; it does not erase the calibration record. Recheck boot identity and calibration version after reconnect.

## Verification

Run `./scripts/test-scale-logic.ps1` from the project root with the existing Windows NDK and Node. It checks only the portable headers using simulated counts and storage. It does not exercise Arduino, Preferences, flash, timing, wiring or serial hardware. The [serial contract](../../docs/hardware/scale-protocol.md) lists provisional limits. Bench checks still include disconnected or stuck DOUT, reboot persistence, drift, plate removal, timing and USB reconnect. Camera acquisition remains on the laptop.


## External calibration handoff

The owner now reports a positive factor of `395.401978` counts per gram. It is
compatible with this firmware's equation when the calibration method is
`(loaded_counts - zero_counts) / known_grams`; a grams-per-count value is its
reciprocal and cannot be used unchanged. The calibration sketch and original raw
reference counts were not supplied, so this compatibility follows the owner's
explicit unit description rather than an independent sketch review.

The owner reports preliminary empty-platform readings from `-0.10 g` to `+0.08 g`.
These readings have not been reproduced or independently checked here. Loaded
accuracy, return-to-zero, repeatability, corner load, and five-minute drift remain
pending. After changing from `432.413452`, the target must pass the stable empty
zero and two distinct known-mass checks and an explicit owner-run `CAL SAVE` before
it may report calibrated grams. Tare remains a separate session offset.
