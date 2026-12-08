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
