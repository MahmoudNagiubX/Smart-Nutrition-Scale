# Adaptive preprocessing profiles

Thresholds in `computer_vision/preprocessing/profiles.json` are provisional defaults for deterministic fixtures, not GC2145 or deployment settings. No physical camera frame, camera FOV, focus, exposure, or illumination measurement is available.

| Profile | Trigger order | Selected operation |
|---|---|---|
| `invalid` | Malformed/stale/duplicate input; near-black, low-contrast, severely clipped image; or invalid post-enhancement quality | Reject; return no processed image. |
| `low_light` | Mean luminance below 70 or dark fraction at least 0.35 | Gamma 0.68 and CLAHE on luminance. |
| `noisy` | High-pass noise proxy at least 18 | 3x3 median filter. |
| `mild_blur` | Laplacian variance below 40 after prior checks | Conservative 3x3 unsharp mask, amount 0.25. |
| `standard` | None of the prior checks select a profile | Copy pixels unchanged. |

Only one enhancement profile is applied. Limits and strengths live in `ProcessingConfig`; tests use small synthetic arrays/JPEGs. The metrics can misclassify smooth foods or textured scenes, and enhancement may remove detail, amplify artifacts, or change color. No proxy change demonstrates higher detector accuracy. Qualification requires matched real images and the same detector/checkpoint on clean versus processed frames, followed by physical camera trials.
