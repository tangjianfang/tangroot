"""命令 budget：识读预算表——粗筛、识读、切块、校对、结构化的分项与合计，按层级与类别分组。"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from tangroot import cli
from tangroot.config import load_config, paths_of
from tangroot.preprocess import load_report

COARSE_SHEET_CELLS = 12
COARSE_SHEET_TOKENS = 1440  # 满贴拼贴（1200×900）的估算 token


def estimate(entries: Iterable[dict], cfg: dict) -> dict:
    """分项 token 估算。识读=mode read 的页，切块=mode tiles 的页，二者互斥。"""
    budget = cfg["budget"]
    done = [e for e in entries if e["status"] == "done"]
    read = sum(e["est_tokens"] for e in done if e["mode"] == "read")
    tiles = sum(e["est_tokens"] for e in done if e["mode"] == "tiles")
    sheets = -(-len(done) // COARSE_SHEET_CELLS)
    coarse = sheets * COARSE_SHEET_TOKENS
    recognize = read + tiles
    proofread = round(recognize * budget["proofread_factor"])
    extraction = round(recognize * budget["extraction_factor"])
    return {"pages": len(done), "coarse": coarse, "read": read, "tiles": tiles,
            "proofread": proofread, "extraction": extraction,
            "total": coarse + recognize + proofread + extraction}


def _table(groups: dict, cfg: dict) -> list[str]:
    keys = ("pages", "coarse", "read", "tiles", "proofread", "extraction", "total")
    lines = ["层级 | 类别 | 页数 | 粗筛 | 识读 | 切块 | 校对 | 结构化 | 合计"]
    order = sorted(groups, key=lambda k: (k[0] or "", k[1] or ""))
    total = dict.fromkeys(keys, 0)  # 预置全 0：空报告也要能输出「全部」行
    for tier, category in order:
        m = groups[(tier, category)]
        name = next((c["name"] for c in cfg["categories"] if c["id"] == category), category or "未定")
        cells = [tier or "?", name, m["pages"], m["coarse"], m["read"], m["tiles"],
                 m["proofread"], m["extraction"], m["total"]]
        lines.append(" | ".join(str(v) for v in cells))
        for key in keys:
            total[key] += m[key]
    lines.append("-" * 60)
    lines.append("全部 | | {pages} | {coarse} | {read} | {tiles} | {proofread} | {extraction} | {total}".format(**total))
    return lines


def run(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    entries = load_report(paths)["entries"]
    entries = [e for e in entries if e["tier"] != "T4"]  # 铁律 8：无关记录不识读，不计预算
    if args.tier:
        entries = [e for e in entries if e["tier"] == args.tier]
    if args.category:
        entries = [e for e in entries if e["category"] == args.category]
    # 按 (tier, category) 收集后整批估算：粗筛按组内页数取贴数，而非逐条目各算一贴
    by_group: dict = defaultdict(list)
    for entry in entries:
        by_group[(entry["tier"], entry["category"])].append(entry)
    groups = {key: estimate(members, cfg) for key, members in by_group.items()}
    lines = _table(groups, cfg)
    print("识读预算表（估算，实际以用量为准）：")
    for line in lines:
        print(f"  {line}")
    total = sum(m["total"] for m in groups.values())  # 与表格「全部」行同源
    limit = getattr(args, "max_tokens", None)
    if limit is not None and total > limit:
        print(f"  ⚠ 合计估算 {total} 超过软上限 {args.max_tokens}，请缩小范围（--tier / --category）")
    return 0


def _add_budget(parser) -> None:
    """识读预算表：粗筛、识读、切块、校对、结构化的分项与合计。--max-tokens 设软上限。"""
    parser.add_argument("--tier", help="只统计某层级（T1/T2/T3）")
    parser.add_argument("--category", help="只统计某内容类别 id")
    parser.add_argument("--max-tokens", type=int, default=None, help="软上限：合计超限时提示缩小范围")
    parser.set_defaults(func=run)


cli.register("budget", _add_budget)
