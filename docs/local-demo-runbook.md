# Smart Nutrition

Smart Nutrition combines an overhead laptop webcam, an ESP32/HX711 scale, a local FastAPI service, a Flutter app, and sourced food records. The owner adds one food type at a time; the scale supplies signed measured mass, the detector proposes a food label, and the app requires review before saving a meal.

## Current delivery status

The canonical source tree contains the integrated app, API, LAN scale transport, firmware source, model handoff, vector artwork, tests, and setup instructions. This is a **local assisted demo build**, not a public deployment or production-qualified nutrition system. The latest debug APK is built and installed on the A54. Physical acceptance still requires the owner to set up the approved private Wi-Fi, compile/upload and validate the firmware, and test the camera, scale, and phone together.

The ESP32-WROOM-32 is owner-reported as the 38-pin board, with HX711 DOUT GPIO32, SCK GPIO33, and positive `395.401978` counts/gram. The external regulated 5 V adapter is unavailable for today's test, so USB supplies power only; the owner will test adapter-powered operation separately. The firmware keeps calibration persistence separate from session tare. The owner compiles and uploads it manually in Arduino IDE; this repository workflow does not flash the board.

The approved YOLO26s checkpoint is local-only at `.cache/training-recovery/demo-preserved-20261212-222110/baseline-v24/best.pt` with SHA-256 `9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71`. Its fixed 14-class profile is explicitly assisted and requires user confirmation. On the official held-out split, the frozen operating point scored 80.0% precision and 38.5% recall (60 true positives, 15 false positives, 96 false negatives; 484 images, 125 containing supported classes). The 2,944-image selection-validation result was 80.00% precision and 39.79% recall. Neither establishes AW615 or meal-event accuracy. The checkpoint is not included in GitHub; its license/distribution review remains open.

All 14 detector classes have vector illustrations, covered by the 186-ID Flutter illustration test, and a source-verified USDA SR Legacy record in the local runtime database. Each record has one clearly displayed preparation default; the model does not recognize preparation, so the user must confirm or correct the proposed food before saving. The combined chips/french-fries model label defaults to a French-fries record and must remain unresolved if the visible item is potato chips. The assisted model remains low-recall and is not qualified for unattended recognition. See [the fixed-14 nutrition mapping](docs/nutrition/fixed14-class-review.md).

Supported demo labels: apple, banana, orange, tomato, cucumber, carrot, potato, salad greens, egg, bread, yogurt, rice, chips/french fries, and almonds.

An official YOLOv8m Open Images V7 alternative was downloaded to `.cache/models/yolov8m-oiv7.pt` (52,732,835 bytes; SHA-256 `21ffa3718c577ac23e708e4c0544c49a20682efa03914d5f816166b54e8fd3fe`; AGPL-3.0). Its optional assisted-demo integration maps only ten exact classes with reviewed nutrition records. It is not the active model: in two physical tomato frames the fixed-14 YOLO26s missed the item, while YOLOv8m OIV7 incorrectly labeled it as apple at confidence 0.25. The candidate remains gated pending more physical tests. See [model comparison and limits](docs/computer-vision/model-selection.md).

## Runtime layout

```mermaid
flowchart LR
  ESP[ESP32 + HX711] -->|HMAC-authenticated telemetry and guarded empty-plate tare| API[FastAPI on laptop]
  CAM[AUSDOM AW615 over USB] --> API
  MODEL[Local YOLO26s, assisted profile] --> API
  PHONE[Flutter app] <-->|REST + WebSocket over private LAN| API
  API --> DB[(Local SQLite)]
```

The phone talks only to FastAPI; it never connects directly to the scale. During the live demo the ESP32 uses Wi-Fi only; USB is for power, firmware upload, calibration, and diagnostics, with no serial acquisition or fallback in the application path. LAN HTTP is confined to the debug APK, an explicit in-app toggle, a private IPv4 address, and a local subnet. Release builds remain HTTPS-only. No router port-forward is used.

## App screenshots

No current A54 screenshot is included: ADB captures of the app are black even though the owner confirms the welcome screen is visible and responds to taps. The provided Crimson Editorial HTML is a design reference, not a screenshot of the running Flutter app. Capture and add a real device screenshot after the phone-to-backend LAN acceptance is available.

## Local software checks

