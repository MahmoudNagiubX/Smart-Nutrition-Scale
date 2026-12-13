# SmartNutri overnight recall sprint results

**Date:** 2026-12-13

**Status:** Completed with limitations. The approved 83-class checkpoint remains the fallback; no release or application configuration was changed.

## Model decision

For the demo, retain the food-trained YOLO26s checkpoint at `.cache/training-recovery/demo-preserved-20261212-222110/baseline-v24/best.pt` (SHA-256 `9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71`). Use its existing 14-class filter and one-to-many detection head with class-aware NMS at 640 pixels. The existing run profile at `runs/food-detection/demo-final-comparison/selected-inference.json` remains at confidence `0.2922089695930481`; it was not changed.

The best selection-validation threshold under the explicit micro-precision constraint is `0.2921133041381836`. It is saved separately as `runs/food-detection/overnight-recall-evaluation-20261213/fixed14-matched/p80-candidate-profile.json` (SHA-256 `A1ACB81CF93414E1B0841D1F128F558C35F8FB8217C7DE7C3B4B2E900CC95C5B`), marked selection-validation-only and not deployed. It records 640 input, one-to-many with NMS, IoU `0.70`, class-aware suppression, and `max_det=300`. This gives exactly 80% precision, but only 39.79% recall. The small threshold difference from the current profile adds one true positive and no false positives on this validation set. Treat the result as a tuned candidate, not a generalization claim.

The challenger checkpoint was not selected. The fixed14 performance does not support fully automatic meal recording without user confirmation, and an independently fresh evaluation and physical acceptance run remain necessary.

## Training and preservation

- The bounded 83-class challenger used the preserved food-trained checkpoint with a fresh optimizer, not pretrained generic weights or `resume=True`. It kept the original data, taxonomy and splits; used 640 pixels, batch 15, AMP, MuSGD, `lr0=0.001`, cosine decay and patience 5.
- It stopped after 7 of 10 epochs under early stopping. Best was epoch 2: precision `0.49637`, recall `0.41776`, mAP50 `0.44068`, mAP50–95 `0.28383`. The run took `5,696.38 s` (1 h 34 min 56 s) with no OOM or training error. It did not improve the fixed14 selection-validation result.
- Main run: `runs/food-detection/overnight-recall-finetune-20261213/weights/`. Verified backup: `.cache/training-recovery/overnight-recall-sprint-20261213/challenger-final-20261213-0552/weights/`. The run and backup checkpoint hashes match: `best.pt` SHA-256 `adec49dca4c22346ec97ea7dbd86d24e24b8e2eb97629bafc74b782a4c20cc1c`; `last.pt` SHA-256 `3061f8cd31603ddbca2063b7ea940e61adce6d2824148fd0c539bba9f3ba7b29`.
- Full-data 83-class training stages total 79 completed epochs in the current budget accounting: baseline 60, refinement 11, one full-data pilot epoch, and challenger 7. The refinement's displayed epoch 12 had no completed validation row and is not counted. The earlier partial-data pipeline smoke is not a full-data epoch. No trainer is left active.
- The original checkpoint, the refinement, the challenger, optimizer-capable training artifacts, histories, and caches remain preserved. No dataset, environment, dependency, app-worktree, camera, or release-profile changes were made.

## Matched fixed14 validation comparison

All rows below use the same 2,944 selection-validation images and matching image/annotation hashes, the same fixed class IDs `[1, 5, 53, 75, 27, 19, 60, 64, 30, 12, 81, 63, 23, 0]`, IoU 0.50 matching and deduplicated ground truth (965 instances). The untouched held-out split was not used.

| Candidate at maximum recall with precision ≥80% | Confidence | P | R | F1 | mAP50 / mAP50–95 | TP / FP / FN |
|---|---:|---:|---:|---:|---:|---:|
| Preserved baseline, one-to-many + NMS | 0.292113 | 0.8000 | 0.3979 | 0.5315 | 0.5127 / 0.3007 | 384 / 96 / 581 |
| Challenger, one-to-many + NMS | 0.388602 | 0.8027 | 0.3668 | 0.5036 | 0.5105 / 0.2964 | 354 / 87 / 611 |
| Preserved baseline, one-to-one end-to-end | 0.394253 | 0.8022 | 0.3782 | 0.5141 | 0.5260 / 0.3140 | 365 / 90 / 600 |

