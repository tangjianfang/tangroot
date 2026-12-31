"""docx：按正文顺序取段落与表格。python-docx 打不开的文件（关系项缺失等）退回直读 word/document.xml。"""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree

import docx


def _local(element) -> str:
    tag = getattr(element, "tag", "")
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""  # XML 注释的 tag 是函数，跳过


def _cell_text(cell) -> str:
    return "".join(node.text or "" for node in cell.iter() if _local(node) == "t").strip().replace("\n", " ").replace("|", "／")


def _table_lines(table) -> list[str]:
    rows = []
    for row in table.iter():
        if _local(row) == "tr":
            cells = [_cell_text(cell) for cell in row if _local(cell) == "tc"]
            if not any(cells):  # 全空的行跳过
                continue
            rows.append("| " + " | ".join(cells) + " |")
    if rows:
        rows.insert(1, "|" + "---|" * (rows[0].count("|") - 1))
    return rows


def _paragraph_text(paragraph) -> str:
    return "".join(node.text or "" for node in paragraph.iter() if _local(node) == "t").strip()


def _lines_from_body(body) -> list[str]:
    """按正文顺序把段落与表格转成文本行；内容控件（sdt）里的内容一并取出。"""
    lines: list[str] = []
    for child in body:  # 直接迭代子元素：python-docx 的 lxml 元素与标准库 Element 都支持
        tag = _local(child)
        if tag == "p":
            text = _paragraph_text(child)
            if text:
                lines.append(text)
        elif tag == "tbl":
            lines.extend(_table_lines(child))
            lines.append("")
        elif tag == "sdt":
            content = next((node for node in child.iter() if _local(node) == "sdtContent"), None)
            if content is not None:
                lines.extend(_lines_from_body(content))
    return lines


def _from_xml(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    body = next((node for node in root.iter() if _local(node) == "body"), root)
    return _lines_from_body(body)


def extract_docx(path: Path) -> tuple[str, str]:
    """返回 (正文, 取文方式)。"""
    try:
        document = docx.Document(str(path))
    except Exception:  # 关系项缺失等损坏：退回直读正文 XML
        lines = _from_xml(path)
        return "\n".join(lines).strip("\n"), "word/document.xml 直读（python-docx 打不开）"
    return "\n".join(_lines_from_body(document.element.body)).strip("\n"), "python-docx"
