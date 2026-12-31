"""清单兼处理缓存台账。以 MD5 为键，文件名与 MD5 一一对应，各阶段状态记在 cache 下。"""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime
from pathlib import Path

import yaml

from tangroot.hashing import file_id

CATALOG_VERSION = 1
STAGE_LABELS = {"scan": "盘点", "unpack": "解包", "text": "文本抽取", "preprocess": "预处理",
                "recognize": "识读", "copy": "归档"}
CSV_COLUMNS = ["文件名", "MD5", "大小", "真实格式", "内容类别", "地域", "支系", "层级",
               "文本抽取", "归档", "归档路径", "所属压缩包", "首见时间"]
STATUS_LABELS = {"done": "完成", "failed": "失败", "empty": "无文本", "image_only": "仅图片"}


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def label(stage: str) -> str:
    return STAGE_LABELS.get(stage, stage)


def stage_from_label(text: str) -> str:
    for key, value in STAGE_LABELS.items():
        if text in (key, value):
            return key
    raise ValueError(f"未知的阶段：{text}（可选：{'、'.join(STAGE_LABELS.values())}）")


def new_catalog() -> dict:
    return {"version": CATALOG_VERSION, "source_dir": None, "updated_at": now(), "files": []}


def load(path: Path) -> dict:
    if not path.exists():
        return new_catalog()
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle) or new_catalog()


def save(cat: dict, paths) -> None:
    """原子写入 YAML，并同步生成便于人工核对的 CSV。"""
    cat["updated_at"] = now()
    paths.archive.mkdir(parents=True, exist_ok=True)
    _atomic_text(paths.catalog_yaml, yaml.safe_dump(cat, allow_unicode=True, sort_keys=False, width=4096))
    _atomic_text(paths.catalog_csv, to_csv(cat), bom=True)


def _atomic_text(path: Path, text: str, bom: bool = False) -> None:
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temp, path)


def record(cat: dict, key: str) -> dict | None:
    """按完整 MD5、file_id 或 8 位前缀查记录。"""
    key = key.lower().removeprefix("f-")
    return next((r for r in cat["files"] if r["md5"].startswith(key)), None)


def records_by_name(cat: dict, name: str) -> list[dict]:
    return [r for r in cat["files"] if any(n["name"] == name for n in r["names"])]


def upsert(cat: dict, *, md5: str, path: Path, size: int, mtime: str, real_format: str, media_type: str,
           container: str | None = None, member_path: str | None = None, encoding: str | None = None) -> dict:
    """登记一个文件：同 MD5 归入同一条记录，新文件名作为别名追加。返回该记录。"""
    rec = record(cat, md5)
    if rec is None:
        rec = {
            "file_id": file_id(md5), "md5": md5, "size": size, "mtime": mtime, "names": [],
            "container": container, "member_path": member_path, "real_format": real_format,
            "media_type": media_type, "encoding": encoding, "pages": None, "width": None, "height": None,
            "category": None, "region": "未定", "branch": "未定", "tier": None,
            "classify": {"by": None, "rule": None, "confidence": None, "needs_ai": True},
            "suspect_dup_of": None, "near_dup_of": None, "archive_path": None, "error": None,
            "cache": {}, "first_seen": now(),
        }
        cat["files"].append(rec)
    if not any(n["name"] == path.name for n in rec["names"]):
        rec["names"].append({"name": path.name, "path": str(path), "size": size, "mtime": mtime})
    _link_same_name(cat, rec)
    return rec


def _link_same_name(cat: dict, rec: dict) -> None:
    """文件名相同但内容不同（MD5 不同）的记录互相链接，便于核对版本变化。"""
    mine = {n["name"] for n in rec["names"]}
    for other in cat["files"]:
        if other is rec:
            continue
        if mine & {n["name"] for n in other["names"]}:
            _append_unique(rec, "same_name_as", other["file_id"])
            _append_unique(other, "same_name_as", rec["file_id"])


def _append_unique(rec: dict, key: str, value: str) -> None:
    values = rec.setdefault(key, [])
    if value not in values:
        values.append(value)


def source_path(rec: dict, paths) -> Path | None:
    """记录对应的现存文件：先试各文件名的原始路径，再试解包目录与抽取产物目录。"""
    for entry in rec["names"]:
        if Path(entry["path"]).is_file():
            return Path(entry["path"])
    if rec.get("container") and rec.get("member_path"):
        for base in (paths.unpacked, paths.prepared):
            candidate = base / rec["container"] / rec["member_path"]
            if candidate.is_file():
                return candidate
    return None


def cache_get(rec: dict, stage: str) -> dict:
    return rec["cache"].get(stage, {})


def cache_set(rec: dict, stage: str, status: str, **extra) -> None:
    """写入缓存。extra 回灌时 at 丢弃；status 因是具名参数会在调用处 TypeError，调用方需自行剔除（如 recognize._substates）。"""
    extra.pop("status", None)
    extra.pop("at", None)
    rec["cache"][stage] = {"status": status, "at": now(), **extra}


def cache_reset(rec: dict, stage: str | None = None) -> list[str]:
    """清除缓存，使对应阶段重做。stage 为 None 时清全部。返回被清除的阶段键。"""
    stages = list(rec["cache"]) if stage is None else [s for s in (stage_from_label(stage),) if s in rec["cache"]]
    for name in stages:
        rec["cache"].pop(name, None)
    rec["error"] = None
    return stages


def status_label(status: str) -> str:
    """阶段状态的中文标签。"""
    return STATUS_LABELS.get(status, status)


def _status_text(rec: dict, stage: str) -> str:
    entry = rec["cache"].get(stage)
    return status_label(entry["status"]) if entry else "未处理"


def to_csv(cat: dict) -> str:
    """一行一个「文件名 ↔ MD5」，便于用 Excel 核对。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for rec in sorted(cat["files"], key=lambda r: r["names"][0]["name"]):
        for entry in rec["names"]:
            writer.writerow([
                entry["name"], rec["md5"], rec["size"], rec["real_format"], rec["category"] or "未定",
                rec["region"], rec["branch"], rec["tier"] or "", _status_text(rec, "text"),
                _status_text(rec, "copy"), rec.get("archive_path") or "", rec["container"] or "",
                rec["first_seen"],
            ])
    return buffer.getvalue()
