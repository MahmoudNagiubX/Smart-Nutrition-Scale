# Dataset access and provenance readiness

Updated: 2026-12-09. The historical wheel/cache inventory below was measured on 2026-12-07; current local data/model state is summarized first and supersedes conflicting historical status rows.

## Current readiness

- FoodSeg103 is present at the owner-provided sibling path and has been fully audited. The candidate export is local and ignored; semantic-mask-derived boxes remain partial and unreviewed, so it is not usable for YOLO training. See [dataset audit](dataset-audit.md).
- MyFoodRepo v2.1 is absent at the proposed path. The AIcrowd listing is account-gated and archive size remains unknown; no download was started.
- `models/pretrained/yolo26s.pt` is present at 20,422,725 bytes and matches SHA-256 `646f8bc3fe0a656803d95c294f7852321748cb29d13466a1af8862e2db384a1b`. It came from the pinned revision `4558807`; the publisher lists AGPL-3.0. Ultralytics 8.4.230 loaded it and ran one 512×485 local diagnostic image on CPU and CUDA with network connections blocked. The result is COCO-only, not food accuracy.
- The retained `venv` has 57 distributions and remains on PyTorch 2.11.0+cu128 and torchvision 0.26.0+cu128; CUDA and RTX 4050 are available. PyArrow 26.0.1 is installed offline for Parquet inspection. The approved Ultralytics closure and eleven-wheel FastAPI runtime are installed from local wheels; `pip check` passes. Preserve all caches and local model/data files.
- The earlier interrupted pip resolver preserved 23 Ultralytics-related wheel bodies (68,263,735 bytes) and 24 metadata files (491,999 bytes). The owner later approved installing the verified 24-wheel closure offline. The API batch added eleven wheel artifacts totaling 3,533,265 bytes. Per-wheel sizes, metadata, cache reuse, and repeat-download uncertainty are in the [download ledger](download-ledger.md).
- Runtime installation is complete for this batch. Model training remains blocked until source-image rights and complete reviewed detection labels are available; MyFoodRepo v2.1 remains absent and its archive size is unknown.

## Proposed Phase 02 manifest

Preserve one row per source asset with: source and release, original image ID, original split, content SHA-256, annotation and label provenance/version, class mapping version, image/mask file hashes, license and attribution record, source-image rights status, conversion version, deduplication group, and inclusion/exclusion reason. Keep original splits immutable. Before training, audit exact duplicates and near-duplicates across splits, verify mask/image pairing and label mappings, and document why semantic masks are not automatically equivalent to object boxes. Do not invent final class taxonomy or local counts.

## Historical source-readiness baseline (2026-12-07)

| Source | Published source evidence | Access / rights limits | Current state |
|---|---|---|---|
| MyFoodRepo v2.1 / Food Recognition Benchmark 2022 | Official AIcrowd Round 2 launch post reports 54,392 images, 100,256 instance-segmentation annotations, and 323 classes. General challenge rules also mention 498 classes, so the release/split scope behind the discrepancy must be checked against the actual files. | Dataset-files endpoint redirected to AIcrowd sign-in. Challenge rules cite CC BY 4.0; confirm release-specific terms, attribution and third-party image/source restrictions before retrieval or redistribution. Archive size and hash manifest are unknown. | **Not local. Access requires owner account/terms review; transfer size unknown and approval required.** |
| FoodSeg103 | Author repository README reports 7,118 images and 104 ingredient classes; the project page also describes an extended FoodSeg154 set and combined counts. These published descriptions need reconciliation against release files and label IDs. | Repository code is Apache-2.0, which does not establish rights to upstream Recipe1M/Recipe1M+ images. No archive size/hash was verified; a bounded HEAD request timed out without downloading a body. | **Not local. Image rights, exact taxonomy/release, source provenance and size unresolved.** |
| Nutrition5k | Google Research repository describes a nutrition dataset and methodology. | Methodological reference only in this phase; not selected as another default vision dataset. Its access, use and source terms would require review if later proposed. | **No data access or download.** |

