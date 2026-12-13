# SmartNutri private LAN scale transport

## Deployment boundary

The ESP32-WROOM-32 and Galaxy A54 join the same trusted 2.4 GHz network. The laptop runs FastAPI, the approved assisted YOLO26s detector, SQLite, nutrition lookup, sensor fusion, and the AW615 USB camera. Flutter talks only to FastAPI; the scale talks only to FastAPI. During live operation, ESP32 USB supplies power only. USB serial is reserved for firmware upload, initial calibration, and diagnostics; it is not an application transport, and the live runner is started with `--scale-transport wifi` and no serial fallback. The phone uses no USB data or `adb reverse`.

The debug APK uses the debug-only Android network-security resource, which permits cleartext at the platform layer. The Dart API client narrows that path to a debug build, an explicit **Private LAN demo (HTTP)** toggle, and a private IPv4 or `.local` endpoint. The main manifest retains `usesCleartextTraffic="false"`, and release mode rejects HTTP. Do not distribute the debug APK as a release, use public Wi-Fi, or create a router port-forward.

## Current network and firewall gate

Last observed on 2026-12-13: laptop Wi-Fi profile `Galaxy`, interface `Wi-Fi` (index 18), IPv4 `10.58.9.77/24`, gateway `10.58.9.168`, Windows category `Public`. The laptop is on the A54 hotspot. DHCP can change these values; startup detects them again. The runner accepts the private RFC1918 subnet and does not change Windows network categories.

The owner approved this inbound rule, but Windows denied creating it without an elevated administrator token. The rule is still absent. Run it once in **Administrator PowerShell**:

```powershell
New-NetFirewallRule -DisplayName 'SmartNutri FastAPI LAN - WiFi LocalSubnet' -Direction Inbound -Action Allow -Enabled True -Profile Public,Private -Program 'C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale\venv\Scripts\python.exe' -Protocol TCP -LocalPort 8000 -LocalAddress Any -RemoteAddress LocalSubnet -InterfaceAlias 'Wi-Fi' -Description 'Owner-approved SmartNutri local demo API access from current Wi-Fi subnet only'
```

This scopes inbound TCP 8000 to the project Python executable, Wi-Fi, and the currently connected local subnet. It does not change a network profile, disable the firewall, or add router exposure. `START_SMART_NUTRITION.ps1` checks that the active rule has the approved scope and refuses to start if it does not.

## Local Wi-Fi and HMAC setup

Run once from the canonical project root:

```powershell
& .\scripts\configure-scale-wifi.ps1
```

The helper prompts locally for the A54 hotspot SSID/password and optionally a trusted home 2.4 GHz network. It reads the existing 32-byte HMAC key from ignored `outputs/lan-demo-backend.env` without printing it, then creates ignored `firmware/esp32-scale/esp32_scale/scale_secrets.h` and `outputs/smartnutri-local-network.json`. The allowlist contains SSIDs but no passwords. Never commit or share the generated header or key.

The ESP32 tries to resolve the configured laptop hostname through mDNS, then uses the IPv4 fallback captured during provisioning. Android could not resolve `NIGHTFURY.local` in the latest check, and ESP32 mDNS discovery on the A54 hotspot is not yet physically verified. The fallback can become stale after a DHCP change. Flutter stores the selected endpoint securely and the startup script prints the current URL, but changed-address recovery still requires physical verification. If automatic discovery fails, update the app's Connection endpoint and verify ESP32 reconnection before the demo.

## One-click backend startup

After manual firmware upload, use `STATUS` to get the real scale device ID. On first run, the startup script asks for that ID and an explicit camera index/backend/size, then keeps those non-secret settings in ignored `outputs/smartnutri-live-config.json`.

```powershell
& .\START_SMART_NUTRITION.ps1
```

The script uses the existing `venv`, detects the active Wi-Fi address/prefix/gateway/profile, enforces the local SSID allowlist, verifies the Python-only LocalSubnet firewall rule, checks the approved checkpoint SHA-256, verifies the 14 current sourced nutrition mappings and database integrity, checks the external UVC camera is present, rejects duplicate port-8000 listeners, and checks for an active adb reverse mapping. It starts the actual FastAPI runner on the current Wi-Fi IPv4 address, waits for `/api/v1/health`, and prints backend/model/nutrition/camera/scale states separately. Keep the startup PowerShell window open: a 500 ms guard monitors the approved SSID, Wi-Fi interface, address and gateway. It stops FastAPI on disconnection, an unapproved SSID, or network-address change; closing the monitored script also stops the child process. Rerun the script on an approved network to bind to its current address. It does not open the camera during startup: the existing pipeline opens it only after an explicit app scan/tare session. It never starts serial acquisition.

