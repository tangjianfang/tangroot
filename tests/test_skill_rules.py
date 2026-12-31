"""SKILL.md 是项目规则：头部合法，命令表与命令行登记保持一致。"""
import re
from pathlib import Path

import yaml

from tangroot import cli, commands  # noqa: F401  导入 commands 即完成命令注册

SKILL = Path(__file__).resolve().parents[1] / ".claude" / "skills" / "tang-root" / "SKILL.md"
PIPELINE_COMMANDS = {"bootstrap", "scan", "extract-text", "preprocess", "budget", "recognize", "review", "copy", "cache"}


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def test_头部合法():
    text = _text()
    assert text.startswith("---\n")
    meta = yaml.safe_load(text.split("---\n", 2)[1])
    assert meta["name"] == "tang-root"
    assert 0 < len(meta["description"]) <= 1024


def test_命令表写全了本阶段的命令():
    documented = set(re.findall(r"^\| `([a-z-]+)` \|", _text(), flags=re.M))
    assert documented == PIPELINE_COMMANDS


def test_规则与命令行完全一致():
    documented = set(re.findall(r"^\| `([a-z-]+)` \|", _text(), flags=re.M))
    assert documented == set(cli.command_names()) == PIPELINE_COMMANDS


def test_十条铁律都在():
    rules = re.findall(r"^\d+\. \*\*(.+?)\*\*", _text(), flags=re.M)
    assert len(rules) == 10
    assert "源目录只读" in rules and "缓存优先" in rules
