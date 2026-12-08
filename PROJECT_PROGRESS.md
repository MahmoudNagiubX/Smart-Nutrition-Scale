# SmartNutri V2.1 project progress

Updated: 2026-12-09

## Current status

**PASS WITH LIMITATIONS** for the local FoodSeg103 audit and review-only export, verified YOLO26s checkpoint acquisition, and fixture-only Flutter app shell. Real detector training, inference, API integration, mobile account flow, and device validation remain incomplete.

## Implemented and verified

| Workstream | Current result | Remaining gate |
|---|---|---|
| FoodSeg103 | Audited 7,118 Parquet samples in place; exported 4,983 train and 2,135 validation image/mask pairs plus 40,508 component-box candidates. | Candidate boxes are partial and unreviewed; upstream image rights and final taxonomy are unresolved. Do not train on this export. |
| MyFoodRepo v2.1 | No local archive found. | AIcrowd listing is account-gated; archive size remains unknown. No transfer started. |
| YOLO26s | Pinned revision `4558807` is local at 20,422,725 bytes with the expected SHA-256. Archive CRC passed. | Ultralytics is not installed. No model deserialization, inference, or training has run. |
| Training runtime | Existing `venv` retains PyTorch 2.11.0+cu128, torchvision 0.26.0+cu128 and working RTX 4050 CUDA. PyArrow 26.0.1 supports the local Parquet audit. A forced no-index dry run resolved all 24 Ultralytics wheels using local caches (68,301,250 compressed; 218,051,208 expanded bytes). | Preserve the environment; request specific approval before the offline install. The dry run made no environment change. |
| Flutter | Four-tab local app shell and manual in-memory fixture walkthrough are implemented without third-party packages. | Live backend, camera, scale, nutrition, Android build, and persistent diary are not connected. |
| Backend | Existing meal-domain fusion/SQLite service now has a production-only account service: normalized-email registration, salted scrypt hashes, opaque expiring/revocable bearer tokens stored by digest, and a non-destructive v1-to-v2 schema migration. Fixture databases cannot be used for real authentication. | Authenticated FastAPI routes, request limits, login rate limiting, secure transport, and mobile token handling remain unimplemented. FastAPI dependencies are absent and no install occurred. |

The FoodSeg candidate export is 1,267,311,640 bytes and ignored by Git. Its taxonomy has 103 one-to-one candidate mappings with status `pending_cross_dataset_review`. All candidate annotations are marked unreviewed and each record declares partial annotation completeness. It has no YOLO `data.yaml` or labels directory.

## Verification

- Python suite: **108 passed**, including eight authentication and migration cases.
- `scripts/verify-environment.py`: **6/6 passed**, including CUDA, torchvision NMS, and AMP backward on the RTX 4050.
- `python -m pip check`: **No broken requirements found**.
- Flutter widget tests: **3 passed**; `dart analyze`: **No issues found**.
- `flutter pub get --offline` resolved only local Flutter SDK/test packages from the existing Pub cache. No external Dart package was added or fetched.
- YOLO26s file size and SHA-256 match the pinned artifact; ZIP CRC passed. Model load and inference were not run.
- No fine-tuning, Flutter Android build, camera access, scale access, firmware build, or hardware operation was performed.

## Bandwidth and package evidence

- The authorized YOLO26s transfer was 20,422,725 bytes with zero retries.
- The earlier PyArrow wheel was 29,078,866 bytes and installed offline without dependencies.
- An accidental Ultralytics resolver fetched 23 unique wheel bodies totaling 68,263,735 bytes plus 24 metadata files totaling 491,999 bytes. The command was canceled with exit 1; nothing was installed. All files and their original temp copies remain preserved. Exact wire bytes are unavailable.
- No repeated package/version occurs within those 23 wheels. Existing duplicate local wheel copies and the historical OpenCV partial/resume sequence are not proof of repeated full downloads; details are in [download ledger](docs/datasets/download-ledger.md).
- `venv`, `.cache`, pip cache, Pub cache, all downloaded wheels, temporary package files, datasets, and model files remain preserved. The owner-reported 17 GB total cannot be reconciled exactly.

## Next gates

1. Obtain the MyFoodRepo v2.1 archive size and access through the owner's AIcrowd account. Unknown-size transfer needs specific approval; do not start it without the reported full size.
2. Complete upstream image-rights review, manually review FoodSeg box candidates, and approve a final cross-dataset taxonomy before producing training labels.
3. Request approval for the specific offline installation of Ultralytics 8.4.230 plus its 23 transitive wheels. All 24 required wheel bodies are cached; estimated additional network transfer is 0 bytes and extracted size is 218,051,208 bytes. No Torch/CUDA upgrade is planned.
4. Once data, taxonomy, runtime, and model terms pass review, run the small model-load/inference/training smoke checks before an authorized fine-tuning run.
5. Implement the FastAPI adapter after exact dependency closure and installation approval; add login throttling and secure local transport before exposing account routes. Then replace the isolated mobile preview with authenticated backend state.
