# Wiring and power verification

**Owner-reported configuration:** 38-pin ESP32-WROOM-32, HX711 DOUT GPIO32, HX711 SCK GPIO33, HX711 supply 3.3 V, ESP32 external regulated 5 V adapter. This is the intended setup, not a physical inspection or electrical test. Carrier revision, regulator/DVDD routing, DOUT voltage and actual wire placement remain unverified.

## Scale candidate

| Net | Candidate | Evidence / open check |
|---|---|---|
| HX711 DOUT | ESP32 GPIO32 | Owner-selected for the 38-pin WROOM-32; physical hookup and safe logic level not inspected. |
| HX711 PD_SCK | ESP32 GPIO33 | Owner-selected for the 38-pin WROOM-32; physical hookup not inspected. |
| Ground | Common MCU, HX711 and supply ground | Confirm actual common-ground wiring before operation. |
| HX711 supply | 3.3 V, owner-reported | Check the actual carrier's regulator, DVDD and VCC routing; do not assume breakout behavior. |
| ESP32 supply | External regulated 5 V adapter, owner-reported | Adapter output/current and board input path not measured here. |
| Bridge terminals | Unselected | Confirm the load-cell datasheet/markings and carrier pin labels. Do not infer wire colors. |

The ESP32-WROOM-32 datasheet gives a 3.0–3.6 V recommended module supply and digital input absolute maximum of VDD + 0.3 V (3.6 V at 3.3 V). Do not treat ESP32 GPIO as 5 V tolerant. The HX711 datasheet specifies 2.6–5.5 V chip supply and says DVDD should match the MCU digital supply. This does not prove that an HW-031 breakout can safely be powered at the desired voltage: its regulator, DVDD connection, and DOUT level must be checked on the actual board first. References: [Espressif ESP32-WROOM-32 datasheet](https://documentation.espressif.com/esp32_wroom-32_datasheet_en.pdf), [HX711 V2.0 datasheet](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/73/HX711.pdf).

Before any future power-on: identify every board and revision from labels; photograph the unpowered setup; trace VCC/GND/DOUT/SCK; confirm logic level at DOUT; check load-cell orientation and mechanical support; ensure no metal load cell can be side-loaded or bent; and confirm current-limited supply settings from the actual module specifications. Do not connect the HX711 to an unconfirmed 5 V carrier output.

## Camera candidate

Juxi's published guide lists NanoCam I2C SDA=IO41 and SCL=IO42 and a camera DVP mapping. Those pins are source-backed for the documented guide only. No board revision or exposed-pin map was confirmed here. Camera firmware must remain conditional until the owner identifies the board and the vendor pin map is matched to its labels. See [the NanoCam hardware page](https://wiki.juxitech.com/tutorials/accessories/esp32-nanocam/ESP32-NanoCam-Hardware-Spec).
