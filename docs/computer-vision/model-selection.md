# SmartNutri demo model

## Current local default and fallback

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

## YOLOv8m Open Images V7 alternative

The official YOLOv8m Open Images V7 checkpoint is stored locally at `.cache/models/yolov8m-oiv7.pt`; it is not included in Git. It is 52,732,835 bytes, SHA-256 `21ffa3718c577ac23e708e4c0544c49a20682efa03914d5f816166b54e8fd3fe`, and the checkpoint metadata reports 601 classes, 26,204,299 parameters, and task `detect`. Source: [official pinned release](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8m-oiv7.pt). The publisher lists AGPL-3.0. The local profile maps only ten exact Open Images names to existing nutrition-reviewed IDs: Apple, Banana, Bread, Carrot, Cucumber, Egg (Food), French fries, Orange, Potato, and Tomato. Unsupported categories and generic Food/Fruit/Snack labels are excluded. YOLOv8 uses its standard class-aware NMS path; no YOLO26 head switch is applied.

The candidate is wired behind `START_SMART_NUTRITION.ps1 -DetectorProfile yolov8m-oiv7`, but remains gated until the profile is explicitly marked selected after physical evaluation. The startup default and current fallback remain `yolo26s-fixed14`.

All 15 user-specified Open Images class IDs were checked against the loaded checkpoint's `model.names`:

| Open Images ID | Checkpoint name | Nutrition-backed runtime mapping |
|---:|---|---|
| 10 | Apple | Yes |
| 21 | Banana | Yes |
| 39 | Bell pepper | No |
| 65 | Bread | Yes |
| 92 | Carrot | Yes |
| 105 | Cheese | No |
| 132 | Cookie | No |
| 146 | Cucumber | Yes |
| 178 | Egg (Food) | Yes |
| 207 | French fries | Yes |
| 226 | Grape | No |
| 356 | Orange | Yes |
| 404 | Potato | Yes |
| 496 | Strawberry | No |
| 540 | Tomato | Yes |

The five `No` classes are present in the checkpoint vocabulary but have no corresponding reviewed record in the current fixed-14 nutrition catalog, so this candidate ignores them.

### Preliminary physical comparison — tomato

Two distinct owner-positioned tomato frames were captured from explicit OpenCV index 0 / DirectShow at 1920×1080 (requested MJPG, received YUY2; reported 30 FPS). Both models received the same source frames and the same provisional weighing-surface ROI. The frames and adapter report are local ignored evidence under `outputs/oiv7-physical-tomato-20261213T214008Z/`.

| Frame | Candidate | Result at confidence 0.25 | Result at confidence 0.15 |
|---|---|---|---|
| Tomato 1 | Custom YOLO26s | No mapped detection | No mapped detection |
| Tomato 1 | YOLOv8m OIV7 | Incorrectly labels the tomato as apple (0.279) | apple (0.279) and tomato (0.198) overlap |
| Tomato 2 | Custom YOLO26s | No mapped detection | No mapped detection |
| Tomato 2 | YOLOv8m OIV7 | Incorrectly labels the tomato as apple (0.259) | apple (0.259) |

On full-frame input, neither model produced a mapped-food detection at confidence 0.15 or above. An earlier forced-Tomato-only diagnostic produced isolated Tomato scores of 0.283 and 0.225, but that diagnostic hides competing food labels and does not represent the runtime whitelist. The actual whitelist path therefore does not correctly recognize these two tomato captures at the starting confidence 0.25. Warm inference after model load was approximately 20–34 ms per frame; first-call numbers include model loading and are not comparable latency measurements.

Because 640 input was insufficient, both models were also checked at 960 on these same frames. At confidence 0.25, YOLOv8m OIV7 still labeled frame 1 as apple (0.442) and missed frame 2; YOLO26s still missed both. After one excluded warmup, the 960-pixel median over ten calls was 22.57 ms for YOLO26s and 41.34 ms for OIV7. Peak PyTorch CUDA allocation was 147,930,112 bytes and 355,563,520 bytes respectively. Higher resolution did not correct the food identity and roughly doubled OIV7 latency.

An illumination ablation used the same ROI at 640. The production adaptive pipeline selected `mild_blur` on frame 1 and `low_light` on frame 2 (ROI luminance mean 145.27 / 91.77; dark-pixel fraction 0.1491 / 0.3598). On the untouched ROI at confidence 0.25, OIV7 returned apple 0.282 on frame 1 and no mapped label on frame 2. The adaptive path returned apple 0.279 / 0.259. A diagnostic additive brightness offset of +20 on the ROI returned Tomato 0.359 / 0.534 on both frames; YOLO26s still returned no mapped food. This is a promising two-frame result, but no empty-surface or other-food inputs have been tested with the offset, so it remains diagnostic-only and is not enabled in the profile.

These two frames are a preliminary failure analysis, not a model-selection or acceptance result. Empty-surface controls, other foods, repeated additions, and the broader five-frame-per-food comparison remain incomplete. Do not switch the runtime default based on this evidence. Annotated images and raw captures are local ignored artifacts; no camera-generalization claim is made.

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
- Both checkpoint licenses are listed as AGPL-3.0. Review the applicable model/code terms before external distribution; this note is not a legal determination.
- The checkpoint, dataset, training history, and recovery snapshots remain local and are not staged in Git.
- Keep unsupported-food rejection and manual correction available. No supported-food detections do not prove that the plate is empty.