Use the existing project environment and cached tools. Do not restore packages as part of these commands.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:ULTRALYTICS_OFFLINE = 'true'
$env:WANDB_DISABLED = 'true'
& .\venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests
& .\venv\Scripts\python.exe -m pip check
.\scripts\test-scale-logic.ps1
Push-Location mobile\smartnutri_app
flutter test --no-pub
flutter analyze --no-pub
Pop-Location
```

These checks verify software and portable scale logic. They do not establish load-cell accuracy, camera recognition, Wi-Fi reachability from a phone, or a physical food-to-diary result.

## Private LAN setup

The laptop may be on the A54 hotspot or a previously approved home Wi-Fi network. The startup script reads the current Wi-Fi address, prefix, gateway, and Windows profile each time; Public profile classification is allowed for this explicitly approved local demo and does not trigger a profile change. The private subnet and configured SSID allowlist are checked before binding. The script refuses unknown SSIDs, wrong firewall scope, duplicate listeners, missing model/nutrition records, or a missing external USB camera.

Run this one-time local provisioning helper from the project root. It prompts for the 2.4 GHz A54 hotspot SSID/password and optionally a trusted home SSID/password using secure password prompts. It reads the existing local HMAC key without printing it, then creates the ignored firmware header and SSID allowlist. Keep both generated files private; never paste or commit credentials.

```powershell
& .\scripts\configure-scale-wifi.ps1
```

The owner-approved inbound rule is still waiting for the administrator action. Run this exact command once in **Administrator PowerShell**. It permits only the canonical Python executable, TCP 8000, the Wi-Fi interface, the current `LocalSubnet`, and Public/Private firewall profiles. It does not change network profiles, open router ports, or disable the firewall:

```powershell
New-NetFirewallRule -DisplayName 'SmartNutri FastAPI LAN - WiFi LocalSubnet' -Direction Inbound -Action Allow -Enabled True -Profile Public,Private -Program 'C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale\venv\Scripts\python.exe' -Protocol TCP -LocalPort 8000 -LocalAddress Any -RemoteAddress LocalSubnet -InterfaceAlias 'Wi-Fi' -Description 'Owner-approved SmartNutri local demo API access from current Wi-Fi subnet only'
```

The ESP32 tries the configured laptop hostname through mDNS and then the saved private IPv4 fallback. Android did not resolve `NIGHTFURY.local` in the last check, and ESP32 mDNS discovery has not yet been physically verified on the A54 hotspot. The startup script prints the actual current endpoint; Flutter's secure store retains the selected origin. If DHCP changes the laptop address and discovery fails, update the origin in the app and confirm ESP32 discovery before relying on that network. This portability behavior remains an acceptance item.

### Prepare the isolated assisted-demo database

For a fresh local runtime only, run once. It refuses to overwrite an existing database and creates an isolated database with the pinned 83-class taxonomy and no users or meals. Then install the fixed-14 nutrition defaults into that existing database. The current local runtime is already initialized and contains all 14 USDA records; do not run the initializer against it again.

```powershell
& .\venv\Scripts\python.exe -B -m backend.api.initialize_assisted_demo_database `
  --database .\outputs\smartnutri-live-assisted-demo.sqlite3 `
  --approve-assisted-demo-taxonomy
```

```powershell
& .\venv\Scripts\python.exe -B -m backend.nutrition.fixed14_catalog `
  --database .\outputs\smartnutri-live-assisted-demo.sqlite3 `
  --owner-authorized-defaults
