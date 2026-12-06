# SmartNutri V2.1 — Master Plan

**Date:** 2026-12-06  
**Project:** University Computer Vision and Artificial Intelligence project  
**Status:** Agreed engineering baseline; implementation and verification pending  
**Supersedes:** SmartNutri Master Plan V2.0  
**Design reference:** `SmartNutri — Crimson Editorial-project(2).zip` (Claude Design export, brand board v1.0, November 2026)  
**Target:** Low-cost RGB food recognition, incremental physical weighing, and an interactive mobile nutrition application.

> **Read this first.** This document is the single source of truth for all developers and AI agents working on SmartNutri. Inspect existing work before changing anything. Do not restart completed work, expand the scope independently, replace hardware, or silently change an agreed decision. The design archive is a visual reference, not executable production Flutter code. This document resolves conflicts between the design prototype and the agreed engineering behavior.

## 1. Project vision and requirements

SmartNutri combines digital image processing, custom fine-tuned computer vision, embedded weight sensing, temporal analysis, and nutrient computation. An overhead camera recognizes food; a load cell measures actual mass; a laptop fuses these measurements; a smartphone controls the system and displays animated food illustrations, food names, measured masses, estimated energy and nutrients. The user can add several foods to the same plate, **one category per addition event**, and save a meal to their daily nutrition diary.

The mobile application is the main product, not a hardware-debugging interface. No physical tare button or display is required. The app detects when an empty plate is ready, offers a virtual Tare action, and shows live recognition and nutrition updates. Saved meals, not live drafts, determine daily intake.

### Engineering rules

- Research before implementation: review relevant published papers, official documentation, benchmark methodology, source code, and real developer reports. Compare approaches against actual project constraints; record sources, dates, trade-offs and decisions before major changes.
- Deep brainstorming before coding: anticipate hardware limitations, data quality, leakage, performance, integration, security, UX and failure modes. Choose established approaches where appropriate rather than performing expensive redundant experiments.
- Transfer learning first: use pretrained general vision weights and fine-tune our own food model. Deliver custom checkpoints, training scripts, configurations and evaluation. Do not simply call an off-the-shelf food recognition service. Random-weight training only if justified for a specific component; no mandatory scratch-training comparison.
- Quality over complexity: add an extra model or dependency only when a measured failure justifies it. Research cannot establish a guaranteed best model for our particular camera.
- No custom GC2145 training dataset: no mass collection, manual labeling, or hardware-specific fine-tuning based on newly captured food photos. Use public data, realistic synthetic camera degradation, and limited real-device acceptance trials only.
- Validate real hardware; never equate a public-data score with physical prototype performance. Image enhancements must be judged by detection performance, not visual attractiveness.
- Document decisions, work, tests, limitations and evidence on GitHub. Distinguish planned, implemented, tested and verified. Never fabricate metrics, screenshots, contributions or research results.

### Scope lock

| Included | Excluded by default |
|---|---|
| Single-food and sequential mixed-food recognition | Exact separation of simultaneous additions using one scale |
| Custom model fine-tuning and adaptive image processing | Mandatory scratch training, extra models without evidence |
| Camera and weight synchronization, temporal tracking | Image-only portion/mass estimation, depth cameras |
| Physical tare through the app; calibration and device settings | Physical tare button, OLED, physical touchscreen |
| Local inference, authentication, dashboard, diary, profile | Paid AI APIs, cloud dependence, new camera purchase |
| Animated vector food representation, real-time nutrient updates | Mandatory photo-first consumer UI, custom camera training data |
| Research, reproducible evaluation, full GitHub documentation | Medical-grade or guaranteed 100% nutrition accuracy |

## 2. Research foundation