The one-to-many head recovers 19 more objects than one-to-one at the 80% precision boundary; one-to-one has higher mAP. For the sprint's precision-constrained recall objective, retain one-to-many + NMS. YOLO26 supports both heads; the installed Ultralytics 8.4.230 implementation was evaluated locally, and its behavior is described in the [official end-to-end detection guide](https://docs.ultralytics.com/guides/end2end-detection/).

Baseline selection-validation trade-offs are: at precision floors 70%, 75%, 80%, 85% and 90%, the best measured recalls are 46.74%, 43.52%, 39.79%, 34.51% and 19.38%. At recall floors 40%, 50% and 60%, the best measured precisions are 79.42%, 64.40% and 38.63%. Best balanced F1 is `0.5633` at P `0.6440`, R `0.5005`. Thus the target of both ≥80% precision and ≥50% recall was not achieved. Regularized class-specific confidence thresholds did not improve the global threshold on this validation set, so none were retained.

At the 80% point, the baseline has macro precision `0.7495` and macro recall `0.4006`; it accepts 480 predictions, or `0.0326` false positives per image. 423/804 images with a fixed14 ground-truth item receive a prediction (52.6%). Among the 2,140 images whose source annotations contain only out-of-scope classes, 43 receive a fixed14 prediction (2.0%). This is only an unsupported-annotation proxy, not a measured unknown-food or non-food rejection rate. The 96 false positives comprise 15 class confusions, 27 localization errors, 4 combined classification/localization errors, 2 duplicates, and 48 background/no-match errors. The model misses 581 of 965 fixed14 instances.

| Food (original model class ID) | Validation GT | Precision | Recall |
|---|---:|---:|---:|
| Almonds (0) | 26 | 0.714 | 0.577 |
| Apple (1) | 122 | 0.908 | 0.648 |
| Banana (5) | 72 | 0.900 | 0.625 |
| Orange (53) | 29 | 0.818 | 0.621 |
| Tomato (75) | 105 | 0.800 | 0.190 |
| Cucumber (27) | 36 | 0.667 | 0.278 |
| Carrot (19) | 91 | 0.690 | 0.220 |
| Potato (60) | 40 | 0.667 | 0.150 |
| Salad greens (64) | 123 | 0.761 | 0.675 |
| Egg (30) | 93 | 0.886 | 0.333 |
| Bread (12) | 112 | 0.600 | 0.080 |
| Yogurt (81) | 23 | 0.500 | 0.130 |
| Rice (63) | 63 | 0.774 | 0.381 |
| Chips/fries (23) | 30 | 0.808 | 0.700 |

Main error priorities are low recall for bread, yogurt, potato, tomato and carrot; moderate localization/classification/background errors; then out-of-scope false acceptance, which requires a truly labeled unknown/non-food evaluation set to quantify. This validation set does not contain lighting, occlusion or scene-complexity annotations sufficient to attribute errors to those causes.

## Resolution and small-food coverage

The same-checkpoint 768-pixel pass matched all 2,944 current validation identities, image hashes and annotation hashes. At ≥80% precision it reached P `0.8021`, R `0.3907`, F1 `0.5254`, mAP50 `0.5067`, mAP50–95 `0.2920`; recorded host prediction throughput was 45.71 images/s versus 56.63 at 640. Peak CUDA allocation/reservation was 4.19/5.12 GB at 768 versus 2.94/3.66 GB for the 640 batch-4 evaluation. It did not improve quality and was slower. Keep 640. No 800/960 pass or test-time augmentation was justified.

