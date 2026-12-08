# Host frame processing contract

## Data contract

`computer_vision.preprocessing.decode.FramePacket` carries a stable frame/device/session/event ID, stream sequence, timezone-aware capture timestamp, receiver monotonic timestamp, encoding, immutable payload bytes, and expected dimensions when required. Freshness uses only receiver monotonic time within the same host clock. The device capture timestamp is provenance; it is not compared across unsynchronized clocks.

Supported payloads are JPEG, PNG, raw `rgb24`, raw `bgr24`, and explicitly named `rgb565_le` / `rgb565_be` with the conventional 16-bit RGB565 word layout. Raw formats and RGB565 require explicit dimensions; byte length must exactly match those dimensions. JPEG/PNG header dimensions are checked before full decode. Every successful decode returns contiguous `uint8` BGR pixels. The physical GC2145 mode and byte order remain unknown.

`FrameSourceConfig` accepts `file`, `usb_webcam`, and `mobile_upload`; automated fixture use defaults to file mode, while USB requires an explicit device index. `mobile_upload` is an authenticated API ingress contract and does not add a phone camera plugin. `FileFrameSource` reads a finite explicit JPEG/PNG path list in order, preserving source payload bytes and attaching bounded IDs, dimensions, capture time, and sequence. It does not search directories or loop at end of file. `OpenCVCameraSource` is optional and inert on construction: camera access occurs only after an explicit `open()` with a selected device index. No camera was opened during this phase. Both local sources expose bounded health/error state and feed the same `FramePacket` decoder and preprocessing pipeline.

The implementation uses OpenCV `imdecode` for compressed-image decoding, `cvtColor` for explicit channel conversions, and `CLAHE` only in the selected low-light profile; see the [OpenCV image-codec](https://docs.opencv.org/4.x/d4/da8/group__imgcodecs.html), [color conversion](https://docs.opencv.org/4.x/d8/d01/group__imgproc__color__conversions.html), and [histogram/CLAHE](https://docs.opencv.org/4.x/d6/dc7/group__imgproc__hist.html) references.

## Freshness and quality

`FreshnessGuard` maintains bounded per-device/session state. It rejects duplicate frame IDs, non-increasing sequence values, receiver timestamps in the future, and frames older than the configured receiver-clock age. State eviction is bounded. It does not make repeated observations consensus evidence.

Quality metrics are computed over the configured ROI when present:

- Luminance mean and standard deviation use OpenCV grayscale conversion and have 8-bit intensity units.
- Dark and clipped fractions are proportions of pixels below 40 and above 250, respectively.
- Blur proxy is Laplacian variance in squared 8-bit intensity units.
- Noise proxy is a median-absolute-deviation estimate of the 3x3 Gaussian high-pass residual; it is a texture-sensitive proxy, not a calibrated sensor-noise measurement.
- `luminance_histogram_16` is a 16-bin count histogram over grayscale values 0–255. Its counts sum to the selected image/ROI pixel count; it is descriptive diagnostic data, not a quality score by itself.

Near-black, near-uniform, and severely clipped images are rejected. Other thresholds are provisional and configuration-driven. Smooth food, shadows, specular highlights, compression, motion, and ROI selection can all affect them.

## ROI, transforms and detector ownership

ROI coordinates are normalized `(x, y, width, height)` against the original frame. The pipeline crops once and records the pixel offset. `FrameTransform.to_source_bbox` maps detector boxes back to original frame coordinates. No resize, letterbox, normalization, or RGB conversion is performed in this preprocessing module. The later detector adapter/framework owns its one resize/letterbox step; do not resize a second time upstream. The adapter must preserve BGR/RGB semantics and return original-frame coordinates.

The original payload is immutable; processing creates a separate array and marks the returned processed pixels read-only. Invalid input returns no processed image. Diagnostics are explicit, local, and written only to a new output directory.

## Diagnostic command

```powershell
& .\venv\Scripts\python.exe -B scripts\diagnose-frame.py --image C:\path\to\approved.jpg --output .\outputs\frame-check-001
```

The command accepts JPEG only, does not access a camera or network, refuses an existing output directory, and writes original/processed/comparison PNGs plus a JSON record with source hash, profile, metrics, config hash, rejection, transform, and host-only duration. Use an ignored `outputs/` child or a directory outside the repository. The diagnostic has not been run on a real project image because no approved image is present.