| Reference | Role in SmartNutri | Reported evidence / limitation |
|---|---|---|
| Thames et al., [Nutrition5k, CVPR 2021](https://openaccess.thecvf.com/content/CVPR2021/html/Thames_Nutrition5k_Towards_Automatic_Nutritional_Understanding_of_Generic_Food_CVPR_2021_paper.html) | Primary research: incremental weighing, composition and nutrition ground truth | 5,066 dish configurations; incremental ingredient scans with weight labels. Their acquisition protocol is not proof of our automatic attribution accuracy. |
| [SCALEeat, Eng. Proc. 2026](https://doi.org/10.3390/engproc2026134083) | Physical scale, transfer learning, nutrient lookup and prototype testing | 25 classes; 97.33% held-out classification; 93.60% physical prototype recognition. These are literature results, not SmartNutri results. |
| Wu et al., [FoodSeg, ACM MM 2021](https://doi.org/10.1145/3474085.3475201) | Ingredient-level recognition and semantic segmentation annotations | FoodSeg103: 7,118 images; FoodSeg154 extension: 9,490 images and 154 ingredient categories. |
| [Automated Food Weight and Content Estimation: Phase 2](https://doi.org/10.3390/s26010076) | Detection and evaluation of food quantification | Reported detection mAP 0.873; weight errors 5.07% for rice and 3.75% for chicken in their tests. Our system uses direct mass instead of depth-based volume. |
| [Health to Eat, Sensors 2023](https://doi.org/10.3390/s23031656) | Related camera, HX711, load-cell integration | 50 food types and 30,800 reported samples; individual recognition results for four foods were 31–62%. Do not treat reported weight/nutrition results as proof of recognition accuracy. |
| [Food Recognition Benchmark, Frontiers in Nutrition 2022](https://doi.org/10.3389/fnut.2022.875143) | MyFoodRepo training foundation and food recognition difficulty | Broad real-world food detection/instance segmentation is challenging; compare matching tasks and metrics only. |
| [Rethinking Image Restoration for Object Detection, NeurIPS 2022](https://papers.neurips.cc/paper_files/paper/2022/hash/1cac8326ce3fbe79171db9754211530c-Abstract-Conference.html) | Task-oriented image enhancement | Better-looking restored images need not improve detector performance. |
| [Benchmarking Robustness in Object Detection](https://arxiv.org/abs/1907.07484) | Corruption robustness evaluation | Use controlled image degradations and matched comparisons. |
| [Image Enhancement Guided Object Detection in Visually Degraded Scenes](https://pubmed.ncbi.nlm.nih.gov/37220059/) | Additional task-aware enhancement reference | Evaluate utility for detection, not appearance alone. |

Dataset reference for Nutrition5k: <https://github.com/google-research-datasets/Nutrition5k>. Use its methodology, not as a third production training dataset. Reference implementation for related hardware/UI architecture: <https://github.com/mmm1712/AI-Food-Scale>. Do not reuse its calibration factor, model, or code without reviewing suitability and license.

**Research question:** How can adaptive digital image processing, robust fine-tuned computer vision, and incremental physical weight measurements improve the reliability of multi-food nutritional estimation using a low-cost RGB camera and mobile-controlled smart scale?

**Contribution:** A reproducible integration and evaluation of low-cost image acquisition, corruption-aware fine-tuning, task-oriented preprocessing, temporal food identification, measured incremental mass, and mobile nutrition tracking. Do not claim individual techniques are novel without a literature review. Confirm the instructor's required paper and rubric when supplied.

## 3. Hardware and mechanical specification

| Component | Specification / responsibility | Status |
|---|---|---|
| ESP32-S3 NanoCam | Likely Juxi N16R8 core + base board; 16 MB flash, 8 MB PSRAM; camera acquisition and local wireless transfer | Available; exact board revision and configuration to verify |
| GC2145 camera | 2 MP native 1600 × 1200, DVP, RGB565 capture; software JPEG if required | Available; operating resolution/focus not verified |
| ESP32-WROOM-32 | 38-pin board; HX711 acquisition, filtering, tare, calibration, optional LED control | Available |
| Load cell | 5 kg aluminum bar, four threaded mounting holes | Available; bracket mismatch unresolved |
| HX711 | HW-031 24-bit load-cell ADC/amplifier | Available |
| Enclosure | Existing white/red printed base, platform, camera stand, holder, covers | Available; mechanical fit to verify |
| Lens-to-plate distance | 11–14 cm; maximize practical height within existing design | Planned |
| Laptop | RTX 4050, 6 GB VRAM; training, inference and backend | Available |
| Smartphone | Complete mobile app | Available |
| OV7670 | 0.3 MP secondary camera visible in prior photos | Not selected; do not use as default |

Additional assembly items: controlled white LED ring/LEDs, diffuser, suitably rated regulated supply, wires/connectors/heat shrink, matching screws/washers/spacers, revised mount or adapter, rubber feet and removable food-safe plate. Verify actual LED type/current and supply requirements before purchase. Do not power a 5 V LED ring from the ESP32 3.3 V GPIO or rail. If using WS2812B, consider a suitable logic-level shifter, data resistor and bulk decoupling; these are conditional. Use shared reference ground as required; avoid backfeeding USB supplies.

### Weight controller

Initial assignment: HX711 DOUT GPIO32, SCK GPIO33 on the 38-pin ESP32. Verify module power configuration and ensure digital signals remain within ESP32 3.3 V limits. Do not assume load-cell wire colors without checking the wiring or datasheet. ESP32 firmware reads raw samples, calibrates, filters, detects stable values, transmits readings and executes confirmed tare/calibration commands. USB serial for bring-up, local Wi-Fi only when validated. Preserve existing working firmware and calibration storage (if present).

### Mounting

The load cell is larger than its printed mounting location. Measure length, width, height, hole-center positions and thread sizes before redesigning the bracket. Fixed end attaches to stationary base; live end attaches to weighing platform. Maintain clearance around sensing beam, and between moving platform and enclosure. Keep camera stand fixed to stationary base. Route wires with slack; no parasitic force path. Never drill or modify the metal load cell or clamp its sensing center. Do not remove factory protective coating. Total gross load including plate/platform must remain within rated capacity. Recalibrate only after final assembly. Check corner loading, mechanical repeatability and zero drift.

## 4. Camera engineering and reliability

The GC2145 remains the selected camera. Native 2 MP resolution is not a promise of reliable 2 MP transfer. Confirm exact NanoCam board revision, memory, pinout, GC2145 driver and stable firmware. Do not assume all ESP32-S3 GPIOs are exposed. Two existing controllers remain separate; no need to consolidate.

### Optical limits

Nominal horizontal field of view from prior NanoCam research: 49.5°. Verify physically; the exact lens focus distance is unknown. Assuming a rectilinear 4:3 full frame:

$$W=2d\tan(\theta_H/2),\quad H\approx 0.75W$$

| Distance | Approx. scene width | Approx. scene height |
|---:|---:|---:|
| 11 cm | 10.1 cm | 7.6 cm |
| 12 cm | 11.1 cm | 8.3 cm |
| 13 cm | 12.0 cm | 9.0 cm |
| 14 cm | 12.9 cm | 9.7 cm |

Tall foods are closer to the lens and have reduced field coverage. A 13 × 11 cm plate may not fit entirely. Verify actual coverage and focus with representative foods and a printed test pattern. Prefer 14 cm if mechanically possible. Define an observable active region and prevent registration of food placed outside it. Good diffuse white illumination, fixed exposure/white balance when supported, and mechanically stable mounting are first-line improvements. If focus is unsuitable, inspect whether the lens is safely adjustable or alter mounting geometry; do not force a glued lens. Software cannot restore information that was never captured.

### Acquisition and known issues

Use event-triggered still snapshots (before and after stable weight events) instead of demanding continuous high-resolution streaming. Capture 3–5 fresh frames only when useful and supported by latency. Verify supported resolutions progressively: QVGA 320×240, VGA 640×480, SVGA 800×600, XGA 1024×768, SXGA 1280×1024, UXGA 1600×1200. Do not force unsupported modes. Select highest *useful and stable* output, not highest nominal resolution.

| Risk | Mitigation / verification |
|---|---|
| No native JPEG sensor output | Verified RGB565 capture and software JPEG encoding; inspect byte order and color conversion |
| Corrupted RGB565 frames / partial images | Check PSRAM, buffers, DMA, sensor timing/XCLK, ribbon, power; validate every received frame; fall back to stable resolution |
| Low throughput / memory pressure | Bounded frame buffers, release every buffer, avoid concurrent snapshot/stream requests if unsupported; use event-based capture |
| Compression | Highest stable JPEG quality; compare actual recognition impact |
| Stale, duplicate or malformed images | Capture IDs, timestamps, dimensions, decoder validation, sequence checking, bounded retries |
| Wi-Fi failure | Local HTTP client timeouts, reconnection and health checks; never commit food from stale data |
| Noise / exposure / color | Diffused illumination, controlled settings, calibrated conditional processing |
| Defocus / out-of-view items | Optical tests and recapture/reject; not blind sharpening |

Juxi troubleshooting previously identified corruption under one VGA RGB565 configuration and a QVGA fallback in its robotics setup. This is a risk lead, not a universal resolution limit or a verified failure on our unit. Check official documentation and current community reports at bring-up, recording board revision, firmware version, reproduction and fix.

References to recheck at implementation:
- [NanoCam hardware specification](https://wiki.juxitech.com/tutorials/accessories/esp32-nanocam/ESP32-NanoCam-Hardware-Spec)
- [NanoCam camera basics](https://wiki.juxitech.com/tutorials/accessories/esp32-nanocam/Ch03-Camera-Basics)
- [NanoCam troubleshooting](https://wiki.juxitech.com/tutorials/robot-arms/so-arm101/SO-ARM101-NanoCam-Troubleshooting)
- [Espressif esp32-camera](https://github.com/espressif/esp32-camera)
- Developer leads: <https://github.com/78/xiaozhi-esp32/issues/1530>, <https://github.com/esphome/ESPHome/issues/16926>, <https://github.com/espressif/esp32-camera/issues/867>. Verify applicability rather than blindly copying patches.

## 5. Dataset strategy — two public datasets only

| Dataset | Published counts | Role |
|---|---|---|
| [MyFoodRepo v2.1](https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/dataset_files) | 54,392 training images, 100,256 annotations, 323 categories | Primary real-world food detection dataset; COCO format, object annotations and masks |
| [FoodSeg103](https://xiongweiwu.github.io/foodseg103.html) | 7,118 images, 103 ingredients; 4,983 train / 2,135 evaluation | Ingredient diversity and supplementary detection annotations derived from semantic masks when appropriate |

Published training pool before audit: **59,375 images**. Not a verified count of unique, usable examples. The aim is 50,000+ relevant training images where data allows, not 50,000 food classes. No third public CV dataset by default; no custom camera dataset. FoodSeg154 is a possible extension only after documented evidence and approval. USDA is a nutritional reference database, not a CV training dataset.

### Audit and reproducibility

1. Verify access, versions, checksums, licenses, attribution and redistribution conditions. MyFoodRepo's published benchmark license must be checked for the downloaded files; FoodSeg source-image terms also matter.
2. Inspect dimensions, image validity, class names, frequency, annotation completeness and background categories. Verify food candidates actually exist: fruit, vegetables, snacks/chips, chocolate, biscuits, nuts, bakery and common visible ingredients. No guaranteed brand recognition.
3. Create canonical taxonomy and mapping with source IDs, preparation qualifiers, annotation provenance, nutrition mapping and illustration keys. Target 50–100 reliably supported food categories initially; adjust only based on audit/validation and document scope. Unmapped foreground objects must not silently become background negatives.
4. Convert semantic masks cautiously: connected regions can contain multiple touching instances; do not falsely create precise instance masks or boxes. Inspect converted boxes and use only valid supervision. Avoid incomplete annotations introducing false negatives.
5. Deduplicate exact and near-duplicate images across sources and splits. Preserve official evaluation sets, group related photos and avoid leakage. Reserve validation for thresholds and preprocessing selection; final test remains untouched. Keep manifest of source, split, canonical labels, checksum and conversion version.
6. Handle class imbalance using measured class coverage, appropriate sampling/augmentation, and per-class evaluation. Do not use synthetic duplication to misrepresent dataset size.
7. Use held-out non-target food classes and negative examples where available to evaluate unknown rejection and empty/irrelevant input. Do not assume a detector recognizes every unknown class.

No new GC2145 food-photo collection, manual annotation or camera-data fine-tuning. Limited real-camera trials are strictly operational validation, not a training-data requirement. Use the actual hardware acceptance outcomes to identify blockers; do not promise generalization from synthetic augmentation alone.

## 6. Camera-aware training augmentation

Use Ultralytics and Albumentations with annotation-safe transforms. Maintain a mix of clean and realistically degraded images, not every corruption on every sample. Select ranges from camera observations and validation; the following are initial candidates, not fixed optimal settings.

| Degradation / transform | Purpose |
|---|---|
| Downsample to plausible QVGA/VGA or other stable capture modes, then resize | Simulate lost spatial detail |
| Gaussian blur (initial 3×3 or 5×5), mild motion blur | Defocus and movement |
| Gaussian/ISO-like noise, RGB565 quantization | Sensor noise and reduced color precision |
| JPEG quality roughly 55–95 | Compression artifacts |
| Gamma, brightness/contrast roughly ±20%, conservative hue/saturation, color temperature | Exposure and white balance variation |
| Mild vignetting, shadows | Uneven illumination |
| Overhead rotations, scale/crop, moderate occlusion | Camera geometry and mixed-food placement |

Transform boxes/masks consistently with geometry; photometric transforms preserve alignment. Do not destroy class identity. Record seed, transform versions, probability, severity and data split. Create deterministic clean and corrupted validation/test benchmarks (resolution, blur, noise, low contrast, color shifts, compression and plausible combinations). Tune only on validation. Report performance by degradation and severity, including clean-data trade-offs.

## 7. Model and training specification

**Primary:** YOLO26s object detector, `yolo26s.pt`, pretrained general detection weights then food-specific fine-tuning. YOLO11s is fallback if compatibility, licensing or demonstrated performance constraints warrant a documented change. The architecture choice is a locked starting candidate based on earlier benchmark research, not a verified optimal food model.

Official docs: <https://docs.ultralytics.com/models/yolo26/>. Train with PyTorch/Ultralytics on RTX 4050 6 GB, CUDA and AMP. Initial input 640×640; batch set by VRAM smoke test. Initial epoch cap 100 with early stopping; choose optimizer, LR schedule, freeze/unfreeze policy, augmentation and checkpoint selection using validated defaults/research. Do not launch multiple expensive full training runs without a specific hypothesis.

Training workflow: verify datasets and environment → small train/inference smoke test → fine-tune → monitor losses and validation detection metrics → inspect per-class errors and confusion → targeted improvements if justified → calibrate acceptance/rejection → final independent benchmark → versioned model manifest and checkpoint.

Record architecture, weights source, dependencies, CUDA/GPU, dataset manifest, seed, augmentation, batch, image size, optimizer, LR, epochs, early stopping, metrics, checkpoint hash and run logs. Preserve prior SegFormer-B2 and Nutrition5k EfficientNet-B2 regression experiments; do not require them in the new production pipeline. EfficientNet-B2 may be added only if validated fine-grained errors justify a second classifier. No depth model or nutrition regression by default. The objective is accurate food identity and localization; mass and nutrition are calculated separately.

## 8. Digital image processing — first-class engineering layer

Implement modular OpenCV functions with typed configuration, unit tests and deterministic outputs. Preserve original frames for optional developer diagnostics. Select processing based on measurable quality and downstream detection impact, not a fixed chain of every filter.

```mermaid
flowchart TD
  A[GC2145 capture] --> B[Integrity and freshness]
  B --> C[Decode and color representation]
  C --> D[Optional geometric correction and fixed ROI]
  D --> E[Quality assessment]
  E --> F{Recoverable?}
  F -->|No| G[Reject or recapture]
  F -->|Yes| H[Conditional denoise, color, exposure, contrast, sharpening]
  H --> I[Recheck quality and prepare model input]
  I --> J[Custom YOLO detection]
  J --> K[Temporal matching and consensus]
  K --> L[Weight fusion and meal state]
```

### 8.1 Frame integrity and decoding

Check HTTP response, capture ID, capture time, dimensions, content length where relevant, valid decode, black/corrupt frames, and duplicate/stale frames. Reject invalid observations. Decode JPEG; convert RGB565 if raw frames are supported; avoid RGB/BGR swaps and double conversion. Retain metadata with every frame. Never treat a repeated stale frame as consensus.

### 8.2 Geometry and ROI

If warranted, use a printed chessboard/calibration pattern and OpenCV intrinsics/distortion correction; enable only when measured benefit outweighs crop/resampling. Camera remains fixed. Define static ROI of observable weighing surface, excluding enclosure and background. Optional plate-boundary detection only if robust. Do not crop valid food or claim full coverage if the physical geometry is insufficient.

### 8.3 Quality assessment

For luminance image $I$ with $N$ pixels:

$$B=\operatorname{Var}(\nabla^2 I),\quad \mu=\frac{1}{N}\sum_p I(p),\quad \sigma=\sqrt{\frac{1}{N}\sum_p(I(p)-\mu)^2}$$

Compute Laplacian variance (blur indicator), luminance histogram, mean, contrast, dark/saturated pixel fractions, clipping and noise indicators. Smooth foods naturally have fewer edges; thresholds depend on resolution, content and ROI. Use validation-driven thresholds, not universal blur values. Categorize valid/acceptable, recoverable, recapture required, invalid. Reject severe defocus, severe clipping, corrupt/stale frames. Recheck after enhancement. If no usable frame, do not commit.

### 8.4 Conditional noise reduction

Evaluate Gaussian smoothing for mild noise, median for isolated impulse noise, bilateral for edge-preserving reduction, and colored non-local means for visibly noisy frames. Avoid stacking all filters, destroying texture or increasing latency. Select method and strength via detection evaluation.

### 8.5 Color and illumination correction

Controlled neutral lighting is primary. Prefer neutral-reference calibration and bounded channel gains. Gray-world is a candidate, but strongly colored foods can bias it. Keep food colors plausible. Use luminance adjustment, mild gamma or background illumination correction for recoverable exposure differences:

$$I_{out}=255(I_{in}/255)^\gamma$$

Fully clipped highlights or missing shadow detail cannot be restored. Do not invent textures.

### 8.6 Contrast and sharpening

Use CLAHE on a luminance channel (e.g. LAB L) when beneficial, initial clip limit ~2.0, grid ~8×8. Avoid independent RGB histogram equalization, excessive local contrast, amplified noise. Conditional conservative unsharp masking for mild blur:

$$I_{sharp}=I+k(I-G_\sigma(I))$$

Laplacian sharpening is an alternative candidate. Evaluate small strengths, avoid halos and ringing. Severe defocus must trigger recapture/rejection rather than artificial detail.

### 8.7 Resolution and model input

Preserve highest stable useful source resolution. Use appropriate interpolation (area for downsampling, linear/bicubic for necessary enlargement), aspect-preserving letterbox and correct color/normalization. Do not double-normalize or double-letterbox if framework handles it. Upscaling cannot create real optical information. AI super-resolution is not default: it may hallucinate details, cost time and harm detection.

### 8.8 Processing profiles

| Profile | Processing |
|---|---|
| Standard | Integrity, decode, ROI, model-compatible preparation only |
| Low light | Bounded denoise, gamma, optional CLAHE |
| Noisy | Selected edge-preserving denoise, optional contrast correction |
| Mild blur | Conservative sharpening only if recoverable, then recheck |
| Invalid | Reject, bounded recapture, clear failure if unsuccessful |

Profile thresholds and ranges are candidates until evaluated. Compare minimal preprocessing vs individual enhancement vs combined/adaptive profiles on the **same trained detector** and matched held-out data. Select using precision/recall, mAP, false positives/negatives, coverage, confidence calibration, recognition stability and latency. No separate expensive neural model merely to compare filters. Include regressions in reporting. Ensure selected training/inference preprocessing is compatible; if inference distribution changes significantly, document and validate before any targeted fine-tuning using existing public data.

Developer diagnostics: original and processed frames, ROI, histogram, quality scores, selected profile, bounding boxes/classes/confidences, timestamps and timings. Keep these out of the main consumer UI; do not use demo images to conceal capture failures.

## 9. Temporal computer vision and event attribution

Detector output: canonical class ID, box, score, frame ID and capture timestamp. Use before/after stable observations, 3–5 independent fresh frames where latency permits, class/location agreement, and spatial matching. Match boxes by class, distance and Intersection over Union:

$$IoU(A,B)=\frac{|A\cap B|}{|A\cup B|}$$

Optional frame differencing supports changed-region localization:

$$D(x,y)=|I_{after}(x,y)-I_{before}(x,y)|$$

Use thresholding and morphological operations where justified. Account for movement, shadows, hand occlusion and overlapping foods. Neither box area, mask area nor instance count measures mass. Avoid relying exclusively on newly appearing boxes: adding more of the same class may increase mass without increasing object count.

Calibrate confidence thresholds on validation. Unknown rejection combines quality, supported taxonomy, class ambiguity, temporal agreement, weight-change consistency and nutrition availability. A high confidence score alone does not establish known-food membership. Detect ambiguous and unknown events conservatively; preserve unassigned mass and request actionable confirmation or correction. Evaluate unknown rejection together with known-food acceptance coverage.

## 10. Weight measurement and mathematical foundation

### Calibration and filtering

Use verified reference masses at multiple points; store the calibration factor, zero reference, date, device and calibration procedure. Never copy another load cell's calibration factor.

$$K=\frac{R_{known}-R_{zero}}{M_{known}},\qquad W=\frac{R-R_{zero}}{K}$$

$R$ is the raw HX711 reading and $M_{known}$ is the reference mass in grams. Use median filtering (initial window 5) to reject spikes and EMA for smoothing:

$$W_{med,t}=\operatorname{median}(W_t,\ldots,W_{t-n+1})$$

$$\hat W_t=\alpha W_{med,t}+(1-\alpha)\hat W_{t-1}$$

Determine window, alpha, minimum event threshold, noise tolerance, stability duration and hysteresis from physical testing. Initial stability candidate 1–2 seconds. Do not suppress genuinely small additions by arbitrary thresholding; report minimum reliably measurable mass.

### Tare and plate weight

App-controlled **live tare of confirmed empty plate** is the default. Preserve calibration separately from session tare. Once an empty plate is tared, the net food reading already excludes plate mass: never subtract stored plate mass again. Saved plate profiles are optional convenience metadata; if an explicitly supported gross-minus-known-plate mode is used later, record its mode and validate the plate identity and empty mass. Do not switch modes silently. Never tare a loaded plate. UI must wait for acknowledged tare and valid stable zero before enabling food registration. Plate replacement/removal invalidates the baseline and requires a fresh session or explicit recovery.

### Incremental mass and nutrition

For a confirmed food event:

$$\Delta W=W_{after}-W_{before}$$

$$M_i^{new}=M_i^{old}+\Delta W$$

For a confirmed removal, $\Delta W<0$; update the identified ingredient only and never allow negative mass. If attribution is ambiguous, preserve the measured change without silently modifying ingredient masses.

$$M_{total}=\sum_i M_i,\qquad M_{unresolved}=W_{net}-\sum_i M_i$$

Check conservation within measured tolerance. Unresolved mass may be signed during reconciliation; do not silently clamp or allocate it. If unresolved mass remains beyond tolerance, mark the meal incomplete and block ordinary complete-meal logging until corrected. For positive committed mass:

$$P_i=100\frac{M_i}{M_{total}}$$

This is mass percentage, not calorie percentage. For calories and any available nutrient:

$$E_i=\frac{M_iE_{i,100g}}{100},\qquad E_{total}=\sum_i\frac{M_iE_{i,100g}}{100}$$

$$N_{total}=\sum_i\frac{M_iN_{i,100g}}{100}$$

Apply to protein, carbohydrate, fat, fiber, sugar, sodium and other supported nutrients with correct units. Do not convert missing values to zero.

Example: empty plate tared to 0 g; add 100 g strawberries (illustrative 32 kcal/100 g), then 50 g milk chocolate (illustrative 535 kcal/100 g). Net mass 150 g; strawberry 32 kcal, chocolate 267.5 kcal, total 299.5 kcal. Mass shares 66.67% and 33.33%. Actual nutrient records determine values.

## 11. Sensor fusion and meal state machine

Backend is authoritative for both device and meal state; the mobile app renders state and issues commands, never invents detections, weight attribution or calorie totals.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> PLATE_DETECTED: stable empty plate
    PLATE_DETECTED --> AWAITING_TARE
    AWAITING_TARE --> READY: confirmed tare acknowledged
    READY --> WEIGHT_CHANGED: valid change
    WEIGHT_CHANGED --> STABILIZING
    STABILIZING --> CAPTURING: stable and unobstructed
    CAPTURING --> PROCESSING
    PROCESSING --> DETECTING
    DETECTING --> VALIDATING
    VALIDATING --> MEAL_UPDATED: confirmed single-category event
    MEAL_UPDATED --> READY: retain plate and add more
    VALIDATING --> AMBIGUOUS_EVENT: uncertain / multi-category addition
    VALIDATING --> UNKNOWN_FOOD: unsupported identity
    AMBIGUOUS_EVENT --> READY: resolved or physically restored
    UNKNOWN_FOOD --> READY: resolved or physically restored
    CAPTURING --> ERROR: no usable frame
    ERROR --> STABILIZING: verified retry
    READY --> IDLE: plate removed / new session
```

Also represent DISCONNECTED, saving/saved/save-failed, session expiry, calibration required and recovery states. Define exact transitions and guards in the API contract; diagram is logical, not an exhaustive executable state machine.

Normal flow: place empty plate → verify stable empty state → display virtual Tare → confirm and acknowledge zero → establish before-image/weight baseline → add one food category (any number of pieces) → wait for stable weight and hand removal → acquire new images → quality gate and preprocess → detect and compare → attribute difference → commit event atomically → publish updated ingredient and nutrient state → repeat → review → save once → update daily dashboard.

Each committed event: unique event ID, session ID, user/device ownership, timestamp, before/after stable readings and frame references, signed mass delta, canonical class, validation status, nutrition record/version and provenance. Persist enough information to recover from app disconnect or retry. Use idempotent commands and monotonic state revisions. Invalidate a pending event if mass changes during capture or processing. Never attribute a stale image to a new weight event. Distinguish pending versus committed values.

| Scenario | Required behavior |
|---|---|
| Empty platform / plate | Wait / offer virtual Tare only when empty stable plate is verified |
| Food already present before tare | Do not tare; request empty plate |
| Add same category repeatedly | Aggregate measured increments under canonical food ID |
| Add different categories sequentially | Retain all earlier categories and masses; add new entry |
| Add two different foods simultaneously | Cannot uniquely assign one measured delta; preserve unresolved mass and ask to separate/reconcile |
| Move food, no mass change | No new addition event |
| Hand obscures camera or unstable scale | Wait, bounded retry; no false commit |
| Remove food | Attribute negative delta only when reliable, otherwise review |
| Unknown / no nutrition record | Preserve mass, show incomplete nutrient estimates, request correction |
| Blur, corruption or stale image | Reject, recapture, error if retry exhausted |
| Scale/camera disconnected | Pause affected registration; preserve confirmed state |
| App disconnected | Backend keeps session; reconnect and fetch authoritative snapshot |
| Duplicate/reordered events | Deduplicate, reconcile sequence/revision; no double counting |
| Plate moved/removed | Invalidate pending scan, recover or explicitly reset baseline |
| Undo/correction | Check physical consistency; append audit correction, not arbitrary mass deletion |
| Meal saved | Idempotent save; re-arm for next meal after plate removal or explicit verified reset |

## 12. Nutrition database and provenance

Primary source: [USDA FoodData Central](https://fdc.nal.usda.gov/) ([download data](https://fdc.nal.usda.gov/download-datasets/)); local offline lookup. Use verified product-label nutrition for exact known branded products. A generic chip/chocolate class does not establish brand, flavor, recipe or oil content. Request user selection for materially different formulations, or display clearly labeled generic estimates. Handle edible portion and preparation qualifiers (e.g. peeled vs unpeeled, raw vs cooked). Inedible mass cannot be assumed equivalent to edible mass. Preserve missing nutrient values as null, not 0. Distinguish reference-derived values from measured quantities.

Food record example (illustrative):

```json
{
  "food_id": "strawberry_raw",
  "model_class": "strawberry",
  "display_name": "Strawberry",
  "preparation": "raw",
  "serving_basis_g": 100,
  "calories_kcal": 32,
  "protein_g": 0.67,
  "carbs_g": 7.68,
  "fat_g": 0.30,
  "fiber_g": null,
  "source": "USDA FoodData Central",
  "source_record_id": null,
  "source_version": null,
  "illustration_key": "strawberry"
}
```

Before release fill actual record ID/version and verified data; null fields above are placeholders, not a complete nutrition record. Use appropriate units for micronutrients. Nutrition error includes identification, mass, edible portion and reference composition errors. Never claim 100% calorie accuracy or laboratory measurement.

## 13. System architecture and technology stack

```mermaid
flowchart LR
    C[ESP32-S3 NanoCam / GC2145] -->|Local HTTP snapshots| B[RTX 4050 laptop backend]
    W[5 kg load cell] --> H[HX711]
    H --> E[ESP32-WROOM-32]
    E <-->|Serial first / verified local Wi-Fi| B
    B --> V[OpenCV + fine-tuned YOLO + temporal analysis]
    V --> F[Incremental sensor fusion]
    F --> N[Nutrition lookup + meal state]
    N <--> DB[(SQLite)]
    B <-->|REST + WebSocket| M[Flutter mobile application]
```

Firmware C++ via PlatformIO or verified vendor-supported environment. OpenCV, PyTorch, Ultralytics, Albumentations, Python FastAPI, REST and WebSocket, SQLite, Flutter/Dart, SVG and native Flutter animations/CustomPainter (Lottie/Rive only when justified), Pytest, Flutter widget/integration tests, Git/GitHub. Pin compatible versions after smoke testing. No paid cloud dependencies. Devices communicate over local network; USB serial is acceptable for final weight path if more reliable than Wi-Fi. Laptop is required for actual AI and local backend. Existing code must be audited before choosing migration paths.

## 14. Claude Design integration — Crimson Editorial

### 14.1 Design source and precedence

The uploaded ZIP was inspected, including `README.md`, `canvas.json`, all 21 `.dc.html` artboards and the handoff/motion/state specifications. It is an interactive HTML illustration using `_runtime/` with simulated state and sample data, **not Flutter code or a tested backend**. Archive files are reference artboards; the runtime is not a production dependency. Preserve visual fidelity and the established UX while adapting the data semantics to the project's approved sequential weighing approach.

**Conflict resolution (explicit owner requirements override prototype behavior):**

| Claude Design prototype | SmartNutri production adaptation |
|---|---|
| Photo-first scan/result and Photo / Food regions segmentation masks | Animated food vectors are the primary consumer visualization on Scan, Result, Review, Meal Detail and meal rows. Actual images and bounding-box overlays are optional developer diagnostics only. No fake segmentation masks or requirement to train a segmentation model. |
| Splits total measured weight into estimated portions from image | Each category is attributed a measured incremental weight after verified temporal recognition. No visual mass splitting. Review wording and provenance must reflect measured, attributed, corrected or unresolved mass. |
| Demo meal appears already assembled (rice/chicken/fries) | Physical workflow requires empty plate, explicit tare, then one food category per addition. Multiple categories accumulate in one active session. |
| Scan result latched until removal | Latch an individual capture against duplication, but re-arm for subsequent stable additions on the same plate. Require removal/reset only to start a new meal or when baseline is invalid. |
| Saved plate mass subtraction | Default live tare excludes plate once. Saved plate selection is optional convenience; no double subtraction. |
| Prototype uses example routes `/api/v1/...` and polling | Confirm existing OpenAPI and reconcile to one versioned contract, REST commands plus WebSocket live state. Polling may be a bounded fallback. Do not presume prototype paths exist. |
| Fake timers, demo nutrition and status | Real transitions derive only from backend events. Demo mode remains explicitly labeled and isolated. |

The brand identity, layout rhythm, typography, Plate Ring, navigation, components, motion and error language remain authoritative. Do not invent a new color palette or redesign the app as a generic green calorie tracker. Do not reproduce a demo plate as a real result. This document's vector-first and incremental semantics are intentional adaptations, not claims about the original export.

### 14.2 Archive map

| File | Role |
|---|---|
| `Main.dc.html` | Brand board: “Your plate, understood.” |
| `DesignSystem.dc.html` | Components, icon geometry and states |
| `Plate.dc.html` | Demo rice/chicken/fries plate with illustrative masks; reference only |
| `TabBar.dc.html` | Four-tab bottom navigation |
| `Today.dc.html`, `Scan.dc.html`, `Result.dc.html` | Hero screens |
| `Welcome.dc.html`, `SignIn.dc.html`, `CreateAccount.dc.html`, `Goals.dc.html`, `Connect.dc.html` | Onboarding and setup |
| `Review.dc.html`, `Diary.dc.html`, `MealDetail.dc.html`, `Trends.dc.html`, `Profile.dc.html`, `Device.dc.html` | Review, history, settings |
| `States.dc.html` | Reusable feedback and failure states |
| `Motion.dc.html` | Animation specification |
| `Handoff.dc.html` | Flutter tokens, widgets, proposed API capability matrix and asset manifest |
| `canvas.json`, `README.md` | Artboard layout, flow annotations and viewing instructions |

To view locally, extract the archive and serve its root using `python -m http.server`; open the relevant `.dc.html` through localhost. Opening directly as a file may not work. Do not run the prototype runtime inside the production app.

### 14.3 Brand and exact semantic tokens

Crimson Editorial: precision technology meets beautiful food. Warm white canvas; a single confident crimson; Plate Ring as signature. Brand board suggests approximately 80% warm white/neutrals, 12% crimson, 8% ink/data. Use one standout hero per screen, no gradient buttons, glass blur, red cards everywhere, green theme, fake scan lines, sparkle decoration, guilt language or claims of perfect accuracy.

Implement `ThemeData`, `ThemeExtension<SnColors>`, `SnText`, `SnSpace`, `SnRadius`, `SnElevation` using the developer handoff as canonical token source.

| Token | Hex | Use |
|---|---|---|
| brand.primary | #C71932 | Main actions, selected navigation, progress |
| brand.pressed | #A80E26 | Pressed state |
| brand.vivid | #EE0039 | Brand gradient start only |
| brand.wine | #54091B | Brand gradient end only |
| brand.soft | #FCE8EB | Selected surfaces, avatars |
| brand.faint | #FFF3F3 | Active tab and energy tile |
| surface.canvas | #FFFFFF | Main screens/cards |
| surface.warm | #FFFBF4 | Single warm hero |
| surface.cream | #FCEBDC | Illustration accent |
| surface.subtle | #F6F5F5 | Inputs, grouped tiles |
| border.subtle | #E9E5E6 | Outlines and separators |
| text.primary | #20212B | Body and numbers |
| text.secondary | #63636F | Secondary copy |
| text.muted | #6F6D7A | Captions (handoff adjustment) |
| data.protein | #496587 | Protein |
| data.carbs | #A96727 | Carbs |
| data.fat | #795779 | Fat |
| status.success | #344C69 | Logged/checks |
| status.warning | #8A5119 | Review/settling |
| status.warningBg | #FFF4E5 | Warning background |
| status.error | #9D1730 | Error/destructive action |
| status.info | #3C5577 | Information |

Typography: Manrope 400–800, tabular figures (`FontFeature.tabularFigures()`); headline tracking approximately −2% to −3.5%. Bundle licensed Manrope font files if obtained separately; do not assume archive contains TTFs. Use SIL OFL attribution.

| Style | Size / line height | Weight |
|---|---|---|
| Display | 40/46 | 800 |
| Hero metric | 52/56, tabular | 800 |
| Screen title | 28–30/36 | 800 |
| Section | 18–20/26 | 700 |
| Card heading | 16/23 | 700 |
| Body | 15–16/22–24 | 400–500 |
| Label | 14–16/20 | 700 |
| Caption | 12/17 | 500–600 |

Spacing scale: 4, 8, 12, 16, 20, 24, 32, 40, 48 dp. Page margin 20, card padding 16–20, component gaps 12–16. Handoff radius: field 14, card 20, hero 28–32, sheet top 32, pill 999. Design-system artboard shows some smaller radius samples; use handoff tokens as canonical and check against screen geometry. Border 1 px #E9E5E6 OR subtle shadow 0/6/20 at 7% ink, not both heavy. Primary button 54–56 dp, touch area at least 48 dp. Primary preview 390×844; verify 360×800 and 430×932, safe areas, scrolling, keyboard and text scaling. Never shrink text to hide overflow. Verify contrast in implementation (prototype contrast values are not independently measured here); labels and icons must convey state without relying on color alone.

### 14.4 Navigation and screen specification (S01–S15)

Four-tab inset pill bar: **Today / Scan / Diary / Profile**. Preserve tab state. Android back pops within tab. Result and Review are focused routes without tab bar. If a scan completes on another tab, show a non-blocking “Meal ready to review” banner. Do not automatically log it or disrupt navigation.

| Screen | Source | Production behavior / layout |
|---|---|---|
| S01 Welcome | `Welcome.dc.html` | Logo, original scale/plate line art, “Your plate, understood.”, Get started and sign-in actions. Demo numbers only when clearly illustrative. |
| S02 Sign in | `SignIn.dc.html` | Email/password with show/hide and clear errors, connection settings, create-account link. Real local authentication, no fake success. |
| S03 Create account | `CreateAccount.dc.html` | Display name, email, password and confirmation; prototype rules ≥8 characters and number; validate server-side. Accounts live on laptop. |
| S04 Daily targets | `Goals.dc.html` | User-selected energy and optional macro targets; save/skip, edit later, no medical prescription. Blank targets valid. |
| S05 Connect SmartNutri | `Connect.dc.html` | Phone/laptop/scale/camera diagram, same Wi-Fi instruction, laptop address, test connection, separate component statuses, plate choice if supported, continue. |
| S06 Today | `Today.dc.html` | Week strip, signature Plate Ring, daily consumed/remaining kcal, macro tiles, device card and Open scan, logged meals and pending review banner. Only saved meals count. |
| S07 Scan ready | `Scan.dc.html` | Connected state, gross/net measurement as applicable, empty-plate detection, virtual tare confirmation, plate visualization, live device status. Show — g if unknown or uncalibrated. |
| S08 Active scan | `Scan.dc.html` | Actual stable-weight → capture → identify → estimate/update steps. Animated vector plate persists across additions. Show weight and per-food nutrition; allow sequential additions without removing plate. |
| S09 Meal analysis | `Result.dc.html` | Vector plate overview, measured net mass, estimated nutrient hero, macro tiles, ingredient rows, provenance, review action. No fabricated masks, no automatic photo portion allocation. |
| S10 Check your meal | `Review.dc.html` | Review ambiguous labels, reference preparation, weight attribution and unresolved mass; correction stepper only with explicit provenance and mass consistency. Save idempotently; one request in flight; confirmed success view. |
| S11 Diary | `Diary.dc.html` | Week/date selector, day total and macros, logged meals, separate drafts; empty state and Open scan. No fake history, future days disabled. |
| S12 Saved meal | `MealDetail.dc.html` | Saved ingredient vectors, names, attributed masses, kcal/macros, provenance and correction/edit action. Explain measured vs estimated. |
| S13 This week (P1) | `Trends.dc.html` | Weekly chart, metric selector, target line if set, logged days vs in-progress vs no data, logged-day averages. Optional after core passes; missing days are gaps, not artificial zero intake. |
| S14 Profile | `Profile.dc.html` | User identity, targets, about estimates, device/plates/settings, sign out confirmation with warning about drafts. |
| S15 Device & plates | `Device.dc.html` | Laptop/scale/camera health, test connection, virtual tare sheet, optional saved plate management, advanced address/access key, calibration if supported. Block changes when session is latched or loaded. |

Core route flow: Welcome → Create account → Daily targets → Connect → Today → Scan (empty plate/tare → sequential additions) → Meal analysis → Check your meal → Meal logged → Today / Diary → Saved meal. Sign in returns existing users to appropriate destination. History remains usable during hardware outages. Keep 15 screen states as reference, not 15 unrelated features; S07/S08 share one workspace.

### 14.5 Reusable Flutter components

| Widget | Implementation / use |
|---|---|
| `SnPlateRing` | CustomPainter, 320° open arc, gap at bottom for remaining pill; 4 px track/16 px progress at 240 px; Today and goal screens; Scan weight dial must not pretend to show calorie progress |
| `SnScanStage` | AnimatedSwitcher driven by real scan state |
| `SnScanHalo` | State-bound AnimationController and brackets; breathe only while processing |
| `SnFoodPlate` | **New production adaptation**: SVG/vector composition with stable ingredient keys, addition/removal transitions and neutral fallback; replaces primary photo/mask widget |
| `SnMealPhoto` / `SnSegmentToggle` | Archive names retained only for optional diagnostics; adapt to real frame and real detector boxes, not fake masks |
| `SnIngredientRow` | Icon, name, grams, kcal, provenance and review state |
| `SnPortionStepper` | Explicit correction controls with numeric validation and conservation checks; never implies visually estimated mass is measured |
| `SnMacroTile`, `SnWeightMetric` | Progress, units and tabular real values |
| `SnDeviceCard`, `SnMealRow`, `SnWeekStrip` | Connection CTA, saved meal/draft distinction, date navigation |
| `SnBottomNav` | Themed four-tab NavigationBar with inset pill geometry |
| `SnStateBlock`, `SnBanner`, `SnSnackbar`, `SnSkeleton` | Reusable accessible info/review/error/success/loading states |
| `SnSheet` | Tare, plates, about, settings confirmations |
| `SnDemoBadge` | Persistent dashed demo badge; no demo data in real totals |
| `SnButton`, `SnTextField` | Primary/secondary/text/destructive, disabled/loading/focused/error variants; preserve button dimensions on loading |

Plate Ring with no target: dotted track, no percentages or remaining value; invite setting targets. Over target: ring capped, neutral wording “X kcal over target”, no guilt or red alarm. No numeric model-confidence badges in consumer UI; ask concrete review questions. Display null as em dash with reason. If meal incomplete, do not present partial total as complete.

### 14.6 Food illustrations and brand assets

The handoff lists intended asset paths, but the ZIP does **not** contain standalone SVG/TTF asset files; it contains artboard HTML, inline vector geometry, runtime JS and metadata. Extract or recreate approved inline art in clean SVGs where feasible, check visual fidelity, verify permissions, and obtain licensed fonts separately. Do not claim that all icons already exist as deployable files.

Handoff-intended assets: `logo_mark.svg` (plate ring + scan corner + center dot), adaptive launcher icon foreground/background/mono, `icons/*.svg` (20 original 24 px, ~1.9 px rounded-stroke icons), `art/line_*.svg` (7 decorative monoline motifs: strawberry, cherry, blueberry, grain, fork, plate, tomato), `art/welcome_scale.svg`, `art/connect.svg`, `demo/plate_rice_chicken_fries.svg` (prototype only), Manrope fonts. Decorative line art at ~1.6 px and low-opacity pattern as in brand board. Do not reuse sample demo food art as a fake real capture.

Build a production food vector registry from the audited taxonomy. Include strawberry, apple, orange, banana, chips, chocolate, biscuits, nuts, vegetables, bakery and other *verified supported* classes. Use a unified original/appropriately licensed illustration style, not emojis as final artwork. Maintain source/license attribution. Each canonical `food_id` links model class, nutrition record and `illustration_key`. If no dedicated vector exists, show neutral food icon plus actual label. Never invent a specific food illustration when recognition is unknown. Each vector is symbolic, not exact count, spatial location or portion geometry.

**Live behavior:** after a confirmed food event, animate its illustration onto the virtual plate; repeated additions update that ingredient's measured grams and totals, not duplicate nutrition events. Distinct foods persist together. The ingredient list displays food name, grams, kcal, protein/carbs/fat and additional available nutrients. Weight percentages are mass-based. Display provisional/unknown items distinctly; do not celebrate recognition until confirmed. Remove or update icons only when backend confirms a corresponding removal/correction. Daily ring changes only after successful meal save/edit/delete.

### 14.7 Exact motion system and required adaptations

| Token / event | Handoff timing | Flutter approach |
|---|---|---|
| Press | 120 ms, scale 0.98, pressed #A80E26 | AnimatedScale |
| Tab | 200 ms fade | AnimatedSwitcher |
| Screen | 260 ms slide + fade | PageRouteBuilder |
| Sheet | 280 ms | showModalBottomSheet |
| Result reveal | 380 ms rise 10 px | SlideTransition + Fade |
| Plate Ring | 560 ms easeOutCubic, only on saved data change | TweenAnimationBuilder |
| Weight digits | 150 ms opacity; actual values swap, never count up artificially | AnimatedSwitcher |
| Scan Halo | 1.9 s reversing sine loop, scale 1→1.04, only while backend working | AnimationController |
| Shutter | 160 ms white fade | FadeTransition (diagnostic capture or meaningful capture state) |
| Photo reveal | 300 ms same card geometry | Optional diagnostics only |
| Mask reveal | 360 ms, settles at 50% in prototype | Not a production segmentation requirement; optional diagnostics use actual overlays |
| Save check | 420 ms check path + light haptic, only after real successful save | CustomPainter |
| Shared easing | cubic(.2,.8,.2,1) | Cubic(0.2,0.8,0.2,1) |

New adaptation: food vector entry/exit and macro tile transitions should use the existing 200–380 ms motion vocabulary, interruptible by authoritative state; exact duration chosen after implementation review. No fabricated progress percentages or simulated timers in production; show actual coarse states if backend merges steps. Reduced motion via `MediaQuery.disableAnimations`: static halo, immediate ring/illustration updates, text-only step changes, no unnecessary haptics/loops. Animate only meaningful state changes; preserve accessibility and avoid blocking interactions.

### 14.8 Reusable states and copy

Implement state variants from `States.dc.html`: session expired (never leak another user's meals), no targets, no meals, component offline, uncalibrated scale, no plate/tare, empty plate, settling, processing, plate moved/removed, capture failure, needs review, unknown nutrition, saving/saved/failed, waiting for removal at **end of meal**, demo, concurrent edit conflict, over target. Preserve the neutral copy patterns and actionable recovery. Examples: “Scale offline”, “Keep the plate still”, “We couldn’t get a clear photo”, “Nothing was logged”, “No nutrition record”, “Your edits are kept”, “Meal logged”. Add incremental-specific states: “Add one food type at a time”, “Unassigned weight”, “Ready for another food”, and “Review removal”. Never use a fake image or sample meal to fill a failed capture.

### 14.9 App acceptance checks

- Match archive visual system at reference sizes and verify layout at smaller/larger widths, text scaling, keyboard, contrast, hit targets and reduced motion.
- Implement auth/account ownership, optional goals and distinct hardware health.
- Tare only on a confirmed empty plate; no double subtraction.
- Render vectors from real confirmed events; strawberry then chocolate shows both and correct individual grams, macros and totals.
- Review ambiguity, unresolved mass and unavailable nutrition without silently zeroing or assigning mass.
- Verify live disconnect/reconnect, stale frames, duplicate events, empty/unknown cases and repeated additions.
- Save once, then update Today/Diary; edit/delete adjusts day totals transactionally; drafts and demo isolated.
- Verify animation starts/stops on correct states, no fabricated scans, no dead controls, no overflow.
- Document original artboard vs implemented screenshots, asset provenance, deviations and test evidence on GitHub.

## 15. Backend API, persistence and security

Inspect existing backend/OpenAPI before implementation. Do not create a second API just because prototype paths differ. The following logical route families are proposals from the master plan and Claude handoff; choose one consistent versioned contract (prefer `/api/v1` if consistent with existing code), document methods, schemas, units, error codes, ownership, state revisions and idempotency.

| Capability | Proposed route family | Implementation requirement |
|---|---|---|
| Local accounts | `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me` | Secure password hashing, session/token lifecycle, per-user access |
| Health | `/health`, `/devices/status`, `/scale/status` | Separate laptop, scale and camera status |
| Tare / calibration | `/scale/tare`, `/scale/calibrate`, `/scale/weight` | Verified commands, acknowledged success, stable state guards; hide unavailable calibration controls |
| Plates | `/plates` | Optional saved profiles, default selection and empty mass; block changes in active session |
| Active session | `/meals/session`, `/meals/session/current` or `/scans/active` | One authoritative meal state across sequential additions; establish baseline |
| Food and nutrient read | `/scans/{id}/foods`, `/portions`, `/nutrition` or session response | Actual attribution, pending/unresolved mass, nullable nutrient values, provenance |
| Confirm/undo/reset | `/meals/session/confirm`, `/undo`, `/reset` | Transactional state changes and mass consistency |
| Save | `/meals/session/save` or POST `/meals` | Idempotent per session/commit ID; no duplicate diary records |
| Catalog and goals | `/nutrition/foods`, `/nutrition/daily`, `/nutrition/goals` | Verified records; user-scoped goals and day totals |
| History and corrections | `/meals/history`, `/meals/{id}`, `/meals/{id}/corrections` | Read/edit/delete, correction audit and recomputation |
| Live | WebSocket `/ws/scale` | Authenticated, ordered events and reconnect snapshot; bounded polling fallback |
| Diagnostics | Restricted image/status endpoints if needed | Actual frames, quality metrics and boxes; no consumer dependency |

Live event types: device status, weight update, plate detected, tare complete, stabilizing/capturing/processing, image rejected, food detection/confirmation, meal update, unknown/ambiguous, saving/saved/failure and error. Include event/session IDs, timestamps, sequence/revision and full snapshot on reconnect. Protect state transitions against concurrent commands and duplicate events. Single active hardware session per physical device unless explicitly designed otherwise.

SQLite entities: users, sessions/tokens as needed, user goals, food classes, versioned nutrition records and icon mapping, devices, calibration records, optional plates, active meal sessions, food events and corrections, saved meals and ingredients. Daily totals derive from saved user-owned meals in user's local date/time zone. Preserve reference nutrition values at save so future dataset changes do not silently alter history. Use transactional save/edit/delete and explicit data integrity checks. Demo accounts, events and meals must remain isolated from real records.

Security: no plaintext passwords, no embedded secrets, `.env.example` without real credentials, secure storage for mobile token/access key, authenticated control endpoints/WebSocket, user and device ownership checks, validate inputs and avoid leaking debug frames or secrets. Local-network threat model must be documented; use appropriate secure transport for credentials, do not expose backend to public internet. No cloud/social login or email-reset dependency in core scope. Preserve history usability during device disconnection. Data export/deletion only as implemented and documented; do not claim unsupported capabilities.

## 16. Scientific evaluation and acceptance targets

Metrics: per-class precision, recall, macro F1, mAP@50 and mAP@50:95, detection confusion analysis, unknown rejection and known acceptance coverage, calibration, latency and corruption robustness. Evaluate public held-out data separately from real-camera operational tests. Use exact definitions/denominators; event attribution accuracy is not detector mAP. Report confidence intervals or sample counts where feasible. No hidden rejection of difficult samples to inflate accuracy.

Compare minimal preprocessing vs adaptive profiles with same detector and matched evaluation data. Compare clean vs synthetic corruptions. Compare sensor-fusion measurement against a clearly defined baseline (e.g. image-only/total-mass allocation if implemented as an evaluation baseline only, not production), or report measured incremental attribution directly against reference per-ingredient weights. Document reference method. Hardware tests: calibration across masses, zero drift, repeatability, corner loading, smallest measurable increment, settling, frame validity, focus/FOV, disconnect recovery. End-to-end test single foods, sequential mixed foods, same-food repeat, removals, unknown/empty, simultaneous ambiguous additions, occlusion, unstable load, reconnect, review, saving and daily totals. Use independent known food quantities and nutrition references; reference-table estimates are not laboratory-measured calories.

$$MAE_W=\frac{1}{N}\sum_j|W_j-\hat W_j|$$

$$MAE_E=\frac{1}{N}\sum_j|E_j-\hat E_j|$$

$$MAPE_E=\frac{100}{N}\sum_j\left|\frac{E_j-\hat E_j}{E_j}\right|$$

Exclude zero-reference energy from MAPE and report separately. State whether calorie percentage error is per-food or per-meal and how incomplete/rejected cases are counted.

| Metric | Initial aspirational target (NOT achieved) |
|---|---:|
| Supported food identification accuracy | ≥95% |
| Macro F1 | ≥0.93 |
| Detection mAP@50 | ≥0.90 |
| Detection mAP@50:95 | ≥0.70 |
| Unknown rejection | ≥95%, report known acceptance jointly |
| Correct incremental attribution | ≥95% |
| Weight MAE / repeatability | ≤2 g |
| Mean calorie absolute percentage error | ≤5% on defined supported conditions |
| Stable reading | ≤2 s where feasible |
| Model inference | ≤500 ms |
| App update after stable reading | ≤2 s where feasible; measure capture and consensus overhead |
| Duplicate food events / false automatic tare | 0 in scripted tests |
| Reconnect and state consistency | Pass documented scenarios |

Targets are ambitious and may not be jointly attainable for 50–100 classes with the fixed camera and no domain-specific training data. Report actual outcomes, scope, sample counts and limitations. If no adequate hardware performance, do not claim reliable deployment. Limited actual camera trials are mandatory, without building a training dataset. Fix physical optics/lighting and verified software issues first; then consider narrowing supported classes based on measured evidence, with owner approval. No automatic camera purchase or custom dataset requirement.

## 17. Repository and documentation

Logical structure (audit existing repository before reorganizing; preserve valuable code, training runs and checkpoints):

```text
SmartNutri/
  README.md
  MASTER_PLAN.md
  CHANGELOG.md
  LICENSE
  .gitignore
  .env.example
  docs/
    research/              # literature-review.md, methodology.md, references.bib
    architecture/          # system-architecture.md, mathematical-foundation.md, sensor-fusion.md, state-machine.md, api-contract.md
    hardware/              # bill-of-materials.md, wiring.md, assembly.md, camera-limitations.md, calibration.md
    datasets/              # dataset-audit.md, label-mapping.md, dataset-card.md, augmentation-policy.md
    computer-vision/       # image-processing-pipeline.md, preprocessing-profiles.md, image-quality-assessment.md, temporal-analysis.md, model-selection.md
    mobile/                # design-handoff.md, screen-map.md, tokens.md, asset-manifest.md, motion.md, design-deviations.md
    decisions/             # ADRs
    experiments/
    evaluation/
    assets/                # authorized original photographs, diagrams, screenshots and demo evidence
  hardware/                # cad/, stl/, schematics/, images/
  firmware/                # esp32-scale/, esp32s3-camera/
  computer_vision/         # acquisition/, preprocessing/, quality_assessment/, detection/, tracking/, temporal_analysis/
  training/                # configs/, dataset_preparation/, augmentation/, train.py, evaluate.py
  models/                  # README.md, model_manifest.json
  backend/                 # api/, auth/, devices/, sensor_fusion/, nutrition/, meals/, state_machine/, database/
  mobile/                  # design_system/, assets/, lib/, test/
  tests/
  scripts/
  requirements.txt
```

README must explain project objective and branding, real hardware photos/BOM/wiring, research references, system/sequence/state diagrams, dataset versions and audit, augmentation, model training configs/checkpoints/metrics, image processing stages and matched original/processed examples, mathematical equations, incremental weighing, nutrition provenance, app screenshots and demo, local installation and firmware/backend/mobile run instructions, tests and real results, limitations, team contributions and licenses. Use Mermaid and GitHub-compatible LaTeX. Do not upload raw huge datasets or unauthorized assets. Use reproducible download scripts, manifests, package locks and model releases when license permits. Audit Ultralytics AGPL/enterprise terms, datasets and font/icon/art licenses before publishing; do not assign a repository license without checking compatibility. Keep secrets out of version control. The Claude archive itself is a visual handoff; commit it only if sharing rights and repository size are acceptable, otherwise retain authorized screenshots and source references.

ADRs: 001 incremental measurement; 002 two datasets; 003 transfer learning; 004 primary detector; 005 camera constraints; 006 no custom camera dataset; 007 adaptive image processing; 008 synthetic degradation; 009 mobile tare; 010 unknown rejection; 011 local backend; 012 nutrition database; 013 vector visualization; 014 daily tracking; 015 Crimson Editorial design system; 016 prototype conflicts and sequential app semantics; 017 API reconciliation and event integrity. Each includes problem, constraints, reviewed sources, alternatives, decision, justification, risks, acceptance tests and status.

## 18. Implementation roadmap and gates

| Phase | Deliverables | Exit gate |
|---|---|---|
| 00 — Initialization | Existing repository audit; instructor rubric/paper review; import this master plan and design handoff; ADRs, architecture, licensing and dependency plan | Owner-approved direction and known blockers documented |
| 01 — Hardware bring-up | Exact board verification; stable frame modes; focus/FOV and illumination; mount correction; HX711 wiring, calibration and tests | Usable images and stable mass under documented conditions |
| 02 — Dataset engineering | Access/license audit, class taxonomy, annotation mapping, dedup, manifests, splits and degradation configs | Valid reproducible train/val/test inputs |
| 03 — Image processing | Integrity, decode, ROI, quality, conditional filters, diagnostic view, unit tests and benchmark harness | Configurable, measurable processing pipeline |
| 04 — Model fine-tuning | CUDA smoke test, YOLO26s training, clean/corrupted validation, targeted fixes, thresholds, locked checkpoint and test report | Validated detector with honest class coverage and limitations |
| 05 — Temporal fusion | Fresh before/after captures, stable event triggers, consensus, attribution, uncertainty, mass conservation, tare/retry/recovery tests | Verified incremental meal state logic |
| 06 — Backend | Device communication, secure local auth, database, nutrition, REST/WebSocket contracts, sessions and idempotency | Stable API and persistence; tested reconnect and user isolation |
| 07 — Mobile | Crimson Editorial tokens and widgets, core screens, vector assets, motion, real auth/goals/device/scan/review/history integration | Connected polished app, no simulated data in real workflow |
| 08 — Integration and QA | Physical prototype, real-device food trials, latency, reliability and calorie/weight evaluation; UI accessibility and edge cases | End-to-end prototype verified with documented scope |
| 09 — Academic delivery | Final README, research methodology, verified results and charts, demo video, screenshots, report/presentation, reproducibility and genuine team evidence | Submission-ready artifacts |

Phases 01–03 can overlap. Flutter theme and UI shell can progress with clearly isolated fixtures while backend contract is finalized. Do not begin expensive full training before data validity, optical viability and corruption strategy are established. Build a thin end-to-end vertical slice first (empty plate → tare → stable addition → vector → save), then expand class coverage and polish. This is an execution ordering choice, not a new scope. Do not train extra neural nets because a design artboard includes masks.

Every phase: deliverables, research/ADRs, exact files and commands, tests, actual results, limitations, branch/commit, PASS / PASS WITH LIMITATIONS / FAIL / BLOCKED, next phase. Do not mark an unverified phase complete. Significant changes need owner approval. Preserve prior working implementation and never fabricate academic contributions.

## 19. Decision lock and unresolved verification

| Locked direction | Value |
|---|---|
| Research | Nutrition5k primary methodology, SCALEeat supporting scale reference; other papers in related work |
| Public training datasets | MyFoodRepo v2.1 + FoodSeg103 only by default |
| Custom camera dataset | None |
| Model | YOLO26s pretrained + fine-tuning, YOLO11s documented fallback |
| Camera | Existing GC2145/NanoCam; 11–14 cm; no replacement purchase |
| Scale | ESP32 38-pin + HX711 + 5 kg load cell |
| AI compute | Laptop RTX 4050 |
| Vision | Adaptive image processing, detection, temporal consensus |
| Mass | Incremental physical measurement, one class per addition |
| UI | Flutter mobile app, Crimson Editorial, four tabs, S01–S15 reference |
| Visuals | Animated food vectors primary; actual frames optional diagnostics |
| Tare | App only, empty plate confirmation, no double subtraction |
| Nutrition | USDA + verified product labels; local computation |
| Backend | Local FastAPI, REST + WebSocket, SQLite |
| Daily tracking | Saved meals only, review and history, authenticated accounts |
| Documentation | GitHub, ADRs, research-first, reproducible results |

Outstanding: instructor screenshot/rubric; exact NanoCam revision and usable resolution; focus/FOV, illumination and wiring; load-cell mount dimensions and calibration; dataset access/license/actual class audit; final taxonomy and nutrient mapping; dependency compatibility; real camera performance; existing repository/API state; production asset extraction and licensing; mobile implementation; training and end-to-end metrics. No repository has been changed by creation of this document. The archive was inspected but not run or visually screenshot-tested, and its proposed API routes were not verified against a live backend. All targets and proposed implementation choices remain subject to the gates above.

## 20. Instructions for any future AI agent

Read this document before every significant project phase. Inspect existing repository and artifacts, do not restart or delete completed work. Keep the agreed hardware, two datasets, fine-tuning policy, no custom camera dataset, incremental weighing, adaptive processing and Crimson Editorial app. Research official documentation, papers and relevant community reports before technical decisions. Use actual data, no fabricated metrics. Avoid speculative new scope or models. Treat the Claude export as design reference, not functional code; implement owner-approved vector-first behavior and real backend state. Do not silently revert to image-only portion estimates, fake mask results or demo timers. Ask for approval if a verified blocker requires a material scope/architecture change.

Each phase report: current state, sources reviewed, selected approach and rationale, files changed, commands executed, test evidence, measured results, limitations, Git branch/commit, phase outcome and next action. Update README and ADRs as work is verified. The objective is a reliable, scientifically justified and visually polished system using the hardware already available.

**End of SmartNutri Master Plan V2.1.**
