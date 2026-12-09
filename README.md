# SmartNutri V2.1

SmartNutri is a computer-vision and smart-scale project for recognizing food categories, measuring sequential additions with a load cell, and tracking nutrition in a mobile application. Local acquisition, preprocessing, training gates, and the meal-domain foundation are implemented; real model training and device integration are still in progress.

## Current status

Phase 00 was approved with limitations. Phase 01-R1 recovery verified `.venv-v2` offline, then moved it to the consolidated `venv` folder at the owner's request. The original `.venv` was removed earlier; `.venv-tools` was removed after confirming it contained only the same pip version. Downloaded wheels, caches, and interrupted transfer files are retained. No dependency was installed, upgraded, or repaired during consolidation. See [environment status](docs/environment/phase01-environment.md) and the external recovery report in the owner's Downloads folder.

The host acquisition contracts and tests are present. The Python meal-fusion and SQLite domain service covers signed measured deltas, IoU track consensus, unresolved mass, provenance-aware nutrition, ownership, idempotency, revisions, local-day totals, and replay. FastAPI v1 now exposes those services with authentication, throttling, bounded requests, loopback binding, OpenAPI, and revisioned WebSocket events. Production tare and observation writes stay unavailable until trusted camera/scale adapters exist. Flutter has a typed REST/WebSocket client, secure Android token storage, account/Today/Scan/Diary/Profile screens, and a separately labeled in-memory fixture preview. The owner performs firmware compile, upload, calibration, and operation manually; Phase 01-R2 physical work remains deferred.

FoodSeg103 was audited locally and exported as review-only semantic-mask box candidates; all 40,508 component boxes remain partial and unreviewed, and upstream image rights remain unresolved. YOLO26s is local and hash-verified. Ultralytics 8.4.230 ran one local COCO-pretrained image on CPU and CUDA for diagnostic inference only; no fine-tuning or food-accuracy evaluation has run. The authenticated local API and mobile software flow are covered by offline Python and Flutter checks. Android build/device, camera/scale, external TLS, firmware, and physical validation remain untested.

The former installation and PlatformIO setup instructions were superseded by the owner's bandwidth policy. Read [AGENTS.md](AGENTS.md) before any future work. Dependency installation requires specific approval. Identified downloads up to 500 MB are authorized only after the full batch size and cached bytes are reported; larger or unknown transfers require explicit approval.

The owner selected this workspace as the new implementation root. The former repository migration and recovery route is superseded; historical artifacts and results remain separate from this project. The authoritative engineering specification is [MASTER_PLAN.md](MASTER_PLAN.md), which recovery preserved byte-for-byte.

## Project objective

The research objective is to study whether adaptive image processing, fine-tuned food detection, temporal observations, and measured incremental mass can improve food logging with a low-cost RGB camera and mobile-controlled scale. Nutrition values are reference-derived estimates with source provenance; the load cell supplies measured mass. The project does not claim medical accuracy.

## Target architecture

The plan targets an ESP32-S3 NanoCam with a GC2145 camera, a separate ESP32-WROOM-32 weight controller with an HX711 and 5 kg load cell, and a laptop that runs local computer vision and a FastAPI service. A Flutter application communicates with the local service over REST and WebSocket; SQLite stores user, meal, and nutrition records. These are plan decisions, not verified hardware or software behavior.

## Scope and evidence

- The selected dataset policy uses two public computer-vision datasets by default and no custom camera training dataset.
- Model and evaluation targets in the plan are aspirations. No fine-tuning, food detector benchmark, physical scale test, or physical end-to-end acceptance test has been run for this greenfield implementation.
- Hardware identity, power/wiring, camera focus and field of view, load-cell fit, stable mass, and physical capture remain unverified. The scale sketch is not compiled or flashed.
- Acquisition validation and a fixture-tested Python fusion/SQLite domain service are implemented locally. The authenticated loopback API is verified in local tests; real sensor fusion and production food classification are not verified.
- Mobile design exports are references, not production code. Their archive and the instructor rubric are not present in this workspace.
- No repository license has been selected. Licensing review is required before publishing code, datasets, model artifacts, fonts, or design assets.

