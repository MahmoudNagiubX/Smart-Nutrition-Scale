# ADR-018: ESP32 scale transport over a private LAN

- Status: accepted by owner for implementation
- Date: 2026-12-13
- Scope: integrated Smart Scale canonical workspace (`main`)

## Decision

The ESP32 scale, Windows laptop, and Galaxy A54 use the same private 2.4 GHz Wi-Fi network. ESP32 telemetry and the fixed guarded empty-plate tare operation use an authenticated device-scoped HTTP link to FastAPI on the laptop. Flutter continues to use FastAPI as its only API; the camera remains attached to the laptop by USB. The existing USB scale transport remains selectable by an explicit runner option and is never an automatic fallback.

The LAN demo binds FastAPI to one configured private IPv4 address and restricts HTTP and WebSocket clients to an explicit private subnet. The Flutter app enables LAN HTTP only in a build compiled for the demo, after an explicit in-app toggle, and only for private IPv4 or `.local` hosts. Release HTTP remains rejected and Android's main/release manifest retains cleartext disabled.

## Safety and recovery

- Per-device 32-byte HMAC keys authenticate exact telemetry bytes and signed responses. One-use, expiring server challenges and the existing sequence/boot checks reject replay and stale telemetry.
- Telemetry schema and weight semantics remain unchanged. Missing or invalid calibration keeps grams null. Calibration persistence and serial calibration/recovery commands remain separate from session tare.
- The only network command is fixed `TARE EMPTY`, bound to a request ID, device, boot, calibration version, and a newer sequence. The host requires its matching acknowledgement and a stable calibrated zero within 0.5 g before the meal pipeline acknowledges tare.
- The ESP32 samples HX711 in the existing loop while a separate task handles Wi-Fi with bounded retry/backoff and latest-value telemetry. Loss, stale data, disconnect, duplicate acknowledgement, or reboot cannot confirm tare or trigger a scan.

## Consequences

The debug LAN path uses plaintext on the private subnet, so use it only for the owner-operated demo and do not expose the port publicly. The firmware Wi-Fi configuration and device key live in ignored local `scale_secrets.h`; the backend key is supplied through `SMARTNUTRI_SCALE_SECRET`. Physical calibration, firmware upload, Wi-Fi loss/recovery, camera, model, and real nutrition acceptance remain owner-run gates.

## Verification state

The LAN link and source have deterministic tests for pairing, wrong IDs, signed telemetry, replay/staleness, reconnect, reboot, request-matched tare acknowledgement, stable-zero verification and disconnect cancellation. The current checked network is Public and has an IPv4 address outside private ranges, so it is not a valid bind target. The local firewall script remains pinned to the previously approved private profile and `10.58.9.77/24` and aborts on mismatch. Port 8000 has no listener. ADB sees no phone, no external camera is present, and a current LAN request cannot be physically verified. Until the owner reconnects the approved private network (or approves an exact new scoped rule), completes firmware Wi-Fi configuration/calibration, and connects the A54 without USB/reverse, physical LAN acceptance remains unverified.
