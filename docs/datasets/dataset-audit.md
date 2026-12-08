# Dataset audit status

Audit date: 2026-12-09. The user-authorized FoodSeg103 source was inspected in place at `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\FoodSeg103`. Raw shards remain untouched. Candidate output is ignored local data under `training/data/foodseg103-candidates`.

## Local audit

| Source | Observed result | Gate |
|---|---|---|
| FoodSeg103 | Four Parquet shards contain 7,118 rows: 4,983 train and 2,135 validation. All images and masks decoded; image/mask dimensions and `classes_on_image` matched after EXIF orientation; 103 food IDs occurred in both splits; no corrupt rows, unknown IDs, or exact image hashes crossing splits. Four images required EXIF normalization. | Benchmark/mirror declares Apache-2.0; upstream image rights remain unverified. Semantic masks do not define complete object instances. |
| MyFoodRepo v2.1 | No local folder or archive found at the proposed path. Published release is 54,392 images, 100,256 annotations, 323 classes. | AIcrowd file listing requires account access; exact archive size remains unknown. No transfer started. |

FoodSeg103 extraction produced 4,983 train and 2,135 validation image/mask pairs, 40,508 connected-component box candidates, four EXIF-normalized images, zero cross-split exact duplicates, and 1,267,311,640 output bytes. Every box is marked `reviewed=false`; every sample has `annotation_completeness=partial`. The candidate taxonomy has 103 one-to-one mappings and status `pending_cross_dataset_review`. The export contains no `data.yaml` or YOLO label directory and fails the training audit by design.

Candidate manifest SHA-256: `957a50e90e9bee287485a1a422508db7f84f4137b7b059b62fcee67df979655`.

## Reproducible audit path

`training/dataset_preparation/foodseg_parquet.py` streams local Parquet shards, verifies embedded image/mask pairing and split counts, normalizes EXIF orientation, calculates hashes, and writes review-only box candidates under an explicit disk budget. The CLI entry point is `foodseg-parquet-candidates`. Do not convert these candidates into training labels until manual box review, source-image rights review, final taxonomy approval, and complete-supervision checks pass.

The YOLO26s pretrained checkpoint is separately recorded in `models/pretrained/yolo26s.manifest.json`. No inference or training used this dataset or checkpoint.
