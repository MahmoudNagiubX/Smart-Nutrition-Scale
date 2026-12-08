# Software-first integration contracts

Status: Version 1 internal contracts are implemented for dataset records, frame preprocessing, detections, acquisition observations, fixture-tested meal fusion, and SQLite persistence. The Phase 05/06A service boundary below is the local domain implementation; fixture behavior remains isolated from production-mode databases. Authenticated HTTP and mobile clients are not implemented.

## Dataset sample and taxonomy

`training.dataset_preparation.contracts.SampleRecord` represents one source image. Keep its source/release, source sample ID, relative original path, original split, dimensions, image SHA-256, related-image group, annotation completeness, verified-negative state, and annotation provenance together. `source_split` retains the publisher's split when a derived split is used. Raw files are immutable; derived manifests and exports are new outputs. A sample with incomplete, unknown, or unreviewed annotations is not eligible for the training harness. A negative sample requires explicit verification and an empty annotation list.

`Taxonomy` has a version, a stable canonical `food_id` for each class, a display name, and explicit `(source, source_class_id) -> food_id` mappings. Export class indices are assigned by sorting the pinned `food_id` values. Mapping changes require a new taxonomy version and regenerated manifests/exports. A food detection label is not a brand, recipe, preparation state, or nutrient record.

Each exported manifest row pins image and annotation hashes, split, taxonomy version, review/completeness state, and source provenance. Dataset audit and deduplication groups are checked before export. Semantic-mask connected components remain partial candidate boxes until manually reviewed; the current training harness only accepts complete reviewed `source_bbox` annotations.

## Frame and detection

The host decoder accepts a bounded `FramePacket` containing frame/device/session/event IDs, monotonic sequence, timezone-aware `captured_at`, receiver monotonic time, explicit encoding and dimensions, and immutable payload bytes. JPEG/PNG, RGB24/BGR24, and explicitly ordered RGB565 encodings decode to BGR `uint8` after byte and dimension checks. `FreshnessGuard` rejects duplicate, out-of-order, and stale frames within bounded per-stream state. `FrameSource` and `ScaleSource` protocols expose explicit open/read/close/health operations; the file-camera and fixture-scale sources are deterministic, and the optional USB camera is not opened unless explicitly configured and opened. The scale serial adapter remains deferred.

`ProcessingResult` carries validity/rejection reason, selected provisional profile, before/after image-quality proxies, a source-coordinate transform, frame/event IDs, capture time, configuration SHA-256, and host processing duration. Processing crops only the configured ROI and does not resize the image. Quality thresholds and host timing do not establish camera latency, optical suitability, or improved detector accuracy.

`Detector.detect(processed_frame) -> Sequence[Detection]` consumes a valid BGR result. A `Detection` contains `canonical_food_id`, `bbox_xyxy` in the original frame's pixel coordinates, confidence score, `frame_id`, and timezone-aware `captured_at`. The local YOLO adapter requires an explicitly trusted local checkpoint, SHA-256, exact runtime version, and taxonomy class-name map; missing runtime or weights raise `ModelUnavailableError`. Tests use isolated fixtures and are not production fallback behavior.

## Measurement, meal events, and nutrition

The current `WeightObservation` is a transport-independent acquisition record with signed `calibrated_grams`, stability, calibration/tare status and version, device boot/sequence, and host receipt time. A future production fusion event must use stable readings from the real load cell. Calculate and preserve a signed `delta_grams = after_grams - before_grams`; a removal may be negative. Never estimate mass from image area. If a change cannot be assigned safely, preserve it as unresolved mass for review instead of forcing a food attribution.

Meal events carry a unique event ID, session ID, owner/device association, monotonic state revision, event time, before/after weight observations, frame references, signed mass delta, optional canonical food ID, attribution/review state, and provenance. The local service enforces idempotency and expected revisions so retries cannot double-count an addition. Pending and committed state are distinct. A correction or replay does not silently rewrite the source observations.

Nutrition records are source-backed values per 100 g, with a source record ID/version, food/preparation qualifiers, retrieval or verification date, units, and provenance. Each nutrient value may be `null` when unknown; missing values are never represented as zero. Do not infer brand, recipe, edible portion, or preparation from a generic detector label. Save-meal totals use only committed meal state and the measured mass source, with incomplete estimates clearly retained for review.

Synthetic signed scale readings are allowed only in tests or explicitly labeled demos. Keep fixture adapters outside production paths; never write fixture events to a real diary or count them in acceptance metrics.

## Phase 05/06A meal and SQLite service boundary

This is a local domain contract, not an HTTP API. `MealService` opens one database in exactly one `source_mode` (`fixture` or `production`); a database opened in the other mode is rejected. Fixture databases, principals, events, and saved meals cannot be read through a production service. The service uses trusted user/device IDs only; password authentication is outside this work package.

