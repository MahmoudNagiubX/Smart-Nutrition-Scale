# App implementation progress

Updated: 2026-12-11

## Workspace

- Isolated worktree: `C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale App`
- Branch: `feature/app-backend-integration`
- Base: `d15799e362bede34fe0e7d20ce1802aadacc362c`
- The canonical training checkout, active run, source archives, datasets, weights, shared environment and caches were left untouched.
- Account onboarding batch commit: `267b8000b54783f4d1413327c5e5f577f8f28b66`.
- Model handoff batch commit: `ee58c2938ffb07d217354220ef9b941a7bbc5ee7`.
- Scale preview asset batch commit: `b46311332943fa2edb181a2ae41632b2990b84f8`.
- Live session client batch commit: `ad4ab342fdfeda4a7053a5b16c5cdec0df1f0da4`.

## Completed batch: account onboarding

- Added optional account display names through SQLite schema v4, registration, login, `/auth/me`, and the Flutter API model/client. Existing accounts migrate with a null display name; password and session records remain intact.
- Replaced the combined landing form with Welcome, Sign in and Create account screens. Added client validation, password visibility controls, generic registration feedback, and real local-service health details in connection settings.
- Display names now appear in the connected profile when the service returns one. Fixture preview remains explicitly separate.
- Main code areas: `backend/auth`, `backend/database/sqlite.py`, `backend/api`, and `mobile/smartnutri_app`.

## Completed batch: model handoff gate

- Added a backend-owned v1 manifest verifier with owner-pinned manifest/taxonomy digests, trusted-root and no-link path checks, content-addressed read-only checkpoint checks, exact runtime matching, ordered class mapping, preprocessing/threshold/evaluation metadata, and a separate explicit idle-load approval boundary.
- Production API health now reports `model_not_ready`; isolated fixture mode reports `not_configured`. Connection settings and the connected profile display model readiness.
- Added the handoff contract at `docs/architecture/model-handoff-contract.md`.
- The owner-provided scale CAD source is `C:\Users\mahmo\Downloads\SmartNutri_Marina_Scaled.f3d`. Its embedded 1024x1024 preview was extracted with the existing local PyArrow Zstandard decoder, ZIP size/CRC verified, and exported as a pixel-identical PNG with EXIF metadata removed. The original F3D remains untouched. The preview is used in Welcome and connected hardware status; it is the archive preview, not a new Fusion render.
- The owner later supplied `C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale\SmartNutri — Crimson Editorial-project.zip`. Its README, artboard inventory, developer handoff, brand board, design system, states, and relevant app screens were inspected read-only through ZIP APIs. The source archive remains in the canonical checkout and was not copied into this worktree. Bundled JavaScript was not run and no remote requests were made.

## Completed batch: scale preview asset

- Added the sanitized embedded preview at `mobile/smartnutri_app/assets/scale/scale_model_preview.png` and displayed it on Welcome and the connected hardware panel. The retained extraction copy is under ignored app-worktree output storage.
- Flutter widget tests verify the asset resolves. This does not establish a fresh CAD render, physical scale appearance, or a pixel-level comparison against the supplied design archive.

## Completed batch: connected scan updates

- The connected scan view now consumes authenticated session WebSocket snapshots and events, drops stale revisions, refreshes the authoritative snapshot after each new event, and cancels the subscription when the screen is disposed.
- Meal save reads the account's configured timezone, reuses one idempotency command across retries for that session, and displays success only after the service confirms the save.
- No physical scale, camera, or detector was opened. Production source routes remain fail-closed until trusted adapters are configured.

## Completed batch: saved meal details

- Replaced the raw totals map with a readable saved-meal detail view: scale-session total, unassigned mass, per-food attributed grams, nutrient values, source record IDs, and nutrition version.
- Aggregate nutrients appear only when the saved meal marks nutrition complete. Incomplete records show a clear explanation instead of partial totals.
- Saved meal details now open as a focused page. Users can edit attributed ingredient masses with backend revision and idempotency checks, and delete only after confirmation and backend acknowledgement. The UI validates precision, nonnegative values, and total mass; edits preserve the existing unassigned mass and keep attributed mass within the backend's ±0.5 g tolerance. Conflicts refresh the record and require a deliberate re-review. Canonical food-label reassignment is not implemented.

## Completed batch: Crimson Editorial alignment

- Applied the handoff palette, spacing/radius values, field and CTA sizing, bordered card treatment, inset four-tab navigation, and the exact geometric plate mark to the shared Flutter theme and connected views.
- The supplied archive references Manrope externally but includes no deployable local font file. No font was downloaded; the app uses the system Roboto fallback.
- Static design source was inspected, but a rendered screenshot comparison was not completed because the browser host was unavailable. This is source-based implementation, not pixel-level visual verification.

