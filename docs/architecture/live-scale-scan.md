# App-controlled scale scan

## Deployment boundary

This feature is integrated in the canonical `main` source tree. The default loopback API keeps hardware off. The fixture runner cannot enable hardware. A connected device alone cannot enable production inference. The laptop hosts FastAPI and camera inference; the ESP32 and phone reach the laptop over the owner's private Wi-Fi. The phone never connects directly to the ESP32.

The separate entry point is `python -m backend.api.live_runner --help`. Use the existing environment on the laptop. Strict production mode requires the published manifest and taxonomy pins, reviewed production taxonomy/nutrition, an explicit `--scale-transport wifi|usb`, the device ID, and the visually identified camera index/backend. The owner-approved local assisted mode instead requires `--assisted-demo --approve-assisted-demo-model` and the existing isolated database. That database now contains the 83-class taxonomy and 14 source-verified USDA records with explicit preparation defaults. It remains an assisted demo, not production-qualified nutrition or recognition. Wi-Fi mode requires the explicit private bind address/subnet and per-device secret. USB is available only when selected explicitly; failure does not trigger fallback. Never point the runner at an active training checkpoint or the COCO diagnostic model. The private LAN protocol and demo setup are documented in [lan-scale-transport.md](lan-scale-transport.md).

The runner checks the [model handoff](model-handoff-contract.md) and hashes the default ProcessingConfig as sorted compact JSON using dataclasses.asdict. Production mode compares exact model IDs with reviewed database taxonomy and nutrition. The assisted path validates its pinned profile, fixed-14 catalog, and database record coverage. A preparation default is a nutrition lookup choice, not a model prediction; the app shows the default during confirmation. If it does not match the food, leave that mass unresolved or correct it before saving. The combined chips/french-fries class uses the French-fries record and must not be accepted for potato chips. Missing values remain unavailable. No language model estimates missing nutrients.

## Operator sequence

1. The owner checks the [board, firmware and calibration](../../firmware/esp32-scale/README.md) first. Close Serial Monitor. The final Wi-Fi path powers the ESP32 from its wall adapter with the USB data cable removed.
2. Connect the phone to the explicit backend origin. In Scan, use **Pair scale** with the ID recorded during firmware setup. **Start scan** creates or retrieves the active draft. No camera or serial connection opens on page load.
3. Put only the empty plate on the platform. Tap **Tare empty plate**. This is a human confirmation. Weight alone cannot prove a plate is empty. The host checks a stable, positive, calibrated gross reading, sends one fixed request-ID-bound `TARE EMPTY` command over the selected transport and waits for its matching reply, unchanged boot and calibration, and a newer stable net zero within 0.5 g. A session cannot be tared twice. Calibration commands and arbitrary serial writes are unavailable over HTTP.
4. Leave the plate alone for a reference burst. The camera closes while the scale waits. After **Add one food**, add one kind at a time. A provisional change above 0.5 g opens the camera during settling. After stable samples, remove hands and tap **Hands clear** within 15 seconds. The service checks the weight again and accepts only newer quality-checked images. It runs detection on the laptop, verifies terminal weight, compares before/after detections and re-arms with fresh readings and frames.
5. Tap a recognized ingredient for its measured portion, nutrient totals and record source. The existing meal service scales verified per-100 g values by measured mass. Ambiguity requires review. Missing values remain unavailable. Saving updates the diary. Leaving Scan, pausing, saving or discarding requests a stop. A server lease expires after 12 seconds without polling, checked at acquisition boundaries. Blocking device calls or inference may finish before cleanup.
6. If the plate is removed, the scale restarts, or a latched tare cannot be resumed, discard the invalid draft and follow the owner reset procedure. Do not tare over food. After a host restart a loaded draft cannot resume with a different camera epoch.

## Verification and outstanding evidence

- The authenticated API test drives simulated scale and JPEG sources plus a deterministic detector through real preprocessing, storage, nutrition and polling. It checks that 50 g of the test strawberry mapping returns 16 kcal. A separate test verifies repeat additions of 50 g and 40 g aggregate to 90 g.
- USB serial tests use an in-memory transport. LAN tests cover pairing, HMAC, duplicate/stale messages, request-matched tare acknowledgement, reconnect and reboot; they are software checks only. Flutter tests exercise controls and dataset taxonomies. Related foods share original drawing families. To export the visual index from the Flutter package run `flutter test --no-pub --dart-define=EXPORT_FOOD_PREVIEW=true test/food_illustrations_test.dart` with the repository outputs directory present.
- A firmware compile and Android APK build are source/build evidence only. The owner still needs to upload firmware, verify actual calibration, use wall power with USB data removed, pair the A54 over Wi-Fi without `adb reverse`, verify scale outage/recovery, validate the camera and approved model/nutrition records, then test a real food scan and meal save.

## Owner physical acceptance procedure

This checklist is prepared for owner-operated hardware testing. It has not been run on the ESP32, load cell, camera, or physical food. Keep fixture mode out of the physical acceptance result.

### Firmware and calibrated weight

