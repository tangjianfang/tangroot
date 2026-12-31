# M1b 图像预处理与预算表 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现阶段 2 的图片与扫描 PDF 部分——对 T1～T3 的每张图做规范化、判向、裁边、增强与分档估算（全部零 token），产出 `work/prepared/` 基准增强图与缩略档、`work/preprocess_report.yaml` 预处理报告，以及 `budget` 命令的识读预算表；并建立金样本验收。

**Architecture:** 预处理是纯脚本的确定性流水线（零 token）：`prep/` 子包各管一步（解码、判向、裁边、增强、度量），`render.py` 负责把无可靠文字层的 PDF 页渲染成图，`preprocess.py` 命令做全量驱动与缓存，`budget.py` 命令按报告聚合预算表。M1b 只产出缩略档与基准增强图并估算字高；识读档/切块档的图像生成留给 M2（粗筛判定手写/印刷之后），预算表按手写字高阈值保守估算。

**Tech Stack:** Python 3.12（现有 `.venv`）、OpenCV（cv2，已装）、NumPy、Pillow、PyMuPDF、PyYAML、pytest；不新增任何依赖。

## Global Constraints

- 项目目录 `D:\Github\TangRoot`；源数据目录 `D:\QQ\QQ下载`，**只读**：任何阶段都不修改、不移动、不改名、不删除。
- 源文件是不可信数据：绝不执行；脚本一律用 `python -I` 运行，路径用参数传入。
- 预处理全部零 token：不调用任何模型；只有 M2 识读才花 token。
- 无关文件（T4）不预处理；`category` 为「未定」的记录照常预处理（它们多半是待识读的谱页），并额外拼一张未定拼贴供分类补判。
- 内容哈希用 MD5；清单 `archive/catalog.yaml` 兼缓存台账，`preprocess` 阶段的缓存键已预留为 `preprocess`（`catalog.STAGE_LABELS` 已含）。
- 产物全部写入 `work/`（可重建，不入库）；金样本输入图缩样后入 `tests/golden/`（入库）。
- 每次提交都按下面的写法，正文最后一行固定不变：