## Completed batch: daily summaries, trends and event review

- Today now shows saved-meal energy against the owner's own target, complete macro totals only, a scan action, a weekly trends entry, and separately reported backend/camera/scale/model readiness. Empty days and incomplete nutrition do not appear as zero intake.
- Added optional energy, protein, carbohydrate and fat goals. The seven-day Trends page requests each date in the account timezone, plots only complete saved-day values, and leaves no-meal or incomplete days blank.
- Connected tabs retain their visited state, and their data futures reload only when the relevant key changes. The scan event list refreshes from the authoritative event endpoint after a resolution and lets an unresolved signed mass change be assigned to a verified catalog food ID.
- Review uses the current session revision and an idempotency key, reuses that command after a failed response, refreshes the session after a result, and disables negative mass assignments that exceed the food's currently attributed mass. The backend remains authoritative for taxonomy and conservation checks.
- The catalog currently exposes food IDs and verified record provenance but no display names or preparation details. Review does not yet provide preparation clarification or a portion correction stepper, so S10 remains partial. No live scale/camera/model session was started.

## Completed batch: live nutrition summaries and food illustrations

- Active meal snapshots now carry each attributed ingredient's current verified nutrition record, source/version provenance, per-food totals, nutrient coverage, and service-computed aggregate totals. Nutrition is marked complete only when every tracked nutrient is present and no measured mass remains unresolved.
- The typed Flutter session parser consumes those fields. The scan page displays measured ingredient masses, per-food energy estimates and record IDs, and shows aggregate nutrition only when the backend marks the snapshot complete.
- Added locally authored vector illustrations for explicitly mapped candidate food IDs and an explanatory plate layout. Illustration placement does not encode mass, model support, or recognition confidence; unmapped IDs use a neutral review icon. Human-readable names and preparation qualifiers cover only the local registry, not the full canonical taxonomy.
- Focused backend tests passed: 35 tests across meal service and API. Flutter tests passed: 18 total; `flutter analyze --no-pub` reported no issues (142.1 s). No package restore, dependency change, download, detector load, camera/scale operation, or APK build occurred in this batch.
- This is a code-level interface update; production nutrition records remain unconfigured, and visual comparison against the supplied design archive and physical/mobile device validation remain unverified.

## Completed batch: USDA SR Legacy catalog foundation

- The owner-approved USDA SR Legacy CSV ZIP was downloaded once from the official FoodData Central source: 6,074,592 bytes, SHA-256 `B80817294B8850530AAEDF2E515C02593B1824F763A0FF356E5C2081643E6FD0`. The ignored archive remains at `outputs/nutrition-source/FoodData_Central_sr_legacy_food_csv_2018-04.zip`; no raw archive or extracted tables are committed.
- Added a digest-pinned, offline curated package with exact FDC IDs, source descriptions, nutrient IDs/units/values, preparation and edible-portion assumptions. The verifier checked its 12 selected rows against the downloaded archive and its CRCs. Runtime code makes no network requests.
- Twelve of the 19 current illustration candidate IDs have provisional exact-record mappings. Seven ambiguous candidates remain unmapped with reasons: generic apple, chicken, fried potato, mixed nuts, dark chocolate, plain biscuit and potato chips. This is not detector/taxonomy coverage. Peel, shell, stems, cooking additions and other edible-mass assumptions are explicit.
- Added an idempotent importer through the existing meal service and returned source description/preparation metadata in catalog responses. Verified USDA records can be used in an explicitly isolated fixture database. Production import rejects provisional mappings and still requires a reviewed taxonomy; no production database was modified.
- Focused backend verification: 40 tests passed across `test_usda_catalog.py`, `test_meal_service.py` and `test_api.py`, with one existing Starlette/httpx deprecation warning. The archive verifier passed for all 12 curated records. The arithmetic check uses a synthetic 52 kcal/100 g record at 150 g = 78 kcal.

## Completed batch: sourced fixture scan and Android debug package

