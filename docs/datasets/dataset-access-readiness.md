# Dataset access and provenance readiness

Audit date: 2026-12-06. No dataset account was created; no dataset or model weights were downloaded; no local dataset roots were traversed; no files were copied or processed. Published counts below are publisher statements, not local file audits.

## Proposed Phase 02 manifest

Preserve one row per source asset with: source and release, original image ID, original split, content SHA-256, annotation and label provenance/version, class mapping version, image/mask file hashes, license and attribution record, source-image rights status, conversion version, deduplication group, and inclusion/exclusion reason. Keep original splits immutable. Before training, audit exact duplicates and near-duplicates across splits, verify mask/image pairing and label mappings, and document why semantic masks are not automatically equivalent to object boxes. Do not invent final class taxonomy or local counts.

## Source readiness

| Source | Published source evidence | Access / rights limits | Current state |
|---|---|---|---|
| MyFoodRepo v2.1 / Food Recognition Benchmark 2022 | AIcrowd challenge publishes 54,392 train images, 100,256 annotations and 323 classes. | Dataset-files endpoint redirected to AIcrowd login. Challenge rules cite CC BY 4.0; confirm exact release files, attribution, third-party image/source restrictions and current terms before retrieval or redistribution. No public archive size or hash manifest was verified from the login-gated endpoint. Published class/image counts were not independently audited. | **Access blocked pending owner account/terms review; no download or storage estimate.** |
| FoodSeg103 | Project page and author repository publish 7,118 images and annotations for 103 classes. The repository code uses Apache-2.0. | Dataset instructions point to Recipe1M/Recipe1M+ sourced images; project-code license does not establish rights to every source image. Source dataset terms/access and redistribution restrictions need item-level review. No archive size/checksum was verified and no archive retrieved. | **Metadata reviewed; data rights, source provenance and storage size unresolved.** |
| Nutrition5k | Google Research repository describes a nutrition dataset and methodology. | Methodological reference only in this phase; not selected as another default vision dataset. Its access, use and source terms would require review if later proposed. | **No data access or download.** |

## Phase 02–04 dependency and compute plan

The current Ultralytics repository and YOLO26 documentation identify AGPL-3.0 and an Enterprise option; exact code, model-weight terms, intended deployment and project license compatibility need review before installation or model acquisition. The project's current license is not selected. Albumentations' official license guide distinguishes archived `albumentations==2.0.8` under MIT from maintained `albumentationsx>=2.3.2`, under AGPL-3.0-only or commercial terms. Do not select a package based only on its import name; pin and review the exact distribution and notices. No YOLO or augmentation dependency was installed.

Once data rights and optical feasibility are established, first measure manifest completeness and split leakage, then make a small loader/annotation smoke check, acquire only an approved model artifact, and record CUDA/VRAM before an authorized bounded experiment. No data work, model download, or training is part of this phase.

## Official sources

- [AIcrowd Food Recognition Benchmark 2022](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022), [challenge rules](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/challenge_rules), and [dataset files/access page](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/dataset_files).
- [FoodSeg103 project page](https://xiongweiwu.github.io/foodseg103.html) and [author repository](https://github.com/LARC-CMU-SMU/FoodSeg103-Benchmark-v1).
- [Recipe1M project page](https://im2recipe.csail.mit.edu/) for upstream image-source context.
- [Nutrition5k methodology/data repository](https://github.com/google-research-datasets/Nutrition5k).
- [Ultralytics YOLO26 docs](https://docs.ultralytics.com/models/yolo26/) and [repository licensing metadata](https://github.com/ultralytics/ultralytics/blob/main/pyproject.toml).
- [Albumentations license guide](https://albumentations.ai/docs/license/) and [2.0.9 licensing announcement](https://albumentations.ai/docs/releases/2.0.9).

Sources reviewed 2026-12-06. Review exact terms again at acquisition time; website terms and access flows can change.
