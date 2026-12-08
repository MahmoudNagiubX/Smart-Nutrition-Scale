# Phase 03R–09 software execution report

Date: 2026-12-08
Outcome: **PASS WITH LIMITATIONS** for the offline acquisition/preprocessing package. Phases 02R, 04R–09 are not complete.

## Baseline and authority

- Workspace: `C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale`.
- Starting branch/HEAD/status: `main`, `d36061fcf89803b9c012ce6f20a5e1e142cf8d44`, clean.
- Current implementation commit: `de8f3ee012c070a15e20159ffdade2c59d65204c` (`feat(acquisition): add offline frame and scale sources`); local only. No push or remote operation.
- Configured `origin` matches the expected repository identity. The remote was read from local Git config only.
- `MASTER_PLAN.md` SHA-256 remains `DCB960C7E2F7B64E0A57973DA0FFCF2DC059631411F9339EB6F5DEFBBE0A2703`.
- The expected external `PHASE_02_04R_05_06A_SOFTWARE_EXECUTION_REPORT.md` was absent. The earlier phase brief was available; its reported details were treated as prior context and rechecked against the current checkout where possible.

## Work completed

1. Rechecked the clean project baseline, branch, commit ancestry, configured remote identity, master-plan hash, installed packages, local data/model roots, and available execution report.
2. Confirmed there are no project `data`, `dataset`, `datasets`, `outputs`, or `artifacts` directories in the checked workspace. `models/` contains only the example manifest, and a read-only extension scan of `.cache` found no `.pt`, `.pth`, `.onnx`, image, Parquet, or archive payload candidates. No other project or drive roots were traversed.
3. Extended the existing source-independent preprocessing path with explicit PNG, RGB24, and BGR24 decode support, retaining JPEG and RGB565 support. Added a bounded 16-bin grayscale histogram to frame-quality metrics.
4. Added explicit `FrameSource`/`ScaleSource` contracts, deterministic finite `FileFrameSource` and `FixtureScaleSource`, source health/error states, and an optional OpenCV USB source. The USB source requires a configured device index and is inert until `open()`; no camera was opened.
5. Added source-mode configuration for `file`, `usb_webcam`, and `mobile_upload`. Mobile ingress reuses the existing bounded frame observation schema, but authenticated HTTP routes are not implemented.
6. Documented the current ESP32 JSONL output and future serial reconnect/validation requirements. The firmware currently has no calibration and reports `calibrated_grams: null`; no serial adapter or physical claims were added.
7. Updated `AGENTS.md` with the current camera decision. The older master plan remains byte-for-byte unchanged.

## Files in implementation commit

- `AGENTS.md`
- `README.md`
- `computer_vision/acquisition/sources.py`
- `computer_vision/preprocessing/decode.py`
- `computer_vision/preprocessing/pipeline.py`
- `docs/architecture/acquisition-contract.md`
- `docs/architecture/software-first-contracts.md`
- `docs/computer-vision/image-processing-pipeline.md`
- `docs/hardware/scale-protocol.md`
- `tests/acquisition/test_sources.py`

The progress tracker and transfer ledger are maintained separately at [PROJECT_PROGRESS.md](../../PROJECT_PROGRESS.md) and [download-ledger.md](../datasets/download-ledger.md).

## Verification

Python tests and the environment verifier used the existing `venv` with offline environment flags set. The read-only `pip check` was invoked through that same interpreter. No resolver, installer, model, dataset, or network operation was invoked.

| Command | Result |
|---|---|
| `venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\acquisition\test_sources.py tests\computer_vision\test_preprocessing.py tests\acquisition\test_contracts.py` | 34 passed, exit 0 |
| `venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider` | 96 passed, exit 0 |
| `venv\Scripts\python.exe -B scripts\verify-environment.py` | 6/6 passed, exit 0; RTX 4050 CUDA, torchvision NMS, AMP backward, OpenCV, SQLite and pip checks passed |
| `venv\Scripts\python.exe -B -m pip check` | Exit 0: `No broken requirements found.` |
| `git diff --cached --check` before implementation commit | Exit 0 |

