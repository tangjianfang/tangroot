"""xlsx：用 openpyxl 按工作表转 Markdown 表格。"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import openpyxl


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        midnight = (value.hour, value.minute, value.second) == (0, 0, 0)
        return value.strftime("%Y-%m-%d" if midnight else "%Y-%m-%d %H:%M:%S")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip().replace("\n", " ").replace("|", "／")


def format_sheet(title: str, rows) -> list[str]:
    """一个工作表转成 Markdown 表格：全空的行跳过，表头用“列1、列2…”占位。"""
    lines = [f"## 工作表：{title}"]
    body = []
    for row in rows:
        cells = [cell_text(value) for value in row]
        while cells and not cells[-1]:
            cells.pop()
        if cells:
            body.append(cells)
    if body:
        width = max(len(cells) for cells in body)
        lines.append("| " + " | ".join(f"列{i}" for i in range(1, width + 1)) + " |")
        lines.append("|" + "---|" * width)
        lines.extend("| " + " | ".join(cells + [""] * (width - len(cells))) + " |" for cells in body)
    lines.append("")
    return lines


def extract_xlsx(path: Path) -> str:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    lines: list[str] = []
    for sheet in workbook.worksheets:
        lines.extend(format_sheet(sheet.title, sheet.iter_rows(values_only=True)))
    workbook.close()
    return "\n".join(lines).strip("\n")
