"""One explicitly armed, authenticated, short-lived hardware session per laptop."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Event, Lock, Thread
import time
from typing import Callable
from uuid import uuid4

from backend.acquisition.scan_pipeline import MealScanPipeline
from backend.acquisition.lan_scale import LanScaleLink, LanScaleSource
from computer_vision.acquisition.sources import OpenCVCameraSource, SourceError
from computer_vision.acquisition.serial_scale import UsbSerialScaleSource, _TareTransport
from computer_vision.preprocessing.pipeline import ProcessingConfig


@dataclass(frozen=True)
class LiveHardware:
    device_id: str
    taxonomy: str
    scale: Callable
    camera: Callable
    detector: object
    scale_link: LanScaleLink | None = None
    processing: ProcessingConfig = field(default_factory=ProcessingConfig)

    @classmethod
    def configured(cls, *, port, device_id, camera_index, backend, manifest=None, checkpoint_load_approved=False,
                   requested_size=(1920, 1080), scale_transport="usb", scale_link=None, approved_detector=None,
                   processing=None):
        if approved_detector is None:
            if manifest is None:
                raise ValueError("a verified published manifest or explicitly approved assisted detector is required")
            from backend.model_handoff import build_local_yolo_detector
            detector = build_local_yolo_detector(
                manifest, checkpoint_load_approved=checkpoint_load_approved, scan_session_active=False
            )
            taxonomy = manifest.taxonomy_version
        else:
            from computer_vision.detection.yolo_adapter import LocalYoloDetector
            if (
                manifest is not None
                or checkpoint_load_approved is not True
                or not isinstance(approved_detector, LocalYoloDetector)
            ):
                raise ValueError("an assisted detector must be verified, explicitly approved, and loaded while idle")
            detector = approved_detector
            taxonomy = detector.taxonomy_version

        if scale_transport == "usb":
            if not port:
                raise ValueError("explicit USB scale transport requires a COM port")

            def scale():
                return UsbSerialScaleSource(port, expected_device_id=device_id, transport_factory=_TareTransport)
        elif scale_transport == "wifi":
            if scale_link is None or scale_link.device_id != device_id:
                raise ValueError("Wi-Fi scale transport requires the pinned device link")

            def scale():
                return LanScaleSource(scale_link)
        else:
            raise ValueError("scale_transport must be explicitly usb or wifi")

        def camera(session_id):
            return OpenCVCameraSource(camera_index, session_id=session_id, backend=backend,
                                      requested_size=requested_size)

        if processing is not None and not isinstance(processing, ProcessingConfig):
            raise ValueError("processing must be an explicit image-processing configuration")
        return cls(device_id, taxonomy, scale, camera, detector, scale_link, processing or ProcessingConfig())


class Busy(Exception):
    pass


class Stopped(Exception):
    pass


class LiveScan:
    def __init__(
        self,
        hardware,
        meals,
        *,
        change_threshold_g: float = 5.0,
        stability_tolerance_g: float = 2.0,
        stability_window_seconds: float = 7.0,
        stabilization_timeout_seconds: float = 30.0,
    ):
        self.hw, self.meals = hardware, meals
        self.scan_options = {
            "change_threshold_g": change_threshold_g,
            "stability_tolerance_g": stability_tolerance_g,
            "stability_window_seconds": stability_window_seconds,
            "stabilization_timeout_seconds": stabilization_timeout_seconds,
        }
        self.lock = Lock()
        self.stop = Event()
        self.clear = Event()
        self.worker = None
        self.owner = self.session = None
        self.phase = "idle"
        self.deadline = 0
        self.camera = None
        self.camera_epoch = None

    def _active(self):
        return self.worker is not None and self.worker.is_alive()

    def command(self, user, action, session_id):
        with self.lock:
            if action == "start":
                if self._active():
                    raise Busy
                current = self.meals.current_session(user)
                if current is None:
                    current = self.meals.start_session(
                        user, self.hw.device_id, uuid4().hex, source_mode="production",
                        idempotency_key=uuid4().hex, started_at=datetime.now(timezone.utc),
                        taxonomy_version=self.hw.taxonomy,
                    )
                session_id = current.session_id
            current = self.meals.snapshot(user, session_id)
            if (current.device_id != self.hw.device_id or current.taxonomy_version != self.hw.taxonomy
                    or current.source_mode != "production"):
                raise Busy
            same = (user, session_id) == (self.owner, self.session)
            if action in ("tare_empty", "resume"):
                if not same and current.status == "ready" and current.net_mass_g:
                    # A new host process cannot attest the original camera epoch.
                    raise Busy
                if self._active() or current.status != ("awaiting_tare" if action == "tare_empty" else "ready"):
                    raise Busy
                if not same:
                    self.camera = self.hw.camera(session_id)
                    self.camera_epoch = uuid4().hex
                self.owner, self.session = user, session_id
                self.stop.clear()
                self.clear.clear()
                self.deadline = time.monotonic() + 12
                self.phase = "connecting"
                self.worker = Thread(target=self._run, args=(action == "tare_empty",), daemon=True)
                self.worker.start()
                same = True
            elif action == "hands_clear":
                if not same or not self._active() or self.phase != "confirm":
                    raise Busy
                self.phase = "detecting"
                self.clear.set()
            elif action == "stop" and same:
                self.stop.set()
            elif action == "poll" and same:
                self.deadline = time.monotonic() + 12
            return current, self.phase if same else "idle"

    def _progress(self, phase):
        with self.lock:
            if self.stop.is_set() or time.monotonic() >= self.deadline:
                raise Stopped
            if phase != "heartbeat":
                self.phase = phase

    def _hands_clear(self):
        self.clear.clear()
        self._progress("confirm")
        until = time.monotonic() + 15
        while not self.clear.wait(.1):
            self._progress("heartbeat")
            if time.monotonic() >= until:
                raise Stopped
        self._progress("heartbeat")
        return True

    def _run(self, tare):
        final = "idle"
        pipeline = None
        try:
            pipeline = MealScanPipeline(
                self.hw.scale(), self.camera, self.hw.detector, self.meals, camera_epoch=self.camera_epoch,
                processing=self.hw.processing, source_mode="production", live_phase=self._progress, max_source_reads=512,
                **self.scan_options,
            )
            pipeline.start(self.owner, self.session, confirm_empty=tare)
            while pipeline.health.active:
                self._progress("heartbeat")
                result = pipeline.process_next_change(hand_clear_confirmed=self._hands_clear)
                if result is not None and result.status != "ready":
                    final = "review"
                    break
                if pipeline.health.error_code:
                    final = "capture_failed"
        except Stopped:
            pass
        except SourceError as exc:
            final = exc.code if exc.code in {"tare_latched", "plate_unstable", "tare_refused",
                                             "tare_failed", "tare_timeout"} else "source_failed"
        except Exception:
            final = "capture_failed"
        finally:
            if pipeline:
                try:
                    pipeline.close()
                except Exception:
                    final = "source_failed"
            with self.lock:
                self.phase = final

    def stop_session(self, user, session_id):
        with self.lock:
            if (user, session_id) == (self.owner, self.session):
                self.stop.set()

    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join()
