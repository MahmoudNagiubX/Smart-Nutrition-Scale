"""Conservative class and location consensus for recorded detections."""

from __future__ import annotations

from dataclasses import dataclass

from backend.meals.contracts import DetectionFrame


@dataclass(frozen=True, slots=True)
class DetectionTrack:
    food_id: str
    bbox_xyxy: tuple[float, float, float, float]
    support: int


@dataclass(slots=True)
class _Track:
    food_id: str
    boxes: list[tuple[float, float, float, float]]

    @property
    def last_box(self) -> tuple[float, float, float, float]:
        return self.boxes[-1]

    @property
    def mean_box(self) -> tuple[float, float, float, float]:
        count = len(self.boxes)
        return tuple(sum(box[index] for box in self.boxes) / count for index in range(4))


def box_iou(
    first: tuple[float, float, float, float], second: tuple[float, float, float, float]
) -> float:
    x0 = max(first[0], second[0])
    y0 = max(first[1], second[1])
    x1 = min(first[2], second[2])
    y1 = min(first[3], second[3])
    intersection = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    first_area = (first[2] - first[0]) * (first[3] - first[1])
    second_area = (second[2] - second[0]) * (second[3] - second[1])
    union = first_area + second_area - intersection
    return intersection / union if union > 0 else 0.0


def consensus_tracks(
    frames: tuple[DetectionFrame, ...], *, minimum_iou: float = 0.35
) -> tuple[DetectionTrack, ...]:
    """Greedily match same-class boxes across frames and retain repeated tracks."""
    tracks: list[_Track] = []
    support_floor = max(2, (len(frames) + 1) // 2)
    for frame in frames:
        used: set[int] = set()
        detections = sorted(frame.detections, key=lambda item: item.score, reverse=True)
        for detection in detections:
            candidates = [
                (box_iou(track.last_box, detection.bbox_xyxy), index)
                for index, track in enumerate(tracks)
                if index not in used and track.food_id == detection.canonical_food_id
            ]
            best_iou, best_index = max(candidates, default=(0.0, -1))
            if best_index >= 0 and best_iou >= minimum_iou:
                tracks[best_index].boxes.append(detection.bbox_xyxy)
                used.add(best_index)
            else:
                tracks.append(_Track(detection.canonical_food_id, [detection.bbox_xyxy]))
                used.add(len(tracks) - 1)
    stable = [
        DetectionTrack(track.food_id, track.mean_box, len(track.boxes))
        for track in tracks
        if len(track.boxes) >= support_floor
    ]
    return tuple(sorted(stable, key=lambda item: (item.food_id, item.bbox_xyxy)))


def _unmatched(
    first: tuple[DetectionTrack, ...], second: tuple[DetectionTrack, ...], minimum_iou: float
) -> tuple[DetectionTrack, ...]:
    """Return tracks in ``first`` with no same-class spatial match in ``second``."""
    matched_second: set[int] = set()
    unmatched: list[DetectionTrack] = []
    for track in first:
        candidates = [
            (box_iou(track.bbox_xyxy, other.bbox_xyxy), index)
            for index, other in enumerate(second)
            if index not in matched_second and other.food_id == track.food_id
        ]
        overlap, index = max(candidates, default=(0.0, -1))
        if index >= 0 and overlap >= minimum_iou:
            matched_second.add(index)
        else:
            unmatched.append(track)
    return tuple(unmatched)


def attribute_food_id(
    before: tuple[DetectionFrame, ...],
    after: tuple[DetectionFrame, ...],
    delta_mg: int,
    *,
    minimum_iou: float = 0.35,
) -> str | None:
    """Identify only one stable added/removed class; otherwise require review.

    A single existing category can explain a same-class mass change even when
    the detector retains one merged box. With multiple categories, a unique
    class-and-location track must appear or disappear. Count change alone is
    never treated as evidence of a food identity.
    """
    if delta_mg == 0:
        return None
    before_tracks = consensus_tracks(before, minimum_iou=minimum_iou)
    after_tracks = consensus_tracks(after, minimum_iou=minimum_iou)
    if delta_mg > 0:
        candidates = _unmatched(after_tracks, before_tracks, minimum_iou)
        classes = {track.food_id for track in candidates}
        if len(classes) == 1:
            return next(iter(classes))
        before_classes = {track.food_id for track in before_tracks}
        after_classes = {track.food_id for track in after_tracks}
        if len(after_classes) == 1 and before_classes == after_classes:
            return next(iter(after_classes))
        return None

    removed = _unmatched(before_tracks, after_tracks, minimum_iou)
    classes = {track.food_id for track in removed}
    if len(classes) == 1:
        return next(iter(classes))
    before_classes = {track.food_id for track in before_tracks}
    after_classes = {track.food_id for track in after_tracks}
    if len(before_classes) == 1 and before_classes == after_classes:
        return next(iter(before_classes))
    return None