## Historical workspace and transfer inventory (2026-12-07)

The workspace and designated `.cache` contain no discovered dataset images, annotation archives, or model checkpoints. The active interpreter is the existing `venv`; it and the package/download caches were left unchanged. The active environment has no FastAPI, Pydantic, HTTPX, Ultralytics, or `tzdata` distribution. Uvicorn and Starlette wheels exist only in the tools cache and are not installed in `venv`. Albumentations, PyArrow, and fastparquet are also absent. Existing PyTorch/CUDA, NumPy, OpenCV, Pillow, and pytest remain usable. The current FoodSeg adapter accepts an explicitly supplied image/mask pair; the upstream archive's actual layout is unverified and any unsupported Parquet/table reader is deferred. No resolver, installer, training command, or package-cache cleanup was run.

The complete runtime wheel rows below come from `.cache/pip-runtime`; tools-only wheel rows come from `.cache/pip-tools`; the OpenCV wheel is in `.cache/wheelhouse`. Active distributions were enumerated from the existing `venv` metadata. These are local artifacts; exact historical network transfer amounts are unknown except for the limited partial/resume evidence called out below.

| Item/version/source | Local/cache size and retry evidence | Remaining transfer estimate | Authorization/license, extracted-size budget, purpose and offline alternative |
|---|---|---:|---|
| MyFoodRepo v2.1 data release | No public artifact size verified; account-gated endpoint. | Unknown | Owner access and release-specific rights review needed before any transfer request. |
| FoodSeg103 archive | Official archive HEAD timed out; no size. | Unknown | Upstream image rights and exact release unresolved; owner approval required. |
| YOLO26s weights | Prior report recorded 20,422,725 bytes from HEAD metadata only; not reverified this phase. No local checkpoint found. | UNKNOWN until exact version/hash is selected and rechecked | No transfer authorization. Terms, disk/extracted size and retry budget remain unverified. Use a trusted exact local checkpoint if the owner provides one. |
| Ultralytics and transitive packages | No compatible exact release resolved; distribution absent from `venv`. | UNKNOWN; no dependency resolution or transfer requested | No install/resolve authorization. Exact pins, per-wheel sizes, transitive sizes, retries, licenses and disk impact remain unknown. Reuse the existing detector interface without weights/runtime meanwhile. |
| AlbumentationsX | Not selected; no package or transitive size requested. | Unknown | OpenCV/NumPy implementation is used instead. Maintained line's AGPL/commercial terms require review if reconsidered. |
| FastAPI API runtime (`fastapi`, `pydantic`, `httpx`; Uvicorn/Starlette) | FastAPI, Pydantic, HTTPX, Uvicorn and Starlette are absent from `venv`; only Uvicorn (87,457 bytes) and Starlette (80,571 bytes) wheels are in tools cache. | UNKNOWN for missing exact versions/transitives; no request made | No install/resolve authorization. Per-package extracted size, retries, license set and disk budget unresolved. Keep the tested domain local-only; route/schema proposal is documented. |
| `tzdata` for IANA timezones | Not installed; no exact compatible cached wheel identified. `ZoneInfo` could not resolve `Africa/Cairo`, `America/New_York` or `Europe/London` offline. | UNKNOWN until an exact version is selected; no request made | No install authorization. Current domain supports UTC and explicit fixed offsets without this package. IANA/DST day-boundary queries remain unavailable on this host. |
| PyArrow / Parquet reader | Not installed; no compatible cached wheel verified for this environment. | UNKNOWN; local archive layout also unknown | No install authorization. First identify whether the exact owner-provided data needs Parquet; existing image/mask adapter is the offline alternative. |
| Active `venv` package inventory | 21 distributions; environment tree 4,781,335,921 bytes. Python 3.12.10; torch 2.11.0+cu128 and torchvision 0.26.0+cu128. | 0 bytes requested; 0 retries this phase | Reuse the existing environment. Aggregate extracted environment size is measured; per-package extracted sizes are not. No install, upgrade, repair, or cache cleanup is authorized. |
| `torch==2.11.0+cu128` | 2,753,189,216-byte complete cached wheel; also a complete local temporary copy. | 0 bytes | Installed in `venv`; reuse. Duplicate local copies do not prove a repeated network download. |
| `torchvision==0.26.0+cu128` | 9,585,013-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `numpy==2.5.4` | 12,573,091-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `Pillow==13.0.0` | 7,272,166-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `sympy==1.14.0` | 6,299,353-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `networkx==3.7` | 2,142,205-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `Pygments==2.21.0` | 1,250,147-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `setuptools==81.0.0` | 1,062,021-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `mpmath==1.3.0` | 536,198-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `pytest==9.2.0` | 411,776-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `filelock==4.3.3` | 245,561-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `fsspec==2026.9.0` | 221,738-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `packaging==26.4` | 140,049-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `Jinja2==3.1.6` | 134,899-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `typing_extensions==4.16.0` | 45,571-byte wheel in both runtime and tools caches (2 complete local copies). | 0 bytes | Installed in `venv`; repeated cache copy is not proof of a repeated network download. |
| `pluggy==1.7.0` | 27,082-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `colorama==0.4.6` | 25,335-byte wheel in both runtime and tools caches (2 complete local copies). | 0 bytes | Installed in `venv`; repeated cache copy is not proof of a repeated network download. |
| `MarkupSafe==3.0.4` | 14,303-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `iniconfig==2.3.1` | 7,552-byte complete cached wheel. | 0 bytes | Installed in `venv`; reuse. |
| `opencv-python==5.1.0.95` | 47,965,460-byte complete wheel; SHA-256 `ab505983b1c1e21e89b5c43bf59cccc805b8aa7981f4385a17812efa63ceccb9`. | 0 bytes | Installed in `venv`; reuse. Separate partial-attempt evidence is summarized below. |
| `pip==25.0.1` | Installed in `venv`; no complete wheel body in the identified wheel inventory. | 0 bytes | Already available; do not repair its console launcher or reinstall. |
| `platformio==6.2.0` | 418,578-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`; firmware build remains owner-operated in Arduino IDE. |
| `charset_normalizer==3.5.3` | 214,472-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `pyelftools==0.33` | 201,178-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `anyio==4.16.0` | 134,521-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `urllib3==2.8.0` | 135,717-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `click==8.5.1` | 126,163-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `bottle==0.13.5` | 104,846-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `pyserial==3.5` | 90,585-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `uvicorn==0.55.0` | 87,457-byte complete cached wheel. | 0 bytes | Tools cache only; not installed; no FastAPI service is claimed. |
| `starlette==1.10.0` | 80,571-byte complete cached wheel. | 0 bytes | Tools cache only; not installed; no FastAPI service is claimed. |
| `requests==2.34.2` | 73,075-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `idna==3.21` | 69,750-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `marshmallow==4.4.0` | 53,724-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `certifi==2026.11.20` | 127,913-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `tabulate==0.10.0` | 39,814-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `h11==0.16.0` | 37,515-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `ajsonrpc==1.2.0` | 22,753-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `wsproto==1.3.2` | 24,405-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| `semantic_version==2.10.0` | 15,552-byte complete cached wheel. | 0 bytes | Tools cache only; not installed in `venv`. |
| Combined complete wheel inventory | 41 complete wheel entries, 39 unique package/version artifacts, 2,845,278,231 bytes including duplicate copies; 2,845,207,325 bytes after removing the two duplicated package copies. | 0 bytes | `.cache` and all wheel/temp files remain preserved. Wheel presence is not a network-transfer ledger. |
| `opencv-python` partial attempts | Pip partial artifact 26,214,400 bytes; a separate direct request reached 19,529,728 bytes before timeout, then a resumed request completed the 47,965,460-byte wheel. | No further request authorized | Evidence supports at least 74,179,860 payload bytes across those separate attempts, excluding protocol/retry overhead; exact wire bytes are unknown. |
| `.cache` storage tree | 326 files, 5,655,379,823 bytes. | 0 bytes | Preserved in place, including temporary and partial package artifacts. |
| pip HTTP cache | 1,532 cache files, 4,186,683,557 bytes. | 0 bytes | Preserved in place. This may overlap other logical cache copies; do not add it to wheel payload as transferred bytes. |
| Flutter SDK and pub cache | Flutter 3.47.2 / Dart 3.13.2; pub cache 32,589 files, 486,526,563 bytes. | 0 bytes requested; 0 retries this phase | Existing toolchain inspected locally. No Flutter package restore or mobile project was run or created; no extra extracted-size budget used. |

For package rows, `0 bytes requested` means no transfer was requested in this phase; it does not authorize installing a cached wheel. No retry is planned when no request is made. A future data, model or dependency request remains blocked until its exact source/version, cached bytes, aggregate transfer including retries, extracted size/disk budget, authorization and license status are resolved. Per-package installed-tree sizes and package-specific license audits are not claimed; only the aggregate active `venv` size is measured. Cached tools wheels are not extracted into `venv`.

The 39 unique package/version artifacts are the complete wheel bodies observed in retained caches, not a reliable record of exact network transfers. The two duplicate complete wheel copies are `colorama==0.4.6` and `typing_extensions==4.16.0`; a full Torch wheel also has a complete local temporary copy. These copies do not prove repeat downloads. The OpenCV partial/resume evidence is described in the table. The owner-reported approximately 17 GB cannot be reconciled from local cache files. The external Phase 01-R1 recovery report contains the prior 60-package transfer inventory and the detailed cache history. No new payload body or package installation occurred in this phase. Data/model/acquisition candidates remain separate possible transfers, are not combined into a request, and are not authorized by this audit. The YOLO asset size is a publisher/HTTP metadata value, not an observed local file.

## Phase 02–04 dependency and compute plan

Ultralytics 8.4.230 and the pinned YOLO26s checkpoint are installed/present for local evaluation under the bounded approvals recorded above. The publisher identifies AGPL-3.0; review exact code and weight terms, intended deployment, and project license compatibility before external distribution. The project's own license is not selected. Albumentations' official license guide distinguishes archived `albumentations==2.0.8` under MIT from maintained `albumentationsx>=2.3.2`, under AGPL-3.0-only or commercial terms. Do not select a package based only on its import name; pin and review the exact distribution and notices.

FoodSeg103 has been audited and exported to review-only candidates, and the pinned YOLO26s checkpoint has passed local CPU/CUDA COCO diagnostic inference (see its manifest). No fine-tuning or food-accuracy benchmark is claimed. Once data rights and reviewed annotation quality are established, qualify the training subset and split, then run a bounded experiment with recorded CUDA/VRAM evidence.

## Official sources

- [AIcrowd Food Recognition Benchmark 2022](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022), [challenge rules](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/challenge_rules), and [dataset files/access page](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/dataset_files).
- [AIcrowd official Round 2 launch post](https://discourse.aicrowd.com/t/round-2-launched/7395) for MyFoodRepo-v2.1 release counts.
- [FoodSeg103 project page](https://xiongweiwu.github.io/foodseg103.html) and [author repository](https://github.com/LARC-CMU-SMU/FoodSeg103-Benchmark-v1).
- [Recipe1M project page](https://im2recipe.csail.mit.edu/) for upstream image-source context.
- [Nutrition5k methodology/data repository](https://github.com/google-research-datasets/Nutrition5k).
- [Ultralytics YOLO26 docs](https://docs.ultralytics.com/models/yolo26/) and [repository licensing metadata](https://github.com/ultralytics/ultralytics/blob/main/pyproject.toml).
- [Albumentations license guide](https://albumentations.ai/docs/license/) and [2.0.9 licensing announcement](https://albumentations.ai/docs/releases/2.0.9).

Sources and bounded metadata reviewed 2026-12-06. FoodSeg103 HEAD timed out (15 seconds, no body). The AIcrowd data endpoint required sign-in. The YOLO26s asset metadata reported 20,422,725 bytes (HEAD only). Review current terms and release details again at acquisition time.
