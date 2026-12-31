"""命令 recognize：批次规划、识读档生成、粗筛落账与状态。"""
import json

import yaml
from PIL import Image

from tangroot.catalog import load as load_cat
from tangroot.config import Paths
from tangroot import preprocess as pp
from tangroot import recognize

from helpers import text_page


def _rec(file_id: str, name: str, tier: str, category: str) -> dict:
    """一条清单记录；字段给全到能过 catalog.save 的 CSV 导出（to_csv 直接下标取 size/real_format 等）。"""
    return {"file_id": file_id, "md5": file_id[2] * 32, "size": 1, "mtime": "t",
            "names": [{"name": name, "path": "", "size": 1, "mtime": "t"}],
            "container": None, "real_format": "jpg", "media_type": "image",
            "category": category, "region": "未定", "branch": "未定", "tier": tier,
            "cache": {}, "first_seen": "t"}


def _seed(tmp_path):
    """造最小工程：报告含 2 条 T1 done、1 条 T4 done、1 条 T1 failed。"""
    from tangroot import preprocess as pp
    from tangroot.catalog import save

    root = tmp_path / "proj"
    (root / "work").mkdir(parents=True)
    paths = Paths(root)
    cat = {"version": 1, "source_dir": None, "updated_at": "t", "files": [
        _rec("f-aaaaaaaa", "谱页.jpg", "T1", "zupu"),
        _rec("f-bbbbbbbb", "另页.jpg", "T1", "zupu"),
        _rec("f-cccccccc", "无关.jpg", "T4", "wuguan"),
    ]}
    save(cat, paths)
    pp.save_report(paths, {"entries": [
        {"id": "f-aaaaaaaa", "file_id": "f-aaaaaaaa", "page": None, "name": "谱页.jpg", "tier": "T1",
         "category": "zupu", "status": "done", "mode": "read", "tiles": 0, "est_tokens": 1000,
         "thumb": "work/prepared/f-aaaaaaaa/thumb.jpg", "base": "work/prepared/f-aaaaaaaa/base.jpg"},
        {"id": "f-bbbbbbbb", "file_id": "f-bbbbbbbb", "page": None, "name": "另页.jpg", "tier": "T1",
         "category": "zupu", "status": "done", "mode": "read", "tiles": 0, "est_tokens": 1000,
         "thumb": "work/prepared/f-bbbbbbbb/thumb.jpg", "base": "work/prepared/f-bbbbbbbb/base.jpg"},
        {"id": "f-cccccccc", "file_id": "f-cccccccc", "page": None, "name": "无关.jpg", "tier": "T4",
         "category": "wuguan", "status": "done", "mode": "read", "tiles": 0, "est_tokens": 1000,
         "thumb": "work/prepared/f-cccccccc/thumb.jpg", "base": "work/prepared/f-cccccccc/base.jpg"},
        {"id": "f-dddddddd", "file_id": "f-dddddddd", "page": None, "name": "败页.jpg", "tier": "T1",
         "category": "zupu", "status": "failed", "mode": "read", "tiles": 0, "est_tokens": 1000,
         "thumb": "work/prepared/f-dddddddd/thumb.jpg", "base": "work/prepared/f-dddddddd/base.jpg"},
    ]})
    return paths


def test_批次规划_T4与无条目不进批(tmp_path):
    from tangroot.preprocess import load_report
    cfg = {"recognize": {"scope": "core", "sheet_cells": 12}}
    paths = _seed(tmp_path)
    cat = load_cat(paths.catalog_yaml)
    report = load_report(paths)
    batches = recognize.build_batches(cat, report, cfg, "core")
    assert len(batches["batches"]) == 1
    pages = batches["batches"][0]["pages"]
    assert [p["id"] for p in pages] == ["f-aaaaaaaa", "f-bbbbbbbb"]  # T4 与 failed 均不进
    assert batches["scope"] == "core"
    assert batches["batches"][0]["id"] == "coarse-01"
    assert set(pages[0]) == {"id", "file_id", "page", "thumb", "name"}
    assert batches["batches"][0]["kind"] == "coarse"


