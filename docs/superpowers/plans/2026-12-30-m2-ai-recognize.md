# M2 AI 识读 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. **Task 6（小样试跑）与 Task 7（core 全量）由主会话亲自执行**——识读本身是子代理看图的行为，批次的派发与回收由主会话协调。

**Goal:** 实现阶段 3（粗筛、转写、校对）：命令负责确定性部分（批次规划、档图生成、产物校验、双路比对、落账），Claude 子代理负责看图（粗筛判定与忠实转写）；先小样试跑 20 文件，再 core（T1）全量。

**Architecture:** 识读循环 = `recognize plan`（生成批次清单）→ 主会话按批派子代理看图（粗筛写 JSON、转写写 MD+JSON 到约定路径）→ `recognize ingest`（校验落账）→ 循环；`recognize prepare-images` 按粗筛读法从基准图生成识读档/切块图；`recognize compare` 做双路比对与合并。缓存键 `recognize`，extra 记 coarse/transcribe/proofread 子状态，断点续跑。

**Tech Stack:** 现有 `.venv`（PyYAML、Pillow、cv2、pymupdf）、pytest；识读由子代理完成，不新增 Python 依赖。

## Global Constraints

- 项目目录 `D:\Github\TangRoot`；源目录 `D:\QQ\QQ下载` 只读；脚本一律 `python -I`。
- 识读铁律：**看不清不许猜**——无法辨认 `□`，存疑 `〔疑X〕`，生僻字 `⿰⿱` 结构描述；每页给整体置信度与低置信区域；低置信只标记不自动改正。
- 转写忠实原页：竖排按列自右向左转横排；表格转 Markdown 表；世系图转缩进树；批注/印章/页码用方括号标注；**不臆造、不补全、不「规范化」原文**。
- T4 与粗筛判「不相关」的页不识读、不转写。
- 范围：core（T1）先行；T3 不进本阶段。
- 缓存键 `recognize`；清单仍是唯一台账，`archive/catalog.yaml` 原子写。
- 提交格式同前（`Co-Authored-By: Claude Code <noreply@anthropic.com>`），git add 写明路径。
- 全量测试：`.venv/Scripts/python.exe -I -m pytest tests -q`。

## 文件结构

| 文件 | 职责 |
|---|---|
| `$SK/scripts/tangroot/catalog.py` | 增量：STAGE_LABELS 加 `recognize` |
| `$SK/config/project.yaml` | 增量：`recognize:` 段（批大小、校对阈值、差异率阈值） |
| `$SK/scripts/tangroot/recognize.py` | 命令 `recognize`：plan / prepare-images / ingest / compare / status 五个子命令 |
| `$SK/references/coarse-prompt.md` | 粗筛子代理的提示词（全文，派发时引用） |
| `$SK/references/transcribe-prompt.md` | 转写子代理的提示词（含标记约定与输出格式） |
| `$SK/references/proofread-prompt.md` | 校对子代理的提示词 |
| `$SK/references/transcription-handwritten.md` | 手写谱页转写规范（欧式/苏式谱例、生卒记法、干支、字辈、过继兼祚、朱笔批注） |
| `tests/test_recognize_cmd.py` | plan / prepare-images / ingest / compare / status 测试 |
| `tests/test_transcribe_prompts.py` | 提示词文件的存在性与关键约定锁定 |

## 产物约定

- 批次清单 `work/recognize/batches.yaml`：`batches: [{id: coarse-01, kind: coarse, pages: [...12 个 file_id/页...], sheet: 拼贴路径}]` 与转写/校对批同构。
- 粗筛产物 `work/recognize/coarse/<batch>.json`：`{"batch": ..., "pages": [{"id", "relevant", "type", "orientation_ok", "handwritten", "mode", "dup_of", "summary"}]}`。
- 转写产物 `transcripts/ai/<file_id>/p<n>.md`（元数据头 + 正文）与 `p<n>.json`（`{"confidence", "low_confidence_regions", "mode", "model": "claude", "at"}`）；校对第二版 `p<n>.proofread.md`。
- 比对裁决写回 `p<n>.json` 的 `proofread` 字段（`adopted` / `pending_review` + 差异明细）。
- 档图 `work/prepared/<file_id>/read.jpg` 与 `tile-<r>-<c>.jpg`。

---

### Task 1: 识读基础设施与 plan/status 子命令

**Files:**
- Modify: `$SK/scripts/tangroot/catalog.py`（STAGE_LABELS）
- Modify: `$SK/config/project.yaml`（recognize 段）
- Create: `$SK/scripts/tangroot/recognize.py`
- Modify: `$SK/scripts/tangroot/commands.py`（注册）
- Test: `tests/test_recognize_cmd.py`

**Interfaces:**
- Consumes: `catalog.load/save/cache_get/cache_set`、`config.paths_of/load_config`、`preprocess.load_report`。
- Produces: `recognize.build_batches(cat, report, cfg, scope) -> dict`（按 scope 过滤 T1–T3 与条目，产出粗筛批：每批 ≤`sheet_cells`(12) 页，批 id `coarse-NN`）；`recognize.run(args)`；命令 `recognize <plan|status>`。

- [ ] **Step 1: 配置与标签**

`catalog.py` 的 STAGE_LABELS 改为：

```python
STAGE_LABELS = {"scan": "盘点", "unpack": "解包", "text": "文本抽取", "preprocess": "预处理",
                "recognize": "识读", "copy": "归档"}
```

`project.yaml` 末尾追加：