1. The owner reports a 38-pin ESP32-WROOM-32 with HX711 DOUT GPIO32, SCK GPIO33, HX711 supply 3.3 V, and the ESP32 on an external regulated 5 V adapter. Before operating, check the board revision, actual carrier supply/logic, load-cell wiring, mounting and clear travel; those physical details have not been inspected here.
2. In Arduino IDE, open `firmware/esp32-scale/esp32_scale/`, compile `esp32_scale.ino` with the already installed matching board core, and upload manually. Keep full-flash erase disabled to preserve Preferences. The configured factor is `395.401978` counts per gram; the firmware equation is `(filtered_raw_counts - zero_offset_counts) / calibration_factor` and reports grams. Existing records calibrated with `432.413452` are rejected if their saved span/check masses fail against the new factor; after upload, redo the owner-supervised two-reference check and explicitly save only after it passes.
3. Before the LAN test, use one USB serial reader at 115200 baud with newline termination to record the private device ID and inspect calibration status/version. Confirm known reference masses match the configured factor. If calibration is absent or invalid, the owner completes the firmware README procedure and confirms `CAL SAVE` readback. Close Serial Monitor before backend use.
4. Check overload/error response and return to empty zero. Confirm session tare does not change the calibration version or factor. Never use the app tare with food on the platform.

### App tare through backend, food scan and save

5. Before starting a production runner, verify the approved immutable model, reviewed taxonomy and reviewed production nutrition records. The production runner requires all three; do not substitute an active training checkpoint, fixture data, or the COCO diagnostic model. Select `--scale-transport wifi` and the explicit laptop Wi-Fi IPv4/subnet for this setup, or select `--scale-transport usb --port COM5` as a separate fallback. Use the recorded device ID and explicitly identified camera index/backend.
6. Start the backend only after those gates pass. Check `http://<laptop-ip>:8000/api/v1/health`: require `mode=production`, camera configured, detector ready, and `scale=ready`. The other scale states are `offline` and `calibration_required`. Pair the same scale ID in the app and start a new scan. Flutter sends authenticated `POST /api/v1/scan/live` with `action=tare_empty`; it does not send scale commands or weights directly.
7. Put only an empty plate on the weighing surface and tap **Tare empty plate** once. Confirm the backend waits for a stable positive gross reading, sends the signed request-ID-bound fixed `TARE EMPTY` command through the selected transport, receives the matching `tare_pending_zero` acknowledgement from the same boot, and then sees a stable tared reading within 0.5 g of zero. Check that the calibration version is unchanged. Stop if the scale reports a prior tare, instability, calibration error, stale telemetry, reboot, or a zero outside tolerance.
8. Add one known food type and a measured quantity while keeping hands clear after placement. The weight change should open the camera during settling; after the weight stabilizes, tap **Hands clear**. Confirm a fresh post-stability frame reaches the detector and the scan shows the recognized food with the measured mass in grams. Compare that mass with an independent reference and record the error.
9. Verify the food ID and preparation match the reviewed catalog record. The backend should show the per-food nutrition estimate, source/version and coverage. For example, a verified record of 32 kcal per 100 g at 50 g should produce 16 kcal. Missing or incomplete nutrient values must remain marked unavailable.
10. Save the meal once. Confirm the save response, one diary entry, the same measured ingredient grams and the same sourced nutrition totals. Retry the same save command if a response is lost and verify it does not create a duplicate. Then stop/discard the session and confirm the camera and selected scale source close.

### Recovery checks and evidence

- Repeat with a second food and an additional portion of the first. Check that repeated same-food additions aggregate, unresolved mass remains visible, and the combined grams conserve the scale reading.
- Remove a known portion and verify a signed negative change; reject any correction that would underflow a food's attributed mass. Never send tare while food is on the plate; the hardware cannot detect plate contents.
- Reboot or disconnect only after saving/stopping. Confirm the persistent calibration version returns, the new boot ID is different, session tare is not restored, and a fresh tare is required.
- Interrupt Wi-Fi while running and verify the app shows the scale offline, no stale sample can tare/scan, and ESP32 sampling continues. Restore Wi-Fi and check fresh sequence before restarting. No USB or `adb reverse` mapping is used in this LAN test.
- Keep the record of board/core versions, firmware commit, factor, reference masses/counts, zero, device/boot/calibration IDs, selected Wi-Fi or COM transport, camera configuration, expected and observed grams, capture timestamps, food/nutrition record IDs, saved meal ID, and errors. Do not publish device IDs or account data.

This run remains blocked until the owner validates and saves calibration, uploads the firmware, provides a trusted private Wi-Fi LAN with an approved scoped firewall rule, and operates the physical test. The camera must show the complete weighing surface and be visually confirmed as the AW615. The owner-reported 38-pin ESP32 and selected GPIOs have not been inspected here. The automated backend and Flutter tests validate software paths only; they do not qualify physical measurements or food recognition.

### Quantitative bench targets (pending physical tests)

Use actual reference masses measured on the kitchen scale. These are acceptance targets, not results:

| Check | Reference / method | Target |
|---|---|---:|
| Empty platform | Stabilized, no plate or load | Within ±0.3 g |
| Mouse | About 57 g | Within ±2 g |
| AirPods | About 88 g | Within ±2 g |
| Phone | About 210 g | Within ±2.1 g |
| Orange | About 270 g | Within ±2.7 g |
| Repeated loading/unloading | Repeat each reference several times | Consistent readings; return to zero within ±2 g |
| Five-minute drift | Hold a known reference in place | Maximum 2 g change |
| Corner load | Same reference at each platform corner | Maximum 2 g position-dependent variation |
| Wi-Fi recovery | Interrupt and restore the network without removing scale power | Automatic reconnect and fresh telemetry |
| Standalone power | Wall-powered ESP32 with USB data cable removed | Valid sampling and LAN telemetry |
