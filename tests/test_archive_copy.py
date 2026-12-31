"""命令 copy：按内容类别归档，源目录不变。"""
import hashlib
import json
import zipfile
from pathlib import Path

import yaml
from PIL import Image

from helpers import jpeg_bytes, make_image, make_pdf


def _file_id(source: Path) -> str:
    return "f-" + hashlib.md5(source.read_bytes()).hexdigest()[:8]


def _record(project: Path, name: str) -> dict:
    """从清单里按首个文件名取记录。"""
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    return next(r for r in cat["files"] if r["names"][0]["name"] == name)


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")  # 官方参考
    make_image(src / "倡议书.jpg", color=(20, 90, 160))  # 宗族事务
    make_image(src / "IMG_0001.jpg", color=(200, 30, 30))  # 未定，复核后定为影像
    Image.new("RGB", (320, 240), (200, 30, 30)).save(src / "QQ图片.jpg", quality=60)  # 复核后确认为重复
    (src / "招生简章.txt").write_text("招生简章", encoding="utf-8")  # T4
    with zipfile.ZipFile(src / "枫塘谱书.zip", "w") as archive:
        archive.writestr("谱书/p1.jpg", jpeg_bytes((30, 30, 200)))
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    decisions = tmp_path / "decisions.json"
    decisions.write_text(json.dumps({"decisions": [
        {"file_id": _file_id(src / "IMG_0001.jpg"), "category": "yingxiang", "tier": "T2"},
        {"file_id": _file_id(src / "QQ图片.jpg"), "category": "yingxiang", "duplicate_of": _file_id(src / "IMG_0001.jpg")},
    ]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    return project, src


def test_copy_按类别归档_未定与无关不复制_源目录不变(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "copy")
    assert result.returncode == 0, result.stderr
    assert "已归档 4 项" in result.stdout and "无关只登记 1" in result.stdout
    archive = project / "archive"
    gazetteer = archive / "05_官方参考" / f"{_file_id(src / '零陵县志.pdf')}_零陵县志"
    assert (gazetteer / "零陵县志.pdf").is_file()
    assert (archive / "08_宗族事务" / f"{_file_id(src / '倡议书.jpg')}_倡议书" / "倡议书.jpg").is_file()
    book = archive / "01_谱牒原件" / f"{_file_id(src / '枫塘谱书.zip')}_枫塘谱书"
    assert (book / "谱书" / "p1.jpg").is_file()
    assert not list(archive.rglob("招生简章*"))  # T4 只登记
    assert not list(archive.rglob("QQ图片*"))  # 重复件只登记
    assert len(list(src.iterdir())) == 6  # 源目录原样
    rec = next(r for r in yaml.safe_load((archive / "catalog.yaml").read_text(encoding="utf-8"))["files"]
               if r["names"][0]["name"] == "零陵县志.pdf")
    assert rec["archive_path"] == f"archive/05_官方参考/{_file_id(src / '零陵县志.pdf')}_零陵县志"

    again = cli("--root", project, "copy")
    assert "已归档 0 项" in again.stdout and "命中缓存 4" in again.stdout


def test_copy_改类别后重新归档到新位置(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "copy")
    gazetteer_id = _file_id(src / "零陵县志.pdf")
    decisions = tmp_path / "move.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": gazetteer_id, "category": "xingshi"}]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    result = cli("--root", project, "copy")
    assert "已归档 1 项" in result.stdout
    assert not (project / "archive" / "05_官方参考" / f"{gazetteer_id}_零陵县志").exists()
    assert (project / "archive" / "06_姓氏典籍" / f"{gazetteer_id}_零陵县志" / "零陵县志.pdf").is_file()


def test_源缺失时旧归档保留(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "copy")
    gazetteer_id = _file_id(src / "零陵县志.pdf")
    (src / "零陵县志.pdf").unlink()  # 源文件丢失
    old_dir = project / "archive" / "05_官方参考" / f"{gazetteer_id}_零陵县志"
    decisions = tmp_path / "move.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": gazetteer_id, "category": "xingshi"}]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    result = cli("--root", project, "copy")
    assert "失败 1" in result.stdout, result.stdout
    assert (old_dir / "零陵县志.pdf").is_file()  # 新位置复制失败：旧归档必须原样保留，不能两头落空
    assert not (project / "archive" / "06_姓氏典籍" / f"{gazetteer_id}_零陵县志" / "零陵县志.pdf").exists()
    rec = _record(project, "零陵县志.pdf")
    assert rec["archive_path"] == f"archive/05_官方参考/{gazetteer_id}_零陵县志"  # 清单仍指向仍存在的旧位置
    assert rec["cache"]["copy"]["status"] == "failed"


def test_成员缺失时压缩包归档失败(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    book_id = _file_id(src / "枫塘谱书.zip")
    (project / "work" / "unpacked" / book_id / "谱书" / "p1.jpg").unlink()  # 解包目录里的成员丢失
    result = cli("--root", project, "copy")
    assert "失败 1" in result.stdout, result.stdout  # 不再静默跳过缺失的成员
    assert "枫塘谱书.zip" in result.stdout and "找不到解包成员" in result.stdout
    assert not (project / "archive" / "01_谱牒原件" / f"{book_id}_枫塘谱书" / "谱书" / "p1.jpg").exists()
    rec = _record(project, "枫塘谱书.zip")
    assert rec["cache"]["copy"]["status"] == "failed" and rec["archive_path"] is None
    again = cli("--root", project, "copy")
    assert "失败 1" in again.stdout and "命中缓存 3" in again.stdout, again.stdout  # 失败不算命中缓存，重跑再试再败


def test_改判无关后旧归档移除(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "copy")
    gazetteer_id = _file_id(src / "零陵县志.pdf")
    old_dir = project / "archive" / "05_官方参考" / f"{gazetteer_id}_零陵县志"
    assert (old_dir / "零陵县志.pdf").is_file()
    decisions = tmp_path / "t4.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": gazetteer_id, "tier": "T4"}]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    result = cli("--root", project, "copy")
    assert "无关只登记 2" in result.stdout and "命中缓存 3" in result.stdout, result.stdout
    assert not old_dir.exists()  # 改判无关：此前归档的副本移除
    assert "archive_path" not in _record(project, "零陵县志.pdf")  # 清单里不再登记归档路径
