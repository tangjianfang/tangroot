"""命令 review：分类复核的准备与应用。"""
import json
from pathlib import Path

import yaml
from PIL import Image

from helpers import make_image, make_pdf


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")  # 规则判为官方参考：不需要复核
    make_image(src / "IMG_0001.jpg", color=(200, 30, 30))  # 未定：需要复核
    Image.new("RGB", (320, 240), (200, 30, 30)).save(src / "QQ图片.jpg", quality=60)  # 未定，且疑似重复
    (src / "高山流水.txt").write_text("湖北监利思明公后裔分布", encoding="utf-8")  # 未定：看文本开头
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    assert cli("--root", project, "extract-text").returncode == 0
    return project, src


def _records(project: Path) -> dict[str, dict]:
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    return {rec["names"][0]["name"]: rec for rec in cat["files"]}


def test_prepare_生成待判清单与拼贴图(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    result = cli("--root", project, "review", "prepare")
    assert result.returncode == 0, result.stderr
    review = project / "work" / "review"
    data = json.loads((review / "to_classify.json").read_text(encoding="utf-8"))
    assert data["count"] == 3
    by_name = {item["name"]: item for item in data["items"]}
    assert "湖北监利思明公后裔分布" in by_name["高山流水.txt"]["hint"]["文本开头"]
    assert "疑似重复" in by_name["QQ图片.jpg"]["hint"]
    assert by_name["IMG_0001.jpg"]["sheet"] == "work/review/sheets/sheet-01.jpg"
    assert "sheet" not in by_name["高山流水.txt"]
    assert (review / "sheets" / "sheet-01.jpg").is_file()
    assert (review / "sheets" / "dups-01.jpg").is_file()


def test_apply_写回判定且后续盘点不覆盖(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "review", "prepare")
    recs = _records(project)
    note, image, dup = recs["高山流水.txt"], recs["IMG_0001.jpg"], recs["QQ图片.jpg"]
    decisions = tmp_path / "decisions.json"
    decisions.write_text(json.dumps({"decisions": [
        {"file_id": note["file_id"], "category": "qita", "region": "其他", "tier": "T3", "note": "湖北监利唐氏"},
        {"file_id": image["file_id"], "category": "yingxiang", "region": "零陵", "tier": "T2", "note": "村落照片"},
        {"file_id": dup["file_id"], "category": "yingxiang", "tier": "T2", "duplicate_of": image["file_id"]},
    ]}, ensure_ascii=False), encoding="utf-8")
    result = cli("--root", project, "review", "apply", decisions)
    assert result.returncode == 0, result.stderr
    assert "已应用 3 条判定" in result.stdout

    cli("--root", project, "scan", "--src", src)  # 重跑盘点，AI 的判定不能被规则覆盖
    recs = _records(project)
    assert (recs["高山流水.txt"]["category"], recs["高山流水.txt"]["classify"]["by"]) == ("qita", "ai")
    assert recs["高山流水.txt"]["classify"]["note"] == "湖北监利唐氏"
    assert recs["QQ图片.jpg"]["near_dup_of"] == recs["IMG_0001.jpg"]["file_id"]
    assert recs["QQ图片.jpg"]["suspect_dup_of"] is None
    assert recs["零陵县志.pdf"]["category"] == "guanfang"


def test_apply_有非法值时整体拒绝(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    catalog_path = project / "archive" / "catalog.yaml"
    before = catalog_path.read_text(encoding="utf-8")
    decisions = tmp_path / "bad.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": "f-00000000", "category": "不存在的类别"}]},
                                    ensure_ascii=False), encoding="utf-8")
    result = cli("--root", project, "review", "apply", decisions)
    assert result.returncode == 2
    assert "找不到该记录" in result.stdout and "不存在的类别" in result.stdout
    assert catalog_path.read_text(encoding="utf-8") == before


def test_apply_判为无关时撤下文本归档(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    note = _records(project)["高山流水.txt"]
    assert list((project / "transcripts" / "text").glob(f"{note['file_id']}_*.md"))  # 先有文本
    decisions = tmp_path / "t4.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": note["file_id"], "category": "wuguan"}]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    assert not list((project / "transcripts" / "text").glob(f"{note['file_id']}_*.md"))
    assert "高山流水.txt" not in (project / "transcripts" / "text" / "_index.csv").read_text(encoding="utf-8-sig")
    assert _records(project)["高山流水.txt"]["tier"] == "T4"


def test_prepare_纯文本待复核也能生成清单(cli, tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "来函.txt").write_text("湖北监利思明公后裔分布", encoding="utf-8")  # 唯一待复核是文本：不会有缩略图写入方
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    assert cli("--root", project, "extract-text").returncode == 0
    result = cli("--root", project, "review", "prepare")
    assert result.returncode == 0, result.stderr
    data = json.loads((project / "work" / "review" / "to_classify.json").read_text(encoding="utf-8"))
    assert data["count"] == 1
    assert "sheets" not in data["items"][0]


def test_apply_驳回疑似重复_重跑盘点不打回(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "review", "prepare")
    recs = _records(project)
    decisions = tmp_path / "reject.json"
    decisions.write_text(json.dumps({"decisions": [
        {"file_id": recs["QQ图片.jpg"]["file_id"], "category": "yingxiang", "tier": "T2", "duplicate_of": False},
    ]}, ensure_ascii=False), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    recs = _records(project)
    dup = recs["QQ图片.jpg"]
    assert dup["suspect_dup_of"] is None
    assert dup["near_dup_of"] is None
    assert dup["classify"]["needs_ai"] is False
    assert dup["classify"]["dup_rejected"] is True
    result = cli("--root", project, "review", "prepare")
    assert "待复核 2 条" in result.stdout  # 驳回后不再回到待复核队列；剩下 2 条是未判的 IMG_0001.jpg 与 高山流水.txt
    data = json.loads((project / "work" / "review" / "to_classify.json").read_text(encoding="utf-8"))
    assert dup["file_id"] not in {item["file_id"] for item in data["items"]}


def test_apply_疑似重复必须裁决(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "review", "prepare")
    recs = _records(project)
    decisions = tmp_path / "incomplete.json"
    decisions.write_text(json.dumps({"decisions": [
        {"file_id": recs["QQ图片.jpg"]["file_id"], "category": "yingxiang", "tier": "T2"},
    ]}, ensure_ascii=False), encoding="utf-8")
    result = cli("--root", project, "review", "apply", decisions)
    assert result.returncode == 2
    assert "疑似重复必须裁决" in result.stdout
    assert _records(project)["QQ图片.jpg"]["category"] != "yingxiang"  # 整批拒绝
