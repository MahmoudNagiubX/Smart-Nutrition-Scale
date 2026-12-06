# Software-first integration contracts

Status: Version 1 internal contracts are implemented for dataset records, frame preprocessing, detections, and acquisition observations. Meal fusion, persistence, API, and mobile behavior below are requirements for later phases, not implemented product behavior.

## Dataset sample and taxonomy

`training.dataset_preparation.contracts.SampleRecord` represents one source image. Keep its source/release, source sample ID, relative original path, original split, dimensions, image SHA-256, related-image group, annotation completeness, verified-negative state, and annotation provenance together. `source_split` retains the publisher's split when a derived split is used. Raw files are immutable; derived manifests and exports are new outputs. A sample with incomplete, unknown, or unreviewed annotations is not eligible for the training harness. A negative sample requires explicit verification and an empty annotation list.

`Taxonomy` has a version, a stable canonical `food_id` for each class, a display name, and explicit `(source, source_class_id) -> food_id` mappings. Export class indices are assigned by sorting the pinned `food_id` values. Mapping changes require a new taxonomy version and regenerated manifests/exports. A food detection label is not a brand, recipe, preparation state, or nutrient record.

Each exported manifest row pins image and annotation hashes, split, taxonomy version, review/completeness state, and source provenance. Dataset audit and deduplication groups are checked before export. Semantic-mask connected components remain partial candidate boxes until manually reviewed; the current training harness only accepts complete reviewed `source_bbox` annotations.

## Frame and detection

The host decoder accepts a bounded `FramePacket` containing frame/device/session/event IDs, monotonic sequence, timezone-aware `captured_at`, receiver monotonic time, explicit encoding and dimensions, and immutable payload bytes. It returns a BGR `uint8` image after byte and dimension checks. `FreshnessGuard` rejects duplicate, out-of-order, and stale frames within bounded per-stream state.

`ProcessingResult` carries validity/rejection reason, selected provisional profile, before/after image-quality proxies, a source-coordinate transform, frame/event IDs, capture time, configuration SHA-256, and host processing duration. Processing crops only the configured ROI and does not resize the image. Quality thresholds and host timing do not establish camera latency, optical suitability, or improved detector accuracy.

`Detector.detect(processed_frame) -> Sequence[Detection]` consumes a valid BGR result. A `Detection` contains `canonical_food_id`, `bbox_xyxy` in the original frame's pixel coordinates, confidence score, `frame_id`, and timezone-aware `captured_at`. The local YOLO adapter requires an explicitly trusted local checkpoint, SHA-256, exact runtime version, and taxonomy class-name map; missing runtime or weights raise `ModelUnavailableError`. Tests use isolated fixtures and are not production fallback behavior.

## Measurement, meal events, and nutrition

The current `WeightObservation` is a transport-independent acquisition record with signed `calibrated_grams`, stability, calibration/tare status and version, device boot/sequence, and host receipt time. A future production fusion event must use stable readings from the real load cell. Calculate and preserve a signed `delta_grams = after_grams - before_grams`; a removal may be negative. Never estimate mass from image area. If a change cannot be assigned safely, preserve it as unresolved mass for review instead of forcing a food attribution.

Each future meal event should carry a unique event ID, session ID, authenticated user/device ownership, monotonic state revision, event time, before/after weight observation references, frame references, signed mass delta, optional canonical food ID, attribution/review state, and provenance. Enforce idempotency on event ID and compare-and-set against the expected state revision so retries cannot double-count an addition. Keep pending and committed state distinct. A correction or replay must not silently rewrite the source observations.

Nutrition records are source-backed values per 100 g, with a source record ID/version, food/preparation qualifiers, retrieval or verification date, units, and provenance. Each nutrient value may be `null` when unknown; missing values are never represented as zero. Do not infer brand, recipe, edible portion, or preparation from a generic detector label. Save-meal totals use only committed meal state and the measured mass source, with incomplete estimates clearly retained for review.

Synthetic signed scale readings are allowed only in tests or explicitly labeled demos. Keep fixture adapters outside production paths; never write fixture events to a real diary or count them in acceptance metrics.

## Next coherent batches

1. **Data and model baseline:** after owner confirms exact local dataset roots, access and image rights, audit original splits, deduplicate, review taxonomy/labels and export a small reproducible set. Separately confirm a trusted local checkpoint, compatible installed runtime, license terms, storage and CUDA smoke evidence before any approved training/evaluation run. Until then, real-data audit, export, inference, accuracy and training remain NOT RUN.
2. **Temporal vision and sensor fusion:** implement fresh-frame consensus, stable signed weight deltas, uncertainty and conservation rules; use deterministic fixture devices in tests only. Build the local FastAPI/SQLite vertical slice only in its separately authorized phase, with ownership, transactions, idempotency, revisions and reconnect recovery.
3. **Mobile integration:** after the design export and licensing are reviewed and the API contract is implemented, build the Flutter Crimson Editorial experience against authoritative backend state. Fixture/demo mode must be visibly labeled and kept out of production diary data.
4. **Deferred physical qualification:** identify the actual boards, optics, scale and mount; the owner performs Arduino IDE compile/upload/operation. Validate camera modes, focus, field of view, lighting, capture freshness, scale calibration/repeatability and end-to-end behavior on hardware. Use those measurements for later domain adaptation and qualification.

## Inputs still required

- Exact local dataset release roots, access approval, release-specific terms, source-image rights, attribution and permitted use; none are present in this workspace.
- A reviewed canonical taxonomy and provenance for each retained class.
- A trusted local pretrained checkpoint and checksum, a compatible already-installed detector runtime/version, and model/code licensing review. No checkpoint or Ultralytics package is present; no dependency transfer is authorized.
- Actual camera/controller/load-cell/optics identity and physical evidence. Phase 01-R2 remains DEFERRED.
- The design export/archive and its license, authoritative USDA/product-label records for later nutrition work, and the instructor rubric/research materials for academic delivery.

No backend or Flutter project, production nutrient catalog, detector training, firmware operation, physical measurement, or dependency download is part of this contract package.
