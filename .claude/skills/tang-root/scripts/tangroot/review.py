"""命令 review：分类复核。prepare 生成待判清单与缩略图拼贴，apply 把判定写回清单。"""
from __future__ import annotations

import json
from pathlib import Path

from tangroot import catalog, cli, textstage
from tangroot.config import category_dirs, load_config, paths_of
from tangroot.thumbs import make_contact_sheet, make_thumb

SHEET_SIZE = 12
PAIRS_PER_SHEET = 6
DECISION_FIELDS = {"file_id", "category", "region", "branch", "tier", "duplicate_of", "note"}
TIERS = {"T1", "T2", "T3", "T4"}


def _rel(path: Path, paths) -> str:
    return path.relative_to(paths.root).as_posix()


def _thumb(rec: dict | None, paths) -> Path | None:
    """为图片或 PDF 生成缩略图（已有则复用）；不适用或失败时返回 None。"""
    if rec is None or rec["media_type"] not in ("image", "pdf"):
        return None
    source = catalog.source_path(rec, paths)
    if source is None:
        return None
    target = paths.review / "thumbs" / f"{rec['file_id']}.jpg"
    if not target.exists():
        try:
            make_thumb(source, target)
        except Exception:
            return None
    return target


def _text_head(rec: dict, paths) -> str | None:
    entry = rec["cache"].get("text") or {}
    if not entry.get("output"):
        if entry:
            return "取文情况：" + catalog.status_label(entry["status"]) + (
                f"（{entry['error']}）" if entry.get("error") else "")
        return None
    text = (paths.root / entry["output"]).read_text(encoding="utf-8")
    body = text.split("\n---\n", 1)[-1] if text.startswith("---\n") else text
    return " ".join(body.split())[:300]


def _hint(rec: dict, cat: dict, paths) -> dict:
    tier = rec["tier"] or "未定"
    hint = {"当前判定": f"类别 {rec['category'] or '未定'}，地域 {rec['region']}，支系 {rec['branch']}，层级 {tier}",
            "依据": rec["classify"].get("rule") or "文件名没有命中任何规则"}
    if rec.get("suspect_dup_of"):
        origin = catalog.record(cat, rec["suspect_dup_of"])
        hint["疑似重复"] = f"可能与 {rec['suspect_dup_of']}（{origin['names'][0]['name'] if origin else '?'}）是同一页，看 dups 对比图"
    if rec.get("container"):
        parent = catalog.record(cat, rec["container"])
        hint["所属"] = parent["names"][0]["name"] if parent else rec["container"]
    head = _text_head(rec, paths)
    if head:
        hint["文本开头"] = head
    if rec.get("pages"):
        hint["页数"] = rec["pages"]
    return hint


def _pending(cat: dict) -> list[dict]:
    """需要复核的记录：规则判不出的、疑似重复的、继承压缩包类别的；不含已确认的重复件。"""
    return [rec for rec in cat["files"] if rec["classify"].get("needs_ai") and not rec["near_dup_of"]]


