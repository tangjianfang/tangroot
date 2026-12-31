"""测试公共夹具：把脚本目录加入 import 路径，并提供命令行调用夹具。"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "tang-root" / "scripts"))
TR = ROOT / ".claude" / "skills" / "tang-root" / "scripts" / "tr.py"


@pytest.fixture
def cli():
    """调用命令行入口，返回 CompletedProcess（stdout / stderr 已按 UTF-8 解码）。"""

    def run(*args, cwd=None):
        return subprocess.run(
            [sys.executable, "-I", str(TR), *map(str, args)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=cwd or ROOT,
        )

    return run
