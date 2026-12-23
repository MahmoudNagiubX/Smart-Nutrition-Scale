<a id="top"></a>

<p align="center">
  <img src="docs/images/banner.webp" alt="Smart Nutrition Scale: weigh each food, confirm what it is, and see its nutrition" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/MahmoudNagiubX/Smart-Nutrition-Scale/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/MahmoudNagiubX/Smart-Nutrition-Scale/ci.yml?branch=main&style=flat-square&label=tests&logo=githubactions&logoColor=white" alt="Test status" /></a>
  <img src="https://img.shields.io/badge/status-working%20prototype-A3142B?style=flat-square" alt="status: working prototype" />
  <img src="https://img.shields.io/badge/platform-Android-A3142B?style=flat-square&logo=android&logoColor=white" alt="platform: Android" />
</p>

<p align="center">
  <a href="#overview"><b>Overview</b></a> &nbsp;•&nbsp; <a href="#features"><b>Features</b></a> &nbsp;•&nbsp; <a href="#screenshots"><b>Screenshots</b></a> &nbsp;•&nbsp; <a href="#how-it-works"><b>How it works</b></a> &nbsp;•&nbsp; <a href="#getting-started"><b>Getting started</b></a> &nbsp;•&nbsp; <a href="#limitations"><b>Limitations</b></a>
</p>

## Overview

Food apps guess portion sizes. Smart Nutrition Scale measures them.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/animated/weigh-dark.svg" />
    <img src="docs/animated/weigh-light.svg" alt="An apple lands on the scale, which settles at 152 grams. The app asks if it is an apple, then fills in the nutrition." width="100%" />
  </picture>
</p>

You place one food at a time on the scale. The camera suggests what it is, you confirm, and the app logs the measured weight with nutrition values from USDA records.

<table>
  <tr>
    <td align="center" width="32%">
      <img src="docs/images/scale-photo.webp" alt="White base, red plate and a webcam on an arm above it, next to a laptop showing the camera view" width="100%" /><br />
      <sub><b>The finished scale</b></sub>
    </td>
    <td align="center" width="68%">
      <img src="docs/images/scale-electronics.webp" alt="Inside the open base: an ESP32 board and an HX711 load cell amplifier on a small circuit board" width="100%" /><br />
      <sub><b>ESP32 and HX711 boards inside the base</b></sub>
    </td>
  </tr>
</table>

## Features

| Feature | What it does |
| :--- | :--- |
| **Measured portions** | Waits for the scale to settle, then records the weight of the food you just added |
| **Food suggestions** | Recognises 14 foods from the camera, and you accept or correct each one |
| **Meal diary** | Saves every meal with its weight, nutrients and source record |
| **Goals** | Shows energy, protein, carbs and fat against your daily target |
| **Signed readings** | Signs each scale reading, so one can't be forged on the network |
| **Private by default** | Runs on your own laptop, and keeps sign-in tokens in the Android Keystore |

## Screenshots

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/images/today.webp" alt="Today screen showing 840.5 kcal eaten, 42 percent of the daily goal" width="100%" /><br />
      <sub><b>Today</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/images/scan.webp" alt="Scan screen with a 152 gram apple on the plate" width="100%" /><br />
      <sub><b>Scan</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/images/week.webp" alt="Weekly chart of daily energy against a 2000 kcal target" width="100%" /><br />
      <sub><b>Week</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="docs/images/welcome.webp" alt="Welcome screen" width="100%" /><br />
      <sub><b>Welcome</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/images/diary.webp" alt="Diary listing saved meals by weight and food" width="100%" /><br />
      <sub><b>Diary</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/images/meal.webp" alt="Saved meal with 300 grams of bread and carrot and its nutrients" width="100%" /><br />
      <sub><b>Saved meal</b></sub>
    </td>
  </tr>
</table>

> [!NOTE]
> These show the real app and API with made-up meals and simulated scale readings. No hardware was connected, which is why the scan screen says "Fixture mode".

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

The base and arm are 3D printed from [this Fusion design](hardware/enclosure/SmartNutri.f3d).

