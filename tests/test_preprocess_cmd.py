"""命令 preprocess：图片与扫描 PDF 预处理，全零 token。"""
import yaml
from PIL import Image

from helpers import text_page


def _pdf(path, page_texts):
    """造 PDF：有文字的页写文字层，空串页留白。
    文字层用内置中文字体 china-s——默认 helv 不含汉字，提取出来全是「·」，不会被当成可靠文字层；
    400 宽的页 8 号字一行放得下 40 个汉字，超出换行，保证 extract_pdf 能取够 50 个汉字（可靠文字层下限）。"""
    import pymupdf

    with pymupdf.open() as doc:
        for text in page_texts:
            page = doc.new_page(width=400, height=300)
            for start in range(0, len(text), 40):
                page.insert_text((40, 80 + (start // 40) * 12), text[start:start + 40], fontname="china-s", fontsize=8)
        doc.save(path)  # brief 原文在 with 外：文档已关闭，save 必抛 document closed
    return path


def test_图片预处理_产物报告与缓存(cli, tmp_path):
    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=44).save(src / "手写谱页.jpg")
    r1 = cli("--root", str(root), "scan", "--src", str(src))
    assert r1.returncode == 0, r1.stderr
    r2 = cli("--root", str(root), "preprocess")
    assert r2.returncode == 0, r2.stderr
    assert "空白" in r2.stdout  # 汇总带空白统计
    report = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    entries = report["entries"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["status"] == "done" and entry["mode"] in ("read", "tiles")
    assert entry["est_tokens"] > 0 and entry["char_height_px"]
    base = root / entry["base"]
    thumb = root / entry["thumb"]
    assert base.exists() and thumb.exists()
    with Image.open(base) as image:
        assert max(image.size) <= 2600
    cat = yaml.safe_load((root / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    assert cat["files"][0]["cache"]["preprocess"]["status"] == "done"


def test_PDF_预处理_逐页条目(cli, tmp_path):
    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    _pdf(src / "扫描谱.pdf", ["唐氏族谱序" * 12, ""])  # 第 1 页有文字层、第 2 页没有
    cli("--root", str(root), "scan", "--src", str(src))
    r = cli("--root", str(root), "preprocess")
    assert r.returncode == 0, r.stderr
    report = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    ids = [e["id"] for e in report["entries"]]
    assert any(i.endswith("-p2") for i in ids)  # 只有无文字层的页有条目
    assert not any(i.endswith("-p1") for i in ids)


def test_重跑命中缓存_报告不丢条目(cli, tmp_path):
    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=44).save(src / "谱页.jpg")
    cli("--root", str(root), "scan", "--src", str(src))
    cli("--root", str(root), "preprocess")
    before = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    r = cli("--root", str(root), "preprocess")
    assert r.returncode == 0, r.stderr
    assert "命中缓存 1" in r.stdout
    after = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    assert after["entries"] == before["entries"]


def test_缓存命中时条目元数据随清单刷新(cli, tmp_path):
    """补判（review apply 改类别/层级）后重跑：命中缓存不重做像素，但报告条目的 tier/category 刷新为清单现值。"""
    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=44).save(src / "谱页.jpg")
    cli("--root", str(root), "scan", "--src", str(src))
    cli("--root", str(root), "preprocess")
    before = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    assert before["entries"][0]["category"] == "未定" and before["entries"][0]["tier"] is None  # 前置：首扫为未定
    # 模拟补判：直接改清单类别与层级并保存（绕过 review apply）
    cat_path = root / "archive" / "catalog.yaml"
    cat = yaml.safe_load(cat_path.read_text(encoding="utf-8"))
    cat["files"][0]["category"] = "zupu"
    cat["files"][0]["tier"] = "T1"
    cat_path.write_text(yaml.safe_dump(cat, allow_unicode=True, sort_keys=False), encoding="utf-8")
    r = cli("--root", str(root), "preprocess")
    assert r.returncode == 0, r.stderr
    assert "命中缓存 1" in r.stdout  # 走缓存分支，像素产物未重做
    report = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    entry = report["entries"][0]
    assert entry["category"] == "zupu" and entry["tier"] == "T1"  # 元数据已刷新
    assert entry["base"] is not None and entry["base"] == before["entries"][0]["base"]


def test_判无关的记录退出未定拼贴(cli, tmp_path):
    """补判无关（T4）的记录不在 targets 里，报告条目元数据仍要随清单刷新，且不再进未定拼贴。"""
    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=44).save(src / "谱页.jpg")
    cli("--root", str(root), "scan", "--src", str(src))
    r1 = cli("--root", str(root), "preprocess")
    assert r1.returncode == 0, r1.stderr
    assert list((root / "work" / "review" / "sheets").glob("undetermined-*.jpg"))  # 前置：首扫进了未定拼贴
    cat_path = root / "archive" / "catalog.yaml"
    cat = yaml.safe_load(cat_path.read_text(encoding="utf-8"))
    cat["files"][0]["category"] = "wuguan"
    cat["files"][0]["tier"] = "T4"
    cat_path.write_text(yaml.safe_dump(cat, allow_unicode=True), encoding="utf-8")
    r2 = cli("--root", str(root), "preprocess")
    assert r2.returncode == 0, r2.stderr
    report = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    assert report["entries"][0]["category"] == "wuguan" and report["entries"][0]["tier"] == "T4"
    assert not list((root / "work" / "review" / "sheets").glob("undetermined-*.jpg"))  # 退出拼贴


def test_单页渲染失败不丢其它页(cli, tmp_path, monkeypatch):
    """损坏页只影响该页条目，其余页照常完成。render_page 在逐页 try 之内，单页异常不丢整份 PDF 的页条目。"""
    from tangroot import preprocess as pp
    from tangroot.catalog import load
    from tangroot.config import Paths

    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    _pdf(src / "s.pdf", ["唐氏族谱序" * 12, "", ""])  # 第 2、3 页无文字层 → select_pages 选 [2, 3]
    cli("--root", str(root), "scan", "--src", str(src))
    paths = Paths(root)
    cat = load(paths.catalog_yaml)
    rec = next(r for r in cat["files"] if r["names"][0]["name"] == "s.pdf")
    real = pp.render_page

    def flaky(path, number, long_side=2200):
        if number == 2:
            raise RuntimeError("渲染器罢工")
        return real(path, number, long_side=long_side)

    monkeypatch.setattr(pp, "render_page", flaky)  # cli 是子进程不可 patch；process_record 是本进程函数，直接调
    entries = pp.process_record(rec, paths, pp.load_config())
    assert [e["id"].rsplit("-", 1)[1] for e in entries] == ["p2", "p3"]  # 两页条目都在
    p2, p3 = entries
    assert p2["status"] == "failed" and "RuntimeError" in p2["error"]
    # 空白页照常走完像素流程，被 is_blank 判为 blank（不是 done）——「照常完成」指没被 p2 的异常带倒
    assert p3["status"] in ("done", "blank") and p3["error"] is None
