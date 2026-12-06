# SmartNutri V2.1

SmartNutri is a planned computer vision and smart-scale project for recognizing food categories, measuring sequential additions with a load cell, and tracking nutrition in a mobile application.

## Current status

This is a new greenfield workspace. Phase 00 initialization has been prepared for independent review. No hardware, detector, backend, or mobile product has been implemented or verified here. The local environment audit is documented in [docs/environment/initial-environment-audit.md](docs/environment/initial-environment-audit.md).

The owner selected this workspace as the new implementation root. The former repository migration and recovery route is superseded; historical artifacts and results remain separate from this project. The authoritative engineering specification is [MASTER_PLAN.md](MASTER_PLAN.md).

## Project objective

The research objective is to study whether adaptive image processing, fine-tuned food detection, temporal observations, and measured incremental mass can improve food logging with a low-cost RGB camera and mobile-controlled scale. Nutrition values are reference-derived estimates with source provenance; the load cell supplies measured mass. The project does not claim medical accuracy.

## Target architecture

The plan targets an ESP32-S3 NanoCam with a GC2145 camera, a separate ESP32-WROOM-32 weight controller with an HX711 and 5 kg load cell, and a laptop that runs local computer vision and a FastAPI service. A Flutter application communicates with the local service over REST and WebSocket; SQLite stores user, meal, and nutrition records.

These are plan decisions and design targets. Exact device revisions, camera coverage, focus, load-cell mounting, and physical performance remain to be verified. The proposed vision pipeline uses public MyFoodRepo v2.1 and FoodSeg103 data, with pretrained YOLO26s fine-tuning as the primary detector candidate. It uses event-based frames and adaptive image processing. The default workflow adds one food category at a time and assigns mass from stable signed scale changes. The application uses the Crimson Editorial design system and animated food vectors, with real backend state.

## Scope and evidence

- The selected dataset policy uses two public computer-vision datasets by default and no custom camera training dataset.
- Model and evaluation targets in the plan are aspirations. No training, detector benchmark, physical scale test, or end-to-end acceptance test has been run for this greenfield implementation.
- Mobile design exports are references, not production code. Their archive and the instructor rubric are not present in this workspace.
- No repository license has been selected. Licensing review is required before publishing code, datasets, model artifacts, fonts, or design assets.

## Project documents

- [Master plan](MASTER_PLAN.md): authoritative requirements, decision locks, and phase gates.
- [Project context](docs/architecture/project-context.md): plan traceability, target structure, and unresolved inputs.
- [Progress tracker](docs/progress.md): current phase status and next review gate.
- [Environment audit](docs/environment/initial-environment-audit.md): verified local tool and runtime evidence.

The workspace is a local baseline. No GitHub remote or publication is configured.
