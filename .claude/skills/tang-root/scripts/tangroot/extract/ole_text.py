"""doc / wps：调用 Node 的 word-extractor 取正文。.wps 与 .doc 内部结构相同，走同一条路。"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "ole_text.js"


def extract_ole_text(path: Path) -> tuple[str | None, str | None]:
    """返回 (正文, None) 或 (None, 失败原因)。"""
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp) / "out.json"
        try:
            run = subprocess.run(["node", str(SCRIPT), str(path), str(output)],
                                 capture_output=True, text=True, encoding="utf-8", timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, f"word-extractor 调用失败：{exc}"
        if not output.exists():
            return None, f"word-extractor 没有输出：{(run.stderr or run.stdout).strip()[:200]}"
        try:
            data = json.loads(output.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return None, f"word-extractor 输出无法解析：{exc}"
    if not data.get("ok"):
        return None, str(data.get("error") or "未知错误")[:200]
    return (data.get("text") or "").replace("\r\n", "\n").strip(), None
