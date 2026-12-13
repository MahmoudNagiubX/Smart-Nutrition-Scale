# App implementation progress

Updated: 2026-12-13

## Cumulative checklist — final Wi-Fi/runtime acceptance

| ID | Scope | Current evidence and status | Blocker / next action |
|---|---|---|---|
| UX-01 | Crimson Editorial screens, layout and motion | Flutter regression passes; earlier A54 UI review and Today artwork restoration are recorded below. | Install this APK on the A54 and inspect the current build when the phone is available. |
| ART-01 | Food vector art | All 186 active/candidate food IDs are covered by the illustration test; the latest Flutter suite passes 36 tests. | No software gap found; keep model-supported foods distinct from the wider art catalog. |
| API-01 | Auth, sessions, meals, scan and LAN scale safeguards | Full Python suite: 218 passed, 1 Starlette/httpx deprecation warning. Pairing, wrong-HMAC/duplicate telemetry, freshness, tare acknowledgement, reconnect/reboot and scan-pipeline cases are included. A real loopback Uvicorn process returned `api=available`, `mode=production`, `host=loopback`, `camera=not_configured`, `scale=not_configured`, `detector=model_not_ready` at `http://127.0.0.1:8767/api/v1/health`; its database was isolated under ignored `outputs/loopback-production-health/`. | The process was stopped after the check. Production scan remains unavailable until its hardware and model/catalog gates pass. |
| FW-01 | ESP32 Wi-Fi firmware, calibration and tare | Latest configured factor `395.401978` positive counts/gram; owner reports 38-pin ESP32-WROOM-32, HX711 DOUT GPIO32/SCK GPIO33, HX711 3.3 V and external regulated 5 V power. ESP32 core 4.0.0 compile passed at 1,103,945 bytes flash / 52,656 bytes RAM; portable logic assertions pass. | Recheck saved span/check references after upload; old-factor records must be explicitly recalibrated and saved by the owner. Physical wiring, loaded accuracy, return-to-zero and long-duration stability remain unverified. |
| AI-01 | Assisted detector and nutrition | Owner-selected immutable checkpoint was copied to ignored App output and exercised through the frozen evaluator; SHA-256 `9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71`. The App live runner and Flutter did not load it. CPU-only, network-blocked smoke used the frozen 83-class config on one held-out image: 8 candidates, 0 selected-food candidates above threshold. Frozen held-out result is P=80.0%, R=38.5% (60 TP, 15 FP, 96 FN); validation targets were not met. | Snapshot is approved for assisted-demo use. Production loading remains gated; all 14 model-food nutrition mappings still lack reviewed production links. Keep suggestions user-confirmed and nutrition incomplete where no verified record applies. |
| CAM-01 | Weight-triggered capture and recognition | Scan tests verify capture waits for valid stable weight, frame freshness and hand-clear confirmation. Earlier mixed camera/synthetic-weight QA is documented below. | Current AW615 identity/index and availability need re-enumeration before another physical capture; no camera was opened in this batch. |
| APK-01 | Android regression and delivery | `flutter test --no-pub`: 36 passed. `flutter analyze --no-pub`: no issues. Offline Gradle `assembleDebug`: success. APK `mobile/smartnutri_app/build/app/outputs/apk/debug/app-debug.apk`, 165930857 bytes, SHA-256 `3C8780A0D51AAA478912457A47A8AC7FADC0F3FA2084F9092C63B8C266BC7981`; `aapt` confirms package `org.smartnutri.smartnutri_app`, min API 24, target API 36 and `usesCleartextTraffic=false`. | APK is not installed on a phone in this batch. Owner must check phone-to-laptop LAN without phone USB data or `adb reverse`. |
| LAN-01 | Private Wi-Fi acceptance | Debug LAN mode is explicitly compiled; Wi-Fi credentials and per-device HMAC key remain local and `scale_secrets.h` is absent. | The active Wi-Fi profile is Public; no private LAN address/subnet is selected for the demo. Do not bind the LAN runner or change firewall rules. Owner must connect all devices to a trusted private 2.4 GHz LAN and configure secrets locally. |
| HW-01 | Physical tare-to-meal acceptance | The owner procedure and quantitative reference targets are in [live-scale-scan.md](architecture/live-scale-scan.md). The owner reports preliminary empty readings from `-0.10 g` to `+0.08 g`; these are not independently verified. | Pending owner calibration/upload, wall-powered scale with data cable removed, kitchen-scale reference masses, Wi-Fi recovery, phone, camera/model/nutrition gates, empty-plate tare, real capture/recognition and saved-meal check. |
| TRAIN-01 | Training-workspace protection | Training checkout remains on its original branch and HEAD; no tracked changes were made. The existing untracked Crimson archive was left untouched. CPU smoke used the selected immutable artifact with CUDA masked and network blocked. | No training action is authorized by this checklist. |

