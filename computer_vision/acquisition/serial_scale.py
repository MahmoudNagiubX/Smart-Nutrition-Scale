"""Pinned ESP32/HX711 stream, read-only unless explicitly configured for tare."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import replace
from datetime import datetime, timezone
import json
import os
import re
import time
from typing import Callable, Protocol

from computer_vision.acquisition.contracts import (
    DeviceReportedError,
    ObservationValidationError,
    SequenceGuard,
    WeightObservation,
    parse_weight_json,
)
from computer_vision.acquisition.sources import SourceError, SourceHealth


_COM_PORT = re.compile(r"^COM[1-9][0-9]{0,2}$", re.IGNORECASE)
_DEVICE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
_MAX_SERIAL_LINE_BYTES = 2048


class SerialLineTransport(Protocol):
    """Small line transport interface so parser behavior can be tested offline."""

    def open(self) -> None: ...

    def read_line(self, timeout_seconds: float, max_bytes: int) -> bytes: ...

    def close(self) -> None: ...


class _DCB(ctypes.Structure):
    _fields_ = [
        ("DCBlength", wintypes.DWORD),
        ("BaudRate", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("wReserved", wintypes.WORD),
        ("XonLim", wintypes.WORD),
        ("XoffLim", wintypes.WORD),
        ("ByteSize", ctypes.c_ubyte),
        ("Parity", ctypes.c_ubyte),
        ("StopBits", ctypes.c_ubyte),
        ("XonChar", ctypes.c_char),
        ("XoffChar", ctypes.c_char),
        ("ErrorChar", ctypes.c_char),
        ("EofChar", ctypes.c_char),
        ("EvtChar", ctypes.c_char),
        ("wReserved1", wintypes.WORD),
    ]


class _COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [
        ("ReadIntervalTimeout", wintypes.DWORD),
        ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
        ("ReadTotalTimeoutConstant", wintypes.DWORD),
        ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
        ("WriteTotalTimeoutConstant", wintypes.DWORD),
    ]


class _WindowsSerialTransport:
    """Read-only Win32 COM transport; opening is always an explicit call."""

    def __init__(self, port: str, baud_rate: int) -> None:
        self._port = port.upper()
        self._baud_rate = baud_rate
        self._handle = None
        self._kernel32 = None
        self._buffer = bytearray()

    @staticmethod
    def _error(operation: str) -> OSError:
        return ctypes.WinError(ctypes.get_last_error(), operation)

    def open(self) -> None:
        if os.name != "nt":
            raise OSError("USB serial capture is supported only on Windows")
        if self._handle is not None:
            raise OSError("serial port is already open")
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        kernel32.GetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(_DCB)]
        kernel32.GetCommState.restype = wintypes.BOOL
        kernel32.BuildCommDCBW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_DCB)]
        kernel32.BuildCommDCBW.restype = wintypes.BOOL
        kernel32.SetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(_DCB)]
        kernel32.SetCommState.restype = wintypes.BOOL
        kernel32.SetCommTimeouts.argtypes = [wintypes.HANDLE, ctypes.POINTER(_COMMTIMEOUTS)]
        kernel32.SetCommTimeouts.restype = wintypes.BOOL
        kernel32.ReadFile.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        kernel32.ReadFile.restype = wintypes.BOOL

        handle = kernel32.CreateFileW(
            f"\\\\.\\{self._port}",
            0xC0000000 if isinstance(self, _TareTransport) else 0x80000000,
            0,
            None,
            3,  # OPEN_EXISTING
            0x80,  # FILE_ATTRIBUTE_NORMAL
            None,
        )
        invalid_handle = ctypes.c_void_p(-1).value
        if handle in (None, 0, invalid_handle):
            raise self._error("CreateFileW")
        self._kernel32 = kernel32
        self._handle = handle
        try:
            dcb = _DCB()
            dcb.DCBlength = ctypes.sizeof(_DCB)
            if not kernel32.GetCommState(handle, ctypes.byref(dcb)):
                raise self._error("GetCommState")
            if not kernel32.BuildCommDCBW(
                f"baud={self._baud_rate} parity=N data=8 stop=1", ctypes.byref(dcb)
            ):
                raise self._error("BuildCommDCB")
            if not kernel32.SetCommState(handle, ctypes.byref(dcb)):
                raise self._error("SetCommState")
            timeouts = _COMMTIMEOUTS(50, 0, 50, 0, 50)
            if not kernel32.SetCommTimeouts(handle, ctypes.byref(timeouts)):
                raise self._error("SetCommTimeouts")
        except Exception:
            self.close()
            raise

    def read_line(self, timeout_seconds: float, max_bytes: int) -> bytes:
        if self._handle is None or self._kernel32 is None:
            raise OSError("serial port is not open")
        deadline = time.monotonic() + timeout_seconds
        while True:
            newline_at = self._buffer.find(b"\n")
            if newline_at >= 0:
                line = bytes(self._buffer[:newline_at]).rstrip(b"\r")
                del self._buffer[: newline_at + 1]
                if len(line) > max_bytes:
                    raise OSError("serial JSON line exceeds its byte limit")
                return line
            if len(self._buffer) > max_bytes:
                self._buffer.clear()
                raise OSError("serial JSON line exceeds its byte limit")
            if time.monotonic() >= deadline:
                raise TimeoutError("serial line did not arrive before timeout")
            chunk = ctypes.create_string_buffer(256)
            received = wintypes.DWORD()
            if not self._kernel32.ReadFile(
                self._handle,
                ctypes.cast(chunk, ctypes.c_void_p),
                len(chunk),
                ctypes.byref(received),
                None,
            ):
                raise self._error("ReadFile")
            if received.value:
                self._buffer.extend(chunk.raw[: received.value])

    def close(self) -> None:
        if self._handle is not None and self._kernel32 is not None:
            self._kernel32.CloseHandle(self._handle)
        self._handle = None
        self._kernel32 = None
        self._buffer.clear()


class _TareTransport(_WindowsSerialTransport):
    """Only this explicit transport can send the fixed empty-plate command."""

    def request_tare(self) -> None:
        write = self._kernel32.WriteFile
        write.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        write.restype = wintypes.BOOL
        command = b"TARE EMPTY\n"
        sent = wintypes.DWORD()
        if not write(self._handle, command, len(command), ctypes.byref(sent), None) or sent.value != len(command):
            raise self._error("WriteFile")


class UsbSerialScaleSource:
    """Read a pinned ESP32/HX711 JSON stream from one explicit COM port.

    The device payload cannot set ``host_received_at``. This adapter assigns it
    at line receipt, validates the exact weight contract, and rejects replayed or
    out-of-order readings. Raw-only or uncalibrated readings remain diagnostics;
    callers must require valid calibration and stability before meal fusion.
    """

    def __init__(
        self,
        port: str,
        *,
        expected_device_id: str,
        baud_rate: int = 115200,
        read_timeout_seconds: float = 1.0,
        max_line_bytes: int = _MAX_SERIAL_LINE_BYTES,
        transport_factory: Callable[[str, int], SerialLineTransport] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        sequence_guard: SequenceGuard | None = None,
    ) -> None:
        if not isinstance(port, str) or not _COM_PORT.fullmatch(port):
            raise ValueError("port must be an explicit Windows COM port such as COM5")
        if not isinstance(expected_device_id, str) or not _DEVICE_ID.fullmatch(expected_device_id):
            raise ValueError("expected_device_id must be a bounded device identifier")
        if isinstance(baud_rate, bool) or not isinstance(baud_rate, int) or not 9600 <= baud_rate <= 921600:
            raise ValueError("baud_rate must be an integer in [9600, 921600]")
        if (
            isinstance(read_timeout_seconds, bool)
            or not isinstance(read_timeout_seconds, (int, float))
            or not 0.05 <= read_timeout_seconds <= 60
        ):
            raise ValueError("read_timeout_seconds must be in [0.05, 60]")
        if isinstance(max_line_bytes, bool) or not isinstance(max_line_bytes, int) or not 64 <= max_line_bytes <= 8192:
            raise ValueError("max_line_bytes must be in [64, 8192]")
        self.port = port.upper()
        self.source_id = f"scale-serial-{self.port}"
        self._expected_device_id = expected_device_id
        self._baud_rate = baud_rate
        self._read_timeout_seconds = float(read_timeout_seconds)
        self._max_line_bytes = max_line_bytes
        self._transport_factory = transport_factory or _WindowsSerialTransport
        self._clock = clock
        self._sequence_guard = sequence_guard or SequenceGuard()
        self._transport: SerialLineTransport | None = None
        self._state = "closed"
        self._error_code: str | None = None
        self._last_sequence: int | None = None
        self._timing_boot: str | None = None
        self._best_offset_ns = 0

    def open(self) -> None:
        if self._state == "ready":
            raise SourceError("source_already_open", "USB serial scale source is already open")
        if self._transport is not None:
            raise SourceError("source_close_required", "close the failed serial source before reopening it")
        transport = self._transport_factory(self.port, self._baud_rate)
        try:
            transport.open()
        except Exception as exc:
            self._state = "error"
            self._error_code = "serial_open_failed"
            raise SourceError(self._error_code, "the explicitly configured COM port could not be opened", recoverable=True) from exc
        self._transport = transport
        self._state = "ready"
        self._error_code = None

    def tare_empty(self, *, ensure_active=lambda: None) -> WeightObservation:
        """An explicit owner confirmation must precede this call. Never retry a write."""
        if not isinstance(self._transport, _TareTransport):
            raise SourceError("read_only", "Tare transport is disabled")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            ensure_active()
            sample = self.read()
            if sample.tare_status == "tared":
                raise SourceError("tare_latched", "End the previous scale session first")
            if (sample.stability_state == "stable" and sample.calibration_status == "valid"
                    and sample.tare_status == "not_tared" and sample.calibrated_grams is not None
                    and 0 < sample.calibrated_grams < 5000):
                break
        else:
            raise SourceError("plate_unstable", "Check plate and calibration")
        ensure_active()
        self._transport.request_tare()
        # Consume pre-command samples up to the matching acknowledgement.
        while time.monotonic() < deadline:
            ensure_active()
            line = self._transport.read_line(self._read_timeout_seconds, self._max_line_bytes)
            try:
                payload = json.loads(line)
            except (ValueError, RecursionError) as exc:
                raise SourceError("tare_protocol", "Invalid acknowledgement") from exc
            if not isinstance(payload, dict):
                raise SourceError("tare_protocol", "Invalid acknowledgement")
            if "reply" in payload:
                if payload.get("device_id") != sample.device_id or payload["reply"] != "tare_pending_zero":
                    raise SourceError("tare_refused", "Scale refused tare")
                break
            queued = parse_weight_json(line, host_received_at=self._clock())
            self._sequence_guard.accept(queued)
            if (queued.device_id, queued.boot_id, queued.calibration_version) != (
                sample.device_id, sample.boot_id, sample.calibration_version
            ):
                raise SourceError("scale_changed", "Scale changed during tare")
        else:
            raise SourceError("tare_timeout", "No acknowledgement")
        while time.monotonic() < deadline:
            ensure_active()
            zero = self.read()
            if zero.boot_id != sample.boot_id:
                raise SourceError("scale_changed", "Scale restarted during tare")
            if zero.tare_status == "tared" and zero.stability_state == "stable":
                if (zero.calibration_version == sample.calibration_version and zero.calibrated_grams is not None
                        and abs(zero.calibrated_grams) <= 0.5):
                    return zero
                raise SourceError("tare_failed", "Zero check failed")
        raise SourceError("tare_timeout", "Zero was not confirmed")

    def read(self) -> WeightObservation:
        if self._state != "ready" or self._transport is None:
            raise SourceError("source_not_ready", "USB serial scale source is not open")
        try:
            line = self._transport.read_line(self._read_timeout_seconds, self._max_line_bytes)
            if not isinstance(line, bytes) or not line or len(line) > self._max_line_bytes:
                raise ObservationValidationError("serial line must be nonempty bytes within its configured limit")
            received_at = self._clock()
            observation = parse_weight_json(line, host_received_at=received_at)
            if observation.device_id != self._expected_device_id:
                raise ObservationValidationError("serial device ID does not match the configured scale")
            self._sequence_guard.accept(observation)
            # Compare elapsed intervals only. The clocks have unrelated origins.
            # A slow camera burst can leave older complete lines in the COM queue.
            offset = time.monotonic_ns() - observation.device_monotonic_ms * 1_000_000
            if self._timing_boot != observation.boot_id:
                self._timing_boot = observation.boot_id
                self._best_offset_ns = offset
            self._best_offset_ns = min(self._best_offset_ns, offset)
            if offset - self._best_offset_ns > 400_000_000:
                observation = replace(observation, stability_state="stale")
        except TimeoutError as exc:
            self._error_code = "serial_read_timeout"
            raise SourceError(self._error_code, "no complete weight event arrived before timeout", recoverable=True) from exc
        except DeviceReportedError as exc:
            self._state = "error"
            self._error_code = "scale_reported_error"
            raise SourceError(self._error_code, "scale firmware reported an acquisition error", recoverable=True) from exc
        except ObservationValidationError as exc:
            self._state = "error"
            self._error_code = "serial_observation_invalid"
            raise SourceError(self._error_code, "serial weight event failed contract or replay validation") from exc
        except OSError as exc:
            self._state = "error"
            self._error_code = "serial_read_failed"
            raise SourceError(self._error_code, "the configured serial stream failed") from exc
        self._last_sequence = observation.sequence
        self._error_code = None
        return observation

    def close(self) -> None:
        transport = self._transport
        self._transport = None
        if transport is not None:
            try:
                transport.close()
            finally:
                self._state = "closed"
                self._error_code = None
                self._last_sequence = None
        else:
            self._state = "closed"
            self._error_code = None
            self._last_sequence = None

    def health(self) -> SourceHealth:
        return SourceHealth(self.source_id, self._state, self._last_sequence, self._error_code)


__all__ = ["SerialLineTransport", "UsbSerialScaleSource"]
