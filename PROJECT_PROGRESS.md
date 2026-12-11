# SmartNutri V2.1 project progress

Updated: 2026-12-11

## Current status

**PASS WITH LIMITATIONS** for the local dataset audit/QA, verified YOLO26s checkpoint/runtime, authenticated loopback API, and connected Flutter REST/WebSocket client. Kaggle MyFoodRepo v2.1 version 24 has been audited, filtered to a reviewed 83-class taxonomy, and passed a full 29,924-row hash/split preflight. The 2-epoch CUDA pipeline smoke passed. The full offline baseline has started; no full-run epoch or food-accuracy result is available yet. The Kaggle listing's license field is Unknown; the official AIcrowd 2022 rules declare CC BY 4.0 for the source dataset. The owner reports the camera is working, and explicit captures succeed, but the tested DirectShow modes did not meet the requested 30 FPS/MJPG mode. Scale validation remains untested.

## Implemented and verified

| Workstream | Current result | Remaining gate |
|---|---|---|
| FoodSeg103 | Audited 7,118 Parquet samples in place. Local QA verified 1,211,599,145 image bytes and 44,002,198 mask bytes, class IDs, dimensions, payload hashes, and all 40,508 component boxes against mask geometry. Reviewed 70 stratified examples across 12 high-support classes. | Owner approved project use; Recipe1M access/registration evidence is not independently verified. All source rows remain partial; visual examples show incomplete detection supervision. No YOLO labels were promoted. |
| MyFoodRepo v2.1 | Pinned Kaggle version 24 archive retained (4,515,324,521 bytes; SHA-256 `9cba7d2e31d47b472cad08251b7dc2d4d0f290cb469b0411832d6d59d93061af`). Raw COCO counts match 54,392 train images / 100,256 annotations and 946 official-validation images / 1,708 annotations; both category maps match across 323 classes. The prepared splits contain 26,496 train, 2,944 selection-validation, and 484 held-out images, with 83 reviewed classes. | Kaggle metadata says license `Unknown`; original AIcrowd rules declare CC BY 4.0. Preserve attribution and do not redistribute the mirror archive or raw files. Selection-validation supports 83 classes; held-out supports 79/83. |
| YOLO26s | Pinned revision `4558807` is local at 20,422,725 bytes with the expected SHA-256. Ultralytics 8.4.230 ran the bounded CUDA smoke for two epochs and produced best/last checkpoints with finite losses. | The owner capped the active baseline at 40 epochs (patience 20). Its offline launch is being restarted before epoch 1 with the 40-epoch config; full-run metrics are pending. Smoke metrics are not food-accuracy evidence. |
| AUSDOM AW615 | Owner reports the camera is working. Current PnP state shows external `Full HD webcam` (`VID_1BCF&PID_2284`) as the sole active camera at DirectShow index 0; built-in `USB2.0 HD UVC WebCam` (`VID_13D3&PID_56A2`, ACPI `WCAM`) is disabled. The USB identity does not verify the AW615 model. Explicit DirectShow capture succeeded at 1920×1080 and 1280×720. | Both modes delivered YUY2 rather than requested MJPG and host-measured only 4.81 FPS at 1080p and 10.08 FPS at 720p, despite the driver reporting 30 FPS. Explicit MSMF 720p failed to become ready. Captured view shows red housing and no food plate; food recognition and FOV remain NOT RUN. |
| Training runtime | `venv` retains PyTorch 2.11.0+cu128, torchvision 0.26.0+cu128, NumPy 2.5.4 and OpenCV 5.1.0. Ultralytics 8.4.230 uses the existing CUDA stack. | Preserve `venv`, wheels and caches. No dependency changes were made. Training uses device 0, workers 0, no cache, and blocks socket network calls. |
| Flutter | Four-tab connected app calls the authenticated API through typed REST and WebSocket models; fixture preview remains isolated. Android token storage uses Android Keystore AES-GCM. Release manifest disables cleartext; debug loopback is separate. The supplied Crimson Editorial palette, radius/spacing tokens, plate mark, inset navigation, and saved-meal edit/delete UI are implemented; archive inspection was read-only. | Dart analysis and 13 widget/client tests pass. Android Gradle build and device execution were not run; screenshot-level comparison against the handoff remains unverified. |
| Backend | FastAPI v1 exposes auth, goals, devices, catalog, sessions, event review, meal save/history/edit/delete, daily totals, and authenticated revisioned WebSocket updates. Fixture mode requires a separate named database. Production tare and observation writes return `503 source_unavailable` until trusted capture adapters exist. | Loopback Uvicorn and OpenAPI are verified. External TLS/LAN, camera/scale acquisition, and production nutrition catalog are not configured. |