The test evidence covers fixtures only. No real detector output, camera image, physical scale observation, food accuracy, model metric, application flow, or production API was measured.

## Bandwidth and dependency accounting

- Network requests: **0**. Bytes requested: **0**. Retries/resumes: **0** in this execution.
- Dependency changes: **none**. No install, upgrade, repair, removal, or restore occurred.
- Current `venv` inventory: 21 distributions, including PyTorch `2.11.0+cu128`, torchvision `0.26.0+cu128`, OpenCV `5.1.0.95`, NumPy `2.5.4`, Pillow `13.0.0`, and pytest `9.2.0`.
- FastAPI, Pydantic, HTTPX, Uvicorn, Starlette, `tzdata`, and Ultralytics are absent from the active environment. Uvicorn and Starlette wheel files exist in the tools cache only. Their missing dependency closure was not resolved or estimated because no transfer is authorized.
- The last measured cache and wheel inventory is dated 2026-12-07 and is summarized in the [download ledger](../datasets/download-ledger.md). It records 39 unique complete package/version wheel artifacts (41 entries, 2,845,278,231 bytes including two duplicate copies), the two duplicate package copies (`colorama==0.4.6`, `typing_extensions==4.16.0`), an extra local Torch wheel copy, and OpenCV partial/resume evidence. These are local cache observations, not proof of repeated downloads or a full network byte total. The owner's approximately 17 GB report cannot be reconciled exactly.
- `venv`, `.cache`, pip cache, pub cache, downloaded wheels, and partial files remain preserved. The former 60-package set was not restored.

The status table below records the original 2026-12-08 baseline. The dated follow-on implementation at the end of this report supersedes it where later local data, checkpoint, mobile, and verification results are recorded.

## Blocked and not run

| Phase | State | Reason and next gate |
|---|---|---|
| 02R data audit/export | **BLOCKED** | No approved dataset files in the checked workspace. Owner must provide an exact local root or approve a fully itemized transfer after rights/release review. |
| 03R matched detector benchmark | **BLOCKED** | No valid local dataset manifest or food checkpoint/runtime. Fixture processing passes but cannot establish model benefit. |
| 04R YOLO26s training/evaluation | **BLOCKED** | No checkpoint/data; Ultralytics is absent. No training or inference was run. |
| 05R FastAPI/auth/API | **BLOCKED** | Required API packages are absent and the strict owner dependency gate prohibits installation without specific approval. Secure auth/API was not replaced with a different architecture. |
| 06R Flutter app | **NOT STARTED** | Local SDK exists, but no mobile project or design archive was found and the API is unavailable. No `pub get`, package restore, or camera plugin action occurred. |
| 07R integrated vertical slice | **PARTIAL** | File/fixture sources exist; no detector, authenticated API, mobile client, serial adapter, or live end-to-end flow. The USB source was not physically opened. |
| 08 integration / 09 academic delivery | **NOT STARTED** | No rubric, paper template, design handoff, real results, or genuine demo evidence was found in the workspace search. No report metrics, screenshots, or citations were fabricated. |

The phase instruction's 500 MB allowance conflicts with the stricter user-supplied `AGENTS.md`, which requires explicit approval before any download or dependency modification at any size. The stricter rule was followed. Before a future request, report exact items, sources, licenses, per-item and transitive sizes, combined transfer including retries, cached and remaining bytes, extracted-size/disk impact, and offline alternatives; wait for explicit approval.

The execution brief labels its academic submission package Phase 08R, while `MASTER_PLAN.md` §18 labels integration/QA as Phase 08 and academic delivery as Phase 09. This report follows the master-plan phase names and leaves the master plan unchanged.

## Skills and next action

