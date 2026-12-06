# SmartNutri V2.1 progress

Updated: 2026-12-06

## Current baseline

| Work area | Implementation status | Verification status |
|---|---|---|
| Phase 00 workspace and documents | Baseline approved with limitations; original local commit retained. | Master plan hash rechecked unchanged. |
| Phase 01-R1 workspace recovery | Offline recovery prepared: consolidated the verified environment into `venv`; converted the scale source to Arduino IDE layout; updated persistent bandwidth and manual firmware rules. | `venv` dependency and runtime checks passed; 19 tests passed after consolidation. No network transfer, package install/upgrade/repair, firmware build, or hardware operation occurred during recovery. Existing environment/cache state is preserved during this phase. |
| Phase 02–03 dataset/CV foundation | In progress; fixture-only source adapters, preprocessing, and offline training/evaluation gates are being implemented. | No local dataset or model payloads. Real audit/export, model smoke, and domain metrics remain NOT RUN. |
| Detector, backend, mobile product | Not started. | No real detector weights, backend, or mobile application. |

## Phase tracker

| Phase | Status | Next gate |
|---|---|---|
| 00 Initialization | Approved with limitations. | Preserve as historical baseline; no migration or cleanup of the former repository. |
| 01 Hardware bring-up / R2 | DEFERRED by software-first direction; R1 recovery is complete with limitations and does not pass the physical gate. | Resume only in an approved hardware batch; identify boards and gather owner-operated Arduino IDE and physical evidence. |
| 02 Dataset engineering | Active | Fixture contracts are in scope; complete real audit only after data access, licensing, mapping, and provenance gates. |
| 03 Image processing | Active | Implement deterministic host processing; camera thresholds and benefit require later physical/matched evaluation. |
| 04 Model fine-tuning | Blocked pending data, rights, local checkpoint, compatible dependencies, and separate experiment approval. | Estimate and approve any transfer before requesting it; no dependency or payload retrieval in this batch. |
| 05 Temporal fusion | Not started | Require fresh-frame consensus, stable physical measurements, conservation, and recovery checks. |
| 06 Backend | Not started | Define secure API and persistence contracts, then verify ownership, idempotency, and reconnect behavior. |
| 07 Mobile | Not started | Obtain/review design handoff and licensing; connect UI only to real backend state. |
| 08 Integration and QA | Not started | Requires physical prototype and measured end-to-end acceptance evidence. |
| 09 Academic delivery | Not started | Requires verified results, sources, reproducible artifacts, and genuine submission evidence. |

## Next gate

Phase 01-R2 hardware work is deferred; do not treat it as passed or failed. This software-first batch continues with fixture-testable dataset and image-processing foundations. Real dataset access, transfer rights, model weights, and any missing package remain gated by [AGENTS.md](../AGENTS.md). No hardware operation or dependency transfer occurs here.

Detailed environment evidence is in [phase01-environment.md](environment/phase01-environment.md) and [phase01-evidence.md](evaluation/phase01-evidence.md). The authoritative requirements and acceptance gates remain in [MASTER_PLAN.md](../MASTER_PLAN.md).
