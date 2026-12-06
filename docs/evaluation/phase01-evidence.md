# Phase 01 evidence register

Updated: 2026-12-06. This register separates the offline recovery and host checks from unverified physical work. The R1 recovery report records command evidence, cache accounting, commits, and file disposition.

## Package results

| Package | Result | Evidence and limit |
|---|---|---|
| A — offline environment recovery | **PASS WITH LIMITATIONS** | Consolidated `venv` verified; `pip check` exit 0, CUDA/Torchvision/OpenCV/SQLite smokes passed. No install, upgrade, repair, or download occurred during consolidation. |
| B — identity and acquisition contract | **PASS WITH LIMITATIONS** | Typed host validators and deterministic fixtures are present. The existing test suite passed 19 tests in `venv` after consolidation. No hardware was identified; no device transport was tested. |
| C — scale logic and firmware source | **PASS WITH LIMITATIONS** | Existing signed HX711/filter/calibration/tare logic was preserved and arranged in the Arduino sketch. Host C++ test source was retained. Neither Arduino IDE compilation nor host C++ test compilation passed in this environment; no firmware was uploaded. |
| D — camera capture readiness | **PASS WITH LIMITATIONS** | Host frame/JPEG contract is tested by fixtures. No camera firmware source existed in the workspace, so none was fabricated. No board profile, camera, or capture sample was verified. |
| E — dataset readiness | **NOT STARTED** | Source/rights readiness notes only. No dataset/model payload was downloaded; no processing or training. |

## Environment evidence

Active interpreter: `venv\Scripts\python.exe`, Python 3.12.10 x64; after the owner-requested move, `sys.prefix` resolves to this workspace's `venv`. Observed versions: torch 2.11.0+cu128, torchvision 0.26.0+cu128, NumPy 2.5.4, OpenCV 5.1.0.95, Pillow 13.0.0, and pytest 9.2.0. CUDA was available on the RTX 4050 Laptop GPU; the environment verifier returned 6/6 checks passed, including CUDA sum 14, CPU/CUDA NMS, AMP forward/backward, OpenCV BGR/RGB and JPEG roundtrip, SQLite, and `pip check`. The host suite passed 19 tests after consolidation.

The `pip.exe` and `pytest.exe` console wrappers retain the previous path and return exit 1 after the move. Module invocation is verified and documented. No package repair was performed.

The original `.venv` was separately checked and passed core runtime probes, but its `pip.exe` launcher returned exit 1. Package comparison showed 78 installed distributions, 60 absent from `.venv-v2`. The owner explicitly requested removal of that old environment; no packages were copied from it. The owner later requested consolidation of `.venv-v2` and `.venv-tools`; the latter contained only the same pip version, so `.venv-v2` was moved to `venv` and the redundant tools environment removed. The unique removed distribution list and exact environment sizes are in the R1 report.

The `.venv-tools` environment contained pip only and was removed after consolidation. The PlatformIO wheel and associated cache remain retained, but PlatformIO was not installed. No ESP32 platform/core, board package, driver, or flashing infrastructure was installed.

## Physical evidence

| Measurement | Conditions and denominator | Result |
|---|---|---|
| Camera resolution, JPEG corruption, freshness, latency, focus, and plate coverage | No physical camera present/identified; no capture samples. | **NOT RUN / BLOCKED** |
| Scale zero drift, repeatability, calibration, signed mass, minimum increment, settling, and reconnect | No physical scale/load-cell/HX711 observed; no reference masses. | **NOT RUN / BLOCKED** |
| GPIO voltage and carrier supply topology | No carrier or module labels inspected. | **NOT RUN / BLOCKED** |
| Arduino IDE compile/upload | Owner-operated manual workflow; exact board revision and settings unknown. | **PENDING OWNER** |

No COM port was selected. No camera or scale was powered, flashed, calibrated, tare-operated, or mechanically modified. No model training, backend, mobile implementation, or end-to-end acceptance was run.

## Bandwidth and scope

The owner reported approximately 17 GB consumed; available local records do not attribute that full amount to specific transfers. The recovery preserved package caches, wheels, and interrupted transfer files. The `.venv-v2` directory was moved to `venv`, and `.venv-tools` was removed after its only package was confirmed redundant. The report distinguishes complete wheel sizes, the partial OpenCV pip artifact, its resumed direct transfer, duplicated cache entries, and uncaptured retry traffic. No network transfer occurred during this recovery.

The active root [AGENTS.md](../../AGENTS.md) now records the owner's download threshold, stricter no-download restriction, offline reuse policy, and Arduino IDE responsibility. `MASTER_PLAN.md` remains byte-for-byte unchanged at SHA-256 `DCB960C7E2F7B64E0A57973DA0FFCF2DC059631411F9339EB6F5DEFBBE0A2703`.
