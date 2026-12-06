# SmartNutri V2.1 progress

Updated: 2026-12-06

## Current baseline

| Work area | Implementation status | Verification status |
|---|---|---|
| Phase 00 workspace and documents | Baseline instructions and project documents created; local initial commit recorded in the Phase 00 report. | Root and plan hash confirmed; Git, ignore rules, environment evidence, and staged files checked. Independent Main Brain review pending. |
| Python and GPU environment | Existing .venv left unchanged. | Python and pip run from the workspace; pip check and small CUDA, torchvision NMS, OpenCV, and SQLite smoke checks passed. The venv creation metadata points to an earlier SmartNutri workspace; see the audit. |
| Hardware, detector, backend, and mobile product | Not started. | Not verified. |
| Dataset processing, training, and evaluation | Not started. | Not verified. |

## Phase tracker

| Phase | Status | Next gate |
|---|---|---|
| 00 Initialization | Prepared; pending independent Main Brain review. Legacy migration superseded, not passed. | Review the external initialization report and confirm the next execution batch. |
| 01 Hardware bring-up | Not started | Verify exact boards, optics, camera modes, load-cell fit/wiring, and stable calibrated mass. |
| 02 Dataset engineering | Not started | Confirm source access/licensing, audit labels/classes, deduplicate, and create reproducible splits. |
| 03 Image processing | Not started | Implement only after hardware image conditions are measured; require deterministic tests and matched benchmarks. |
| 04 Model fine-tuning | Not started | Requires valid datasets, compatible curated dependencies, CUDA requalification, and an approved experiment. |
| 05 Temporal fusion | Not started | Require fresh-frame consensus, stable physical measurements, conservation, and recovery checks. |
| 06 Backend | Not started | Define secure API and persistence contracts, then verify ownership, idempotency, and reconnect behavior. |
| 07 Mobile | Not started | Obtain/review design handoff and licensing; connect UI only to real backend state. |
| 08 Integration and QA | Not started | Requires physical prototype and measured end-to-end acceptance evidence. |
| 09 Academic delivery | Not started | Requires verified results, sources, reproducible artifacts, and genuine submission evidence. |

## Next recommended batch

After independent review, plan hardware/toolchain readiness together with dataset access and provenance. Verify physical hardware and exact board support, identify the required ESP32 toolchain, and gather dataset/license inputs. Keep detector training gated on valid data, optical feasibility, curated dependencies, and a fresh CUDA/runtime check. This batch has not started.

Detailed environment and dependency evidence is in [initial-environment-audit.md](environment/initial-environment-audit.md). The authoritative phase deliverables and acceptance gates remain in [MASTER_PLAN.md](../MASTER_PLAN.md).
