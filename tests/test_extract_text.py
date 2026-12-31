"""文本文档抽取：txt、rtf、docx、xlsx。"""
import zipfile

import docx
import openpyxl
import pytest

from tangroot.extract.dispatch import extract_document
from tangroot.extract.docx_text import extract_docx
from helpers import make_image


def test_txt_按编码读取(tmp_path):
    utf8 = tmp_path / "a.txt"
    utf8.write_text("唐氏字辈\n", encoding="utf-8")
    gb = tmp_path / "b.txt"
    gb.write_bytes("唐氏字辈\n".encode("gb18030"))
    assert extract_document(utf8, "txt", "utf-8-sig").text == "唐氏字辈\n"
    assert extract_document(gb, "txt", "gb18030").text == "唐氏字辈\n"


def test_rtf_转出中文(tmp_path):
    path = tmp_path / "谱.doc"  # 扩展名是 doc，内容其实是 RTF
    path.write_bytes(b"{\\rtf1\\ansi{\\fonttbl{\\f0 SimSun;}}\\f0 \\u21776?\\u27663?\\par \\'cc\\'c6\\'ca\\'cf\\par {\\*\\generator X}done}")
    assert extract_document(path, "rtf").text == "唐氏\n唐氏\ndone"


def test_docx_按顺序取段落与表格并抽出图片(tmp_path):
    make_image(tmp_path / "pic.png", color=(10, 20, 30))
    path = tmp_path / "谱.docx"
    document = docx.Document()
    document.add_paragraph("零陵唐氏世系")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "世次", "字辈"
    table.cell(1, 0).text, table.cell(1, 1).text = "一", "胜"
    document.add_picture(str(tmp_path / "pic.png"))
    document.save(path)
    result = extract_document(path, "docx", outdir=tmp_path / "out")
    assert result.text.splitlines() == ["零陵唐氏世系", "| 世次 | 字辈 |", "|---|---|", "| 一 | 胜 |"]
    assert [p.name for p in result.images] == ["img-01.png"]
    assert (tmp_path / "out" / "images" / "img-01.png").is_file()
    assert result.engine == "python-docx" and result.warning is None


def test_xlsx_转成表格(tmp_path):
    path = tmp_path / "字辈.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "零陵"
    sheet.append(["世次", "字辈", 1])
    sheet.append(["一", "胜", 2.0])
    sheet.append([None, None, None])  # 全空的行跳过
    workbook.save(path)
    assert extract_document(path, "xlsx", outdir=tmp_path / "out").text.splitlines() == [
        "## 工作表：零陵", "| 列1 | 列2 | 列3 |", "|---|---|---|", "| 世次 | 字辈 | 1 |", "| 一 | 胜 | 2 |"]


def test_不是文本文档格式时抛错(tmp_path):
    with pytest.raises(ValueError):
        extract_document(tmp_path / "a.jpg", "jpeg")


def test_docx_损坏时退回直读正文_xml(tmp_path):
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           "<w:body><w:p><w:r><w:t>唐氏永俊公宗支</w:t></w:r></w:p></w:body></w:document>").encode("utf-8")
    path = tmp_path / "残缺.docx"  # 只有正文，没有 [Content_Types].xml：python-docx 打不开
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)
    text, engine = extract_docx(path)
    assert text == "唐氏永俊公宗支"
    assert "直读" in engine


def test_内嵌图片按自然顺序抽取(tmp_path):
    sources = [make_image(tmp_path / f"src{i}.png", size=(10 + i, 10)) for i in range(1, 13)]
    path = tmp_path / "多图.docx"
    document = docx.Document()
    document.add_paragraph("多页谱件")
    for source in sources:
        document.add_picture(str(source))
    document.save(path)
    result = extract_document(path, "docx", outdir=tmp_path / "out")
    assert [p.name for p in result.images] == [f"img-{i:02d}.png" for i in range(1, 13)]
    assert result.images[1].read_bytes() == sources[1].read_bytes()  # 第 2 张是原图 2，不是原图 10
    assert result.images[10].read_bytes() == sources[10].read_bytes()


def test_zip_类文档缺_outdir_时拒绝(tmp_path):
    path = tmp_path / "谱.docx"
    document = docx.Document()
    document.add_paragraph("正文")
    document.save(path)
    with pytest.raises(ValueError, match="outdir"):
        extract_document(path, "docx")


def test_docx_表格全空行被跳过(tmp_path):
    path = tmp_path / "表.docx"
    document = docx.Document()
    document.add_paragraph("零陵唐氏")
    table = document.add_table(rows=3, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "世次", "字辈"
    table.cell(1, 0).text, table.cell(1, 1).text = "一", "胜"  # 第 3 行留空
    document.save(path)
    result = extract_document(path, "docx", outdir=tmp_path / "out")
    assert result.text.splitlines() == ["零陵唐氏", "| 世次 | 字辈 |", "|---|---|", "| 一 | 胜 |"]


def test_docx_含_xml_注释不崩溃(tmp_path):
    path = tmp_path / "注.docx"
    document = docx.Document()
    document.add_paragraph("零陵唐氏世系")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "一 胜"
    document.save(path)
    with zipfile.ZipFile(path) as archive:
        items = {n: archive.read(n) for n in archive.namelist()}
    xml = items["word/document.xml"].decode("utf-8")
    xml = xml.replace("<w:body>", "<w:body><!--正文注-->", 1)
    xml = xml.replace("<w:p>", "<w:p><!--段落注-->", 1)  # 第一个 w:p 是正文段
    xml = xml.replace("<w:tc>", "<w:tc><!--单元格注-->", 1)
    items["word/document.xml"] = xml.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in items.items():
            archive.writestr(name, data)
    text, engine = extract_docx(path)
    assert text == "零陵唐氏世系\n| 一 胜 |\n|---|" and engine == "python-docx"
