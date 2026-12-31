"""命令 preprocess：图片与扫描页预处理——判向、裁边、增强、分档估算，全部零 token。"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import yaml
from PIL import Image

from tangroot import catalog, cli
from tangroot.config import load_config, paths_of
from tangroot.extract.pdf_text import extract_pdf
from tangroot.prep.crop import autocrop
from tangroot.prep.enhance import enhance
from tangroot.prep.metrics import char_height, is_blank, read_plan, save_thumb
from tangroot.prep.normalize import load_rgb
from tangroot.prep.orient import deskew, detect_rotation
from tangroot.render import render_page, select_pages
from tangroot.thumbs import make_contact_sheet

MEDIA = ("image", "pdf")
UNDERTERMINED_SHEET_CELLS = 12


def load_report(paths) -> dict:
    file = paths.work / "preprocess_report.yaml"
    if file.exists():
        return yaml.safe_load(file.read_text(encoding="utf-8")) or {"entries": []}
    return {"entries": []}


def save_report(paths, report: dict) -> None:
    report["updated_at"] = catalog.now()
    file = paths.work / "preprocess_report.yaml"
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_name(file.name + ".tmp")
    temp.write_text(yaml.safe_dump(report, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    temp.replace(file)


def base_rel(paths, path: Path) -> str:
    return path.relative_to(paths.root).as_posix()


def _new_entry(rec: dict, page: int | None) -> dict:
    return {
        "id": rec["file_id"] if page is None else f"{rec['file_id']}-p{page}",
        "file_id": rec["file_id"], "page": page, "name": rec["names"][0]["name"],
        "tier": rec["tier"], "category": rec["category"] or "未定",
        "rotation_degrees": 0, "rotation_confidence": "low", "deskew_degrees": 0.0,
        "base": None, "thumb": None, "width": None, "height": None,
        "char_height_px": None, "mode": None, "tiles": 0, "est_tokens": 0,
        "status": "failed", "error": None,
    }


def _finish(image: Image.Image, rec: dict, entry: dict, out_dir: Path, paths, cfg: dict) -> dict:
    """共同尾段：裁边已完成的基础上增强、度量、存档、估算。返回报告条目。"""
    pre = cfg["preprocess"]
    enhanced = enhance(image)
    if is_blank(enhanced, pre["blank_ink_ratio"]):
        entry["status"] = "blank"
        return entry
    height_px = char_height(enhanced)
    plan = read_plan(enhanced.width, enhanced.height, height_px, cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    enhanced.save(out_dir / "base.jpg", "JPEG", quality=90)
    thumb = save_thumb(enhanced, out_dir / "thumb.jpg", pre.get("thumb_long_edge", 420))
    entry.update({
        "status": "done", "base": base_rel(paths, out_dir / "base.jpg"), "thumb": base_rel(paths, thumb),
        "width": enhanced.width, "height": enhanced.height,
        "char_height_px": round(height_px, 1) if height_px else None,
        "mode": plan["mode"], "tiles": plan["tiles"], "est_tokens": plan["est_tokens"],
    })
    return entry


def _pipeline(source, rec: dict, out_dir: Path, paths, cfg: dict, page: int | None) -> dict:
    """单页流水线：source 是图片路径（松散图、成员图）或 PIL 图（PDF 渲染页）。"""
    pre = cfg["preprocess"]
    entry = _new_entry(rec, page)
    try:
        image = load_rgb(source, pre["base_long_edge"]) if isinstance(source, Path) else source
        degrees, confidence = detect_rotation(image)
        entry["rotation_degrees"], entry["rotation_confidence"] = degrees, confidence
        if confidence == "high" and degrees:
            image = image.rotate(-degrees, expand=True, fillcolor=(235, 235, 235))
        image, skew = deskew(image, pre["deskew_max_degrees"])
        entry["deskew_degrees"] = round(skew, 2)
        image = autocrop(image, pre["crop_margin_ratio"])
        return _finish(image, rec, entry, out_dir, paths, cfg)
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
        return entry


def process_record(rec: dict, paths, cfg: dict) -> list[dict]:
    """一条清单记录的预处理。图片一条条目；PDF 只处理 select_pages 选出的页。"""
    pre = cfg["preprocess"]
    source = catalog.source_path(rec, paths)
    if source is None:
        entry = _new_entry(rec, page=None)
        entry["error"] = "找不到源文件"
        return [entry]
    out_dir = paths.prepared / rec["file_id"]
    if rec["media_type"] != "pdf":
        return [_pipeline(source, rec, out_dir, paths, cfg, page=None)]
    pages = extract_pdf(source)
    numbers, _label = select_pages(pages, rec["tier"], pre["toc_page_count_max"])
    # 渲染与像素流程各自隔离：渲染异常由此处外层 catch 兜住，像素流程异常走 _pipeline 内层的条目级 try——单页失败只丢该页
    entries = []
    for number in numbers:
        entry = _new_entry(rec, page=number)
        try:
            page_image = render_page(source, number, long_side=pre["base_long_edge"])
            entry = _pipeline(page_image, rec, out_dir / f"p-{number}", paths, cfg, page=number)
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
        entries.append(entry)
    return entries


def _undetermined_sheets(report: dict, paths) -> int:
    """未定记录的缩略拼贴，供分类补判。"""
    items = []
    for entry in report["entries"]:
        if entry["status"] == "done" and entry["category"] == "未定" and entry["thumb"]:
            thumb = paths.root / entry["thumb"]
            if thumb.exists():
                items.append((len(items) + 1, thumb))
    count = 0
    for old in paths.review.glob("sheets/undetermined-*.jpg"):  # 先清旧拼贴：已判无关/已定的页不再滞留上一轮的画面
        old.unlink()
    for index in range(0, len(items), UNDERTERMINED_SHEET_CELLS):
        batch = items[index:index + UNDERTERMINED_SHEET_CELLS]
        target = paths.review / "sheets" / f"undetermined-{index // UNDERTERMINED_SHEET_CELLS + 1:02d}.jpg"
        make_contact_sheet(batch, target)
        count += 1
    return count


def run(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    # 预处理范围：无关文件（T4）不做；层级未定（tier 为 None，即类别「未定」）照常做——它们多半是待识读的谱页
    targets = [r for r in cat["files"] if r["tier"] != "T4" and r["media_type"] in MEDIA]
    report = load_report(paths)
    by_id = {entry["id"]: entry for entry in report["entries"]}
    # 条目元数据刷新覆盖报告里所有有清单记录的条目（含 T4/无关）：tier/category/name 是处理时快照，
    # review apply 补判后要随清单更新；无关判定正是未定拼贴最常见的裁决，漏掉会让已判无关的页滞留拼贴。
    # 限制：补判改层级后 PDF 页集不按新 tier 重选（会引发真实重渲染），需 cache reset preprocess 才重选。
    by_file = {r["file_id"]: r for r in cat["files"]}
    for entry in by_id.values():
        rec0 = by_file.get(entry["file_id"])
        if rec0 is not None:
            entry["tier"] = rec0["tier"]
            entry["category"] = rec0["category"] or "未定"
            entry["name"] = rec0["names"][0]["name"]
    stats: Counter = Counter()
    for rec in targets:
        if catalog.cache_get(rec, "preprocess").get("status") == "done":
            # 命中缓存不重做像素产物。
            stats["命中缓存"] += 1
            continue
        try:
            entries = process_record(rec, paths, cfg)
        except Exception as exc:  # 单条记录失败（损坏/加密的 PDF 等）不拖垮整轮，与 scan、extract-text 同一原则
            entries = [_new_entry(rec, page=None)]
            entries[0]["error"] = f"{type(exc).__name__}: {exc}"
        for entry in entries:
            by_id[entry["id"]] = entry
            stats[entry["status"]] += 1
        status = "done" if all(e["status"] != "failed" for e in entries) else "failed"
        error = next((e["error"] for e in entries if e["error"]), None)
        catalog.cache_set(rec, "preprocess", status, entries=len(entries), error=error)
    report["entries"] = list(by_id.values())
    save_report(paths, report)
    catalog.save(cat, paths)
    sheets = _undetermined_sheets(report, paths)
    tokens = sum(entry["est_tokens"] for entry in report["entries"] if entry["status"] == "done")
    print(f"预处理：待处理 {stats['done'] + stats['blank'] + stats['failed']}，"
          f"命中缓存 {stats['命中缓存']}，空白 {stats['blank']}，失败 {stats['failed']}")
    print(f"  条目 {len(report['entries'])} 条，识读方案估算 token 合计 {tokens}（预算表见 budget 命令）")
    if sheets:
        print(f"  未定拼贴 {sheets} 张：work/review/sheets/undetermined-*.jpg（看完用 review apply 补判）")
    for rec in targets:
        entry = catalog.cache_get(rec, "preprocess")
        if entry.get("status") == "failed":
            print(f"  ！{rec['names'][0]['name']}：{entry.get('error')}")
    return 0


def _add_preprocess(parser) -> None:
    """图像与扫描页预处理：判向、裁边、增强、分档估算，产出基准图与预算依据。零 token。"""
    parser.set_defaults(func=run)


cli.register("preprocess", _add_preprocess)
