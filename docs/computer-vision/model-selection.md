# SmartNutri demo model

## Selected local candidate

The main API uses the preserved MyFoodRepo v2.1 YOLO26s checkpoint described by [`food_demo_model.json`](../../computer_vision/detection/food_demo_model.json). The manifest pins the model hash, Ultralytics version, taxonomy and the validation-selected inference options. The local checkpoint remains at:

`.cache/training-recovery/demo-preserved-20261212-222110/baseline-v24/best.pt`

SHA-256: `9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71`.

The model retains its 83-class head but emits only this 14-food demo allowlist:

| Model class ID | Food |
|---:|---|
| 1 | apple |
| 5 | banana |
| 53 | orange |
| 75 | tomato |
| 27 | cucumber |
| 19 | carrot |
| 60 | potato |
| 64 | salad leaf |
| 30 | egg |
| 12 | bread |
| 81 | yogurt |
| 63 | rice |
| 23 | French fries |
| 0 | almonds |

The request-time model profile uses image size 640, one-to-many inference with class-aware NMS, IoU 0.7, and confidence 0.2922089695930481. The additional p80 threshold candidate remains validation-only and is not loaded by the main API.

## Measured limits

On selection validation, the selected 14-class configuration measured 79.96% precision and 39.69% recall at its release threshold. Validation threshold selection reached 80.00% micro precision at 39.79% recall. This does not meet the 50% recall goal at 80% precision. See [overnight recall sprint results](../evaluation/overnight-recall-sprint-results.md) for matched candidate comparisons and the full evaluation context.

One API integration smoke submitted a 401x400 selection-validation JPEG and returned `myfoodrepo-v2.1:rice` at score 0.912. This checks profile loading, request validation, inference, and canonical ID mapping; it is not an accuracy result. There is no fresh held-out evaluation of the final 14-food operating point or physical camera/plate qualification.

## Main API integration

`backend.api.main` loads the pinned local profile and injects the detector into the production FastAPI app. The checkpoint hash and taxonomy mapping are checked at app startup; Ultralytics loads lazily on first inference. The authenticated `POST /api/v1/detections` route accepts one raw JPEG or PNG up to 4 MiB, applies frame-quality and duplicate/sequence checks, and returns detections in source-image coordinates. Flutter's typed API client exposes `detectFrame()` for captured image bytes; the current Scan screen does not open or submit camera frames. Inference does not store the image, create a meal event, confirm an empty plate, or use the scale.

Run the local service from PowerShell with:

```powershell
& .\venv\Scripts\python.exe -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

Health reports `detector: local_checkpoint_available` when the pinned local checkpoint is configured. Camera and scale remain `not_configured`; production tare and observations continue to return `503 source_unavailable` until trusted acquisition is wired and verified. The production nutrition database is not provisioned. The 20-food reference catalog includes all 14 IDs, but it must be imported into the intended production database before catalog lookups or nutrition totals are populated.

## Runtime and preservation

- Runtime: Ultralytics 8.4.230 with the existing local PyTorch/CUDA environment; no dependency change was needed for integration.
- Model license is listed as AGPL-3.0. Review the applicable model/code terms before external distribution; this note is not a legal determination.
- The checkpoint, dataset, training history, and recovery snapshots remain local and are not staged in Git.
- Keep unsupported-food rejection and manual correction available. No supported-food detections do not prove that the plate is empty.
