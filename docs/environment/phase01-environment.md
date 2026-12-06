# Phase 01 offline environment status

Updated: 2026-12-06. This page replaces the interrupted Phase 01 setup instructions. Recovery was offline. No environment was rebuilt and no package was installed, upgraded, repaired, or downloaded.

## Selected active environment

Use the consolidated interpreter at `C:\Users\mahmo\Documents\Computer Vision Project\Smart Scale\venv\Scripts\python.exe`. It was moved from the verified `.venv-v2` without reinstalling packages. The exact interpreter resolves `sys.prefix` to the new `venv` path, imports the working stack, passes `pip check`, and supplies pytest for the host suite.

| Distribution | Observed in active `venv` | Local verification |
|---|---:|---|
| Python | 3.12.10 x64 | Exact interpreter and prefix verified |
| torch | 2.11.0+cu128 | CUDA available; RTX 4050 Laptop GPU; verifier sum 14 |
| torchvision | 0.26.0+cu128 | CPU/CUDA NMS passed |
| numpy | 2.5.4 | Imported |
| opencv-python | 5.1.0.95 | BGR/RGB conversion and JPEG encode/decode passed |
| Pillow | 13.0.0 | Distribution present |
| pytest | 9.2.0 | Existing host suite: 19 passed |
| pip check | — | Exit 0: `No broken requirements found.` |
| SQLite | — | In-memory `SELECT 3+4` returned 7 |

`venv` is the sole active environment. `.venv-tools` was removed after inspection showed it contained only pip 25.0.1, already present in the moved environment; PlatformIO was not installed. The original `.venv` was removed at the owner's earlier request: it held 78 distributions, including 60 not present in `.venv-v2`. Those packages were not copied or recovered, and no download was made. The active runtime is suitable for the verified host checks, but this is not a claim that the venv is portable or contains future-phase dependencies.

Moving the environment left the `pip.exe` and `pytest.exe` launchers pointing to the prior `.venv-v2` path; both return exit 1. The verified commands are `python -m pip` and `python -m pytest` from `venv\Scripts\python.exe`. No launcher repair or package reinstall was attempted.

## Offline checks

Run the environment smoke checker and host suite with the active interpreter:

```powershell
& .\venv\Scripts\python.exe -B scripts\verify-environment.py
& .\venv\Scripts\python.exe -B -m pytest -q
```

See [Phase 01 evidence](../evaluation/phase01-evidence.md) for results and limitations. The exact package and transfer inventory, repeated-cache evidence, and preserved cache sizes are in the external R1 recovery report.

## Dependency and bandwidth policy

The incomplete runtime/tool requirement files and installer were removed because the active environment is already present and future package intent must be curated in its authorized phase. Observed active versions are recorded above. Preserve `venv`, all wheels and caches, and interrupted transfer files.

The owner reports about 17 GB of bandwidth used. Current recovery makes zero downloads. In future batches, an individual download or related batch above 500,000,000 bytes, including transitive dependencies and retries, needs explicit approval. The owner's stricter urgent restriction controls: no download or dependency modification at any size without explicit approval. Before asking, inspect local caches and report each size, combined transfer estimate, cached bytes, remaining bytes, source, and local alternatives. Full rules are in [AGENTS.md](../../AGENTS.md).

## Firmware toolchain boundary

The owner compiles, uploads, and operates ESP32 firmware manually in Arduino IDE. Codex prepares the source and instructions only. No PlatformIO, Arduino CLI, ESP-IDF, board core, driver, or automatic flashing infrastructure was installed. The scale Arduino sketch has not been compiled or flashed. No camera source was available, so no camera sketch was invented. Exact board/core selection and all physical validation remain with the owner after board identification.
