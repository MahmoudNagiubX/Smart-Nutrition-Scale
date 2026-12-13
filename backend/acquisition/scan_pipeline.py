"""Explicitly started scale-to-camera-to-meal event orchestration."""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
import time
from typing import Callable, Literal
from uuid import uuid4

from backend.meals.contracts import DetectionFrame, MealObservation, MealSnapshot
from backend.meals.service import MealService
from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.acquisition.sources import FrameSource, ScaleSource, SourceError
from computer_vision.detection.contracts import Detection, Detector
from computer_vision.preprocessing.decode import FramePacket
from computer_vision.preprocessing.pipeline import (
    FreshnessGuard,
    ProcessingConfig,
    process_frame,
)


SourceMode = Literal["fixture", "production"]


class WeightStabilityWindow:
    """Require fresh, firmware-stable samples to stay inside a peak-to-peak band."""

    def __init__(
        self,
        *,
        tolerance_g: float = 2.0,
        window_seconds: float = 7.0,
        max_sample_gap_seconds: float = 0.8,
    ) -> None:
        values = (tolerance_g, window_seconds, max_sample_gap_seconds)
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
            for value in values
        ):
            raise ValueError("stability settings must be finite nonnegative numbers")
        if max_sample_gap_seconds == 0:
            raise ValueError("max_sample_gap_seconds must be positive")
        self.tolerance_g = float(tolerance_g)
        self.window_ns = int(float(window_seconds) * 1_000_000_000)
        self.max_gap_ns = int(float(max_sample_gap_seconds) * 1_000_000_000)
        self.started_ns: int | None = None
        self.last_ns: int | None = None
        self.minimum_g = math.inf
        self.maximum_g = -math.inf
        self.first: WeightObservation | None = None
        self.last: WeightObservation | None = None

    def reset(self) -> None:
        self.started_ns = None
        self.last_ns = None
        self.minimum_g = math.inf
        self.maximum_g = -math.inf
        self.first = None
        self.last = None

    def observe(self, weight: WeightObservation, now_ns: int) -> bool:
        if weight.stability_state != "stable":
            self.reset()
            return False
        grams = weight.calibrated_grams
        if isinstance(grams, bool) or not isinstance(grams, (int, float)) or not math.isfinite(grams):
            self.reset()
            return False
        if self.last_ns is not None and (
            now_ns <= self.last_ns or now_ns - self.last_ns > self.max_gap_ns
        ):
            self.reset()
        if self.started_ns is None:
            self.started_ns = now_ns
            self.first = weight
            self.minimum_g = float(grams)
            self.maximum_g = float(grams)
        else:
            self.minimum_g = min(self.minimum_g, float(grams))
            self.maximum_g = max(self.maximum_g, float(grams))
            if self.maximum_g - self.minimum_g > self.tolerance_g:
                self.started_ns = now_ns
                self.first = weight
                self.minimum_g = float(grams)
                self.maximum_g = float(grams)
        self.last_ns = now_ns
        self.last = weight
        return now_ns - self.started_ns >= self.window_ns


class ScanPipelineError(RuntimeError):
    """The local acquisition pipeline cannot safely continue this scan."""


@dataclass(frozen=True, slots=True)
class ScanHealth:
    active: bool
    session_id: str | None
    camera_id: str | None
    last_weight_sequence: int | None
    error_code: str | None


