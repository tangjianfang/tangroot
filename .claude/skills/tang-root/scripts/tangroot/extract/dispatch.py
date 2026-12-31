"""按真实格式分派文本抽取，并抽出内嵌图片。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tangroot.extract.docx_text import extract_docx
from tangroot.extract.media import extract_zip_media
from tangroot.extract.ole_images import carve_images
from tangroot.extract.ole_text import extract_ole_text
from tangroot.extract.rtf_text import extract_rtf
from tangroot.extract.txt_text import extract_txt
from tangroot.extract.xls_text import extract_xls
from tangroot.extract.xlsx_text import extract_xlsx

TEXT_FORMATS = {"txt", "rtf", "docx", "doc", "ppt", "pptx", "xlsx", "xls"}


@dataclass
class Extracted:
    text: str
    images: list[Path] = field(default_factory=list)
    engine: str = ""  # 取文方式，写进归档文件头
    warning: str | None = None  # 取文不完全的原因


def extract_document(path: Path, real_format: str, encoding: str | None = None, outdir: Path | None = None) -> Extracted:
    """只处理自带文本的格式；real_format 不在 TEXT_FORMATS 里时抛 ValueError。"""
    if real_format not in TEXT_FORMATS:
        raise ValueError(f"不是文本文档格式：{real_format}")
    if real_format in ("docx", "xlsx", "pptx", "doc", "ppt", "xls") and outdir is None:
        raise ValueError("带内嵌图片的文档必须提供 outdir，避免相邻文件相互覆盖")
    images_dir = (outdir or path.parent) / "images"
    if real_format == "docx":
        text, engine = extract_docx(path)
        return Extracted(text, extract_zip_media(path, "word/media/", images_dir), engine)
    if real_format in ("xlsx", "pptx"):
        media = extract_zip_media(path, "xl/media/" if real_format == "xlsx" else "ppt/media/", images_dir)
        if real_format == "pptx":
            return Extracted("", media, "内嵌图片抽取", warning="PPTX 只抽内嵌图片，不取文字")
        return Extracted(extract_xlsx(path), media, "openpyxl")
    if real_format in ("doc", "ppt"):
        media = carve_images(path.read_bytes(), images_dir)
        if real_format == "ppt":
            return Extracted("", media, "内嵌图片抽取", warning="PPT 只抽内嵌图片，不取文字")
        text, error = extract_ole_text(path)
        return Extracted(text or "", media, "word-extractor", warning=error)
    if real_format == "xls":
        return Extracted(extract_xls(path), carve_images(path.read_bytes(), images_dir), "xlrd")
    if real_format == "rtf":
        return Extracted(extract_rtf(path), [], "striprtf")
    return Extracted(extract_txt(path, encoding), [], "文本文件")
