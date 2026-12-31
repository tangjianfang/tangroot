"""解码规范化：EXIF 转正、RGB、可选长边降采样。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps


def load_rgb(path: Path, long_side: int | None = None) -> Image.Image:
    """读图并按 EXIF 方向转正，返回 RGB。long_side 给定时超长边只缩不放。"""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if long_side is not None and max(image.size) > long_side:
        scale = long_side / max(image.size)
        image = image.resize((round(image.width * scale), round(image.height * scale)),
                             Image.Resampling.LANCZOS)
    return image