class MealScanPipeline:
    """Fuse validated serial weights and fresh camera bursts through MealService.

    Construction is inert. ``start`` explicitly opens the configured sources
    after the meal session has been tared. The scale source must report a
    calibrated, stable, host-timestamped reading; raw diagnostic counts never
    enter the meal domain. The camera is held only for this active scan session.
    """

    def __init__(
        self,
        scale_source: ScaleSource,
        frame_source: FrameSource,
        detector: Detector,
        meal_service: MealService,
        *,
        processing: ProcessingConfig | None = None,
        source_mode: SourceMode,
        burst_frames: int = 3,
        max_source_reads: int = 64,
        change_threshold_g: float = 5.0,
        stability_tolerance_g: float = 2.0,
        stability_window_seconds: float = 7.0,
        stabilization_timeout_seconds: float = 30.0,
        live_phase: Callable[[str], None] | None = None,
        camera_epoch: str | None = None,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
        freshness_guard: FreshnessGuard | None = None,
    ) -> None:
        if source_mode not in {"fixture", "production"}:
            raise ValueError("source_mode must be fixture or production")
        if isinstance(burst_frames, bool) or not isinstance(burst_frames, int) or not 2 <= burst_frames <= 5:
            raise ValueError("burst_frames must be in [2, 5]")
        if isinstance(max_source_reads, bool) or not isinstance(max_source_reads, int) or not 2 <= max_source_reads <= 4096:
            raise ValueError("max_source_reads must be in [2, 4096]")
        if (
            isinstance(change_threshold_g, bool)
            or not isinstance(change_threshold_g, (int, float))
            or not 0 <= change_threshold_g < math.inf
        ):
            raise ValueError("change_threshold_g must be finite and nonnegative")
        self._change_threshold_g = change_threshold_g
        self._stability_tolerance_g = stability_tolerance_g
        self._stability_window_seconds = stability_window_seconds
        self._stabilization_timeout_seconds = stabilization_timeout_seconds
        if (
            isinstance(stability_tolerance_g, bool)
            or not isinstance(stability_tolerance_g, (int, float))
            or not math.isfinite(stability_tolerance_g)
            or stability_tolerance_g < 0
            or isinstance(stabilization_timeout_seconds, bool)
            or not isinstance(stabilization_timeout_seconds, (int, float))
            or not math.isfinite(stabilization_timeout_seconds)
            or stabilization_timeout_seconds <= 0
        ):
            raise ValueError("stability tolerance and timeout must be finite nonnegative values")
        # Validate the window once, before sources can be opened.
        WeightStabilityWindow(
            tolerance_g=stability_tolerance_g,
            window_seconds=stability_window_seconds,
        )
        self._camera_epoch = camera_epoch
        self._live_phase = live_phase
        self._camera_running = False
        self._baseline_revision: int | None = None
        self._scale_source = scale_source
        self._frame_source = frame_source
        self._detector = detector
        self._meal_service = meal_service
        self._processing = processing or ProcessingConfig()
        self._source_mode = source_mode
        self._burst_frames = burst_frames
        self._max_source_reads = max_source_reads
        self._monotonic_ns = monotonic_ns
        self._freshness = freshness_guard or FreshnessGuard()
        self._user_id: str | None = None
        self._session_id: str | None = None
        self._camera_id: str | None = None
        self._camera_boot_id: str | None = None
        self._baseline_weight: WeightObservation | None = None
        self._baseline_frames: tuple[DetectionFrame, ...] = ()
        self._last_weight_sequence: int | None = None
        self._expected_weight_boot: str | None = None
        self._active = False
        self._used = False
        self._error_code: str | None = None

    @property
    def health(self) -> ScanHealth:
        return ScanHealth(
            active=self._active,
            session_id=self._session_id,
            camera_id=self._camera_id,
            last_weight_sequence=self._last_weight_sequence,
            error_code=self._error_code,
        )

    def start(self, user_id: str, session_id: str, *, confirm_empty: bool = False) -> MealSnapshot:
        """Open both configured sources and arm a fresh pre-event frame burst."""
        if self._active or self._used:
            raise ScanPipelineError("a scan pipeline instance can be started only once")
        snapshot = self._meal_service.snapshot(user_id, session_id)
        if snapshot.source_mode != self._source_mode:
            raise ScanPipelineError("meal session source mode does not match the pipeline")
        if confirm_empty:
            if snapshot.status != "awaiting_tare" or self._live_phase is None:
                raise ScanPipelineError("cannot tare an active session")
        elif snapshot.status != "ready" or not snapshot.tare_acknowledged:
            raise ScanPipelineError("scan requires a ready session with an acknowledged empty-plate tare")
        self._used = True
        self._user_id = user_id
        self._session_id = session_id
        self._expected_weight_boot = snapshot.latest_boot_id
        self._camera_boot_id = self._camera_epoch or uuid4().hex
        scale_open = False
        frame_open = False
        try:
            self._scale_source.open()
            scale_open = True
            if confirm_empty:
                self._live_phase("zeroing")
                zero = self._scale_source.tare_empty(ensure_active=lambda: self._live_phase("heartbeat"))
                snapshot = self._meal_service.acknowledge_tare(
                    user_id, session_id, event_id=uuid4().hex, idempotency_key=uuid4().hex,
                    expected_revision=snapshot.revision, weight=zero,
                    empty_plate_verified=True, tare_acknowledged=True,
                )
                self._expected_weight_boot = zero.boot_id
                self._live_phase("baseline")
            baseline = self._read_stable_weight()
            if baseline.device_id != snapshot.device_id:
                raise ScanPipelineError("scale source device does not match the meal session")
            if self._expected_weight_boot is not None and baseline.boot_id != self._expected_weight_boot:
                raise ScanPipelineError("scale boot changed after tare; start a new meal session")
            if baseline.sequence <= snapshot.latest_weight_sequence:
                raise ScanPipelineError("scale source replayed a reading at or before the acknowledged tare")
            if abs(self._weight_grams(baseline) - float(snapshot.net_mass_g)) > float(self._meal_service.mass_tolerance_g):
                raise ScanPipelineError("scale baseline differs from the stored meal mass")
            self._frame_source.open()
            frame_open = True
            self._baseline_weight = baseline
            self._baseline_revision = snapshot.revision
            self._baseline_frames = self._capture_burst(f"{session_id}-baseline", after=baseline.host_received_at)
            self._camera_running = True
            self._idle_camera()
            self._active = True
            return snapshot
        except Exception as exc:
            self._error_code = "scan_start_failed"
            if frame_open:
                try:
                    self._frame_source.close()
                except Exception:
                    pass
            if scale_open:
                try:
                    self._scale_source.close()
                except Exception:
                    pass
            if isinstance(exc, (ScanPipelineError, SourceError)):
                raise
            raise ScanPipelineError("scan could not be armed with fresh calibrated weight and camera data") from exc

    def _idle_camera(self) -> None:
        if self._live_phase:
            self._frame_source.close()
            self._camera_running = False
            self._live_phase("waiting")

    def process_next_change(
        self, *, hand_clear_confirmed: Callable[[], bool]
    ) -> MealSnapshot | None:
        """Capture one stable weight change, run detector bursts, and commit it.

        ``hand_clear_confirmed`` is queried after stable changed weights and
        before post-event capture. A false result fails closed and releases both
        sources; the caller must not infer hand clearance from detector output.
        """
        if not self._active or self._user_id is None or self._session_id is None:
            raise ScanPipelineError("start an explicit scan session before processing weight changes")
        if not callable(hand_clear_confirmed):
            raise ValueError("hand_clear_confirmed must be a callable checked at capture time")
        baseline = self._baseline_weight
        before_frames = self._baseline_frames
        if baseline is None or self._baseline_revision is None or len(before_frames) < 2:
            raise ScanPipelineError("scan has no valid baseline weight and frame burst")

        try:
            first_change: WeightObservation | None = None
            baseline_grams = self._weight_grams(baseline)
            for _ in range(self._max_source_reads):
                candidate = self._read_weight()
                if candidate.stability_state == "stale":
                    continue
                if abs(self._weight_grams(candidate) - baseline_grams) >= self._change_threshold_g:
                    first_change = candidate
                    break
                if self._live_phase and self._camera_running:
                    self._idle_camera()
            if first_change is None:
                if self._camera_running:
                    self._idle_camera()
                return None

            if self._live_phase:
                self._live_phase("settling")
            stability = WeightStabilityWindow(
                tolerance_g=self._stability_tolerance_g,
                window_seconds=self._stability_window_seconds,
            )
            deadline_ns = self._monotonic_ns() + int(
                self._stabilization_timeout_seconds * 1_000_000_000
            )
            stable = False
            current = first_change
            for _ in range(self._max_source_reads):
                current_grams = self._weight_grams(current)
                if abs(current_grams - baseline_grams) < self._change_threshold_g:
                    # The transient event returned to baseline. Keep waiting for a real change.
                    if self._camera_running:
                        self._idle_camera()
                    return None
                now_ns = self._monotonic_ns()
                if now_ns >= deadline_ns:
                    raise ScanPipelineError("weight did not stabilize within the 30-second scan window")
                stable = stability.observe(current, now_ns)
                if stable:
                    break
                current = self._read_weight()
            if not stable or stability.first is None or stability.last is None:
                raise ScanPipelineError("weight did not stabilize within the bounded sample window")

            capture_weights = [stability.first, stability.last]
            if capture_weights[0].sequence == capture_weights[1].sequence:
                capture_weights[1] = self._read_stable_weight()
            hand_clear = hand_clear_confirmed()
            if not isinstance(hand_clear, bool) or not hand_clear:
                self._error_code = "hand_clear_not_confirmed"
                self.close()
                raise ScanPipelineError("post-event capture stopped because hand clearance was not confirmed")

            if self._live_phase:
                self._live_phase("detecting")
                confirmed = self._read_stable_weight()
                if (
                    abs(self._weight_grams(confirmed) - self._weight_grams(stability.last))
                    > self._stability_tolerance_g
                ):
                    raise ScanPipelineError("load changed before confirmation")
                capture_weights.append(confirmed)

            event_id = f"capture-{uuid4().hex}"
            idempotency_key = f"capture-{uuid4().hex}"
            after_frames = self._capture_burst(event_id, after=capture_weights[-1].host_received_at)
            after_weight = self._read_stable_weight()
            capture_reference = confirmed if self._live_phase else stability.last
            if (
                abs(self._weight_grams(after_weight) - self._weight_grams(capture_reference))
                > self._stability_tolerance_g
            ):
                raise ScanPipelineError("load changed during image inference")
            observation = MealObservation(
                event_id=event_id,
                idempotency_key=idempotency_key,
                user_id=self._user_id,
                device_id=baseline.device_id,
                session_id=self._session_id,
                expected_revision=self._baseline_revision,
                source_mode=self._source_mode,
                before_weight=baseline,
                capture_weights=tuple(capture_weights),
                after_weight=after_weight,
                before_frames=before_frames,
                after_frames=after_frames,
            )
            if self._live_phase:
                self._live_phase("heartbeat")
            result = self._meal_service.apply_observation(observation)
            if result.status != "ready":
                self._error_code = "meal_review_required"
                self.close()
                return result
            try:
                # The committed terminal sequence cannot be reused as the next before-weight.
                fresh = self._read_stable_weight()
                if abs(self._weight_grams(fresh) - float(result.net_mass_g)) > float(self._meal_service.mass_tolerance_g):
                    raise ScanPipelineError("plate changed before a new reference could be captured")
                self._baseline_revision = result.revision
                self._baseline_weight = fresh
                self._baseline_frames = self._capture_burst(f"{self._session_id}-baseline", after=fresh.host_received_at)
                self._idle_camera()
            except Exception:
                self._error_code = "scan_rearm_failed"
                self.close()
            return result
        except Exception as exc:
            if self._active:
                self._error_code = self._error_code or "scan_event_failed"
                try:
                    self.close()
                except Exception:
                    pass
            if isinstance(exc, (ScanPipelineError, SourceError)):
                raise
            raise ScanPipelineError("weight event was not committed by the meal domain") from exc

    def _read_stable_weight(self) -> WeightObservation:
        for _ in range(self._max_source_reads):
            weight = self._read_weight()
            if weight.stability_state != "stable":
                continue
            return weight
        raise ScanPipelineError("no calibrated stable scale reading arrived within the bounded read window")

    def _read_weight(self) -> WeightObservation:
        if self._live_phase:
            self._live_phase("heartbeat")
        weight = self._scale_source.read()
        if not isinstance(weight, WeightObservation):
            raise ScanPipelineError("scale source returned an unsupported observation")
        if weight.status != "ok" or weight.error is not None:
            raise ScanPipelineError("scale source reported an error observation")
        if weight.calibration_status != "valid" or weight.calibrated_grams is None:
            raise ScanPipelineError("scale calibration is missing or invalid; raw counts cannot enter meal fusion")
        if weight.tare_status != "tared":
            raise ScanPipelineError("scale reading is not referenced to the acknowledged session tare")
        if self._expected_weight_boot is not None and weight.boot_id != self._expected_weight_boot:
            raise ScanPipelineError("scale boot identity changed during the active meal session")
        if self._last_weight_sequence is not None and weight.sequence <= self._last_weight_sequence:
            raise ScanPipelineError("scale sequence did not advance")
        self._last_weight_sequence = weight.sequence
        baseline = self._baseline_weight
        if baseline is not None and (
            weight.device_id != baseline.device_id or weight.calibration_version != baseline.calibration_version
        ):
            raise ScanPipelineError("scale identity or calibration changed during capture")
        value = self._weight_grams(weight)
        if (self._live_phase and baseline is not None and not self._camera_running
                and abs(value - self._weight_grams(baseline)) >= self._change_threshold_g):
            self._live_phase("settling")
            self._frame_source.open()
            self._camera_running = True
        return weight

    @staticmethod
    def _weight_grams(weight: WeightObservation) -> float:
        value = weight.calibrated_grams
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ScanPipelineError("scale weight must be a finite calibrated value")
        return float(value)

    def _capture_burst(self, event_id: str, *, after=None) -> tuple[DetectionFrame, ...]:
        if self._session_id is None or self._camera_boot_id is None:
            raise ScanPipelineError("camera capture requires an explicitly started scan")
        accepted: list[DetectionFrame] = []
        max_attempts = self._burst_frames * 3
        for _ in range(max_attempts):
            try:
                packet = self._frame_source.read()
            except SourceError:
                raise
            except Exception as exc:
                raise ScanPipelineError("camera source did not provide a fresh frame") from exc
            if not isinstance(packet, FramePacket) or packet.session_id != self._session_id:
                raise ScanPipelineError("camera frame does not belong to the active meal session")
            if self._camera_id is None:
                self._camera_id = packet.device_id
            elif packet.device_id != self._camera_id:
                raise ScanPipelineError("camera identity changed during the scan session")
            if after is not None and packet.captured_at <= after:
                continue
            if self._live_phase:
                self._live_phase("heartbeat")
            process_packet = replace(packet, event_id=event_id)
            processed = process_frame(
                process_packet,
                self._processing,
                self._freshness,
                self._monotonic_ns(),
            )
            if not processed.valid or processed.transform is None:
                continue
            raw_detections = tuple(self._detector.detect(processed))
            sequence = packet.sequence + 1
            frame_id = f"{self._camera_boot_id}:{sequence}"
            detections: list[Detection] = []
            for detection in raw_detections:
                if detection.frame_id != processed.frame_id or detection.captured_at != packet.captured_at:
                    raise ScanPipelineError("detector returned a stale or cross-frame result")
                detections.append(replace(detection, frame_id=frame_id))
            accepted.append(
                DetectionFrame(
                    camera_id=packet.device_id,
                    boot_id=self._camera_boot_id,
                    sequence=sequence,
                    frame_id=frame_id,
                    captured_at=packet.captured_at,
                    width=processed.transform.source_width,
                    height=processed.transform.source_height,
                    quality_status="accepted",
                    source_mode=self._source_mode,
                    detections=tuple(detections),
                )
            )
            if len(accepted) == self._burst_frames:
                return tuple(accepted)
        raise ScanPipelineError("camera burst did not contain enough fresh, quality-accepted frames")

    def close(self) -> None:
        first_error: Exception | None = None
        for source in (self._frame_source, self._scale_source):
            try:
                source.close()
            except Exception as exc:
                first_error = first_error or exc
        self._active = False
        if first_error is not None:
            raise ScanPipelineError("one or more acquisition sources did not close cleanly") from first_error


__all__ = ["MealScanPipeline", "ScanHealth", "ScanPipelineError", "WeightStabilityWindow"]
