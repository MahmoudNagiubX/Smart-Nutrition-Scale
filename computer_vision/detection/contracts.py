from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from typing import Protocol, Sequence

from computer_vision.preprocessing.pipeline import ProcessingResult


class ModelUnavailableError(RuntimeError):
    """Required local model or compatible local runtime is unavailable."""


@dataclass(frozen=True, slots=True)
class Detection:
    canonical_food_id: str
    bbox_xyxy: tuple[float, float, float, float]
    score: float
    frame_id: str
    captured_at: datetime

    def __post_init__(self) -> None:
        if not self.canonical_food_id or not self.frame_id:
            raise ValueError("detection food ID and frame ID are required")
        if self.captured_at.tzinfo is None or self.captured_at.utcoffset() is None:
            raise ValueError("detection capture timestamp must include a timezone")
        if not 0 <= self.score <= 1 or not math.isfinite(self.score):
            raise ValueError("detection confidence must be finite and in [0, 1]")
        x0, y0, x1, y1 = self.bbox_xyxy
        if not all(math.isfinite(value) for value in self.bbox_xyxy) or x1 <= x0 or y1 <= y0:
            raise ValueError("detection box must be finite with positive area")


class Detector(Protocol):
    def detect(self, processed_frame: ProcessingResult) -> Sequence[Detection]: ...
