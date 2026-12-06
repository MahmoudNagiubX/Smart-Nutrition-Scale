# Hardware identity and bill of materials

Evidence date: 2026-12-06. No hardware was physically identified in this work session.

| Item | Plan-reported target | Observed evidence | Status and consequence |
|---|---|---|---|
| Camera board | Juxi ESP32-S3 NanoCam, likely N16R8 | No owner photo, readable silkscreen/revision, USB identifier, or board configuration supplied. Safe serial inventory returned no ports. | **Reported / not observed.** Conditional source reference only; no project board profile selected. |
| Camera sensor | GC2145 | Vendor page documents GC2145 as the NanoCam default. No physical sensor marking or captured frame observed. | **Source-backed conditional / not physically verified.** |
| Scale controller | 38-pin ESP32-WROOM-32 module/board | No board photo, module marking, vendor/PCB revision, or enumerated serial port supplied. | **Reported / not observed.** The Arduino IDE sketch is a source candidate only; board selection and compilation await owner validation. |
| ADC carrier | HX711 HW-031 | No carrier board, silkscreen, regulator/level wiring, or solder bridge inspected. | **Reported / not observed.** Exact supply and logic compatibility remain a safety gate. |
| Load cell | 5 kg strain gauge load cell | No label, dimensions, bridge pinout, mounting, rated load, or condition evidence. | **Reported / not observed.** Do not wire by guessed conductor colors or apply load before confirming mounting. |
| LED ring/light | Planned illumination | No model, voltage, current, connector, or position observed. | **Not observed.** No power recommendation can be verified. |
| Plate, mount, enclosure | Plan target | No measurements or physical setup inspected. | **Not measured.** Fit, load path, clearances, camera height and field of view remain unverified. |

The scale source is prepared for the owner's manual Arduino IDE workflow. No Arduino board/core version or board profile was selected because the physical module and carrier were not identified. No firmware was compiled or uploaded. The owner must select settings that match the actual board after confirming its labels and wiring.

The official NanoCam documentation lists an ESP32-S3 N16R8 variant with 16 MB flash and 8 MB octal PSRAM, and GC2145 as its default DVP camera; those facts are conditional on matching that exact board. See [Juxi hardware specification](https://wiki.juxitech.com/tutorials/accessories/esp32-nanocam/ESP32-NanoCam-Hardware-Spec) and [Espressif camera-driver support](https://github.com/espressif/esp32-camera).
