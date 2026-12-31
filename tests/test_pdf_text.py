"""PDF 文字层判定与取文。"""
import pymupdf

from helpers import jpeg_bytes, make_pdf

from tangroot.extract.pdf_text import extract_pdf, text_layer_ok

CJK_LINE = "唐氏字辈对照表世次排行" * 5  # 55 个汉字，8 号字一行放得下


def _scanned_pdf(path, pages=2):
    """纯图片 PDF，没有文字层。"""
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_image(page.rect, stream=jpeg_bytes())
    doc.save(path)
    doc.close()
    return path


def test_可靠的文字层_要够数_有汉字_没有乱码():
    assert text_layer_ok(CJK_LINE) is True
    assert text_layer_ok("Tang genealogy page " * 10) is False  # 没有汉字
    assert text_layer_ok("唐氏字辈") is False  # 字太少
    listing = "22217-Tang-唐-57-中国-安徽-宿松-唐氏族谱[8 卷]: 10 册: 第10 册, 1794 "
    assert text_layer_ok(listing * 3) is True  # 数字、字母多的目录页也是可靠文字层
    assert text_layer_ok(("唐氏" + chr(0xE000) * 3) * 20) is False  # 一半以上是私用区乱码


def test_文字版_PDF_逐页取出文本(tmp_path):
    path = make_pdf(tmp_path / "字辈对照.pdf", text=CJK_LINE, pages=2, cjk=True, fontsize=8)
    pages = extract_pdf(path)
    assert [page.ok for page in pages] == [True, True]
    assert pages[1].number == 2
    assert "唐氏字辈" in pages[1].text


def test_扫描版_PDF_没有可靠文字层(tmp_path):
    pages = extract_pdf(_scanned_pdf(tmp_path / "扫描谱.pdf"))
    assert [page.ok for page in pages] == [False, False]
    assert pages[0].text == ""
