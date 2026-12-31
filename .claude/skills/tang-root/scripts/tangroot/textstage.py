"""命令 extract-text：先处理数字化完善的文档——自带文本的文档，以及带可靠文字层的 PDF。"""
from __future__ import annotations

import csv
import io
import json
from collections import Counter
from pathlib import Path

from PIL import Image

from tangroot import catalog, cli
from tangroot.config import paths_of
from tangroot.extract import dispatch
from tangroot.extract.pdf_text import extract_pdf
from tangroot.hashing import md5_file
from tangroot.naming import readable_stem

SUPPORTED = dispatch.TEXT_FORMATS | {"pdf"}
STATUS_NAMES = {"done": "成功", "empty": "无文本", "image_only": "仅图片", "failed": "失败"}
INDEX_COLUMNS = ["文件名", "MD5", "取文方式", "字符数", "内嵌图片", "状态", "输出文件"]


def _register_images(cat: dict, rec: dict, images: list[Path], paths) -> None:
    """把抽出的内嵌图片登记进清单，供后续图像流程处理；类别等字段继承所属文档。"""
    for image in images:
        child = catalog.upsert(
            cat, md5=md5_file(image), path=image, size=image.stat().st_size, mtime=rec["mtime"],
            real_format=image.suffix.lstrip(".").lower(), media_type="image",
            container=rec["file_id"], member_path=image.relative_to(paths.prepared / rec["file_id"]).as_posix())
        if child["container"] != rec["file_id"]:
            continue  # 同字节图片已在别的记录里（散图或另一文档）：不覆盖它的分类
        for key in ("category", "region", "branch", "tier"):
            child[key] = rec[key]
        child["classify"] = {"by": "rule", "rule": "继承文档", "confidence": "medium", "needs_ai": False}
        catalog.cache_set(child, "scan", "done")
        with Image.open(image) as opened:
            child["width"], child["height"] = opened.size


def page_list(numbers: list[int]) -> str:
    """页码列表的简短写法：不超过 12 个逐一列出，再多就只给首尾与个数。"""
    if len(numbers) <= 12:
        return f"第 {'、'.join(map(str, numbers))} 页"
    return f"第 {numbers[0]}–{numbers[-1]} 页等共 {len(numbers)} 页"


def _pdf_text(source: Path) -> tuple[str, str, str | None]:
    """返回 (正文, 取文方式, 提示)。不可靠的页不出正文，只在提示里列出页码。"""
    pages = extract_pdf(source)
    good = [page for page in pages if page.ok]
    if not good:
        return "", f"PDF 无可靠文字层（共 {len(pages)} 页）", "全部页面留给 AI 识读"
    body = "\n\n".join(f"<!-- 第 {page.number} 页 -->\n{page.text}" for page in good)
    bad = [page.number for page in pages if not page.ok]
    warning = f"{page_list(bad)}没有可靠文字层，留给 AI 识读" if bad else None
    return body, f"PDF 文字层（{len(good)}/{len(pages)} 页可靠）", warning


def _write_text(rec: dict, paths, body: str, engine: str, warning: str | None, images: list[Path]) -> str:
    """写出 transcripts/text/<file_id>_<可读名>.md，返回相对项目根的路径（正斜杠）。"""
    paths.text_out.mkdir(parents=True, exist_ok=True)
    target = paths.text_out / f"{rec['file_id']}_{readable_stem(rec['names'][0]['name'])}.md"
    head = [
        "---",
        f"file_id: {rec['file_id']}",
        f"md5: {rec['md5']}",
        "文件名: " + json.dumps([n["name"] for n in rec["names"]], ensure_ascii=False),
        f"真实格式: {rec['real_format']}",
        "取文方式: " + json.dumps(engine, ensure_ascii=False),
        f"字符数: {len(body)}",
        f"内嵌图片: {len(images)}",
    ]
    if warning:
        head.append("备注: " + json.dumps(warning, ensure_ascii=False))
    target.write_text("\n".join([*head, "---", ""]) + body.strip("\n") + "\n", encoding="utf-8")
    return target.relative_to(paths.root).as_posix()