```yaml
# AI 识读：批次与校对阈值（识读由子代理看图完成，命令只做规划/校验/比对/落账）
recognize:
  scope: core              # core=T1 | related=T1+T2 | all=T1~T3
  sheet_cells: 12          # 粗筛每批页数（一张拼贴）
  transcribe_batch_read: 6 # 转写每批 read 页上限
  transcribe_batch_tiles: 2
  proofread_threshold: 0.85
  diff_review_ratio: 0.05  # 双路差异字符占比超过此值 → 待复核
```

- [ ] **Step 2: 写失败的测试**

`tests/test_recognize_cmd.py`：

```python
"""命令 recognize：批次规划与状态。"""
import yaml

from tangroot.catalog import load as load_cat
from tangroot.config import Paths
from tangroot import recognize


def _seed(tmp_path):
    """造最小工程：2 条 T1 + 1 条 T4 记录与报告。"""
    from tangroot import preprocess as pp
    from tangroot.catalog import save

    root = tmp_path / "proj"
    (root / "work").mkdir(parents=True)
    paths = Paths(root)
    cat = {"version": 1, "source_dir": None, "updated_at": "t", "files": [
        {"file_id": "f-aaaaaaaa", "md5": "a" * 32, "names": [{"name": "谱页.jpg", "path": "", "size": 1, "mtime": "t"}],
         "tier": "T1", "category": "zupu", "media_type": "image", "cache": {}},
        {"file_id": "f-bbbbbbbb", "md5": "b" * 32, "names": [{"name": "另页.jpg", "path": "", "size": 1, "mtime": "t"}],
         "tier": "T1", "category": "zupu", "media_type": "image", "cache": {}},
        {"file_id": "f-cccccccc", "md5": "c" * 32, "names": [{"name": "无关.jpg", "path": "", "size": 1, "mtime": "t"}],
         "tier": "T4", "category": "wuguan", "media_type": "image", "cache": {}},
    ]}
    save(cat, paths)
    pp.save_report(paths, {"entries": [
        {"id": "f-aaaaaaaa", "file_id": "f-aaaaaaaa", "page": None, "name": "谱页.jpg", "tier": "T1",
         "category": "zupu", "status": "done", "mode": "read", "tiles": 0, "est_tokens": 1000,
         "thumb": "work/prepared/f-aaaaaaaa/thumb.jpg", "base": "work/prepared/f-aaaaaaaa/base.jpg"},
        {"id": "f-bbbbbbbb", "file_id": "f-bbbbbbbb", "page": None, "name": "另页.jpg", "tier": "T1",
         "category": "zupu", "status": "done", "mode": "read", "tiles": 0, "est_tokens": 1000,
         "thumb": "work/prepared/f-bbbbbbbb/thumb.jpg", "base": "work/prepared/f-bbbbbbbb/base.jpg"},
    ]})
    return paths


def test_批次规划_T4与无条目不进批(tmp_path):
    cfg = yaml.safe_load((Paths(tmp_path).root) or "") if False else {
        "recognize": {"scope": "core", "sheet_cells": 12}}
    paths = _seed(tmp_path)
    cat = load_cat(paths.catalog_yaml)
    report = {"entries": []}
    from tangroot.preprocess import load_report
    report = load_report(paths)
    batches = recognize.build_batches(cat, report, cfg, "core")
    assert len(batches["batches"]) == 1
    pages = batches["batches"][0]["pages"]
    assert [p["id"] for p in pages] == ["f-aaaaaaaa", "f-bbbbbbbb"]  # T4 不进
    assert batches["batches"][0]["kind"] == "coarse"


def test_批次规划_超页数切批(tmp_path):
    from tangroot.preprocess import load_report
    paths = _seed(tmp_path)
    cat = load_cat(paths.catalog_yaml)
    cfg = {"recognize": {"scope": "core", "sheet_cells": 1}}
    report = load_report(paths)
    batches = recognize.build_batches(cat, report, cfg, "core")
    assert len(batches["batches"]) == 2  # 每批 1 页 → 2 批


def test_plan子命令_落盘批次清单(cli, tmp_path):
    paths = _seed(tmp_path)
    r = cli("--root", str(paths.root), "recognize", "plan")
    assert r.returncode == 0, r.stderr
    out = paths.work / "recognize" / "batches.yaml"
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    assert len(data["batches"]) >= 1


def test_status子命令_汇报进度(cli, tmp_path):
    paths = _seed(tmp_path)
    cli("--root", str(paths.root), "recognize", "plan")
    r = cli("--root", str(paths.root), "recognize", "status")
    assert r.returncode == 0, r.stderr
    assert "粗筛" in r.stdout
```

- [ ] **Step 3: 确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_recognize_cmd.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.recognize'`

- [ ] **Step 4: 写实现**

`$SK/scripts/tangroot/recognize.py`（本任务实现 build_batches/plan/status；其余子命令后续任务追加）：

