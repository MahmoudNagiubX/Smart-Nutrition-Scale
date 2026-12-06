# Camera-aware corruption policy

The fixture-testable augmentation module uses only installed OpenCV and NumPy. It implements bounded deterministic resize loss, Gaussian/motion blur, Gaussian noise, RGB565 quantization, JPEG compression, exposure, gamma, BGR channel shift, shadow, and vignette corruption. Each operation accepts severity 1–5 and a seed and records algorithm/library identity plus a configuration SHA-256.

All implemented corruptions preserve image dimensions and BGR `uint8` shape; normalized boxes and masks remain spatially aligned. No crop, flip, rotation, or other geometric transform is included. Clean labels are copied byte-for-byte and their hashes are checked. The benchmark generator requires a local exported manifest, a split (`val` by default; `test` only when explicitly selected), a maximum of 1,000 samples, an explicit disk budget, and a new output directory. It preflights one image at a time and caps each source image at 16,777,216 pixels and 64 MiB, so decoded image memory does not scale with the selected sample count. It does not mutate raw images, train models, or download files.

Severity values are controlled candidates, not measurements from the GC2145 camera. The generator creates matched corruption variants with the same source IDs and annotation hashes for later evaluation. Do not select corruption strengths from final-test scores. The current workspace has no real dataset, so only synthetic array/JPEG tests ran; there is no corpus benchmark or detector accuracy result.

```powershell
& .\venv\Scripts\python.exe -B -m training.augmentation.benchmark --help
```
