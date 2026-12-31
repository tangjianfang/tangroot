"""缩略图与拼贴图。"""
import pymupdf
from PIL import Image

from helpers import make_image, make_pdf

from tangroot.thumbs import make_contact_sheet, make_thumb


def test_缩略图_长边不超过上限且只缩不放(tmp_path):
    big = make_image(tmp_path / "big.jpg", size=(1600, 1200))
    small = make_image(tmp_path / "small.jpg", size=(200, 100))
    make_thumb(big, tmp_path / "t_big.jpg", long_side=420)
    make_thumb(small, tmp_path / "t_small.jpg", long_side=420)
    with Image.open(tmp_path / "t_big.jpg") as image:
        assert image.size == (420, 315)
    with Image.open(tmp_path / "t_small.jpg") as image:
        assert image.size == (200, 100)


def test_拼贴图_四列_带编号(tmp_path):
    items = [(number, make_image(tmp_path / f"t{number}.jpg", size=(120, 90))) for number in range(1, 6)]
    sheet = make_contact_sheet(items, tmp_path / "sheets" / "sheet-01.jpg")
    with Image.open(sheet) as image:
        assert image.size == (1200, 600)  # 4 列 × 300，2 行 × 300


def test_缩略图按_exif_方向转正(tmp_path):
    path = tmp_path / "rot.jpg"
    image = Image.new("RGB", (600, 200), (10, 20, 30))
    exif = image.getexif()
    exif[274] = 6  # Orientation 6：显示时需右转 90°，实际是竖版
    image.save(path, "JPEG", exif=exif)
    make_thumb(path, tmp_path / "t.jpg", long_side=420)
    with Image.open(tmp_path / "t.jpg") as result:
        assert result.size == (140, 420)  # 转正后是竖版；不转正则是横版 (420, 140)


def test_pdf_缩略图取第一页(tmp_path):
    path = tmp_path / "mixed.pdf"
    doc = pymupdf.open()
    doc.new_page(width=300, height=600)  # 第 1 页竖版
    doc.new_page(width=600, height=300)  # 第 2 页横版
    doc.save(path)
    doc.close()
    make_thumb(path, tmp_path / "thumbs" / "t.jpg")
    with Image.open(tmp_path / "thumbs" / "t.jpg") as image:
        assert image.size[0] < image.size[1]  # 取了第 1 页才是竖版
