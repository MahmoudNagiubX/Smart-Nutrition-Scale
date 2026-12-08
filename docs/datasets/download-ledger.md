# Download and dependency ledger

Updated: 2026-12-09

This ledger records observed local artifacts separately from confirmed network transfers. A wheel or duplicate cache file proves only local presence; it does not prove how many times it crossed the network. The owner-reported 17 GB cannot be reconstructed exactly from local files. The current policy permits identified downloads up to 500,000,000 bytes after a credible size estimate; dependency installation still requires specific approval under `AGENTS.md`.

## Current task transfers

| Artifact or event | Observed payload bytes | Result |
|---|---:|---|
| PyArrow 26.0.1 Windows CPython 3.12 wheel | 29,078,866 | Downloaded previously for local FoodSeg103 Parquet inspection, SHA-256 `9379f0d1056cad6866c4697aec83a15830202ec7e0bd52f8bd508b316260fa61`; installed offline with no dependencies. |
| Ultralytics 8.4.230 resolver incident: 23 unique wheel bodies | 68,263,735 | A `pip install --dry-run` unexpectedly fetched complete wheel bodies. Canceled with exit 1; no package installed. All source temp files and verified cache copies are preserved. Exact network wire bytes are unavailable. |
| Resolver package metadata sidecars: 24 files | 491,999 | Preserved with the wheels. These are metadata files, not duplicate package wheels. |
| YOLO26s checkpoint, revision `4558807` | 20,422,725 | Downloaded from the authorized pinned Hugging Face source with zero retries. Size and SHA-256 verified; archive CRC passed. |

Observed file payload total for these artifacts: **118,257,325 bytes**, excluding the earlier approximately 3 KB PyArrow metadata response and HTTP protocol overhead. This is not an exact network-byte total.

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

The 23 resolver wheel bodies total 68,263,735 bytes. `h11==0.16.0` (37,515 bytes) was already present as a complete wheel body in the retained `.cache/pip-tools` HTTP cache; a verified copy was made into the offline runtime wheelhouse, and the source body remains untouched. The no-index pip dry run then resolved the full 24-wheel install closure: 68,301,250 compressed bytes and 218,051,208 expanded bytes. Existing Torch, torchvision, NumPy, OpenCV, Pillow and packaging already satisfy their requirements; no upgrade is planned and remaining network transfer is 0 bytes. No package was installed. A specific owner approval is still required before changing `venv`.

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
| MyFoodRepo / AIcrowd | v2.1 dataset | No data in the checked workspace. The account-gated release size and exact archive are unknown. | Unknown, including extracted size/retries. | Not downloaded. Rights, source-image terms, release identity, exact local root, taxonomy, and owner approval required. |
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

The 2026-12-09 follow-on added PyArrow 26.0.1 offline for the Parquet audit, bringing the environment to 22 distributions. The existing Torch/CUDA versions remained unchanged; environment verification and `pip check` passed.

Last recorded cache measurements (2026-12-07; not remeasured in this phase):

- 41 complete wheel entries representing 39 unique package/version artifacts: 2,845,278,231 bytes including duplicate copies; 2,845,207,325 bytes after removing the two repeated wheel copies.
- Duplicate complete copies: `colorama==0.4.6` (25,335 bytes) and `typing_extensions==4.16.0` (45,571 bytes). A complete Torch wheel also has a local temporary copy. None proves a repeated network download.
- OpenCV partial/resume evidence: a 26,214,400-byte pip partial artifact and a separate transfer sequence with 19,529,728 bytes before resume and a completed 47,965,460-byte wheel. Prior accounting estimated at least 74,179,860 payload bytes across those observed attempts, excluding protocol/retry overhead; exact wire bytes and full historical network traffic are unknown.
- `.cache`: 326 files, 5,655,379,823 bytes. pip HTTP cache: 1,532 files, 4,186,683,557 bytes. These stores may overlap logically and must not be summed as transferred bytes.
- Active `venv` tree: 4,781,335,921 bytes. It remains the selected environment with Python 3.12.10, PyTorch 2.11.0+cu128, and torchvision 0.26.0+cu128.
- Flutter 3.47.2 / Dart 3.13.2 and pub cache: 32,589 files, 486,526,563 bytes in the prior local measurement. The 2026-12-09 app setup used `flutter pub get --offline` and existing local cache/SDK content only.

`docs/datasets/dataset-access-readiness.md` records all observed complete wheel rows, tools-only wheels, absent dependencies, cache locations, and the limits of historical transfer reconstruction. The owner's approximately 17 GB report is not reproducible from these local artifacts.
