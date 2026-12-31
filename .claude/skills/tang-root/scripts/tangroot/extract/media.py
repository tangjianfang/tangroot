"""从 zip 类文档（docx / xlsx / pptx）里抽出内嵌图片。"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path


def _natural_key(name: str):
    """image2 排在 image10 前面：按数字大小而不是字典序。"""
    return [(0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", name)]


def extract_zip_media(path: Path, prefix: str, outdir: Path) -> list[Path]:
    with zipfile.ZipFile(path) as archive:
        members = sorted((n for n in archive.namelist() if n.startswith(prefix) and not n.endswith("/")),
                         key=_natural_key)
        if not members:
            return []  # 没有内嵌图片就不建目录
        outdir.mkdir(parents=True, exist_ok=True)
        written = []
        for index, name in enumerate(members, 1):
            target = outdir / f"img-{index:02d}{Path(name).suffix.lower()}"
            target.write_bytes(archive.read(name))
            written.append(target)
    return written