def prepare(paths, cfg: dict) -> dict:
    cat = catalog.load(paths.catalog_yaml)
    paths.review.mkdir(parents=True, exist_ok=True)  # 全为文本待复核时没有别的写入方会建目录
    items = []
    for number, rec in enumerate(_pending(cat), 1):
        item = {"n": number, "file_id": rec["file_id"], "name": rec["names"][0]["name"],
                "media_type": rec["media_type"], "hint": _hint(rec, cat, paths)}
        thumb = _thumb(rec, paths)
        if thumb is not None:
            item["_thumb"] = thumb
        items.append(item)

    thumbed = [item for item in items if "_thumb" in item]
    groups: dict[int, list] = {}
    for index, item in enumerate(thumbed):
        groups.setdefault(index // SHEET_SIZE + 1, []).append((item["n"], item["_thumb"]))
    for sheet_no, members in groups.items():
        target = paths.review / "sheets" / f"sheet-{sheet_no:02d}.jpg"
        make_contact_sheet(members, target)
        for item in thumbed[(sheet_no - 1) * SHEET_SIZE: sheet_no * SHEET_SIZE]:
            item["sheet"] = _rel(target, paths)
    for item in thumbed:
        del item["_thumb"]

    pairs = []
    for rec in cat["files"]:
        if not rec.get("suspect_dup_of") or rec["near_dup_of"] or not rec["classify"].get("needs_ai"):
            continue
        mine = _thumb(rec, paths)
        origin = _thumb(catalog.record(cat, rec["suspect_dup_of"]), paths)
        if mine is not None and origin is not None:
            pairs.append((rec["file_id"], mine, origin))
    number_of = {item["file_id"]: item["n"] for item in items}
    for index in range(0, len(pairs), PAIRS_PER_SHEET):  # 每行：左格疑似（标 n），右格正本（标 n+10000）
        members = []
        for file_id, mine, origin in pairs[index:index + PAIRS_PER_SHEET]:
            members += [(number_of.get(file_id, 0), mine), (number_of.get(file_id, 0) + 10000, origin)]
        target = paths.review / "sheets" / f"dups-{index // PAIRS_PER_SHEET + 1:02d}.jpg"
        make_contact_sheet(members, target, cols=2)

    (paths.review / "to_classify.json").write_text(
        json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"count": len(items), "thumbed": len(thumbed), "sheets": len(groups),
            "dup_sheets": (len(pairs) + PAIRS_PER_SHEET - 1) // PAIRS_PER_SHEET}


def _validate(cat: dict, cfg: dict, decisions: list[dict]) -> list[str]:
    rules = cfg["classification"]
    allowed = {
        "category": set(category_dirs(cfg)) | {rules["unknown_category"]},
        "region": set(rules["regions"]) | {rules["unknown_category"]},
        "branch": set(rules["branches"]) | {rules["unknown_category"]},
        "tier": TIERS,
    }
    problems = []
    for index, decision in enumerate(decisions, 1):
        label = f"第 {index} 条（{decision.get('file_id')}）"
        rec = catalog.record(cat, str(decision.get("file_id", "")))
        if rec is None:
            problems.append(f"{label}：找不到该记录")
        unknown = set(decision) - DECISION_FIELDS
        if unknown:
            problems.append(f"{label}：无法识别的字段 {sorted(unknown)}")
        if (rec is not None and rec.get("suspect_dup_of") and not rec.get("near_dup_of")
                and decision.get("duplicate_of") is None):
            problems.append(f"{label}：该记录疑似重复必须裁决，duplicate_of 必须填正本 file_id 或 false（驳回）")
        for key, choices in allowed.items():
            if decision.get(key) is not None and decision[key] not in choices:
                problems.append(f"{label}：{key}={decision[key]} 不在可选范围内")
        origin = catalog.record(cat, str(decision.get("duplicate_of") or "")) if decision.get("duplicate_of") else None
        if decision.get("duplicate_of"):
            if origin is None or origin is rec:
                problems.append(f"{label}：duplicate_of 指向的记录不存在（或指向了自己）")
            elif origin["near_dup_of"]:
                problems.append(f"{label}：duplicate_of 指向的也是重复件，请指向正本 {origin['near_dup_of']}")
    return problems


def _retire(paths, cat: dict, rec: dict) -> None:
    """判为无关的文件只登记：撤下已产出的文本，清掉文本抽取与归档缓存，连同它抽出的内嵌图片。"""
    rec["tier"] = "T4"
    targets = [rec, *(child for child in cat["files"] if child.get("container") == rec["file_id"])]
    for target in targets:
        entry = target["cache"].get("text")
        if entry and entry.get("output"):
            (paths.root / entry["output"]).unlink(missing_ok=True)
        for stage in ("text", "copy"):
            target["cache"].pop(stage, None)


def apply(cat: dict, paths, cfg: dict, decisions: list[dict], by: str = "ai") -> list[str]:
    """校验并应用判定。有任何问题就原样返回问题列表、不改动清单；成功返回空列表。"""
    problems = _validate(cat, cfg, decisions)
    if problems:
        return problems
    for decision in decisions:
        rec = catalog.record(cat, decision["file_id"])
        previous = rec["category"]
        for key in ("category", "region", "branch", "tier"):
            if key in decision:
                rec[key] = decision[key]
        if "tier" not in decision and "category" in decision:
            rec["tier"] = cfg["classification"]["tier_defaults"].get(decision["category"])
        rec["classify"] = {"by": by, "rule": rec["classify"].get("rule"), "confidence": "high",
                           "needs_ai": False, "note": decision.get("note"), "at": catalog.now()}
        if "duplicate_of" in decision:
            if decision["duplicate_of"] is False:  # 驳回：确认与该正本不是同一页（对其他正本仍会标记）
                rec["dup_rejected_of"] = rec["suspect_dup_of"]
                rec["suspect_dup_of"] = None
                rec["classify"]["dup_rejected"] = True
            elif decision["duplicate_of"]:
                rec["near_dup_of"] = decision["duplicate_of"]
                rec["suspect_dup_of"] = None
        if rec["category"] == "wuguan":
            _retire(paths, cat, rec)
        elif rec["category"] != previous:
            rec["cache"].pop("copy", None)  # 类别变了，归档位置要跟着变：下次 copy 重做
        catalog.cache_set(rec, "classify", "done", by=by)
    catalog.save(cat, paths)
    textstage.write_index(cat, paths)
    return []


def run_prepare(args) -> int:
    stats = prepare(paths_of(args), load_config())
    print(f"待复核 {stats['count']} 条 → work/review/to_classify.json")
    print(f"  图片与 PDF {stats['thumbed']} 条：拼贴图 {stats['sheets']} 张（work/review/sheets/sheet-*.jpg，格子左上角是 n）")
    print(f"  疑似重复对比图 {stats['dup_sheets']} 张（dups-*.jpg：每行左格疑似、右格正本，编号大于 10000 的是正本）")
    print("  文本类只看 hint 里的“文本开头”。判定写入 work/review/decisions.json 后运行 review apply。")
    return 0


def run_apply(args) -> int:
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    decisions = json.loads(Path(args.decisions).read_text(encoding="utf-8"))["decisions"]
    problems = apply(cat, paths, load_config(), decisions, args.by)
    if problems:
        print("判定没有被应用，请修正后重跑：")
        for problem in problems:
            print(f"  - {problem}")
        return 2
    print(f"已应用 {len(decisions)} 条判定（来源 {args.by}）→ archive/catalog.yaml")
    if any(decision.get("category") == "wuguan" for decision in decisions):
        print("  其中判为无关的记录已撤下文本归档（只登记）")
    return 0


def _add_review(parser) -> None:
    """分类复核：prepare 生成待判清单与缩略图拼贴，apply 写回判定。"""
    actions = parser.add_subparsers(dest="action", metavar="<操作>")
    prep = actions.add_parser("prepare", help="生成 work/review/to_classify.json 与拼贴图")
    prep.set_defaults(func=run_prepare)
    app = actions.add_parser("apply", help="把 decisions.json 里的判定写回清单")
    app.add_argument("decisions", help="判定文件路径")
    app.add_argument("--by", choices=("ai", "user"), default="ai",
                     help="判定来源：ai（默认）或 user（用户确认，后续重跑不覆盖）")
    app.set_defaults(func=run_apply)


cli.register("review", _add_review)