### Runtime and verification record

The full Python suite used the existing `C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale\venv\Scripts\python.exe` from App source paths, read-only. Python is 3.12.10; FastAPI 0.166.0, Pydantic 2.14.4, HTTPX 0.29.0, Uvicorn 0.56.0, Pillow 13.0.0, Torch 2.11.0+cu128 and Ultralytics 8.4.230 import successfully; `pip check` is clean. The system Python lacks FastAPI; no packages were installed. The one-image smoke set `CUDA_VISIBLE_DEVICES=-1`, confirmed `torch.cuda.is_available() == false`, and blocked network connections. The model snapshot, copied provenance files and smoke outputs are ignored under `outputs/assisted-demo-model/`.

Tracked changes in this batch are limited to the LAN test setup and this checklist. Ignored local output contains the APK, assisted-demo snapshot/evidence, smoke results, isolated test data and loopback health database. No LAN service was bound, camera opened, APK installed, phone accessed, ESP32 flashed, calibration saved or training process touched. ESP32 compile/upload and all physical acceptance remain owner-operated.

## Pre-calibration acceptance checklist

- **Verified in software.** Starting app commit e541ace. Scale sketch and headers matched main 9cec4b2 through app commit 264bea9. Python 199 passed, portable firmware assertions passed, and pip reported no broken requirements. Existing Python and Android toolchain deprecation warnings remain. Active training and main were left untouched.
- **Verified on Samsung A54.** Installed the debug APK over the existing package without clearing data. Verified the Smart Nutrition launcher label and custom icon resources, onboarding validation, registration, sign-in, fixture tare, Scan, Diary, Profile, ingredient details and the refreshed Today screen. Isolated loopback fixture server at 127.0.0.1:8766 with verified ADB reverse. App and server restart preserved the QA account session, goal and saved diary. Debug cleartext is scoped to loopback in Android's network configuration. Release continues to require HTTPS. QA server remains running locally. Native splash timing, physical large-text and rotation checks remain pending.
- **Final Today artwork and APK.** Restored the greeting and larger journal illustration, added a place setting behind the energy dial and cherry, grain and fork details, and linked the illustrated latest meal to Diary. Flutter 25 passed and Dart analysis reported no issues. Cached Gradle completed the offline debug build. APK at mobile/smartnutri_app/build/app/outputs/flutter-apk/app-debug.apk, 165916135 bytes, SHA-256 1620198484692CCEE05A2101719D3672DEEECECF7CBE6C95CF6788B2A9641552.
- **Verified against the running fixture HTTP service.** Duplicate registration, invalid sign-in, goals, registered device, another account denied meal and session access, correction retry, deletion, daily totals and revoked token denial. REST and WebSocket coverage also passed in automated tests. After logout revealed a WebSocket cleanup race, the backend now handles transport disconnect during close. Scans now bind event revision to the before-frame reference rather than a fresh snapshot.
- **Verified real camera with synthetic weight.** Owner confirmed the external AW615 and empty weighing surface, DirectShow listed it alone at index 0. Five separate cycles decoded 1280x720 YUY2 at 10.00 to 10.16 measured FPS using the 30 FPS MJPG request. Direct YUY2 at 10 FPS timed out. Open plus warmup 3.95 to 4.47 s. Representative mean luminance 86.6/255, Laplacian variance 91.7, and clipping 3.3%. The red platform was visible. In the mixed test the first accepted frames followed the final stable sample by 53.5 to 55.1 ms using host receipt timestamps. No detector invocation during unstable samples. Camera closed after each event and at exit. Three additions with the existing coordinator reached 230 g and 103.6 kcal on the A54, with the detector returning preconfigured test classes. The 26.4 s process used 8.3 CPU seconds and sampled peak working set about 140 MiB. One competing fixture UI update was correctly rejected. Physical USB unplug recovery and food image accuracy are pending. The live launcher can select the tested 720p request explicitly.
- **Verified reference nutrition and artwork.** The cached USDA archive verified all 12 curated records. The 83 candidate MyFoodRepo IDs and preparation decisions are in the ignored QA nutrition-link review CSV. Production links await the qualified class manifest and preparation review. The software checks the pinned manifest taxonomy and database coverage in backend/api/live_runner.py. All 186 entries across the reviewed candidate lists have vector artwork. Related foods share artwork families.
- **Blocked for production.** Owner Arduino Verify and Upload, physical HX711 calibration and tare, real known loads, final-model publication and owner review of identity and preparation mappings. The firmware README lists the exact signed factor and zero/span/check evidence required. No hardware commands were sent to the scale.
- **Visual reference.** Reused existing Crimson Editorial artwork and compared against captured older layouts and the supplied HTML structure. A fresh render of the supplied bundled HTML was unavailable in the offline browser run. See ignored outputs/precal-qa for the camera logs, nutrition review and phone evidence.