The FoodSeg candidate export is 1,267,311,640 bytes and ignored by Git. Its taxonomy has 103 one-to-one candidate mappings with status `pending_cross_dataset_review`. All source annotations remain partial/unreviewed. The ignored local QA packet at `.cache/foodseg103-candidate-qa-20261210` contains six contact sheets and 70 visually reviewed packet entries; those entries remain excluded from detector training. No YOLO `data.yaml` or labels directory was created.

## Verification

- Full offline Python suite: **152 passed**, 1 Starlette/httpx deprecation warning, in 132.87 s.
- `scripts/verify-environment.py`: **6/6 passed**, including CUDA, torchvision NMS, and AMP backward on the RTX 4050.
- `python -m pip check`: **No broken requirements found**.
- Flutter tests: **13 passed**; `flutter analyze --no-pub`: **No issues found** after the current design and saved-meal work.
- Flutter analysis and tests ran with `--no-pub` against the existing local package configuration; no package restore or network access was used in this continuation.
- YOLO26s inference smoke: one 512×485 JPEG, SHA-256 `2d76f994463438d73d3371e6f6cb6c0518d3fa03905c39712d9fcea19decaae1`; CPU median 563.94 ms (3 runs), CUDA median 109.72 ms (3 runs), CUDA peak allocation 113,830,912 bytes. Checkpoint SHA verified before load; process-level network connections were blocked and Ultralytics sync was disabled.
- AW615 explicit-index diagnostics (`device_index=0`, DirectShow, 60 measured frames each): requested 1920×1080@30 MJPG returned 1920×1080 YUY2; driver-reported 30 FPS, host-measured 4.81 FPS, mean/p95 read 208/219 ms, warm-up 1,687 ms, open plus warm-up 4,734 ms, zero stale drops. Requested 1280×720@30 MJPG returned 1280×720 YUY2; driver-reported 30 FPS, host-measured 10.08 FPS, mean/p95 read 100/125 ms, warm-up 906 ms, open plus warm-up 3,562 ms, zero stale drops. Both `mode_match` checks were false. Explicit MSMF 1280×720 did not become ready before timeout. Reports and captures are preserved under ignored `outputs/aw615-diagnostic-20261211` and `outputs/aw615-diagnostic-720p-20261211`.
- The 2-epoch smoke and the full baseline are actual training executions. No full-run metric, final held-out evaluation, Android build/device run, scale access, firmware build, or scale operation is complete yet. FoodSeg103 remains excluded from detection training. The MyFoodRepo archive's source counts and class maps match the published release, but no publisher checksum was available.

## Bandwidth and package evidence

- The authorized YOLO26s transfer was 20,422,725 bytes with zero retries.
- The one-time Kaggle v24 archive transfer was 4,515,324,521 body bytes with no retry; the exact network wire total is unavailable. One unexpected 773,236-byte Ultralytics Arial font fetch occurred during CUDA smoke setup despite offline flags; its cache is preserved. No additional transfer or dependency change occurred during this continuation.
- The earlier PyArrow wheel was 29,078,866 bytes and installed offline without dependencies.
- An accidental Ultralytics resolver fetched 23 unique wheel bodies totaling 68,263,735 bytes plus 24 metadata files totaling 491,999 bytes. The command was canceled with exit 1; nothing was installed. All files and their original temp copies remain preserved. Exact wire bytes are unavailable.
- The verified 24-wheel Ultralytics closure was later installed offline. The eleven-wheel FastAPI runtime batch (3,533,265 bytes; see the download ledger for per-wheel sizes) is also installed. Some wheels/metadata were cache hits or reused after an earlier failed attempt; exact network wire bytes and whether all repeated local bodies crossed the network again are unrecoverable.
- No repeated package/version occurs within those 23 wheels. Existing duplicate local wheel copies and the historical OpenCV partial/resume sequence are not proof of repeated full downloads; details are in [download ledger](docs/datasets/download-ledger.md).
- `venv`, `.cache`, pip cache, Pub cache, all downloaded wheels, temporary package files, datasets, and model files remain preserved. The owner-reported 17 GB total cannot be reconciled exactly.

## Next gates

1. Monitor the single active full baseline to early stop or the 100-epoch cap. If interrupted, resume the same run; do not duplicate it.
2. Evaluate the selected checkpoint on selection validation, lock decisions, and evaluate held-out official validation only once.
3. Integrate the trained class map/checkpoint through the existing detector adapter; keep nutrition unresolved until a verified food-to-nutrition mapping and measured scale data exist.
4. Reposition the camera over a food plate and visually confirm the saved frame, then resolve its YUY2/FPS mismatch before claiming camera qualification. Android and physical scale checks remain separate gates.
