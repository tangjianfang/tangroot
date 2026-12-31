"""从清单记录生成金样本输入图：长边 ≤ 2000px、JPEG 质量 85。产物入库；在项目根目录运行。

用法：.venv/Scripts/python.exe -I tests/golden/make_golden.py
只读源目录（D:\\QQ\\QQ下载），不移动、不改名、不删除任何源文件。
某条记录的源文件解析不到（source_path 返回 None）时直接报错停下——由人工从同类别记录里挑替代，
不要静默跳过，否则金样本集会悄悄缩水。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "tang-root" / "scripts"))

import yaml  # noqa: E402

from tangroot.catalog import load, source_path  # noqa: E402
from tangroot.config import Paths  # noqa: E402
from tangroot.prep.normalize import load_rgb  # noqa: E402
from tangroot.render import render_page  # noqa: E402

DIRECT_LONG_EDGE = 2000  # 原图直读基线：模型侧长边
# 文件名 → (file_id, PDF 页码或 None, 内容类型)
PICKS = {
    "handwritten-vertical.jpg": ("f-266a3d7d", None, "手写竖排横拍"),
    "handwritten-ruled.jpg": ("f-e89187c5", None, "手写谱文"),
    "printed-preface.jpg": ("f-38977369", None, "印刷谱序"),
    "printed-table-skew.jpg": ("f-9eb92046", None, "歪斜齿录表格"),
    "printed-upside.jpg": ("f-842c3f69", None, "倒置齿录"),
    "printed-cover-upside.jpg": ("f-1d350501", None, "倒置封面"),
    "printed-luxilu.jpg": ("f-4020d5d3", None, "印刷齿录竖排"),
    "map-lingling.jpg": ("f-e749eb20", None, "地图"),
    "scan-p3.jpg": ("f-f6868402", 3, "扫描 PDF 页"),
    "printed-chart.jpg": ("f-572723b7", None, "印刷世系图"),
}


def main() -> int:
    paths = Paths(ROOT)
    cat = load(paths.catalog_yaml)
    by_id = {r["file_id"]: r for r in cat["files"]}
    out = ROOT / "tests" / "golden" / "input"
    out.mkdir(parents=True, exist_ok=True)
    samples = []
    for name, (file_id, page, kind) in PICKS.items():
        rec = by_id.get(file_id)
        if rec is None:
            print(f"！{file_id} 不在清单里", file=sys.stderr)
            return 1
        src = source_path(rec, paths)
        if src is None:
            print(f"！{file_id}（{rec['names'][0]['name']}）源文件解析不到，请从同类别记录里挑替代", file=sys.stderr)
            return 1
        if page:
            image = render_page(src, page, long_side=DIRECT_LONG_EDGE)
        else:
            image = load_rgb(src, long_side=DIRECT_LONG_EDGE)
        image.save(out / name, "JPEG", quality=85)
        sample = {"file": name, "file_id": file_id, "page": page, "kind": kind,
                  "source": rec["names"][0]["name"], "width": image.width, "height": image.height}
        samples.append(sample)
        print(f"  {name} ← {rec['names'][0]['name']}"
              + (f" 第 {page} 页" if page else "") + f"（{image.width}×{image.height}）")
    (ROOT / "tests" / "golden" / "samples.yaml").write_text(
        yaml.safe_dump({"samples": samples, "direct_long_edge": DIRECT_LONG_EDGE,
                        "note": "direct_tokens 按长边 2000px 的宽×高÷750 现算，不落盘"},
                       allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"金样本已生成 {len(samples)} 张")
    return 0


if __name__ == "__main__":
    sys.exit(main())
