# ADR-003: Keep dataset and model acquisition behind a rights gate

- Status: Accepted for Phase 01
- Date: 2026-12-06

## Context

The plan selects MyFoodRepo v2.1 and FoodSeg103 as default sources. Their official metadata is public, but the MyFoodRepo data endpoint requires login and FoodSeg103 images originate from Recipe1M/Recipe1M+. A code license or challenge license does not by itself clear every underlying image. YOLO26 and augmentation package licensing also affect deployment choices.

## Decision

Record published source facts and unresolved terms only. Do not create accounts, download datasets or model weights, install model/augmentation dependencies, or train during Phase 01. In Phase 02, preserve source release, image IDs and hashes, split and annotation provenance, attribution/license evidence and upstream rights state before processing.

## Consequences

Dataset readiness is documented, not achieved. Published counts remain publisher-reported. YOLO26/Ultralytics AGPL-3.0 and Enterprise options require project-license/deployment review. The legacy `albumentations==2.0.8` MIT package and maintained AlbumentationsX AGPL/commercial package lines must not be conflated. No dependency choice or dataset distribution rights are implied here.
