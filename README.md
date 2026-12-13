# Smart Nutrition

Smart Nutrition combines an overhead laptop webcam, an ESP32/HX711 scale, a local FastAPI service, a Flutter app, and sourced food records. The owner adds one food type at a time; the scale supplies signed measured mass, the detector proposes a food label, and the app requires review before saving a meal.

## Current delivery status

The canonical source tree contains the integrated app, API, LAN scale transport, firmware source, model handoff, vector artwork, tests, and setup instructions. This is a **local assisted demo build**, not a public deployment or production-qualified nutrition system. The latest debug APK is built and installed on the A54. Physical acceptance still requires the owner to set up the approved private Wi-Fi, compile/upload and validate the firmware, and test the camera, scale, and phone together.

The ESP32-WROOM-32 is owner-reported as the 38-pin board, with HX711 DOUT GPIO32, SCK GPIO33, positive `395.401978` counts/gram, and a separate regulated 5 V supply. The firmware keeps calibration persistence separate from session tare. The owner compiles and uploads it manually in Arduino IDE; this repository workflow does not flash the board.

The approved YOLO26s checkpoint is local-only at `.cache/training-recovery/demo-preserved-20261212-222110/baseline-v24/best.pt` with SHA-256 `9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71`. Its fixed 14-class profile is explicitly assisted and requires user confirmation. On the official held-out split, the frozen operating point scored 80.0% precision and 38.5% recall (60 true positives, 15 false positives, 96 false negatives; 484 images, 125 containing supported classes). The 2,944-image selection-validation result was 80.00% precision and 39.79% recall. Neither establishes AW615 or meal-event accuracy. The checkpoint is not included in GitHub; its license/distribution review remains open.

All 14 detector classes have vector illustrations, covered by the 186-ID Flutter illustration test, and a source-verified USDA SR Legacy record in the local runtime database. Each record has one clearly displayed preparation default; the model does not recognize preparation, so the user must confirm or correct the proposed food before saving. The combined chips/french-fries model label defaults to a French-fries record and must remain unresolved if the visible item is potato chips. The assisted model remains low-recall and is not qualified for unattended recognition. See [the fixed-14 nutrition mapping](docs/nutrition/fixed14-class-review.md).

Supported demo labels: apple, banana, orange, tomato, cucumber, carrot, potato, salad greens, egg, bread, yogurt, rice, chips/french fries, and almonds.

## Runtime layout

```mermaid
flowchart LR
  ESP[ESP32 + HX711] -->|HMAC-authenticated telemetry and guarded empty-plate tare| API[FastAPI on laptop]
  CAM[AUSDOM AW615 over USB] --> API
  MODEL[Local YOLO26s, assisted profile] --> API
  PHONE[Flutter app] <-->|REST + WebSocket over private LAN| API
  API --> DB[(Local SQLite)]
```

The phone talks only to FastAPI; it never connects directly to the scale. USB serial remains available only as an explicitly selected fallback. There is no automatic USB/Wi-Fi fallback. LAN HTTP is confined to the locally built debug APK, an explicit in-app toggle, and a private subnet. Release builds remain HTTPS-only. No router port-forward is used.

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

The latest check found that the active Wi-Fi profile is Public and its IPv4 address is outside RFC1918 private ranges. **Do not bind the demo service to it.** The owner previously approved changes only for the earlier private Wi-Fi profile and `10.58.9.77/24` subnet. The prepared script is pinned to that exact setup and safely aborts if the profile or IP differs. Reconnect to the previously approved private network or obtain approval for an exact new private-network/firewall change, then confirm the current IP and subnet. This session could not elevate to Administrator. The existing backend env/header values for `.77` are stale until confirmed.

```powershell
Get-NetIPConfiguration -InterfaceAlias 'Wi-Fi'
Get-NetConnectionProfile -InterfaceAlias 'Wi-Fi'
# Run only if these report the already approved Galaxy / 10.58.9.77 setup.
& .\outputs\enable-lan-demo-firewall.ps1
```

The prepared script is pinned to the previously approved Wi-Fi profile and address (`Galaxy`, `10.58.9.77/24`); it allows inbound TCP 8000 for this project's Python executable, the approved local address, the matching remote subnet, and Private profile only. It does not change global firewall defaults or create a router rule. Stop if the network, address, or interface differs.

The firmware header is intentionally ignored and is not yet present in this canonical checkout. Copy the example only after confirming the shared private 2.4 GHz SSID and laptop address; then fill in the Wi-Fi password, port `8000`, and the same 64-hex-character HMAC key held in the local backend environment file. The previous App-worktree header used a different SSID and was not copied into this canonical checkout.

```powershell
Copy-Item .\firmware\esp32-scale\esp32_scale\scale_secrets.example.h `
  .\firmware\esp32-scale\esp32_scale\scale_secrets.h
```

Keep that file and the HMAC key out of version control and chat. The backend's ignored `outputs/lan-demo-backend.env` contains the paired HMAC key and the last observed LAN address. Load only the key into the current PowerShell process without printing it:

```powershell
$secretLine = Get-Content .\outputs\lan-demo-backend.env |
  Where-Object { $_ -match '^SMARTNUTRI_SCALE_SECRET=' } |
  Select-Object -First 1
if (-not $secretLine) { throw 'Local scale secret is missing.' }
$env:SMARTNUTRI_SCALE_SECRET = $secretLine.Substring('SMARTNUTRI_SCALE_SECRET='.Length)
```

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

After calibration is valid, camera index/backend are visually confirmed, firewall setup succeeds, and the 2.4 GHz header is complete, read the device ID with firmware `STATUS`. Then start from the canonical project root. Replace the private IP/subnet if DHCP changed. The model-load flag is an explicit approval to deserialize the already owner-approved local assisted-demo checkpoint; it does not waive user confirmation or nutrition review.

```powershell
$cameraIndex = Read-Host 'Enter the owner-confirmed OpenCV index for the AW615'
if ($cameraIndex -notmatch '^\d+$') { throw 'Camera index must be a nonnegative integer.' }
& .\venv\Scripts\python.exe -B -m backend.api.live_runner `
  --database .\outputs\smartnutri-live-assisted-demo.sqlite3 `
  --scale-transport wifi `
  --device-id '<device ID reported by STATUS>' `
  --lan-demo-http `
  --lan-bind-host '<current private Wi-Fi IPv4>' `
  --lan-subnet '<current private Wi-Fi CIDR>' `
  --http-port 8000 `
  --camera-index $cameraIndex `
  --camera-size 720p `
  --backend dshow `
  --assisted-demo `
  --approve-assisted-demo-model
```

The latest explicit DirectShow index-0 diagnostic opened at 1280×720 but received YUY2 rather than the requested MJPG and measured about 10 host FPS. It captured a close-up red printed surface, not the full weighing area; no food recognition was run. PnP lists the external device as `Full HD webcam` (USB VID `1BCF`, PID `2284`) and the internal UVC camera is in error state. The name and USB ID do not independently identify the camera as an AUSDOM AW615. The owner must visually confirm that identity and adjust framing to show the whole weighing surface before acceptance. The runner opens only the explicitly selected camera and holds it for the active session.

Use `http://<current-private-laptop-ip>:8000/api/v1/health` after the runner starts. In Flutter Connection settings, enter `http://<current-private-laptop-ip>:8000`, enable **Private LAN demo (HTTP)**, test the connection, sign in, and use **Pair scale** with the `STATUS` device ID. Do not use `adb reverse` for LAN acceptance. The APK default outside LAN mode remains loopback; release cleartext remains disabled.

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
