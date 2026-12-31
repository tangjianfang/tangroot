"""从二进制文档（doc / ppt / xls 等 OLE 文件）里按文件签名抠出内嵌图片。"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_START = re.compile(rb"\xff\xd8\xff+[\xc0-\xef]")  # 最后一个 ff 是标记前缀，其前的 ff 是填充
MAX_IMAGE_BYTES = 50 * 1024 * 1024


def _png_end(data: bytes, start: int) -> int | None:
    pos = start + 8
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        if data[pos + 4:pos + 8] == b"IEND":
            return pos + 12
        if length > len(data):
            return None
        pos += 12 + length
    return None


def _jpeg_end(data: bytes, start: int) -> int | None:
    """JPEG 结尾：逐个标记段走到 SOS，再在熵编码数据里找 ff d9。

    直接找第一个 ff d9 会撞上 EXIF 缩略图、ICC 配置文件里的假结尾，把真图截断。
    """
    pos = start + 2  # 跳过 SOI
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return None  # 标记流结构已坏
        while pos + 1 < len(data) and data[pos + 1] == 0xFF:  # ff ff 填充（T.81 B.1.1.5）
            pos += 1
        if pos + 2 > len(data):
            return None  # 填充字节一直顶到数据末尾，后面没有真正的标记
        marker = data[pos + 1]
        if marker == 0xD9:
            return pos + 2
        if marker == 0xDA:  # SOS：随后是熵编码数据
            pos += 2 + int.from_bytes(data[pos + 2:pos + 4], "big")
            while pos + 1 < len(data):
                pos = data.find(b"\xff", pos)
                if pos == -1 or pos + 1 >= len(data):
                    return None  # 没有更多 ff，或 ff 正好是最后一个字节（被截断）
                nxt = data[pos + 1]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    pos += 2  # ff 00 填充与重启标记不是真正的段
                elif nxt == 0xD9:
                    return pos + 2
                else:
                    break  # 熵编码里出现新段：交回外层段解析（渐进式 JPEG 有多个 SOS）
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2  # 无长度字段的标记
            continue
        seg_len = int.from_bytes(data[pos + 2:pos + 4], "big")
        if seg_len < 2 or pos + 2 + seg_len > len(data):
            return None
        pos += 2 + seg_len
    return None


def _decode_ok(blob: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(blob)) as probe:
            probe.load()
    except Exception:
        return False
    return True


def carve_images(data: bytes, outdir: Path, prefix: str = "img") -> list[Path]:
    """按签名找出图片字节片段；必须能完整解码才写出。返回写出的文件。"""
    spans = []
    for match in re.finditer(re.escape(PNG_SIGNATURE), data):
        end = _png_end(data, match.start())
        if end:
            spans.append((match.start(), end, ".png"))
    for match in JPEG_START.finditer(data):
        end = _jpeg_end(data, match.start())
        if end is not None and end - match.start() < MAX_IMAGE_BYTES:
            spans.append((match.start(), end, ".jpg"))
    written: list[Path] = []
    reach = -1
    for start, end, suffix in sorted(spans):  # 丢掉嵌在前一张已成功图里的片段
        if start < reach:
            continue
        blob = data[start:end]
        if not _decode_ok(blob):
            continue  # 解码失败的片段不前进 reach：其后紧邻的真图仍有机会被抠出
        reach = end
        outdir.mkdir(parents=True, exist_ok=True)  # 只有真写出时才建目录
        target = outdir / f"{prefix}-{len(written) + 1:02d}{suffix}"
        target.write_bytes(blob)
        written.append(target)
    return written
