# Dataset access and provenance readiness

Audit date: 2026-12-06. No dataset account was created; no dataset or model weights were downloaded; no dataset payloads under the workspace or its designated `.cache` were found; no files were copied or processed. Sibling `Datasets` locations and prior repositories were not inspected. Published counts below are publisher statements, not local file audits.

## Proposed Phase 02 manifest

Preserve one row per source asset with: source and release, original image ID, original split, content SHA-256, annotation and label provenance/version, class mapping version, image/mask file hashes, license and attribution record, source-image rights status, conversion version, deduplication group, and inclusion/exclusion reason. Keep original splits immutable. Before training, audit exact duplicates and near-duplicates across splits, verify mask/image pairing and label mappings, and document why semantic masks are not automatically equivalent to object boxes. Do not invent final class taxonomy or local counts.

## Source readiness

| Source | Published source evidence | Access / rights limits | Current state |
|---|---|---|---|
| MyFoodRepo v2.1 / Food Recognition Benchmark 2022 | Official AIcrowd Round 2 launch post reports 54,392 images, 100,256 instance-segmentation annotations, and 323 classes. General challenge rules also mention 498 classes, so the release/split scope behind the discrepancy must be checked against the actual files. | Dataset-files endpoint redirected to AIcrowd sign-in. Challenge rules cite CC BY 4.0; confirm release-specific terms, attribution and third-party image/source restrictions before retrieval or redistribution. Archive size and hash manifest are unknown. | **Not local. Access requires owner account/terms review; transfer size unknown and approval required.** |
| FoodSeg103 | Author repository README reports 7,118 images and 104 ingredient classes; the project page also describes an extended FoodSeg154 set and combined counts. These published descriptions need reconciliation against release files and label IDs. | Repository code is Apache-2.0, which does not establish rights to upstream Recipe1M/Recipe1M+ images. No archive size/hash was verified; a bounded HEAD request timed out without downloading a body. | **Not local. Image rights, exact taxonomy/release, source provenance and size unresolved.** |
| Nutrition5k | Google Research repository describes a nutrition dataset and methodology. | Methodological reference only in this phase; not selected as another default vision dataset. Its access, use and source terms would require review if later proposed. | **No data access or download.** |

## Current workspace and transfer inventory

The workspace and designated `.cache` contain no discovered dataset images, annotation archives, or model checkpoints. The active interpreter is the existing `venv`; it and the package/download caches were left unchanged. The local environment audit found no `ultralytics`, Albumentations distribution, PyArrow, or fastparquet. Existing PyTorch/CUDA, NumPy, OpenCV, Pillow, and pytest remain usable. The current FoodSeg adapter accepts an explicitly supplied image/mask pair; the upstream archive's actual layout is unverified and any unsupported Parquet/table reader is deferred. No resolver, installer, training command, or package-cache cleanup was run.

| Item | Official/local size evidence | Remaining transfer | Rights/access and decision |
|---|---|---:|---|
| MyFoodRepo v2.1 data release | No public artifact size verified; account-gated endpoint. | Unknown | Owner access and release-specific rights review needed before any transfer request. |
| FoodSeg103 archive | Official archive HEAD timed out; no size. | Unknown | Upstream image rights and exact release unresolved; owner approval required. |
| YOLO26s weights | Official v8.4.0 asset HEAD reported 20,422,725 bytes. No local checkpoint found. | 20,422,725 bytes if this exact asset is later chosen | Do not retrieve before separate owner approval and terms review. No checksum was verified. |
| Ultralytics and transitive packages | No compatible exact release or aggregate transfer size resolved; distribution absent. | Unknown | No install/resolve request made. Estimate all dependencies and cached bytes before asking. Code currently uses AGPL-3.0; assess deployment obligations. |
| AlbumentationsX | Not selected; no package or transitive size requested. | Unknown | OpenCV/NumPy implementation is used instead. Maintained line's AGPL/commercial terms require review if reconsidered. |

These are separate possible transfers. They are not combined into a request or authorized by this audit. No payload body was downloaded; metadata-only requests were bounded. The YOLO asset size is a publisher/HTTP metadata value, not an observed local file.

## Phase 02–04 dependency and compute plan

The current Ultralytics repository and YOLO26 documentation identify AGPL-3.0 and an Enterprise option; exact code, model-weight terms, intended deployment and project license compatibility need review before installation or model acquisition. The project's current license is not selected. Albumentations' official license guide distinguishes archived `albumentations==2.0.8` under MIT from maintained `albumentationsx>=2.3.2`, under AGPL-3.0-only or commercial terms. Do not select a package based only on its import name; pin and review the exact distribution and notices. No YOLO or augmentation dependency was installed.

Once data rights and optical feasibility are established, first measure manifest completeness and split leakage, then make a small loader/annotation smoke check, acquire only an approved model artifact, and record CUDA/VRAM before an authorized bounded experiment. Current Phase 02–03 implementation uses only synthetic fixtures. No real data audit/export, model download, training or benchmark is claimed.

## Official sources

- [AIcrowd Food Recognition Benchmark 2022](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022), [challenge rules](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/challenge_rules), and [dataset files/access page](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/dataset_files).
- [AIcrowd official Round 2 launch post](https://discourse.aicrowd.com/t/round-2-launched/7395) for MyFoodRepo-v2.1 release counts.
- [FoodSeg103 project page](https://xiongweiwu.github.io/foodseg103.html) and [author repository](https://github.com/LARC-CMU-SMU/FoodSeg103-Benchmark-v1).
- [Recipe1M project page](https://im2recipe.csail.mit.edu/) for upstream image-source context.
- [Nutrition5k methodology/data repository](https://github.com/google-research-datasets/Nutrition5k).
- [Ultralytics YOLO26 docs](https://docs.ultralytics.com/models/yolo26/) and [repository licensing metadata](https://github.com/ultralytics/ultralytics/blob/main/pyproject.toml).
- [Albumentations license guide](https://albumentations.ai/docs/license/) and [2.0.9 licensing announcement](https://albumentations.ai/docs/releases/2.0.9).

Sources and bounded metadata reviewed 2026-12-06. FoodSeg103 HEAD timed out (15 seconds, no body). The AIcrowd data endpoint required sign-in. The YOLO26s asset metadata reported 20,422,725 bytes (HEAD only). Review current terms and release details again at acquisition time.