## UI and backend regression review

- Reviewed the connected routes and fixture API, including onboarding, Today and Trends, scan and nutrition states, Diary and saved detail, Profile and device status. The pre-calibration production gates above remain open.
- A 320 px widget audit at 160% text scaling reproduced Profile overflow. Status rows now stack when width is limited, and all four connected tabs pass the regression.
- A WebSocket poll could advance past a meal event committed between separate reads. The snapshot now precedes the event query, and idle sockets stop polling after a client disconnect. A test reproduces the interleaved write.
- Final checks passed with 200 Python tests, 26 Flutter tests, clean Dart analysis and an offline Android build. The rebuilt APK is 165916482 bytes and its SHA-256 is B754413AB62F3D4F1EFFA29417F288C0E61057DF962E187ECF2EAA75063CB39B.

- Installed the rebuilt APK on the A54 and restarted the loopback fixture service. On the final APK, Today reopened with the saved total, Profile displayed device and target state, and Scan showed the fixture start action. Returned to Today. The app-process log check found no matching fatal errors, ANRs, Flutter overflows or unhandled exceptions.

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
- Installed and launched on the owner-authorized Samsung SM-A546E running Android 16/API 36. `adb reverse tcp:8765 tcp:8765` and installation succeeded. A real screen capture showed the original Welcome and account screens. The subsequent redesign batch below records refreshed visual QA; account/API/fixture flows remain unexercised.
- The owner requested a visual redesign: reduce repeated copy, improve alignment, add original vector artwork and purposeful animation, and remove the 3D scale preview from Welcome. The supplied Crimson archive was read from its ZIP entries (21 artboards, `canvas.json`, README, handoff, design-system, motion and states source); no JavaScript ran and no remote requests were made. A rendered artboard comparison remains unverified.

## Completed batch: Crimson Editorial mobile redesign

