# ADR-001: Reuse the verified offline Python environment

- Status: Accepted for Phase 01-R1 recovery; updated after the owner's environment consolidation request
- Date: 2026-12-06

## Context

The original `.venv` metadata named an earlier SmartNutri workspace as its creation path. Its exact interpreter ran from this workspace and passed core runtime checks, although its `pip.exe` launcher failed. `.venv-v2` passed the full environment verifier and the existing host suite. `.venv-tools` contained pip 25.0.1 only, which was already present in `.venv-v2`. The owner later requested a single active folder named `venv`.

## Decision

Use the verified `.venv-v2` as the source for the consolidated `venv` folder. Move it without reinstalling packages, then remove `.venv-tools` because its only distribution duplicates pip in the active environment. The earlier `.venv` had already been removed at the owner's request. Preserve all wheels, caches, and temporary package artifacts. Do not install, upgrade, repair, or remove packages without explicit owner approval.

## Consequences

The selected interpreter passes the verifier and tests through `python -m` commands, but the moved environment is not claimed portable or complete for future phases. Its `pip.exe` and `pytest.exe` wrappers retain the old path and fail; no repair or reinstall was attempted. The removed `.venv` held 60 distributions not found in `.venv-v2`; those packages were not copied. Future dependency needs must be curated in their authorized phase and follow the owner rules in root `AGENTS.md`.
