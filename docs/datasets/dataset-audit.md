# Dataset audit status

Audit date: 2026-12-06. Scope was the Smart Scale workspace and its designated `.cache`; no sibling data folder or former repository was traversed. No real dataset, annotation archive, image corpus, or checkpoint is present in the inspected scope. No payload was downloaded or copied.

## Status

| Source | Published facts | Local audit | Gate |
|---|---|---|---|
| MyFoodRepo v2.1 | AIcrowd Round 2 post: 54,392 images, 100,256 annotations, 323 classes. Challenge rules contain a different 498-class figure. | NOT RUN: data files are login-gated and absent locally. No observed class counts, split counts, duplicates, or annotation completeness. | Access, exact release, image rights, and owner-supplied local root required. |
| FoodSeg103 | Author README: 7,118 images and 104 ingredient classes; project page describes an extension/combined set. | NOT RUN: no data files locally; archive HEAD timed out. No observed masks, label IDs, class frequencies, or pairs. | Reconcile release taxonomy and upstream image rights; owner-supplied local root required. |

## Reproducible audit contract

The local adapter in `training/dataset_preparation/` records source/version, stable source ID, safe relative path, actual dimensions, SHA-256, original and normalized split, related-group ID, normalized boxes, completeness, and provenance. `python -m training.dataset_preparation.cli audit --help` shows the explicit local COCO audit inputs. An audit excludes partial or unmapped labels, unreviewed semantic-mask candidate boxes, exact duplicate content, and groups crossing splits. It reports explicit issue codes and class/split counts. A bounded dHash candidate check is available for manual review and never merges samples. Fixture records are synthetic software tests only; they are not a substitute for source manifests or a real dataset audit.

No real export was run. `python -m training.dataset_preparation.cli export --help` describes the dry-run and export arguments. YOLO export requires reviewed complete boxes, a nonempty taxonomy, an explicit disk budget, and a new output directory outside the raw root. Output copying is deliberate and capacity checked. See [dataset access readiness](dataset-access-readiness.md) for transfer and rights gates.
