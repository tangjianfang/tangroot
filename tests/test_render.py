"""PDF 页选择与渲染。fixture 用 pymupdf 现造小 PDF，不依赖真实资料。"""
from pathlib import Path

import pymupdf

from tangroot.extract.pdf_text import PageText
from tangroot.render import render_page, select_pages


def _make_pdf(path: Path, page_texts: list[str]) -> Path:
    with pymupdf.open() as doc:
        for text in page_texts:
            page = doc.new_page(width=400, height=300)
            if text:
                page.insert_text((40, 80), text[:60], fontsize=10)
        doc.save(path)
    return path


def test_选择_无文字层页全部渲染():
    pages = [PageText(1, "正文" * 40, True), PageText(2, "", False), PageText(3, "", False)]
    numbers, label = select_pages(pages, "T1", toc_max=200)
    assert numbers == [2, 3] and "文字层" in label


def test_选择_T1_大部头不走目录分支():
    pages = [PageText(n, "" if n > 1 else "正文" * 40, n == 1) for n in range(1, 301)]
    numbers, label = select_pages(pages, "T1", toc_max=200)
    assert len(numbers) == 299 and label == "无可靠文字层页"  # T1 不进大部头目录分支


def test_选择_大部头_T3_只渲染目录页():
    pages = [PageText(n, "", False) for n in range(1, 301)]
    pages[4] = PageText(5, "目录 " * 30, True)  # extract_pdf 对 ok=False 的页 text 恒为空串，目录词只出现在 ok=True 的页
    numbers, label = select_pages(pages, "T3", toc_max=200)
    assert numbers == [5] and label == "目录页"


def test_选择_大部头找不到目录词时渲染前三页():
    pages = [PageText(n, "", False) for n in range(1, 301)]
    numbers, _ = select_pages(pages, "T3", toc_max=200)
    assert numbers == [1, 2, 3]


def test_渲染_页图尺寸约长边上限(tmp_path):
    path = _make_pdf(tmp_path / "a.pdf", ["唐氏族谱 序 " * 3, ""])
    image = render_page(path, 1, long_side=800)
    assert max(image.size) <= 800 and image.mode == "RGB"
    assert image.convert("L").getextrema()[0] < 200  # 第 1 页有字，必有暗像素
