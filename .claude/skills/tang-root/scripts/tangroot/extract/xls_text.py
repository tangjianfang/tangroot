"""xls：用 xlrd 按工作表转 Markdown 表格。"""
from __future__ import annotations

from pathlib import Path

import xlrd
from xlrd.xldate import xldate_as_datetime

from tangroot.extract.xlsx_text import format_sheet

EMPTY_KINDS = (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR)


def _cell_text(book, value, kind) -> str:
    if kind in EMPTY_KINDS:
        return ""
    if kind == xlrd.XL_CELL_DATE:
        return xldate_as_datetime(value, book.datemode).strftime("%Y-%m-%d")
    if kind == xlrd.XL_CELL_NUMBER and float(value).is_integer():
        return str(int(value))
    return str(value).strip().replace("\n", " ").replace("|", "／")


def extract_xls(path: Path) -> str:
    book = xlrd.open_workbook(str(path))
    lines: list[str] = []
    for sheet in book.sheets():
        rows = ([_cell_text(book, sheet.cell_value(r, c), sheet.cell_type(r, c)) for c in range(sheet.ncols)]
                for r in range(sheet.nrows))
        lines.extend(format_sheet(sheet.name, rows))
    return "\n".join(lines).strip("\n")