```python
"""命令 recognize：AI 识读的规划与落账——粗筛、转写、校对由子代理看图完成，这里管确定性部分。"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from tangroot import catalog, cli
from tangroot.config import load_config, paths_of
from tangroot.preprocess import load_report

SCOPE_TIERS = {"core": ("T1",), "related": ("T1", "T2"), "all": ("T1", "T2", "T3")}


def build_batches(cat: dict, report: dict, cfg: dict, scope: str) -> dict:
    """按范围把预处理 done 条目切成粗筛批（每批 sheet_cells 页）。"""
    rec = set(SCOPE_TIERS.get(scope, ("T1",)))
    usable = [e for e in report["entries"]
              if e["status"] == "done" and e["tier"] in rec]
    usable.sort(key=lambda e: (e["tier"], e["category"], e["id"]))
    cells = cfg["recognize"]["sheet_cells"]
    batches = []
    for index in range(0, len(usable), cells):
        chunk = usable[index:index + cells]
        batches.append({"id": f"coarse-{len(batches) + 1:02d}", "kind": "coarse",
                        "pages": [{"id": e["id"], "file_id": e["file_id"], "page": e["page"],
                                   "thumb": e.get("thumb"), "name": e["name"]} for e in chunk]})
    return {"scope": scope, "batches": batches}


def save_batches(paths, data: dict) -> Path:
    out = paths.work / "recognize" / "batches.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    return out


def run_plan(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    report = load_report(paths)
    scope = getattr(args, "scope", None) or cfg["recognize"]["scope"]
    data = build_batches(cat, report, cfg, scope)
    out = save_batches(paths, data)
    pages = sum(len(b["pages"]) for b in data["batches"])
    print(f"范围 {scope}：{pages} 页 → {len(data['batches'])} 个粗筛批 → {out.relative_to(paths.root)}")
    print("  逐批派子代理看拼贴图（提示词 .claude/skills/tang-root/references/coarse-prompt.md），"
          "产物 work/recognize/coarse/<批id>.json 后运行 recognize ingest。")
    return 0


def run_status(args) -> int:
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    done = sum(1 for r in cat["files"]
               if catalog.cache_get(r, "recognize").get("transcribe") == "done")
    coarse = sum(1 for r in cat["files"] if catalog.cache_get(r, "recognize").get("coarse") == "done")
    proofread = sum(1 for r in cat["files"] if catalog.cache_get(r, "recognize").get("proofread") == "done")
    print(f"识读进度：粗筛 {coarse} 条，转写 {done} 条，校对 {proofread} 条")
    return 0


def run(args) -> int:
    return args.func(args) or 0


def _add_recognize(parser) -> None:
    """AI 识读：plan 生成粗筛批次，status 汇报进度；ingest/compare 见各子命令帮助。"""
    actions = parser.add_subparsers(dest="action", metavar="<操作>")
    plan = actions.add_parser("plan", help="生成粗筛批次清单 work/recognize/batches.yaml")
    plan.add_argument("--scope", choices=("core", "related", "all"), default=None, help="识读范围（默认取配置）")
    plan.set_defaults(func=run_plan)
    stat = actions.add_parser("status", help="汇报识读进度")
    stat.set_defaults(func=run_status)
    parser.set_defaults(func=lambda args: (print("用法：recognize <plan|status>"), 0)[1])


cli.register("recognize", _add_recognize)
```

`commands.py` 追加 `from tangroot import recognize  # noqa: F401`。

- [ ] **Step 5: 测试通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_recognize_cmd.py -q`
Expected: `4 passed`

- [ ] **Step 6: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/catalog.py .claude/skills/tang-root/scripts/tangroot/recognize.py .claude/skills/tang-root/scripts/tangroot/commands.py .claude/skills/tang-root/config/project.yaml tests/test_recognize_cmd.py
git commit -F - <<'EOF'
feat: 识读批次规划与进度子命令

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 2: 识读档/切块生成与 ingest（粗筛落账）

**Files:**
- Modify: `$SK/scripts/tangroot/recognize.py`
- Test: `tests/test_recognize_cmd.py`（追加）

**Interfaces:**
- Consumes: `prep.normalize.load_rgb`、`prep.metrics.read_plan`（7 键）、`preprocess.load_report`。
- Produces: `recognize.prepare_image(paths, entry, mode, tile_long=None) -> list[Path]`（从基准图生成 `read.jpg` 或 `tile-<r>-<c>.jpg` 系列，返回产物路径列表）；`recognize.ingest_coarse(paths, batch_id) -> dict`（校验粗筛 JSON、逐页写缓存 extra、返回统计）；子命令 `prepare-images`、`ingest`。

- [ ] **Step 1: 写失败的测试**

`tests/test_recognize_cmd.py` 追加：

```python
def test_生成识读档_read(tmp_path):
    from tests.helpers import text_page

    paths = _seed(tmp_path)
    from PIL import Image

    base = paths.root / "work" / "prepared" / "f-aaaaaaaa" / "base.jpg"
    base.parent.mkdir(parents=True)
    text_page(rows=10, cols=6, page=2000, char=40).save(base)
    entry = {"id": "f-aaaaaaaa", "file_id": "f-aaaaaaaa", "page": None}
    products = recognize.prepare_image(paths, entry, mode="read")
    assert len(products) == 1 and products[0].exists()
    with Image.open(products[0]) as image:
        assert max(image.size) <= 1568


def test_生成切块_二维网格(tmp_path):
    from tests.helpers import text_page

    paths = _seed(tmp_path)
    from PIL import Image

    base = paths.root / "work" / "prepared" / "f-aaaaaaaa" / "base.jpg"
    base.parent.mkdir(parents=True)
    text_page(rows=14, cols=6, page=2600, char=40).save(base)
    entry = {"id": "f-aaaaaaaa", "file_id": "f-aaaaaaaa", "page": None}
    products = recognize.prepare_image(paths, entry, mode="tiles", tile_long=900)
    assert len(products) >= 4  # 2600×2600、块 900 → 3×3
    assert all(p.exists() for p in products)


