"""缩略图与拼贴图：给分类复核和后续粗筛用的低 token 图。"""
from __future__ import annotations

import math
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont, ImageOps

SHEET_COLS = 4
SHEET_CELL = 300


def _open(src: Path) -> Image.Image:
    if src.suffix.lower() == ".pdf":
        with pymupdf.open(src) as doc:
            pix = doc[0].get_pixmap(dpi=72)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return Image.open(src)


def make_thumb(src: Path, dst: Path, long_side: int = 420) -> Path:
    """缩略图：按 EXIF 转正，只缩不放，存为 JPEG。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    image = _open(src)
    try:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
        image.save(dst, "JPEG", quality=85)
    finally:
        image.close()
    return dst


def make_contact_sheet(items: list[tuple[int, Path]], dst: Path, cols: int = SHEET_COLS, cell: int = SHEET_CELL) -> Path:
    """把缩略图拼成一张带编号的拼贴图。items：[(编号, 缩略图路径)]。"""
    rows = max(1, math.ceil(len(items) / cols))
    sheet = Image.new("RGB", (cols * cell, rows * cell), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=28)
    for index, (number, thumb) in enumerate(items):
        x0, y0 = (index % cols) * cell, (index // cols) * cell
        with Image.open(thumb) as opened:
            image = opened.convert("RGB")
        image.thumbnail((cell - 16, cell - 40), Image.Resampling.LANCZOS)
        sheet.paste(image, (x0 + (cell - image.width) // 2, y0 + 36 + (cell - 40 - image.height) // 2))
        draw.text((x0 + 6, y0 + 2), str(number), fill=(220, 0, 0), font=font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst, "JPEG", quality=88)
    return dst
