# ADR-017: Authenticated API and event-source integrity

- Status: Accepted
- Date: 2026-12-09

## Context

SmartNutri already had authenticated account/session and meal-fusion domain services, but no executable HTTP boundary or connected mobile client. Production event provenance must not be weakened by accepting fabricated camera or scale observations from a remote client.

## Decision

- Expose API v1 through FastAPI over the existing auth, goals, SQLite, and meal services. Derive ownership from the authenticated principal; keep fixture mode on an explicitly named fixture/test database.
- Bind the provided runner to loopback. Require TLS outside explicit loopback/test transport, bound request sizes and login-throttle state, and retain revision/idempotency checks for mutations and ordered WebSocket updates.
- Return `source_unavailable` for production tare and observation writes until a trusted camera/scale adapter exists. Fixture-mode replay may exercise those domain paths only in the isolated fixture database.
- Use typed Flutter request/response models. Keep bearer credentials origin-bound in Android Keystore-backed encrypted storage, require HTTPS by default, and permit cleartext only in the debug manifest for explicit local testing.
- Do not treat a COCO-pretrained detector result as canonical food evidence or enable production meal commits from model output until a reviewed taxonomy and qualified source pipeline exist.

## Consequences

Authenticated loopback API and Flutter account/Today/Scan/Diary/Profile flows can be exercised with the isolated fixture database. Production capture, external TLS termination, Android build/device validation, and food-model training remain separate gates. Verification on 2026-12-09: 116 Python tests, seven Flutter tests, clean Dart analysis, 6/6 environment checks, and clean `pip check`.
