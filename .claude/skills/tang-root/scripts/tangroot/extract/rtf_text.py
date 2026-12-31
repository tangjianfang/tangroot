"""rtf：用 striprtf 转纯文本。\\'xx 十六进制转义按 GB18030 解码——中文 Windows 上的 RTF 用的是 GBK 代码页。"""
from __future__ import annotations

from pathlib import Path

from striprtf.striprtf import rtf_to_text


def extract_rtf(path: Path) -> str:
    text = rtf_to_text(path.read_bytes().decode("latin-1"), encoding="gb18030", errors="replace")
    return text.replace("\r\n", "\n").strip("\n")