Applied the locally installed `computer-vision`, `camera-vision`, `fastapi`, `security-and-hardening`, `pytorch-training`, `ml-evaluation`, `frontend-design`, and `anti-ui-slop` skills. No skill was installed or copied into the workspace.

Next: continue offline backend work, size the missing FastAPI dependency closure before any install request, and keep the Flutter fixture walkthrough isolated until authenticated routes are verified. Real detector training remains gated by reviewed detection labels, upstream image rights, taxonomy approval, and runtime authorization.

## Follow-on implementation — 2026-12-09

Local inputs changed after the original Dec 08 baseline. The owner supplied the FoodSeg103 root and checkpoint details, approved eligible transfers after size reporting, and asked that implementation continue while MyFoodRepo remains gated.

- Audited the sibling FoodSeg103 Parquet source and exported review-only image/mask pairs plus component-box candidates. Counts: 7,118 rows; 4,983 train and 2,135 validation; 40,508 candidate boxes. Export size: 1,267,311,640 bytes. Candidates remain partial/unreviewed; no YOLO labels or training YAML were generated.
- Downloaded pinned YOLO26s revision `4558807`, 20,422,725 bytes, and verified SHA-256 `646f8bc3fe0a656803d95c294f7852321748cb29d13466a1af8862e2db384a1b` and archive CRC. The checkpoint was not deserialized.
- Added a four-tab Flutter app shell and manual in-memory fixture flow. The live API, camera, scale, nutrition, and persistent diary are not connected. Flutter package resolution and widget tests used the existing local cache and SDK only.
- Python suite: 100 passed; environment verifier: 6/6; `pip check` passed; Flutter widget tests: 3 passed; `dart analyze`: no issues found.
- One resolver command unexpectedly downloaded 23 Ultralytics-related wheels totaling 68,263,735 bytes and 24 metadata sidecars totaling 491,999 bytes. It was canceled with exit 1; no package was installed. All wheel/temp files were preserved. Exact wire bytes are unavailable. See the [download ledger](../datasets/download-ledger.md).
- A subsequent no-index dry run reused `h11==0.16.0` from the preserved pip HTTP cache and resolved all 24 runtime wheels locally: 68,301,250 compressed bytes and 218,051,208 expanded bytes. Existing Torch/CUDA, NumPy, OpenCV, Pillow, and packaging satisfy their constraints. No environment change or network transfer occurred during this dry run.

Current gates: MyFoodRepo archive size is still account-gated and unknown; request specific approval before any unknown-size transfer. Ultralytics remains absent from `venv`; do not install the preserved wheels until the owner approves that specific offline environment change. FoodSeg candidate boxes are not training-ready. No model inference or fine-tuning, Android build, authenticated API, or physical test was run.

## Follow-on authentication foundation — 2026-12-09

- Added production-only `AuthService` using the existing SQLite store. Registration normalizes email identities, enforces a 12-character minimum password, stores salted scrypt hashes, and creates random bearer tokens whose SHA-256 digests are stored with expiry and revocation state.
- Added SQLite schema version 2 with additive account/session tables. The migration preserves existing users and rejects opening fixture databases through the production auth service.
- OWASP-listed scrypt profile `N=2^14, r=8, p=5` is used; unsupported or tampered stored parameters are rejected before hashing. Passwords and access tokens are not logged or persisted in plaintext.
- Eight authentication/migration tests pass; the complete Python suite now passes **108 tests**. No Python dependency, model, or dataset payload was downloaded or installed for this backend batch.
- FastAPI, Pydantic, HTTPX, Uvicorn, and Starlette remain absent from `venv`. There are no authenticated HTTP routes, request-size limits, login throttling, secure transport setup, password recovery, or mobile token storage yet. Do not expose the domain service over a network until those controls and API tests are implemented.

Current dataset/model gates remain unchanged: MyFoodRepo archive size is account-gated and unknown, FoodSeg103 boxes are partial/unreviewed, and no detector inference or fine-tuning has run.
