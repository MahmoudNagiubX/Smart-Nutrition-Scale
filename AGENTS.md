# SmartNutri V2.1 project instructions

## Authority and scope

- Before the first work batch, read all of MASTER_PLAN.md. Before each later batch, read the relevant plan sections, docs/progress.md, and the latest phase report. Re-read the full plan whenever it changes or project context is uncertain.
- Follow this authority order: owner-approved scope changes, MASTER_PLAN.md, the current Main Brain execution prompt, then documented decisions. Surface conflicts and request a decision when needed.
- The owner selected a greenfield implementation in this workspace. This supersedes the former repository migration, Phase 00A recovery, and Phase 00B cleanup route. Keep the former repository, its worktrees, datasets, models, and research artifacts untouched. Historical results are not results of this implementation.
- Do not change the agreed architecture or expand scope without approval. Do not implement a product feature in an initialization or audit batch.

## Camera source decision — 2026-12-08

- Camera hardware remains undecided. Do not buy or select the NanoCam/GC2145, a USB webcam, or a phone-camera workflow without the owner's decision.
- Continue with the transport-independent frame contract and deterministic local file fixtures. An optional USB webcam source may be prepared because the installed OpenCV build includes DirectShow and Media Foundation, but it must require an explicit device index and an explicit `open()` call; never auto-detect or auto-open a camera.
- Do not add a Flutter camera plugin or phone-as-camera implementation until the owner selects that source. Do not claim optical quality, camera latency, or physical capture validation from file fixtures or SDK support.
- For the ESP32 scale, prepare source contracts and protocol documentation only. The owner remains responsible for hardware assembly, calibration, Arduino IDE compilation, upload, and operation.

## Work and evidence

- Work through ordered packages with explicit, measurable checkpoints. Preserve existing user files and inspect the exact target before editing.
- Distinguish planned, implemented, tested, and verified work. Record commands, exits, sources, results, limitations, and omissions. Never invent metrics, screenshots, hardware measurements, contributions, or completed phases.
- Run only checks authorized by the current task and plan. Do not install, upgrade, remove, or repair dependencies, train models, flash firmware, accept licenses, or download datasets unless the active phase explicitly authorizes that work.
- Do not add empty tests or placeholder services. Do not commit credentials, private diagnostics, downloaded datasets, model weights, or build output.
- Keep changes inside this workspace. Never modify the master plan to conceal a conflict. Stop on an unexpected repository boundary, secret exposure, unexplained user-file mutation, unsafe operation, or material scope decision.

## Git protocol for every batch

- At batch start, confirm the workspace root, branch, HEAD, and working-tree status. Preserve user changes.
- Review the exact diff and relevant checks before creating a small, accurate commit for each batch that changes files. Stage explicit paths only. Never use broad staging, rewrite prior work, bypass hooks/signing policy, or create an empty commit.
- Use the configured Git identity; never invent an identity or change global Git settings. Keep commits local. Do not add a remote, push, publish, or open a pull request without owner authorization.
- End each batch with the commit SHA, final status, evidence, and remaining gates. A read-only batch has no new commit.

## Owner network, dependency, and firmware gate — 2026-12-06

- The owner reports severely limited bandwidth and approximately 17 GB consumed. For any future authorized implementation batch, an individual download or logically related batch totaling more than 500,000,000 bytes, including transitive dependencies and expected retries, requires explicit owner approval before transfer. Do not split work to evade this limit. Unknown or unbounded transfer sizes also require approval.
- The owner's later urgent restriction is stricter and controls during recovery: stop any in-flight network download immediately using safe cancellation; allow local unpacking to finish only after confirming it needs no network traffic. Make zero new, resumed, or retried downloads, and do not install, reinstall, upgrade, repair, remove, or implicitly fetch dependencies unless the owner explicitly approves the specific action, regardless of size. This applies to packages, tools, toolchains, board cores, drivers, datasets, models, and other payloads.
- Before requesting approval for any future download or install, inspect local environments, wheels, and caches; report the exact items, purpose, source, each estimated size, combined size including transitive dependencies and retries, already cached bytes, remaining transfer, and local alternatives. Wait for explicit approval before proceeding.
- Preserve the consolidated `venv` environment, all downloaded wheels, package caches, temporary package files, and local tool caches. The original `.venv` was removed at the owner's request; the verified `.venv-v2` was moved to `venv`, and `.venv-tools` was removed after confirming it contained only the same pip version. Do not recreate old environments without owner approval. Do not rename/move the retained environment again without explicit owner approval.
- The owner compiles, uploads, and operates ESP32 firmware manually in Arduino IDE. Codex may prepare source and instructions. Do not install PlatformIO, Arduino CLI, ESP-IDF tools, board cores, drivers, or automated flashing infrastructure. Codex does not run an ESP32 firmware build, upload, or device operation; the owner performs those steps manually.
- Use relevant skills already installed locally. Do not download, clone, install, update, vendor, or copy skill collections into the workspace. Report the skills used.
- Commit reviewed local changes in scoped commits with explicit paths. Keep commits local; do not configure remotes, push, or publish.
- Continue independent work with existing local tools and cached source only. Report interrupted transfers and distinguish complete package sizes from partial, resumed, or duplicated cache files; do not claim exact network bytes when they cannot be recovered.

