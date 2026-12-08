# SmartNutri V2.1 progress

Updated: 2026-12-07

> This page preserves the earlier Phase 00–04R baseline. The current continuation tracker is [PROJECT_PROGRESS.md](../PROJECT_PROGRESS.md); use it for current status, blockers, and next actions.

## Current baseline

| Work area | Implementation status | Verification status |
|---|---|---|
| Phase 00 workspace and documents | Baseline approved with limitations; original local commit retained. | Master plan hash rechecked unchanged. |
| Phase 01-R1 workspace recovery | Offline recovery prepared: consolidated the verified environment into `venv`; converted the scale source to Arduino IDE layout; updated persistent bandwidth and manual firmware rules. | `venv` dependency and runtime checks passed; 19 tests passed after consolidation. No network transfer, package install/upgrade/repair, firmware build, or hardware operation occurred during recovery. Existing environment/cache state is preserved during this phase. |
| Phase 02–03 dataset/CV foundation | Dataset adapters/audit/export, bounded adaptive preprocessing, local detector adapter, corruption benchmark, training/evaluation gates, and software handoff contracts are implemented. | Offline suite: 61 passed; environment verifier: 6/6; `pip check` passed. Fixture-only tests and dry-run paths; no local dataset or model payloads. Real audit/export, inference, training, accuracy, and camera qualification remain NOT RUN. |
| Phase 04R/05/06A software-first continuation | Local meal-domain fusion and SQLite persistence are implemented with fixture-only replay and ownership/idempotency/revision checks. | Backend domain tests: 26 passed; full offline suite: 87 passed; environment verifier 6/6; `pip check` passed. No real data/model, authenticated HTTP API, or mobile client. |

## Phase tracker

| Phase | Status | Next gate |
|---|---|---|
| 00 Initialization | Approved with limitations. | Preserve as historical baseline; no migration or cleanup of the former repository. |
| 01 Hardware bring-up / R2 | DEFERRED by software-first direction; R1 recovery is complete with limitations and does not pass the physical gate. | Resume only in an approved hardware batch; identify boards and gather owner-operated Arduino IDE and physical evidence. |
| 02 Dataset engineering | Software foundation implemented; real-data audit pending | Owner must provide exact local roots and confirm source access, image rights, attribution, release identity, taxonomy and mapping review. |
| 03 Image processing | Host pipeline implemented and fixture-tested; physical qualification pending | Verify actual camera mode, focus, field of view, lighting and freshness; then measure matched detector benefit. |
| 04 Model fine-tuning | Harness implemented; real experiment blocked | Requires audited licensed local data, trusted local checkpoint, compatible already-installed runtime, exact version/license review, CUDA smoke evidence, and separate experiment approval. No transfer or dependency change is authorized. |
| 05 Temporal fusion | Local domain fusion implemented; fixture-tested | Real frame/scale acquisition and physical measurements remain NOT RUN. |
| 06 Backend | SQLite domain service implemented; fixture-tested | Authenticated FastAPI/OpenAPI boundary is blocked pending verified installed dependencies and reviewed authentication contract. |
| 07 Mobile | Not started | Obtain/review design handoff and licensing; connect UI only to real backend state. |
| 08 Integration and QA | Not started | Requires physical prototype and measured end-to-end acceptance evidence. |
| 09 Academic delivery | Not started | Requires verified results, sources, reproducible artifacts, and genuine submission evidence. |

## Next gate

Phase 01-R2 hardware work is deferred; do not treat it as passed or failed. Phase 02–03 software foundations and the local Phase 05/06A domain service are fixture-verified, but this does not finish data-dependent audit, model, authenticated API, mobile, or physical gates. The domain/API route mapping and current package blockers are recorded in [software-first-contracts.md](architecture/software-first-contracts.md) and [dataset-access-readiness.md](datasets/dataset-access-readiness.md). Real dataset access, transfer rights, model weights, and any missing package remain gated by [AGENTS.md](../AGENTS.md). No network transfer, hardware operation, dependency installation, upgrade, or repair occurred in this batch.

Detailed environment evidence is in [phase01-environment.md](environment/phase01-environment.md) and [phase01-evidence.md](evaluation/phase01-evidence.md). The authoritative requirements and acceptance gates remain in [MASTER_PLAN.md](../MASTER_PLAN.md).
