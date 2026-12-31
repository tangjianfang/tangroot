"""txt：按检测到的编码读取。"""
from __future__ import annotations

from pathlib import Path

from tangroot.formats import detect_text_encoding


def extract_txt(path: Path, encoding: str | None = None) -> str:
    raw = path.read_bytes()
    encoding = encoding or detect_text_encoding(raw[:65536]) or "utf-8"
    return raw.decode(encoding, errors="replace").replace("\r\n", "\n").replace("\r", "\n")
