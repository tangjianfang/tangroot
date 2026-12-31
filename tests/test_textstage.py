"""命令 extract-text：文本文档取文归档。"""
import csv
import hashlib
import zipfile
from pathlib import Path

import docx
import openpyxl
import yaml

from tangroot.textstage import page_list

from helpers import make_image, make_pdf

CJK_LINE = "唐氏字辈对照表世次排行" * 5


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    (src / "寻根笔记.txt").write_text("湖广永州府零陵县唐氏", encoding="utf-8")
    document = docx.Document()
    document.add_paragraph("零陵唐氏字辈")
    make_image(tmp_path / "pic.png", size=(40, 30))
    document.add_picture(str(tmp_path / "pic.png"))
    document.save(src / "唐氏族谱.docx")
    workbook = openpyxl.Workbook()
    workbook.active.append(["世次", "字辈"])
    workbook.save(src / "零陵七甲唐氏来源.xlsx")
    make_pdf(src / "字辈对照.pdf", text=CJK_LINE, pages=2, cjk=True, fontsize=8)
    make_pdf(src / "扫描谱.pdf")  # 英文测试页：文字层不可靠
    with zipfile.ZipFile(src / "坏文件.docx", "w") as archive:  # 取文必然失败
        archive.writestr("word/document.xml", "not xml")
    (src / "招生简章.txt").write_text("招生简章", encoding="utf-8")  # T4：不处理
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    return project, src


def _file_id(source: Path) -> str:
    return "f-" + hashlib.md5(source.read_bytes()).hexdigest()[:8]


def _output(project: Path, source: Path) -> Path:
    return next((project / "transcripts" / "text").glob(f"{_file_id(source)}_*.md"))


def _index(project: Path) -> list[list[str]]:
    with (project / "transcripts" / "text" / "_index.csv").open(encoding="utf-8-sig") as handle:
        return list(csv.reader(handle))


def test_extract_text_产出文本归档与对照表(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "extract-text")
    assert result.returncode == 0, result.stderr
    assert "成功 4，无文本 0，仅图片 1，失败 1，命中缓存 0" in result.stdout

    note = _output(project, src / "寻根笔记.txt").read_text(encoding="utf-8")
    assert '文件名: ["寻根笔记.txt"]' in note
    assert "湖广永州府零陵县唐氏" in note
    assert "<!-- 第 2 页 -->" in _output(project, src / "字辈对照.pdf").read_text(encoding="utf-8")
    genealogy = _output(project, src / "唐氏族谱.docx").read_text(encoding="utf-8")
    assert "内嵌图片: 1" in genealogy and "零陵唐氏字辈" in genealogy

    rows = _index(project)
    assert rows[0] == ["文件名", "MD5", "取文方式", "字符数", "内嵌图片", "状态", "输出文件"]
    assert len(rows) == 7  # 表头加 6 条；T4 的招生简章不在其中
    assert "失败" in [row[5] for row in rows[1:]]

    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    child = next(r for r in cat["files"] if r["names"][0]["name"] == "img-01.png")
    assert child["container"] == _file_id(src / "唐氏族谱.docx")
    assert child["category"] == "zupu" and child["width"] == 40


