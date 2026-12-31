"""命令 scan：盘点——MD5、真实格式、解包、去重标记、规则分类。幂等，可重复运行。"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image

from tangroot import catalog, cli, classify, unpack
from tangroot.config import load_config, paths_of
from tangroot.dedupe import mark_suspects
from tangroot.formats import sniff
from tangroot.hashing import md5_file, phash64

ARCHIVE_FORMATS = {"zip", "rar", "7z"}
JUNK_FILES = {"thumbs.db", "desktop.ini"}  # Windows 缩略图缓存与文件夹视图配置：不是资料，不登记
SUMMARY_KEYS = ("顶层文件", "登记失败", "已解包", "解包命中缓存", "解包失败", "疑似重复标记", "继承压缩包类别")


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")


def _register_file(cat: dict, path: Path, container: dict | None = None, member_path: str | None = None) -> dict:
    fmt = sniff(path)
    return catalog.upsert(
        cat, md5=md5_file(path), path=path, size=path.stat().st_size, mtime=_mtime(path),
        real_format=fmt.real_format, media_type=fmt.media_type, encoding=fmt.encoding,
        container=container["file_id"] if container else None, member_path=member_path,
    )


def _fill_media_info(rec: dict, paths) -> None:
    """补齐图片像素与 PDF 页数；文件损坏时记下原因，盘点继续。读取成功时清掉上次失败留下的 error。"""
    if rec["width"] is not None or rec["pages"] is not None:
        return
    source = catalog.source_path(rec, paths)
    if source is None:
        return
    try:
        if rec["media_type"] == "image":
            with Image.open(source) as image:
                rec["width"], rec["height"] = image.size
        elif rec["real_format"] == "pdf":
            import pymupdf

            with pymupdf.open(source) as doc:
                rec["pages"] = doc.page_count
    except Exception as exc:
        rec["error"] = f"读取媒体信息失败：{exc}"
    else:
        if rec["width"] is not None or rec["pages"] is not None:  # 读取成功且确实补上了信息
            rec["error"] = None


def run_scan(paths, src: Path) -> Counter:
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    cat["source_dir"] = str(src)
    stats = Counter()

    # 1. 顶层文件：跳过系统垃圾文件；单个文件登记失败（QQ 边扫边改名、权限等）只计数，不中断整轮盘点
    for path in sorted(p for p in src.rglob("*") if p.is_file() and p.name.lower() not in JUNK_FILES):
        try:
            _register_file(cat, path)
        except Exception as exc:
            stats["登记失败"] += 1  # 单个文件登记失败（下载未完成、权限等）不拖垮整个扫描
            print(f"  ！登记失败：{path.name}：{exc}")
            continue
        stats["顶层文件"] += 1

    # 2. 解包（命中缓存则跳过）
    for rec in list(cat["files"]):
        if rec["container"] is not None or rec["real_format"] not in ARCHIVE_FORMATS:
            continue
        if catalog.cache_get(rec, "unpack").get("status") == "done":
            stats["解包命中缓存"] += 1
            continue
        source = catalog.source_path(rec, paths)
        dest = paths.unpacked / rec["file_id"]
        rec["error"] = None  # 每次尝试从干净状态开始，失败会在下面重新写入，不留上次的陈旧错误
        try:
            result = unpack.extract(source, rec["real_format"], dest)
            for member in result.files:
                _register_file(cat, member, container=rec, member_path=member.relative_to(dest).as_posix())
            catalog.cache_set(rec, "unpack", "done", files=len(result.files), skipped=result.skipped)
            stats["已解包"] += 1
        except Exception as exc:
            catalog.cache_set(rec, "unpack", "failed", error=str(exc))
            rec["error"] = f"解包失败：{exc}"
            stats["解包失败"] += 1

    # 3. 媒体信息与疑似重复
    lookup = {rec["file_id"]: rec for rec in cat["files"]}
    hashes: dict[str, int] = {}
    for rec in cat["files"]:
        _fill_media_info(rec, paths)
        if rec["media_type"] == "image" and not rec["near_dup_of"]:
            source = catalog.source_path(rec, paths)
            if source is not None:
                try:
                    with Image.open(source) as image:
                        hashes[rec["file_id"]] = phash64(image)
                except Exception as exc:
                    rec["error"] = f"无法读取图片：{exc}"
                else:
                    rec["error"] = None
    stats["疑似重复标记"] = mark_suspects(cat, hashes, lookup)

    # 4. 规则分类：只覆盖规则判定的记录，AI 与用户做过的判定保留
    for rec in cat["files"]:
        if rec["classify"].get("by") in ("ai", "user"):
            continue
        info = classify.classify_by_name(rec["names"][0]["name"], rec["media_type"], cfg)
        rec.update(category=info["category"], region=info["region"], branch=info["branch"], tier=info["tier"])
        needs_ai = info["needs_ai"] or bool(rec["suspect_dup_of"])
        rec["classify"] = {"by": "rule", "rule": info["rule"], "confidence": info["confidence"], "needs_ai": needs_ai}
        if rec["container"] and classify.inherit_container(rec, lookup[rec["container"]]):
            stats["继承压缩包类别"] += 1
        catalog.cache_set(rec, "scan", "done")

    catalog.save(cat, paths)
    stats["记录总数"] = len(cat["files"])
    stats["文件名总数"] = sum(len(r["names"]) for r in cat["files"])
    stats["待复核"] = sum(1 for r in cat["files"] if r["classify"].get("needs_ai") and not r["near_dup_of"])
    return stats


def _report(stats: Counter, cat: dict) -> None:
    print(f"清单：{stats['记录总数']} 条记录，{stats['文件名总数']} 个文件名 → archive/catalog.yaml、archive/catalog.csv")
    for key in SUMMARY_KEYS:
        if stats[key]:
            print(f"  {key}：{stats[key]}")
    by_category = Counter(r["category"] or classify.UNDETERMINED for r in cat["files"])
    print("  内容类别：" + "，".join(f"{k} {v}" for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])))
    print(f"  待复核：{stats['待复核']} 条（下一步：extract-text，然后 review prepare）")
    for rec in [r for r in cat["files"] if r.get("error")][:20]:
        print(f"  ！{rec['names'][0]['name']}：{rec['error']}")


def run(args) -> int:
    src = Path(args.src).resolve()  # 存进清单的 path/source_dir 一律绝对路径，换目录重扫时 source_path 才能命中
    if not src.is_dir():
        print(f"源目录不存在：{src}")
        return 2
    paths = paths_of(args)
    stats = run_scan(paths, src)
    _report(stats, catalog.load(paths.catalog_yaml))
    return 0


def _add_scan(parser) -> None:
    """盘点源目录：MD5、真实格式、解包、去重标记、规则分类。"""
    parser.add_argument("--src", required=True, help="源目录（只读）")
    parser.set_defaults(func=run)


cli.register("scan", _add_scan)
