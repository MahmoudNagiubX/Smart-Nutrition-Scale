# ESP32-WROOM scale sketch

The owner compiles, uploads, and operates this firmware manually in Arduino IDE. Codex prepares the source and instructions. This candidate has not been compiled or flashed.

## Sketch contents

Open the sketch directory `firmware/esp32-scale/esp32_scale/` in Arduino IDE. The sketch file must remain named `esp32_scale.ino`; its local `scale_logic.hpp` sits beside it. No third-party Arduino library is used by the source. It uses the ESP32 Arduino core and its `Arduino.h`/ESP system headers.

The reported target is an ESP32-WROOM-32 scale controller with an HX711 and 5 kg load cell. GPIO32 DOUT and GPIO33 SCK are candidates from the plan only. Verify the exact board/module, carrier power and logic levels, and physical wiring before selecting the matching board entry or connecting the sensor. Do not infer the board profile or wiring from this generic source.

## Manual owner workflow

1. Inspect readable labels and revisions on the actual controller and HX711 carrier. Verify the load-cell pin mapping and safe logic voltage from their documentation.
2. In the owner's existing Arduino IDE, open the sketch directory and select only a board entry that matches the identified hardware. Use the owner's already available ESP32 Arduino core and its board-specific flash settings. If the matching core or driver is absent, stop; do not install it automatically.
3. Compile in Arduino IDE and record the selected board/core versions and any errors. A successful compile is source/build evidence only.
4. Before any upload, preserve the existing firmware/recovery route, confirm power/wiring and the intended serial port, and make the upload decision explicitly. Upload and operate manually; Codex does not invoke flashing tools.
5. For serial observation, use 115200 baud after the owner has safely connected the verified device. Do not infer calibration or stability from raw output.

## Behavior and limits

The sketch performs a readiness check before reading 24 signed HX711 bits and sends the 25th A128 channel/gain pulse. It emits JSON raw counts, a diagnostic median-of-five/EMA count, and a bounded no-ready error. Calibration is reported missing, grams are null, tare is not applied, and stability is unknown. EMA alpha `0.25` and the 1500 ms no-ready timeout are provisional, not bench-characterized. There is no automatic tare, calibration storage, or actuator behavior.

Pure math/filter/calibration/tare logic remains in `scale_logic.hpp`. Host assertions are in `tests/firmware/test_scale_logic.cpp`; that C++ executable was not run because the available Windows NDK Clang lacked the C++ standard-library headers. No generic camera sketch was created because no camera firmware source was present. NanoCam revision, sensor configuration, pins, JPEG behavior, optics, and capture remain open.