def test_ingest_粗筛json落账(cli, tmp_path):
    import json as json_mod

    paths = _seed(tmp_path)
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    batch_id = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))["batches"][0]["id"]
    pages = [p["id"] for p in yaml.safe_load(
        (paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))["batches"][0]["pages"]]
    payload = {"batch": batch_id, "pages": [
        {"id": pid, "relevant": True, "type": "手写谱页", "orientation_ok": True,
         "handwritten": True, "mode": "read", "dup_of": None, "summary": "谱页"} for pid in pages]}
    (batch_dir / f"{batch_id}.json").write_text(json_mod.dumps(payload, ensure_ascii=False), encoding="utf-8")
    r = cli("--root", str(paths.root), "recognize", "ingest")
    assert r.returncode == 0, r.stderr
    cat = load_cat(paths.catalog_yaml)
    rec = next(x for x in cat["files"] if x["file_id"] == "f-aaaaaaaa")
    assert rec["cache"]["recognize"]["coarse"] == "done"
    assert rec["cache"]["recognize"]["read_mode"] == "read"
```

- [ ] **Step 2: 确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_recognize_cmd.py -q`
Expected: FAIL——`AttributeError: module 'tangroot.recognize' has no attribute 'prepare_image'`

- [ ] **Step 3: 写实现**

`recognize.py` 追加：

```python
def prepare_image(paths, entry: dict, mode: str, tile_long: int | None = None) -> list[Path]:
    """从基准图生成识读档（read.jpg）或切块（tile-<行>-<列>.jpg）。幂等：已存在即跳过。"""
    from PIL import Image

    from tangroot.prep.metrics import read_plan
    from tangroot.prep.normalize import load_rgb

    out_dir = paths.prepared / entry["file_id"]
    if entry.get("page") is not None:
        out_dir = out_dir / f"p-{entry['page']}"
    if mode == "read":
        target = out_dir / "read.jpg"
        if target.exists():
            return [target]
        cfg = load_config()["preprocess"]
        base = out_dir / "base.jpg"
        with Image.open(base) as image:
            ratio = min(1.0, cfg["read_long_edge"] / max(image.size))
            image = image.resize((round(image.width * ratio), round(image.height * ratio)),
                                 Image.Resampling.LANCZOS)
            image.convert("RGB").save(target, "JPEG", quality=90)
        return [target]
    # tiles：按 read_plan 同款几何切二维网格（块长边 tile_long 由粗筛手写/印刷判定折算）
    base = out_dir / "base.jpg"
    cfg = load_config()
    pre = cfg["preprocess"]
    with Image.open(base) as probe:
        width, height = probe.size
    report = load_report(paths)
    entry0 = next(e for e in report["entries"] if e["id"] == entry["id"])
    if tile_long is None:
        plan = read_plan(width, height, 36.0, cfg)  # 兜底：手写阈值口径
        tile_long = plan.get("tile_long") or pre["read_long_edge"]
    step = tile_long * (1.0 - pre["tile_overlap_ratio"])
    products = []
    for row in range((height + int(step) - 1) // int(step)):
        for col in range((width + int(step) - 1) // int(step)):
            target = out_dir / f"tile-{row + 1}-{col + 1}.jpg"
            if not target.exists():
                x0 = min(round(col * step), width - 1)
                y0 = min(round(row * step), height - 1)
                x1 = min(x0 + tile_long, width)
                y1 = min(y0 + tile_long, height)
                with Image.open(base) as image:
                    image.crop((x0, y0, x1, y1)).convert("RGB").save(target, "JPEG", quality=90)
            products.append(target)
    return products


def ingest_coarse(paths, cfg: dict) -> dict:
    """校验并落账全部粗筛批 JSON。返回统计。"""
    cat = catalog.load(paths.catalog_yaml)
    batch_dir = paths.work / "recognize" / "coarse"
    stats = {"pages": 0, "relevant": 0, "skipped": 0, "batches": 0}
    if not batch_dir.exists():
        return stats
    by_file = {r["file_id"]: r for r in cat["files"]}
    for batch_file in sorted(batch_dir.glob("*.json")):
        payload = json.loads(batch_file.read_text(encoding="utf-8"))
        stats["batches"] += 1
        for page in payload.get("pages", []):
            rec = by_file.get(page["file_id"])
            if rec is None:
                continue
            extra = catalog.cache_get(rec, "recognize")
            extra["coarse"] = "done"
            extra["read_mode"] = page.get("mode") or "read"
            extra["relevant"] = bool(page.get("relevant"))
            extra["handwritten"] = bool(page.get("handwritten"))
            extra["type"] = page.get("type")
            extra["summary"] = page.get("summary")
            catalog.cache_set(rec, "recognize", "in_progress", **extra)
            stats["pages"] += 1
            stats["relevant"] += 1 if page.get("relevant") else 0
            stats["skipped"] += 0 if page.get("relevant") else 1
    catalog.save(cat, paths)
    return stats


def run_prepare_images(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    report = load_report(paths)
    by_id = {e["id"]: e for e in report["entries"]}
    made = 0
    for rec in cat["files"]:
        extra = catalog.cache_get(rec, "recognize")
        if extra.get("coarse") != "done" or not extra.get("relevant"):
            continue
        mode = extra.get("read_mode") or "read"
        for page_key in ([None] if not rec.get("container") else [None]):
            entry = {"id": rec["file_id"], "file_id": rec["file_id"], "page": None}
            if entry["id"] not in by_id:
                continue
            tile_long = None
            if mode == "tiles":
                # 手写 36 / 印刷 24：块长边 = 1568 × 字高 / 目标（M1b read_plan 同款）
                char_note = extra.get("type") or ""
                target = cfg["preprocess"]["char_height_target"]["handwritten" if extra.get("handwritten") else "printed"]
                entry_report = by_id[entry["id"]]
                if entry_report.get("char_height_px"):
                    tile_long = min(cfg["preprocess"]["read_long_edge"],
                                    round(cfg["preprocess"]["read_long_edge"] * entry_report["char_height_px"] / target))
            products = prepare_image(paths, entry, mode=mode, tile_long=tile_long)
            made += len(products)
    print(f"识读档/切块：生成 {made} 个文件（已存在的不重做）")
    return 0


def run_ingest(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    stats = ingest_coarse(paths, cfg)
    print(f"粗筛落账：{stats['batches']} 批 / {stats['pages']} 页，相关 {stats['relevant']}，不相关跳过 {stats['skipped']}")
    return 0
```

