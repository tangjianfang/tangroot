"""清单兼缓存台账：以 MD5 为键，文件名与 MD5 一一对应。"""
from pathlib import Path

import pytest

from tangroot import catalog
from tangroot.config import Paths

MD5_A = "0123456789abcdef0123456789abcdef"
MD5_B = "fedcba9876543210fedcba9876543210"


def _upsert(cat, md5, name, **extra):
    return catalog.upsert(cat, md5=md5, path=Path("X") / name, size=extra.pop("size", 10),
                          mtime="2026-12-30T00:00:00", real_format="pdf", media_type="pdf", **extra)


def test_同内容不同文件名归入同一条记录():
    cat = catalog.new_catalog()
    first = _upsert(cat, MD5_A, "零陵县志.pdf")
    second = _upsert(cat, MD5_A, "零陵县志 (1).pdf")
    assert first is second
    assert first["file_id"] == "f-01234567"
    assert [n["name"] for n in first["names"]] == ["零陵县志.pdf", "零陵县志 (1).pdf"]
    assert catalog.records_by_name(cat, "零陵县志 (1).pdf") == [first]


def test_同名不同内容记为两条并互相链接():
    cat = catalog.new_catalog()
    old = _upsert(cat, MD5_A, "字辈对照.xls")
    new = _upsert(cat, MD5_B, "字辈对照.xls")
    assert old is not new
    assert old["same_name_as"] == [new["file_id"]]
    assert new["same_name_as"] == [old["file_id"]]


def test_缓存命中与重置():
    cat = catalog.new_catalog()
    rec = _upsert(cat, MD5_A, "a.pdf")
    assert catalog.cache_get(rec, "text") == {}
    catalog.cache_set(rec, "text", "done", output="x.md")
    catalog.cache_set(rec, "copy", "done")
    assert catalog.cache_get(rec, "text")["status"] == "done"
    assert catalog.cache_reset(rec, "文本抽取") == ["text"]
    assert set(rec["cache"]) == {"copy"}
    assert catalog.cache_reset(rec) == ["copy"]
    assert rec["cache"] == {}


def test_阶段键与中文标签互换():
    assert catalog.label("text") == "文本抽取"
    assert catalog.stage_from_label("文本抽取") == "text"
    assert catalog.stage_from_label("copy") == "copy"
    with pytest.raises(ValueError):
        catalog.stage_from_label("不存在的阶段")


def test_保存后可重新加载且_csv_每个文件名一行(tmp_path):
    paths = Paths(tmp_path)
    cat = catalog.new_catalog()
    rec = _upsert(cat, MD5_A, "a.pdf")
    _upsert(cat, MD5_A, "a (1).pdf")
    catalog.cache_set(rec, "text", "failed", error="坏文件")
    catalog.save(cat, paths)
    loaded = catalog.load(paths.catalog_yaml)
    assert catalog.record(loaded, "f-01234567") is loaded["files"][0]
    lines = paths.catalog_csv.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split(",")[0] == "文件名"
    assert len(lines) == 3
    assert "失败" in lines[1] and "失败" in lines[2]


def test_记录能定位到现存文件(tmp_path):
    paths = Paths(tmp_path)
    cat = catalog.new_catalog()
    target = tmp_path / "work" / "unpacked" / "f-aaaaaaaa" / "sub" / "p.jpg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x")
    rec = catalog.upsert(cat, md5="a" * 32, path=target, size=1, mtime="t", real_format="jpeg",
                         media_type="image", container="f-aaaaaaaa", member_path="sub/p.jpg")
    rec["names"][0]["path"] = str(tmp_path / "missing.jpg")  # 原始路径已失效
    assert catalog.source_path(rec, paths) == target