def _process(cat: dict, rec: dict, paths) -> tuple[str, dict]:
    """处理一条记录，返回 (状态, 写入缓存的内容)。"""
    source = catalog.source_path(rec, paths)
    if source is None:
        raise FileNotFoundError("找不到源文件")
    if rec["real_format"] == "pdf":
        body, engine, note = _pdf_text(source)
        images: list[Path] = []
    else:
        result = dispatch.extract_document(source, rec["real_format"], rec.get("encoding"),
                                           outdir=paths.prepared / rec["file_id"])
        body, engine, note, images = result.text, result.engine, result.warning, result.images
        _register_images(cat, rec, images, paths)
    if body.strip():
        status = "done"
    elif images or rec["real_format"] == "pdf":
        status = "image_only"
    elif note:  # 取文明确失败（如 word-extractor 报错），不是真的没有文本
        status = "failed"
    else:
        status = "empty"
    output = _write_text(rec, paths, body, engine, note, images) if status == "done" else None
    entry = {"output": output, "chars": len(body), "images": len(images), "engine": engine, "note": note}
    if status == "failed":  # 取文器报错而非抛异常：原因记到 error，与异常路径一致，报告里以「！」行列出
        entry["error"], entry["note"] = note, None
    return status, entry


def write_index(cat: dict, paths) -> None:
    """transcripts/text/_index.csv：文件名、MD5 与输出文件的对照表。"""
    rows = sorted(((rec["names"][0]["name"], rec) for rec in cat["files"] if rec["cache"].get("text")),
                  key=lambda row: row[0])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(INDEX_COLUMNS)
    for name, rec in rows:
        entry = rec["cache"]["text"]
        writer.writerow([name, rec["md5"], entry.get("engine") or "", entry.get("chars", 0),
                         entry.get("images", 0), catalog.status_label(entry["status"]), entry.get("output") or ""])
    paths.text_out.mkdir(parents=True, exist_ok=True)
    (paths.text_out / "_index.csv").write_text(buffer.getvalue(), encoding="utf-8-sig")


def run_extract(paths, only: list[str] | None = None) -> Counter:
    """处理清单里所有文本文档。T4、已确认的重复件、命中缓存的一律跳过。"""
    cat = catalog.load(paths.catalog_yaml)
    stats = Counter()
    targets = [catalog.record(cat, key) for key in only] if only else list(cat["files"])
    for rec in targets:
        if rec is None:
            stats["未找到"] += 1
            continue
        if rec["real_format"] not in SUPPORTED or rec["tier"] == "T4" or rec["near_dup_of"]:
            continue
        if catalog.cache_get(rec, "text"):
            stats["命中缓存"] += 1
            continue
        try:
            status, entry = _process(cat, rec, paths)
        except Exception as exc:
            catalog.cache_set(rec, "text", "failed", error=f"{type(exc).__name__}: {exc}")
            rec["error"] = f"取文失败：{exc}"
            stats["失败"] += 1
            continue
        catalog.cache_set(rec, "text", status, **entry)
        stats[STATUS_NAMES[status]] += 1
    catalog.save(cat, paths)
    write_index(cat, paths)
    return stats


def _report(stats: Counter, cat: dict) -> None:
    print(f"文本文档处理：成功 {stats['成功']}，无文本 {stats['无文本']}，仅图片 {stats['仅图片']}，"
          f"失败 {stats['失败']}，命中缓存 {stats['命中缓存']}")
    if stats["未找到"]:
        print(f"  --only 未命中：{stats['未找到']} 条")
    print("文本归档：transcripts/text/（对照表 _index.csv）")
    for rec in [r for r in cat["files"] if r["cache"].get("text", {}).get("note")][:20]:
        print(f"  ○ {rec['names'][0]['name']}：{rec['cache']['text']['note']}")
    for rec in [r for r in cat["files"] if r["cache"].get("text", {}).get("status") == "failed"][:20]:
        print(f"  ！{rec['names'][0]['name']}：{rec['cache']['text'].get('error')}")


def run(args) -> int:
    paths = paths_of(args)
    stats = run_extract(paths, args.only)
    _report(stats, catalog.load(paths.catalog_yaml))
    return 0


def _add_extract_text(parser) -> None:
    """先处理文本文档：txt/doc/docx/wps/rtf/xls/xlsx/ppt 与带可靠文字层的 PDF。"""
    parser.add_argument("--only", nargs="+", metavar="FILE_ID", help="只处理这些记录（完整 MD5 或 file_id）")
    parser.set_defaults(func=run)


cli.register("extract-text", _add_extract_text)
