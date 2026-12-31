"""命令 cache：按「文件名 ↔ MD5」核对、查询、重置。"""
from pathlib import Path

import yaml

from helpers import make_image, make_pdf


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")
    make_image(src / "三胜字辈表.jpg")
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    return project, src


def _record(project: Path, name: str) -> dict:
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    return next(r for r in cat["files"] if r["names"][0]["name"] == name)


def test_verify_区分四种情况(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    (src / "零陵县志 (1).pdf").write_bytes((src / "零陵县志.pdf").read_bytes())  # 新别名
    (src / "三胜字辈表.jpg").write_bytes(b"changed content")  # 同名、内容已变
    (src / "新资料.txt").write_text("唐氏", encoding="utf-8")  # 新文件
    result = cli("--root", project, "cache", "verify", "--dir", src)
    assert result.returncode == 0, result.stderr
    assert "已处理：1    新别名：1    内容已变：1    新文件：1" in result.stdout
    assert "[内容已变] 三胜字辈表.jpg" in result.stdout


def test_verify_update_把新别名写回清单(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    (src / "零陵县志 (1).pdf").write_bytes((src / "零陵县志.pdf").read_bytes())
    result = cli("--root", project, "cache", "verify", "--dir", src, "--update")
    assert result.returncode == 0, result.stderr
    assert [n["name"] for n in _record(project, "零陵县志.pdf")["names"]] == ["零陵县志.pdf", "零陵县志 (1).pdf"]


def test_lookup_显示文件名_MD5_与各阶段状态(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "cache", "lookup", "零陵县志")
    assert result.returncode == 0, result.stderr
    assert "零陵县志.pdf" in result.stdout and "盘点：完成" in result.stdout


def test_reset_只清指定阶段(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "cache", "reset", "零陵县志.pdf", "--stage", "盘点")
    assert result.returncode == 0, result.stderr
    assert "已清除" in result.stdout
    assert "scan" not in _record(project, "零陵县志.pdf")["cache"]
    assert "scan" in _record(project, "三胜字辈表.jpg")["cache"]  # 其他记录不受影响


def test_lookup_短前缀多义时拒绝_完整前缀可用(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    catalog_path = project / "archive" / "catalog.yaml"
    cat = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    assert len(cat["files"]) >= 2
    cat["files"][0]["md5"] = "aaaaaaaa" + cat["files"][0]["md5"][8:]  # 人工制造两条共享前缀
    cat["files"][1]["md5"] = "aaaaaaab" + cat["files"][1]["md5"][8:]
    catalog_path.write_text(yaml.safe_dump(cat, allow_unicode=True, sort_keys=False), encoding="utf-8")
    ambiguous = cli("--root", project, "cache", "lookup", "aaaaaa")
    assert ambiguous.returncode == 2
    assert "匹配到 2 条" in ambiguous.stdout
    assert cli("--root", project, "cache", "lookup", "aaaaaaaa").returncode == 0


def test_reset_支持英文键_可清空_非法阶段退出码2(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    assert cli("--root", project, "cache", "reset", "零陵县志.pdf", "--stage", "scan").returncode == 0
    assert cli("--root", project, "cache", "reset", "零陵县志.pdf").returncode == 0  # 清空剩余阶段
    again = cli("--root", project, "cache", "reset", "零陵县志.pdf")
    assert again.returncode == 0 and "没有可清除的缓存" in again.stdout
    bad = cli("--root", project, "cache", "reset", "零陵县志.pdf", "--stage", "不存在的阶段")
    assert bad.returncode == 2


def test_lookup_输出含完整_md5(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    md5 = _record(project, "零陵县志.pdf")["md5"]  # 清单按文件名排序，files[0] 是“三胜字辈表.jpg”，须按名取
    result = cli("--root", project, "cache", "lookup", "零陵县志")
    assert result.returncode == 0, result.stderr
    assert md5 in result.stdout


def test_verify_update_方括号文件名也能写回别名(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    (src / "[清]零陵县志.pdf").write_bytes((src / "零陵县志.pdf").read_bytes())
    result = cli("--root", project, "cache", "verify", "--dir", src, "--update")
    assert result.returncode == 0, result.stderr
    assert "已把 1 个新别名写回清单" in result.stdout
    assert "[清]零陵县志.pdf" in [n["name"] for n in _record(project, "零陵县志.pdf")["names"]]
