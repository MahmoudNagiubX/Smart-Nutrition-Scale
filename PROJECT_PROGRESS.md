# SmartNutri V2.1 project progress

Updated: 2026-12-11

## Current status

**PASS WITH LIMITATIONS** for the local dataset audit/QA, verified YOLO26s checkpoint/runtime, authenticated loopback API, and connected Flutter REST/WebSocket client. The owner confirmed FoodSeg103 project use, but its source access registration is unverified and its semantic annotations are incomplete for detection. Fine-tuning remains blocked. The owner reports the camera is working, and explicit camera captures now succeed, but neither tested DirectShow mode met the requested 30 FPS/MJPG mode. Scale validation remains untested.

## Implemented and verified

| Workstream | Current result | Remaining gate |
|---|---|---|
| FoodSeg103 | Audited 7,118 Parquet samples in place. Local QA verified 1,211,599,145 image bytes and 44,002,198 mask bytes, class IDs, dimensions, payload hashes, and all 40,508 component boxes against mask geometry. Reviewed 70 stratified examples across 12 high-support classes. | Owner approved project use; Recipe1M access/registration evidence is not independently verified. All source rows remain partial; visual examples show incomplete detection supervision. No YOLO labels were promoted. |
| MyFoodRepo v2.1 | Signed-in AIcrowd listing confirms 54,392 training images and 946 validation images across 323 categories. Listed archive sizes are rounded: 3.1 GB and 57 MB. One browser request for each returned HTTP 500; no archive was delivered or found locally, and exact payload/wire bytes are unknown. No retries. | Await the two approved archives at `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\MyFoodRepo-v2.1\archives\` for offline audit. Exact archive sizes, source-image rights, and reviewed taxonomy remain gates. |
| YOLO26s | Pinned revision `4558807` is local at 20,422,725 bytes with the expected SHA-256. Ultralytics 8.4.230 loaded the checkpoint and ran one local 512×485 validation image on CPU and CUDA with network sockets blocked. Both passes returned 12 COCO class-51 (`carrot`) boxes; this is diagnostic only, not food accuracy. | No fine-tuning: no qualified, complete detection labels or final taxonomy exist. |
| AUSDOM AW615 | Owner reports the camera is working. Current PnP state shows external `Full HD webcam` (`VID_1BCF&PID_2284`) as the sole active camera at DirectShow index 0; built-in `USB2.0 HD UVC WebCam` (`VID_13D3&PID_56A2`, ACPI `WCAM`) is disabled. The USB identity does not verify the AW615 model. Explicit DirectShow capture succeeded at 1920×1080 and 1280×720. | Both modes delivered YUY2 rather than requested MJPG and host-measured only 4.81 FPS at 1080p and 10.08 FPS at 720p, despite the driver reporting 30 FPS. Explicit MSMF 720p failed to become ready. Captured view shows red housing and no food plate; food recognition and FOV remain NOT RUN. |
| Training runtime | `venv` retains PyTorch 2.11.0+cu128, torchvision 0.26.0+cu128, NumPy 2.5.4 and OpenCV 5.1.0. PyArrow 26.0.1 supports the local Parquet audit. The offline Ultralytics closure (24 wheels; 68,301,250 compressed / 218,051,208 expanded) and approved FastAPI API batch are installed without replacing Torch/CUDA. | Preserve `venv`, wheels and caches. No dependency changes were made; no download occurred in this continuation. |
| Flutter | Four-tab connected app calls the authenticated API through typed REST and WebSocket models; fixture preview remains isolated. Android token storage uses Android Keystore AES-GCM. Release manifest disables cleartext; debug loopback is separate. | Dart analysis and 7 widget/client tests pass. Android Gradle build and device execution were not run. |
| Backend | FastAPI v1 exposes auth, goals, devices, catalog, sessions, event review, meal save/history/edit/delete, daily totals, and authenticated revisioned WebSocket updates. Fixture mode requires a separate named database. Production tare and observation writes return `503 source_unavailable` until trusted capture adapters exist. | Loopback Uvicorn and OpenAPI are verified. External TLS/LAN, camera/scale acquisition, and production nutrition catalog are not configured. |

The FoodSeg candidate export is 1,267,311,640 bytes and ignored by Git. Its taxonomy has 103 one-to-one candidate mappings with status `pending_cross_dataset_review`. All source annotations remain partial/unreviewed. The ignored local QA packet at `.cache/foodseg103-candidate-qa-20261210` contains six contact sheets and 70 visually reviewed packet entries; those entries remain excluded from detector training. No YOLO `data.yaml` or labels directory was created.

## Verification

- Python suite: **125 passed**, 1 Starlette/httpx deprecation warning, in 52.16 s.
- Current offline Python regression: **135 passed**, 1 Starlette/httpx deprecation warning, in 56.90 s. No dependency changes or installs were made.
- `scripts/verify-environment.py`: **6/6 passed**, including CUDA, torchvision NMS, and AMP backward on the RTX 4050.
- `python -m pip check`: **No broken requirements found**.
- Flutter tests: **7 passed**; `flutter analyze --no-pub`: **No issues found**.
- Flutter analysis and tests ran with `--no-pub` against the existing local package configuration; no package restore or network access was used in this continuation.
- YOLO26s inference smoke: one 512×485 JPEG, SHA-256 `2d76f994463438d73d3371e6f6cb6c0518d3fa03905c39712d9fcea19decaae1`; CPU median 563.94 ms (3 runs), CUDA median 109.72 ms (3 runs), CUDA peak allocation 113,830,912 bytes. Checkpoint SHA verified before load; process-level network connections were blocked and Ultralytics sync was disabled.
- AW615 explicit-index diagnostics (`device_index=0`, DirectShow, 60 measured frames each): requested 1920×1080@30 MJPG returned 1920×1080 YUY2; driver-reported 30 FPS, host-measured 4.81 FPS, mean/p95 read 208/219 ms, warm-up 1,687 ms, open plus warm-up 4,734 ms, zero stale drops. Requested 1280×720@30 MJPG returned 1280×720 YUY2; driver-reported 30 FPS, host-measured 10.08 FPS, mean/p95 read 100/125 ms, warm-up 906 ms, open plus warm-up 3,562 ms, zero stale drops. Both `mode_match` checks were false. Explicit MSMF 1280×720 did not become ready before timeout. Reports and captures are preserved under ignored `outputs/aw615-diagnostic-20261211` and `outputs/aw615-diagnostic-720p-20261211`.
- No fine-tuning, food recognition, Android build/device run, scale access, firmware build, or scale operation was performed. FoodSeg103 project use is owner-approved, but source access registration and complete detection labels remain unverified. The visual QA did not promote any labels. This continuation's two approved AIcrowd archive requests returned HTTP 500; exact wire bytes are unknown and neither archive was delivered. No packages, datasets, or models were downloaded.

## Bandwidth and package evidence

- The authorized YOLO26s transfer was 20,422,725 bytes with zero retries.
- The earlier PyArrow wheel was 29,078,866 bytes and installed offline without dependencies.
- An accidental Ultralytics resolver fetched 23 unique wheel bodies totaling 68,263,735 bytes plus 24 metadata files totaling 491,999 bytes. The command was canceled with exit 1; nothing was installed. All files and their original temp copies remain preserved. Exact wire bytes are unavailable.
- The verified 24-wheel Ultralytics closure was later installed offline. The eleven-wheel FastAPI runtime batch (3,533,265 bytes; see the download ledger for per-wheel sizes) is also installed. Some wheels/metadata were cache hits or reused after an earlier failed attempt; exact network wire bytes and whether all repeated local bodies crossed the network again are unrecoverable.
- No repeated package/version occurs within those 23 wheels. Existing duplicate local wheel copies and the historical OpenCV partial/resume sequence are not proof of repeated full downloads; details are in [download ledger](docs/datasets/download-ledger.md).
- `venv`, `.cache`, pip cache, Pub cache, all downloaded wheels, temporary package files, datasets, and model files remain preserved. The owner-reported 17 GB total cannot be reconciled exactly.

## Next gates

1. Place the approved MyFoodRepo training and validation archives in `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\MyFoodRepo-v2.1\archives\` or report when they are available. Each browser request returned HTTP 500; no retry was made. Then audit rights, source annotations, taxonomy, split integrity, and image hashes offline.
2. Resolve FoodSeg's incomplete class/instance supervision or use a rights-qualified dataset with adequate boxes, a reviewed taxonomy, and disjoint validation/test splits. Current candidates remain excluded from training.
3. Reposition the camera over a food plate and visually confirm that the saved frame is from the AW615. Resolve the DirectShow format/FPS mismatch (YUY2 at 4.81 FPS for 1080p and 10.08 FPS for 720p) before treating capture as qualified; the explicit MSMF 720p run did not become ready. Then measure plate coverage and run food-recognition checks.
4. After Gate A and all model/runtime gates pass, run the sprint-authorized CUDA smoke and early-stopped baseline. No fine-tuning has run yet.
5. Android and physical scale checks remain separate gates; preserve existing design and validate cached tools before any requested download.
