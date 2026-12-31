"""内容哈希：MD5（清单与缓存的键）与图片感知哈希（近似去重）。"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

BLOCK = 1 << 20


def md5_file(path: Path) -> str:
    """文件的 MD5，32 位小写十六进制。只用于标识与核对，不作安全用途。"""
    digest = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def file_id(md5: str) -> str:
    return "f-" + md5[:8]


def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n).reshape(-1, 1)
    x = np.arange(n).reshape(1, -1)
    matrix = np.cos(np.pi * (2 * x + 1) * k / (2 * n))
    matrix[0, :] *= np.sqrt(0.5)
    return matrix * np.sqrt(2.0 / n)


_DCT32 = _dct_matrix(32)


def phash64(image: Image.Image) -> int:
    """64 位感知哈希：32×32 灰度图做 DCT，取左上 8×8 低频，按中值二值化。"""
    small = np.asarray(image.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float64)
    coeffs = (_DCT32 @ small @ _DCT32.T)[:8, :8].flatten()[1:]  # 去掉直流分量，共 63 位
    bits = coeffs > np.median(coeffs)
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")
