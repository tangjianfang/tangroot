"""命令 bootstrap：环境自检——列出依赖与工具的状态。只检查，不安装。"""
from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from tangroot import cli

TAR = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
PY_MODULES = ("cv2", "docx", "numpy", "olefile", "openpyxl", "pymupdf", "py7zr", "striprtf", "xlrd", "yaml", "PIL")


def check() -> tuple[list[str], list[str]]:
    """返回 (正常项, 缺失项)。"""
    ok, missing = [f"Python {sys.version.split()[0]}"], []
    for name in PY_MODULES:
        try:
            module = importlib.import_module(name)
            ok.append(f"{name} {getattr(module, '__version__', '')}".strip())
        except Exception:
            missing.append(f"Python 包 {name}")
    node = shutil.which("node")
    if node is None:
        missing.append("Node.js")
    else:
        try:
            probe = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            probe = None
        if probe is not None and probe.returncode == 0 and probe.stdout.strip():
            ok.append(probe.stdout.strip())
        else:
            missing.append("Node.js（已找到但无法运行）")
        extractor = Path(__file__).resolve().parent.parent / "node_modules" / "word-extractor"
        if extractor.is_dir():
            ok.append("word-extractor")
        else:
            missing.append("Node 包 word-extractor（在 .claude/skills/tang-root/scripts 下运行 npm install）")
    if TAR.is_file():
        ok.append(f"tar.exe {TAR}")
    else:
        missing.append(f"系统 tar.exe（{TAR}）")
    return ok, missing


def run(args) -> int:
    ok, missing = check()
    print("环境自检：")
    for line in ok:
        print(f"  ✓ {line}")
    for line in missing:
        print(f"  ✗ 缺失：{line}")
    print(f"共 {len(ok)} 项正常，缺失 {len(missing)} 项" + ("。安装任何依赖之前先征得用户同意。" if missing else ""))
    return 1 if missing else 0


def _add_bootstrap(parser) -> None:
    """环境自检：检查 Python 包、Node、word-extractor、系统 tar.exe。只检查，不安装。"""
    parser.set_defaults(func=run)


cli.register("bootstrap", _add_bootstrap)
