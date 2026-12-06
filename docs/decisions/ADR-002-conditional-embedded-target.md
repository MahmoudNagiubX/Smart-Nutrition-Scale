# ADR-002: Owner-operated Arduino IDE firmware workflow

- Status: Accepted for Phase 01-R1 recovery; hardware validation pending
- Date: 2026-12-06

## Context

The plan reports an ESP32-WROOM-32, HX711, and 5 kg load cell, with candidate GPIO32 DOUT and GPIO33 SCK. No board labels, carrier, wiring, or serial port were physically observed. The owner specified that ESP32 firmware will be compiled, uploaded, and operated manually in Arduino IDE. No usable camera firmware source was present in this workspace.

## Decision

Preserve the existing scale logic and organize the source as `firmware/esp32-scale/esp32_scale/esp32_scale.ino` with its local `scale_logic.hpp`. Keep GPIO32/33 conditional on physical wiring verification. Codex prepares source and instructions; the owner selects the matching Arduino IDE board/core and performs compile, upload, and operation. Do not install PlatformIO, Arduino CLI, ESP-IDF tools, board cores, drivers, or automated flashing infrastructure. Do not fabricate camera firmware.

## Consequences

The sketch has not been compiled or uploaded. The exact board/core settings, pin map, signal voltage, calibration, and physical behavior remain unverified. The owner must confirm hardware and manually compile before any separately authorized operation. A host source or logic check cannot qualify the device.
