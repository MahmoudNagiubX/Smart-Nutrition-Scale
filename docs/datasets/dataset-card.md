# Dataset card: planned computer-vision sources

**Status:** FoodSeg103 has been audited locally and exported to review-only candidates; MyFoodRepo v2.1 remains absent. No training-ready detection dataset is available.

## Intended use

The plan selects MyFoodRepo v2.1 for public food-object annotations and FoodSeg103 for possible semantic-mask-derived candidate supervision. Neither source is approved for automatic download, redistribution, or training until exact release terms, image rights, annotation semantics, and split provenance are reviewed. Nutrition5k remains methodology only, not a default training source.

## Source statements and unresolved points

- AIcrowd's Round 2 launch post reports 54,392 images, 100,256 annotations, and 323 classes for MyFoodRepo v2.1. The dataset-files page is account-gated; the local folder is absent and the archive size is unknown. Release-specific split, image rights, attribution, and third-party source restrictions remain unresolved.
- The local FoodSeg103 Parquet release contains 7,118 rows: 4,983 train and 2,135 validation. Image/mask pairs, class IDs, and split counts passed local integrity checks. The benchmark/mirror declares Apache-2.0, but that does not grant rights to each upstream image. Four EXIF-oriented images were normalized in the candidate export. Its 40,508 semantic-component boxes are explicitly partial and unreviewed.
- The YOLO26s pretrained checkpoint is local from pinned revision `4558807`, 20,422,725 bytes, SHA-256 `646f8bc3fe0a656803d95c294f7852321748cb29d13466a1af8862e2db384a1b`. Ultralytics 8.4.230 ran a single local COCO diagnostic image on CPU and CUDA; the result is not food accuracy. No fine-tuning has run because candidate labels are unreviewed and upstream image rights remain unresolved.

## Data processing and limitations

Raw source files must remain unchanged. Every derivative must preserve source release, source ID, split, content hash, label provenance, mapping version, related-group/deduplication state, and inclusion/exclusion reason. Exact duplicate hashes and group leakage are audited before split use. Near-duplicate visual review remains a later data-dependent gate.

Semantic-mask connected components produce candidate bounding boxes only. Touching same-class objects can merge, occlusion/ignore semantics can be release-specific, and a semantic mask does not prove instance separation. Such candidates remain partial and unreviewed until inspected; the exporter refuses them by default.

## Privacy and distribution

No personal local roots are written into tracked manifests. Dataset payloads and exports are excluded by `.gitignore`. No source images, labels, weights, or derived dataset payloads are committed. Redistribution and publication require separate rights review.

See [audit status](dataset-audit.md), [label mapping](label-mapping.md), and [access readiness](dataset-access-readiness.md).
