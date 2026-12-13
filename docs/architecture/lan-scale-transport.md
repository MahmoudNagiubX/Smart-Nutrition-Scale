# SmartNutri private LAN scale transport

## Deployment

The ESP32 sends scale telemetry to the laptop over the same private 2.4 GHz Wi-Fi network as the Galaxy A54. FastAPI runs on the laptop and remains the phone's only API endpoint. The laptop camera stays connected by USB to Windows. Neither ESP32 USB data, phone USB data, nor `adb reverse` is part of the runtime path.

Wi-Fi and USB are explicit scale transports. Select `--scale-transport wifi` for this setup or `--scale-transport usb --port COM5` for the existing serial fallback. A connection failure never changes transports automatically.

LAN HTTP is a local debug/demo mode because the laptop has no configured TLS certificate. The runner binds to one private IPv4 address and accepts HTTP only from one explicitly supplied private subnet. The debug Android network policy is in the debug source set; the main/release manifest still disables cleartext. The Flutter client additionally requires a LAN-demo build, the in-app **Private LAN demo (HTTP)** toggle, and a private IPv4 or `.local` hostname. Do not use this mode on public Wi-Fi, create a router port-forward, or distribute the debug APK as a release.

## Current laptop LAN setup

The earlier authorized setup was the owner's private Wi-Fi profile at `10.58.9.77/24`, subnet `10.58.9.0/24`, interface 18, and port 8000. The latest read-only check found the active Wi-Fi profile is Public and its IPv4 address is outside RFC1918 private ranges; do not bind the LAN demo there. No backend listener is running on 8000.

The existing approval applies only to `Galaxy` / `10.58.9.77/24`. The local ignored script `outputs/enable-lan-demo-firewall.ps1` is pinned to that profile, address, subnet and canonical Python executable. It checks all preconditions and aborts if they differ. The earlier elevated attempt could not apply the changes because this session lacked Administrator rights. Do not run it on the currently observed network. Reconnect to the previously approved network, confirm the IP has not changed, and run it from elevated PowerShell; otherwise get approval for a new exact private-network rule. It changes only that Wi-Fi profile and adds inbound TCP 8000 for the project Python executable, local IP and subnet, Private profile. It does not alter global firewall defaults or add a router port-forward.

~~~powershell
Get-NetIPConfiguration -InterfaceIndex 18
Get-NetConnectionProfile -InterfaceIndex 18
Set-NetConnectionProfile -InterfaceIndex 18 -NetworkCategory Private
$PythonExe = 'C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale\venv\Scripts\python.exe'
New-NetFirewallRule -DisplayName 'SmartNutri private LAN demo TCP 8000' -Direction Inbound -Action Allow -Protocol TCP -LocalAddress 10.58.9.77 -LocalPort 8000 -RemoteAddress 10.58.9.0/24 -Program $PythonExe -Profile Private -EdgeTraversalPolicy Block
~~~

Afterward verify the profile is Private and inspect the rule's program, local/remote addresses, port, protocol and profile. If the laptop address or subnet changed, regenerate the local firmware header and revise these values before starting FastAPI.

## Device authentication and protocol

1. Pair the device ID through the authenticated Flutter **Pair scale** flow. The server pins one device ID and stores user ownership in the existing device table. The LAN challenge and telemetry routes reject unpaired or wrong IDs.
2. The ESP32 requests `GET /api/v1/scale/challenge?device_id=<id>`. The server returns a 256-bit, one-use random nonce. Challenges expire after ten seconds.
3. The ESP32 posts the unchanged schema-v1 weight JSON to `POST /api/v1/scale/telemetry`. It signs the nonce, pinned device ID, optional tare acknowledgement headers, and exact body bytes with that device's HMAC-SHA256 key. The server consumes the nonce, checks the HMAC in constant time, validates the telemetry contract, and rejects duplicate sequences, invalid payloads, retired boots, and stale relative timing.
4. A successful response supplies the next one-use nonce and is HMAC signed by the same per-device key. The ESP32 verifies that response before accepting the next nonce or the optional command. It accepts only the literal `TARE EMPTY` action, bound to a request ID and current boot ID.
5. Tare still starts only after the app owner taps **Tare empty plate**. FastAPI requires a stable positive calibrated gross reading, sends one request ID, and waits for an acknowledgement carrying that exact ID from the same boot and calibration version. While the new session zero settles, firmware continues reporting its actual calibrated net grams and calibration version with `stability_state=warming`; it does not report tare success yet. FastAPI then requires a newer stable `tared` reading within 0.5 g of zero. Duplicate, stale, timed-out, disconnected, wrong-request, uncalibrated, or rebooted messages cannot confirm tare or arm a scan. No calibration, reset, or arbitrary command is available over Wi-Fi.

