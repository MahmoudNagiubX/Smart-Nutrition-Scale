# Hardware identity and bill of materials

Evidence date: 2026-12-13. Owner-provided hardware details are recorded separately from physical inspection.

| Item | Plan-reported target | Observed evidence | Status and consequence |
|---|---|---|---|
| Camera board | Juxi ESP32-S3 NanoCam, likely N16R8 | No owner photo, readable silkscreen/revision, USB identifier, or board configuration supplied. Safe serial inventory returned no ports. | **Reported / not observed.** Conditional source reference only; no project board profile selected. |
| Camera sensor | GC2145 | Vendor page documents GC2145 as the NanoCam default. No physical sensor marking or captured frame observed. | **Source-backed conditional / not physically verified.** |
| Scale controller | 38-pin ESP32-WROOM-32 module/board | Owner confirms 38-pin ESP32-WROOM-32. No board photo, module marking, vendor/PCB revision, or enumerated serial port supplied. | **Owner-confirmed model / not physically inspected.** The sketch uses GPIO32/33 as specified. |
| ADC carrier | HX711 | Owner reports HX711 powered at 3.3 V. No carrier board, silkscreen, regulator/DVDD routing or DOUT level inspected. | **Reported / not observed.** Confirm actual carrier logic compatibility before operation. |
| Load cell | 5 kg straight-bar strain gauge load cell | Owner confirms this hardware configuration; no readable label, bridge pinout, dimensions or mount inspection supplied. | **Owner-confirmed type / not physically inspected.** Verify mounting and connector mapping before applying reference loads. |
| ESP32 power | External regulated 5 V adapter | Owner reports this power source. Adapter output and board input path were not measured. | **Reported / not electrically tested.** |
| LED ring/light | Planned illumination | No model, voltage, current, connector, or position observed. | **Not observed.** No power recommendation can be verified. |
| Plate, mount, enclosure | Plan target | No measurements or physical setup inspected. | **Not measured.** Fit, load path, clearances, camera height and field of view remain unverified. |

The scale source is prepared for the owner's manual Arduino IDE workflow. Arduino CLI 1.6.0 with the locally installed ESP32 core 4.0.0 compiled `esp32:esp32:esp32` using only the example placeholder header: 1,103,945 bytes flash (84%) and 52,656 bytes RAM (16%). This is source/build evidence only; it does not verify board labels, carrier wiring, calibration or operation. No firmware was uploaded, and the temporary placeholder header was removed.

The official NanoCam documentation lists an ESP32-S3 N16R8 variant with 16 MB flash and 8 MB octal PSRAM, and GC2145 as its default DVP camera; those facts are conditional on matching that exact board. See [Juxi hardware specification](https://wiki.juxitech.com/tutorials/accessories/esp32-nanocam/ESP32-NanoCam-Hardware-Spec) and [Espressif camera-driver support](https://github.com/espressif/esp32-camera).