The typed input records reuse `computer_vision.acquisition.contracts.WeightObservation` (calibrated grams, stable/calibration/tare status, device boot and sequence, timezone-aware host time) and `computer_vision.detection.contracts.Detection` (canonical food ID, source-coordinate box, score, frame ID and capture time). `DetectionFrame` groups detections from one camera frame and adds camera/boot/sequence, dimensions, quality status, and explicit source mode. `MealObservation` carries the user, scale device, session, event and idempotency IDs, expected revision, mode, before weight, the stable readings captured during the pending scan, after weight, and before/after detection frames. All records in a request must agree on IDs, mode, calibration, ordering, and fresh sequences. At least two independent accepted frames per side and two stable capture readings are required. Same-class spatial tracks use IoU consensus; box count alone never decides attribution.

The public service signatures are:

```python
register_user(user_id: str) -> None
register_device(user_id: str, device_id: str) -> None
register_taxonomy(version: str, food_ids: Sequence[str], *, source_mode: SourceMode, reviewed_by: str | None = None, reviewed_at: datetime | None = None) -> None
import_nutrition_record(record: NutritionRecord, *, evidence_verified: bool) -> None
start_session(user_id: str, device_id: str, session_id: str, *, source_mode: SourceMode, idempotency_key: str, started_at: datetime, taxonomy_version: str | None = None) -> MealSnapshot
acknowledge_tare(user_id: str, session_id: str, *, event_id: str, idempotency_key: str, expected_revision: int, weight: WeightObservation, empty_plate_verified: bool, tare_acknowledged: bool) -> MealSnapshot
apply_observation(observation: MealObservation) -> MealSnapshot
invalidate_session(user_id: str, session_id: str, *, event_id: str, idempotency_key: str, expected_revision: int, reason: str, occurred_at: datetime) -> MealSnapshot
resolve_event(user_id: str, session_id: str, event_id: str, food_id: str, *, resolution_id: str, idempotency_key: str, expected_revision: int, resolved_at: datetime) -> MealSnapshot
save_meal(user_id: str, session_id: str, *, save_id: str, idempotency_key: str, expected_revision: int, saved_at: datetime, timezone_name: str) -> SavedMeal
edit_meal(user_id: str, meal_id: str, ingredients_g: Mapping[str, Decimal], *, correction_id: str, idempotency_key: str, expected_revision: int, edited_at: datetime) -> SavedMeal
delete_meal(user_id: str, meal_id: str, *, deletion_id: str, idempotency_key: str, expected_revision: int, deleted_at: datetime) -> SavedMeal
snapshot(user_id: str, session_id: str) -> MealSnapshot
event_history(user_id: str, session_id: str) -> tuple[MealEventSnapshot, ...]
daily_totals(user_id: str, local_day: date, timezone_name: str) -> DailyTotals
```

Every mutation is transactional and uses an idempotency key plus expected revision. Replaying identical content returns the object's current persisted state without applying the effect again; reusing a key with different content or an out-of-date revision is a conflict. `start_session` binds the session to an owned device. Tare requires explicit empty-plate verification and acknowledgement plus a valid-calibration, stable, tared zero reading. Capture requires a stable baseline equal to the saved net mass, same device boot/calibration, increasing sequences and timestamps, accepted fresh frames, and no material weight drift while capturing. Ambiguous deltas remain signed and unresolved until reviewed. One confirmed category may aggregate repeated additions; removals never underflow an ingredient. Conservation is `net_mass_g = sum(attributed_mass_g) + unresolved_mass_g` in integer milligrams.

Production sessions require an explicitly reviewed taxonomy version and production-mode evidence. A production nutrition record requires verified source, record ID, and version; an unavailable record remains null and makes nutrition incomplete. Nutrient snapshots are immutable when a meal is saved. A saved meal may retain unresolved mass only within the configured tolerance, and any nonzero unresolved mass marks its nutrition estimate incomplete. Daily totals include saved meals only and calculate the requested local-day interval using UTC, a fixed UTC offset, or an IANA timezone when its rules are available locally. This Windows environment has no `tzdata`, so IANA names cannot resolve offline here; only UTC/fixed-offset behavior was tested. They retain partial nutrient sums and coverage without converting missing values to zero. No USDA catalog or production taxonomy is bundled by this contract.

Fixture event example (values are illustrative and are not device or food evidence):

