# Dataset audit status

Source audit: 2026-12-09; local candidate QA and visual review: 2026-12-10. The owner-authorized FoodSeg103 source was inspected in place at `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\FoodSeg103`. Raw shards remain untouched. Candidate output is ignored local data under `training/data/foodseg103-candidates`.

## Local audit

| Source | Observed result | Gate |
|---|---|---|
| FoodSeg103 | Four Parquet shards contain 7,118 rows: 4,983 train and 2,135 validation. All images and masks decoded; image/mask dimensions and `classes_on_image` matched after EXIF orientation; 103 food IDs occurred in both splits; no corrupt rows, unknown IDs, or exact image hashes crossing splits. Four images required EXIF normalization. | Owner confirmed use is approved for this project on 2026-12-10. Recipe1M registration/access evidence was not independently verified, and the benchmark code license does not establish redistribution rights for source images. Semantic masks do not define complete object instances. |
| MyFoodRepo v2.1 | No local folder or archive found at the proposed path. Published release is 54,392 images, 100,256 annotations, 323 classes. | AIcrowd file listing requires account access; exact archive size remains unknown. No transfer started. |

FoodSeg103 extraction produced 4,983 train and 2,135 validation image/mask pairs, 40,508 connected-component box candidates, four EXIF-normalized images, zero cross-split exact duplicates, and 1,267,311,640 output bytes. Every box is marked `reviewed=false`; every sample has `annotation_completeness=partial`. The candidate taxonomy has 103 one-to-one mappings and status `pending_cross_dataset_review`. The export contains no `data.yaml` or YOLO label directory and fails the training audit by design.

Candidate manifest SHA-256: `957a50e90e9bee287485a1a422508db7f84f4137b7b059b62fcee67df979655`.

## Candidate annotation QA — 2026-12-10

The new local-only `foodseg-candidate-qa` command re-hashed and decoded every exported image/mask pair: 7,118 samples, 1,211,599,145 image bytes, and 44,002,198 mask bytes. Mask class IDs matched the manifest for all samples, and every candidate box exactly matched recomputed 8-connected component geometry (zero mismatch samples). All rows remain partial and unreviewed in the source export. The audit found 40,508 semantic connected components; 19,929 components cover under 5% of their image. A connected component is not a verified food instance.

Seventy examples were visually reviewed across the 12 best-supported candidate classes, train/validation splits, and component-count strata. The contact sheets show mixed dishes with incomplete class/instance supervision and fragmented or merged regions. All 70 remain excluded from detector training; no labels or `data.yaml` were written. Local review packet: `.cache/foodseg103-candidate-qa-20261210` (ignored by Git). The 7,118-row source remains not training-ready.

## Reproducible audit path

`training/dataset_preparation/foodseg_parquet.py` streams local Parquet shards, verifies embedded image/mask pairing and split counts, normalizes EXIF orientation, calculates hashes, and writes review-only box candidates under an explicit disk budget. The new `foodseg-candidate-qa` command checks the existing export and writes a stratified visual packet without promoting labels. Do not convert these candidates into training labels until the source registration/access basis, final taxonomy, and complete detection supervision are established.

Rights references: [FoodSeg103 benchmark](https://github.com/LARC-CMU-SMU/FoodSeg103-Benchmark-v1); [Recipe1M PyTorch access instructions](https://github.com/torralba-lab/im2recipe-Pytorch). Owner project-use approval is recorded above; local registration/access evidence and redistribution rights remain separate.

The YOLO26s pretrained checkpoint is separately recorded in `models/pretrained/yolo26s.manifest.json`. No inference or training used this dataset or checkpoint.