The firmware sends only its latest observation at up to 4 Hz over Wi-Fi; it does not buffer samples during an outage. HX711 sampling, filtering, overload checks, and USB serial recovery remain in the Arduino loop. Wi-Fi reconnection uses bounded exponential backoff. A scan source is bound to the boot ID it opened with and fails closed on reboot or stale readings.

The device HMAC secret is 32 random bytes written as 64 hexadecimal characters. Generate one key locally with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Store that same per-device key in the ignored `firmware/esp32-scale/esp32_scale/scale_secrets.h` and in the laptop process environment variable `SMARTNUTRI_SCALE_SECRET`. Do not put it in source control, app settings, logs, screenshots, or a shared multi-device key file. The SSID and Wi-Fi password also stay only in `scale_secrets.h`.

## Laptop setup

1. Give the laptop a reserved DHCP address on the private Wi-Fi network. Find its current address with `ipconfig`; use the IPv4 address of the Wi-Fi adapter, not the USB/Ethernet or VPN adapter.
2. Copy the safe template and fill in the private Wi-Fi credentials, laptop Wi-Fi IPv4 address, port `8000`, and unique HMAC key:

   ```powershell
   Copy-Item firmware/esp32-scale/esp32_scale/scale_secrets.example.h firmware/esp32-scale/esp32_scale/scale_secrets.h
   ```

3. Keep `scale_secrets.h` local; `.gitignore` excludes it. Compile and upload the sketch manually in Arduino IDE as described in the firmware README. The project does not install board cores or flash the board.
4. Create a private environment variable for the backend run:

   ```powershell
   $env:SMARTNUTRI_SCALE_SECRET = '<the same 64 hexadecimal characters>'
   ```

5. Choose the laptop Wi-Fi address and subnet. Create only this firewall rule if Windows Firewall blocks the demo. Run the rule command from an elevated PowerShell window; it scopes inbound TCP 8000 to the selected laptop address, private profile, Python executable, and local subnet. The project does not alter firewall settings:

   ```powershell
   $LaptopIp = '192.168.1.20'
   $LanSubnet = '192.168.1.0/24'
   $PythonExe = (Get-Command python).Source
   New-NetFirewallRule -DisplayName 'SmartNutri LAN demo TCP 8000' -Direction Inbound -Action Allow -Protocol TCP -LocalAddress $LaptopIp -LocalPort 8000 -RemoteAddress $LanSubnet -Program $PythonExe -Profile Private
   ```

6. The production runner still requires a published manifest/checkpoint, reviewed taxonomy, and reviewed production nutrition records. The owner-approved local assisted-demo path is separate and does not claim production qualification or complete nutrition. It uses the isolated taxonomy-only database described below.

   ```powershell
   python -m backend.api.live_runner `
     --database '<production database path>' `
     --scale-transport wifi `
     --device-id '<scale ID recorded during firmware setup>' `
     --lan-demo-http `
     --lan-bind-host '192.168.1.20' `
     --lan-subnet '192.168.1.0/24' `
     --http-port 8000 `
     --camera-index 0 `
     --backend dshow `
     --manifest '<approved model manifest path>' `
     --trusted-root '<approved model root>' `
     --manifest-sha256 '<approved manifest hash>' `
     --taxonomy-sha256 '<approved taxonomy hash>' `
     --approve-checkpoint-load
   ```

   Camera index and backend must be the visually confirmed explicit selection. The HTTP service binds only to the supplied private address; it never binds to `0.0.0.0`. `--scale-transport usb --port COM5` is the separate explicit fallback and binds to loopback by default.

## Owner-approved local assisted demo

The final local demo may load the owner-approved fixed-14 YOLO26s checkpoint after an explicit approval flag. It remains an assisted model: predictions require user confirmation, its held-out recall is 38.5%, and zero of its 14 classes currently has an approved production nutrition record. The database initializer creates the pinned 83-class taxonomy only; absent nutrition remains unavailable. Never use a fixture database for this runner.

Initialize once (the command refuses to replace an existing file):

```powershell
& .\venv\Scripts\python.exe -B -m backend.api.initialize_assisted_demo_database `
  --database .\outputs\smartnutri-live-assisted-demo.sqlite3 `
  --approve-assisted-demo-taxonomy
```