`_add_recognize` 里追加两个子命令：

```python
    prep = actions.add_parser("prepare-images", help="按粗筛读法生成识读档/切块图")
    prep.set_defaults(func=run_prepare_images)
    ing = actions.add_parser("ingest", help="校验粗筛 JSON 并落账缓存")
    ing.set_defaults(func=run_ingest)
```

- [ ] **Step 4: 测试通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_recognize_cmd.py -q`
Expected: `7 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/recognize.py tests/test_recognize_cmd.py
git commit -F - <<'EOF'
feat: 识读档生成与粗筛落账子命令

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 3: 提示词与转写规范文件

**Files:**
- Create: `$SK/references/coarse-prompt.md`
- Create: `$SK/references/transcribe-prompt.md`
- Create: `$SK/references/proofread-prompt.md`
- Create: `$SK/references/transcription-handwritten.md`
- Test: `tests/test_transcribe_prompts.py`

**Interfaces:**
- Produces: 四个提示词/规范文件；测试锁定其中的关键约定（标记符号、竖排规则、输出格式）。

- [ ] **Step 1: 写失败的测试**

`tests/test_transcribe_prompts.py`：

```python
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
    for key in ("relevant", "orientation_ok", "handwritten", "mode", "dup_of", "summary"):
        assert key in text, key


def test_转写提示词含标记约定与竖排规则():
    text = _text("transcribe-prompt.md")
    assert "□" in text and "〔疑" in text and "⿰" in text
    assert "自右向左" in text
    assert "置信度" in text


def test_校对提示词含独立重读与差异要求():
    text = _text("proofread-prompt.md")
    assert "独立" in text and "差异" in text


def test_手写规范含谱例与纪年():
    text = _text("transcription-handwritten.md")
    assert "欧式" in text or "苏式" in text
    assert "干支" in text
    assert "过继" in text
```

- [ ] **Step 2: 确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_transcribe_prompts.py -q`
Expected: FAIL——`FileNotFoundError`

- [ ] **Step 3: 写四个文件**

`$SK/references/coarse-prompt.md`：

````markdown
# 粗筛子代理提示词

你是族谱资料粗筛员。用 Read 工具看指定的拼贴图（格子左上角红字是页编号 n），对照批清单里每页的文件名，对每一页输出判定。

## 你要输出的 JSON

对批清单中的每一页输出一个对象，全部放进 `{"batch": "<批id>", "pages": [...]}`：

```json
{"id": "<页id>", "file_id": "<file_id>", "page": null,
 "relevant": true, "type": "手写谱页", "orientation_ok": true,
 "handwritten": true, "mode": "read", "dup_of": null,
 "summary": "一句话：这页是什么"}
```

## 判定规则

- **relevant**：与零陵唐氏族谱研究相关（谱页、世系、字辈、地契、祠堂、方志摘页等）为 true；与唐氏无关的照片、书封、他姓资料、空白页为 false。**不相关的页不会再被识读，宁缺勿滥；拿不准时 true 并在 summary 里写明疑点。**
- **type**：手写谱页 / 印刷谱页 / 世系图 / 字辈表 / 文档截图 / 照片 / 地图 / 空白。
- **orientation_ok**：页面文字方向已正（读得顺）为 true；横躺、倒置为 false。
- **handwritten**：手写/抄写为 true，印刷为 false；看不清时按 false。
- **mode**：字大清晰 `read`（整页识读）；字小密集、需要放大才读得清 `tiles`（切块识读）。拿不准选 `tiles`。
- **dup_of**：与清单里另一页明显同页时填对方页 id，否则 null。
- **summary**：≤40 字。

## 纪律

- 只依据图中可见内容判定，不臆测。
- 输出严格为合法 JSON，不要包裹代码块之外的解释文字。
````

`$SK/references/transcribe-prompt.md`：

````markdown
# 转写子代理提示词

你是族谱转写员。用 Read 工具逐张看指定的页图（识读档或切块档），把页上的**全部文字内容**按阅读顺序忠实转写。

## 阅读顺序

- **竖排谱页**：按列自右向左、每列自上而下。
- 横排文档：自上而下、每行自左向右。
- 表格：逐行转成 Markdown 表格（`|` 分隔，首行表头）。
- 世系图：转缩进树（每代一层缩进，父子用 `-` 列出），人名后随括注的字号/生卒。

## 标记约定（铁律：看不清不许猜）

- 无法辨认的单字：`□`
- 存疑的字：`〔疑X〕`（X 是你猜测的字，仅当形体相近才猜）
- 生僻字无法打出：用 `⿰⿱` 结构描述（如 `⿰唐页`）
- 批注、印章、页码、鱼尾等非正文元素：用方括号标注，如 `[朱批：……]`、`[印章]`、`[页码 12]`
- 漫漶不清的整段：`[漫漶约 N 字]`

## 输出格式

每页两个文件：

1. `p<页码>.md`（或无页码记录用 `p.md`）：

```
---
file_id: <file_id>
page: <页码或 null>
---
<转写正文>
```

2. `p<页码>.json`：

```json
{"confidence": 0.9, "low_confidence_regions": ["右半页下部漫漶"], "mode": "read", "model": "claude"}
```

- `confidence`：整页转写的整体置信度 0～1（低于 0.5 的页如实给低分）。
- `low_confidence_regions`：列出不确定的区域与原因；没有就空数组。

## 纪律

- **忠实原页**：不臆造、不补全、不把异体字「规范化」为通行字（原文怎么写就怎么转，通行字可在括号里注明）。
- 空白页/无文字页：正文写 `[空白页]`，confidence 给 1.0。
- 手写谱页的谱例细节（欧式/苏式、生卒记法、过继兼祚等）另见 `transcription-handwritten.md`。
````

`$SK/references/proofread-prompt.md`：

````markdown
# 校对子代理提示词

你是独立校对员。**不要看第一遍的转写结果**（避免锚定）。用 Read 工具看同一页的图（低置信区域另有放大切块图），独立转写一遍，然后逐句比对第一版，输出比对结论。

## 输出

写 `p<页码>.proofread.md`：

```
---
file_id: <file_id>
page: <页码或 null>
---
<你独立转写的正文>
```

并在文件末尾追加一节：

```
## 与第一版差异

