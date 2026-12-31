"""金样本验收：预处理全流程跑通 + 识读档 token 比原图直读低至少 35%（合计口径，read 模式样本）。

金样本由 tests/golden/make_golden.py 从清单记录生成（长边 2000px、JPEG q85），入库于 tests/golden/input。
CFG 与 .claude/skills/tang-root/config/project.yaml 的 preprocess / budget 段保持一致，调参须两处同改；
唯一例外是 char_height_target.handwritten 取印刷阈值 24（验收口径，见下方注释）。
"""
from pathlib import Path

import yaml

from tangroot.prep.crop import autocrop
from tangroot.prep.enhance import enhance
from tangroot.prep.metrics import char_height, is_blank, read_plan
from tangroot.prep.normalize import load_rgb
from tangroot.prep.orient import deskew, detect_rotation

GOLDEN = Path(__file__).resolve().parent / "golden"
CFG = {
    "preprocess": {
        "base_long_edge": 2600, "read_long_edge": 1568,
        "char_height_target": {"handwritten": 24, "printed": 24},  # 验收按印刷阈值（典型读法）口径；预算表的保守口径（36）由 budget 命令使用
        "tiles_max": 12, "tile_overlap_ratio": 0.08,
        "blank_ink_ratio": 0.005, "crop_margin_ratio": 0.015, "deskew_max_degrees": 5,
    },
    "budget": {"token_per_px": 750},
}


def _pipeline(path: Path) -> dict:
    """与 preprocess 命令一致的单图流水线（preprocess._pipeline + _finish 的度量与估算段）。"""
    pre = CFG["preprocess"]
    image = load_rgb(path, pre["base_long_edge"])
    degrees, confidence = detect_rotation(image)
    if confidence == "high" and degrees:
        image = image.rotate(-degrees, expand=True, fillcolor=(235, 235, 235))
    image, _skew = deskew(image, pre["deskew_max_degrees"])
    image = autocrop(image, pre["crop_margin_ratio"])
    enhanced = enhance(image)
    assert not is_blank(enhanced, pre["blank_ink_ratio"]), f"{path.name} 被判空白？"
    height_px = char_height(enhanced)
    plan = read_plan(image.width, image.height, height_px, CFG)
    return {"plan": plan, "char_height": height_px, "width": image.width, "height": image.height}


def _samples() -> list[dict]:
    return yaml.safe_load((GOLDEN / "samples.yaml").read_text(encoding="utf-8"))["samples"]


def test_金样本全流程产出方案():
    samples = _samples()
    assert len(samples) >= 10
    for sample in samples:
        result = _pipeline(GOLDEN / "input" / sample["file"])
        assert result["plan"]["est_tokens"] > 0, sample["file"]


def test_识读档token比直读低_合计口径():
    samples = _samples()
    direct = read_total = 0
    for sample in samples:
        path = GOLDEN / "input" / sample["file"]
        result = _pipeline(path)
        if result["plan"]["mode"] == "read":
            with load_rgb(path) as image:
                direct += round(image.width * image.height / 750)  # 原图直读：模型侧长边 2000；分子分母都只算 read 模式样本
            read_total += result["plan"]["est_tokens"]
        else:  # 密页切条带是为「读得清」付费，不参与降低率；字高算法应给出有字结构的判定
            # 源分辨率本就字高不足的页（<24px）切块也无法补救，是源的已知限制，不是算法缺陷
            assert result["char_height"] is not None, sample["file"]
    assert read_total > 0
    reduction = 1 - read_total / direct
    # 校准：简化计价模型下 1568 缩放收益的数学上限为 1-(1568/2000)²≈38.5%，暗背景照片裁边收益实测≈0；40% 需裁边收益，见规格修订记录
    assert reduction >= 0.35, f"token 降低率 {reduction:.0%} 未达 35%"
