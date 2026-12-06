# Initial environment audit

Audit date: 2026-12-06 (local time, Africa/Cairo). This is an observation snapshot for the Smart Scale workspace. It is not a dependency lockfile or evidence of product performance.

## Checkpoint summary

| Checkpoint | Result | Evidence |
|---|---|---|
| Interpreter | PASS WITH LIMITATIONS | Python 3.12.10 x64 and pip 26.3 run from the workspace .venv. The base interpreter exists and sys.prefix resolves to this workspace. pyvenv.cfg records creation under an earlier SmartNutri workspace, so environment provenance and any copied console-script launchers remain uncertain. No repair was attempted. |
| Installed package consistency | PASS | 78 installed distributions; pip check returned “No broken requirements found.” No packages were changed. |
| GPU runtime | PASS | PyTorch 2.11.0+cu128 detected the RTX 4050 Laptop GPU; a tiny CUDA arithmetic check synchronized and returned 14.0. |
| Other development tools | PASS WITH LIMITATIONS | Flutter and Android components are installed by metadata/inventory; Flutter doctor and builds were not run. PlatformIO Core and Arduino CLI were not found on PATH. |

The workspace root initially contained only MASTER_PLAN.md and .venv/. No source application, hardware, research PDF, design archive, dataset, checkpoint, or local diagnostics were present in the initial top-level inventory. No files in the earlier repository were inspected, copied, or changed.

## Python environment

- Python: CPython 3.12.10, 64-bit AMD64; pip 26.3.
- The exact interpreter .venv/Scripts/python.exe exists and runs. sys.prefix resolves to this workspace's .venv, sys.base_prefix exists, and include-system-site-packages is false.
- The PowerShell process did not have VIRTUAL_ENV set; all probes invoked the exact workspace interpreter.
- pyvenv.cfg reports a creation command whose target was an earlier SmartNutri workspace. This indicates environment provenance outside the greenfield folder. Current interpreter imports and pip operations succeed, but the complete environment was not rebuilt or certified portable.
- Host snapshot: Windows 11 Home Single Language, 64-bit, build 26300; PowerShell 5.1; Intel Core i7-12700H, 14 cores / 20 logical processors; 15.64 GiB visible RAM. Free RAM was 1.66 GiB at the snapshot. C: had 30.67 GiB free of 449.29 GiB.

## Python package evidence

| Package | Observed version/status | Import or smoke result | Planned phase |
|---|---|---|---|
| NumPy | 2.5.4 | Import passed | 02–04 |
| PyTorch | 2.11.0+cu128 | Import and CUDA smoke passed | 04 |
| Torchvision | 0.26.0+cu128 | Import and CPU NMS passed | 04 |
| opencv-python | 5.1.0.95 | Import and synthetic BGR-to-RGB conversion passed | 03–04 |
| Pillow | 13.0.0 | Metadata present; import not run | 02–04 |
| PyYAML | 6.0.4 | Metadata present; import not run | 02–04 |
| Albumentations | Not installed | Not run | 02–04 |
| Ultralytics | Not installed | Not imported | 04 |
| pandas / scikit-learn / SciPy | 3.1.1 / 1.9.1 / 1.18.1 | Metadata only | 02–04 |
| FastAPI / Uvicorn / Starlette | Not installed | Not run | 06 |
| Pydantic / requests | 2.14.4 / 2.34.2 | Metadata only | 06 |
| httpx | Not installed | Import module absent | 06 testing/client use |
| httpx2 / httpcore2 | 2.16.2 / 2.16.2 | Only httpx2/httpcore2 modules resolve; they are not the standard httpx/httpcore modules | 06 testing/client use |
| pytest | Not installed | Not run | 03–08 |
| SQLite | Python standard library | In-memory create/insert/select passed | 06 |

Only the opencv-python distribution was present among the common OpenCV wheel variants. The observed distribution list was kept separate from future curated dependencies. The full sanitized inventory, containing names and versions for all 78 distributions, is in the external Phase 00 report.