## Built with

<p align="center">
  <img src="https://img.shields.io/badge/Flutter-A3142B?style=for-the-badge&logo=flutter&logoColor=white" alt="Flutter" />
  <img src="https://img.shields.io/badge/Python-A3142B?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-A3142B?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/SQLite-A3142B?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/YOLO26s-A3142B?style=for-the-badge" alt="YOLO26s" />
  <img src="https://img.shields.io/badge/OpenCV-A3142B?style=for-the-badge&logo=opencv&logoColor=white" alt="OpenCV" />
  <img src="https://img.shields.io/badge/ESP32-A3142B?style=for-the-badge&logo=espressif&logoColor=white" alt="ESP32" />
  <img src="https://img.shields.io/badge/C%2B%2B-A3142B?style=for-the-badge&logo=cplusplus&logoColor=white" alt="C++" />
</p>

## Detector results

Measured on 484 held-out images, 125 of them with supported foods.

| Measure | Result | Meaning |
| :--- | ---: | :--- |
| Precision | **80.0%** | When it names a food, it is usually right |
| Recall | **38.5%** | It misses more than half of the foods, so you confirm each one |

## Getting started

This starts the API with sample data, without a scale or camera.

### Requirements

| Tool | Version |
| :--- | :--- |
| Python | 3.12 |
| Flutter | 3.47 |
| Android phone | Connected by USB |

### Installation

**1. Start the API**

```bash
git clone https://github.com/MahmoudNagiubX/Smart-Nutrition-Scale.git
cd Smart-Nutrition-Scale
python -m venv venv
source venv/bin/activate            # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.api.fixture_runner
```

**2. Start the app, in a second terminal**

```bash
adb reverse tcp:8765 tcp:8765
cd mobile/smartnutri_app
flutter run --dart-define=SMARTNUTRI_ALLOW_LOOPBACK_TEST=true --dart-define=SMARTNUTRI_API_URL=http://127.0.0.1:8765
```

You can also install the [demo APK](https://github.com/MahmoudNagiubX/Smart-Nutrition-Scale/releases) instead of building the app. Its release page explains how to connect it.

<details>
<summary><b>Use the real scale and camera</b></summary>
<br />

| Guide | Covers |
| :--- | :--- |
| [Local demo runbook](docs/local-demo-runbook.md) | The full setup, step by step |
| [Wiring guide](docs/hardware/wiring.md) | Connecting the load cell, HX711 and ESP32 |
| [Firmware guide](firmware/esp32-scale/README.md) | Flashing the ESP32 |

</details>

<details>
<summary><b>Run the tests</b></summary>
<br />

```bash
python -m pytest -q tests --ignore tests/training
cd mobile/smartnutri_app && flutter test
```

The training tests also need PyTorch and Ultralytics. CI runs all of them.

</details>

## Status

| Part | State |
|---|---|
| App, API and meal logic | Working, covered by automated tests |
| App on a real Android phone | Installed and opened; an earlier build logged a sample meal |
| Food detector | Trained; needs user confirmation because it misses many foods |
| Scale firmware | Written, with its logic tested on a computer |
| Everything working together on real hardware | **Not verified yet** |

## Limitations

- **The trained detector isn't in this repository.** Its licence and distribution terms are still under review.
- **It can't see preparation.** Each food uses one default, so fried and boiled potato look the same to it.
- **Nutrition values are estimates** from USDA reference records, not a measurement of your food.
- **It isn't medical or dietary advice.**
- **The app download is a demo.** It needs the server on your own laptop and is signed with a temporary key.

---

<p align="center">
  Built by <a href="https://github.com/MahmoudNagiubX"><b>Mahmoud Nagiub</b></a>, Software Engineering student at the Egyptian Chinese University
  <br />
  <a href="https://github.com/MahmoudNagiubX">GitHub</a> &nbsp;•&nbsp; <a href="https://www.linkedin.com/in/mahmoudnagiubb/">LinkedIn</a> &nbsp;•&nbsp; <a href="#top">Back to top</a>
</p>