After filling the ignored Wi-Fi header, obtaining a valid calibrated `STATUS`, confirming the private LAN/firewall, and visually aiming the explicit camera:

```powershell
& .\venv\Scripts\python.exe -B -m backend.api.live_runner `
  --database .\outputs\smartnutri-live-assisted-demo.sqlite3 `
  --scale-transport wifi `
  --device-id '<device ID from STATUS>' `
  --lan-demo-http `
  --lan-bind-host '<current private laptop IPv4>' `
  --lan-subnet '<current private CIDR>' `
  --http-port 8000 `
  --camera-index 0 `
  --camera-size 720p `
  --backend dshow `
  --assisted-demo `
  --approve-assisted-demo-model
```

The HMAC key is read from the current process environment variable `SMARTNUTRI_SCALE_SECRET`; never put it on the command line. Configure the same origin in Flutter and enable the debug-only Private LAN HTTP setting. The current network is not a permitted bind target.

## Android and exact URLs

Build the debug-only demo APK from the existing local Gradle cache without package resolution:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
$encodedDefines = @('SMARTNUTRI_ALLOW_LAN_DEMO=true', 'SMARTNUTRI_ALLOW_LOOPBACK_TEST=true') | ForEach-Object {
  [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($_))
}
$dartDefines = $encodedDefines -join ','
Push-Location mobile/smartnutri_app/android
.\gradlew.bat --offline assembleDebug "-Pdart-defines=$dartDefines"
Pop-Location
```

This debug build includes the loopback-only test flag for the `127.0.0.1` default and the LAN-demo flag for private-address testing. For phone-to-laptop use, enter `http://192.168.1.20:8000`, turn on **Private LAN demo (HTTP)**, and tap **Test connection**. Pair the ID recorded during firmware setup. The main release manifest remains `usesCleartextTraffic="false"`; both insecure debug paths are disabled by release mode.

- App connection origin: `http://192.168.1.20:8000`
- Backend status: `http://192.168.1.20:8000/api/v1/health`
- Device challenge (scale only): `http://192.168.1.20:8000/api/v1/scale/challenge?device_id=<scale-id>`
- Device telemetry (scale only): `http://192.168.1.20:8000/api/v1/scale/telemetry`
- Authenticated scan/tare route used by Flutter: `POST http://192.168.1.20:8000/api/v1/scan/live`
- Authenticated session updates use the same origin over WebSocket (`ws://` in LAN-demo debug, `wss://` for HTTPS deployments).

Use a hostname such as `smartnutri-laptop.local` only when it resolves on the phone and ESP32. For the ESP32 host config, a reserved IPv4 address is the most reliable option.

## Physical acceptance checklist

Software tests and builds do not establish physical acceptance. Keep each result separate.

1. Calibrate and validate the actual load cell with reference masses weighed on the kitchen scale. Confirm the saved calibration status/version and polarity; the configured factor is now `395.401978` counts per gram. Do not tare during calibration. Existing records made with `432.413452` are not silently accepted, and firmware does not auto-save calibration.
2. Power the ESP32 from its USB wall adapter. Disconnect its USB data cable; leave the laptop camera on USB. Connect the phone to the same private Wi-Fi. Before this test, confirm `adb reverse --list` shows no mapping (or do not connect phone USB at all). No phone USB data or reverse tunnel is used.
3. Pair the scale in the app, then check `GET /api/v1/health`: `scale=ready` means the paired ESP32 is sending fresh calibrated telemetry. `scale=offline` indicates missing telemetry; `scale=calibration_required` means the firmware correctly reports missing/invalid calibration. A failed health request means the backend is unreachable.
4. Start a new scan. Place only the empty plate, tap **Tare empty plate** once, and wait for the acknowledged request and stable net reading within 0.5 g. Confirm calibration version does not change.
5. Place one known food/mass. Wait for stability and remove hands when requested. Confirm camera capture, recognition, mass in grams, verified nutrition source and totals, then save once and check the diary entry.
6. Interrupt Wi-Fi without disconnecting power. The app must stop treating readings as ready and must not tare or trigger a scan from stale data. Restore Wi-Fi; verify automatic reconnect and fresh sequence. Reboot the scale only after stopping the active scan; confirm the new boot ID requires a new session and tare.

No physical acceptance is claimed here. This checkout has no authorized phone attached for this turn, no calibration operation was performed, and the production model/nutrition gates must be explicitly satisfied before a live food scan.
