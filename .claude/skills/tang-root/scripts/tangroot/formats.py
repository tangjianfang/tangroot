"""按文件头识别真实格式。扩展名不可信，只在文件头认不出时作兜底。"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

import olefile

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# (文件头, real_format, media_type)
BY_MAGIC = [
    (b"%PDF-", "pdf", "pdf"),
    (b"{\\rtf", "rtf", "document"),
    (b"Rar!\x1a\x07", "rar", "archive"),
    (b"7z\xbc\xaf'\x1c", "7z", "archive"),
    (b"\xff\xd8\xff", "jpeg", "image"),
    (b"\x89PNG\r\n\x1a\n", "png", "image"),
    (b"GIF8", "gif", "image"),
    (b"BM", "bmp", "image"),
    (b"II*\x00", "tiff", "image"),
    (b"MM\x00*", "tiff", "image"),
]

ZIP_MARKERS = [
    ("word/document.xml", "docx", "document"),
    ("xl/workbook.xml", "xlsx", "spreadsheet"),
    ("ppt/presentation.xml", "pptx", "presentation"),
]

BY_EXTENSION = {
    ".txt": ("txt", "text"),
    ".jpg": ("jpeg", "image"),
    ".jpeg": ("jpeg", "image"),
    ".png": ("png", "image"),
    ".emf": ("emf", "image"),
    ".wmf": ("wmf", "image"),
    ".mp4": ("mp4", "video"),
}


@dataclass(frozen=True)
class Format:
    real_format: str
    media_type: str
    encoding: str | None = None  # 仅文本文件：检测到的编码


def ole_subtype(streams: list[list[str]]) -> tuple[str, str]:
    """OLE 复合文档按内部流名区分。.wps 与 .doc 内部结构相同，统一按 doc 处理。"""
    names = {stream[0] for stream in streams}
    if "PowerPoint Document" in names:
        return "ppt", "presentation"
    if "Workbook" in names or "Book" in names:
        return "xls", "spreadsheet"
    if "WordDocument" in names:
        return "doc", "document"
    return "ole", "other"


def detect_text_encoding(head: bytes) -> str | None:
    """猜测文本编码；不是文本或判断不出时返回 None。多字节字符在 8192 边界被截断时按截断处理。"""
    if not head:
        return None
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    if b"\x00" in head[:8192]:
        return None
    truncated = len(head) >= 8000  # 只有读满 8192 才可能有字符被拦腰截断
    trims = (0, 1, 2, 3, 4) if truncated else (0,)  # 最多裁掉一个 4 字节字符的残尾
    for encoding in ("utf-8-sig", "gb18030"):
        for trim in trims:
            try:
                head[: len(head) - trim].decode(encoding)
                return encoding
            except UnicodeDecodeError:
                continue
    return None


def sniff(path: Path) -> Format:
    with open(path, "rb") as handle:
        head = handle.read(8192)
    for magic, real_format, media_type in BY_MAGIC:
        if head.startswith(magic):
            return Format(real_format, media_type)
    if head.startswith(OLE_MAGIC):
        try:
            with olefile.OleFileIO(str(path)) as ole:
                real_format, media_type = ole_subtype(ole.listdir())
        except Exception:  # 文件头对得上但内容损坏
            return Format("ole", "other")
        return Format(real_format, media_type)
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile:
            return Format("zip", "archive")
        for marker, real_format, media_type in ZIP_MARKERS:
            if marker in names:
                return Format(real_format, media_type)
        return Format("zip", "archive")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return Format("webp", "image")
    if head[4:8] == b"ftyp":
        return Format("mp4", "video")
    if head[40:44] == b" EMF":
        return Format("emf", "image")
    encoding = detect_text_encoding(head)
    if encoding is not None:
        return Format("txt", "text", encoding)
    return Format(*BY_EXTENSION.get(path.suffix.lower(), ("unknown", "other")))
