# SmartNutri V2.1 progress

Updated: 2026-12-06

## Current baseline

| Work area | Implementation status | Verification status |
|---|---|---|
| Phase 00 workspace and documents | Baseline approved with limitations; original local commit retained. | Master plan hash rechecked unchanged. |
| Phase 01-R1 workspace recovery | Offline recovery prepared: consolidated the verified environment into `venv`; converted the scale source to Arduino IDE layout; updated persistent bandwidth and manual firmware rules. Removed the old environments at the owner's requests. | `venv` dependency and runtime smokes passed; 19 tests passed after consolidation. No network transfer, package install/upgrade/repair, firmware build, or hardware operation occurred during recovery. |
| Hardware, detector, backend, and mobile product | Not started. | Hardware not identified; firmware compile/upload and product behavior not verified. |
| Dataset processing, training, and evaluation | Not started. | No dataset/model payloads, training, or benchmarks. |

## Phase tracker

| Phase | Status | Next gate |
|---|---|---|
| 00 Initialization | Approved with limitations. | Preserve as historical baseline; no migration or cleanup of the former repository. |
| 01 Hardware bring-up | NOT STARTED. R1 workspace recovery is complete with limitations; it does not pass the physical phase gate. | Owner confirms board and carrier identities, then manually compiles/operates through Arduino IDE and supplies physical evidence. |
| 02 Dataset engineering | Not started | Confirm access, licensing, labels, and provenance before any approved transfer. |
| 03 Image processing | Not started | Implement after hardware image conditions are measured; require deterministic checks and matched benchmarks. |
| 04 Model fine-tuning | Not started | Requires valid datasets, compatible curated dependencies, CUDA requalification, and an approved experiment. |
| 05 Temporal fusion | Not started | Require fresh-frame consensus, stable physical measurements, conservation, and recovery checks. |
| 06 Backend | Not started | Define secure API and persistence contracts, then verify ownership, idempotency, and reconnect behavior. |
| 07 Mobile | Not started | Obtain/review design handoff and licensing; connect UI only to real backend state. |
| 08 Integration and QA | Not started | Requires physical prototype and measured end-to-end acceptance evidence. |
| 09 Academic delivery | Not started | Requires verified results, sources, reproducible artifacts, and genuine submission evidence. |

## Next gate

This recovery batch ends here. The next Phase 01 work depends on the owner identifying the actual boards and wiring, then manually compiling and operating the scale sketch in Arduino IDE. Firmware build, upload, physical readings, camera source, and camera behavior remain pending. Any future transfer or install requires explicit owner approval under [AGENTS.md](../AGENTS.md); do not resume the superseded setup procedure.

Detailed environment evidence is in [phase01-environment.md](environment/phase01-environment.md) and [phase01-evidence.md](evaluation/phase01-evidence.md). The authoritative requirements and acceptance gates remain in [MASTER_PLAN.md](../MASTER_PLAN.md).
