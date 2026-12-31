"""识读提示词与转写规范：关键约定必须在文本里。"""
from pathlib import Path

REFS = Path(__file__).resolve().parents[1] / ".claude" / "skills" / "tang-root" / "references"


def _text(name: str) -> str:
    return (REFS / name).read_text(encoding="utf-8")


def test_四个提示词文件都在():
    for name in ("coarse-prompt.md", "transcribe-prompt.md", "proofread-prompt.md",
                 "transcription-handwritten.md"):
        assert (REFS / name).exists(), name


def test_粗筛提示词含输出契约():
    text = _text("coarse-prompt.md")
    for key in ("id", "relevant", "type", "orientation_ok", "handwritten", "mode", "dup_of", "summary"):
        assert key in text, key
    assert "第 n 格对应批清单第 n 项" in text  # 粗筛格→id 映射唯一依据
    assert "宁缺勿滥" not in text  # 拿不准必须 true，防止漏识读


def test_转写提示词含标记约定与竖排规则():
    text = _text("transcribe-prompt.md")
    assert "□" in text and "〔疑" in text and "⿰" in text
    assert "自右向左" in text
    assert "置信度" in text
    assert "transcripts/ai" in text  # 输出目录
    assert "p.md" in text and "p.json" in text  # 顶层产物名
    assert "p<N>.md" in text or "p<N>.json" in text  # PDF 页产物名
    assert "confidence" in text and "low_confidence_regions" in text
    assert "兼祧" in text and "兼祚" not in text


def test_校对提示词含独立重读与差异要求():
    text = _text("proofread-prompt.md")
    assert "独立" in text and "差异" in text
    assert ".proofread.md" in text
    assert "再 Read 第一版" in text or "再读第一版" in text  # 先独立落盘、后比对的三步法


def test_手写规范含谱例与纪年():
    text = _text("transcription-handwritten.md")
    assert "欧式" in text or "苏式" in text
    assert "干支" in text
    assert "过继" in text