- Delegated the visual implementation to Agy with Hydrogen medium reasoning. Codex reviewed the changes, corrected backdrop clipping, added the connected Profile artwork, and checked the final phone captures. No package, font, or image downloads were used; the new illustrations are Flutter `CustomPainter` artwork.
- Reworked the Welcome, sign-in, create-account, Today, Scan, Diary, and Profile screens with a larger rounded system type scale, shorter copy, consistent spacing and card geometry, Crimson editorial background motifs, and original plate, produce, journal, scan-rig, auth, and device illustrations. The Welcome screen no longer displays the F3D scale preview; the original preview remains on the connected device status screen.
- Added screen and tab transitions, press feedback, plate/result/save transitions, and a processing halo tied to real processing state. Motion becomes static when reduced motion is enabled. No fake progress or scan timers were added.
- Flutter tests passed: 21/21. `flutter analyze --no-pub` reported no issues. The debug APK built through the cached Gradle wrapper with explicit `--offline`, installed and launched on the authorized Samsung SM-A546E (Android 16/API 36).
- Final APK: `mobile/smartnutri_app/build/app/outputs/apk/debug/app-debug.apk`, 165,856,195 bytes, SHA-256 `3005F43E0CE028896DD900EFFD42076976D51600E2ED1DB50DA3D1BF1F725C6A`. It is ignored build output and is not committed.
- Final device captures cover Welcome, sign-in, create account, local-preview Today, Scan, Diary and Profile in ignored `outputs/android-qa/`. They confirm the redesigned screens render and the opening view has no 3D scale preview. This was visual UI QA only; account creation, live API, real camera/scale operation, and small/large screen or accessibility qualification were not exercised.
- The supplied artboards were inspected as source, but no usable rendered reference was available for side-by-side comparison. The visual review therefore confirms app rendering, not pixel parity with the archive.

## Completed batch: density, copy and palette refinement — 2026-12-12

- Responded to the owner's report of crowded screens and repeated text. Today now shows one empty-state message and one scan-preview action; Diary uses a compact vector empty state; Scan states device requirements once; Profile keeps connection statuses without repeating the preview limitations. Connected scan and diary empty states were also shortened.
- Reduced Welcome illustration size and tagline length. Updated canvas, warm, cream, subtle and border colors to the approved neutral Crimson Editorial tokens. Existing custom vector art, rounded typography, transitions, press feedback and reduced-motion behavior remain.
- Installed the updated debug APK on the owner-authorized Samsung SM-A546E (Android 16/API 36). Latest captures cover Today, Scan, Diary and Profile. The first Diary tap remained on Today; using the accessibility bounds resolved it, and the screen was captured without opening fixture controls. The app was returned to Today. Captures and UI hierarchy evidence are ignored under `outputs/android-qa-density-20261212/`.
- Flutter tests passed: 23/23. `flutter analyze --no-pub` reported no issues (125.6 s). The offline Gradle wrapper build succeeded with 55 actionable tasks. Latest APK: `mobile/smartnutri_app/build/app/outputs/apk/debug/app-debug.apk`, 165,863,626 bytes, SHA-256 `F38B5DB10AC46753EF3889F6D206A1D246CF95E25058AB844C7E39BEA01313E1`; `aapt` confirms package `org.smartnutri.smartnutri_app`, version `0.1.0`, min API 24 and target API 36. APK remains ignored build output.
- The requested Agy Hydrogen-medium follow-up returned HTTP 429 quota exhaustion before producing an implementation; it was stopped without changing subscription or permissions. This density pass was implemented and reviewed locally.
- One initial `flutter test` command omitted `--no-pub`; Flutter printed dependency resolution/download status and listed `material_color_utilities 0.13.0`, `meta 1.18.3`, `test_api 0.7.12`, and `vector_math 2.4.0`. Exact network bytes cannot be recovered. `pubspec.yaml` and `pubspec.lock` were not changed. All final checks used `--no-pub`; Gradle used explicit `--offline`.
- The earlier live fixture UI attempt remains partial: tare and 100 g plus 50 g raw apple additions were accepted and the app saved one 150 g apple meal, confirmed in the fixture database with no unresolved mass. The intended strawberry action did not submit; no full 230 g or strawberry result is claimed. This latest APK review used the in-memory local preview and did not mutate fixture/API data.
- Stopped the QA fixture API process and removed the `adb reverse tcp:8766` mapping after review. The fixture database, logs and ignored screenshot evidence remain preserved.

## Completed batch: measured ESP32 factor and live tare verification — 2026-12-13

This entry records the then-active `432.413452` factor. The later owner correction to `395.401978` supersedes that value; retain this section as historical evidence only.

