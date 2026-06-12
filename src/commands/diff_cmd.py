from __future__ import annotations

from typing import Any

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.core.comparator import DataComparator
from src.models.fields import STANDARD_FIELDS
from src.models.schemas import FieldDiff, ItemDiff
from src.store.repository import HeritageRepository


@click.command(help="比对两个普查数据文件的差异，交互式解决冲突后写回数据库")
@click.option("--left", "left_file", required=True, type=click.Path(exists=True), help="左侧文件路径（来源 A）")
@click.option("--right", "right_file", required=True, type=click.Path(exists=True), help="右侧文件路径（来源 B）")
@click.option("--key", default="project_name", show_default=True, help="用于匹配同名项目的字段")
@click.option("--format", "file_format", type=click.Choice(["csv", "excel"]), help="文件格式（自动检测则留空）")
@click.option("--db", default="heritage.db", show_default=True, help="目标数据库路径")
@click.option("--interactive/--no-interactive", default=True, show_default=True, help="交互式冲突解决")
def diff(left_file: str, right_file: str, key: str, file_format: str | None, db: str, interactive: bool) -> None:
    comparator = DataComparator()
    result = comparator.compare_files(left_file, right_file, key=key, file_format=file_format)
    console = Console()

    console.print(Panel("[bold]数据比对结果[/bold]", expand=False))
    console.print(f"  仅左侧({left_file}): [cyan]{len(result.only_left)}[/cyan] 条")
    console.print(f"  仅右侧({right_file}): [cyan]{len(result.only_right)}[/cyan] 条")
    console.print(f"  完全一致: [green]{len(result.identical)}[/green] 条")
    console.print(f"  存在冲突: [red]{len(result.conflicts)}[/red] 条")

    if result.only_left:
        _print_side_only(console, f"仅左侧 ({left_file})", result.only_left)
    if result.only_right:
        _print_side_only(console, f"仅右侧 ({right_file})", result.only_right)

    if not result.conflicts:
        console.print("\n[green]无冲突，无需解决。[/green]")
        _auto_merge(result, db, console)
        return

    _print_conflicts(console, result.conflicts, left_file, right_file)

    if not interactive:
        console.print("\n[yellow]非交互模式，冲突未解决，仅写入无冲突数据。[/yellow]")
        _auto_merge(result, db, console)
        return

    resolved = _resolve_conflicts(result.conflicts, console, left_file, right_file)
    merged = _build_merged(result, resolved)
    _write_to_db(merged, db, console)


def _print_side_only(console: Console, title: str, items: list[dict[str, Any]]) -> None:
    table = Table(title=title, show_header=True, header_style="bold cyan")
    display_fields = ["project_name", "project_code", "category", "region_province"]
    for f in display_fields:
        table.add_column(f)
    for item in items:
        table.add_row(*[str(item.get(f, "") or "") for f in display_fields])
    console.print(table)


def _print_conflicts(console: Console, conflicts: list[ItemDiff], left_label: str, right_label: str) -> None:
    for idx, item in enumerate(conflicts, 1):
        table = Table(
            title=f"冲突 #{idx}: {item.project_name} (编号: {item.project_code})",
            show_header=True,
            header_style="bold yellow",
        )
        table.add_column("字段", style="bold")
        table.add_column(f"左侧 ({left_label})", style="cyan")
        table.add_column(f"右侧 ({right_label})", style="magenta")
        for fd in item.conflicts:
            left_str = str(fd.left_value) if fd.left_value is not None else "[dim]空[/dim]"
            right_str = str(fd.right_value) if fd.right_value is not None else "[dim]空[/dim]"
            table.add_row(fd.field_name, left_str, right_str)
        console.print(table)


def _resolve_conflicts(
    conflicts: list[ItemDiff], console: Console, left_label: str, right_label: str
) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for idx, item in enumerate(conflicts, 1):
        console.print(f"\n[bold yellow]▶ 解决冲突 #{idx}/{len(conflicts)}: {item.project_name}[/bold yellow]")
        merged: dict[str, Any] = {"project_name": item.project_name, "project_code": item.project_code}
        for fd in item.conflicts:
            choice = _ask_field_choice(fd, console, left_label, right_label)
            merged[fd.field_name] = choice
        identical_fields = set(STANDARD_FIELDS) - {fd.field_name for fd in item.conflicts}
        for field_name in identical_fields:
            merged[field_name] = None
        resolved.append(merged)
    return resolved


def _ask_field_choice(fd: FieldDiff, console: Console, left_label: str, right_label: str) -> Any:
    left_str = str(fd.left_value) if fd.left_value is not None else "空"
    right_str = str(fd.right_value) if fd.right_value is not None else "空"
    console.print(f"  字段 [bold]{fd.field_name}[/bold]:  左侧={left_str}  右侧={right_str}")
    while True:
        choice = click.prompt(
            f"    保留哪一侧？ [L]左侧 / [R]右侧",
            type=str,
            default="L",
        ).strip().upper()
        if choice == "L":
            return fd.left_value
        elif choice == "R":
            return fd.right_value
        else:
            console.print("[red]请输入 L 或 R[/red]")


def _auto_merge(result: Any, db: str, console: Console) -> None:
    all_records = result.only_left + result.only_right + result.identical
    if not all_records:
        console.print("[yellow]没有可写入的数据。[/yellow]")
        return
    _write_to_db(all_records, db, console)


def _build_merged(result: Any, resolved: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = result.only_left + result.only_right + result.identical
    conflict_names = {item.project_name for item in result.conflicts}
    records = [r for r in records if r.get("project_name") not in conflict_names]
    records.extend(resolved)
    return records


def _write_to_db(records: list[dict[str, Any]], db: str, console: Console) -> None:
    import pandas as pd

    frame = pd.DataFrame(records, columns=STANDARD_FIELDS)
    repo = HeritageRepository(db)
    inserted = repo.insert_frame(frame, incremental=True)
    console.print(f"\n[green]已写入数据库 ({db})：合并 {len(records)} 条记录，新增 {inserted} 条[/green]")