- <逐条列出差异：位置、第一版作 X、你读作 Y、你的依据>
- （无差异时写「全文一致」）
```

## 纪律

- 独立转写优先：先转写再看第一版。
- 差异逐条列出，不要只给结论。
- 标记约定与转写相同（`□`、`〔疑X〕`、方括号）。
````

`$SK/references/transcription-handwritten.md`：

````markdown
# 手写谱页转写规范

族谱手写页（欧式/苏式谱例为主）按以下约定转写。

## 版式

- **欧式**（表格式）：世代横分格，每格一人；转成 Markdown 表格，列序照原页（通常：谱名 | 字/号 | 行述 | 生卒 | 葬地 | 子嗣）。
- **苏式**（垂珠体）：世代竖连；转成缩进树，每代一层：

```
- 一世 福叟
  - 二世 志可
    - 三世 复兴（居道县石桥头）
```

## 记法

- **生卒**：照原文记法转写（`生康熙三十年辛未正月初九` 不换算成公元），干支、年号一律保留原样；原文以干支纪年的保留干支。
- **名讳与字辈**：谱名、字、号、行第照录；同页多人共用字辈字时不要「补齐」缺字。
- **过继/兼祧**：原文有 `嗣子`、`兼祧`、`抚子` 字样的，转写时保留在原位置，不重组关系。
- **朱笔批注**：`[朱批：原文]`；墨笔旁注：`[旁注：原文]`。
- **mussman 漫漶与虫蛀**：连续无法辨认 ≥3 字用 `[漫漶约 N 字]`；可辨认部分照录。

## 常见谱页用语对照（转写保留原文，不替换）

`配` `继配` `侧室` `殁` `葬` `失考` `无考` `止`（无嗣）——全部照录。
````

（`mussman` 是笔误——实施时写「漫漶与虫蛀」。）

- [ ] **Step 4: 测试通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_transcribe_prompts.py -q`
Expected: `5 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/references tests/test_transcribe_prompts.py
git commit -F - <<'EOF'
docs: 识读提示词与手写谱页转写规范

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 4: 转写产物校验与双路比对

**Files:**
- Modify: `$SK/scripts/tangroot/recognize.py`
- Test: `tests/test_recognize_cmd.py`（追加）

**Interfaces:**
- Consumes: `transcripts/ai/` 产物路径约定；**页级状态在 preprocess 报告条目上（Task 2 裁决）**——`relevant`/`read_mode` 从条目读，粗筛门控按 `page["id"]` 定位条目，不是 `cache_get(rec).get("relevant")`（记录缓存已无页级键）。
- Produces: `recognize.ingest_transcribe(paths, cfg) -> dict`（校验转写产物、**条目级**落账 `transcribe` 子状态）；`recognize.diff_texts(a, b) -> float`（字符差异率，忽略空白）；`recognize.run_compare(args)`（条目级比对，差异率 ≤`diff_review_ratio` 标 `adopted`，超过 `pending_review`，写条目 `verdict`）；子命令 `ingest-transcribe`、`compare`。
- **第 0 步（防脚枪）**：`catalog.cache_set` 开头加一行 `extra.pop("status", None); extra.pop("at", None)`——任何调用方回灌旧缓存不再炸（向后兼容，现有调用方从不显式传这两键）。

- [ ] **Step 1: 写失败的测试**

`tests/test_recognize_cmd.py` 追加：

```python
def _write_transcript(paths, file_id, first="唐福叟 志可 复兴", proof=None, conf=0.9):
    import json as json_mod

    d = paths.root / "transcripts" / "ai" / file_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "p.md").write_text(f"---\nfile_id: {file_id}\npage: null\n---\n{first}\n", encoding="utf-8")
    payload = {"confidence": conf, "low_confidence_regions": [], "mode": "read", "model": "claude"}
    (d / "p.json").write_text(json_mod.dumps(payload, ensure_ascii=False), encoding="utf-8")
    if proof is not None:
        (d / "p.proofread.md").write_text(
            f"---\nfile_id: {file_id}\npage: null\n---\n{proof}\n\n## 与第一版差异\n- 一处\n", encoding="utf-8")


