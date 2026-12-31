"""PDF：逐页判断文字层是否可靠；可靠页取文本，其余页留给 AI 识读。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

CJK_RANGES = ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF))
MIN_CHARS = 50  # 可靠文字层：至少 50 个非空白字符
MIN_CJK = 5  # 至少要有汉字
MIN_READABLE_RATIO = 0.9  # 汉字、字母、数字、常用标点合计占比不低于 90%（乱码、私用区字符多的是坏文字层）
PUNCTUATION = set("，。、；：？！“”‘’（）《》〈〉【】〔〕—…·「」『』,.!?;:()[]{}/\\|-_+=*#@&%$~^'\"<>`")


@dataclass
class PageText:
    number: int  # 页码，从 1 起
    text: str  # 文字层文本；不可靠页为空串
    ok: bool


def is_cjk(char: str) -> bool:
    code = ord(char)
    return any(low <= code <= high for low, high in CJK_RANGES)


def _readable(char: str) -> bool:
    return char.isalnum() or char in PUNCTUATION


def text_layer_ok(text: str) -> bool:
    chars = [c for c in text if not c.isspace()]
    if len(chars) < MIN_CHARS or sum(1 for c in chars if is_cjk(c)) < MIN_CJK:
        return False
    return sum(1 for c in chars if _readable(c)) / len(chars) >= MIN_READABLE_RATIO


def extract_pdf(path: Path) -> list[PageText]:
    pages = []
    with pymupdf.open(path) as doc:
        for number, page in enumerate(doc, 1):
            text = page.get_text("text").strip()
            ok = text_layer_ok(text)
            pages.append(PageText(number, text if ok else "", ok))
    return pages