```

### Start the real camera/scale runner

After the owner has manually compiled/uploaded the firmware and recorded its `STATUS` device ID, start the system with one command. On first use, the script stores the device ID and explicit camera index/backend/size in ignored local configuration. It validates the current SSID, firewall rule, approved model SHA-256, all 14 verified nutrition records, and the present external UVC camera. It starts the real Wi-Fi-only FastAPI runner, checks `/api/v1/health`, and reports backend, model, nutrition, camera and scale states separately. Keep the startup PowerShell window open: it monitors the Wi-Fi SSID, interface and address, and stops FastAPI if Wi-Fi disconnects, the SSID is not approved, or the bound network address changes. Camera capture starts only when the user explicitly starts a scan. The owner must visually confirm that the selected camera shows the full weighing surface before food recognition.

```powershell
& .\START_SMART_NUTRITION.ps1
```

The latest explicit DirectShow index-0 captures requested 1920×1080 MJPG and decoded at 1920×1080 / reported 30 FPS using YUY2. The owner-placed tomato was visible within the provisional weighing-surface ROI. The adaptive pipeline selected `mild_blur` on one frame and `low_light` on the other. Under that processing, YOLOv8m OIV7 chose `apple` at confidence 0.279 and 0.259; custom YOLO26s returned no mapped food at 0.15 or above. A diagnostic ROI brightness offset of +20 changed OIV7 to `tomato` at 0.359 and 0.534 on those two frames, but that adjustment is not enabled because empty-surface and other-food checks are still pending. Camera identity still requires owner visual confirmation; PnP names alone do not prove AW615 identity. The runner opens only the explicitly selected camera and holds it for the active session.

Use the exact `http://<current-private-laptop-ip>:8000` endpoint printed by the startup script in Flutter Connection settings, enable **Private LAN demo (HTTP)**, test the connection, sign in, and use **Pair scale** with the `STATUS` device ID. Android debug cleartext is enabled only in the debug manifest; the Dart client still requires the explicit LAN-demo toggle and a private IPv4 or `.local` origin. The release manifest keeps `usesCleartextTraffic="false"`, and release mode rejects HTTP. Do not use phone USB data or `adb reverse` for LAN acceptance. Outside explicit LAN mode, the app keeps its loopback default.

## Debug APK build

This uses the existing Gradle cache and explicit offline mode:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
$encodedDefines = @(
  'SMARTNUTRI_ALLOW_LAN_DEMO=true',
  'SMARTNUTRI_ALLOW_LOOPBACK_TEST=true'
) | ForEach-Object {
  [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($_))
}
$dartDefines = $encodedDefines -join ','
Push-Location mobile\smartnutri_app\android
.\gradlew.bat --offline assembleDebug "-Pdart-defines=$dartDefines"
Pop-Location
```

APK output: `mobile/smartnutri_app/build/app/outputs/apk/debug/app-debug.apk`. It is local build output, not a Git artifact. A debug APK is not a public release.

## Firmware and physical acceptance

Open [the ESP32 sketch](firmware/esp32-scale/esp32_scale/esp32_scale.ino) in Arduino IDE from its containing folder. Select the installed ESP32 Dev Module core and verify actual HX711 supply and signal levels before upload. Keep **Erase All Flash Before Sketch Upload** disabled. The factor is positive counts per gram; the equation is `(filtered_raw_counts - zero_offset_counts) / 395.401978`. Read [the firmware guide](firmware/esp32-scale/README.md) for full wiring, serial, Wi-Fi and calibration steps.

Use actual kitchen-scale references. Example commands, only if the references are exactly 500 g and 1000 g:

```text
STATUS
CAL BEGIN
CAL ZERO EMPTY YYYYMMDD
CAL SPAN 500
CAL CHECK 1000
CAL SAVE       # only after check_passed and matching readback
```

Do not tare during calibration or tare a loaded plate. After `CAL SAVE`, validate stable zero, both reference masses, repeated return-to-zero and the calibration version. Then test app tare, stable weight, automatic camera capture, user correction, sourced nutrition availability, save/idempotency, diary totals, Wi-Fi loss/recovery, reboot behavior, and standalone wall-power operation in that order. Record actual measurements. No physical acceptance result is claimed in this repository report until each step has been performed on the hardware.

## Project references

- [Master plan](MASTER_PLAN.md) and [cumulative project progress](PROJECT_PROGRESS.md)
- [App integration and acceptance log](docs/app-progress.md)
- [Private LAN protocol and setup](docs/architecture/lan-scale-transport.md)
- [Live scan and tare protocol](docs/architecture/live-scale-scan.md)
- [Scale wiring and calibration](docs/hardware/wiring.md), [calibration](docs/hardware/calibration.md), [firmware README](firmware/esp32-scale/README.md)
- [Approved local model profile](computer_vision/detection/food_demo_model.json), [model evaluation limits](docs/evaluation/overnight-recall-sprint-results.md)
- [Fixed-14 nutrition review](docs/nutrition/fixed14-class-review.md)

The checkpoint, source archives, datasets, credentials, SQLite output, Android build output, diagnostics, and design archive are not committed. Review [AGENTS.md](AGENTS.md) before later work; it governs training-workspace protection, dependency changes, manual firmware operation, evidence, and scoped Git commits.
