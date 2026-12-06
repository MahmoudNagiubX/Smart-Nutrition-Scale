# Local detector evaluation contract

The evaluation config pins the local checkpoint SHA-256, taxonomy/version/hash, model package version, evaluation split, confidence/IoU settings, output budget, and at least two named local conditions. Each condition supplies a data YAML and manifest/hash. Conditions must contain the same source/sample IDs for the chosen `val` or `test` split and the same annotation hashes. The harness verifies local image/label paths and, when enabled, hashes every image payload before evaluation.

Use matched conditions such as clean-standard, corrupted-standard, clean-adaptive, and corrupted-adaptive. They must use the same detector checkpoint and split IDs. `val` is for configuration/threshold decisions; reserve `test` until the evaluation plan is locked. Corruption variants preserve annotation geometry and hashes. No test-set tuning is allowed.

The actual runner calls Ultralytics validation and records its standard `results_dict` metrics; it does not implement a competing mAP calculation. It also writes one prediction JSONL record for every matched image in bounded batches of 64, with exact source/sample IDs, image and annotation hashes, ground-truth boxes, predicted boxes/scores and the taxonomy class map. It checks checkpoint names against that taxonomy before inference. Fixed-threshold diagnostic error counts classify true positives, class confusion, localization (same-class overlap above the 0.1 floor, lowered only when the configured threshold is below 0.1), duplicates, background false positives, and missed ground-truth boxes; denominators and both thresholds are recorded. These diagnostics do not replace mAP. Per-class metrics support integer-keyed and sequence class-name tables; if the installed framework returns missing, non-finite, or length-mismatched arrays, the summary marks them `PARTIAL` or `UNAVAILABLE` instead of substituting zeros. Framework speed fields are reported as host validation timings only, excluding the separate prediction-recording pass. Known-food acceptance and unknown-food rejection remain explicitly `NOT_COMPUTED` with null denominators until labeled protocols exist.

No `ultralytics` package, checkpoint, or real data is present, so actual inference and metrics are **NOT RUN**. Fixture dry-run validation proves only path/hash/matching logic. It does not report precision, recall, F1, mAP, detection latency, acceptance, unknown rejection, or domain robustness.

Run a local preflight only after filling an owner-reviewed copy of the example config:

```powershell
& .\venv\Scripts\python.exe -B -m training.evaluate --config C:\approved\evaluation.json --dry-run
```

The actual command requires `--run`, `SMARTNUTRI_ALLOW_EVALUATION=1`, an exact installed package version, trusted and rights-reviewed model/data, a new output path, and all local checks. That gate was not activated in this phase.
