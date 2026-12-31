"""命令 recognize：AI 识读的规划与落账——粗筛、转写、校对由子代理看图完成，这里管确定性部分。"""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from PIL import Image

from tangroot import catalog, cli
from tangroot.config import load_config, paths_of
from tangroot.prep.metrics import read_plan
from tangroot.preprocess import load_report, save_report

SCOPE_TIERS = {"core": ("T1",), "related": ("T1", "T2"), "all": ("T1", "T2", "T3")}


def build_batches(cat: dict, report: dict, cfg: dict, scope: str) -> dict:
    """按范围把预处理 done 条目切成粗筛批（每批 sheet_cells 页）。"""
    rec = set(SCOPE_TIERS.get(scope, ("T1",)))
    usable = [e for e in report["entries"]
              if e["status"] == "done" and e["tier"] in rec]
    usable.sort(key=lambda e: (e["tier"], e["category"], e["id"]))
    cells = cfg["recognize"]["sheet_cells"]
    batches = []
    for index in range(0, len(usable), cells):
        chunk = usable[index:index + cells]
        batches.append({"id": f"coarse-{len(batches) + 1:02d}", "kind": "coarse",
                        "pages": [{"id": e["id"], "file_id": e["file_id"], "page": e["page"],
                                   "thumb": e.get("thumb"), "name": e["name"]} for e in chunk]})
    return {"scope": scope, "batches": batches}


def save_batches(paths, data: dict) -> Path:
    out = paths.work / "recognize" / "batches.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    return out


