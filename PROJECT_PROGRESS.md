# SmartNutri V2.1 project progress

Updated: 2026-12-09

## Current status

**PASS WITH LIMITATIONS** for the local dataset audit, verified YOLO26s checkpoint/runtime, authenticated loopback API, and connected Flutter REST/WebSocket client. Fine-tuning is blocked by unresolved image rights and unreviewed partial labels; physical camera/scale and Android-device validation remain untested.

## Implemented and verified

| Workstream | Current result | Remaining gate |
|---|---|---|
| FoodSeg103 | Audited 7,118 Parquet samples in place; exported 4,983 train and 2,135 validation image/mask pairs plus 40,508 component-box candidates. | Candidate boxes are partial and unreviewed; upstream image rights and final taxonomy are unresolved. Do not train on this export. |
| MyFoodRepo v2.1 | No local archive found. | AIcrowd listing is account-gated; archive size remains unknown. No transfer started. |
| YOLO26s | Pinned revision `4558807` is local at 20,422,725 bytes with the expected SHA-256. Ultralytics 8.4.230 loaded the checkpoint and ran one local 512×485 validation image on CPU and CUDA with network sockets blocked. Both passes returned 12 COCO class-51 (`carrot`) boxes; this is diagnostic only, not food accuracy. | No fine-tuning: candidate labels are partial/unreviewed and upstream image rights remain unresolved. |
| Training runtime | `venv` retains PyTorch 2.11.0+cu128, torchvision 0.26.0+cu128, NumPy 2.5.4 and OpenCV 5.1.0. PyArrow 26.0.1 supports the local Parquet audit. The offline Ultralytics closure (24 wheels; 68,301,250 compressed / 218,051,208 expanded) and approved FastAPI API batch are installed without replacing Torch/CUDA. | Preserve `venv`, wheels and caches. No further dependency changes or downloads without specific approval. |
| Flutter | Four-tab connected app calls the authenticated API through typed REST and WebSocket models; fixture preview remains isolated. Android token storage uses Android Keystore AES-GCM. Release manifest disables cleartext; debug loopback is separate. | Dart analysis and 7 widget/client tests pass. Android Gradle build and device execution were not run. |
| Backend | FastAPI v1 exposes auth, goals, devices, catalog, sessions, event review, meal save/history/edit/delete, daily totals, and authenticated revisioned WebSocket updates. Fixture mode requires a separate named database. Production tare and observation writes return `503 source_unavailable` until trusted capture adapters exist. | Loopback Uvicorn and OpenAPI are verified. External TLS/LAN, camera/scale acquisition, and production nutrition catalog are not configured. |

The FoodSeg candidate export is 1,267,311,640 bytes and ignored by Git. Its taxonomy has 103 one-to-one candidate mappings with status `pending_cross_dataset_review`. All candidate annotations are marked unreviewed and each record declares partial annotation completeness. It has no YOLO `data.yaml` or labels directory.

## Verification

- Python suite: **116 passed**, 1 Starlette/httpx deprecation warning, in 73.89 s on the final verification pass.
- `scripts/verify-environment.py`: **6/6 passed**, including CUDA, torchvision NMS, and AMP backward on the RTX 4050.
- `python -m pip check`: **No broken requirements found**.
- Flutter tests: **7 passed**; `flutter analyze --no-pub`: **No issues found**.
- Flutter analysis and tests ran with `--no-pub` against the existing local package configuration; no package restore or network access was used in this continuation.
- YOLO26s inference smoke: one 512×485 JPEG, SHA-256 `2d76f994463438d73d3371e6f6cb6c0518d3fa03905c39712d9fcea19decaae1`; CPU median 563.94 ms (3 runs), CUDA median 109.72 ms (3 runs), CUDA peak allocation 113,830,912 bytes. Checkpoint SHA verified before load; process-level network connections were blocked and Ultralytics sync was disabled.
- No fine-tuning, Android build/device run, camera/scale access, firmware build, or hardware operation was performed. FoodSeg103 rights and candidate-label quality do not meet the training gate.

## Bandwidth and package evidence

- The authorized YOLO26s transfer was 20,422,725 bytes with zero retries.
- The earlier PyArrow wheel was 29,078,866 bytes and installed offline without dependencies.
- An accidental Ultralytics resolver fetched 23 unique wheel bodies totaling 68,263,735 bytes plus 24 metadata files totaling 491,999 bytes. The command was canceled with exit 1; nothing was installed. All files and their original temp copies remain preserved. Exact wire bytes are unavailable.
- The verified 24-wheel Ultralytics closure was later installed offline. The eleven-wheel FastAPI runtime batch (3,533,265 bytes; see the download ledger for per-wheel sizes) is also installed. Some wheels/metadata were cache hits or reused after an earlier failed attempt; exact network wire bytes and whether all repeated local bodies crossed the network again are unrecoverable.
- No repeated package/version occurs within those 23 wheels. Existing duplicate local wheel copies and the historical OpenCV partial/resume sequence are not proof of repeated full downloads; details are in [download ledger](docs/datasets/download-ledger.md).
- `venv`, `.cache`, pip cache, Pub cache, all downloaded wheels, temporary package files, datasets, and model files remain preserved. The owner-reported 17 GB total cannot be reconciled exactly.

## Next gates

1. Obtain the MyFoodRepo v2.1 archive size and access through the owner's AIcrowd account. Unknown-size transfer needs specific approval; do not start it without the reported full size.
2. Complete upstream image-rights review, manually review FoodSeg box candidates, and approve a final cross-dataset taxonomy before producing training labels.
3. Keep the production camera/scale adapter unavailable until the owner selects and qualifies sources; the current API safely rejects client-supplied measurements in production.
4. After the dataset rights and annotation gate passes, export a reviewed detection subset and run bounded fine-tuning/evaluation. Do not train on the current candidate boxes.
5. Build and run Android only after verifying the existing Gradle/SDK artifact cache and reporting any required transfer estimate. Physical device and external TLS tests remain separate gates.
