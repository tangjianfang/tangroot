"""命令 copy：把顶层资料单元复制到 archive/<序号_类别>/<file_id>_<可读名>/。源目录只读。"""
from __future__ import annotations

import shutil
from collections import Counter
from pathlib import Path

from tangroot import catalog, cli
from tangroot.classify import UNDETERMINED
from tangroot.config import category_dirs, load_config, paths_of
from tangroot.naming import readable_stem

ARCHIVE_FORMATS = {"zip", "rar", "7z"}


def dest_dir(paths, dirs: dict[str, str], rec: dict) -> Path:
    return paths.archive / dirs[rec["category"]] / f"{rec['file_id']}_{readable_stem(rec['names'][0]['name'])}"


def _remove_old(paths, rec: dict, target_dir: Path | None) -> None:
    """删除旧归档位置（类别变化或改为无关后）。只认 archive/<类别>/<单元> 一层，防路径逃逸。"""
    old_path = rec.get("archive_path")
    if not old_path:
        return
    old = (paths.root / old_path).resolve()
    if target_dir is not None and old == target_dir.resolve():
        return
    if old.parent.parent != paths.archive.resolve():
        return
    if old.exists():
        shutil.rmtree(old)


def _copy_unit(paths, dirs: dict[str, str], rec: dict, members: list[dict]) -> Path:
    target_dir = dest_dir(paths, dirs, rec)
    target_dir.mkdir(parents=True, exist_ok=True)
    if rec["real_format"] in ARCHIVE_FORMATS:
        for member in members:  # 压缩包：按原目录结构复制解包出的成员
            source = catalog.source_path(member, paths)
            if source is None:
                raise FileNotFoundError(f"找不到解包成员：{member['names'][0]['name']}")
            target = target_dir.joinpath(*member["member_path"].split("/"))
            if target_dir.resolve() not in target.resolve().parents:
                raise ValueError(f"成员路径越界：{member['member_path']}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    else:
        source = catalog.source_path(rec, paths)
        if source is None:
            raise FileNotFoundError("找不到源文件")
        shutil.copy2(source, target_dir / rec["names"][0]["name"])
    _remove_old(paths, rec, target_dir)  # 复制全部成功后才清旧位置，避免故障时两头落空
    return target_dir


def run_copy(paths) -> Counter:
    cat = catalog.load(paths.catalog_yaml)
    dirs = category_dirs(load_config())
    stats = Counter()
    members_of: dict[str, list[dict]] = {}
    for rec in cat["files"]:
        if rec["container"]:
            members_of.setdefault(rec["container"], []).append(rec)
    for rec in cat["files"]:
        if rec["container"] or rec["near_dup_of"]:
            continue  # 成员随压缩包归档；已确认的重复件只登记
        if rec["tier"] == "T4":
            _remove_old(paths, rec, None)  # 改判无关：移除此前归档的副本
            rec.pop("archive_path", None)
            stats["无关只登记"] += 1
            continue
        if not rec["category"] or rec["category"] == UNDETERMINED:
            stats["未定不复制"] += 1
            continue
        if catalog.cache_get(rec, "copy").get("status") == "done" and rec.get("archive_path"):
            stats["命中缓存"] += 1
            continue
        try:
            target = _copy_unit(paths, dirs, rec, members_of.get(rec["file_id"], []))
        except Exception as exc:
            catalog.cache_set(rec, "copy", "failed", error=str(exc))
            rec["error"] = f"归档失败：{exc}"
            stats["失败"] += 1
            continue
        catalog.cache_set(rec, "copy", "done")
        rec["archive_path"] = target.relative_to(paths.root).as_posix()
        rec.pop("error", None)  # 重试成功后清除旧错误
        stats["已归档"] += 1
    catalog.save(cat, paths)
    return stats


def run(args) -> int:
    paths = paths_of(args)
    stats = run_copy(paths)
    print(f"归档：已归档 {stats['已归档']} 项，命中缓存 {stats['命中缓存']}，未定不复制 {stats['未定不复制']}，"
          f"无关只登记 {stats['无关只登记']}，失败 {stats['失败']}")
    for rec in [r for r in catalog.load(paths.catalog_yaml)["files"] if r["cache"].get("copy", {}).get("status") == "failed"]:
        print(f"  ！{rec['names'][0]['name']}：{rec['cache']['copy'].get('error')}")
    return 0


def _add_copy(parser) -> None:
    """按内容类别归档复制；未定与 T4 只登记。"""
    parser.set_defaults(func=run)


cli.register("copy", _add_copy)
