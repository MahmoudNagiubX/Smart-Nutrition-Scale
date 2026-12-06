# ADR-004: Software-first sequencing with hardware deferred

- Status: Accepted for Phases 02–03
- Date: 2026-12-06

## Context

The owner directed the current batch to proceed software-first and defer the Phase 01-R2 physical hardware work. The prior recovery verified host packages and contracts, but did not identify boards, compile firmware, capture camera frames, or calibrate the scale. Dataset files and YOLO weights are not available in the workspace, and bandwidth policy disallows dependency or payload transfers without specific approval.

## Decision

Proceed with offline, fixture-testable dataset contracts, frame processing, augmentation, and local-only training/evaluation gates. Mark Phase 01-R2 hardware as DEFERRED. Keep real dataset access, rights review, detector weights, package installation, model training, and physical validation as separate gates. Preserve the existing environment and caches. Do not change MASTER_PLAN.md or infer physical camera settings from software fixtures.

## Consequences

Software interfaces can progress without pretending to have real data or device evidence. Connected-components from semantic masks remain unreviewed candidates. No accuracy, camera robustness, nutrition, or physical performance claim can be made until the corresponding real-data and hardware gates pass.
