from __future__ import annotations

import io
import json
from pathlib import Path
import zipfile

from PIL import Image
import pytest

from scripts.prepare_myfoodrepo_kaggle_v24 import ArchiveError, extract_selected, inspect_archive


TRAIN = "public_training_set_release_2.1"
VALIDATION = "public_validation_set_release_2.1"
COUNTS = {
    TRAIN: {"images": 1, "annotations": 1, "categories": 1},
    VALIDATION: {"images": 1, "annotations": 1, "categories": 1},
}


def _image_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (12, 10), (60, 100, 140)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _coco_bytes(*, duplicate_annotation_id: bool = False, category_name: str = "apple") -> bytes:
    annotations = [
        {"id": 1, "image_id": 1, "category_id": 1, "bbox": [1, 1, 5, 4]},
    ]
    if duplicate_annotation_id:
        annotations.append({"id": 1, "image_id": 1, "category_id": 1, "bbox": [2, 2, 4, 3]})
    document = {
        "images": [{"id": 1, "file_name": "images/a.jpg", "width": 12, "height": 10}],
        "annotations": annotations,
        "categories": [{"id": 1, "name": category_name}],
    }
    return json.dumps(document).encode("utf-8")


def _write_archive(
    path: Path,
    *,
    extra_members: dict[str, bytes] | None = None,
    duplicate_annotation_id: bool = False,
    validation_category_name: str = "apple",
) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for split in (TRAIN, VALIDATION):
            category_name = validation_category_name if split == VALIDATION else "apple"
            archive.writestr(
                f"{split}/annotations.json",
                _coco_bytes(duplicate_annotation_id=duplicate_annotation_id, category_name=category_name),
            )
            archive.writestr(f"{split}/images/a.jpg", _image_bytes())
        archive.writestr(f"{VALIDATION}/images/unreferenced.jpg", _image_bytes())
        for name, data in (extra_members or {}).items():
            archive.writestr(name, data)


def _inspect(path: Path) -> dict[str, object]:
    return inspect_archive(
        path,
        expected_counts=COUNTS,
        expected_archive_bytes=None,
    )


def test_archive_inspection_selects_only_expected_coco_images(tmp_path: Path) -> None:
    archive_path = tmp_path / "dataset.zip"
    _write_archive(archive_path, extra_members={"best_model.pth": b"checkpoint payload"})

    summary = _inspect(archive_path)

    assert summary["archive_member_count"] == 6
    assert summary["selected_member_count"] == 4
    assert summary["_selected_names"] == sorted(
        [
            f"{TRAIN}/annotations.json",
            f"{TRAIN}/images/a.jpg",
            f"{VALIDATION}/annotations.json",
            f"{VALIDATION}/images/a.jpg",
        ]
    )
    assert summary["splits"][TRAIN]["invalid_boxes"] == 0  # type: ignore[index]
    assert summary["splits"][VALIDATION]["unreferenced_image_files"] == 1  # type: ignore[index]


def test_extraction_omits_checkpoint_and_records_provenance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive_path = tmp_path / "dataset.zip"
    _write_archive(archive_path, extra_members={"best_model.pth": b"must not extract"})
    monkeypatch.setattr("scripts.prepare_myfoodrepo_kaggle_v24.EXPORT_AND_TRAIN_RESERVE_BYTES", 0)
    output_root = tmp_path / "extracted"

    summary = extract_selected(
        archive_path,
        output_root,
        expected_counts=COUNTS,
        expected_archive_bytes=None,
    )

    assert summary["extracted_files"] == 4
    assert (output_root / TRAIN / "images/a.jpg").is_file()
    assert (output_root / VALIDATION / "annotations.json").is_file()
    assert not (output_root / VALIDATION / "images/unreferenced.jpg").exists()
    assert not (output_root / "best_model.pth").exists()
    manifest = json.loads((output_root / "source_manifest.json").read_text(encoding="utf-8"))
    assert manifest["archive_sha256"] == summary["archive_sha256"]
    assert manifest["mirror_license_metadata"].startswith("Unknown")
    assert manifest["license_url"].startswith("https://www.aicrowd.com/")


def test_archive_inspection_rejects_path_traversal_member(tmp_path: Path) -> None:
    archive_path = tmp_path / "traversal.zip"
    _write_archive(archive_path, extra_members={"../escape.txt": b"unsafe"})

    with pytest.raises(ArchiveError, match="traversal"):
        _inspect(archive_path)


def test_archive_inspection_rejects_case_insensitive_path_collision(tmp_path: Path) -> None:
    archive_path = tmp_path / "collision.zip"
    _write_archive(archive_path)
    with zipfile.ZipFile(archive_path, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{TRAIN}/Images/a.jpg", _image_bytes())

    with pytest.raises(ArchiveError, match="collision"):
        _inspect(archive_path)


def test_archive_inspection_rejects_duplicate_annotation_ids(tmp_path: Path) -> None:
    archive_path = tmp_path / "duplicate-ids.zip"
    _write_archive(archive_path, duplicate_annotation_id=True)

    with pytest.raises(ArchiveError, match="duplicate COCO annotation ID"):
        _inspect(archive_path)


def test_archive_inspection_rejects_train_validation_category_mismatch(tmp_path: Path) -> None:
    archive_path = tmp_path / "category-mismatch.zip"
    _write_archive(archive_path, validation_category_name="pear")

    with pytest.raises(ArchiveError, match="category IDs/names do not match"):
        _inspect(archive_path)