- Inspected the HX711 equation and sign/unit convention. The firmware converts `(raw_counts - zero_reference_counts) / counts_per_gram` to grams and now configures the owner-supplied `432.413452` as positive counts per gram. The factor is checked against both saved span and independent check readings when saving and restoring the existing device-bound Preferences record. Incompatible records remain stored and are reported invalid.
- Kept tare as a session offset. `TARE EMPTY` requires a stable calibrated reading, then the firmware confirms a stable near-zero sample; the calibration factor, raw zero reference, and calibration version remain unchanged. No automatic boot tare was added.
- Traced the app button through authenticated `POST /api/v1/scan/live`, the backend live coordinator and scan pipeline, then the fixed USB serial `TARE EMPTY` command and acknowledgement. Added a Flutter HTTP contract regression for the authenticated action and payload. Existing serial tests verify the single fixed command; backend live-flow tests verify acknowledged tare, measured grams, food attribution and the 50 g strawberry nutrition fixture result (16 kcal).
- Added the manual Arduino IDE upload and factor-check instructions in the firmware README, plus the owner-operated tare-to-save physical acceptance procedure in `docs/architecture/live-scale-scan.md`.
- Verification in this batch: portable firmware logic script passed; Python backend/acquisition/computer-vision suite **139 passed** with one existing Starlette/httpx deprecation warning; Flutter suite **27 passed**; `dart analyze lib test` reported **No issues found**. The portable logic check is not an Arduino compile or hardware test.
- The owner-reported factor is interpreted as counts per gram, which matches the firmware equation. The original calibration sketch was not supplied, so its exact unit convention was not independently confirmed. The owner still needs to compile/upload manually and confirm the factor using the device's two reference masses. Physical load-cell/camera operation and production food recognition remain unverified; production scanning still requires a reviewed model, taxonomy and nutrition mapping. No training run or training workspace was modified.

## Completed batch: signed event review and mass correction — 2026-12-13

- The live review picker now shows human-readable food labels and available preparation/source provenance, defaults to the remaining measured change, and supports a signed mass amount with 1 g stepper controls and direct decimal entry. A negative change can only be attributed within the selected food's existing mass. Any unassigned remainder stays visible for review.
- The authenticated API accepts optional `assigned_mass_g`. The backend requires the same sign as the unresolved change, bounds its magnitude by the event remainder, checks the pinned taxonomy and nonnegative food mass, records each allocation, updates the unresolved remainder, and enforces conservation in milligrams. The same idempotency/revision guard applies to partial and full assignments; requests from older clients that omit the field still assign the full remainder.
- Resolution and source event rows can share one session revision. The Flutter client now accepts distinct events at that same revision while ignoring duplicate copies of an event ID. A saved-meal edit screen also has ±1 g controls; its mass summary updates with direct or stepped changes and the backend remains authoritative for the 0.5 g conservation tolerance.
- Regression coverage includes partial positive allocation across two foods, partial signed removal, wrong-sign/over-allocation rejection, HTTP request handling, the mobile signed payload, two foods resolved from one event, and same-revision WebSocket event handling. Final verification: **143 Python tests passed** across backend/acquisition/computer-vision with one existing Starlette/httpx deprecation warning; **31 Flutter tests passed**; `dart analyze lib test` reported **No issues found**; the portable ESP32 logic script passed. These checks do not compile Arduino firmware or exercise hardware.
- No production model, real nutrition identity, or physical observation is inferred from these corrections. Production food recognition and device testing remain owner/model gated.

## Latest calibration factor and weighing regression — 2026-12-13

