"""按文件头识别真实格式。扩展名不可信。"""
import zipfile

from tangroot.formats import Format, detect_text_encoding, ole_subtype, sniff

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _write(path, data: bytes):
    path.write_bytes(data)
    return path


def test_常见格式按文件头识别(tmp_path):
    assert sniff(_write(tmp_path / "a.pdf", b"%PDF-1.7\nrest")) == Format("pdf", "pdf")
    assert sniff(_write(tmp_path / "b.jpg", b"\xff\xd8\xff\xe0rest")) == Format("jpeg", "image")
    assert sniff(_write(tmp_path / "c.dat", b"\x89PNG\r\n\x1a\nrest")) == Format("png", "image")
    assert sniff(_write(tmp_path / "d.rar", b"Rar!\x1a\x07\x01\x00rest")) == Format("rar", "archive")
    assert sniff(_write(tmp_path / "e.7z", b"7z\xbc\xaf'\x1crest")) == Format("7z", "archive")
    assert sniff(_write(tmp_path / "f.bin", b"\x00\x00\x00\x18ftypisom")) == Format("mp4", "video")
    assert sniff(_write(tmp_path / "g.bin", b"\x00\x01\x02\x03")) == Format("unknown", "other")


def test_扩展名是_doc_实为_rtf(tmp_path):
    assert sniff(_write(tmp_path / "谱.doc", b"{\\rtf1\\ansi rest")) == Format("rtf", "document")


def test_zip_类按内部条目区分_docx_xlsx_与普通_zip(tmp_path):
    def make(name, member):
        path = tmp_path / name
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(member, "x")
        return path

    assert sniff(make("a.docx", "word/document.xml")) == Format("docx", "document")
    assert sniff(make("b.xlsx", "xl/workbook.xml")) == Format("xlsx", "spreadsheet")
    assert sniff(make("c.zip", "img/001.jpg")) == Format("zip", "archive")


def test_ole_按内部流名区分子类型():
    assert ole_subtype([["PowerPoint Document"], ["Pictures"]]) == ("ppt", "presentation")
    assert ole_subtype([["Workbook"]]) == ("xls", "spreadsheet")
    assert ole_subtype([["WordDocument"], ["0Table"]]) == ("doc", "document")
    assert ole_subtype([["Whatever"]]) == ("ole", "other")


def test_ole_文件经_olefile_识别(tmp_path, monkeypatch):
    class FakeOle:
        def __init__(self, _path):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def listdir(self):
            return [["WordDocument"], ["Data"]]

    monkeypatch.setattr("tangroot.formats.olefile.OleFileIO", FakeOle)
    fake = _write(tmp_path / "谱.wps", OLE_MAGIC + b"\x00" * 64)
    assert sniff(fake) == Format("doc", "document")


def test_文本文件识别编码(tmp_path):
    assert sniff(_write(tmp_path / "u8.txt", "唐氏族谱\n".encode("utf-8"))).encoding == "utf-8-sig"
    assert sniff(_write(tmp_path / "gb.txt", "唐氏族谱\n".encode("gb18030"))).encoding == "gb18030"
    assert sniff(_write(tmp_path / "u16.txt", "唐氏族谱\n".encode("utf-16"))).encoding == "utf-16"


def test_编码检测_边界截断与空文件():
    text = "唐氏族谱零陵字辈世系源流" * 1000  # 约 24KB，超过 8192 的读入上限
    raw = text.encode("utf-8")
    gb = text.encode("gb18030")
    assert detect_text_encoding(raw[:8192]) == "utf-8-sig"  # 8192 = 3×2730+2，恰好多字节字符中间
    assert detect_text_encoding(raw[:8191]) == "utf-8-sig"
    assert detect_text_encoding(raw[:8190]) == "utf-8-sig"
    assert detect_text_encoding(b"") is None
    assert detect_text_encoding(gb[:8191]) == "gb18030"


def test_大文本文件编码不被边界误判(tmp_path):
    path = tmp_path / "大文件.txt"
    path.write_text("唐氏族谱零陵字辈世系源流" * 1000, encoding="utf-8")
    assert sniff(path).encoding == "utf-8-sig"  # 修复前会被误判为 gb18030
