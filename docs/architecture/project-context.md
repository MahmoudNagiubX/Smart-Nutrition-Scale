# Project context and plan traceability

The source of truth is [MASTER_PLAN.md](../../MASTER_PLAN.md), SmartNutri V2.1 dated 2026-12-06. Its initial SHA-256 was `DCB960C7E2F7B64E0A57973DA0FFCF2DC059631411F9339EB6F5DEFBBE0A2703`; the initialization report records the final check. All 20 sections were read in full for Phase 00.

## Authority and baseline

The owner selected this folder for a greenfield implementation. That supersedes the earlier migration, Phase 00A recovery, and Phase 00B cleanup route. It does not change the remaining technical decisions in the plan. The former repository and its research artifacts, worktrees, datasets, and models remain untouched. No historical result is evidence for this new implementation.

The current workspace initially contained only MASTER_PLAN.md and .venv/. No hardware, detector, backend, mobile application, dataset, research PDF, design archive, or checkpoint was inspected or implemented here. The master plan states that some hardware is available, but this initialization did not physically inspect it. The design archive and instructor rubric/paper are deferred inputs. Phase 00 remains pending independent Main Brain review.

## Section map

| Plan section | Scope and constraints | Phase and verification gate |
|---|---|---|
| §1 Project vision and requirements | Sequential single-category food additions, measured mass, saved-meal totals, local app-led workflow. | All phases; acceptance tests must use real authoritative state. |
| §2 Research foundation | Literature and source review; distinguish published results from project results. | Phase 00 and each major decision; cite sources and record alternatives. |
| §3 Hardware and mechanical specification | Existing camera, controllers, HX711, load cell, mount, lighting, and electrical limits. | Phase 01; verify exact parts, fit, wiring, calibration, and safety. |
| §4 Camera engineering and reliability | GC2145 capture, focus, field of view, stable modes, freshness, and recovery. | Phase 01; test the actual board and images. |
| §5 Dataset strategy | MyFoodRepo v2.1 and FoodSeg103 by default; no custom camera training set. | Phase 02; access, licenses, labels, deduplication, and split provenance. |
| §6 Camera-aware augmentation | Controlled, realistic degradation with annotation-safe transforms. | Phases 02 and 04; matched clean/corrupted evaluation. |
| §7 Model and training | Pretrained YOLO26s fine-tuning; documented YOLO11s fallback; no unnecessary extra model. | Phase 04; data/environment smoke tests before training and a locked checkpoint report. |
| §8 Digital image processing | Fresh-frame validation, ROI, quality gate, conditional enhancement, matched detector evaluation. | Phase 03; deterministic unit tests and measured downstream benefit. |
| §9 Temporal vision and event attribution | Fresh before/after observations, consensus, uncertainty, unknown rejection. | Phase 05; evaluate event attribution separately from detector metrics. |
| §10 Weight measurement | Verified calibration, stable readings, live tare, signed mass changes, conservation. | Phases 01 and 05; physical calibration and repeatability evidence. |
| §11 Sensor fusion and meal state | Backend-authoritative state, one category per addition, idempotency, recovery. | Phases 05 and 06; scripted transition, duplicate, and reconnect checks. |
| §12 Nutrition database and provenance | USDA and verified product labels; nullable nutrients and preserved record versions. | Phase 06; verify data source, units, preparation, and saved-meal calculations. |
| §13 System architecture and stack | ESP32 devices, local Python vision/API, SQLite, Flutter, REST and WebSocket. | Phases 01–08; integrate only after each component gate. |
| §14 Crimson Editorial design | Design archive is a visual reference; vector-first production UI and real state. | Phase 07; archive/license review and app acceptance checks. |
| §15 API, persistence, security | User/device ownership, secure authentication, transactional save, event ordering. | Phase 06; API contract and security/reconnect tests. |
| §16 Scientific evaluation | Public benchmarks, physical trials, explicit denominators; all listed targets are aspirational. | Phases 04 and 08; report actual outcomes and limitations. |
| §17 Repository and documentation | Proposed project tree, ADRs, reproducibility, license and asset review. | All phases; preserve evidence and publish only cleared materials. |
| §18 Roadmap and gates | Phases 00–09 from initialization through academic delivery. | Each phase; never mark unverified work complete. |
| §19 Decision lock and unresolved verification | Locked hardware/data/model/UI/backend direction plus open verification. | All phases; record evidence before changing a lock. |
| §20 Future-agent instructions | Read plan, research first, preserve working work, request approval for material changes. | Every batch. |

## Decision locks carried forward

- Hardware target: ESP32-S3 NanoCam with GC2145 plus a separate ESP32-WROOM-32, HX711, and 5 kg load cell. GPIO32 DOUT and GPIO33 SCK are initial assignments to verify. Camera distance and nominal field of view are targets, not measurements.
- Dataset policy: MyFoodRepo v2.1 and FoodSeg103 by default; no custom camera training dataset. Nutrition5k informs methodology; it is not a default third CV training dataset.
- Vision: pretrained YOLO26s is the primary candidate. Training waits for data audit, board/optics feasibility, and CUDA/runtime qualification. Adaptive image processing is evaluated by detection performance.
- Measurement: stable, signed physical mass changes drive sequential attribution. No image-area mass inference. Ambiguous mass remains unresolved until reviewed.
- Application: local FastAPI, SQLite, authenticated ownership, REST and WebSocket; Flutter and Crimson Editorial; animated vectors represent confirmed backend state. App-controlled tare requires a confirmed empty plate.
- Nutrition: source-backed per-100 g records, nullable missing values, and saved meals only in daily totals.

## Proposed repository shape

Section 17 is a logical target, not an implemented tree. Hardware, firmware, computer_vision, training, models, backend, mobile, tests, and scripts are proposed future areas. This baseline creates only the requested documentation and audit files; it creates no placeholder implementation directories or services.

## Deferred inputs and review gates

- The design archive, instructor rubric/paper, and research PDFs are absent from this workspace. They were not opened or extracted.
- Exact camera board revision, sensor configuration, optics, lighting, wiring, load-cell dimensions, bracket, and physical performance require hardware-phase evidence.
- Dataset access, licensing, attribution, class coverage, label mapping, split integrity, and nutrient mapping require a Phase 02 audit.
- The Python environment works for the smoke checks recorded in the [environment audit](../environment/initial-environment-audit.md), but its venv metadata points to an earlier SmartNutri workspace and future dependencies remain incomplete.
- Current hardware, detector, backend, mobile product, dataset pipeline, training, and acceptance verification status is NOT STARTED.
