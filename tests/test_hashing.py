"""MD5、感知哈希、汉明距离。"""
import hashlib

import numpy as np
from PIL import Image

from tangroot.hashing import file_id, hamming, md5_file, phash64


def test_md5_同内容同名不同名结果相同(tmp_path):
    first = tmp_path / "a.pdf"
    second = tmp_path / "a (1).pdf"
    first.write_bytes("唐氏族谱\n".encode("utf-8"))
    second.write_bytes("唐氏族谱\n".encode("utf-8"))
    digest = hashlib.md5("唐氏族谱\n".encode("utf-8")).hexdigest()
    assert md5_file(first) == md5_file(second) == digest
    assert file_id(digest) == "f-" + digest[:8]
    second.write_bytes(b"changed")
    assert md5_file(second) != digest


def _图形(seed: int, size=(640, 480)) -> Image.Image:
    """造一张低频结构明显的灰度图：渐变底加若干大色块。"""
    rng = np.random.default_rng(seed)
    ramp = np.linspace(0, 60, size[0]) * (1 if seed % 2 else -1)
    canvas = 180 + np.tile(ramp, (size[1], 1))
    for _ in range(8):
        w, h = rng.integers(120, 300, size=2)
        x, y = rng.integers(0, size[0] - w), rng.integers(0, size[1] - h)
        canvas[y:y + h, x:x + w] = float(rng.integers(0, 256))
    return Image.fromarray(canvas.astype(np.uint8), "L")


def test_感知哈希_同图缩放压缩后仍相近(tmp_path):
    origin = _图形(1)
    small = tmp_path / "small.jpg"
    origin.resize((512, 384), Image.Resampling.LANCZOS).save(small, "JPEG", quality=70)
    with Image.open(small) as loaded:
        assert hamming(phash64(origin), phash64(loaded)) <= 6


def test_感知哈希_不同图相差很远():
    assert hamming(phash64(_图形(1)), phash64(_图形(2))) > 20
