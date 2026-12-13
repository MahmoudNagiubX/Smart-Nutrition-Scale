from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3

import pytest

from backend.api.initialize_assisted_demo_database import initialize_database
from backend.model_handoff import _ASSISTED_DEMO_PROFILE


def _copy_profile(project_root: Path) -> None:
    source_root = Path(__file__).resolve().parents[2]
    source = source_root / _ASSISTED_DEMO_PROFILE
    target = project_root / _ASSISTED_DEMO_PROFILE
    target.parent.mkdir(parents=True)
    shutil.copyfile(source, target)


def test_initializer_requires_approval_and_creates_taxonomy_without_nutrition(tmp_path: Path) -> None:
    _copy_profile(tmp_path)
    database = tmp_path / "outputs" / "assisted-demo-test.sqlite3"
    with pytest.raises(ValueError, match="explicit approval"):
        initialize_database(database, taxonomy_approved=False, project_root=tmp_path)
    assert not database.exists()

    count = initialize_database(database, taxonomy_approved=True, project_root=tmp_path)
    assert count == 83
    with sqlite3.connect(database) as connection:
        taxonomy = connection.execute(
            "SELECT reviewed_by FROM taxonomies WHERE source_mode='production'"
        ).fetchone()
        food_count = connection.execute(
            "SELECT count(*) FROM taxonomy_foods WHERE source_mode='production'"
        ).fetchone()[0]
        nutrition_count = connection.execute(
            "SELECT count(*) FROM nutrition_records WHERE source_mode='production'"
        ).fetchone()[0]
        account_count = connection.execute("SELECT count(*) FROM users").fetchone()[0]
    assert taxonomy == ("owner-approved-assisted-demo-taxonomy",)
    assert food_count == 83
    assert nutrition_count == 0
    assert account_count == 0

    with pytest.raises(FileExistsError, match="refusing to replace"):
        initialize_database(database, taxonomy_approved=True, project_root=tmp_path)