def test_批次规划_超页数切批(tmp_path):
    from tangroot.preprocess import load_report
    paths = _seed(tmp_path)
    cat = load_cat(paths.catalog_yaml)
    cfg = {"recognize": {"scope": "core", "sheet_cells": 1}}
    report = load_report(paths)
    batches = recognize.build_batches(cat, report, cfg, "core")
    assert len(batches["batches"]) == 2  # 每批 1 页 → 2 批
    assert [b["id"] for b in batches["batches"]] == ["coarse-01", "coarse-02"]


def test_plan子命令_落盘批次清单(cli, tmp_path):
    paths = _seed(tmp_path)
    r = cli("--root", str(paths.root), "recognize", "plan")  # --root 是全局参数，须在命令之前
    assert r.returncode == 0, r.stderr
    out = paths.work / "recognize" / "batches.yaml"
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    assert len(data["batches"]) >= 1


def test_status子命令_汇报进度(cli, tmp_path):
    paths = _seed(tmp_path)
    cli("--root", str(paths.root), "recognize", "plan")
    # 条目级进度：给两个条目标 transcribe/verdict，确认从报告统计而非缓存
    from tangroot import preprocess as pp
    report = pp.load_report(paths)
    report["entries"][0]["relevant"] = True
    report["entries"][0]["transcribe"] = "done"
    report["entries"][0]["verdict"] = "pending_review"
    report["entries"][1]["relevant"] = True
    pp.save_report(paths, report)
    r = cli("--root", str(paths.root), "recognize", "status")
    assert r.returncode == 0, r.stderr
    assert "粗筛 2" in r.stdout and "转写 1" in r.stdout and "待复核 1" in r.stdout


def test_生成识读档_read(tmp_path):
    paths = _seed(tmp_path)
    base = paths.root / "work" / "prepared" / "f-aaaaaaaa" / "base.jpg"
    base.parent.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=40).save(base)
    entry = {"id": "f-aaaaaaaa", "file_id": "f-aaaaaaaa", "page": None}
    products = recognize.prepare_image(paths, entry, mode="read")
    assert len(products) == 1 and products[0].exists()
    assert products[0] == base.parent / "read.jpg"
    with Image.open(products[0]) as image:
        assert max(image.size) <= 1568  # 2000 的页缩到长边 1568


def test_生成切块_二维网格(tmp_path):
    paths = _seed(tmp_path)
    base = paths.root / "work" / "prepared" / "f-aaaaaaaa" / "base.jpg"
    base.parent.mkdir(parents=True)
    text_page(rows=14, cols=6, page=2600, char=40).save(base)
    entry = {"id": "f-aaaaaaaa", "file_id": "f-aaaaaaaa", "page": None}
    products = recognize.prepare_image(paths, entry, mode="tiles", tile_long=900)
    # 2600×2600、块长边 900、重叠 8% → 步长 900×0.92=828 → ceil(2600/828)=4 行 × 4 列 = 16 块
    assert len(products) == 16
    assert all(p.exists() for p in products)
    assert products[0].name == "tile-1-1.jpg" and products[-1].name == "tile-4-4.jpg"
    with Image.open(products[0]) as image:
        assert image.size == (900, 900)
    # 幂等：已存在的切块不重写
    before = [p.stat().st_mtime_ns for p in products]
    assert recognize.prepare_image(paths, entry, mode="tiles", tile_long=900) == products
    assert [p.stat().st_mtime_ns for p in products] == before


def _page_entry(file_id: str, page: int, name: str) -> dict:
    """多页 PDF 的页条目：id 形如 <file_id>-pN，与顶层条目同 file_id。"""
    return {"id": f"{file_id}-p{page}", "file_id": file_id, "page": page, "name": name, "tier": "T1",
            "category": "zupu", "status": "done", "mode": "read", "tiles": 0, "est_tokens": 1000,
            "thumb": None, "base": f"work/prepared/{file_id}/p-{page}/base.jpg"}


