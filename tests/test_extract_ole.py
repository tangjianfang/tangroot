"""xls 取文、doc/wps 取文、按文件签名抠内嵌图片。"""
import io
import os
from pathlib import Path

import pytest
import xlwt
from PIL import Image

from tangroot.extract.dispatch import extract_document
from tangroot.extract.ole_images import carve_images
from tangroot.extract.ole_text import extract_ole_text
from tangroot.extract.xls_text import extract_xls
from helpers import jpeg_bytes


def test_xls_转成表格(tmp_path):
    book = xlwt.Workbook()
    sheet = book.add_sheet("字辈")
    sheet.write(0, 0, "世次")
    sheet.write(0, 1, "字辈")
    sheet.write(1, 0, "一")
    sheet.write(1, 1, "胜")
    path = tmp_path / "谱.xls"
    book.save(str(path))
    assert extract_xls(path).splitlines() == [
        "## 工作表：字辈", "| 列1 | 列2 |", "|---|---|", "| 世次 | 字辈 |", "| 一 | 胜 |"]


def test_按签名抠出内嵌图片并丢弃坏片段(tmp_path):
    good_png = io.BytesIO()
    Image.new("RGB", (20, 10), (1, 2, 3)).save(good_png, "PNG")
    blob = (b"junk\x89PNG\r\n\x1a\nbroken" + good_png.getvalue() + b"middle" + jpeg_bytes((9, 9, 9))
            + b"\xff\xd8\xff\xc0truncated\xff\xd9")
    written = carve_images(blob, tmp_path / "images")
    assert [p.name for p in written] == ["img-01.png", "img-02.jpg"]
    with Image.open(written[0]) as image:
        assert image.size == (20, 10)


def test_doc_取文失败时给出原因(tmp_path):
    bad = tmp_path / "bad.doc"
    bad.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    text, error = extract_ole_text(bad)
    assert text is None and error


def test_ppt_只抽图片并给出提示(tmp_path):
    good_png = io.BytesIO()
    Image.new("RGB", (20, 10), (4, 5, 6)).save(good_png, "PNG")
    path = tmp_path / "幻灯片.ppt"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + good_png.getvalue())
    result = extract_document(path, "ppt", outdir=tmp_path / "out")
    assert result.text == "" and len(result.images) == 1
    assert "不取文字" in result.warning


def test_doc_取文_有真实样本时才跑(tmp_path):
    fixture = os.environ.get("TANGROOT_DOC_FIXTURE")
    if not fixture:
        pytest.skip("未设置 TANGROOT_DOC_FIXTURE")
    result = extract_document(Path(fixture), "doc", outdir=tmp_path / "out")
    assert result.warning is None and result.text


def test_exif_缩略图里的假结尾不截断真图(tmp_path):
    real = io.BytesIO()
    Image.new("RGB", (20, 10), (7, 7, 7)).save(real, "JPEG")
    thumb = io.BytesIO()
    Image.new("RGB", (8, 8), (9, 9, 9)).save(thumb, "JPEG")  # 缩略图自带 ff d9
    payload = b"Exif\x00\x00" + b"\x00" * 10 + thumb.getvalue()
    app1 = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
    body = real.getvalue()
    crafted = body[:2] + app1 + body[2:]  # SOI + APP1（内含假 ff d9）+ 其余段
    written = carve_images(b"junk" + crafted, tmp_path / "images")
    assert len(written) == 1
    with Image.open(written[0]) as image:
        assert image.size == (20, 10)


def test_坏片段之后的真图仍被抠出(tmp_path):
    real = io.BytesIO()
    Image.new("RGB", (16, 16), (8, 8, 8)).save(real, "JPEG")
    blob = b"\xff\xd8\xff\xc0" + b"x" * 100 + b"middle" + real.getvalue()
    written = carve_images(blob, tmp_path / "images")
    assert [p.suffix for p in written] == [".jpg"]  # 开头的坏 SOI 不吞掉真图
    with Image.open(written[0]) as image:
        assert image.size == (16, 16)


def test_没抠出图片时不建目录(tmp_path):
    target = tmp_path / "images"
    assert carve_images(b"\xff\xd8\xff\xc0whatever", target) == []  # 坏 JPEG：段长度越界
    assert carve_images(b"\x89PNG\r\n\x1a\nwhatever", target) == []  # 坏 PNG：无 IEND
    assert not target.exists()


def test_渐进式_jpeg_多扫描不丢(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (24, 18), (3, 4, 5)).save(buf, "JPEG", progressive=True)
    written = carve_images(b"junk" + buf.getvalue(), tmp_path / "images")
    assert len(written) == 1
    with Image.open(written[0]) as image:
        assert image.size == (24, 18)


def test_外层损坏_png_内的真图仍被抠出(tmp_path):
    real = io.BytesIO()
    Image.new("RGB", (16, 12), (2, 3, 4)).save(real, "JPEG")
    png = bytearray()  # 外层 PNG：块结构完整但 IHDR/IDAT 数据全零 → 无法解码
    png += b"\x89PNG\r\n\x1a\n"
    png += (13).to_bytes(4, "big") + b"IHDR" + bytes(13) + (0).to_bytes(4, "big")
    png += (8).to_bytes(4, "big") + b"IDAT" + bytes(8) + (0).to_bytes(4, "big")
    png += (0).to_bytes(4, "big") + b"IEND"
    blob = bytes(png) + real.getvalue()
    written = carve_images(blob, tmp_path / "images")
    assert [p.suffix for p in written] == [".jpg"]  # 外层坏 PNG（解码失败）不吞掉内部真图
    with Image.open(written[0]) as image:
        assert image.size == (16, 12)


def test_标记前的_ff_填充字节不阻断(tmp_path):
    real = io.BytesIO()
    Image.new("RGB", (12, 10), (1, 2, 3)).save(real, "JPEG")
    body = real.getvalue()
    crafted = body[:2] + b"\xff" + body[2:]  # SOI 后插一个填充字节（合法）
    written = carve_images(b"junk" + crafted, tmp_path / "images")
    assert len(written) == 1
    with Image.open(written[0]) as image:
        assert image.size == (12, 10)