| Candidate food | Local source / active model | Train support; selection-val support | Evidence and decision |
|---|---|---|---|
| Strawberries | Source 100141; model class 72 | 381 annotations / 370 images; 39 / 33 | Existing head AP50 `0.6861`, AP50–95 `0.4842`. Exploratory 16-food filter: P `0.870`, R `0.513` at its global 80% point. Promising, but no nutrition-catalog mapping is present; do not add to demo profile. |
| Generic nuts | Source 101121; model class 51 | 283 / 258; 29 / 29 | Existing head AP50 `0.8441`, AP50–95 `0.5888`. Exploratory 16-food result P `0.947`, R `0.621`. Generic nuts cannot safely stand for peanut/almond nutrition; no catalog mapping, so not integrated. |
| Grapes | Source 100171; no active head | Raw source train 299 / 295; active selection validation unavailable | One invalid source box in train; strict 83-class export omitted images containing this unmapped category. No trained model support. |
| Dates | Source 100140; no active head | Raw source train 109 / 103; active selection validation unavailable | One invalid source box; no trained support. |
| Biscuits | Source 101201; no active head | Raw source train 295 / 287; active selection validation unavailable | Three invalid boxes and two exact duplicate rows in source training labels; no trained support. Exact cracker category is absent from the source taxonomy. |
| Peanuts | Source 101187; no peanut-specific head | Raw source train 127 / 120; active selection validation unavailable | Three exact duplicate rows; generic nuts is not an accurate peanut-only mapping. |
| Black olives | Source 100196; model class 9 | 131 / 126; 8 / 7 | AP50 `0.3289`, AP50–95 `0.2571`; too little validation support for expansion. Green olives (100195) have raw train 252 / 251 but no active validation support. |
| Cheese pieces | Cheese n.s. 101302, hard 101305, soft 101306, feta 101190 | Respectively 373/367 and 32/32; 422/408 and 47/45; 175/167 and 13/13; 95/92 and 9/9 | Existing AP50 values are respectively `0.0492`, `0.3782`, `0.0948`, `0.1172`; do not merge distinct cheese types. Only feta has a matching small-food nutrition catalog entry. |

Counts are prepared annotations / distinct images when an active class exists; “raw source” counts are not qualified prepared support. Raw-source checks found invalid boxes/duplicate rows for strawberries (1/6), grapes (1/0), black olives (1/0), dates (1/0), biscuits (3/2), peanuts (0/3), and generic nuts (4/5). The active loader removes exact duplicate labels, and preparation excludes invalid geometry; this does not establish that every source image is completely annotated. Representative source images were visually reviewed; a full manual box-overlay audit was not performed. No new class, catalog mapping, nutrition equivalence, or image illustration was fabricated. No relevant food image assets were found in the mobile workspace.

## Artifacts, tests and remaining limits

- Fixed14 comparison, threshold curves, confusion/error breakdown and per-class analysis: `runs/food-detection/overnight-recall-evaluation-20261213/fixed14-matched/`.
- Head-mode comparison (same baseline checkpoint; corrected provenance): `runs/food-detection/overnight-recall-evaluation-20261213/fixed14-head-comparison/`.
- 640/768 matched comparison: `runs/food-detection/overnight-recall-evaluation-20261213/fixed14-resolution-comparison/resolution-comparison.json`.
- Dataset manifest SHA-256: `7782bcc089ae0f2198521fb13ffff3675eeaf7d8ff3989c20b2e3c8a76e9fdaa`; data YAML SHA-256: `b16d32cce0d4aac20f2a46ca65cb0145b3dbbc973952e4ce09498fbe2aa597ad`; taxonomy SHA-256: `005333e5d78a13fa359e3017bc1edc0a895ccaf86ea2d16d6a653f62492df6c1`.
- Fresh focused regressions: `.\venv\Scripts\python.exe -B -m pytest -q tests/computer_vision/test_preprocessing.py tests/backend/test_scan_pipeline.py tests/training/test_training_harness.py tests/datasets/test_myfoodrepo_v24.py` — **56 passed**.
- The physical test matrix is prepared at `docs/evaluation/overnight-recall-physical-test-matrix.md`; no camera capture, scale run or physical test was done. The old held-out result is historical and was not reused. No new untouched held-out result exists for this sprint.
- No hybrid pipeline, new taxonomy, two-tier acceptance policy, external data, 800/960 resolution, TTA or app integration change was added. Those were skipped because this bounded sprint did not provide evidence to justify expansion, and the test matrix awaits an owner-operated physical session.

## Reproduction pointers

Use the preserved local environment and the existing read-only evaluation configs under `.cache/training-recovery/overnight-recall-sprint-20261213/`. Compare only the named 2,944-image selection-validation split for threshold/head/resolution tuning. Do not use the candidate profile as a deployment release or report these tuned validation metrics as independent performance.
