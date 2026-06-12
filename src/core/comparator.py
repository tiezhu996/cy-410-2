from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from src.models.fields import STANDARD_FIELDS
from src.models.schemas import DiffResult, FieldDiff, ItemDiff
from src.utils.validators import normalize_columns


class DataComparator:
    def compare_files(
        self,
        left_file: str,
        right_file: str,
        key: str = "project_name",
        file_format: str | None = None,
    ) -> DiffResult:
        left_frame = self._load(left_file, file_format)
        right_frame = self._load(right_file, file_format)
        return self._diff(left_frame, right_frame, key)

    def _load(self, path: str, file_format: str | None = None) -> pd.DataFrame:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(path)
        detected = file_format or ("excel" if p.suffix.lower() in {".xlsx", ".xls"} else "csv")
        if detected == "excel":
            frame = pd.read_excel(p)
        else:
            frame = pd.read_csv(p)
        return normalize_columns(frame)

    def _diff(self, left: pd.DataFrame, right: pd.DataFrame, key: str) -> DiffResult:
        left_records = self._frame_to_records(left, key)
        right_records = self._frame_to_records(right, key)
        left_keys = set(left_records.keys())
        right_keys = set(right_records.keys())

        only_left = [left_records[k] for k in sorted(left_keys - right_keys)]
        only_right = [right_records[k] for k in sorted(right_keys - left_keys)]

        identical: list[dict[str, Any]] = []
        conflicts: list[ItemDiff] = []

        for shared_key in sorted(left_keys & right_keys):
            left_row = left_records[shared_key]
            right_row = right_records[shared_key]
            field_diffs = self._compare_fields(left_row, right_row)
            if not field_diffs:
                identical.append(left_row)
            else:
                code = left_row.get("project_code") or right_row.get("project_code") or ""
                conflicts.append(
                    ItemDiff(
                        project_name=str(shared_key),
                        project_code=str(code),
                        conflicts=field_diffs,
                    )
                )

        return DiffResult(only_left=only_left, only_right=only_right, identical=identical, conflicts=conflicts)

    def _frame_to_records(self, frame: pd.DataFrame, key: str) -> dict[str, dict[str, Any]]:
        records: dict[str, dict[str, Any]] = {}
        for _, row in frame.iterrows():
            key_value = row.get(key)
            if pd.isna(key_value) or str(key_value).strip() == "":
                continue
            records[str(key_value).strip()] = {col: row[col] for col in STANDARD_FIELDS if col in row.index}
        return records

    def _compare_fields(self, left: dict[str, Any], right: dict[str, Any]) -> list[FieldDiff]:
        diffs: list[FieldDiff] = []
        for field_name in STANDARD_FIELDS:
            left_val = left.get(field_name)
            right_val = right.get(field_name)
            left_norm = self._normalize(left_val)
            right_norm = self._normalize(right_val)
            if left_norm != right_norm:
                diffs.append(FieldDiff(field_name=field_name, left_value=left_val, right_value=right_val))
        return diffs

    @staticmethod
    def _normalize(value: Any) -> str:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return ""
        return str(value).strip()