def test_ingest_粗筛json落账(cli, tmp_path):
    paths = _seed(tmp_path)
    # 两条记录各加一页 PDF 页条目：f-bbbbbbbb 两页都粗筛且读法不同（顶层 read、页 tiles）；
    # f-aaaaaaaa 只粗筛顶层页，页条目留批外 → 记录级摘要不该记 done
    report = pp.load_report(paths)
    report["entries"] += [_page_entry("f-aaaaaaaa", 1, "谱页.pdf"), _page_entry("f-bbbbbbbb", 1, "另页.pdf")]
    pp.save_report(paths, report)
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    data = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))
    batch = data["batches"][0]
    # 页对象按 coarse-prompt.md 的输出契约；f-aaaaaaaa-p1 留批外（不写进 JSON）
    payload = {"batch": batch["id"], "pages": [
        {"id": p["id"], "file_id": p["file_id"], "page": p["page"], "relevant": True, "type": "手写谱页",
         "orientation_ok": True, "handwritten": True, "mode": "tiles" if p["id"].endswith("-p1") else "read",
         "dup_of": None, "summary": "谱页"}
        for p in batch["pages"] if p["id"] != "f-aaaaaaaa-p1"]}
    (batch_dir / f"{batch['id']}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    r = cli("--root", str(paths.root), "recognize", "ingest")
    assert r.returncode == 0, r.stderr
    # 页级判定落预处理报告条目（id 唯一）：同记录的顶层条目与页条目各存各的读法，不互相覆盖
    report = pp.load_report(paths)
    by_id = {e["id"]: e for e in report["entries"]}
    top = by_id["f-aaaaaaaa"]
    assert top["read_mode"] == "read" and top["relevant"] is True
    assert top["handwritten"] is True and top["page_type"] == "手写谱页" and top["summary"] == "谱页"
    assert by_id["f-bbbbbbbb"]["read_mode"] == "read"
    assert by_id["f-bbbbbbbb-p1"]["read_mode"] == "tiles"
    # 记录缓存只留进度摘要：全部条目都粗筛过才 coarse done，不再存页级字段
    cat = load_cat(paths.catalog_yaml)
    rec = next(x for x in cat["files"] if x["file_id"] == "f-bbbbbbbb")
    assert rec["cache"]["recognize"]["coarse"] == "done"
    assert not {"read_mode", "relevant", "handwritten", "page_type", "summary"} & set(rec["cache"]["recognize"])
    partial = next(x for x in cat["files"] if x["file_id"] == "f-aaaaaaaa")
    assert "recognize" not in partial["cache"]  # 2 条目只判了 1 条
    # 批外记录（T4、failed）不被落账
    other = next(x for x in cat["files"] if x["file_id"] == "f-cccccccc")
    assert "recognize" not in other["cache"]
    # 幂等重跑：记录已带 recognize 缓存（含 status/at）时回写不得撞 cache_set 的多值参数，结果不变
    r = cli("--root", str(paths.root), "recognize", "ingest")
    assert r.returncode == 0, r.stderr
    rec = next(x for x in load_cat(paths.catalog_yaml)["files"] if x["file_id"] == "f-bbbbbbbb")
    assert rec["cache"]["recognize"]["coarse"] == "done" and rec["cache"]["recognize"]["status"] == "in_progress"


def test_prepare_images命令_按条目生成_含PDF页(cli, tmp_path):
    paths = _seed(tmp_path)
    # 给 f-aaaaaaaa 造顶层基准图，再伪造一个 PDF 页条目（基准图在 p-<N>/ 子目录，与 preprocess 目录约定一致）
    base_dir = paths.root / "work" / "prepared" / "f-aaaaaaaa"
    p2_dir = base_dir / "p-2"
    p2_dir.mkdir(parents=True)
    page = Image.new("L", (2000, 2000), 235)
    page.save(base_dir / "base.jpg")
    page.save(p2_dir / "base.jpg")
    report = pp.load_report(paths)
    report["entries"].append({"id": "f-aaaaaaaa-p2", "file_id": "f-aaaaaaaa", "page": 2,
                              "name": "谱页.pdf", "tier": "T1", "category": "zupu",
                              "status": "done", "mode": "tiles", "tiles": 4,
                              "est_tokens": 4000, "thumb": None, "base": None,
                              "char_height_px": 30.0, "relevant": True, "read_mode": "tiles",
                              "handwritten": False, "page_type": "印刷谱页"})
    for e in report["entries"]:  # 顶层条目：相关、read；其余条目未粗筛
        if e["id"] == "f-aaaaaaaa":
            e["relevant"], e["read_mode"] = True, "read"
    pp.save_report(paths, report)
    r = cli("--root", str(paths.root), "recognize", "prepare-images")
    assert r.returncode == 0, r.stderr
    assert "生成 5 个文件" in r.stdout  # 顶层 1 档 + 页条目 4 块；未粗筛 / 失败的条目不生成
    assert (base_dir / "read.jpg").exists()  # 顶层条目按 read 出识读档
    assert not (p2_dir / "read.jpg").exists()
    # 页条目按 tiles 切块：印刷目标 24、字高 30 → tile_long = min(1568, round(1568×30/24)=1960) = 1568
    # step = 1568×0.92 = 1442.56 → int 1442 → ceil(2000/1442) = 2 → 2 行 × 2 列 = 4 块
    tiles = sorted(p.name for p in p2_dir.glob("tile-*.jpg"))
    assert tiles == ["tile-1-1.jpg", "tile-1-2.jpg", "tile-2-1.jpg", "tile-2-2.jpg"]


def _write_transcript(paths, file_id, first="唐福叟 志可 复兴", proof=None, conf=0.9):
    """按转写产物契约写顶层记录的三件套到 transcripts/ai/<file_id>/：p.md、p.json、（可选）p.proofread.md。"""
    d = paths.root / "transcripts" / "ai" / file_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "p.md").write_text(f"---\nfile_id: {file_id}\npage: null\n---\n{first}\n", encoding="utf-8")
    payload = {"confidence": conf, "low_confidence_regions": [], "mode": "read", "model": "claude"}
    (d / "p.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    if proof is not None:
        (d / "p.proofread.md").write_text(
            f"---\nfile_id: {file_id}\npage: null\n---\n{proof}\n\n## 与第一版差异\n- 一处\n", encoding="utf-8")


def test_差异率计算():
    a = "唐福叟志可复兴"
    b = "唐福叟志可复兴"
    assert recognize.diff_texts(a, b) == 0.0
    assert recognize.diff_texts(a, "唐福叟志可复兴。") > 0
    assert recognize.diff_texts("唐福叟 志可 复兴", "唐福叟志可复兴") == 0.0  # 忽略空白契约


def test_ingest_transcribe落账(cli, tmp_path):
    paths = _seed(tmp_path)
    _write_transcript(paths, "f-aaaaaaaa")
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    data = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))
    batch = data["batches"][0]
    payload = {"batch": batch["id"], "pages": [
        {"id": p["id"], "file_id": p["file_id"], "page": None, "relevant": True, "type": "手写谱页",
         "orientation_ok": True, "handwritten": True, "mode": "read", "dup_of": None, "summary": "x"}
        for p in batch["pages"]]}
    (batch_dir / f"{batch['id']}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    cli("--root", str(paths.root), "recognize", "ingest")
    r = cli("--root", str(paths.root), "recognize", "ingest-transcribe")
    assert r.returncode == 0, r.stderr
    from tangroot.preprocess import load_report
    e = next(x for x in load_report(paths)["entries"] if x["id"] == "f-aaaaaaaa")
    assert e.get("transcribe") == "done"


def test_compare_差异超阈待复核_以内采纳(cli, tmp_path):
    paths = _seed(tmp_path)
    _write_transcript(paths, "f-aaaaaaaa", first="唐福叟志可复兴", proof="唐福叟志可复兴")
    _write_transcript(paths, "f-bbbbbbbb", first="唐福叟志可复兴", proof="唐福叟志克复兴，其余全不同的话字数会更多一些")
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    data = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))
    batch = data["batches"][0]
    payload = {"batch": batch["id"], "pages": [
        {"id": p["id"], "file_id": p["file_id"], "page": None, "relevant": True, "type": "手写谱页",
         "orientation_ok": True, "handwritten": True, "mode": "read", "dup_of": None, "summary": "x"}
        for p in batch["pages"]]}
    (batch_dir / f"{batch['id']}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    cli("--root", str(paths.root), "recognize", "ingest")
    cli("--root", str(paths.root), "recognize", "ingest-transcribe")
    r = cli("--root", str(paths.root), "recognize", "compare")
    assert r.returncode == 0, r.stderr
    from tangroot.preprocess import load_report
    entries = {x["id"]: x for x in load_report(paths)["entries"]}
    a = entries["f-aaaaaaaa"]
    b = entries["f-bbbbbbbb"]
    assert a["verdict"] == "adopted"
    assert b["verdict"] == "pending_review"


def test_转写落账与比对_PDF页条目按页码选文件(cli, tmp_path):
    """PDF 页条目（page=N）取 p<N>.* 三件套；同目录顶层 p.* 与 p2.* 内容不同，证明各取各的、不串扰。"""
    paths = _seed(tmp_path)
    report = pp.load_report(paths)
    report["entries"].append(_page_entry("f-aaaaaaaa", 2, "谱页.pdf"))
    pp.save_report(paths, report)
    # 顶层 p.*：置信 0.9、校对版差异大 → pending_review；页条目 p2.*：置信 0.7、校对版一致 → adopted
    _write_transcript(paths, "f-aaaaaaaa", first="唐福叟志可复兴", conf=0.9,
                      proof="唐福叟志克复兴，其余全不同的话字数会更多一些")
    d = paths.root / "transcripts" / "ai" / "f-aaaaaaaa"
    (d / "p2.md").write_text("---\nfile_id: f-aaaaaaaa\npage: 2\n---\n唐福叟志可复兴\n", encoding="utf-8")
    (d / "p2.json").write_text(json.dumps({"confidence": 0.7}), encoding="utf-8")
    (d / "p2.proofread.md").write_text(
        "---\nfile_id: f-aaaaaaaa\npage: 2\n---\n唐福叟志可复兴\n\n## 与第一版差异\n- 全文一致\n", encoding="utf-8")
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    data = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))
    batch = data["batches"][0]
    payload = {"batch": batch["id"], "pages": [
        {"id": p["id"], "file_id": p["file_id"], "page": p["page"], "relevant": True, "type": "手写谱页",
         "orientation_ok": True, "handwritten": True, "mode": "read", "dup_of": None, "summary": "x"}
        for p in batch["pages"]]}
    (batch_dir / f"{batch['id']}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    cli("--root", str(paths.root), "recognize", "ingest")
    assert cli("--root", str(paths.root), "recognize", "ingest-transcribe").returncode == 0
    r = cli("--root", str(paths.root), "recognize", "compare")
    assert r.returncode == 0, r.stderr
    entries = {x["id"]: x for x in pp.load_report(paths)["entries"]}
    top, page = entries["f-aaaaaaaa"], entries["f-aaaaaaaa-p2"]
    assert top["transcribe"] == "done" and top["confidence"] == 0.9 and top["verdict"] == "pending_review"
    assert page["transcribe"] == "done" and page["confidence"] == 0.7 and page["verdict"] == "adopted"
    # f-bbbbbbbb 粗筛相关但没有产物：不落账，也不进比对
    assert "transcribe" not in entries["f-bbbbbbbb"] and "verdict" not in entries["f-bbbbbbbb"]


def test_sheets子命令_拼贴并回写sheet字段(cli, tmp_path):
    from PIL import Image

    paths = _seed(tmp_path)
    cli("--root", str(paths.root), "recognize", "plan")
    # 给两个 T1 条目造缩略图
    from tangroot import preprocess as pp
    from tangroot.preprocess import load_report
    report = load_report(paths)
    for e in report["entries"]:
        thumb = paths.root / e["thumb"]
        thumb.parent.mkdir(parents=True, exist_ok=True)
        Image.new("L", (300, 200), 200).save(thumb)
    pp.save_report(paths, report)
    r = cli("--root", str(paths.root), "recognize", "sheets")
    assert r.returncode == 0, r.stderr
    batch_file = paths.root / "work" / "recognize" / "batches.yaml"
    data = yaml.safe_load(batch_file.read_text(encoding="utf-8"))
    assert data["batches"][0]["sheet"].endswith(".jpg")
    assert (paths.root / data["batches"][0]["sheet"]).exists()
