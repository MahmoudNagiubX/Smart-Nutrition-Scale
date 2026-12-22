<div align="center">

<img src="docs/images/banner.webp" alt="Smart Nutrition Scale: weigh each food, confirm what it is, and see its nutrition" width="100%" />

**A kitchen scale, a camera and a phone app that work together to weigh each food on your plate and add up its nutrition.**

[![CI](https://github.com/MahmoudNagiubX/Smart-Nutrition-Scale/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MahmoudNagiubX/Smart-Nutrition-Scale/actions/workflows/ci.yml)

<img src="https://img.shields.io/badge/Flutter-A3142B?style=for-the-badge&logo=flutter&logoColor=white" alt="Flutter" />
<img src="https://img.shields.io/badge/FastAPI-A3142B?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
<img src="https://img.shields.io/badge/YOLO26s-A3142B?style=for-the-badge" alt="YOLO26s" />
<img src="https://img.shields.io/badge/OpenCV-A3142B?style=for-the-badge&logo=opencv&logoColor=white" alt="OpenCV" />
<img src="https://img.shields.io/badge/ESP32-A3142B?style=for-the-badge&logo=espressif&logoColor=white" alt="ESP32" />

[Screenshots](#screenshots) · [How it works](#how-it-works) · [Status](#status) · [Run it](#run-it-with-sample-data) · [Limitations](#limitations)

<img src="docs/images/today.webp" alt="Today screen showing 840.5 kcal eaten, 42 percent of the daily goal, with protein, carbs and fat" width="260" />
<img src="docs/images/scan.webp" alt="Scan screen with a 152 gram apple on the plate and its nutrition" width="260" />
<img src="docs/images/week.webp" alt="Weekly chart of daily energy against a 2000 kcal target" width="260" />

</div>

## The idea

Food apps guess portion sizes. Smart Nutrition measures them. You place one food at a time on the scale, the camera suggests what it is, you confirm, and the app logs the measured weight with nutrition values from USDA records.

## Screenshots

| Welcome | Diary | Saved meal |
|---|---|---|
| ![Welcome screen with the headline Your plate, understood](docs/images/welcome.webp) | ![Diary listing saved meals by weight and food](docs/images/diary.webp) | ![Saved meal with 300 grams of bread and carrot and its nutrients](docs/images/meal.webp) |

These show the real app and API, run on a desktop with made-up meals and simulated scale readings. No hardware was connected, which is why the scan screen says "Fixture mode".

## The scale

| The scale | The electronics inside |
|---|---|
| <img src="docs/images/scale-photo.webp" alt="The finished scale: white base, red plate and a webcam on an arm above it, next to a laptop showing the camera view" /> | <img src="docs/images/scale-electronics.webp" alt="Inside the open base: an ESP32 board and an HX711 load cell amplifier on a small circuit board" /><br><br><img src="docs/images/scale-model.webp" alt="Computer render of the scale's 3D design" /> |

The base and arm are 3D printed. The plate sits on a load cell, an HX711 board reads the weight, and an ESP32 sends it to the computer. The webcam looks down at the food from the arm. The last picture is a render of the [Fusion design file](hardware/enclosure/SmartNutri.f3d).

## How it works

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#fde8ea','primaryTextColor':'#1b1f24','primaryBorderColor':'#a3142b','lineColor':'#a3142b','edgeLabelBackground':'#ffffff'}}}%%
flowchart LR
  S[ESP32 + load cell] -->|signed weight readings over Wi-Fi| API[FastAPI on a laptop]
  C[USB camera] --> API
  M[YOLO26s food detector] --> API
  P[Flutter app] <-->|REST + WebSocket| API
  API --> D[(SQLite)]
```

1. **Tare.** The empty plate is set to zero.
2. **Weigh.** Adding food changes the load. The API waits for the reading to settle and records the difference.
3. **Suggest.** The detector proposes one of 14 foods.
4. **Confirm.** You accept or correct the food. Nothing is saved without review.
5. **Log.** The meal goes to your diary with its source record and nutrients.

| Part | Technology |
|---|---|
| Phone app | Flutter |
| Local service | Python, FastAPI, SQLite |
| Vision | YOLO26s, OpenCV |
| Scale | ESP32-WROOM-32, HX711, C++ |

**Details worth a look:** scale readings are signed with HMAC so a reading can't be forged on the network, login attempts are limited, tokens live in the Android Keystore, and release builds refuse plain HTTP.

## Status

| Part | State |
|---|---|
| App, API and meal logic | Working, covered by automated tests |
| App on a real Android phone | Installed and opened; an earlier build logged a sample meal |
| Food detector | Trained; needs user confirmation because it misses many foods |
| Scale firmware | Written, with its logic tested on a computer |
| Everything working together on real hardware | **Not verified yet** |

**Detector results** on 484 held-out images, 125 of them with supported foods: 80.0% precision and 38.5% recall. When it names a food it is usually right, but it misses more than half.

## Run it with sample data

This starts the API without a scale or camera. You need Python 3.12 and Flutter 3.47.

```bash
git clone https://github.com/MahmoudNagiubX/Smart-Nutrition-Scale.git
cd Smart-Nutrition-Scale
python -m venv venv
source venv/bin/activate            # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.api.fixture_runner
```

In a second terminal, with an Android phone connected by USB:

```bash
adb reverse tcp:8765 tcp:8765
cd mobile/smartnutri_app
flutter run --dart-define=SMARTNUTRI_ALLOW_LOOPBACK_TEST=true --dart-define=SMARTNUTRI_API_URL=http://127.0.0.1:8765
```

For the full setup with the scale and camera, follow the [local demo runbook](docs/local-demo-runbook.md), the [wiring guide](docs/hardware/wiring.md) and the [firmware guide](firmware/esp32-scale/README.md).

### Run the tests

```bash
python -m pytest -q tests --ignore tests/training
cd mobile/smartnutri_app && flutter test
```

The training tests also need PyTorch and Ultralytics. CI runs all of them.

## Limitations

- **The trained detector isn't in this repository.** Its licence and distribution terms are still under review.
- **It can't see preparation.** Each food uses one default, so fried and boiled potato look the same to it.
- **Nutrition values are estimates** from USDA reference records, not a measurement of your food.
- **It isn't medical or dietary advice.**
- **There is no app download yet.** The app needs the local service, and release builds don't have their own signing key.

## Author

[Mahmoud Nagiub](https://github.com/MahmoudNagiubX), Software Engineering student at the Egyptian Chinese University.
