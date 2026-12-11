# Download and dependency ledger

Updated: 2026-12-11

This ledger records observed local artifacts separately from confirmed network transfers. A wheel or duplicate cache file proves only local presence; it does not prove how many times it crossed the network. The owner-reported 17 GB cannot be reconstructed exactly from local files. The current policy permits identified downloads up to 500,000,000 bytes after a credible size estimate; dependency installation still requires specific approval under `AGENTS.md`.

## Current task transfers

| Artifact or event | Observed payload bytes | Result |
|---|---:|---|
| PyArrow 26.0.1 Windows CPython 3.12 wheel | 29,078,866 | Downloaded previously for local FoodSeg103 Parquet inspection, SHA-256 `9379f0d1056cad6866c4697aec83a15830202ec7e0bd52f8bd508b316260fa61`; installed offline with no dependencies. |
| Ultralytics 8.4.230 resolver incident: 23 unique wheel bodies | 68,263,735 | A `pip install --dry-run` unexpectedly fetched complete wheel bodies. Canceled with exit 1; no package installed. All source temp files and verified cache copies are preserved. Exact network wire bytes are unavailable. |
| Resolver package metadata sidecars: 24 files | 491,999 | Preserved with the wheels. These are metadata files, not duplicate package wheels. |
| YOLO26s checkpoint, revision `4558807` | 20,422,725 | Downloaded from the authorized pinned Hugging Face source with zero retries. Size and SHA-256 verified; archive CRC passed. |

## 2026-12-11 AIcrowd archive requests