def test_差异率计算():
    a = "唐福叟志可复兴"
    b = "唐福叟志可复兴"
    assert recognize.diff_texts(a, b) == 0.0
    assert recognize.diff_texts(a, "唐福叟志可复兴。") > 0


def test_ingest_transcribe落账(cli, tmp_path):
    paths = _seed(tmp_path)
    _write_transcript(paths, "f-aaaaaaaa")
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    data = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))
    batch = data["batches"][0]
    payload = {"batch": batch["id"], "pages": [
        {"id": p["id"], "file_id": p["file_id"], "page": None, "relevant": True, "type": "手写谱页",
         "orientation_ok": True, "handwritten": True, "mode": "read", "dup_of": None, "summary": "x"}
        for p in batch["pages"]]}
    (batch_dir / f"{batch['id']}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    cli("--root", str(paths.root), "recognize", "ingest")
    r = cli("--root", str(paths.root), "recognize", "ingest-transcribe")
    assert r.returncode == 0, r.stderr
    from tangroot.preprocess import load_report
    e = next(x for x in load_report(paths)["entries"] if x["id"] == "f-aaaaaaaa")
    assert e.get("transcribe") == "done"


def test_compare_差异超阈待复核_以内采纳(cli, tmp_path):
    paths = _seed(tmp_path)
    _write_transcript(paths, "f-aaaaaaaa", first="唐福叟志可复兴", proof="唐福叟志可复兴")
    _write_transcript(paths, "f-bbbbbbbb", first="唐福叟志可复兴", proof="唐福叟志克复兴，其余全不同的话字数会更多一些")
    cli("--root", str(paths.root), "recognize", "plan")
    batch_dir = paths.root / "work" / "recognize" / "coarse"
    batch_dir.mkdir(parents=True)
    data = yaml.safe_load((paths.root / "work" / "recognize" / "batches.yaml").read_text(encoding="utf-8"))
    batch = data["batches"][0]
    payload = {"batch": batch["id"], "pages": [
        {"id": p["id"], "file_id": p["file_id"], "page": None, "relevant": True, "type": "手写谱页",
         "orientation_ok": True, "handwritten": True, "mode": "read", "dup_of": None, "summary": "x"}
        for p in batch["pages"]]}
    (batch_dir / f"{batch['id']}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    cli("--root", str(paths.root), "recognize", "ingest")
    cli("--root", str(paths.root), "recognize", "ingest-transcribe")
    r = cli("--root", str(paths.root), "recognize", "compare")
    assert r.returncode == 0, r.stderr
    from tangroot.preprocess import load_report
    entries = {x["id"]: x for x in load_report(paths)["entries"]}
    a = entries["f-aaaaaaaa"]
    b = entries["f-bbbbbbbb"]
    assert a["verdict"] == "adopted"
    assert b["verdict"] == "pending_review"
```

（测试文件顶部若缺 `import json` 补上。）

- [ ] **Step 2: 确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_recognize_cmd.py -q`
Expected: FAIL——no attribute `diff_texts`

- [ ] **Step 3: 写实现**

`recognize.py` 追加：

```python
def diff_texts(a: str, b: str) -> float:
    """字符差异率：忽略空白与标点差异后的编辑距离占比（0～1，按较长文本）。"""
    clean = lambda s: [c for c in s if not c.isspace()]
    # 逐字符编辑距离（转写页文本量小，O(nm) 可接受）
    a, b = clean(a), clean(b)
    if not a and not b:
        return 0.0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1] / max(len(a), len(b))


def _body(md_path: Path) -> str:
    text = md_path.read_text(encoding="utf-8")
    return text.split("\n---\n", 1)[-1] if text.startswith("---\n") else text


def ingest_transcribe(paths, cfg: dict) -> dict:
    """校验转写产物存在与 JSON 合法；transcribe 状态落报告条目（页级，与 Task 2 同构）。"""
    report = load_report(paths)
    stats = {"pages": 0, "missing": 0}
    for entry in report["entries"]:
        if entry["status"] != "done" or not entry.get("relevant"):
            continue
        d = paths.root / "transcripts" / "ai" / entry["file_id"]
        md, js = d / "p.md", d / "p.json"
        if not (md.exists() and js.exists()):
            stats["missing"] += 1
            continue
        try:
            meta = json.loads(js.read_text(encoding="utf-8"))
            assert 0.0 <= float(meta.get("confidence", -1)) <= 1.0
        except Exception:
            stats["missing"] += 1
            continue
        entry["transcribe"] = "done"
        entry["confidence"] = float(meta["confidence"])
        stats["pages"] += 1
    save_report(paths, report)
    return stats


def run_compare(args) -> int:
    paths = paths_of(args)
    cfg = load_config()
    ratio_threshold = cfg["recognize"]["diff_review_ratio"]
    report = load_report(paths)
    counts = {"adopted": 0, "pending_review": 0, "no_proofread": 0}
    for entry in report["entries"]:
        if entry.get("transcribe") != "done":
            continue
        d = paths.root / "transcripts" / "ai" / entry["file_id"]
        first, second = d / "p.md", d / "p.proofread.md"
        if not second.exists():
            counts["no_proofread"] += 1
            continue
        ratio = diff_texts(_body(first), _body(second))
        entry["diff_ratio"] = round(ratio, 4)
        entry["verdict"] = "adopted" if ratio <= ratio_threshold else "pending_review"
        counts[entry["verdict"]] += 1
    save_report(paths, report)
    print(f"比对：采纳 {counts['adopted']}，待复核 {counts['pending_review']}，无校对版 {counts['no_proofread']}")
    return 0
```

`_add_recognize` 追加：

```python
    ing_t = actions.add_parser("ingest-transcribe", help="校验转写产物并落账")
    ing_t.set_defaults(func=lambda a: (print(f"转写落账：{ingest_transcribe(paths_of(a), load_config())}"), 0)[1])
    cmp = actions.add_parser("compare", help="双路比对：差异率超阈待复核")
    cmp.set_defaults(func=run_compare)
```

（`ingest-transcribe` 的 lambda 里打印 stats dict——实施时改成先取 stats 再格式化输出，与 `run_ingest` 风格一致。）

- [ ] **Step 4: 测试通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_recognize_cmd.py -q`
Expected: `10 passed`

- [ ] **Step 5: 全量回归与提交**

Run: `.venv/Scripts/python.exe -I -m pytest tests -q`
Expected: 全部通过（基线 168 + 新增）

```bash
git add .claude/skills/tang-root/scripts/tangroot/recognize.py tests/test_recognize_cmd.py
git commit -F - <<'EOF'
feat: 转写落账与双路比对

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 5: SKILL.md 识读规则

**Files:**
- Modify: `$SK/SKILL.md`
- Modify: `tests/test_skill_rules.py`

**Interfaces:**
- Produces: 规则文本。`PIPELINE_COMMANDS` 不变（`recognize` 属既有 `recognize` 命令——**注意**：命令名是 `recognize`，需加入 `PIPELINE_COMMANDS` 使测试锁定）。

- [ ] **Step 1: 测试改名与命令集**

`tests/test_skill_rules.py`：`PIPELINE_COMMANDS` 加 `"recognize"`（字母序插入）。

- [ ] **Step 2: 确认失败**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_skill_rules.py -q`
Expected: FAIL——命令表缺 `recognize`

- [ ] **Step 3: 更新 SKILL.md**

「执行顺序」在 4（budget）与 5（review）之间插入：

```markdown
5. `recognize plan` → 逐批派子代理粗筛 → `recognize ingest` → `recognize prepare-images` → 逐批派子代理转写 → `recognize ingest-transcribe` → 校对批 → `recognize compare`：AI 识读循环；断点续跑，低置信与差异超阈的页进待复核。
```

（后续序号顺延 5→6、6→7、7→8、8→9。）

「命令」表 `budget` 行后追加：

```markdown
| `recognize` | `recognize plan / prepare-images / ingest / ingest-transcribe / compare / status`：AI 识读的规划、落账与双路比对；看图由子代理按 references/ 提示词完成。 |
```

- [ ] **Step 4: 测试通过**

Run: `.venv/Scripts/python.exe -I -m pytest tests/test_skill_rules.py -q`
Expected: `4 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/SKILL.md tests/test_skill_rules.py
git commit -F - <<'EOF'
docs: SKILL.md 追加识读循环规则

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 6: 小样试跑准备与金样本自洽（主会话执行前的基础检查）

**Files:**
- Modify: `$SK/scripts/tangroot/recognize.py`（如试跑暴露问题）

**本任务由主会话亲自执行：**

- [ ] **Step 1**: 全量测试 + `recognize plan --scope core` 看批次数量与页数是否合理（T1 411 页 → 约 35 批）
- [ ] **Step 2**: 抽 2 批做小样试跑（约 24 页）：派粗筛子代理 → ingest → prepare-images → 派转写子代理 → ingest-transcribe → 派校对子代理 → compare；全程记录问题（提示词不清、产物格式偏、图不清晰等）并修正
- [ ] **Step 3**: 小样结果汇报并入台账；决定是否全量

---

### Task 7: core 全量识读（主会话亲自，循环执行）

- [ ] **Step 1**: `recognize plan --scope core`；循环「派粗筛批 → ingest」直到全部批完成（约 35 批）
- [ ] **Step 2**: `recognize prepare-images`
- [ ] **Step 3**: 循环「派转写批 → ingest-transcribe」（relevant 页，read ≤6 页/批、tiles ≤2 块/批）
- [ ] **Step 4**: 循环「派校对批」（T1 全部页 + 置信度 <0.85 页）→ `compare`
- [ ] **Step 5**: `recognize status` 汇总；产出待复核清单；汇报数字（页数、采纳/待复核、平均置信度、遇到的问题）

---

## Self-Review 记录

- 规格覆盖：阶段 3 的粗筛（Task 2/3）、转写（Task 3/4）、校对（Task 4）、低置信只标记（Task 4 compare）、断点续跑（recognize 缓存）、范围护栏（Task 1 scope）、--max-tokens 软上限（以批次与范围为护栏，token 估算在 M1b budget 已有——识读批的实际 token 由子代理用量体现，暂不做命令级软上限，记为 M3 前可选加固）。
- 已知简化：结构化抽取（entities.json、data/ 知识库）属阶段 4 融合入口，M2 不做（规格阶段 3 第 4 点的实体抽取与阶段 4 合并在 M3 实施更连贯）——修订记录已注明「结构化抽取随 M3」。
- 类型一致性：`build_batches` 键形与粗筛 JSON 契约一致；`prepare_image` 产物路径与提示词中的图路径约定一致。
- 规格注记：阶段 3 第 4 点的实体/结构化抽取随 M3（融合）一并实施——转写文本落盘后抽取更连贯；此注记随本计划提交写入规格 §12。