```json
{
  "schema_version": 1,
  "source_mode": "fixture",
  "event_id": "event-strawberry-001",
  "idempotency_key": "event-strawberry-001",
  "user_id": "fixture-user",
  "device_id": "fixture-scale",
  "session_id": "fixture-session",
  "expected_revision": 2,
  "before_weight": {
    "schema_version": 1, "device_id": "fixture-scale", "boot_id": "boot-a", "sequence": 2,
    "device_monotonic_ms": 1000, "raw_counts": 0, "filtered_counts": 0.0,
    "host_received_at": "2026-12-06T10:00:01Z", "calibrated_grams": 0.0,
    "stability_state": "stable", "calibration_status": "valid",
    "calibration_version": "fixture-cal-v1", "tare_status": "tared", "status": "ok", "error": null
  },
  "capture_weights": [
    {"schema_version": 1, "device_id": "fixture-scale", "boot_id": "boot-a", "sequence": 3, "device_monotonic_ms": 1500, "raw_counts": 10000, "filtered_counts": 10000.0, "host_received_at": "2026-12-06T10:00:02Z", "calibrated_grams": 100.0, "stability_state": "stable", "calibration_status": "valid", "calibration_version": "fixture-cal-v1", "tare_status": "tared", "status": "ok", "error": null},
    {"schema_version": 1, "device_id": "fixture-scale", "boot_id": "boot-a", "sequence": 4, "device_monotonic_ms": 2000, "raw_counts": 10000, "filtered_counts": 10000.0, "host_received_at": "2026-12-06T10:00:02.5Z", "calibrated_grams": 100.0, "stability_state": "stable", "calibration_status": "valid", "calibration_version": "fixture-cal-v1", "tare_status": "tared", "status": "ok", "error": null}
  ],
  "after_weight": {
    "schema_version": 1, "device_id": "fixture-scale", "boot_id": "boot-a", "sequence": 5,
    "device_monotonic_ms": 2500, "raw_counts": 10000, "filtered_counts": 10000.0,
    "host_received_at": "2026-12-06T10:00:03Z", "calibrated_grams": 100.0,
    "stability_state": "stable", "calibration_status": "valid",
    "calibration_version": "fixture-cal-v1", "tare_status": "tared", "status": "ok", "error": null
  },
  "before_frames": [
    {"camera_id": "fixture-camera", "boot_id": "cam-a", "sequence": 1, "frame_id": "cam-a:1", "captured_at": "2026-12-06T10:00:01.1Z", "width": 200, "height": 200, "quality_status": "accepted", "source_mode": "fixture", "detections": []},
    {"camera_id": "fixture-camera", "boot_id": "cam-a", "sequence": 2, "frame_id": "cam-a:2", "captured_at": "2026-12-06T10:00:01.2Z", "width": 200, "height": 200, "quality_status": "accepted", "source_mode": "fixture", "detections": []}
  ],
  "after_frames": [
    {"camera_id": "fixture-camera", "boot_id": "cam-a", "sequence": 3, "frame_id": "cam-a:3", "captured_at": "2026-12-06T10:00:02.6Z", "width": 200, "height": 200, "quality_status": "accepted", "source_mode": "fixture", "detections": [{"canonical_food_id": "strawberry_raw", "bbox_xyxy": [20, 15, 80, 75], "score": 0.9, "frame_id": "cam-a:3", "captured_at": "2026-12-06T10:00:02.6Z"}]},
    {"camera_id": "fixture-camera", "boot_id": "cam-a", "sequence": 4, "frame_id": "cam-a:4", "captured_at": "2026-12-06T10:00:02.7Z", "width": 200, "height": 200, "quality_status": "accepted", "source_mode": "fixture", "detections": [{"canonical_food_id": "strawberry_raw", "bbox_xyxy": [21, 15, 81, 75], "score": 0.9, "frame_id": "cam-a:4", "captured_at": "2026-12-06T10:00:02.7Z"}]}
  ]
}
```

No FastAPI/OpenAPI contract or Flutter client is implemented. The active `venv` lacks FastAPI, Pydantic, HTTPX, Uvicorn, and Starlette; no app or dependency restore was attempted. The following is a proposed mapping for review only, not a generated OpenAPI schema or running server. The adapter must take `user_id` from an authenticated principal and ignore any caller-supplied owner ID; the domain service itself currently accepts trusted test/principal IDs.

