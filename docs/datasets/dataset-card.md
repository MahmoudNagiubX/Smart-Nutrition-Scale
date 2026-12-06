# Dataset card: planned computer-vision sources

**Status:** Source candidates only; no dataset payloads are present or locally audited. Published counts below are external statements, not this project's measurements.

## Intended use

The plan selects MyFoodRepo v2.1 for public food-object annotations and FoodSeg103 for possible semantic-mask-derived candidate supervision. Neither source is approved for automatic download, redistribution, or training until exact release terms, image rights, annotation semantics, and split provenance are reviewed. Nutrition5k remains methodology only, not a default training source.

## Source statements and unresolved points

- AIcrowd's Round 2 launch post reports 54,392 images, 100,256 instance-segmentation annotations, and 323 classes for MyFoodRepo-v2.1. AIcrowd challenge rules also state 498 classes. The dataset-files URL redirects to sign-in. Exact artifact IDs, split files, transfer bytes, checksums, attribution and third-party image restrictions remain unknown.
- The FoodSeg103 author README reports 7,118 images and 104 ingredient classes. The project page describes a FoodSeg154 extension and combined data, so the exact subset/class-count conventions must be verified against source files. The code repository's Apache-2.0 license does not grant rights to every source image; upstream Recipe1M/Recipe1M+ terms need review. Archive size and checksum are unknown.
- The YOLO26s candidate weight file is not a dataset. Official v8.4.0 asset metadata reported 20,422,725 bytes. No local weights/checkpoint or checksum was found. Weight and Ultralytics licensing/deployment implications remain under review.

## Data processing and limitations

Raw source files must remain unchanged. Every derivative must preserve source release, source ID, split, content hash, label provenance, mapping version, related-group/deduplication state, and inclusion/exclusion reason. Exact duplicate hashes and group leakage are audited before split use. Near-duplicate visual review remains a later data-dependent gate.

Semantic-mask connected components produce candidate bounding boxes only. Touching same-class objects can merge, occlusion/ignore semantics can be release-specific, and a semantic mask does not prove instance separation. Such candidates remain partial and unreviewed until inspected; the exporter refuses them by default.

## Privacy and distribution

No personal local roots are written into tracked manifests. Dataset payloads and exports are excluded by `.gitignore`. No source images, labels, weights, or derived dataset payloads are committed. Redistribution and publication require separate rights review.

See [audit status](dataset-audit.md), [label mapping](label-mapping.md), and [access readiness](dataset-access-readiness.md).
