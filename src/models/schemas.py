from dataclasses import dataclass, field
from typing import Any


@dataclass
class ImportResult:
    inserted: int
    invalid_rows: list[dict[str, Any]]


@dataclass
class CleanReport:
    normalized: int
    duplicates_removed: int
    defaults_filled: int
    anomalies_marked: int


@dataclass
class StatsResult:
    headers: list[str]
    rows: list[tuple[Any, ...]]


@dataclass
class FieldDiff:
    field_name: str
    left_value: Any
    right_value: Any


@dataclass
class ItemDiff:
    project_name: str
    project_code: str
    conflicts: list[FieldDiff] = field(default_factory=list)


@dataclass
class DiffResult:
    only_left: list[dict[str, Any]]
    only_right: list[dict[str, Any]]
    identical: list[dict[str, Any]]
    conflicts: list[ItemDiff]
