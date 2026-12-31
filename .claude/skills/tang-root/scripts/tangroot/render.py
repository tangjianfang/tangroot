"""PDF 页渲染：无可靠文字层的页渲染成图；T3 大部头只渲染目录页，待选定页码范围后再渲染其余。"""
from __future__ import annotations

from pathlib import Path

import pymupdf
from PIL import Image

TOC_WORDS = ("目录", "目錄", "目 录", "目 錄")


def select_pages(pages: list, tier: str | None, toc_max: int) -> tuple[list[int], str]:
    """pages：extract_pdf 的 PageText 列表。返回 (要渲染的页码, 说明文案)。"""
    bad = [p.number for p in pages if not p.ok]
    if len(pages) > toc_max and tier == "T3":
        toc = [p.number for p in pages if any(word in p.text for word in TOC_WORDS)]
        return (toc or [1, 2, 3])[:6], "目录页"
    return bad, "无可靠文字层页"


def render_page(path: Path, number: int, long_side: int = 2200) -> Image.Image:
    """渲染第 number 页（从 1 起），长边约 long_side。"""
    if number < 1:
        raise ValueError(f"页码从 1 起，收到 {number}")
    with pymupdf.open(path) as doc:
        page = doc[number - 1]
        zoom = long_side / max(page.rect.width, page.rect.height, 1)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
