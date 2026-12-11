from __future__ import annotations

from training.dataset_preparation.contracts import Annotation, BBox, SampleRecord
from training.dataset_preparation.myfoodrepo_v24 import assign_grouped_validation


def _record(index: int, food: str, source_class_id: int, group_id: str) -> SampleRecord:
    return SampleRecord(
        source="myfoodrepo_v2.1",
        source_version="kaggle-v24",
        sample_id=f"train:{index}",
        relative_image_path=f"images/{index}.jpg",
        width=16,
        height=12,
        split="train",
        sha256=f"{index + 1:064x}",
        group_id=group_id,
        annotations=(
            Annotation(
                source_class_id=source_class_id,
                canonical_food_id=f"myfoodrepo-v2.1:{food}",
                bbox=BBox(2, 2, 10, 9),
            ),
        ),
        annotation_completeness="complete",
        source_split="train",
    )


def test_grouped_validation_is_repeatable_and_keeps_related_samples_together() -> None:
    records = [
        _record(index, "apple" if index < 10 else "bread", 1 if index < 10 else 2, f"group-{index // 2}")
        for index in range(20)
    ]

    first = assign_grouped_validation(records, seed=17, fraction=0.25)
    second = assign_grouped_validation(records, seed=17, fraction=0.25)

    assert [(record.sample_id, record.split) for record in first] == [
        (record.sample_id, record.split) for record in second
    ]
    assert len(first) == len(records)
    assert {record.split for record in first} == {"train", "val"}
    split_by_group: dict[str, set[str]] = {}
    for record in first:
        assert record.group_id is not None
        split_by_group.setdefault(record.group_id, set()).add(record.split)
    assert all(len(splits) == 1 for splits in split_by_group.values())
    assert {record.annotations[0].canonical_food_id for record in first if record.split == "val"} == {
        "myfoodrepo-v2.1:apple",
        "myfoodrepo-v2.1:bread",
    }