def test_extract_text_命中缓存不重复处理(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    cli("--root", project, "extract-text")
    result = cli("--root", project, "extract-text")
    assert result.returncode == 0, result.stderr
    assert "命中缓存 6" in result.stdout
    assert "成功 4" not in result.stdout


def test_pdf_不可靠页的提示_页数多时只给首尾与个数():
    assert page_list([1, 2, 3]) == "第 1、2、3 页"
    assert page_list(list(range(1, 101))) == "第 1–100 页等共 100 页"


def _minimal_doc(path: Path) -> None:
    """造一个结构合法但内容为空的 .doc：OLE 容器里只有空的 WordDocument 流。
    scan 按目录项认成 doc（只有文件头的残片会被认成 ole 而跳过），word-extractor 取文必失败。"""
    import struct

    FREESECT, ENDOFCHAIN, FATSECT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD

    def entry(name: str, kind: int, child: int) -> bytes:
        raw = name.encode("utf-16-le") + b"\x00\x00"
        data = raw.ljust(64, b"\x00") + struct.pack("<HBB", len(raw), kind, 1)  # 名字、名长、类型、颜色
        data += struct.pack("<III", FREESECT, FREESECT, child) + bytes(36)  # 左右兄弟、子项；CLSID、状态位、时间
        return (data + struct.pack("<IQ", ENDOFCHAIN, 0)).ljust(128, b"\x00")  # 起始扇区、大小

    head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(16)
    head += struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + bytes(6)  # 版本、字节序、扇区 512/64
    head += struct.pack("<IIIII", 0, 1, 1, 0, 4096)  # 目录扇区数、FAT 扇区数、首目录扇区、事务号、小流阈值
    head += struct.pack("<III", ENDOFCHAIN, 0, ENDOFCHAIN) + struct.pack("<I", 0)  # MiniFAT 与 DIFAT 都没有
    head += struct.pack("<109I", 0, *([FREESECT] * 108))  # DIFAT：FAT 在第 0 扇区
    fat = struct.pack("<128I", FATSECT, ENDOFCHAIN, *([FREESECT] * 126))  # 第 0 扇区是 FAT，第 1 扇区是目录
    directory = entry("Root Entry", 5, 1) + entry("WordDocument", 2, FREESECT) + bytes(256)
    path.write_bytes(head + fat + directory)


def test_内嵌图片_member_path_与回退解析(cli, tmp_path):
    from tangroot import catalog
    from tangroot.config import Paths

    project, src = _setup(cli, tmp_path)
    assert cli("--root", project, "extract-text").returncode == 0  # 内嵌图片在取文时才登记
    paths = Paths(project)
    genealogy_id = _file_id(src / "唐氏族谱.docx")
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    child = next(r for r in cat["files"] if r.get("container") == genealogy_id)
    assert child["member_path"] == "images/img-01.png"
    for entry in child["names"]:  # 原始绝对路径失效后，回退仍能解析
        entry["path"] = str(tmp_path / "gone.png")
    assert catalog.source_path(child, paths) == paths.prepared / genealogy_id / "images" / "img-01.png"


def test_同字节图片已在清单时不覆盖分类(cli, tmp_path):
    import shutil

    src = tmp_path / "src"
    src.mkdir()
    make_image(tmp_path / "pic.png", size=(40, 30), color=(10, 20, 30))
    shutil.copy2(tmp_path / "pic.png", src / "零陵唐氏字辈.png")  # 散图先由 scan 登记
    document = docx.Document()
    document.add_paragraph("零陵唐氏世系")
    document.add_picture(str(tmp_path / "pic.png"))  # 文档内嵌同一字节
    document.save(src / "唐氏族谱.docx")
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    assert cli("--root", project, "extract-text").returncode == 0
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    loose = next(r for r in cat["files"] if any(n["name"] == "零陵唐氏字辈.png" for n in r["names"]))
    assert loose["container"] is None
    assert (loose["category"], loose["classify"]["needs_ai"]) == ("zibei", False)  # 未被文档分类覆盖


def test_混合可靠性_pdf_逐页处理(cli, tmp_path):
    import pymupdf

    src = tmp_path / "src"
    src.mkdir()
    path = src / "混合.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), CJK_LINE, fontname="china-s", fontsize=8)
    doc.new_page().insert_text((72, 72), "English only page without cjk " * 10)  # 无汉字 → 不可靠
    doc.new_page().insert_text((72, 72), CJK_LINE, fontname="china-s", fontsize=8)
    doc.save(path)
    doc.close()
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    assert cli("--root", project, "extract-text").returncode == 0
    text = _output(project, path).read_text(encoding="utf-8")
    assert "<!-- 第 1 页 -->" in text and "<!-- 第 3 页 -->" in text
    assert "<!-- 第 2 页 -->" not in text
    assert "第 2 页没有可靠文字层，留给 AI 识读" in text


def test_doc_取文失败_记为失败而非无文本(cli, tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _minimal_doc(src / "坏文档.doc")
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    result = cli("--root", project, "extract-text")
    assert result.returncode == 0, result.stderr
    assert "失败 1" in result.stdout
    rows = _index(project)
    assert "失败" in [row[5] for row in rows[1:]]
