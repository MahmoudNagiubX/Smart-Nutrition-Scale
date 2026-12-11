from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import PurePosixPath
from typing import Literal


class DatasetContractError(ValueError):
    """Input data cannot safely satisfy the dataset contract."""


@dataclass(frozen=True, slots=True)
class BBox:
    """Half-open pixel box in the original image coordinate system."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float

    def validate_for(self, width: int, height: int) -> "BBox":
        values = (self.x_min, self.y_min, self.x_max, self.y_max)
        if (
            isinstance(width, bool)
            or isinstance(height, bool)
            or not isinstance(width, int)
            or not isinstance(height, int)
            or width <= 0
            or height <= 0
            or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values)
            or not all(math.isfinite(float(v)) for v in values)
        ):
            raise DatasetContractError("bbox and image dimensions must be finite and positive")
        if self.x_min < 0 or self.y_min < 0 or self.x_max > width or self.y_max > height:
            raise DatasetContractError("bbox is outside image bounds")
        if self.x_max <= self.x_min or self.y_max <= self.y_min:
            raise DatasetContractError("bbox must have positive area")
        return self

    def to_yolo(self, width: int, height: int) -> tuple[float, float, float, float]:
        self.validate_for(width, height)
        box_width = (self.x_max - self.x_min) / width
        box_height = (self.y_max - self.y_min) / height
        center_x = (self.x_min + self.x_max) / (2 * width)
        center_y = (self.y_min + self.y_max) / (2 * height)
        # Keep a tiny serialization margin for boxes touching image edges. The
        # exporter writes a fixed number of decimals, which can otherwise round
        # a mathematically valid edge to just outside [0, 1].
        margin_x = min(1e-9, max(0.0, (1.0 - box_width) / 4.0))
        margin_y = min(1e-9, max(0.0, (1.0 - box_height) / 4.0))
        center_x = min(max(center_x, box_width / 2.0 + margin_x), 1.0 - box_width / 2.0 - margin_x)
        center_y = min(max(center_y, box_height / 2.0 + margin_y), 1.0 - box_height / 2.0 - margin_y)
        return (
            center_x,
            center_y,
            box_width,
            box_height,
        )


@dataclass(frozen=True, slots=True)
class Annotation:
    source_class_id: int | str
    canonical_food_id: str
    bbox: BBox
    provenance: Literal["source_bbox", "semantic_component_candidate"] = "source_bbox"
    reviewed: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.reviewed, bool):
            raise DatasetContractError("annotation reviewed must be boolean")


@dataclass(frozen=True, slots=True)
class SampleRecord:
    source: str
    source_version: str
    sample_id: str
    relative_image_path: str
    width: int
    height: int
    split: str
    sha256: str
    group_id: str | None
    annotations: tuple[Annotation, ...]
    annotation_completeness: Literal["complete", "partial", "unknown"]
    verified_negative: bool = False
    source_split: str | None = None

    def __post_init__(self) -> None:
        if not self.source or not self.source_version or not self.sample_id:
            raise DatasetContractError("source, version, and sample ID are required")
        path = PurePosixPath(self.relative_image_path.replace("\\", "/"))
        if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} or ":" in part for part in path.parts):
            raise DatasetContractError("image path must be a safe relative path")
        if (
            isinstance(self.width, bool)
            or isinstance(self.height, bool)
            or not isinstance(self.width, int)
            or not isinstance(self.height, int)
            or self.width <= 0
            or self.height <= 0
            or not self.split
        ):
            raise DatasetContractError("positive image dimensions and split are required")
        if self.annotation_completeness not in {"complete", "partial", "unknown"}:
            raise DatasetContractError("invalid annotation completeness state")
        if not isinstance(self.verified_negative, bool):
            raise DatasetContractError("verified_negative must be boolean")
        if self.verified_negative and (self.annotation_completeness != "complete" or self.annotations):
            raise DatasetContractError("verified negatives require complete empty annotations")
        if len(self.sha256) != 64 or self.sha256 != self.sha256.lower() or any(c not in "0123456789abcdef" for c in self.sha256):
            raise DatasetContractError("sha256 must contain exactly 64 hexadecimal characters")
        for annotation in self.annotations:
            annotation.bbox.validate_for(self.width, self.height)


@dataclass(frozen=True, slots=True)
class RejectedSample:
    sample_id: str
    reason: str
    detail: str


@dataclass(frozen=True, slots=True)
class AuditIssue:
    sample_id: str
    code: str
    detail: str
    source: str | None = None


@dataclass(frozen=True, slots=True)
class AuditResult:
    accepted: tuple[SampleRecord, ...]
    rejected_sample_ids: tuple[str, ...]
    issues: tuple[AuditIssue, ...]
    class_distribution: dict[str, int]
    split_distribution: dict[str, int]
    duplicate_hashes: dict[str, tuple[str, ...]]
    leakage_groups: dict[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class NearDuplicateCandidate:
    source_a: str
    sample_id_a: str
    source_b: str
    sample_id_b: str
    hamming_distance: int
