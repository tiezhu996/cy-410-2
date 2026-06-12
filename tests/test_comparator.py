from pathlib import Path

import pytest

from src.core.comparator import DataComparator
from src.models.fields import STANDARD_FIELDS
from src.store.repository import HeritageRepository

FIXTURES = Path(__file__).parent / "fixtures"


class TestDataComparator:
    def setup_method(self) -> None:
        self.comparator = DataComparator()

    def test_identical_files(self, tmp_path: Path) -> None:
        result = self.comparator.compare_files(
            str(FIXTURES / "sample.csv"),
            str(FIXTURES / "sample.csv"),
        )
        assert len(result.identical) == 2
        assert len(result.only_left) == 0
        assert len(result.only_right) == 0
        assert len(result.conflicts) == 0

    def test_partial_overlap_with_conflicts(self) -> None:
        result = self.comparator.compare_files(
            str(FIXTURES / "sample.csv"),
            str(FIXTURES / "sample_b.csv"),
        )
        conflict_names = {c.project_name for c in result.conflicts}
        assert "青瓷烧制技艺" in conflict_names
        assert "剪纸" in conflict_names

    def test_only_left_and_only_right(self) -> None:
        result = self.comparator.compare_files(
            str(FIXTURES / "sample.csv"),
            str(FIXTURES / "sample_b.csv"),
        )
        right_names = {r["project_name"] for r in result.only_right}
        assert "苏绣" in right_names

    def test_field_diff_detection(self) -> None:
        result = self.comparator.compare_files(
            str(FIXTURES / "sample.csv"),
            str(FIXTURES / "sample_b.csv"),
        )
        qingci = next(c for c in result.conflicts if c.project_name == "青瓷烧制技艺")
        diff_fields = {fd.field_name for fd in qingci.conflicts}
        assert "category" in diff_fields or "inheritor_age" in diff_fields

    def test_custom_key(self) -> None:
        result = self.comparator.compare_files(
            str(FIXTURES / "sample.csv"),
            str(FIXTURES / "sample_b.csv"),
            key="project_code",
        )
        assert len(result.conflicts) >= 1 or len(result.identical) >= 1

    def test_file_not_found(self) -> None:
        with pytest.raises(FileNotFoundError):
            self.comparator.compare_files("nonexistent.csv", str(FIXTURES / "sample.csv"))

    def test_normalize_values(self) -> None:
        left = "  hello  "
        right = "hello"
        assert self.comparator._normalize(left) == self.comparator._normalize(right)

    def test_normalize_none(self) -> None:
        assert self.comparator._normalize(None) == ""


class TestRepositoryUpsert:
    def test_upsert_inserts_new(self, tmp_path: Path) -> None:
        import pandas as pd

        db = str(tmp_path / "test.db")
        repo = HeritageRepository(db)
        frame = pd.DataFrame(
            [{"project_name": "测试", "project_code": "T001", "category": "民俗"}],
            columns=STANDARD_FIELDS,
        )
        count = repo.upsert_frame(frame)
        assert count == 1

    def test_upsert_updates_existing(self, tmp_path: Path) -> None:
        import pandas as pd

        db = str(tmp_path / "test.db")
        repo = HeritageRepository(db)
        frame = pd.DataFrame(
            [{"project_name": "测试", "project_code": "T001", "category": "民俗"}],
            columns=STANDARD_FIELDS,
        )
        repo.insert_frame(frame)
        updated = frame.copy()
        updated["category"] = "传统技艺"
        repo.upsert_frame(updated)
        rows = repo.fetch(where=["project_code=T001"])
        assert len(rows) == 1
        assert rows[0]["category"] == "传统技艺"