- Replaced the active factor with `constexpr float CALIBRATION_FACTOR = 395.401978f` and retained the positive counts-per-gram equation. New regression data uses the new factor; a stored reference record representing `432.413452` is rejected and left untouched. Tare remains a separate session offset. No calibration record was saved.
- Updated the hardware record to the owner's confirmed 38-pin ESP32-WROOM-32, selected DOUT GPIO32/SCK GPIO33, HX711 3.3 V and external regulated 5 V configuration. Physical carrier/wiring and logic levels remain uninspected. The reported empty-platform `-0.10 g` to `+0.08 g` range is preliminary owner evidence only.
- Flutter applies a ±0.3 g deadband only to the live display. Required current/saved mass fields now reject missing and non-finite values instead of converting them to `0 g`; signed readings are preserved.
- Verification: full Python suite **218 passed** with one existing Starlette/httpx deprecation warning; Flutter **36 passed**; `flutter analyze --no-pub` clean; portable firmware assertions report failure line `0`; Arduino CLI 1.6.0 with ESP32 core 4.0.0 compiled the Wi-Fi-configured sketch for `esp32:esp32:esp32` using only the placeholder example header. No serial access, upload, tare or hardware operation occurred.
- Offline Android build used explicit LAN-demo and loopback-test defines. APK is 165,930,857 bytes, SHA-256 `3C8780A0D51AAA478912457A47A8AC7FADC0F3FA2084F9092C63B8C266BC7981`. It was not installed on a phone. Backend LAN, real camera/model inference, nutrition results and physical tests remain pending owner configuration and hardware acceptance.

## Verification

- Python: 112 backend, acquisition and preprocessing tests passed; one existing Starlette/httpx deprecation warning. The manifest-specific rerun passed 14 tests after the full suite.
- Python: the corrected schema-v3 migration test passed and preserves an existing account and session.
- Python dependency check: `pip check` reported no broken requirements.
- Flutter: the previous redesign passed 21 tests; the latest density pass passed 23/23 tests. `flutter analyze --no-pub` reported no issues (125.6 s). The earlier 18-test client run covered typed session nutrition parsing, vector lookup/fallback, idempotent review retry, and negative-removal bounds.
- Active-session snapshot/API nutrition checks: 35 focused backend tests passed across `tests/backend/test_meal_service.py` and `tests/backend/test_api.py`; one existing Starlette/httpx deprecation warning.
- USDA continuation: 40 focused tests passed across `tests/backend/test_usda_catalog.py`, `tests/backend/test_meal_service.py` and `tests/backend/test_api.py`; the source archive verifier passed for all 12 curated records.
- A prior `flutter build apk --debug --no-pub` attempt was stopped after repository metadata `HEAD` probes; its JVM offline property did not enforce Gradle offline mode. The latest package was built successfully through the existing wrapper with explicit `--offline` (55 actionable tasks); its digest and metadata are recorded in the density-refinement batch.
- One earlier test invocation in this continuation omitted `--no-pub` and triggered Flutter dependency resolution; four package names were printed, but exact transfer bytes are unknown. Final tests and analysis used `--no-pub`; Gradle ran `--offline`; no lockfile change occurred.
- `git diff --check` passes on the reviewed changes.

## Remaining evidence gates

- Visual side-by-side comparison against the supplied design artboards remains unverified because no usable rendered reference was available. Welcome uses original vector artwork and no longer displays the F3D preview. Latest-device captures cover Today, Scan, Diary and Profile. A fresh Fusion render remains unverified.
- The latest Android debug APK built, installed, launched, and rendered on the authorized phone. A prior APK exercised the fixture service over USB reverse through tare and two apple additions; 150 g apple was saved and confirmed in the fixture database. Strawberry submission and latest-APK live API interaction remain pending. Account creation, small/large screen, accessibility and physical camera/scale checks remain unverified.
- The manifest gate is implemented, but no trusted published food model is configured or loaded; no inference was run.
- The connected scan consumes the existing WebSocket contract, but the mobile app still cannot start a production session because no trusted camera/scale/model lifecycle is configured. Physical operation and end-to-end food logging remain unverified.
- S05, S07-S10, S12 and S14-S15 remain partial or unverified. Review now exposes local food labels and catalog preparation/source fields where records provide them, and supports signed partial allocations with a visible remainder. Full taxonomy label/preparation coverage, production nutrition mapping, physical camera/scale operation and a fresh Fusion render remain unverified; the app UI was visually reviewed on the connected phone.