## Owner data/model authorization update — 2026-12-09

- Local FoodSeg103 source: `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\FoodSeg103`. Read the original Parquet source in place. Local audit and candidate annotation conversion are authorized. The mirror/benchmark declares Apache-2.0; upstream source-image rights remain unverified.
- Audited release counts are 4,983 train and 2,135 validation rows. The generated `training/data/foodseg103-candidates` output is ignored working data. It contains semantic-mask-derived boxes marked `reviewed=false` and `annotation_completeness=partial`; it is not training-ready and must not be converted into YOLO labels without manual review and final cross-dataset taxonomy approval.
- MyFoodRepo v2.1 target is `C:\Users\mahmo\Documents\Computer Vision Project\Datasets\MyFoodRepo-v2.1`; no local copy was found. Official AIcrowd rules state CC BY 4.0. The files page/listing requires sign-in and the archive size is not publicly exposed. Unknown-size or over-500,000,000-byte transfer requires specific owner approval; never begin it without an exact total estimate and approval.
- YOLO26s target is `models\pretrained\yolo26s.pt`; the pinned official Hugging Face revision `4558807` was acquired on 2026-12-09 after reporting its 20,422,725-byte estimate. The local file matches SHA-256 `646f8bc3fe0a656803d95c294f7852321748cb29d13466a1af8862e2db384a1b`. The publisher lists AGPL-3.0. A later local diagnostic load/inference passed on CPU and CUDA with network connections blocked; it used COCO class IDs and is not food accuracy. No fine-tuning occurred.
- Owner authorizes dependency resolution and downloads only after reporting exact sizes; batches up to 500,000,000 bytes are authorized after credible estimation. Preserve the existing environment and all caches/wheels. PyArrow 26.0.1 was added solely for the local Parquet audit using one 29,078,866-byte wheel, installed offline without dependencies; the verified wheel remains in `.cache\pip-runtime`.
- On 2026-12-09, `pip install --dry-run --report ... ultralytics==8.4.230` unexpectedly downloaded wheel bodies before the dependency closure had been sized. It fetched 23 unique wheels totaling 68,263,735 bytes and 24 package metadata files totaling 491,999 bytes; exact wire bytes are unavailable. Retries were disabled, the command was canceled with exit 1, and no package was installed. Copies of all wheel and metadata files are preserved under `.cache\pip-runtime\ultralytics-resolution-partial`; leave originals and copies intact and do not install them without explicit owner approval.
- A later `pip install --dry-run --no-index` completed the cached Ultralytics 8.4.230 closure without network access. The 24-wheel install plan is 68,301,250 compressed bytes and 218,051,208 expanded bytes; `h11==0.16.0` was copied from an existing pip HTTP-cache body into the wheelhouse, with the cache source preserved. The owner explicitly approved this exact local install in the execution continuation; it was installed offline with zero network requests. No Torch/CUDA packages were changed.
- Continue unrelated backend/mobile implementation while dataset acquisition is gated. Do not train on the current FoodSeg candidate boxes. Real training still requires approved usable source annotations, a final ready taxonomy, trusted local checkpoint/runtime, and all phase run gates.

## Verified software continuation — 2026-12-09

- The separately size-reported FastAPI/Pydantic/Uvicorn batch contains eleven wheel artifacts totaling 3,533,265 bytes; its estimate included one retry (7,066,530 bytes). It was installed only from preserved local wheels with `--no-index --no-deps --require-hashes`. See `docs/datasets/download-ledger.md` for per-wheel sizes, cache reuse, and network-byte uncertainty. Current `venv` inventory: 57 distributions; snapshot: `.cache/pip-runtime/post-api-install-inventory-20261209.json`. Preserve the environment and all caches. No additional dependency action or transfer is authorized by this status note.
- API v1 now reuses the existing account, goals, and meal services. The runner binds to loopback; production tare and observation writes return `source_unavailable` until a trusted camera/scale adapter exists. Fixture mode requires a separate explicitly named fixture/test database.
- Flutter has a typed REST/WebSocket client and Android Keystore-backed token vault. Release cleartext traffic is disabled; debug cleartext is limited to explicit loopback testing. Android build/device validation has not run.
- The 40,508 FoodSeg103 component boxes remain partial and unreviewed, and upstream image rights remain unresolved. Do not train on them. The COCO diagnostic inference is not a production food-recognition result.
