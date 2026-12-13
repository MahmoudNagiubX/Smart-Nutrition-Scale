# Published model handoff contract

Status: strict published-manifest contract implemented; no production-qualified published model is configured. A separate owner-approved, local-only assisted-demo profile is pinned in `computer_vision/detection/food_demo_model.json` and is not a published production handoff.

`backend/model_handoff.py` accepts only an owner-pinned manifest under a configured trusted root. It validates local metadata and a read-only checkpoint snapshot. It does not search for weights, contact a model registry, or deserialize a checkpoint during manifest validation.

## Required manifest fields

The v1 JSON manifest contains exactly these logical fields:

```json
{
  "schema_version": 1,
  "model_id": "food-model-83-r1",
  "architecture": "yolo26s",
  "checkpoint_path": "C:/SmartNutri/models/published/food-model-83-r1/snapshot-<sha256>.pt",
  "checkpoint_sha256": "<64 lowercase hex characters>",
  "runtime_compatibility": {
    "python": "<exact version>",
    "ultralytics": "<exact version>",
    "torch": "<exact version>"
  },
  "taxonomy": {
    "version": "<reviewed taxonomy ID>",
    "sha256": "<approved taxonomy file hash>",
    "classes": [
      {"class_id": 0, "class_name": "Apple", "canonical_food_id": "apple"}
    ]
  },
  "input": {
    "size": 640,
    "preprocessing_profile": "<profile ID>",
    "preprocessing_config_sha256": "<64 lowercase hex characters>"
  },
  "thresholds": {
    "confidence": 0.35,
    "unknown_rejection": {
      "policy": "unassigned_below_minimum_confidence",
      "minimum_confidence": 0.35
    }
  },
  "training_data_manifest_sha256": "<64 lowercase hex characters>",
  "evaluation": {
    "status": "passed",
    "report_sha256": "<64 lowercase hex characters>"
  },
  "publication": {
    "status": "published",
    "immutable_snapshot": true,
    "published_at": "2026-12-11T10:00:00Z"
  }
}
```

The ordered class list must use contiguous IDs starting at zero. The manifest digest and taxonomy digest are separately pinned in local application configuration; neither is accepted from a mobile request. The checkpoint must be beneath the configured root, named `snapshot-<checkpoint_sha256>.pt`, and read-only. Mutable `best.pt` and `last.pt` aliases are rejected.

## Loading boundary

`load_published_model_manifest` checks the manifest pin, taxonomy pin, exact installed Python/Ultralytics/PyTorch versions, evaluation/publication state, class order, preprocessing profile, thresholds, and checkpoint hash. It rejects symlink/junction traversal and files outside the trusted root. A failed or missing handoff leaves production readiness at `model_not_ready`.

`build_local_yolo_detector` is a separate deserialization step. It requires explicit checkpoint approval and an idle scan state, then eagerly loads the existing lazy YOLO adapter so first inference cannot deserialize during an active scan. Do not enable this call until the owner-reviewed model, taxonomy, runtime, and manifest pins are available. Do not use the COCO diagnostic checkpoint as a food detector.

`build_approved_assisted_demo_detector` is a separate fixed-profile path for the explicitly owner-approved local demo. It pins the checkpoint/profile/evaluation/runtime and the 14-class scope, requires a runtime approval flag before deserialization, and still requires user confirmation of detections. It records held-out limitations and zero reviewed production nutrition links; it cannot be treated as a production handoff.

Training data rights and model provenance still require their own review; hashes identify artifacts but do not establish redistribution rights or food accuracy.
