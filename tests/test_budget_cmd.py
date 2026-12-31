"""命令 budget：识读预算表。"""
import argparse

from tangroot import budget as bb
from tangroot import preprocess as pp
from tangroot.budget import estimate
from tangroot.config import Paths


def _entry(status="done", mode="read", est=1000, tier="T1", category="zupu"):
    return {"id": "x", "file_id": "f-x", "page": None, "name": "x.jpg", "tier": tier,
            "category": category, "status": status, "mode": mode, "tiles": 0,
            "est_tokens": est, "thumb": "work/prepared/f-x/thumb.jpg"}


def test_估算_分项与合计():
    entries = [_entry(est=999), _entry(est=900, mode="tiles", tier="T2", category="shiwu"),
               _entry(status="blank"), _entry(est=100, tier="T1", category="zibei")]
    result = estimate(entries, _cfg())
    assert result["read"] == 999 + 100
    assert result["tiles"] == 900
    assert result["proofread"] == 1999  # round(1999 × 1.0)
    assert result["extraction"] == 600  # round(1999 × 0.3 = 599.7)：四舍五入，而非 int 截断的 599
    assert result["pages"] == 3  # 空白页不计
    assert result["coarse"] == 1440
    assert result["total"] == result["coarse"] + result["read"] + result["tiles"] + result["proofread"] + result["extraction"]
    assert result["total"] == 6038


def _cfg():
    return {
        "preprocess": {"thumb_long_edge": 420, "read_long_edge": 1568},
        "budget": {"token_per_px": 750, "proofread_factor": 1.0, "extraction_factor": 0.3},
    }


def test_估算_粗筛按十二格一贴():
    entries = [_entry(est=100) for _ in range(25)]
    result = estimate(entries, _cfg())
    assert result["coarse"] == 3 * 1440  # 25 页 → 3 张满贴拼贴


def _run(root, entries, capsys, monkeypatch, **filters) -> str:
    """写报告后在本进程直接跑 run()，返回 stdout。cfg 来自真实 project.yaml（因子 1.0 / 0.3）。"""
    pp.save_report(Paths(root), {"entries": entries})
    args = argparse.Namespace(**{"root": str(root), "tier": None, "category": None, "max_tokens": None, **filters})
    monkeypatch.setattr(bb, "paths_of", lambda a: Paths(root))
    assert bb.run(args) == 0
    return capsys.readouterr().out


def test_命令输出_分组粗筛按贴计(tmp_path, capsys, monkeypatch):
    """同组 25 页：粗筛列 = 3×1440 而非逐条目的 25×1440；--max-tokens 警告合计与「全部」行同源。"""
    root = tmp_path / "proj"
    entries = [{**_entry(est=100), "id": f"x{i}"} for i in range(25)]
    entries.append(_entry(est=100, tier="T2", category="shiwu"))
    out = _run(root, entries, capsys, monkeypatch, max_tokens=11000)
    assert "层级 | 类别 | 页数 | 粗筛 | 识读 | 切块 | 校对 | 结构化 | 合计" in out
    assert "T1 | 谱牒原件 | 25 | 4320 | 2500 | 0 | 2500 | 750 | 10070" in out  # 3 贴 × 1440
    assert "T2 | 宗族事务 | 1 | 1440 | 100 | 0 | 100 | 30 | 1670" in out
    assert "全部 | | 26 | 5760 | 2600 | 0 | 2600 | 780 | 11740" in out
    assert "36000" not in out  # 逐条目口径（25×1440）不得出现
    assert "合计估算 11740 超过软上限 11000" in out  # 与「全部」行同源，而非整集 estimate 的 10300


def test_命令输出_tier过滤(tmp_path, capsys, monkeypatch):
    root = tmp_path / "proj"
    entries = [_entry(est=100), _entry(est=200, tier="T2", category="shiwu")]
    out = _run(root, entries, capsys, monkeypatch, tier="T1")
    assert "T1 | 谱牒原件 | 1 | 1440 | 100 | 0 | 100 | 30 | 1670" in out
    assert "全部 | | 1 | 1440 | 100 | 0 | 100 | 30 | 1670" in out
    assert "shiwu" not in out and "宗族事务" not in out and "T2" not in out


def test_命令输出_空报告全零(tmp_path, capsys, monkeypatch):
    root = tmp_path / "proj"
    out = _run(root, [], capsys, monkeypatch)
    assert "全部 | | 0 | 0 | 0 | 0 | 0 | 0 | 0" in out  # 全 0 表格不崩溃