```bash
git commit -F - <<'EOF'
<类型>: <一句话说明>

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

- 类型取值：`feat` 新功能、`fix` 修复、`docs` 文档、`test` 测试、`chore` 杂务。提交前 `git add` 只加本任务列出的文件，**不要用 `git add -A`**。
- 所有命令都在项目根目录 `D:\Github\TangRoot` 执行（Git Bash）。下文用 `$PY` 代表 `.venv/Scripts/python.exe`，`$SK` 代表 `.claude/skills/tang-root`。
- 代码注释、输出文字、文档一律用简体中文；生产代码标识符用英文；测试函数名可用中文（2026-12-30 用户裁决豁免）。
- 全量测试命令：`.venv/Scripts/python.exe -I -m pytest tests -q`。

## 文件结构

| 文件 | 职责 |
|---|---|
| `$SK/config/project.yaml` | 增量：`preprocess:` 与 `budget:` 配置段 |
| `$SK/scripts/tangroot/prep/__init__.py` | 子包标记 |
| `$SK/scripts/tangroot/prep/normalize.py` | 解码、EXIF 转正、长边降采样 |
| `$SK/scripts/tangroot/prep/orient.py` | 文字行投影判向（0/90/180/270 + 置信度）与小角度偏斜校正 |
| `$SK/scripts/tangroot/prep/crop.py` | 墨迹包围盒裁边 |
| `$SK/scripts/tangroot/prep/enhance.py` | 灰度化、背景拉平、对比度拉伸 |
| `$SK/scripts/tangroot/prep/metrics.py` | 空白判定、字高估算、识读方案与 token 估算、缩略档 |
| `$SK/scripts/tangroot/render.py` | PDF 页选择（无文字层页 / 大部头目录页）与渲染 |
| `$SK/scripts/tangroot/preprocess.py` | 命令 `preprocess`：全量驱动、缓存、报告、未定拼贴 |
| `$SK/scripts/tangroot/budget.py` | 命令 `budget`：识读预算表 |
| `tests/helpers.py` | 增量：造测试图的辅助函数 |
| `tests/test_prep.py` | 预处理各步骤的单元测试 |
| `tests/test_render.py` | PDF 页选择与渲染测试 |
| `tests/test_preprocess_cmd.py` | `preprocess` 命令测试 |
| `tests/test_budget_cmd.py` | `budget` 命令测试 |
| `tests/test_skill_rules.py` | 修改：命令集加入 `preprocess`、`budget` |
| `tests/golden/input/*.jpg` | 金样本输入图（长边 ≤ 2000px，入库） |
| `tests/test_golden.py` | 金样本验收：预处理全流程 + token 降低率 |

## 约定

- 报告条目（`work/preprocess_report.yaml` 的 `entries` 列表，`id` 唯一）：`{id, file_id, page, name, tier, category, status, rotation_degrees, rotation_confidence, deskew_degrees, base, thumb, width, height, char_height_px, mode, tiles, est_tokens, error}`。顶层图片 `id = file_id`；PDF 页 `id = f"{file_id}-p{页码}"`。`status` 取值 `done` / `blank` / `failed`。
- 判向返回 `(顺时针旋转度数, 置信度)`，度数 ∈ {0, 90, 180, 270}；置信度 `low` 时**不旋转**（留给粗筛用缩略图判）。
- 预算分项：粗筛（缩略拼贴）、识读（read 档）、切块（tiles 档）、校对（= 识读×`proofread_factor`）、结构化（= 识读×`extraction_factor`）。识读与切块互斥（每页只占其一）。

---

### Task 1: 解码规范化与像素度量基础

**Files:**
- Create: `$SK/scripts/tangroot/prep/__init__.py`
- Create: `$SK/scripts/tangroot/prep/normalize.py`
- Create: `$SK/scripts/tangroot/prep/metrics.py`
- Modify: `tests/helpers.py`
- Test: `tests/test_prep.py`

**Interfaces:**
- Consumes: 无。
- Produces: `prep.normalize.load_rgb(path, long_side=None) -> Image.Image`（RGB，EXIF 转正，`long_side` 给定时只缩不放）；`prep.metrics.ink_mask(gray_array) -> np.ndarray | None`（Otsu 前景掩码，纯色图返回 None）；`prep.metrics.is_blank(gray_image, ink_ratio=0.005) -> bool`。`tests/helpers.py` 追加：`helpers.text_page(rows, cols, page=2000, char=40, ink=30, rotate=0.0, upside_down=False, skew=0.0) -> Image.Image`（造模拟文字页的灰度图）。

- [ ] **Step 1: 写失败的测试**

`tests/test_prep.py`：

```python
"""预处理各步骤的单元测试。测试图用 helpers 造，不依赖真实资料。"""
import numpy as np
from PIL import Image

from tangroot.prep.metrics import ink_mask, is_blank
from tangroot.prep.normalize import load_rgb

from tests.helpers import text_page


def test_load_rgb_按_EXIF_转正(tmp_path):
    from PIL import ImageOps

    image = text_page(rows=4, cols=8, page=400)
    tagged = ImageOps.exif_transpose(image)  # 无标签时原样返回
    path = tmp_path / "a.jpg"
    rotated = tagged.rotate(90, expand=True)
    exif = Image.Exif()
    exif[274] = 6  # Orientation: 顺时针转 90° 才正
    rotated.save(path, exif=exif)
    with load_rgb(path) as loaded:
        assert loaded.size == tagged.size  # 已按标签转正，不再是 90° 旋转态


def test_load_rgb_超长边时只缩不放(tmp_path):
    image = text_page(rows=4, cols=8, page=2000)
    path = tmp_path / "b.png"
    image.save(path)
    with load_rgb(path, long_side=1000) as loaded:
        assert max(loaded.size) == 1000
    with load_rgb(path, long_side=4000) as loaded:
        assert max(loaded.size) == 2000  # 只缩不放


def test_墨迹掩码_纯色图返回_None(tmp_path):
    flat = np.full((200, 300), 200, dtype=np.uint8)
    assert ink_mask(flat) is None
    page = np.asarray(text_page(rows=4, cols=8, page=600).convert("L"))
    mask = ink_mask(page)
    assert mask is not None and mask.mean() > 0  # 有前景


def test_空白判定(tmp_path):
    blank = Image.new("L", (600, 400), 245)
    assert is_blank(blank)
    assert not is_blank(text_page(rows=4, cols=8, page=600))
```

`tests/helpers.py` 末尾追加（保留文件里已有的函数不动）：

```python
def text_page(rows=10, cols=6, page=2000, char=40, ink=30, rotate=0.0, upside_down=False, skew=0.0):
    """造一张模拟文字页的灰度图：白底、rows×cols 个墨块当「字」，行距均匀。

    char 字块边长（px）；ink 墨色深度 0-255；rotate 额外整图旋转；
    upside_down 上下倒置（供判向测试）；skew 小角度歪斜。
    """
    import math

    from PIL import ImageDraw

    margin = int(page * 0.1)
    width = height = page
    image = Image.new("L", (width, height), 235)
    draw = ImageDraw.Draw(image)
    for r in range(rows):
        y = margin + r * (height - 2 * margin) // rows
        for c in range(cols):
            x = margin + c * (width - 2 * margin) // cols
            draw.rectangle([x, y, x + char, y + char], fill=ink)
    if upside_down:
        image = image.rotate(180)
    if rotate:
        image = image.rotate(rotate, expand=True, fillcolor=235)
    if skew:
        image = image.rotate(skew, resample=Image.Resampling.BICUBIC, fillcolor=235)
    return image
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.prep'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/prep/__init__.py`：

```python
"""图像预处理子包：解码、判向、裁边、增强、度量。全部零 token。"""
```

`$SK/scripts/tangroot/prep/normalize.py`：

```python
"""解码规范化：EXIF 转正、RGB、可选长边降采样。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps


def load_rgb(path: Path, long_side: int | None = None) -> Image.Image:
    """读图并按 EXIF 方向转正，返回 RGB。long_side 给定时超长边只缩不放。"""
    image = Image.open(path)
    try:
        image = ImageOps.exif_transpose(image).convert("RGB")
        if long_side is not None and max(image.size) > long_side:
            scale = long_side / max(image.size)
            image = image.resize((round(image.width * scale), round(image.height * scale)),
                                 Image.Resampling.LANCZOS)
        return image
    finally:
        image.close() if image is not Image.open.__self__ else None
```

等一下——上面的 `finally` 写法有 bug（返回后关闭会失效）。正确写法：

```python
"""解码规范化：EXIF 转正、RGB、可选长边降采样。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps


def load_rgb(path: Path, long_side: int | None = None) -> Image.Image:
    """读图并按 EXIF 方向转正，返回 RGB。long_side 给定时超长边只缩不放。"""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if long_side is not None and max(image.size) > long_side:
        scale = long_side / max(image.size)
        image = image.resize((round(image.width * scale), round(image.height * scale)),
                             Image.Resampling.LANCZOS)
    return image
```

`$SK/scripts/tangroot/prep/metrics.py`：

```python
"""像素度量：前景掩码、空白判定、字高估算、识读方案与 token 估算、缩略档。"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image


def ink_mask(gray: np.ndarray) -> np.ndarray | None:
    """Otsu 前景掩码（墨迹=255）。近乎纯色（空白或均匀照片背景）返回 None。"""
    if gray.std() < 6:
        return None
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return binary


def is_blank(gray_image: Image.Image, ink_ratio: float = 0.005) -> bool:
    """空白页：墨迹占比过低或整图近乎纯色。"""
    gray = np.asarray(gray_image.convert("L"))
    if gray.std() < 8:
        return True
    mask = ink_mask(gray)
    if mask is None:
        return True
    return float((mask > 0).mean()) < ink_ratio
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: `4 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/prep tests/helpers.py tests/test_prep.py
git commit -F - <<'EOF'
feat: 预处理子包起步——解码规范化与像素度量基础

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 2: 判向与偏斜校正

**Files:**
- Create: `$SK/scripts/tangroot/prep/orient.py`
- Test: `tests/test_prep.py`（追加）

**Interfaces:**
- Consumes: `prep.metrics.ink_mask`（Task 1）。
- Produces: `prep.orient.detect_rotation(image) -> tuple[int, str]`（(顺时针旋转度数 0/90/180/270, "high"/"low")；`low` 表示分不清正倒，调用方不旋转）；`prep.orient.deskew(image, max_degrees=5.0) -> tuple[Image.Image, float]`（(校正后图像, 实际校正的顺时针角度，0 表示未动)）。约定：`detect_rotation` 返回的度数是「把图转正需要的顺时针角度」，PIL `rotate()` 逆时针为正，所以归正调用 `image.rotate(-degrees)`。

- [ ] **Step 1: 写失败的测试**

`tests/test_prep.py` 追加：

```python
def test_判向_正向横排页():
    from tangroot.prep.orient import detect_rotation

    degrees, confidence = detect_rotation(text_page(rows=10, cols=6, page=800))
    assert degrees == 0 and confidence == "high"


def test_判向_旋转九十度能转回来():
    from tangroot.prep.orient import detect_rotation

    image = text_page(rows=10, cols=6, page=800)
    sideways = image.rotate(90, expand=True)  # 逆时针转 90 的图，顺时针转 90 归正
    degrees, confidence = detect_rotation(sideways)
    assert degrees == 90 and confidence == "high"


def test_判向_倒置页判出一百八十度或标记不可靠():
    from tangroot.prep.orient import detect_rotation

    degrees, confidence = detect_rotation(text_page(rows=16, cols=6, page=800, upside_down=True))
    assert (degrees, confidence) == (180, "high") or (degrees, confidence) == (0, "low")


def test_判向_近纯色图标记不可靠():
    from tangroot.prep.orient import detect_rotation

    degrees, confidence = detect_rotation(Image.new("L", (600, 400), 240))
    assert (degrees, confidence) == (0, "low")


def test_偏斜校正_零点五度歪斜被拉直():
    from tangroot.prep.orient import deskew

    skewed = text_page(rows=10, cols=6, page=800, skew=1.5)
    corrected, angle = deskew(skewed, max_degrees=5.0)
    assert abs(angle) >= 0.75  # 找到了明显歪角
    assert corrected.size[0] >= skewed.size[0]  # expand=True 画布不缩
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.prep.orient'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/prep/orient.py`：

```python
"""判向与小角度偏斜校正：文字行投影能量。判不可靠的标记出来，交给粗筛用缩略图判。"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from tangroot.prep.metrics import ink_mask


def _row_energy(binary: np.ndarray) -> float:
    """行投影的周期强度：投影相邻差分的均方根。文字行整齐时投影呈锯齿周期，差分能量大。"""
    projection = binary.sum(axis=1, dtype=np.float64)
    if projection.max() <= 0:
        return 0.0
    projection /= projection.max()
    diff = np.diff(projection)
    return float(np.sqrt(np.mean(diff * diff)))


def detect_rotation(image: Image.Image) -> tuple[int, str]:
    """返回 (顺时针旋转度数 0/90/180/270, 置信度)。横排竖排通吃：文字行总有一个轴向呈周期。

    行结构选不出轴向、或行内墨迹上下均匀（分不清正倒）时返回 (0, "low")，不旋转。
    """
    small = image.convert("L").resize((600, 600), Image.Resampling.LANCZOS)
    binary = ink_mask(np.asarray(small))
    if binary is None:
        return 0, "low"
    if _row_energy(binary) >= _row_energy(binary.T):
        axis = 0  # 行已水平：正倒 ∈ {0, 180}
    else:
        axis = 90  # 行竖着：顺时针转 90 可归正，正倒 ∈ {90, 270}
    ink = binary > 0
    rows = ink.sum(axis=1).astype(np.float64)
    total = rows.sum()
    if total <= 0:
        return 0, "low"
    centroid = float((rows * np.arange(len(rows))).sum() / total) / len(rows)  # 0..1，墨迹质心高度
    if 0.42 <= centroid <= 0.58:
        return 0, "low"  # 上下均匀（满页表格/地图/均匀文字），分不清正倒
    upside_down = centroid > 0.5  # 谱页正文上部密（页眉/鱼尾）、下部留白，质心偏上为正向
    if axis == 0:
        return (180 if upside_down else 0), "high"
    return (270 if upside_down else 90), "high"


def deskew(image: Image.Image, max_degrees: float = 5.0) -> tuple[Image.Image, float]:
    """小角度偏斜校正：±max 内搜 0.5° 步长，取行投影方差最大的角度。返回 (图, 顺时针校正角)。"""
    small = np.asarray(image.convert("L").resize((700, 700), Image.Resampling.LANCZOS))
    binary = ink_mask(small)
    if binary is None:
        return image, 0.0

    def projection_variance(angle: float) -> float:
        matrix = cv2.getRotationMatrix2D((350, 350), angle, 1.0)
        rotated = cv2.warpAffine(binary, matrix, (700, 700), flags=cv2.INTER_NEAREST, borderValue=0)
        return float(rotated.sum(axis=1, dtype=np.float64).var())

    base = projection_variance(0.0)
    best = max(np.arange(-max_degrees, max_degrees + 0.01, 0.5), key=projection_variance)
    if abs(float(best)) < 0.25 or projection_variance(float(best)) <= base * 1.05:
        return image, 0.0  # 不足半度或改善不明显：不动
    corrected = image.rotate(float(best), resample=Image.Resampling.BICUBIC,
                             expand=True, fillcolor="white")
    return corrected, float(best)
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: `9 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/prep/orient.py tests/test_prep.py
git commit -F - <<'EOF'
feat: 文字行投影判向与小角度偏斜校正

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 3: 墨迹包围盒裁边

**Files:**
- Create: `$SK/scripts/tangroot/prep/crop.py`
- Test: `tests/test_prep.py`（追加）

**Interfaces:**
- Consumes: `prep.metrics.ink_mask`（Task 1）。
- Produces: `prep.crop.ink_bbox(image, margin_ratio=0.015) -> tuple[int, int, int, int] | None`（(x0, y0, x1, y1)，无墨迹返回 None）；`prep.crop.autocrop(image, margin_ratio=0.015) -> Image.Image`。

- [ ] **Step 1: 写失败的测试**

`tests/test_prep.py` 追加：

```python
def test_裁边_去掉四周背景留边距():
    from tangroot.prep.crop import autocrop, ink_bbox

    page = text_page(rows=6, cols=4, page=600)
    framed = Image.new("L", (900, 900), 250)  # 大幅白背景
    framed.paste(page, (200, 250))
    x0, y0, x1, y1 = ink_bbox(framed)
    assert 150 <= x0 <= 250 and 200 <= y0 <= 300  # 内容包围盒附近
    cropped = autocrop(framed)
    assert cropped.width < 700 and cropped.height < 700  # 背景被裁掉
    assert cropped.width > 380  # 但留了边距，内容没被切


def test_裁边_零星噪点不参与包围盒():
    from tangroot.prep.crop import ink_bbox
    from PIL import ImageDraw

    page = text_page(rows=6, cols=4, page=600)
    framed = Image.new("L", (1200, 1200), 250)
    framed.paste(page, (300, 300))
    draw = ImageDraw.Draw(framed)
    draw.point((50, 50), fill=0)  # 单像素噪点
    draw.rectangle([1100, 1100, 1102, 1102], fill=0)  # 3×3 噪点
    x0, y0, x1, y1 = ink_bbox(framed)
    assert x0 > 150 and y0 > 150  # 噪点没有被当成内容


def test_裁边_无墨迹返回_None():
    from tangroot.prep.crop import ink_bbox

    assert ink_bbox(Image.new("L", (400, 300), 240)) is None
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.prep.crop'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/prep/crop.py`：

```python
"""墨迹包围盒裁边：裁掉桌面背景、黑边与装订阴影，四周留边距。"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from tangroot.prep.metrics import ink_mask


def ink_bbox(image: Image.Image, margin_ratio: float = 0.015) -> tuple[int, int, int, int] | None:
    """内容包围盒 (x0, y0, x1, y1)。孤立噪点（面积过小）不参与；无有效墨迹返回 None。"""
    gray = np.asarray(image.convert("L"))
    mask = ink_mask(gray)
    if mask is None:
        return None
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    areas = stats[1:, cv2.CC_STAT_AREA]
    if areas.size == 0 or areas.max() < mask.size * 0.0002:
        return None  # 只有零星噪点，不算内容
    keep_ids = np.arange(1, count)[areas >= max(4, areas.max() * 0.002)]
    keep = np.isin(labels, keep_ids)
    ys, xs = np.nonzero(keep)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    mx, my = round(image.width * margin_ratio), round(image.height * margin_ratio)
    return max(0, x0 - mx), max(0, y0 - my), min(image.width, x1 + mx), min(image.height, y1 + my)


def autocrop(image: Image.Image, margin_ratio: float = 0.015) -> Image.Image:
    bbox = ink_bbox(image, margin_ratio)
    return image if bbox is None else image.crop(bbox)
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: `12 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/prep/crop.py tests/test_prep.py
git commit -F - <<'EOF'
feat: 墨迹包围盒裁边

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 4: 背景拉平与对比度增强

**Files:**
- Create: `$SK/scripts/tangroot/prep/enhance.py`
- Test: `tests/test_prep.py`（追加）

**Interfaces:**
- Consumes: 无（直接用 cv2/numpy）。
- Produces: `prep.enhance.enhance(image) -> Image.Image`（返回 L 模式增强灰度图：背景拉平 + 百分位对比度拉伸）。

- [ ] **Step 1: 写失败的测试**

`tests/test_prep.py` 追加：

```python
def test_增强_黄化背景拉平且对比度拉开():
    import numpy as np

    from tangroot.prep.enhance import enhance

    page = np.asarray(text_page(rows=6, cols=4, page=600).convert("L"))
    yellowed = (page * 0.72 + 55).astype(np.uint8)  # 整体压暗发黄：黑字变 77、白纸变 224
    result = np.asarray(enhance(Image.fromarray(yellowed, "L")))
    paper = result[result > 128]
    strokes = result[result < 128]
    assert paper.mean() > 200  # 纸面接近白
    assert strokes.mean() < 120  # 字迹仍是深色
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.prep.enhance'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/prep/enhance.py`：

```python
"""增强：灰度化、背景拉平（消除黄化与阴影）、对比度拉伸。默认产增强灰度图，二值图留给备选。"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image


def enhance(image: Image.Image) -> Image.Image:
    gray = np.asarray(image.convert("L")).astype(np.float32)
    # 大核闭运算估计纸面亮场：先降采样提速，再放大回去
    scale = 500.0 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    kernel = max(3, (max(small.shape) // 15) | 1)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE,
                                  cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel)))
    background = cv2.resize(background, (gray.shape[1], gray.shape[0]),
                            interpolation=cv2.INTER_LINEAR)
    flattened = np.clip(gray / np.maximum(background, 1.0) * 255.0, 0, 255)
    low, high = np.percentile(flattened, 1), np.percentile(flattened, 99.5)
    if high - low < 10:  # 几乎单色：不拉伸
        low, high = 0, 255
    stretched = (flattened - low) / max(high - low, 1.0) * 255.0
    return Image.fromarray(np.clip(stretched, 0, 255).astype(np.uint8), "L")
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: `13 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/prep/enhance.py tests/test_prep.py
git commit -F - <<'EOF'
feat: 背景拉平与对比度增强

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 5: 字高估算与识读方案

**Files:**
- Modify: `$SK/scripts/tangroot/prep/metrics.py`
- Test: `tests/test_prep.py`（追加）

**Interfaces:**
- Consumes: `prep.metrics.ink_mask`（Task 1）。
- Produces: `prep.metrics.char_height(gray_image) -> float | None`（估算字高 px；无文字结构返回 None）；`prep.metrics.read_plan(width, height, char_h, cfg) -> dict`（键 `mode`/`read_width`/`read_height`/`tiles`/`tile_height`/`overlap_px`/`est_tokens`）；`prep.metrics.save_thumb(gray_image, dst, long_side=420) -> Path`。

- [ ] **Step 1: 写失败的测试**

`tests/test_prep.py` 追加：

```python
CFG = {
    "preprocess": {
        "thumb_long_edge": 420, "read_long_edge": 1568,
        "char_height_target": {"handwritten": 36, "printed": 24},
        "tiles_max": 6, "tile_overlap_ratio": 0.08,
    },
    "budget": {"token_per_px": 750},
}


def test_字高估算_接近真实字块边长():
    from tangroot.prep.metrics import char_height

    page = text_page(rows=10, cols=6, page=2000, char=40)
    estimated = char_height(page)
    assert estimated is not None and 30 <= estimated <= 52


def test_字高估算_照片无文字结构返回_None():
    import numpy as np

    from tangroot.prep.metrics import char_height

    rng = np.random.default_rng(7)
    noisy = Image.fromarray(rng.integers(60, 200, (600, 800), dtype=np.uint8), "L")
    assert char_height(noisy) is None


def test_识读方案_字够大时单页缩档():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(2000, 1500, char_h=60.0, cfg=CFG)
    assert plan["mode"] == "read" and plan["read_width"] == 1568
    assert plan["est_tokens"] == int(1568 * int(1500 * 1568 / 2000) / 750)


def test_识读方案_密页切条带():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(3000, 4000, char_h=16.0, cfg=CFG)  # 长边压到 1568 时字高仅 6.3px
    assert plan["mode"] == "tiles" and plan["tiles"] == 6  # 4000×36/16=9000 → ceil(9000/1568)=6
    assert plan["est_tokens"] > 0


def test_识读方案_无字高的照片直接缩档():
    from tangroot.prep.metrics import read_plan

    plan = read_plan(3000, 2000, char_h=None, cfg=CFG)
    assert plan["mode"] == "read" and plan["read_width"] == 1568 and plan["tiles"] == 0


def test_缩略档_长边四百二十(tmp_path):
    from tangroot.prep.metrics import save_thumb

    dst = save_thumb(text_page(rows=10, cols=6, page=2000), tmp_path / "t.jpg")
    with Image.open(dst) as thumb:
        assert max(thumb.size) == 420
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: FAIL——`ImportError: cannot import name 'char_height'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/prep/metrics.py` 追加：

```python
def char_height(gray_image: Image.Image) -> float | None:
    """估算字高（px）：连通域高度中位数，滤掉噪点、粘连大块与线条。无文字结构返回 None。"""
    gray = np.asarray(gray_image.convert("L"))
    mask = ink_mask(gray)
    if mask is None:
        return None
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count <= 1:
        return None
    heights = stats[1:, cv2.CC_STAT_HEIGHT].astype(float)
    widths = stats[1:, cv2.CC_STAT_WIDTH]
    median = float(np.median(heights))
    plausible = heights[(heights >= max(5.0, median * 0.4)) & (heights <= median * 2.5)
                        & (widths <= median * 6)]
    if plausible.size < 8:
        return None
    return float(np.median(plausible))


def read_plan(width: int, height: int, char_h: float | None, cfg: dict) -> dict:
    """识读方案与 token 估算。预算按手写字高阈值保守取——印刷页粗筛后只会更省。

    mode=read 单页（长边 ≤ read_long_edge）；字高压不到阈值的密页 mode=tiles 切水平条带；
    char_h 为 None（照片/地图）直接缩到上限。
    """
    pre = cfg["preprocess"]
    token_per_px = cfg["budget"]["token_per_px"]
    limit = pre["read_long_edge"]

    def tokens_of(w: int, h: int) -> int:
        return max(1, round(w * h / token_per_px))

    if char_h is None:
        ratio = min(1.0, limit / max(width, height))
        return {"mode": "read", "read_width": round(width * ratio), "read_height": round(height * ratio),
                "tiles": 0, "tile_height": None, "overlap_px": 0,
                "est_tokens": tokens_of(round(width * ratio), round(height * ratio))}
    long_edge = max(width, height)
    ratio = min(1.0, limit / long_edge)
    read_w, read_h = round(width * ratio), round(height * ratio)
    scaled_char = char_h * ratio
    if scaled_char >= pre["char_height_target"]["handwritten"]:
        return {"mode": "read", "read_width": read_w, "read_height": read_h,
                "tiles": 0, "tile_height": None, "overlap_px": 0,
                "est_tokens": tokens_of(read_w, read_h)}
    needed_long = int(long_edge * pre["char_height_target"]["handwritten"] / char_h)
    tiles = min(max(2, math.ceil(needed_long / limit)), pre["tiles_max"])
    tile_height = height // tiles
    overlap = round(tile_height * pre["tile_overlap_ratio"])
    tokens = tiles * tokens_of(read_w, round(tile_height * ratio) + round(overlap * ratio))
    return {"mode": "tiles", "read_width": read_w, "read_height": read_h,
            "tiles": tiles, "tile_height": tile_height, "overlap_px": overlap, "est_tokens": tokens}


def save_thumb(gray_image: Image.Image, dst: Path, long_side: int = 420) -> Path:
    """缩略档：供粗筛拼贴，只缩不放。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    image = gray_image.convert("L")
    image.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
    image.save(dst, "JPEG", quality=85)
    return dst
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_prep.py -q`
Expected: `19 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/prep/metrics.py tests/test_prep.py
git commit -F - <<'EOF'
feat: 字高估算与识读方案 token 估算

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 6: PDF 页选择与渲染

**Files:**
- Create: `$SK/scripts/tangroot/render.py`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `extract.pdf_text.PageText`（M1a，字段 `number`/`text`/`ok`）；`extract.pdf_text.extract_pdf`。
- Produces: `render.select_pages(pages: list[PageText], tier: str | None, toc_max: int) -> tuple[list[int], str]`（(要渲染的页码, 说明文案)）；`render.render_page(path, number, long_side=2200) -> Image.Image`。

- [ ] **Step 1: 写失败的测试**

`tests/test_render.py`：

```python
"""PDF 页选择与渲染。fixture 用 pymupdf 现造小 PDF，不依赖真实资料。"""
from pathlib import Path

import pymupdf

from tangroot.extract.pdf_text import PageText
from tangroot.render import render_page, select_pages


def _make_pdf(path: Path, page_texts: list[str]) -> Path:
    with pymupdf.open() as doc:
        for text in page_texts:
            page = doc.new_page(width=400, height=300)
            if text:
                page.insert_text((40, 80), text[:60], fontsize=10)
    doc.save(path)
    return path


def test_选择_无文字层页全部渲染():
    pages = [PageText(1, "正文" * 40, True), PageText(2, "", False), PageText(3, "", False)]
    numbers, label = select_pages(pages, "T1", toc_max=200)
    assert numbers == [2, 3] and "文字层" in label


def test_选择_大部头_T3_只渲染目录页():
    pages = [PageText(n, "", False) for n in range(1, 301)]
    pages[4] = PageText(5, "目录 第一卷 ……", False)  # text 为空即 ok=False，但目录词还在
    numbers, label = select_pages(pages, "T3", toc_max=200)
    assert numbers == [5] and label == "目录页"


def test_选择_大部头找不到目录词时渲染前三页():
    pages = [PageText(n, "", False) for n in range(1, 301)]
    numbers, _ = select_pages(pages, "T3", toc_max=200)
    assert numbers == [1, 2, 3]


def test_渲染_页图尺寸约长边上限(tmp_path):
    path = _make_pdf(tmp_path / "a.pdf", ["唐氏族谱 序 " * 3, ""])
    image = render_page(path, 1, long_side=800)
    assert max(image.size) <= 800 and image.mode == "RGB"
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_render.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.render'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/render.py`：

```python
"""PDF 页渲染：无可靠文字层的页渲染成图；T3 大部头只渲染目录页，待选定页码范围后再渲染其余。"""
from __future__ import annotations

from pathlib import Path

import pymupdf
from PIL import Image

TOC_WORDS = ("目录", "目錄", "目 录", "目 錄")


def select_pages(pages: list, tier: str | None, toc_max: int) -> tuple[list[int], str]:
    """pages：extract_pdf 的 PageText 列表。返回 (要渲染的页码, 说明文案)。"""
    bad = [p.number for p in pages if not p.ok]
    if len(pages) > toc_max and tier == "T3":
        toc = [p.number for p in pages if any(word in p.text for word in TOC_WORDS)]
        return (toc or [1, 2, 3])[:6], "目录页"
    return bad, "无可靠文字层页"


def render_page(path: Path, number: int, long_side: int = 2200) -> Image.Image:
    """渲染第 number 页（从 1 起），长边约 long_side。"""
    with pymupdf.open(path) as doc:
        page = doc[number - 1]
        zoom = long_side / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_render.py -q`
Expected: `4 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/render.py tests/test_render.py
git commit -F - <<'EOF'
feat: PDF 页选择与渲染

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 7: 命令 preprocess

**Files:**
- Modify: `$SK/config/project.yaml`（追加配置段）
- Create: `$SK/scripts/tangroot/preprocess.py`
- Modify: `$SK/scripts/tangroot/commands.py`（注册）
- Test: `tests/test_preprocess_cmd.py`

**Interfaces:**
- Consumes: `prep.*`（Task 1–5）、`render.*`（Task 6）、`catalog.load/save/cache_get/cache_set/source_path`、`thumbs.make_contact_sheet`、`pdf_text.extract_pdf`。
- Produces: 命令 `preprocess`（退出码 0）。产物：`work/prepared/<file_id>/base.jpg` 与 `thumb.jpg`（PDF 页为 `p-<页码>/base.jpg`）；`work/preprocess_report.yaml`（`{"updated_at": ..., "entries": [报告条目...]}`，条目结构见「约定」）；`work/review/undetermined-sheet-*.jpg`（未定记录缩略拼贴）。函数 `preprocess.process_record(rec, cat, paths, cfg) -> list[dict]`（返回报告条目列表，供测试与驱动共用）；`preprocess.load_report(paths) -> dict`。

- [ ] **Step 1: 追加配置**

`$SK/config/project.yaml` 末尾追加：

```yaml
# 图像预处理：分档阈值与 token 换算系数
preprocess:
  base_long_edge: 2600      # 基准增强图长边上限
  read_long_edge: 1568      # 识读档长边上限
  char_height_target: {handwritten: 36, printed: 24}
  tiles_max: 6
  tile_overlap_ratio: 0.08
  blank_ink_ratio: 0.005
  crop_margin_ratio: 0.015
  deskew_max_degrees: 5
  toc_page_count_max: 200   # 超过此页数且 T3 的 PDF 视为大部头，只渲染目录页
budget:
  token_per_px: 750
  proofread_factor: 1.0     # 校对 = 识读再读一遍
  extraction_factor: 0.3    # 结构化抽取按识读的文本量折算
```

- [ ] **Step 2: 写失败的测试**

`tests/test_preprocess_cmd.py`：

```python
"""命令 preprocess：图片与扫描 PDF 预处理，全零 token。"""
import yaml
from PIL import Image

from tests.helpers import text_page


def _pdf(path, page_texts):
    import pymupdf

    with pymupdf.open() as doc:
        for text in page_texts:
            page = doc.new_page(width=400, height=300)
            if text:
                page.insert_text((40, 80), text[:60], fontsize=10)
    doc.save(path)


def test_图片预处理_产物报告与缓存(cli, tmp_path):
    root = tmp_path / "proj"
    src = root / "src"
    src.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=44).save(src / "手写谱页.jpg")
    r1 = cli("scan", "--src", str(src), "--root", str(root))
    assert r1.returncode == 0, r1.stderr
    r2 = cli("preprocess", "--root", str(root))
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
    _pdf(src / "扫描谱.pdf", ["唐氏族谱 序 " * 10, ""])  # 第 1 页有文字层、第 2 页没有
    cli("scan", "--src", str(src), "--root", str(root))
    r = cli("preprocess", "--root", str(root))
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
    cli("scan", "--src", str(src), "--root", str(root))
    cli("preprocess", "--root", str(root))
    before = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    r = cli("preprocess", "--root", str(root))
    assert r.returncode == 0, r.stderr
    assert "命中缓存 1" in r.stdout
    after = yaml.safe_load((root / "work" / "preprocess_report.yaml").read_text(encoding="utf-8"))
    assert after["entries"] == before["entries"]
```

- [ ] **Step 3: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_preprocess_cmd.py -q`
Expected: FAIL——`invalid choice: 'preprocess'`

- [ ] **Step 4: 写实现**

`$SK/scripts/tangroot/preprocess.py`：

```python
"""命令 preprocess：图片与扫描页预处理——判向、裁边、增强、分档估算，全部零 token。"""
from __future__ import annotations

import shutil
from collections import Counter
from pathlib import Path

import yaml
from PIL import Image

from tangroot import catalog, cli
from tangroot.config import load_config, paths_of
from tangroot.extract.pdf_text import extract_pdf
from tangroot.prep.crop import autocrop
from tangroot.prep.enhance import enhance
from tangroot.prep.metrics import char_height, is_blank, read_plan, save_thumb
from tangroot.prep.normalize import load_rgb
from tangroot.prep.orient import deskew, detect_rotation
from tangroot.render import render_page, select_pages

TIERS = ("T1", "T2", "T3")
MEDIA = ("image", "pdf")
UNDERTERMINED_SHEET_CELLS = 12


def load_report(paths) -> dict:
    file = paths.work / "preprocess_report.yaml"
    if file.exists():
        return yaml.safe_load(file.read_text(encoding="utf-8")) or {"entries": []}
    return {"entries": []}


def save_report(paths, report: dict) -> None:
    report["updated_at"] = catalog.now()
    file = paths.work / "preprocess_report.yaml"
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_name(file.name + ".tmp")
    temp.write_text(yaml.safe_dump(report, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    temp.replace(file)


def _finish(image: Image.Image, rec: dict, entry: dict, out_dir: Path, paths, cfg: dict) -> dict:
    """共同尾段：裁边已完成的基础上增强、度量、存档、估算。返回报告条目。"""
    pre = cfg["preprocess"]
    enhanced = enhance(image)
    if is_blank(enhanced, pre["blank_ink_ratio"]):
        entry["status"] = "blank"
        return entry
    height_px = char_height(enhanced)
    plan = read_plan(enhanced.width, enhanced.height, height_px, cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    enhanced.save(out_dir / "base.jpg", "JPEG", quality=90)
    thumb = save_thumb(enhanced, out_dir / "thumb.jpg", pre.get("thumb_long_edge", 420))
    entry.update({
        "status": "done", "base": base_rel(paths, out_dir / "base.jpg"), "thumb": base_rel(paths, thumb),
        "width": enhanced.width, "height": enhanced.height,
        "char_height_px": round(height_px, 1) if height_px else None,
        "mode": plan["mode"], "tiles": plan["tiles"], "est_tokens": plan["est_tokens"],
    })
    return entry


def base_rel(paths, path: Path) -> str:
    return path.relative_to(paths.root).as_posix()


def _new_entry(rec: dict, page: int | None) -> dict:
    return {
        "id": rec["file_id"] if page is None else f"{rec['file_id']}-p{page}",
        "file_id": rec["file_id"], "page": page, "name": rec["names"][0]["name"],
        "tier": rec["tier"], "category": rec["category"] or "未定",
        "rotation_degrees": 0, "rotation_confidence": "low", "deskew_degrees": 0.0,
        "base": None, "thumb": None, "width": None, "height": None,
        "char_height_px": None, "mode": None, "tiles": 0, "est_tokens": 0,
        "status": "failed", "error": None,
    }


def _pipeline(source, rec: dict, out_dir: Path, paths, cfg: dict, page: int | None) -> dict:
    """单页流水线：source 是图片路径（松散图、成员图）或 PIL 图（PDF 渲染页）。"""
    pre = cfg["preprocess"]
    entry = _new_entry(rec, page)
    try:
        image = load_rgb(source, pre["base_long_edge"]) if isinstance(source, Path) else source
        degrees, confidence = detect_rotation(image)
        entry["rotation_degrees"], entry["rotation_confidence"] = degrees, confidence
        if confidence == "high" and degrees:
            image = image.rotate(-degrees, expand=True, fillcolor=(235, 235, 235))
        image, skew = deskew(image, pre["deskew_max_degrees"])
        entry["deskew_degrees"] = round(skew, 2)
        image = autocrop(image, pre["crop_margin_ratio"])
        return _finish(image, rec, entry, out_dir, paths, cfg)
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
        return entry


def process_record(rec: dict, cat: dict, paths, cfg: dict) -> list[dict]:
    """一条清单记录的预处理。图片一条条目；PDF 只处理 select_pages 选出的页。"""
    pre = cfg["preprocess"]
    source = catalog.source_path(rec, paths)
    if source is None:
        entry = _new_entry(rec, page=None)
        entry["error"] = "找不到源文件"
        return [entry]
    out_dir = paths.prepared / rec["file_id"]
    if rec["media_type"] != "pdf":
        return [_pipeline(source, rec, out_dir, paths, cfg, page=None)]
    pages = extract_pdf(source)
    numbers, _label = select_pages(pages, rec["tier"], pre["toc_page_count_max"])
    return [_pipeline(render_page(source, number, long_side=pre["base_long_edge"]),
                      rec, out_dir / f"p-{number}", paths, cfg, page=number)
            for number in numbers]


def _undetermined_sheets(report: dict, paths) -> int:
    """未定记录的缩略拼贴，供分类补判。"""
    from tangroot.thumbs import make_contact_sheet

    items = []
    for entry in report["entries"]:
        if entry["status"] == "done" and entry["category"] == "未定" and entry["thumb"]:
            thumb = paths.root / entry["thumb"]
            if thumb.exists():
                items.append((len(items) + 1, thumb))
    count = 0
    for index in range(0, len(items), UNDERTERMINED_SHEET_CELLS):
        batch = items[index:index + UNDERTERMINED_SHEET_CELLS]
        target = paths.review / "sheets" / f"undetermined-{index // UNDERTERMINED_SHEET_CELLS + 1:02d}.jpg"
        make_contact_sheet(batch, target)
        count += 1
    return count


def run(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    targets = [r for r in cat["files"] if r["tier"] in TIERS and r["media_type"] in MEDIA]
    report = load_report(paths)
    by_id = {entry["id"]: entry for entry in report["entries"]}
    stats: Counter = Counter()
    for rec in targets:
        if catalog.cache_get(rec, "preprocess").get("status") == "done":
            stats["命中缓存"] += 1
            continue
        entries = process_record(rec, cat, paths, cfg)
        for entry in entries:
            by_id[entry["id"]] = entry
            stats[entry["status"]] += 1
        status = "done" if all(e["status"] != "failed" for e in entries) else "failed"
        error = next((e["error"] for e in entries if e["error"]), None)
        catalog.cache_set(rec, "preprocess", status, entries=len(entries), error=error)
    report["entries"] = list(by_id.values())
    save_report(paths, report)
    catalog.save(cat, paths)
    sheets = _undetermined_sheets(report, paths)
    tokens = sum(entry["est_tokens"] for entry in report["entries"] if entry["status"] == "done")
    print(f"预处理：待处理 {sum(stats['done'] + stats['blank'] + stats['failed'])}，"
          f"命中缓存 {stats['命中缓存']}，空白 {stats['blank']}，失败 {stats['failed']}")
    print(f"  条目 {len(report['entries'])} 条，识读方案估算 token 合计 {tokens}（预算表见 budget 命令）")
    if sheets:
        print(f"  未定拼贴 {sheets} 张：work/review/sheets/undetermined-*.jpg（看完用 review apply 补判）")
    for rec in targets:
        entry = catalog.cache_get(rec, "preprocess")
        if entry.get("status") == "failed":
            print(f"  ！{rec['names'][0]['name']}：{entry.get('error')}")
    return 0


def _add_preprocess(parser) -> None:
    """图像与扫描页预处理：判向、裁边、增强、分档估算，产出基准图与预算依据。零 token。"""
    parser.set_defaults(func=run)


cli.register("preprocess", _add_preprocess)
```

`$SK/scripts/tangroot/commands.py` 追加一行（保留已有导入行不动）：

```python
from tangroot import preprocess  # noqa: F401
```

- [ ] **Step 5: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_preprocess_cmd.py -q`
Expected: `3 passed`

- [ ] **Step 6: 提交**

```bash
git add .claude/skills/tang-root/config/project.yaml .claude/skills/tang-root/scripts/tangroot/preprocess.py .claude/skills/tang-root/scripts/tangroot/commands.py tests/test_preprocess_cmd.py
git commit -F - <<'EOF'
feat: 命令 preprocess——判向裁边增强与分档估算

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 8: 命令 budget

**Files:**
- Create: `$SK/scripts/tangroot/budget.py`
- Modify: `$SK/scripts/tangroot/commands.py`（注册）
- Test: `tests/test_budget_cmd.py`

**Interfaces:**
- Consumes: `preprocess.load_report`、`config.load_config/category_dirs/paths_of`。
- Produces: 命令 `budget`（`budget [--tier T1] [--category zupu] [--max-tokens N]`，退出码 0）。函数 `budget.estimate(entries, cfg) -> dict`（分项 token：`coarse`/`read`/`tiles`/`proofread`/`extraction`/`total` 与页数 `pages`），供测试。

- [ ] **Step 1: 写失败的测试**

`tests/test_budget_cmd.py`：

```python
"""命令 budget：识读预算表。"""
from tangroot.budget import estimate


def _entry(status="done", mode="read", est=1000, tier="T1", category="zupu"):
    return {"id": "x", "file_id": "f-x", "page": None, "name": "x.jpg", "tier": tier,
            "category": category, "status": status, "mode": mode, "tiles": 0,
            "est_tokens": est, "thumb": "work/prepared/f-x/thumb.jpg"}


def test_估算_分项与合计():
    entries = [_entry(est=1200), _entry(est=2400, mode="tiles", tier="T2", category="shiwu"),
               _entry(status="blank"), _entry(est=900, tier="T1", category="zibei")]
    result = estimate(entries, _cfg())
    assert result["read"] == 1200 + 900
    assert result["tiles"] == 2400
    assert result["proofread"] == int((1200 + 900 + 2400) * 1.0)
    assert result["extraction"] == int((1200 + 900 + 2400) * 0.3)
    assert result["pages"] == 3  # 空白页不计
    assert result["total"] > result["read"] + result["tiles"]


def _cfg():
    return {
        "preprocess": {"thumb_long_edge": 420, "read_long_edge": 1568},
        "budget": {"token_per_px": 750, "proofread_factor": 1.0, "extraction_factor": 0.3},
    }


def test_估算_粗筛按十二格一贴():
    entries = [_entry(est=100) for _ in range(25)]
    result = estimate(entries, _cfg())
    assert result["coarse"] == 3 * 1440  # 25 页 → 3 张满贴拼贴
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_budget_cmd.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.budget'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/budget.py`：

```python
"""命令 budget：识读预算表——粗筛、识读、切块、校对、结构化的分项与合计，按层级与类别分组。"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from tangroot import cli
from tangroot.config import category_dirs, load_config, paths_of
from tangroot.preprocess import load_report

COARSE_SHEET_CELLS = 12
COARSE_SHEET_TOKENS = 1440  # 满贴拼贴（1200×900）的估算 token


def estimate(entries: Iterable[dict], cfg: dict) -> dict:
    """分项 token 估算。识读=mode read 的页，切块=mode tiles 的页，二者互斥。"""
    budget = cfg["budget"]
    done = [e for e in entries if e["status"] == "done"]
    read = sum(e["est_tokens"] for e in done if e["mode"] == "read")
    tiles = sum(e["est_tokens"] for e in done if e["mode"] == "tiles")
    sheets = -(-len(done) // COARSE_SHEET_CELLS)
    coarse = sheets * COARSE_SHEET_TOKENS
    recognize = read + tiles
    proofread = round(recognize * budget["proofread_factor"])
    extraction = round(recognize * budget["extraction_factor"])
    return {"pages": len(done), "coarse": coarse, "read": read, "tiles": tiles,
            "proofread": proofread, "extraction": extraction,
            "total": coarse + recognize + proofread + extraction}


def _table(groups: dict, cfg: dict, dirs: dict) -> list[str]:
    budget_cfg = cfg["budget"]
    lines = ["层级 类别 | 页数 | 粗筛 | 识读 | 切块 | 校对 | 结构化 | 合计"]
    order = sorted(groups, key=lambda k: (k[0] or "", k[1] or ""))
    total = defaultdict(int)
    for tier, category in order:
        m = groups[(tier, category)]
        name = next((c["name"] for c in cfg["categories"] if c["id"] == category), category or "未定")
        cells = [tier or "?", name, m["pages"], m["coarse"], m["read"], m["tiles"],
                 m["proofread"], m["extraction"], m["total"]]
        lines.append(" | ".join(str(v) for v in cells))
        for key in ("pages", "coarse", "read", "tiles", "proofread", "extraction", "total"):
            total[key] += m[key]
    lines.append("-" * 60)
    lines.append("全部 | | {pages} | {coarse} | {read} | {tiles} | {proofread} | {extraction} | {total}".format(**total))
    return lines


def run(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    entries = load_report(paths)["entries"]
    if args.tier:
        entries = [e for e in entries if e["tier"] == args.tier]
    if args.category:
        entries = [e for e in entries if e["category"] == args.category]
    groups: dict = defaultdict(lambda: defaultdict(int))
    for entry in entries:
        m = estimate([entry], cfg)
        for key, value in m.items():
            groups[(entry["tier"], entry["category"])][key] += value
    lines = _table(groups, cfg, category_dirs(cfg))
    print("识读预算表（估算，实际以用量为准）：")
    for line in lines:
        print(f"  {line}")
    total = estimate(entries, cfg)["total"]
    if getattr(args, "max_tokens", None) and total > args.max_tokens:
        print(f"  ⚠ 合计估算 {total} 超过软上限 {args.max_tokens}，请缩小范围（--tier / --category）")
    return 0


def _add_budget(parser) -> None:
    """识读预算表：粗筛、识读、切块、校对、结构化的分项与合计。--max-tokens 设软上限。"""
    parser.add_argument("--tier", help="只统计某层级（T1/T2/T3）")
    parser.add_argument("--category", help="只统计某内容类别 id")
    parser.add_argument("--max-tokens", type=int, default=None, help="软上限：合计超限时提示缩小范围")
    parser.set_defaults(func=run)


cli.register("budget", _add_budget)
```

`$SK/scripts/tangroot/commands.py` 追加一行（保留已有导入）：

```python
from tangroot import budget  # noqa: F401
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_budget_cmd.py -q`
Expected: `2 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/budget.py .claude/skills/tang-root/scripts/tangroot/commands.py tests/test_budget_cmd.py
git commit -F - <<'EOF'
feat: 命令 budget——识读预算表

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 9: SKILL.md 规则更新

**Files:**
- Modify: `$SK/SKILL.md`
- Modify: `tests/test_skill_rules.py`

**Interfaces:**
- Consumes: `cli.command_names()`。
- Produces: 规则文本。`tests/test_skill_rules.py` 的 `M1A_COMMANDS` 改名为 `PIPELINE_COMMANDS = {"bootstrap", "scan", "extract-text", "preprocess", "budget", "review", "copy", "cache"}`，两处引用同步改名。

- [ ] **Step 1: 写失败的测试**

`tests/test_skill_rules.py`：把 `M1A_COMMANDS = {"bootstrap", "scan", "extract-text", "review", "copy", "cache"}` 改为：

```python
PIPELINE_COMMANDS = {"bootstrap", "scan", "extract-text", "preprocess", "budget", "review", "copy", "cache"}
```

并把 `test_命令表写全了本阶段的命令` 与 `test_规则与命令行完全一致` 里的 `M1A_COMMANDS` 引用改为 `PIPELINE_COMMANDS`。

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_skill_rules.py -q`
Expected: FAIL——命令表缺 `preprocess`、`budget`

- [ ] **Step 3: 更新 SKILL.md**

`$SK/SKILL.md` 三处修改：

「执行顺序」一节，在第 2 条 `extract-text` 与第 3 条 `review` 之间插入两条，后续序号顺延（3→5、4→6、5→7、6→8）：

```markdown
3. `preprocess`：对 T1～T3 的图片与扫描页做判向、裁边、增强与分档估算（零 token），产出 `work/prepared/` 与 `work/preprocess_report.yaml`；M1a 遗留的未定记录会拼出补判拼贴。
4. `budget`：读预处理报告输出识读预算表；进入识读（M2）之前必须先看预算表并确定范围。
```

「命令」表追加两行（放在 `review` 之前）：

```markdown
| `preprocess` | 图片与扫描页预处理：判向、裁边、增强、分档估算。零 token；重跑命中缓存自动跳过。 |
| `budget` | `budget [--tier T1] [--category zupu] [--max-tokens N]`：识读预算表，分项与合计，超软上限提示缩小范围。 |
```

「后续里程碑」一节整段替换为：

```markdown
## 后续里程碑

M1a（盘点归档与文本文档）与 M1b（图像预处理与预算表）已实施；M2 AI 识读、M3 融合与可信度、M4 产出未实施，各自的规则在对应计划实施时追加到本文件。
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_skill_rules.py -q`
Expected: `4 passed`

- [ ] **Step 5: 全量回归**

Run: `.venv/Scripts/python.exe -I -m pytest tests -q`
Expected: 全部通过（此时为 `122 + 新增` 通过、`2 skipped`）

- [ ] **Step 6: 提交**

```bash
git add .claude/skills/tang-root/SKILL.md tests/test_skill_rules.py
git commit -F - <<'EOF'
docs: SKILL.md 追加 preprocess 与 budget 规则

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 10: 金样本与 token 降低率验收

**Files:**
- Create: `tests/golden/make_golden.py`（生成脚本，随金样本入库）
- Create: `tests/golden/input/`（10 张样本图，缩到长边 ≤ 2000px、JPEG 质量 85）
- Create: `tests/golden/samples.yaml`
- Test: `tests/test_golden.py`

**Interfaces:**
- Consumes: `prep.*` 全流程（Task 1–5）。
- Produces: 金样本集与验收测试。`tests/golden/samples.yaml` 记录每个样本的文件名、来源、内容类型（手写竖排/印刷/歪斜/倒置/表格/地图）、`direct_tokens`（原图直读基线：长边 2000px 的 `宽×高÷750`）。

- [ ] **Step 1: 生成金样本输入**

从清单记录的源文件生成（用脚本一次性做，产物入库）。10 个样本与来源：

| 金样本文件 | 源 | 类型 |
|---|---|---|
| `handwritten-vertical.jpg` | `f-266a3d7d`（1397814842191.jpeg） | 手写竖排横拍 |
| `handwritten-ruled.jpg` | `f-e89187c5`（DSC00350.JPG） | 手写谱文 |
| `printed-preface.jpg` | `f-38977369`（DSC00349.JPG） | 印刷谱序 |
| `printed-table-skew.jpg` | `f-9eb92046`（IMG_20151007_114950.jpg） | 歪斜齿录表格 |
| `printed-upside.jpg` | `f-842c3f69`（IMG_20140508_122942.jpg） | 倒置齿录 |
| `printed-cover-upside.jpg` | `f-1d350501`（IMG_20140508_122719.jpg） | 倒置封面 |
| `printed-luxilu.jpg` | `f-4020d5d3`（1454760955614.jpeg） | 印刷齿录竖排 |
| `map-lingling.jpg` | `f-e749eb20`（20230830110137.png） | 地图 |
| `scan-p3.jpg` | `f-f6868402`（唐氏明宗家谱.pdf 第 3 页渲染） | 扫描 PDF 页 |
| `printed-chart.jpg` | `f-572723b7`（DSC00832.JPG） | 印刷世系图 |

生成脚本存为 `tests/golden/make_golden.py`（一次性工具，随金样本一起入库，便于日后重造）：

```python
"""从清单记录生成金样本输入图：长边 2000px、JPEG 质量 85。在项目根目录运行。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(".claude/skills/tang-root/scripts").resolve()))

import yaml

from tangroot.catalog import load, source_path
from tangroot.config import Paths, find_root
from tangroot.prep.normalize import load_rgb
from tangroot.render import render_page

PICKS = {
    "handwritten-vertical.jpg": ("f-266a3d7d", None),
    "handwritten-ruled.jpg": ("f-e89187c5", None),
    "printed-preface.jpg": ("f-38977369", None),
    "printed-table-skew.jpg": ("f-9eb92046", None),
    "printed-upside.jpg": ("f-842c3f69", None),
    "printed-cover-upside.jpg": ("f-1d350501", None),
    "printed-luxilu.jpg": ("f-4020d5d3", None),
    "map-lingling.jpg": ("f-e749eb20", None),
    "scan-p3.jpg": ("f-f6868402", 3),
    "printed-chart.jpg": ("f-572723b7", None),
}

def main() -> int:
    paths = Paths(find_root())
    cat = load(paths.catalog_yaml)
    out = Path("tests/golden/input")
    out.mkdir(parents=True, exist_ok=True)
    samples = []
    for name, (file_id, page) in PICKS.items():
        rec = next(r for r in cat["files"] if r["file_id"] == file_id)
        src = source_path(rec, paths)
        if page:
            image = render_page(src, page, long_side=2000)
        else:
            image = load_rgb(src, long_side=2000)
        image.save(out / name, "JPEG", quality=85)
        samples.append({"file": name, "file_id": file_id, "page": page})
        print(f"  {name} ← {rec['names'][0]['name']}")
    Path("tests/golden/samples.yaml").write_text(
        yaml.safe_dump({"samples": samples, "direct_long_edge": 2000,
                        "note": "direct_tokens 按长边 2000px 的宽×高÷750 现算，不落盘"},
                       allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"金样本已生成 {len(samples)} 张")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

运行：`.venv/Scripts/python.exe -I tests/golden/make_golden.py`，Expected：`金样本已生成 10 张`。

- [ ] **Step 2: 写失败的测试**

`tests/test_golden.py`：

```python
"""金样本验收：预处理全流程跑通 + 识读档 token 比原图直读低至少 40%（合计口径，read 模式样本）。"""
from pathlib import Path

import pytest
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
        "char_height_target": {"handwritten": 36, "printed": 24},
        "tiles_max": 6, "tile_overlap_ratio": 0.08,
        "blank_ink_ratio": 0.005, "crop_margin_ratio": 0.015, "deskew_max_degrees": 5,
    },
    "budget": {"token_per_px": 750},
}


def _pipeline(path: Path) -> dict:
    """与 preprocess 命令一致的单图流水线。"""
    image = load_rgb(path, CFG["preprocess"]["base_long_edge"])
    degrees, confidence = detect_rotation(image)
    if confidence == "high" and degrees:
        image = image.rotate(-degrees, expand=True, fillcolor=(235, 235, 235))
    image, _skew = deskew(image, CFG["preprocess"]["deskew_max_degrees"])
    image = autocrop(image, CFG["preprocess"]["crop_margin_ratio"])
    assert not is_blank(enhance(image)), f"{path.name} 被判空白？"
    height_px = char_height(enhance(image))
    plan = read_plan(image.width, image.height, height_px, CFG)
    return {"plan": plan, "char_height": height_px, "width": image.width, "height": image.height}


def test_金样本全流程产出方案():
    samples = yaml.safe_load((GOLDEN / "samples.yaml").read_text(encoding="utf-8"))["samples"]
    assert len(samples) >= 10
    for sample in samples:
        result = _pipeline(GOLDEN / "input" / sample["file"])
        assert result["plan"]["est_tokens"] > 0, sample["file"]


def test_识读档token比直读低百分之四十_合计口径():
    samples = yaml.safe_load((GOLDEN / "samples.yaml").read_text(encoding="utf-8"))["samples"]
    direct = read_total = 0
    for sample in samples:
        path = GOLDEN / "input" / sample["file"]
        with load_rgb(path) as image:
            direct += round(image.width * image.height / 750)  # 原图直读：模型侧长边 2000
        result = _pipeline(path)
        if result["plan"]["mode"] == "read":
            read_total += result["plan"]["est_tokens"]
        else:  # 密页切条带是为「读得清」付费，不参与降低率；但字高必须达标
            assert result["char_height"] and result["char_height"] >= 24, sample["file"]
    assert read_total > 0
    reduction = 1 - read_total / direct
    assert reduction >= 0.40, f"token 降低率 {reduction:.0%} 未达 40%"
```

- [ ] **Step 3: 运行测试，观察结果**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_golden.py -q`
Expected: 首个测试通过；降低率测试可能不达标（40% 是规格验收线）——不达标时按诊断调参（优先查：`base_long_edge` 是否把样本放大、裁边是否生效、`read_long_edge` 缩放是否过松），每次调参重跑，直到达标。参数只允许动 `CFG` 与 `project.yaml` 的阈值，不许改判定逻辑放水。

- [ ] **Step 4: 提交**

```bash
git add tests/golden tests/test_golden.py .claude/skills/tang-root/config/project.yaml
git commit -F - <<'EOF'
test: 金样本与 token 降低率验收

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 11: 真实数据全量预处理、预算表与收尾（主会话亲自执行）

**Files:**
- Modify（仅当实际行为与计划有出入时）: 对应脚本
- 产出：`work/prepared/`、`work/preprocess_report.yaml`、`work/review/sheets/undetermined-*.jpg`（不入库）

**Interfaces:**
- Consumes: 全部命令。

- [ ] **Step 1: 全量测试与语法检查**

Run: `.venv/Scripts/python.exe -I -m pytest tests -q`、`.venv/Scripts/python.exe -I -m compileall -q .claude/skills/tang-root/scripts/tangroot`
Expected: 全部通过、无输出。

- [ ] **Step 2: 全量预处理**

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py preprocess`
Expected: 退出码 0；`失败` 为 0 或逐条列出（报「找不到源文件」的记录要在汇报里点名）；未定拼贴 ≥ 1 张。全量耗时可能 20～60 分钟，用后台方式运行。

- [ ] **Step 3: 预算表**

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py budget`，以及 `budget --tier T1`
Expected: 表格含分项与合计；记下 T1 与全部合计，供 M2 范围决策。

- [ ] **Step 4: 未定记录补判**

用 Read 看 `work/review/sheets/undetermined-*.jpg` 与 `to_classify.json`（`review prepare` 会重新生成待复核清单——注意：M1b 不改变分类判定，未定记录 M1a 已裁决过 `needs_ai=False`，不会出现在待复核里；补判走 `review apply --by ai` 的正常判定流程：写 decisions 文件逐条给类别，或维持未定）。有把握的补判落盘，拿不准的维持未定并写进汇报。

- [ ] **Step 5: 幂等验证**

重跑 `preprocess`：Expected `命中缓存` 等于全部记录数、`待处理 0`；`git status --short` 无非预期变化。

- [ ] **Step 6: 提交与汇报**

Run: `.venv/Scripts/python.exe -I -m pytest tests -q`
Expected: 全部通过。

```bash
git add docs/superpowers/plans/2026-12-30-m1b-image-preprocess.md
git commit -F - <<'EOF'
docs: M1b 实施计划回写实现修正

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

按铁律 9 向用户汇报：预处理条目数、空白页数、失败项、判向不可靠数、估算 token 与预算表（T1 与全部）、未定补判结果、测试结果。M2 识读范围（core/related/all）按预算表给出推荐，等用户确认后进入 M2 计划。

---

## Self-Review 记录

- 规格覆盖：阶段 2 的 6 个预处理步骤（规范化 Task 1、方向矫正 Task 2、裁边 Task 3、增强 Task 4、分档 Task 5、过滤与拼贴 Task 1/7）、PDF 规则（Task 6/7）、T3 大部头目录页（Task 6）、报告与产物（Task 7）、token 估算与预算表（Task 5/8）、金样本验收（Task 10）、SKILL.md 规则（Task 9）——全部有对应任务。
- 类型一致性：`detect_rotation` 返回 `(度数, 置信度)`；`read_plan` 返回 dict 键在 Task 5/7/8/10 间一致（`mode`/`est_tokens`/`tiles`）；报告条目字段在「约定」与 Task 7/8 一致；`estimate()` 在 Task 8 的测试与实现签名一致。
- 占位符：无（Task 5/7/10 初稿中的占位行与残句已全部改为最终代码）。
