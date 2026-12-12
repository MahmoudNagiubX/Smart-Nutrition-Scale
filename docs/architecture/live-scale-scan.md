# App-controlled scale scan

## Deployment boundary

This feature lives on the app integration branch. The default loopback API keeps hardware off. The fixture runner cannot enable hardware. A connected device alone cannot enable production inference.

The separate entry point is `python -m backend.api.live_runner --help`. Use the existing environment on the laptop. It requires an initialized production database, reviewed taxonomy, separate manifest and taxonomy pins, an approved immutable food checkpoint under a trusted root, the explicit USB COM port and private device ID, and the visually identified camera index with `dshow` or `msmf`. Only the owner approves model loading. Never point the runner at a training checkpoint or the COCO diagnostic model.

The runner checks the [model handoff](model-handoff-contract.md) and hashes the default ProcessingConfig as sorted compact JSON using dataclasses.asdict. It compares exact model IDs with the reviewed database taxonomy and reports missing verified records before detector construction. The class-to-food mapping must be reviewed for the preparation being weighed. A food name or picture cannot establish whether a record is appropriate. The 12 bundled provisional USDA mappings remain restricted to test use. No language model estimates missing nutrients.

## Operator sequence

1. The owner checks the [board, firmware and calibration](../../firmware/esp32-scale/README.md) first. Close Serial Monitor. USB port changes can reboot the board and lose the session tare.
2. Connect the app to the authenticated loopback service. In Scan, use **Pair scale** with the ID shown by the owner's STATUS check. **Start scan** creates or retrieves the active draft. No camera or serial connection opens on page load.
3. Put only the empty plate on the platform. Tap **Tare empty plate**. This is a human confirmation. Weight alone cannot prove a plate is empty. The host checks a stable, positive, calibrated gross reading, sends one fixed TARE EMPTY command and waits for the matching reply, unchanged boot and calibration, and a stable net zero within 0.5 g. A session cannot be tared twice. Calibration commands and arbitrary serial writes are unavailable over HTTP.
4. Leave the plate alone for a reference burst. The camera closes while the scale waits. After **Add one food**, add one kind at a time. A provisional change above 0.5 g opens the camera during settling. After stable samples, remove hands and tap **Hands clear** within 15 seconds. The service checks the weight again and accepts only newer quality-checked images. It runs detection on the laptop, verifies terminal weight, compares before/after detections and re-arms with fresh readings and frames.
5. Tap a recognized ingredient for its measured portion, nutrient totals and record source. The existing meal service scales verified per-100 g values by measured mass. Ambiguity requires review. Missing values remain unavailable. Saving updates the diary. Leaving Scan, pausing, saving or discarding requests a stop. A server lease expires after 12 seconds without polling, checked at acquisition boundaries. Blocking device calls or inference may finish before cleanup.
6. If the plate is removed, the scale restarts, or a latched tare cannot be resumed, discard the invalid draft and follow the owner reset procedure. Do not tare over food. After a host restart a loaded draft cannot resume with a different camera epoch.

## Verification and outstanding evidence

- The authenticated API test drives simulated scale and JPEG sources plus a deterministic detector through real preprocessing, storage, nutrition and polling. It checks that 50 g of the test strawberry mapping returns 16 kcal. A separate test verifies repeat additions of 50 g and 40 g aggregate to 90 g.
- Serial tests use an in-memory transport. The portable scale checks do not build Arduino firmware. Flutter tests exercise the controls and read both dataset taxonomies. Related foods share original drawing families. To export the visual index from the Flutter package run `flutter test --no-pub --dart-define=EXPORT_FOOD_PREVIEW=true test/food_illustrations_test.dart` with the repository outputs directory present.
- The owner still needs to compile and upload the firmware, calibrate, verify physical empty-plate and removal behavior, check timing and USB reconnect, provide the approved model and reviewed nutrition links, then verify a real plate through the phone. No serial device, webcam, training weights or physical food were used during these checks.