def run_plan(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    report = load_report(paths)
    scope = getattr(args, "scope", None) or cfg["recognize"]["scope"]
    data = build_batches(cat, report, cfg, scope)
    out = save_batches(paths, data)
    pages = sum(len(b["pages"]) for b in data["batches"])
    print(f"范围 {scope}：{pages} 页 → {len(data['batches'])} 个粗筛批 → {out.relative_to(paths.root)}")
    print("  逐批派子代理看拼贴图（提示词 .claude/skills/tang-root/references/coarse-prompt.md），"
          "产物 work/recognize/coarse/<批id>.json 后运行 recognize ingest。")
    return 0


def run_sheets(args) -> int:
    """按批清单把每页缩略图拼成粗筛拼贴图，并把 sheet 路径回写进批清单。"""
    from tangroot.thumbs import make_contact_sheet

    paths = paths_of(args)
    batch_file = paths.work / "recognize" / "batches.yaml"
    if not batch_file.exists():
        print("先运行 recognize plan 生成批清单")
        return 2
    batches = yaml.safe_load(batch_file.read_text(encoding="utf-8"))
    report = load_report(paths)
    thumb_of = {e["id"]: e.get("thumb") for e in report["entries"]}
    made = 0
    for batch in batches.get("batches", []):
        items = []
        for page in batch.get("pages", []):
            thumb = thumb_of.get(page["id"])
            if thumb and (paths.root / thumb).exists():
                items.append((len(items) + 1, paths.root / thumb))
        target = paths.work / "recognize" / "sheets" / f"{batch['id']}.jpg"
        make_contact_sheet(items, target)
        batch["sheet"] = target.relative_to(paths.root).as_posix()
        made += 1
    batch_file.write_text(yaml.safe_dump(batches, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    print(f"粗筛拼贴：{made} 张 → work/recognize/sheets/（批清单已回写 sheet 字段）")
    return 0


def run_status(args) -> int:
    """识读进度按预处理报告条目统计（页级状态都在条目上，catalog 只存记录摘要）。"""
    paths = paths_of(args)
    entries = load_report(paths)["entries"]
    coarse = sum(1 for e in entries if e.get("relevant") is not None)
    done = sum(1 for e in entries if e.get("transcribe") == "done")
    proofread = sum(1 for e in entries if e.get("verdict"))
    pending = sum(1 for e in entries if e.get("verdict") == "pending_review")
    print(f"识读进度：粗筛 {coarse} 条，转写 {done} 条，校对裁决 {proofread} 条（其中待复核 {pending}）")
    return 0


def prepare_image(paths, entry: dict, mode: str, tile_long: int | None = None) -> list[Path]:
    """从基准图生成识读档（read.jpg）或切块（tile-<行>-<列>.jpg）。幂等：已存在即跳过。"""
    out_dir = paths.prepared / entry["file_id"]
    if entry.get("page") is not None:
        out_dir = out_dir / f"p-{entry['page']}"
    base = out_dir / "base.jpg"
    cfg = load_config()
    pre = cfg["preprocess"]
    if mode == "read":
        target = out_dir / "read.jpg"
        if target.exists():
            return [target]
        with Image.open(base) as image:
            ratio = min(1.0, pre["read_long_edge"] / max(image.size))
            image = image.resize((round(image.width * ratio), round(image.height * ratio)),
                                 Image.Resampling.LANCZOS)
            image.convert("RGB").save(target, "JPEG", quality=90)
        return [target]
    # tiles：按 read_plan 同款几何切二维网格，块间重叠 tile_overlap_ratio 防切行断字。
    # 块长边 tile_long 由粗筛的手写/印刷判定折算（见 run_prepare_images）；未给时按手写阈值走 read_plan 兜底。
    # 基准图只解码一次，全部切块从同一张图上裁
    with Image.open(base) as image:
        width, height = image.size
        if tile_long is None:
            plan = read_plan(width, height, pre["char_height_target"]["handwritten"], cfg)
            tile_long = plan.get("tile_long") or pre["read_long_edge"]
        step = tile_long * (1.0 - pre["tile_overlap_ratio"])
        products = []
        for row in range((height + int(step) - 1) // int(step)):
            for col in range((width + int(step) - 1) // int(step)):
                target = out_dir / f"tile-{row + 1}-{col + 1}.jpg"
                if not target.exists():
                    x0 = min(round(col * step), width - 1)
                    y0 = min(round(row * step), height - 1)
                    x1 = min(x0 + tile_long, width)
                    y1 = min(y0 + tile_long, height)
                    image.crop((x0, y0, x1, y1)).convert("RGB").save(target, "JPEG", quality=90)
                products.append(target)
    return products


def _substates(rec: dict) -> dict:
    """recognize 缓存里的子状态字段（coarse / transcribe / proofread …），不含 cache_set 自己管的 status / at。

    cache_set(rec, stage, status, **extra) 的 extra 不能带 status / at（TypeError 多值），旧缓存字典不能原样回灌。
    """
    return {k: v for k, v in catalog.cache_get(rec, "recognize").items() if k not in ("status", "at")}


def ingest_coarse(paths, cfg: dict) -> dict:
    """校验并落账全部粗筛批 JSON：页级判定写进 preprocess 报告条目（id 唯一、天然页级）。返回统计。"""
    report = load_report(paths)
    by_id = {e["id"]: e for e in report["entries"]}
    stats = {"pages": 0, "relevant": 0, "skipped": 0, "batches": 0, "unknown": 0}
    batch_dir = paths.work / "recognize" / "coarse"
    if not batch_dir.exists():
        return stats
    for batch_file in sorted(batch_dir.glob("*.json")):
        payload = json.loads(batch_file.read_text(encoding="utf-8"))
        stats["batches"] += 1
        for page in payload.get("pages", []):
            entry = by_id.get(page["id"])
            if entry is None:
                stats["unknown"] += 1
                continue
            entry["relevant"] = bool(page.get("relevant"))
            entry["read_mode"] = page.get("mode") or "read"
            entry["handwritten"] = bool(page.get("handwritten"))
            entry["page_type"] = page.get("type")
            entry["summary"] = page.get("summary")
            stats["pages"] += 1
            stats["relevant"] += 1 if entry["relevant"] else 0
            stats["skipped"] += 0 if entry["relevant"] else 1
    save_report(paths, report)
    # 记录级进度摘要：该记录的全部条目都粗筛过 → coarse done
    cat = catalog.load(paths.catalog_yaml)
    for rec in cat["files"]:
        own = [e for e in report["entries"] if e["file_id"] == rec["file_id"]]
        judged = [e for e in own if e.get("relevant") is not None]
        if own and len(judged) == len(own):
            extra = _substates(rec)
            extra["coarse"] = "done"
            catalog.cache_set(rec, "recognize", "in_progress", **extra)
    catalog.save(cat, paths)
    return stats


def run_prepare_images(args) -> int:
    """按预处理报告条目驱动：status done 且粗筛判相关的条目（含 PDF 页条目）各按自己的 read_mode 出档。"""
    paths = paths_of(args)
    pre = load_config()["preprocess"]
    made = 0
    for entry in load_report(paths)["entries"]:
        if entry["status"] != "done" or not entry.get("relevant"):
            continue
        mode = entry.get("read_mode") or "read"
        tile_long = None
        if mode == "tiles" and entry.get("char_height_px"):
            # 手写 36 / 印刷 24：块长边 = 1568 × 字高 / 目标（M1b read_plan 同款），封顶 read_long_edge
            target = pre["char_height_target"]["handwritten" if entry.get("handwritten") else "printed"]
            tile_long = min(pre["read_long_edge"], round(pre["read_long_edge"] * entry["char_height_px"] / target))
        made += len(prepare_image(paths, entry, mode=mode, tile_long=tile_long))
    print(f"识读档/切块：生成 {made} 个文件（已存在的不重做）")
    return 0


def run_ingest(args) -> int:
    paths = paths_of(args)
    stats = ingest_coarse(paths, load_config())
    unknown = f"，报告外 {stats['unknown']} 页（id 不在预处理报告）" if stats["unknown"] else ""
    print(f"粗筛落账：{stats['batches']} 批 / {stats['pages']} 页，相关 {stats['relevant']}，"
          f"不相关跳过 {stats['skipped']}{unknown}")
    return 0


def _no_space(text: str) -> list[str]:
    return [c for c in text if not c.isspace()]


def diff_texts(a: str, b: str) -> float:
    """字符差异率：去空白后逐字符编辑距离 ÷ 较长一方的长度（0～1）。标点算字符；转写页文本量小，O(n·m) 可接受。"""
    a, b = _no_space(a), _no_space(b)
    if not a and not b:
        return 0.0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1] / max(len(a), len(b))


def _stem(entry: dict) -> str:
    """转写产物主文件名：顶层条目 p，PDF 页条目 p<N>（与 transcribe-prompt.md 的命名契约一致）。"""
    return "p" if entry.get("page") is None else f"p{entry['page']}"


def _body(md_path: Path) -> str:
    """Markdown 正文：去 frontmatter，并在「## 与第一版差异」处截断——校对附录只是对照记录，不参与差异率。"""
    text = md_path.read_text(encoding="utf-8")
    if text.startswith("---\n"):
        text = text.split("\n---\n", 1)[-1]
    return text.split("\n## 与第一版差异", 1)[0]


def ingest_transcribe(paths, cfg: dict) -> dict:
    """校验转写产物（transcripts/ai/<file_id>/<stem>.md + .json）存在且 JSON 合法；transcribe 状态落报告条目（页级，与 Task 2 同构）。"""
    report = load_report(paths)
    stats = {"pages": 0, "missing": 0, "invalid": 0}
    for entry in report["entries"]:
        if entry["status"] != "done" or not entry.get("relevant"):
            continue
        d = paths.root / "transcripts" / "ai" / entry["file_id"]
        stem = _stem(entry)
        md, js = d / f"{stem}.md", d / f"{stem}.json"
        if not (md.exists() and js.exists()):
            stats["missing"] += 1
            continue
        try:
            meta = json.loads(js.read_text(encoding="utf-8"))
            confidence = float(meta["confidence"])
        except Exception:  # JSON 不合法 / 不是对象 / 缺 confidence / 非数值：形态不对，与缺产物分开计
            stats["invalid"] += 1
            continue
        if not 0.0 <= confidence <= 1.0:
            stats["invalid"] += 1
            continue
        entry["transcribe"] = "done"
        entry["confidence"] = confidence
        stats["pages"] += 1
    save_report(paths, report)
    return stats


def run_ingest_transcribe(args) -> int:
    paths = paths_of(args)
    stats = ingest_transcribe(paths, load_config())
    invalid = f"，产物不合法 {stats['invalid']} 页（JSON 坏或缺 confidence）" if stats["invalid"] else ""
    print(f"转写落账：{stats['pages']} 页，缺产物 {stats['missing']} 页{invalid}")
    return 0


def run_compare(args) -> int:
    """双路比对：第一版 <stem>.md 与独立校对版 <stem>.proofread.md 的字符差异率 ≤ diff_review_ratio 采纳，超过待复核。"""
    paths = paths_of(args)
    ratio_threshold = load_config()["recognize"]["diff_review_ratio"]
    report = load_report(paths)
    counts = {"adopted": 0, "pending_review": 0, "no_proofread": 0}
    for entry in report["entries"]:
        if entry.get("transcribe") != "done":
            continue
        d = paths.root / "transcripts" / "ai" / entry["file_id"]
        stem = _stem(entry)
        first, second = d / f"{stem}.md", d / f"{stem}.proofread.md"
        if not second.exists():
            counts["no_proofread"] += 1
            continue
        ratio = diff_texts(_body(first), _body(second))
        entry["diff_ratio"] = round(ratio, 4)
        entry["verdict"] = "adopted" if ratio <= ratio_threshold else "pending_review"
        counts[entry["verdict"]] += 1
    save_report(paths, report)
    print(f"比对：采纳 {counts['adopted']}，待复核 {counts['pending_review']}，无校对版 {counts['no_proofread']}")
    return 0


def run(args) -> int:
    return args.func(args) or 0


def _add_recognize(parser) -> None:
    """AI 识读：plan 生成粗筛批次，prepare-images 按粗筛读法生成档图，ingest 把粗筛 JSON 落到预处理报告条目，
    ingest-transcribe 校验转写产物落账，compare 双路比对，status 汇报进度。"""
    actions = parser.add_subparsers(dest="action", metavar="<操作>")
    plan = actions.add_parser("plan", help="生成粗筛批次清单 work/recognize/batches.yaml")
    plan.add_argument("--scope", choices=("core", "related", "all"), default=None, help="识读范围（默认取配置）")
    plan.set_defaults(func=run_plan)
    prep = actions.add_parser("prepare-images", help="按粗筛读法从基准图生成识读档/切块图")
    prep.set_defaults(func=run_prepare_images)
    ing = actions.add_parser("ingest", help="校验粗筛 JSON，页级判定落预处理报告条目")
    ing.set_defaults(func=run_ingest)
    ing_t = actions.add_parser("ingest-transcribe", help="校验转写产物（p*.md / p*.json）并落账到报告条目")
    ing_t.set_defaults(func=run_ingest_transcribe)
    cmp = actions.add_parser("compare", help="双路比对：差异率超 diff_review_ratio 待复核，否则采纳")
    cmp.set_defaults(func=run_compare)
    sheet = actions.add_parser("sheets", help="按批清单生成粗筛拼贴图并回写 sheet 字段")
    sheet.set_defaults(func=run_sheets)
    stat = actions.add_parser("status", help="汇报识读进度")
    stat.set_defaults(func=run_status)
    parser.set_defaults(func=lambda args: (
        print("用法：recognize <plan|prepare-images|ingest|ingest-transcribe|compare|status>"), 0)[1])


cli.register("recognize", _add_recognize)