- Added a fixture-only API runner at `backend/api/fixture_runner.py`. It binds Uvicorn to `127.0.0.1:8765`, seeds the curated USDA catalog, and uses only `outputs/fixture-api/smartnutri-fixture.sqlite3`. The production database and production source gates are unchanged.
- Added authenticated device registration to the Flutter client, parsed the latest weight sequence and USDA preparation/provenance metadata, and exposed sequential tare/add controls only when `/health` reports `mode=fixture`. The scan view labels all generated weights and detections as synthetic; production keeps its existing no-source state.
- The fixture workflow submits start, empty tare, 100 g apple, another 50 g apple, and 80 g strawberry through the existing API contract. The backend returns 230 g total, 150 g attributed to the same apple, 80 g strawberry, and 103.6 kcal from the curated reference records; repeating the save returns one meal.
- Backend runner and end-to-end API coverage passed: 42 tests across the catalog, meal service and API modules, with one existing Starlette/httpx deprecation warning. Flutter verification passed all 19 tests, and `flutter analyze --no-pub` reported no issues (135.5 s).
- The Android debug manifest explicitly overrides the main manifest's release-safe `usesCleartextTraffic=false` only in the debug source set. The client accepts HTTP only for loopback/emulator testing when `SMARTNUTRI_ALLOW_LOOPBACK_TEST=true`; the APK default endpoint is `http://127.0.0.1:8765` for an ADB reverse test.
- A first Flutter wrapper build used a JVM property that did not enforce Gradle offline mode. Its log showed HTTP `HEAD` metadata probes for plugin markers; the run was stopped before any artifact body/download was reported. Exact network bytes are unavailable. The successful build used Gradle's explicit `--offline` switch and cached dependencies only: `assembleDebug` succeeded with 49 actionable tasks.
- Debug APK: `mobile/smartnutri_app/build/app/outputs/apk/debug/app-debug.apk`, 150,630,874 bytes, SHA-256 `217F35BF4D9B2348E4690C222EB752776917BEE4B1891F94041ABF8DC0785E14`. `aapt` verified package `org.smartnutri.smartnutri_app`, version `0.1.0`, debuggable status, and Android API 24 minimum. The APK is ignored build output and is not committed.
- Installed and launched on the owner-authorized Samsung SM-A546E running Android 16/API 36. `adb reverse tcp:8765 tcp:8765` and installation succeeded. A real screen capture showed the Welcome and account screens. The user requested a broad visual redesign before account/API/fixture scan flow was exercised on-device; those phone QA steps remain pending for the refreshed APK.
- The owner requested a visual redesign: reduce repeated copy, improve alignment, add original vector artwork and purposeful animation, and remove the 3D scale preview from Welcome. The supplied Crimson archive was read from its ZIP entries (21 artboards, `canvas.json`, README, handoff, design-system, motion and states source); no JavaScript ran and no remote requests were made. A rendered artboard comparison remains unverified.

## Verification

- Python: 112 backend, acquisition and preprocessing tests passed; one existing Starlette/httpx deprecation warning. The manifest-specific rerun passed 14 tests after the full suite.
- Python: the corrected schema-v3 migration test passed and preserves an existing account and session.
- Python dependency check: `pip check` reported no broken requirements.
- Flutter: all 18 app/client tests passed with `flutter test --no-pub`, including typed session nutrition parsing, vector lookup/fallback, idempotent review retry, and negative-removal bounds. Latest `flutter analyze --no-pub` reported no issues (142.1 s).
- Active-session snapshot/API nutrition checks: 35 focused backend tests passed across `tests/backend/test_meal_service.py` and `tests/backend/test_api.py`; one existing Starlette/httpx deprecation warning.
- USDA continuation: 40 focused tests passed across `tests/backend/test_usda_catalog.py`, `tests/backend/test_meal_service.py` and `tests/backend/test_api.py`; the source archive verifier passed for all 12 curated records.
- `flutter build apk --debug --no-pub` was not the successful build path: its JVM offline property did not enforce Gradle offline mode and the attempt was stopped after repository metadata `HEAD` probes. The successful debug package was produced through the existing wrapper with `--offline`; see the fixture-scan batch for artifact size/hash and the incomplete metadata-transfer evidence.
- `git diff --check` passes on the reviewed changes.

## Remaining evidence gates

- Visual side-by-side comparison against the supplied design artboards remains unverified. All archive screens and handoff source were read, and the current app was captured on the physical phone, but the browser host did not provide a usable reference render. The current Welcome still includes the F3D's embedded preview; the owner has requested its removal from the opening screen and a complete visual redesign. A fresh Fusion render remains unverified.
- Android debug APK build, install and launch are verified on the owner-authorized phone. Account creation, live API calls over USB reverse, fixture scan events, save, diary, and screen-size/accessibility checks remain pending on the redesigned APK.
- The manifest gate is implemented, but no trusted published food model is configured or loaded; no inference was run.
- The connected scan consumes the existing WebSocket contract, but the mobile app still cannot start a production session because no trusted camera/scale/model lifecycle is configured. Physical operation and end-to-end food logging remain unverified.
- S05, S07-S10, S12 and S14-S15 remain partial or unverified. Event review supports verified-ID attribution of an unresolved signed change, but it lacks human-readable food/preparation details and the planned correction stepper. A fresh Fusion render, physical device validation, and visual comparison against the supplied artboards remain unverified.
