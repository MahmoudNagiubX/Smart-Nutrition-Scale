# Project context and plan traceability

The source of truth is [MASTER_PLAN.md](../../MASTER_PLAN.md), SmartNutri V2.1 dated 2026-12-06. Its initial SHA-256 was `DCB960C7E2F7B64E0A57973DA0FFCF2DC059631411F9339EB6F5DEFBBE0A2703`; the initialization report records the final check. All 20 sections were read in full for Phase 00.

**Active owner override (2026-12-10):** The AUSDOM AW615 USB webcam is selected for direct Windows-laptop capture; the Master Plan's ESP32-S3/GC2145 camera path is historical and remains unchanged. The scale remains on the owner-operated ESP32-WROOM-32. See the [active acquisition contract](acquisition-contract.md).

## Authority and baseline

The owner selected this folder for a greenfield implementation. That supersedes the earlier migration, Phase 00A recovery, and Phase 00B cleanup route. It does not change the remaining technical decisions in the plan. The former repository and its research artifacts, worktrees, datasets, and models remain untouched. No historical result is evidence for this new implementation. The Phase 00 Main Brain review approved proceeding to Phase 01 with limitations. The original `.venv` was preserved in that phase and removed later at the owner's R1 cleanup request.

The workspace was selected as greenfield. Phase 00 was reviewed and approved with limitations; Phase 01-R1 recovered the existing runtime. The Phase 01 physical gate remains open and Phase 01-R2 is explicitly DEFERRED for software-first work. Hardware, dataset, model, backend, and mobile results from former repositories are not evidence for this workspace.

## Phase 01 recovery boundary

Phase 01-R1 verified the existing `.venv-v2` offline, then consolidated it as `venv` at the owner's request. The original `.venv` and `.venv-tools` were removed in the earlier authorized cleanup; do not recreate or move environments. The current `venv`, package caches, and interrupted transfer files are preserved. The scale source is arranged for the owner's manual Arduino IDE workflow; exact board/core/wiring remain unverified. No firmware was compiled/flashed and no camera firmware source was available. Phase 02–03 software uses only deterministic local fixtures until approved data and model gates are met. See [ADR-004](../decisions/ADR-004-software-first-phase-sequencing.md), [acquisition contract](acquisition-contract.md), [hardware bring-up](../hardware/bring-up.md), [environment status](../environment/phase01-environment.md), and [dataset readiness](../datasets/dataset-access-readiness.md).

## Section map

| Plan section | Scope and constraints | Phase and verification gate |
|---|---|---|
| §1 Project vision and requirements | Sequential single-category food additions, measured mass, saved-meal totals, local app-led workflow. | All phases; acceptance tests must use real authoritative state. |
| §2 Research foundation | Literature and source review; distinguish published results from project results. | Phase 00 and each major decision; cite sources and record alternatives. |
| §3 Hardware and mechanical specification | Existing camera, controllers, HX711, load cell, mount, lighting, and electrical limits. | Phase 01; verify exact parts, fit, wiring, calibration, and safety. |
| §4 Camera engineering and reliability | AW615 direct USB capture, focus, field of view, negotiated modes, freshness, and recovery. | Active sprint; test the connected unit and real images. |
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

- Active hardware target: AUSDOM AW615 USB webcam connected directly to the laptop, plus the owner-operated ESP32-WROOM-32, HX711, and 5 kg load cell. GPIO32 DOUT and GPIO33 SCK remain initial assignments to verify. AW615 index, focus, camera height, and field of view are not yet measured.
- Dataset policy: MyFoodRepo v2.1 and FoodSeg103 by default; no custom camera training dataset. Nutrition5k informs methodology; it is not a default third CV training dataset.
- Vision: pretrained YOLO26s is the primary candidate. Training waits for data audit, board/optics feasibility, and CUDA/runtime qualification. Adaptive image processing is evaluated by detection performance.
- Measurement: stable, signed physical mass changes drive sequential attribution. No image-area mass inference. Ambiguous mass remains unresolved until reviewed.
- Application: local FastAPI, SQLite, authenticated ownership, REST and WebSocket; Flutter and Crimson Editorial; animated vectors represent confirmed backend state. App-controlled tare requires a confirmed empty plate.
- Nutrition: source-backed per-100 g records, nullable missing values, and saved meals only in daily totals.

## Proposed repository shape

Section 17 remains a broader logical target, not a claim that the full product tree exists. The workspace contains acquisition validators, an Arduino IDE scale sketch, canonical dataset adapters and audit/export tools, frame preprocessing, a local detector interface, deterministic corruption tooling, gated training/evaluation entry points, offline meal-domain/SQLite persistence, a production-only password/session service, and a Flutter fixture preview. The pinned YOLO26s pretrained checkpoint is local and ignored by Git; the FoodSeg103 source remains outside the repository, and its ignored candidate export contains only partial, unreviewed boxes. No authenticated HTTP API, live detector, persistent mobile client, or production nutrition service is present. See the [software-first integration contracts](software-first-contracts.md) for stable interfaces and remaining gates.

## Deferred inputs and review gates

- The design archive, instructor rubric/paper, and research PDFs are absent from this workspace. They were not opened or extracted.
- Exact camera board revision, sensor configuration, optics, lighting, wiring, load-cell dimensions, bracket, and physical performance require hardware-phase evidence.
- The FoodSeg103 files and split integrity have been audited and candidate data exported; upstream image rights, final detector-label review, cross-dataset taxonomy approval, MyFoodRepo access, and nutrient mapping remain open.
- The selected Python environment passed the current smoke checks recorded in the [environment audit](../environment/initial-environment-audit.md), although its venv creation metadata points to an earlier SmartNutri workspace. No repair was needed. Future dependencies remain incomplete and are gated by the owner's bandwidth policy in root `AGENTS.md`.
- Hardware Phase 01-R2 is DEFERRED. FoodSeg103 real-data audit/export and detector checkpoint acquisition are complete, but candidate boxes are not training-ready and detector inference/fine-tuning, accuracy, and camera qualification remain NOT RUN. The offline meal domain/SQLite service and Flutter fixture shell exist; authenticated API and live mobile integration remain incomplete. See [progress](../progress.md) and [software-first integration contracts](software-first-contracts.md) for remaining gates.