Current local model: YOLO26s, 640 input, one-to-many detection with NMS, confidence 0.2922089695930481, fixed supported class IDs `[1, 5, 53, 75, 27, 19, 60, 64, 30, 12, 81, 63, 23, 0]`; checkpoint SHA-256 `9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71`. Held-out precision is 80.0% and recall 38.46%; this is an assisted proposal model, not unattended recognition. The user must confirm/correct results. The 14 USDA SR Legacy records have explicit preparation defaults; the model does not identify preparation.

Camera selection remains explicit. The latest diagnostic used OpenCV index 0, DirectShow, requested 1280×720 MJPG and received YUY2 at about 10 host-measured FPS. The owner confirms the red printed housing is the weighing surface; the captured surface was empty, so no food inference was run. The USB VID/PID does not independently prove the camera is an AW615. Confirm the physical device identity and test a real food capture before recognition acceptance.

## HTTP, WebSocket, and scale protocol

After startup, substitute the exact current IPv4 address printed by the script:

- App origin: `http://<current-laptop-ip>:8000`
- Backend health: `http://<current-laptop-ip>:8000/api/v1/health`
- ESP32 challenge: `GET /api/v1/scale/challenge?device_id=<scale-id>`
- ESP32 telemetry: `POST /api/v1/scale/telemetry`
- Authenticated Flutter tare/scan command: `POST /api/v1/scan/live`
- Authenticated live session updates: `ws://<current-laptop-ip>:8000/api/v1/ws/sessions/<session-id>`

In Flutter Connection settings, enter the printed origin, enable **Private LAN demo (HTTP)**, test the connection, sign in, and pair the exact device ID reported by `STATUS`. Do not use `localhost` on the phone. Outside explicit LAN mode, the app keeps its loopback default. The secure token store preserves the configured origin across app restarts.

The ESP32 requests a one-use 256-bit nonce, then signs the fixed schema-v1 telemetry body, device ID, nonce, and optional acknowledgement headers with its per-device HMAC-SHA256 key. The server accepts only the paired device and rejects invalid signatures, consumed/expired nonces, duplicate or out-of-order sequence numbers, stale readings, retired boots, malformed values, and calibration-invalid grams. Successful responses are signed and carry the next nonce. The Wi-Fi worker reconnects with bounded backoff and sends the newest available sample; it does not queue stale readings during outages. HX711 sampling remains independent of the network task.

Only the guarded empty-plate `TARE EMPTY` command is available over the network. The app explicitly requests it; the backend requires a stable calibrated positive gross reading and matches the acknowledgement to request ID, boot ID, sequence, and calibration version. It then waits for a newer stable tared reading within 0.5 g of zero. A timeout, duplicate/stale acknowledgement, disconnect, or reboot cannot confirm tare. Calibration remains a separate owner-operated serial workflow and tare never changes the calibration factor.

## Physical acceptance

Software checks do not establish hardware acceptance. Keep physical results separate from fixtures and automated tests.

1. The owner compiles/uploads the sketch manually in Arduino IDE with the existing board core, no full-flash erase, and verified 38-pin ESP32-WROOM-32 wiring (HX711 DOUT 32, SCK 33). Preserve Preferences.
2. Use `STATUS`, the existing two-reference validation procedure, and actual kitchen-scale masses. Save only after both readings pass; confirm the configured positive 395.401978 counts/gram factor, calibration version, signed grams, and reboot persistence. Codex does not flash or issue `CAL SAVE`.
3. Close Serial Monitor and serial acquisition. For today's run, power the ESP32 from USB 5 V only; remove any phone USB/adb reverse dependency. Tomorrow, test the regulated 5 V adapter separately without changing the data path.
4. Start the backend, verify HTTP health, pair the real device, and confirm authenticated telemetry through Wi-Fi. Health states distinguish backend reachability, scale offline, calibration required, and ready; the live weight message separately reflects stable/warming/unstable readings.
5. Place an empty plate and use app Tare. Verify the matching acknowledgement and stable zero. Place one known food, observe the ≥5 g signed change, continuous 7 s stability within 2 g peak-to-peak, fresh image capture, actual model candidates, user confirmation/correction, measured-mass nutrition, illustration, and saved diary totals.
6. Repeat additions/removal, then test Wi-Fi loss/recovery, ESP32 reboot, calibration persistence, zero return, repeatability, drift, camera reconnect, and standalone power. No physical result is marked passed until observed and recorded.
