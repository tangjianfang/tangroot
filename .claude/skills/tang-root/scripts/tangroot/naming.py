"""文件命名辅助：归档与文本归档共用的“可读名”。"""
from __future__ import annotations

import re
from pathlib import Path

INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
COPY_TAIL = re.compile(r"(\s*\(\d+\))+\s*$")  # 文件名末尾的 (1)、(1) (2) 等副本后缀


def readable_stem(name: str, limit: int = 40) -> str:
    """可读名：原始文件名去扩展名、去副本后缀、替换非法字符、截断到 limit 个字符。"""
    stem = INVALID_CHARS.sub("_", COPY_TAIL.sub("", Path(name).stem)).strip(" .")
    return stem[:limit].rstrip(" .") or "unnamed"