| HTTP operation | Request shape | Domain/status |
|---|---|---|
| `GET /api/v1/health` | No body; response reports host, scale, camera and `mode` independently. Device values may be `unknown` or `not_configured`. | Adapter only; no fabricated hardware state. |
| `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout` | Registration/login accept credentials; login returns an opaque expiring token. | Authentication/token storage is not implemented or selected. |
| `POST /api/v1/sessions` | `{device_id, source_mode, taxonomy_version, started_at, idempotency_key}` | Maps to `start_session`; owner comes from the authenticated principal. |
| `GET /api/v1/sessions/current` | No body. | Adapter selects the principal's active session and calls `snapshot`; active-session lookup is not yet exposed by the domain API. |
| `POST /api/v1/sessions/{session_id}/tare` | `{event_id, idempotency_key, expected_revision, weight, empty_plate_verified, tare_acknowledged}` | Maps to `acknowledge_tare`; returns the authoritative `MealSnapshot`. |
| `POST /api/v1/sessions/{session_id}/observations` | `{event_id, idempotency_key, expected_revision, source_mode, device_id, before_weight, capture_weights, after_weight, before_frames, after_frames}` | Maps to `apply_observation`; returns the authoritative `MealSnapshot`. |
| `POST /api/v1/sessions/{session_id}/events/{event_id}/resolution` | `{food_id, resolution_id, idempotency_key, expected_revision, resolved_at}` | Maps to `resolve_event`; returns the revised snapshot. |
| `POST /api/v1/sessions/{session_id}/save` | `{save_id, idempotency_key, expected_revision, saved_at, timezone_name}` | Maps to `save_meal`; returns the saved meal with ingredient/nutrient provenance and incomplete status. |
| `GET /api/v1/sessions/{session_id}/events` | No body. | Maps to `event_history`, scoped to the authenticated owner. |
| `GET /api/v1/diary/daily?local_day=YYYY-MM-DD&timezone=<zone-or-offset>` | `timezone` is `UTC`, an IANA zone, or a fixed offset such as `+02:00`. | Maps to `daily_totals`; saved meals only. IANA zones need a local timezone database, absent from the current environment. A paged saved-meal history query is still needed for a diary list. |
| `PATCH /api/v1/meals/{meal_id}` | `{correction_id, idempotency_key, expected_revision, edited_at, ingredients_g}` | Maps to `edit_meal`; owner derived from authentication. |
| `DELETE /api/v1/meals/{meal_id}` | `{deletion_id, idempotency_key, expected_revision, deleted_at}` | Maps to `delete_meal`; owner derived from authentication. |
| `WS /api/v1/ws/sessions/{session_id}` | Authenticated connection; on reconnect sends the latest snapshot/revision before ordered updates. | WebSocket transport, authentication and reconnect handling are not implemented. |

Proposed error bodies are `{code, message, current_revision?}`: validation errors map to 422, idempotency/revision conflicts to 409, authentication to 401, and cross-owner resources to 404. A fixture server, if later built, must use an explicitly configured fixture database and persistent demo label; it cannot open a production database. Do not claim OpenAPI output until the adapter imports and its contract tests pass. Flutter remains deferred because the authenticated API contract and licensed design export are unavailable; no `flutter pub get` or package restore was run.

## Next coherent batches

1. **Data and model baseline:** after owner confirms exact local dataset roots, access and image rights, audit original splits, deduplicate, review taxonomy/labels and export a small reproducible set. Separately confirm a trusted local checkpoint, compatible installed runtime, license terms, storage and CUDA smoke evidence before any approved training/evaluation run. Until then, real-data audit, export, inference, accuracy and training remain NOT RUN.
2. **Temporal vision, sensor fusion, and local persistence:** the fixture-tested SQLite domain service now enforces fresh-frame IoU consensus, stable signed weight deltas, unresolved-mass conservation, ownership, transactions, idempotency and revisions. Next, qualify a thin authenticated FastAPI adapter only if its runtime is already installed and an auth contract is reviewed; otherwise keep this service local-only.
3. **Mobile integration:** after an authenticated API contract and the design export/licensing are reviewed, assess Flutter against the already available toolchain without restoring packages. The current workspace has no mobile app and no verified API dependency set. Fixture/demo mode must remain visibly labeled and outside production diary data.
4. **Deferred physical qualification:** identify the actual boards, optics, scale and mount; the owner performs Arduino IDE compile/upload/operation. Validate camera modes, focus, field of view, lighting, capture freshness, scale calibration/repeatability and end-to-end behavior on hardware. Use those measurements for later domain adaptation and qualification.

## Inputs still required

- Exact local dataset release roots, access approval, release-specific terms, source-image rights, attribution and permitted use; none are present in this workspace.
- A reviewed canonical taxonomy and provenance for each retained class.
- A trusted local pretrained checkpoint and checksum, a compatible already-installed detector runtime/version, and model/code licensing review. No checkpoint or Ultralytics package is present; no dependency transfer is authorized.
- Actual camera/controller/load-cell/optics identity and physical evidence. Phase 01-R2 remains DEFERRED.
- The design export/archive and its license, authoritative USDA/product-label records for later nutrition work, and the instructor rubric/research materials for academic delivery.

The local Python domain/SQLite backend is implemented and fixture-tested, but there is no authenticated API or Flutter project, production nutrient catalog, detector training, firmware operation, physical measurement, or dependency download in this batch.
