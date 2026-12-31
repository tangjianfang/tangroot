"""命令 scan：盘点、解包、去重标记、规则分类。"""
import zipfile
from pathlib import Path

import yaml
from PIL import Image

from helpers import jpeg_bytes, make_image, make_pdf

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _make_source(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")
    (src / "零陵县志 (1).pdf").write_bytes((src / "零陵县志.pdf").read_bytes())  # 精确重复
    make_image(src / "IMG_0001.jpg", color=(200, 30, 30))
    Image.new("RGB", (320, 240), (200, 30, 30)).save(src / "QQ图片.jpg", quality=60)  # 同图不同压缩：近似重复
    (src / "倡议书.doc").write_bytes(OLE_MAGIC + b"\x00" * 40)  # 伪 OLE 文件
    with zipfile.ZipFile(src / "枫塘谱书.zip", "w") as archive:
        archive.writestr("谱书/p1.jpg", jpeg_bytes((30, 30, 200)))
        archive.writestr("谱书/p2.jpg", jpeg_bytes((30, 200, 30)))
    return src


def _catalog(project: Path) -> dict:
    return yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))


def _by_name(cat: dict) -> dict:
    return {n["name"]: rec for rec in cat["files"] for n in rec["names"]}


def test_scan_登记去重解包并分类(cli, tmp_path):
    src = _make_source(tmp_path)
    project = tmp_path / "proj"
    result = cli("--root", project, "scan", "--src", src)
    assert result.returncode == 0, result.stderr
    assert "7 条记录" in result.stdout

    cat = _catalog(project)
    by_name = _by_name(cat)
    assert by_name["零陵县志.pdf"] is by_name["零陵县志 (1).pdf"]  # 同内容别名
    assert by_name["零陵县志.pdf"]["category"] == "guanfang"
    assert by_name["零陵县志.pdf"]["pages"] == 1
    assert by_name["倡议书.doc"]["category"] == "shiwu"
    assert by_name["倡议书.doc"]["real_format"] == "ole"
    assert by_name["IMG_0001.jpg"]["width"] == 320
    assert by_name["QQ图片.jpg"]["suspect_dup_of"] == by_name["IMG_0001.jpg"]["file_id"]
    assert by_name["QQ图片.jpg"]["near_dup_of"] is None
    assert by_name["枫塘谱书.zip"]["cache"]["unpack"]["status"] == "done"
    assert by_name["p1.jpg"]["container"] == by_name["枫塘谱书.zip"]["file_id"]
    assert (by_name["p1.jpg"]["category"], by_name["p1.jpg"]["region"], by_name["p1.jpg"]["tier"]) == ("zupu", "零陵", "T1")
    assert (project / "work" / "unpacked" / by_name["枫塘谱书.zip"]["file_id"] / "谱书" / "p1.jpg").is_file()


def test_scan_重复运行命中解包缓存(cli, tmp_path):
    src = _make_source(tmp_path)
    project = tmp_path / "proj"
    cli("--root", project, "scan", "--src", src)
    result = cli("--root", project, "scan", "--src", src)
    assert result.returncode == 0, result.stderr
    assert "解包命中缓存：1" in result.stdout
    assert "已解包：" not in result.stdout


def test_scan_源目录不存在时报错(cli, tmp_path):
    result = cli("--root", tmp_path / "proj", "scan", "--src", tmp_path / "nope")
    assert result.returncode == 2
    assert "不存在" in result.stdout


def test_解包失败后重试成功会清除错误(tmp_path, monkeypatch):
    from tangroot import catalog, scan as scan_mod, unpack
    from tangroot.config import Paths

    src = tmp_path / "src"
    src.mkdir()
    with zipfile.ZipFile(src / "谱书.zip", "w") as archive:
        archive.writestr("谱书/p1.jpg", jpeg_bytes((1, 2, 3)))
    paths = Paths(tmp_path / "proj")

    def boom(path, real_format, dest):
        raise RuntimeError("第一次失败")

    monkeypatch.setattr(unpack, "extract", boom)
    scan_mod.run_scan(paths, src)
    rec = next(r for r in catalog.load(paths.catalog_yaml)["files"] if r["real_format"] == "zip")
    assert rec["cache"]["unpack"]["status"] == "failed" and rec["error"]

    monkeypatch.undo()  # 恢复真实的 unpack.extract：模拟下次扫描时故障已消失
    scan_mod.run_scan(paths, src)  # 第二次成功：错误必须被清除
    rec = next(r for r in catalog.load(paths.catalog_yaml)["files"] if r["real_format"] == "zip")
    assert rec["cache"]["unpack"]["status"] == "done" and rec["error"] is None


def test_scan_源目录与文件路径都是绝对路径(cli, tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("唐氏", encoding="utf-8")
    project = tmp_path / "proj"
    result = cli("--root", project, "scan", "--src", "src", cwd=tmp_path)  # 故意用相对路径：必须被解析为绝对路径
    assert result.returncode == 0, result.stderr
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    assert Path(cat["source_dir"]).is_absolute()
    assert Path(cat["source_dir"]) == src.resolve()
    assert all(Path(n["path"]).is_absolute() for r in cat["files"] for n in r["names"])


def test_scan_跳过系统垃圾文件(cli, tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "Thumbs.db").write_bytes(b"x")
    (src / "desktop.ini").write_bytes(b"y")
    make_pdf(src / "零陵县志.pdf")
    project = tmp_path / "proj"
    result = cli("--root", project, "scan", "--src", src)
    assert result.returncode == 0, result.stderr
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    assert {r["names"][0]["name"] for r in cat["files"]} == {"零陵县志.pdf"}


def test_scan_不覆盖_ai_判定(cli, tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    make_image(src / "IMG_7777.jpg", color=(11, 22, 33))  # 规则判不出：待复核
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    catalog_path = project / "archive" / "catalog.yaml"
    cat = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    rec = next(r for r in cat["files"] if r["names"][0]["name"] == "IMG_7777.jpg")
    rec["category"], rec["tier"] = "yingxiang", "T2"
    rec["classify"] = {"by": "ai", "rule": None, "confidence": "high", "needs_ai": False, "note": "村落照片"}
    catalog_path.write_text(yaml.safe_dump(cat, allow_unicode=True, sort_keys=False), encoding="utf-8")
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    cat = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    rec = next(r for r in cat["files"] if r["names"][0]["name"] == "IMG_7777.jpg")
    assert (rec["category"], rec["tier"], rec["classify"]["by"]) == ("yingxiang", "T2", "ai")
    assert rec["classify"]["needs_ai"] is False