## GPU and runtime smoke checks

- NVIDIA GeForce RTX 4050 Laptop GPU; 6141 MiB reported total memory; driver 616.56. nvidia-smi reported CUDA UMD Version 13.4. PyTorch reports its bundled CUDA build runtime as 12.8. These are distinct values.
- PyTorch found one CUDA device and reported 6140 MiB total device memory through torch.cuda properties. A 3-element float tensor was squared and summed on CUDA, the device synchronized, and the expected result 14.0 was observed.
- torchvision import succeeded; a two-box CPU NMS example retained index 0 as expected.
- OpenCV imported and converted a synthetic BGR pixel [1, 2, 3] to RGB [3, 2, 1].
- SQLite completed a minimal in-memory operation.
- nvcc was not found. A local CUDA toolkit was not required for the tested PyTorch wheel, and its absence is not a CUDA runtime failure.
- No AMP operation, model load, YOLO initialization, training, benchmark, dataset download, or firmware operation was run.

## Other tool availability

| Tool | Observed state | Qualification |
|---|---|---|
| Git | 2.55.0.windows.3 | Installed. Global name and email are configured; values are omitted. No global commit signing or signing key was configured. |
| Flutter | Cached stable version 3.47.2 | Version read from local cached SDK metadata; flutter --version, flutter doctor, and builds were not run. |
| Dart | 3.13.2 stable | dart --version returned exit 0. |
| Android Studio | Present | Bundled OpenJDK 25.0.3 detected. |
| Android SDK | Present | Platforms 34, 35, 36, and 37.0; Build Tools 36.0.0; command-line tools revision 23.0; platform-tools adb 37.0.1; CMake 3.22.1; NDK 28.2.13676358; emulator executable and SDK license directory present. Android licenses were not reviewed or accepted in this batch. |
| Embedded toolchain | Not found on PATH in the initial audit | No tool was installed. The owner-selected workflow is manual Arduino IDE; Codex does not install embedded tools. |
| System Java / Gradle | Not found on PATH | Android Studio's bundled Java was available; no Gradle build was attempted. |

The Flutter Android setup is not fully qualified. Required SDK components are discoverable, but Flutter's doctor/build checks, accepted-license state, emulator/device availability, and Android Gradle compatibility were not tested.

## Phase-aware dependency readiness

| Phase | Present and observed | Missing or unverified | Readiness and next resolution |
|---|---|---|---|
| 01 Hardware bring-up | Git and Android toolchain present; existing Python/CUDA baseline now revalidated under R1. | Exact board revision and physical measurements; owner Arduino IDE compile and operation. | Use the manually operated Arduino IDE workflow after identifying the board. Do not install embedded tools automatically. |
| 02 Dataset engineering | Python 3.12; pandas and Hugging Face datasets metadata present. | Dataset files, licenses, provenance, label audit, and split manifests. | Do not treat installed libraries as dataset evidence. Perform access and license audit before processing. |
| 03 Image processing | NumPy and OpenCV import/synthetic conversion pass; Pillow metadata present. | Full pipeline, frame inputs, deterministic project tests, matched detector benchmark. | Environment basics are available; qualify real image operations against the actual camera later. |
| 04 Model fine-tuning | Matched PyTorch 2.11 / Torchvision 0.26 CUDA 12.8 build pair; GPU smoke passed. | Ultralytics, Albumentations, datasets/checkpoints, VRAM training configuration, and model/license review. | Do not install or train in Phase 00. Recheck the curated stack and GPU at Phase 04 entry. |
| 05 Temporal fusion | CUDA and SQLite probes passed. | Scale/camera events, firmware, backend state, calibrated physical readings, and project tests. | Not ready for implementation; depends on hardware and prior vision gates. |
| 06 Backend | Pydantic and requests metadata; SQLite in-memory operation passed. | FastAPI, Uvicorn, Starlette, standard httpx, auth/database stack, API contract, and application code. | Curate a compatible backend dependency set at Phase 06; do not treat httpx2 as httpx. |
| 07 Mobile | Flutter/Dart and Android Studio/SDK components are present. | Flutter doctor/build result, license confirmation, device/emulator validation, project source, design archive and asset review. | Tool presence is preliminary. Validate through the approved mobile phase without accepting licenses automatically. |
| 08 Integration and QA | No additional readiness established. | Physical prototype, integrated components, real-device acceptance data. | Not started. |
| 09 Academic delivery | Git available. | Instructor rubric/paper, measured outcomes, licensed assets, reproducibility and genuine submission evidence. | Not started. |

