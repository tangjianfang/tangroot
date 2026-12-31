"""命令 cache：按「文件名 ↔ MD5」核对、查询、重置。"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

from tangroot import catalog, cli
from tangroot.config import paths_of
from tangroot.hashing import md5_file

VERDICTS = ("已处理", "新别名", "内容已变", "新文件")


def verify(cat: dict, directory: Path) -> list[dict]:
    """把目录里的每个文件与清单逐个对照。"""
    known_names = {n["name"] for r in cat["files"] for n in r["names"]}
    results = []
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        md5 = md5_file(path)
        rec = catalog.record(cat, md5)
        if rec is not None and any(n["name"] == path.name for n in rec["names"]):
            verdict = "已处理"
        elif rec is not None:
            verdict = "新别名"
        elif path.name in known_names:
            verdict = "内容已变"
        else:
            verdict = "新文件"
        results.append({"name": path.name, "path": str(path), "md5": md5, "verdict": verdict,
                        "file_id": rec["file_id"] if rec else None})
    return results


def apply_aliases(cat: dict, results: list[dict], directory: Path) -> int:
    """把“新别名”（同内容、新文件名）写回清单。路径取 verify 时记录的精确路径。"""
    added = 0
    for item in results:
        if item["verdict"] != "新别名":
            continue
        path = Path(item["path"])
        rec = catalog.record(cat, item["md5"])
        if rec is None:
            continue
        before = len(rec["names"])
        catalog.upsert(cat, md5=item["md5"], path=path, size=path.stat().st_size,
                       mtime=datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
                       real_format=rec["real_format"], media_type=rec["media_type"],
                       container=rec["container"], member_path=rec["member_path"])
        if len(rec["names"]) > before:  # 名字已存在时 upsert 不会新增别名，也不计数
            added += 1
    return added


def _resolve(cat: dict, key: str) -> dict | None:
    """按 MD5 / file_id 精确取一条；否则按文件名片段匹配，恰有一条才返回。"""
    bare = key.lower().removeprefix("f-")
    if bare and all(c in "0123456789abcdef" for c in bare):
        matches = [r for r in cat["files"] if r["md5"].startswith(bare)]
        if len(matches) == 1:
            return matches[0]
        if matches:
            print(f"“{key}”按 MD5 前缀匹配到 {len(matches)} 条记录，请写更长的前缀或完整 MD5。")
            return None
        # 前缀没有命中：继续按文件名找
    matches = [r for r in cat["files"] if any(key in n["name"] for n in r["names"])]
    if len(matches) != 1:
        print(f"没有找到：{key}" if not matches else f"“{key}”匹配到 {len(matches)} 条记录，请写得更确切些，或改用完整 MD5。")
        return None
    return matches[0]


def run_verify(args) -> int:
    directory = Path(args.dir)
    if not directory.is_dir():
        print(f"目录不存在：{directory}")
        return 2
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    results = verify(cat, directory)
    counts = Counter(r["verdict"] for r in results)
    print(f"核对目录：{directory}")
    print("  " + "    ".join(f"{v}：{counts[v]}" for v in VERDICTS))
    for item in results:
        if item["verdict"] != "已处理":
            print(f"  [{item['verdict']}] {Path(item['path']).relative_to(directory)}    MD5={item['md5']}"
                  + (f"    正本 {item['file_id']}" if item["file_id"] else ""))
    if args.update:
        added = apply_aliases(cat, results, directory)
        if added:
            catalog.save(cat, paths)
            print(f"  已把 {added} 个新别名写回清单")
        else:
            print("  没有需要写回的新别名")
    return 0


def run_lookup(args) -> int:
    cat = catalog.load(paths_of(args).catalog_yaml)
    rec = _resolve(cat, args.key)
    if rec is None:
        return 2
    print(yaml.safe_dump(rec, allow_unicode=True, sort_keys=False, width=200).rstrip())
    if rec["cache"]:
        print("阶段：" + "；".join(
            f"{catalog.label(stage)}：{catalog.status_label(entry['status'])}" for stage, entry in rec["cache"].items()))
    return 0


def run_reset(args) -> int:
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    rec = _resolve(cat, args.key)
    if rec is None:
        return 2
    try:
        stages = catalog.cache_reset(rec, args.stage)
    except ValueError as exc:
        print(exc)
        return 2
    if not stages:
        print(f"{rec['file_id']}（{rec['names'][0]['name']}）没有可清除的缓存" + (f"：{args.stage}" if args.stage else ""))
        return 0
    catalog.save(cat, paths)
    print(f"已清除 {rec['file_id']}（{rec['names'][0]['name']}）的缓存：{'、'.join(catalog.label(s) for s in stages)}")
    return 0


def _add_cache(parser) -> None:
    """缓存核对：verify 逐文件对照，lookup 查询，reset 清除以便重做。"""
    actions = parser.add_subparsers(dest="action", metavar="<操作>")
    check = actions.add_parser("verify", help="把目录里的文件与清单逐个对照")
    check.add_argument("--dir", required=True, help="要核对的目录")
    check.add_argument("--update", action="store_true", help="把“新别名”写回清单")
    check.set_defaults(func=run_verify)
    find = actions.add_parser("lookup", help="按 MD5、file_id 或文件名查记录")
    find.add_argument("key")
    find.set_defaults(func=run_lookup)
    clear = actions.add_parser("reset", help="清除记录的阶段缓存，使其重做")
    clear.add_argument("key", help="MD5、file_id 或文件名")
    clear.add_argument("--stage", help="只清该阶段（写中文标签或英文键）；省略则清全部")
    clear.set_defaults(func=run_reset)


cli.register("cache", _add_cache)