The signed-in AIcrowd listing showed `public_training_set_release_2.1.tar.gz` (54,392 images, 323 categories; listing-rounded 3.1 GB) and `public_validation_set_2.1.tar.gz` (946 images, 323 categories; listing-rounded 57 MB). One browser request was made for each approved archive. The dataset host returned HTTP 500 for both; neither appeared as a completed browser download, and no matching local archive was found. The archive payload and exact wire bytes are unknown, so these are not recorded as completed downloads. No retry was made. The listing sizes are rounded; exact compressed and extracted sizes remain unverified. The owner can provide the files in `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\MyFoodRepo-v2.1\archives\` for offline audit.

## 2026-12-09 approved local runtime batches

The Ultralytics 8.4.230 installation used the previously verified 24-wheel local closure: 68,301,250 compressed bytes and 218,051,208 expanded bytes, with **0 new network bytes during install**. It did not replace Torch, torchvision, NumPy, OpenCV, or Pillow. The first online dry-run incident above still records its 23 unique wheel bodies and metadata; its exact wire total cannot be recovered.

The separately approved FastAPI/Uvicorn/Pydantic API batch added these eleven verified Windows CPython 3.12 wheel artifacts (SHA-256 pins are in `backend/runtime/fastapi-api-win-cp312.lock.txt`):

| Package | Version | Wheel bytes |
|---|---:|---:|
| `annotated-doc` | 0.0.7 | 5,286 |
| `annotated-types` | 0.8.0 | 13,427 |
| `click` | 8.5.1 | 126,163 |
| `fastapi` | 0.166.0 | 161,541 |
| `opentelemetry-api` | 1.46.1 | 65,371 |
| `pydantic` | 2.14.4 | 494,865 |
| `pydantic-core` | 2.50.5 | 2,269,672 |
| `starlette` | 1.10.0 | 80,571 |
| `typing-inspection` | 0.4.5 | 14,874 |
| `uvicorn` | 0.56.0 | 88,595 |
| `websockets` | 17.4 | 212,900 |
| **Total** |  | **3,533,265** |

The reported pre-transfer estimate including one full retry was 7,066,530 bytes; no retry was intentionally issued. Some metadata and the FastAPI wheel were present from earlier resolution attempts. The final wheelhouse has one artifact per package/version, but local cache presence cannot prove whether earlier wire payloads were reused or transferred again. Observed PyPI release metadata bodies totaled at least 18,943,249 bytes including cache hits; initial failed-query metadata is not fully accounted for. Therefore the combined actual wire byte count for this batch is unknown and must not be reported as the wheel-size sum.

The API wheels were installed offline with `--no-index --find-links --no-deps --require-hashes`. `pip check` passed. Environment inventory grew from 46 to 57 distributions; the eleven listed packages are the additions. Existing PyTorch/CUDA versions were unchanged. No `httpx2` wheel was added; the TestClient deprecation warning remains because replacing test tooling was not authorized or needed.

The earlier PyArrow, Ultralytics incident, and YOLO26s artifacts total **118,257,325 observed file bytes**, excluding the earlier approximately 3 KB PyArrow metadata response and HTTP protocol overhead. The API batch adds **3,533,265 wheel-file bytes**, for **121,790,590 observed retained artifact bytes** across these listed items. This is not an exact network-byte total; cache reuse and prior attempts make actual wire traffic unrecoverable.

### Ultralytics offline wheel closure

| Package | Wheel bytes | Package | Wheel bytes |
|---|---:|---|---:|
| `polars-runtime-32==2.2.0` | 51,306,423 | `matplotlib==3.11.2` | 9,349,409 |
| `fonttools==4.69.1` | 2,969,315 | `ultralytics==8.4.230` | 1,482,504 |
| `polars==2.2.0` | 1,031,193 | `tzdata==2026.6` | 348,210 |
| `contourpy==1.4.0` | 234,083 | `charset-normalizer==3.5.3` | 214,472 |
| `psutil==7.2.2` | 137,737 | `urllib3==2.8.0` | 135,717 |
| `anyio==4.16.0` | 134,521 | `certifi==2026.11.20` | 127,913 |
| `pyparsing==3.3.3` | 126,420 | `ultralytics-platform==0.1.143` | 107,764 |
| `python-dateutil==4.0.0` | 92,853 | `httpcore==1.0.9` | 78,784 |
| `httpx==0.29.0` | 73,532 | `requests==2.34.2` | 73,075 |
| `kiwisolver==1.5.1` | 70,748 | `idna==3.21` | 69,750 |
| `nvidia-ml-py==13.615.71` | 58,132 | `ultralytics-thop==2.2.5` | 32,859 |
| `cycler==0.12.1` | 8,321 | `h11==0.16.0` | 37,515 |

The 23 resolver wheel bodies total 68,263,735 bytes. `h11==0.16.0` (37,515 bytes) was already present as a complete wheel body in the retained `.cache/pip-tools` HTTP cache; a verified copy was made into the offline runtime wheelhouse, and the source body remains untouched. The no-index pip dry run resolved the full 24-wheel install closure: 68,301,250 compressed bytes and 218,051,208 expanded bytes. Following the owner's bounded approval, this closure was installed offline into the retained `venv`; the install made zero network requests.

No package/version is duplicated within the 23 wheels fetched by the incident. Copying preserved bodies into the runtime wheelhouse created local copies, not repeat downloads.

The historical cache inventory below was measured on 2026-12-07 and does not include current FoodSeg103 work, PyArrow, the resolver incident, or the YOLO26s transfer.

## Phase 03R activity (2026-12-08 baseline)

| Activity | Estimated bytes | Actual bytes requested | Retries | Result |
|---|---:|---:|---:|---|
| Phase 03R offline audit, source implementation, tests, and docs | 0 | 0 | 0 | No network request was made. No dependencies, datasets, weights, SDKs, or tools were installed, upgraded, repaired, removed, or restored. |

The owner reported approximately 17 GB already consumed. The available local records could not attribute that total exactly; cache sizes are not network totals. No further transfer was started in that 2026-12-08 phase.

## Candidate artifacts and gates (2026-12-08 baseline)

| Artifact/source | Version or purpose | Local evidence and size | Future transfer estimate | Status |
|---|---|---|---|---|
| MyFoodRepo / AIcrowd | v2.1 dataset | Signed-in listing showed rounded sizes of 3.1 GB training and 57 MB validation; no archive is local. One browser request each returned HTTP 500. Exact payload and wire bytes are unknown. | Listing-rounded total ~3.16 GB; exact compressed and extracted sizes unknown. | Not received. No retries. Await local files for offline audit; rights, source-image terms, and final taxonomy remain gates. |
| FoodSeg103 | Default semantic-segmentation source | No data in the checked workspace. A prior metadata-only HEAD attempt timed out without a body; the archive size is unknown. | Unknown, including extracted size/retries. | Not downloaded. Upstream image rights, exact release/taxonomy, and owner approval required. |
| Nutrition5k | Methodology reference | No dataset access or local data recorded. | Not applicable to current scope. | Not selected as a third training dataset. |
| YOLO26s checkpoint | `yolo26s.pt` | No local checkpoint. Prior metadata-only measurement reported 20,422,725 bytes; it was not rechecked online in this phase. | Not current/verified; transitive runtime is separate. | Not downloaded. Source, current hash, exact terms, runtime, and owner approval required. |
| Ultralytics and transitive runtime | Local YOLO26s inference/training | `ultralytics` absent from `venv`; no exact dependency closure was resolved. | Unknown. | Not installed or requested. Preserve the existing Torch/CUDA pairing. |
| FastAPI API runtime | FastAPI, Pydantic, HTTPX, Uvicorn, Starlette | These distributions are absent from active `venv`; cached Uvicorn (87,457 bytes) and Starlette (80,571 bytes) wheels are in the tools cache only. | Unknown for missing exact versions/transitives/retries. | No install or resolver run. Authenticated API remains blocked. |
| IANA timezone support | `tzdata` if needed | Absent from `venv`; no exact compatible wheel identified. | Unknown. | No install requested. UTC/fixed-offset behavior remains available; IANA/DST support is unverified. |
| Flutter/Dart app packages | Flutter app restore/build | Local Flutter/Dart SDKs and a previously measured pub cache are recorded below. No `pub get` was run. | No app dependency set exists to size. | No package restore or camera plugin. App is not implemented. |
| Former 60-package set | Old `.venv` contents | Prior recovery records six exact wheels cached and 54 not found; the old `.venv` was removed at the owner's request. | Not applicable. | No package set was copied or restored. Keep the consolidated `venv`; do not recreate old environments. |

Do not request a transfer using an unknown estimate. Before any future request, inventory local wheels/caches, select exact versions and official sources, estimate every transitive dependency and retry, state compressed and extracted sizes, cached and remaining bytes, disk budget, license/access terms, and an offline alternative. Wait for the owner's explicit approval.

## Retained package and cache evidence

The detailed per-package wheel list and sizes are in [dataset access readiness](dataset-access-readiness.md), last measured 2026-12-07. The active environment package list was rechecked on 2026-12-08 and contained 21 distributions:

`colorama 0.4.6`, `filelock 4.3.3`, `fsspec 2026.9.0`, `iniconfig 2.3.1`, `Jinja2 3.1.6`, `MarkupSafe 3.0.4`, `mpmath 1.3.0`, `networkx 3.7`, `numpy 2.5.4`, `opencv-python 5.1.0.95`, `packaging 26.4`, `Pillow 13.0.0`, `pip 25.0.1`, `pluggy 1.7.0`, `Pygments 2.21.0`, `pytest 9.2.0`, `setuptools 81.0.0`, `sympy 1.14.0`, `torch 2.11.0+cu128`, `torchvision 0.26.0+cu128`, and `typing_extensions 4.16.0`.

The 2026-12-09 follow-on added PyArrow 26.0.1 offline for the Parquet audit (22 distributions), the approved Ultralytics closure (46 distributions), and the approved eleven-wheel API batch (57 distributions). The current inventory fingerprint is recorded in `.cache/pip-runtime`; the post-Ultralytics inventory remains preserved separately. The existing Torch/CUDA versions remained unchanged. The latest environment verifier passed 6/6, and `pip check` reported no broken requirements.

Last recorded cache measurements (2026-12-07; not remeasured in this phase):

- 41 complete wheel entries representing 39 unique package/version artifacts: 2,845,278,231 bytes including duplicate copies; 2,845,207,325 bytes after removing the two repeated wheel copies.
- Duplicate complete copies: `colorama==0.4.6` (25,335 bytes) and `typing_extensions==4.16.0` (45,571 bytes). A complete Torch wheel also has a local temporary copy. None proves a repeated network download.
- OpenCV partial/resume evidence: a 26,214,400-byte pip partial artifact and a separate transfer sequence with 19,529,728 bytes before resume and a completed 47,965,460-byte wheel. Prior accounting estimated at least 74,179,860 payload bytes across those observed attempts, excluding protocol/retry overhead; exact wire bytes and full historical network traffic are unknown.
- `.cache`: 326 files, 5,655,379,823 bytes. pip HTTP cache: 1,532 files, 4,186,683,557 bytes. These stores may overlap logically and must not be summed as transferred bytes.
- Active `venv` tree: 4,781,335,921 bytes. It remains the selected environment with Python 3.12.10, PyTorch 2.11.0+cu128, and torchvision 0.26.0+cu128.
- Flutter 3.47.2 / Dart 3.13.2 and pub cache: 32,589 files, 486,526,563 bytes in the prior local measurement. This continuation used the existing local package configuration with `--no-pub`; no package restore or network request was run.

`docs/datasets/dataset-access-readiness.md` records all observed complete wheel rows, tools-only wheels, absent dependencies, cache locations, and the limits of historical transfer reconstruction. The owner's approximately 17 GB report is not reproducible from these local artifacts.