## Official references consulted

Accessed 2026-12-06. These references support dependency planning; they do not establish project implementation or hardware performance.

- PyTorch local installation selector: https://pytorch.org/get-started/locally/ . It provides the current OS/package/CUDA selection path; use it again when dependencies are curated for training.
- PyTorch previous-version installation matrix: https://pytorch.org/get-started/previous-versions/ . It lists the PyTorch 2.11.0 / Torchvision 0.26.0 pair and CUDA 12.8 wheels for Windows/Linux, matching the installed package family.
- Torchvision 0.26 documentation: https://docs.pytorch.org/vision/0.26/ . The local import and CPU NMS smoke passed.
- Ultralytics YOLO26 model documentation: https://docs.ultralytics.com/models/yolo26/ . The quickstart states Python >=3.8 and PyTorch >=1.8 generally; that is not a version-specific validation of the uninstalled project stack.
- Ultralytics installation guidance: https://docs.ultralytics.com/quickstart . Curate exact versions and review applicable licensing when Phase 04 is authorized.
- OpenCV Python wheels: https://github.com/opencv/opencv-python . The project guidance says to use one wheel variant; only opencv-python was installed.
- Espressif camera driver: https://github.com/espressif/esp32-camera . Its table lists GC2145 up to 1600x1200 with RGB565; actual board configuration and stable capture remain unverified.
- Flutter Android setup: https://docs.flutter.dev/platform-integration/android/setup . Current guidance specifies Android API 36 and Android Build Tools, command-line tools, emulator, platform-tools, CMake, and NDK; these components were found locally, while doctor/build/license validation remains pending.

## Command and scope notes

Read-only commands included exact-path Python interpreter and pip probes, pip list/check, nvidia-smi queries, package imports and synthetic/in-memory smoke operations, Git/tool version or availability checks, and local Android SDK metadata inspection. The first inline Python probe had a PowerShell native-argument quoting error (exit 1); it was repeated through stdin and passed. All later recorded smoke commands exited 0. No dependency installation, environment repair, file deletion, model training, dataset download, hardware access, firmware flashing, GitHub configuration, or publication occurred.

## Phase 01-R1 revalidation of the original `.venv`

On 2026-12-06, the original `.venv\Scripts\python.exe` was rechecked before the environment decision. It ran Python 3.12.10 x64, resolved `sys.prefix` to this workspace, and passed `python -B -m pip check` with exit 0 (`No broken requirements found.`). `python -m pip --version` also succeeded. The separate `.venv\Scripts\pip.exe` launcher returned exit 1 without output; no repair was attempted because the interpreter module path worked. It passed the core CUDA, Torchvision CPU NMS, OpenCV, and SQLite probes.

The owner later requested removal of that original environment. Before removal, its 78 installed distributions were compared with `.venv-v2`; 60 were unique to `.venv`. The replacement `.venv-v2` passed all 6 environment checks and the 19-test suite. The owner then requested consolidation: `.venv-v2` was moved to `venv`, and `.venv-tools` was removed after confirming it contained only the same pip version. `venv` passed the verifier and test suite again after the move. The R1 report records the unique old distribution list and environment sizes. No package was installed or copied and no download occurred during recovery. See [Phase 01 environment status](phase01-environment.md) and [Phase 01 evidence](../evaluation/phase01-evidence.md).