## Project documents

- [Master plan](MASTER_PLAN.md): authoritative requirements, decision locks, and phase gates.
- [Project context](docs/architecture/project-context.md): plan traceability, target structure, and unresolved inputs.
- [Current progress tracker](PROJECT_PROGRESS.md); [earlier phase baseline](docs/progress.md).
- [Current execution tracker](PROJECT_PROGRESS.md): verified Phase 03R–09 status, evidence, blockers, and next actions.
- [Download ledger](docs/datasets/download-ledger.md): exact known package/checkpoint payload sizes, cache evidence, and transfer limits.
- [Phase execution report](docs/evaluation/phase03r-to-09-software-execution.md): files changed, commands, test results, limitations, and approval gates.
- [Initial environment audit](docs/environment/initial-environment-audit.md): Phase 00 observation plus R1 revalidation.
- [Offline environment status](docs/environment/phase01-environment.md): selected interpreter, retained environments, and local checks.
- [Phase 01 evidence](docs/evaluation/phase01-evidence.md): host and firmware evidence with physical gates.
- [Acquisition contract](docs/architecture/acquisition-contract.md): bounded host validation for weight and frame observations.
- [Scale protocol](docs/hardware/scale-protocol.md): current uncalibrated serial record shape and the future adapter/reconnect requirements.
- [Hardware bring-up gate](docs/hardware/bring-up.md): missing physical evidence and owner inputs.
- [Dataset readiness](docs/datasets/dataset-access-readiness.md): access, terms, provenance, and local dependency/cache inventory.
- [Dataset audit status](docs/datasets/dataset-audit.md): real-data availability and audit gate.
- [Dataset card](docs/datasets/dataset-card.md): intended source use and known limitations.
- [Frame processing contract](docs/computer-vision/image-processing-pipeline.md): decode, freshness, ROI, quality, and diagnostics.
- [Preprocessing profiles](docs/computer-vision/preprocessing-profiles.md): provisional selective transforms and limitations.
- [Detector status](docs/computer-vision/model-selection.md): locked candidate, verified pretrained weights, missing runtime, and gates.
- [Augmentation policy](docs/datasets/augmentation-policy.md): deterministic matched corruptions and limits.
- [Evaluation contract](docs/evaluation/evaluation-harness.md): matched splits and metric provenance.
- [Software-first contracts](docs/architecture/software-first-contracts.md): stable CV and local domain/API contracts.

## Offline commands

Run the host suite without pytest cache writes or network-dependent model/data calls:

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:ULTRALYTICS_OFFLINE = 'true'
$env:WANDB_DISABLED = 'true'
& .\venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
```

The offline CLI entry points can be inspected without dataset/model payloads:

```powershell
& .\venv\Scripts\python.exe -B -m training.dataset_preparation.cli --help
& .\venv\Scripts\python.exe -B scripts\diagnose-frame.py --help
& .\venv\Scripts\python.exe -B -m training.train --help
& .\venv\Scripts\python.exe -B -m training.evaluate --help
& .\venv\Scripts\python.exe -B -m training.augmentation.benchmark --help
```

Dataset audit/export accepts explicitly supplied local roots. Training and evaluation dry runs require JSON configs pinned to existing local files; they validate hashes, taxonomies, manifests, storage and execution gates without importing Ultralytics. The example configs are templates, not runnable data or weights.

For an owner-approved JPEG, run `scripts\diagnose-frame.py --image <local.jpg> --output .\outputs\<new-folder>` to create a bounded original/processed comparison and provenance JSON. This does not use a camera or network; real-image and detector-benefit validation remain pending.

An `origin` remote is already configured. No remote operation, publication, or push is authorized by this recovery.

Run the fixture-only SQLite replay locally without installing dependencies:

```powershell
& .\venv\Scripts\python.exe -B -m backend.replay --scenario mixed-additions
& .\venv\Scripts\python.exe -B -m backend.replay --scenario ambiguous
```

These commands create temporary SQLite files and use synthetic fixture events only. They are not production-data or hardware evidence.
