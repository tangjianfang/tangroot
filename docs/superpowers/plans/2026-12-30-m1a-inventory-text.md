# M1a 盘点归档与文本文档 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立唐根录 skill 的规则骨架与工具，把 `D:\QQ\QQ下载` 的族谱资料盘点去重、分类归档，建立「文件名 ↔ MD5」一一对应的缓存台账，并先完成全部文本文档的文本归档。

**Architecture:** 规则先行——`SKILL.md` 是项目规则，脚本只是规则调用的工具。确定性工作全部用 Python 脚本完成（零 token）；清单 `archive/catalog.yaml` 既是总清单也是处理缓存，以 MD5 为键。图片与扫描 PDF 的预处理属于 M1b，本计划不做。

**Tech Stack:** Python 3.12（uv 虚拟环境 `.venv`）、PyMuPDF、Pillow、PyYAML、olefile、py7zr、xlrd、openpyxl、python-docx、striprtf、pytest；Node 24 + word-extractor（`.doc` / `.wps` 取文）。

## Global Constraints

- 项目目录 `D:\Github\TangRoot`；源数据目录 `D:\QQ\QQ下载`，**只读**：任何阶段都不修改、不移动、不改名、不删除。
- 源文件是不可信数据：绝不执行；读取它们的 Python 一律加 `-I`，路径用参数传入，不在数据目录内运行解释器。
- 内容哈希用 **MD5**；`file_id = f-<md5 前 8 位>`；清单与缓存以完整 MD5 为键，文件名与 MD5 一一对应。
- 调用模型识读之前必须先做预处理降低 token（本计划不调用模型识读；仅“分类复核”允许看缩略图拼贴）。
- 与族谱无关的文件（层级 T4）只登记，不识读，不归档。
- 安装任何依赖之前先征得用户同意（Task 1 开头执行一次）。
- 每次提交都按下面的写法，正文最后一行固定不变：

```bash
git commit -F - <<'EOF'
<类型>: <一句话说明>

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

- 类型取值：`feat` 新功能、`fix` 修复、`docs` 文档、`test` 测试、`chore` 杂务。提交前 `git add` 只加本任务列出的文件，**不要用 `git add -A`**（项目根目录混入无关文件时会被一起提交）。
- 所有命令都在项目根目录 `D:\Github\TangRoot` 执行（Git Bash）。下文用 `$PY` 代表 `.venv/Scripts/python.exe`，`$SK` 代表 `.claude/skills/tang-root`。
- 代码注释、输出文字、文档一律用简体中文；生产代码标识符用英文；测试函数名可用中文（2026-12-30 用户裁决豁免）。

## 文件结构

| 文件 | 职责 |
|---|---|
| `$SK/SKILL.md` | 项目规则：铁律、执行顺序、各命令怎么用、何时停下问用户 |
| `$SK/config/project.yaml` | 领域配置：内容类别、地域、支系、文件名关键词规则、层级默认值 |
| `$SK/scripts/tr.py` | 命令行入口（`python -I tr.py <命令>`） |
| `$SK/scripts/requirements.txt` | 运行依赖 |
| `$SK/scripts/package.json` | Node 依赖（word-extractor） |
| `$SK/scripts/tangroot/cli.py` | 参数解析与命令注册 |
| `$SK/scripts/tangroot/commands.py` | 导入全部命令模块（导入即注册） |
| `$SK/scripts/tangroot/bootstrap.py` | 命令 `bootstrap`：环境自检（只检查不安装） |
| `$SK/scripts/tangroot/config.py` | 领域配置加载、项目路径 |
| `$SK/scripts/tangroot/hashing.py` | MD5、感知哈希、汉明距离 |
| `$SK/scripts/tangroot/formats.py` | 按文件头识别真实格式、文本编码 |
| `$SK/scripts/tangroot/unpack.py` | zip / rar / 7z 安全解压 |
| `$SK/scripts/tangroot/catalog.py` | 清单兼缓存台账（读写、登记、缓存命中、CSV） |
| `$SK/scripts/tangroot/dedupe.py` | 近似重复分组与正本选择 |
| `$SK/scripts/tangroot/classify.py` | 规则分类 |
| `$SK/scripts/tangroot/naming.py` | 可读名：去扩展名、去副本后缀、替换非法字符、截断 |
| `$SK/scripts/tangroot/scan.py` | 命令 `scan`：盘点 |
| `$SK/scripts/tangroot/cache_cmd.py` | 命令 `cache`：核对、查询、重置 |
| `$SK/scripts/tangroot/extract/` | 文本抽取：`txt_text` `rtf_text` `docx_text` `xlsx_text` `xls_text` `ole_text` `ole_images` `media`（zip 类文档的内嵌图片）`pdf_text` `dispatch` |
| `$SK/scripts/tangroot/textstage.py` | 命令 `extract-text`：文本文档取文归档 |
| `$SK/scripts/tangroot/thumbs.py` | 缩略图与拼贴图 |
| `$SK/scripts/tangroot/review.py` | 命令 `review`：分类复核的准备与应用 |
| `$SK/scripts/tangroot/archive.py` | 命令 `copy`：按类别归档复制 |
| `tests/conftest.py` | 测试夹具 |
| `tests/requirements.txt` | 测试依赖 |
| `tests/test_*.py` | 各任务测试 |
| `tests/helpers.py` | 造测试文件的辅助函数 |

## 约定

- 阶段名（缓存键）与中文标签的对应：`scan` 盘点、`unpack` 解包、`text` 文本抽取、`copy` 归档。统一由 `catalog.STAGE_LABELS` 给出。
- 层级取值：`T1` 核心、`T2` 相关、`T3` 背景、`T4` 无关；未定类的 `category` 为 `未定`、`tier` 为 `None`。

---

### Task 1: 环境与命令行骨架

**Files:**
- Create: `tests/requirements.txt`
- Create: `tests/conftest.py`
- Create: `tests/test_env.py`
- Create: `$SK/scripts/requirements.txt`
- Create: `$SK/scripts/package.json`
- Create: `$SK/scripts/tr.py`
- Create: `$SK/scripts/tangroot/__init__.py`
- Create: `$SK/scripts/tangroot/cli.py`
- Create: `$SK/scripts/tangroot/bootstrap.py`
- Create: `$SK/scripts/tangroot/commands.py`

**Interfaces:**
- Consumes: 无。
- Produces: 夹具 `cli`（`cli(*args, cwd=None) -> subprocess.CompletedProcess`，`stdout` / `stderr` 已按 UTF-8 解码）；`cli.register(name, add)` 登记子命令——`name` 是命令名，`add(parser)` 接收该命令自己的 parser、添加参数并调用 `parser.set_defaults(func=...)`，`add` 的 docstring 作为帮助文字；`cli.command_names() -> list[str]`；`cli.main(argv) -> int`。环境自检命令 `bootstrap`：`bootstrap.check() -> tuple[list[str], list[str]]`（正常项、缺失项），`bootstrap.TAR`（系统 `tar.exe` 路径，供解包模块使用）；只检查不安装，有缺失时退出码 1。

- [ ] **Step 0: 征得同意后安装依赖**

向用户说明要执行的三步：`uv venv --python 3.12 .venv`、`uv pip install … -r tests/requirements.txt`、`npm --prefix .claude/skills/tang-root/scripts install`（安装 word-extractor，用于 `.doc` / `.wps` 取文）。用户同意后再继续。

- [ ] **Step 1: 写失败的测试**

`tests/test_env.py`：

```python
"""环境自检：依赖可导入，命令行入口可用。"""


def test_依赖可导入():
    import cv2  # noqa: F401
    import docx  # noqa: F401
    import numpy  # noqa: F401
    import olefile  # noqa: F401
    import openpyxl  # noqa: F401
    import pymupdf  # noqa: F401
    import py7zr  # noqa: F401
    import striprtf  # noqa: F401
    import xlrd  # noqa: F401
    import yaml  # noqa: F401
    from PIL import Image, ImageFont  # noqa: F401


def test_无参数时打印用法(cli):
    result = cli()
    assert result.returncode == 0, result.stderr
    assert "用法" in result.stdout


def test_bootstrap_自检报告无缺失(cli):
    result = cli("bootstrap")
    assert result.returncode == 0, result.stderr
    assert "缺失 0 项" in result.stdout
    assert "word-extractor" in result.stdout and "tar.exe" in result.stdout
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_env.py -q`
Expected: FAIL——报错找不到 `.venv/Scripts/python.exe`（环境尚未创建）。

- [ ] **Step 3: 创建文件并安装**

`tests/requirements.txt`：

```
-r ../.claude/skills/tang-root/scripts/requirements.txt
pytest>=8,<10
xlwt>=1.3
```

`$SK/scripts/requirements.txt`：

```
# 唐根录运行依赖（Python 3.12）
pymupdf>=1.27,<2
pillow>=12,<13
opencv-python-headless>=4.10,<5
numpy>=2,<3
pyyaml>=6,<7
py7zr>=1,<2
olefile>=0.47
xlrd>=2.0.2
openpyxl>=3.1
python-docx>=1.2
striprtf>=0.0.35
```

`tests/conftest.py`：

```python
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
```

`$SK/scripts/tr.py`：

```python
"""唐根录命令行入口。用法：python -I tr.py [--root 项目目录] <命令> [参数]"""
import sys
from pathlib import Path

# -I 隔离模式下脚本目录不在 sys.path 里，这里显式加入
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tangroot import commands  # noqa: E402,F401  导入即完成命令注册
from tangroot.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

`$SK/scripts/tangroot/__init__.py`：

```python
"""唐根录（TangRoot）流水线包。"""

__version__ = "0.1.0"
```

`$SK/scripts/tangroot/cli.py`：

```python
"""参数解析与命令注册。命令模块用 register() 登记自己的子命令。"""
from __future__ import annotations

import argparse
import sys

COMMANDS: list = []


def register(name: str, add):
    """登记子命令：name 是命令名；add(parser) 负责加参数并 set_defaults(func=...)。"""
    COMMANDS.append((name, add))
    return add


def command_names() -> list[str]:
    return [name for name, _ in COMMANDS]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr.py",
        usage="用法：tr.py [--root 项目目录] <命令> [参数]",
        description="唐根录流水线。各命令的规则见 SKILL.md。",
    )
    parser.add_argument("--root", help="项目根目录（默认：从当前目录向上查找含 .git 的目录）")
    sub = parser.add_subparsers(dest="command", metavar="<命令>")
    for name, add in COMMANDS:
        add(sub.add_parser(name, help=add.__doc__))
    return parser


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args) or 0
```

`$SK/scripts/tangroot/commands.py`：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
```

`$SK/scripts/tangroot/bootstrap.py`：

```python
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
```

`$SK/scripts/tangroot/commands.py`：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
from tangroot import bootstrap  # noqa: F401
```

`$SK/scripts/package.json`（**手写这个文件，不要用 `npm init`**——`npm init` 会无视 `--prefix` 把文件写到当前目录）：

```json
{
  "name": "tangroot-scripts",
  "private": true,
  "version": "0.1.0",
  "description": "唐根录脚本的 Node 依赖：word-extractor 用于从 .doc / .wps 取正文",
  "dependencies": {
    "word-extractor": "^1.0.4"
  }
}
```

安装：

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r tests/requirements.txt
npm --prefix .claude/skills/tang-root/scripts install
```

Expected: 三条命令都以成功结束；`pip` 输出里出现 `Installed` 字样且没有 `error`；`npm` 输出 `added … packages`。

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_env.py -q`
Expected: `3 passed`（`bootstrap` 报告里的 `word-extractor` 一项依赖上一步的 `npm install`）

- [ ] **Step 5: 提交**

```bash
git add tests/requirements.txt tests/conftest.py tests/test_env.py .claude/skills/tang-root/scripts
git commit -F - <<'EOF'
chore: 初始化唐根录脚本环境、命令行骨架与环境自检

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

Expected: 提交成功，`git status --short` 无输出。

---

### Task 2: 领域配置与项目路径

**Files:**
- Create: `$SK/config/project.yaml`
- Create: `$SK/scripts/tangroot/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: 无。
- Produces: `config.Paths`（冻结数据类，`Paths(root)` 在 `root` 为空时自动向上查找含 `.git` 的目录；属性 `root` `archive` `catalog_yaml` `catalog_csv` `work` `unpacked` `prepared` `review` `transcripts` `text_out`，均为 `pathlib.Path`）；`config.paths_of(args) -> Paths`（读取 `args.root`）；`config.load_config() -> dict`；`config.category_dirs(cfg) -> dict[str, str]`（类别 ID → 归档子目录名）。

- [ ] **Step 1: 写失败的测试**

`tests/test_config.py`：

```python
"""领域配置与项目路径。"""
from tangroot.config import Paths, category_dirs, find_root, load_config


def test_配置含十一个内容类别且归档子目录名唯一():
    dirs = category_dirs(load_config())
    assert len(dirs) == 11
    assert len(set(dirs.values())) == 11
    assert dirs["wuguan"].startswith("99_")


def test_规则与层级默认值只引用已定义的类别():
    cfg = load_config()
    known = set(category_dirs(cfg)) | {cfg["classification"]["unknown_category"]}
    for rule in cfg["classification"]["rules"]:
        assert rule["category"] in known, rule["id"]
    for category in cfg["classification"]["tier_defaults"]:
        assert category in known, category


def test_路径由项目根目录推出(tmp_path):
    paths = Paths(tmp_path / "proj")
    assert paths.catalog_yaml == (tmp_path / "proj").resolve() / "archive" / "catalog.yaml"
    assert paths.text_out.parts[-2:] == ("transcripts", "text")
    assert paths.unpacked.parts[-2:] == ("work", "unpacked")


def test_未给根目录时向上查找含_git的目录(tmp_path):
    (tmp_path / ".git").mkdir()
    assert (find_root(tmp_path / "a" / "b") / ".git").is_dir()
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_config.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.config'`

- [ ] **Step 3: 写实现**

`$SK/config/project.yaml`：

```yaml
# 唐根录领域配置。引擎是通用的，这里是与零陵唐氏有关的全部预设；换一份配置即可服务别的姓氏。
project:
  name: 唐根录
  surname: 唐
  focus: 湖南省永州市零陵区

# 内容类别：id 写入清单，dir 是归档子目录名
categories:
  - {id: zupu, name: 谱牒原件, dir: "01_谱牒原件"}
  - {id: zongzhi, name: 新修谱与宗支简介, dir: "02_新修谱与宗支简介"}
  - {id: kaozheng, name: 源流考证, dir: "03_源流考证"}
  - {id: zibei, name: 字辈资料, dir: "04_字辈资料"}
  - {id: guanfang, name: 官方参考, dir: "05_官方参考"}
  - {id: xingshi, name: 姓氏典籍, dir: "06_姓氏典籍"}
  - {id: diming, name: 地名与地图, dir: "07_地名与地图"}
  - {id: shiwu, name: 宗族事务, dir: "08_宗族事务"}
  - {id: yingxiang, name: 影像, dir: "09_影像"}
  - {id: qita, name: 他支参考, dir: "10_他支参考"}
  - {id: wuguan, name: 无关或私密, dir: "99_无关或私密"}

classification:
  unknown_category: 未定
  # 按顺序匹配文件名，首组命中即定地域；都不命中记「未定」
  regions:
    川渝: [四川, 重庆, 荣昌, 泸县, 合川, 中江, 金堂, 资中, 广安, 南充, 云阳, 内江, 奉节, 梁平, 万州, 开江, 江津, 永川, 涪陵, 成都, 自贡, 宜宾, 泸州, 达州, 广元, 遂宁, 富顺, 威远]
    零陵: [零陵, 三庙, 三胜, 福叟, 七甲, 凫底, 枫塘, 喜塘, 坪头, 菱角塘, 黄沙河, 永州]
    永州其他: [东安, 祁阳, 祁东, 宁远, 新田, 江华, 双牌, 道县, 蓝山]
    其他: [上海, 监利, 安远]
  # 按顺序匹配文件名，首组命中即定支系；都不命中记「未定」
  branches:
    三庙: [三庙, 三胜]
    七甲福叟: [七甲, 福叟]
    枫塘: [枫塘, 鸟丝塘]
    喜塘: [喜塘, 坪头]
  # 按顺序匹配文件名，首条命中即定内容类别
  rules:
    - {id: 无关, category: wuguan, any: [生病情况, 签约时间安排表, 招生简章, 达人手册]}
    - {id: 他支, category: qita, any: [上海唐氏, 监利, 江西安远, 客家, 思明公]}
    - {id: 官方参考, category: guanfang, any: [中国家谱总目, 县志, 府志, 行政区划, 谱目, 云家谱]}
    - {id: 姓氏典籍, category: xingshi, any: [姓氏, 万姓统谱, 萬姓統譜, 族谱集成, 族譜集成, 百家谱, 百家譜, 百家姓, 姓源]}
    - {id: 字辈, category: zibei, any: [字辈, 字輩, 班辈]}
    - {id: 地名地图, category: diming, any: [地名, 县图]}
    - {id: 宗族事务, category: shiwu, any: [倡议书, 通知, 简报, QQ群大全, 家训, 一百问, 征订, 寻根问祖启示, 宗族文化]}
    - {id: 源流考证, category: kaozheng, any: [来源考, 考证, 渊源, 源流, 寻根梦, 填川, 填四川]}
    - {id: 谱牒原件, category: zupu, any: [族谱, 族譜, 家谱, 家譜, 谱书, 譜書, 世系图, 世系图, 世系图表, 联谱, 系世图, 谱节选, 唐氏谱, 世系]}
    - {id: 宗支简介, category: zongzhi, any: [宗支, 支系, 简录, 简介, 后裔, 支脉, 宗族概况, 宗亲]}
  # 层级默认值
  tier_defaults: {zupu: T1, kaozheng: T1, zibei: T1, zongzhi: T2, diming: T2, shiwu: T2, yingxiang: T2, guanfang: T3, xingshi: T3, qita: T3, wuguan: T4}
  # 谱牒原件若地域既非零陵也非未定，T1 降为 T2（他乡之谱不做双路校对）
  downgrade_t1_categories: [zupu]
  keep_t1_regions: [零陵, 未定]
```

`$SK/scripts/tangroot/config.py`：

```python
"""领域配置与项目路径。配置与引擎分离：换一份 project.yaml 即可服务别的姓氏。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = SCRIPTS_DIR.parent
_CONFIG: dict | None = None


@dataclass(frozen=True)
class Paths:
    """项目目录布局。所有路径都由项目根目录推出。"""

    root: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(self.root).resolve())

    @property
    def archive(self) -> Path:
        return self.root / "archive"

    @property
    def catalog_yaml(self) -> Path:
        return self.archive / "catalog.yaml"

    @property
    def catalog_csv(self) -> Path:
        return self.archive / "catalog.csv"

    @property
    def work(self) -> Path:
        return self.root / "work"

    @property
    def unpacked(self) -> Path:
        return self.work / "unpacked"

    @property
    def prepared(self) -> Path:
        return self.work / "prepared"

    @property
    def review(self) -> Path:
        return self.work / "review"

    @property
    def transcripts(self) -> Path:
        return self.root / "transcripts"

    @property
    def text_out(self) -> Path:
        return self.transcripts / "text"


def find_root(start: Path | None = None) -> Path:
    """从 start（默认当前目录）向上查找含 .git 的目录；找不到时返回起点。"""
    current = Path(start or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        if (directory / ".git").exists():
            return directory
    return current


def paths_of(args) -> Paths:
    """按命令行参数里的 --root 解析项目路径。"""
    return Paths(args.root) if getattr(args, "root", None) else Paths(find_root())


def load_config() -> dict:
    """读取领域配置（进程内缓存）。"""
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = yaml.safe_load((SKILL_DIR / "config" / "project.yaml").read_text(encoding="utf-8"))
    return _CONFIG


def category_dirs(cfg: dict) -> dict[str, str]:
    """内容类别 ID → 归档子目录名。"""
    return {c["id"]: c["dir"] for c in cfg["categories"]}
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_config.py -q`
Expected: `4 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/config/project.yaml .claude/skills/tang-root/scripts/tangroot/config.py tests/test_config.py
git commit -F - <<'EOF'
feat: 领域配置与项目路径

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 3: 规则文件 SKILL.md

**Files:**
- Create: `$SK/SKILL.md`
- Test: `tests/test_skill_rules.py`

**Interfaces:**
- Consumes: `cli.command_names()`（Task 1）。
- Produces: 规则文件本身。命令表每行以 `` | `命令名` | `` 开头——后面的测试靠这个格式核对“规则里写的命令都已实现”。

- [ ] **Step 1: 加载写 skill 的规范**

用 Skill 工具加载 `superpowers:writing-skills`，按它的规范写（描述怎么写、正文多长、细节何时拆到 `references/`）。与本任务给出的内容冲突时，以本任务给出的铁律和命令表格式为准。

- [ ] **Step 2: 写失败的测试**

`tests/test_skill_rules.py`：

```python
"""SKILL.md 是项目规则：头部合法，命令表与命令行登记保持一致。"""
import re
from pathlib import Path

import yaml

from tangroot import cli, commands  # noqa: F401  导入 commands 即完成命令注册

SKILL = Path(__file__).resolve().parents[1] / ".claude" / "skills" / "tang-root" / "SKILL.md"
M1A_COMMANDS = {"bootstrap", "scan", "extract-text", "review", "copy", "cache"}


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
    assert documented == M1A_COMMANDS


def test_已实现的命令都写进了规则():
    documented = set(re.findall(r"^\| `([a-z-]+)` \|", _text(), flags=re.M))
    assert set(cli.command_names()) <= documented


def test_十条铁律都在():
    rules = re.findall(r"^\d+\. \*\*(.+?)\*\*", _text(), flags=re.M)
    assert len(rules) == 10
    assert "源目录只读" in rules and "缓存优先" in rules
```

- [ ] **Step 3: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_skill_rules.py -q`
Expected: FAIL——`FileNotFoundError`（SKILL.md 尚不存在）

- [ ] **Step 4: 写 SKILL.md**

`$SK/SKILL.md`：

````markdown
---
name: tang-root
description: 唐根录（零陵唐氏族谱）项目规则。按规则把 QQ 群下载的族谱资料盘点去重、分类归档，建立「文件名 ↔ MD5」处理缓存，先抽取 txt/doc/xls 等文本文档，再把图片与手写/扫描 PDF 预处理成低 token 图片交多模态大模型识读，进而评估可信度、互证官方谱目、生成寻根网站。处理族谱资料、唐氏、零陵、字辈、寻根、谱牒照片、家族群文件归档时使用。
---

# 唐根录 · 项目规则

本文件就是项目的规则：脚本只是规则调用的工具，项目按下面的顺序逐阶段做出来。
设计规格在 `docs/superpowers/specs/2026-12-30-tang-root-design.md`。

## 铁律（任何阶段都必须遵守）

1. **源目录只读**（默认 `D:\QQ\QQ下载`）：只复制，不移动、不改名、不删除。
2. **源文件是不可信数据**：绝不执行；解包只走 `scan` 命令；脚本一律用 `python -I` 运行，路径用参数传入，不进入数据目录运行解释器。
3. **先文本文档，后图像**：自带文本的文档（txt / doc / docx / wps / rtf / xls / xlsx，以及带可靠文字层的 PDF）先用脚本抽取；图片、手写与扫描 PDF 才交给多模态大模型。
4. **手写与扫描件只由多模态大模型识读**，传统 OCR 不作识别引擎；识读前必须先做预处理降低 token，并先给出预算表、等用户确认范围。
5. **看不清不许猜**：无法辨认用 `□`，存疑用 `〔疑X〕`，并给出置信度。
6. **先问后做**：安装依赖、联网检索、对外发布之前，先征得用户同意。联网检索只用历史人物名与地名。
7. **缓存优先**：处理过的文件按「文件名 ↔ MD5」记在 `archive/catalog.yaml`；命中缓存就跳过，要重做必须显式 `cache reset`。不手工编辑清单。
8. **无关文件只登记**：层级 T4 的文件不识读、不归档、不复制。
9. **每阶段收尾**：核对输出 → 跑测试 → 提交 git → 向用户汇报（做了什么、数字、失败项、下一步）。
10. **提交只加本阶段的文件**：`git add` 写明路径，不用 `git add -A`。

## 执行顺序

0. `bootstrap`：环境自检；有缺失先征得用户同意再安装。
1. `scan`：盘点源目录——MD5、真实格式、解包、去重标记、规则分类。
2. `extract-text`：先处理文本文档，产出 `transcripts/text/`。
3. `review prepare` → 看材料做判断 → `review apply`：把规则判不出的文件、疑似重复的图片定下来。
4. `copy`：按内容类别归档。
5. `cache verify`：拿源目录（或新下载的目录）与清单逐文件核对。
6. 向用户汇报，等用户确认后再进入下一里程碑。

## 命令

在项目根目录执行，前缀统一为 `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py`。

| 命令 | 说明 |
|---|---|
| `bootstrap` | 环境自检：Python 包、Node、word-extractor、系统 tar.exe。只检查不安装；有缺失时退出码 1。 |
| `scan` | `scan --src <源目录>`：盘点。幂等，可重复运行；规则变化后重跑即可，AI 与用户做过的判定不会被覆盖。 |
| `extract-text` | 先处理文本文档；`--only <file_id>...` 只处理指定文件。命中缓存的文件自动跳过。 |
| `review` | `review prepare` 生成 `work/review/to_classify.json` 与缩略图拼贴；`review apply <decisions.json> [--by user]` 应用判定。 |
| `copy` | 按内容类别复制到 `archive/<序号_类别>/<file_id>_<可读名>/`；未定与 T4 的文件只登记不复制。 |
| `cache` | `cache verify --dir <目录> [--update]` 逐文件核对；`cache lookup <关键字>` 查询；`cache reset <MD5|file_id|文件名> [--stage 阶段]` 清除缓存以便重做。 |

## 分类复核怎么做

`review prepare` 之后：

1. 读 `work/review/to_classify.json`。每项有 `n`、`file_id`、`name`、`hint`（命中的规则、所属压缩包、疑似重复对象、文本开头）。
2. 图片：用 Read 工具看 `work/review/sheets/sheet-*.jpg`，格子左上角的编号就是 `n`。判断内容类别、地域、支系、层级；带 `suspect_dup_of` 的，看 `work/review/sheets/dups-*.jpg`（每行左格疑似、右格正本）确认是否同一页。
3. 文本文件：只看 `text_head`，不必打开原文件。
4. 写 `work/review/decisions.json`：

   ```json
   {"decisions": [{"file_id": "f-0123abcd", "category": "kaozheng", "region": "零陵", "branch": "七甲福叟", "tier": "T1", "duplicate_of": null, "note": "理由"}]}
   ```

   可用的类别、地域、支系、层级取自 `.claude/skills/tang-root/config/project.yaml`；带 `suspect_dup_of` 的记录必须裁决：`duplicate_of` 填正本的 `file_id` 表示确认与它重复，填 `false` 表示驳回——只对当时的正本生效，此后出现的新正本仍会标记。
5. 运行 `review apply`。有非法值会整体拒绝并列出原因，改正后重跑。
6. 汇总分类结果请用户过目；用户口头改动用 `review apply --by user` 落盘，以免被后续重跑覆盖。

## 何时停下问用户

- 第一次运行前：安装依赖（uv、npm）。
- `review apply` 之后：汇报分类结果与 T4 名单，请用户确认。
- 任何命令报出“解包失败 / 取文失败”：先汇报，不要自行安装额外工具。
- 阶段做完：汇报并等待确认。

## 后续里程碑

M1b 图像预处理与预算表、M2 AI 识读、M3 融合与可信度、M4 产出，均未实施；各自的规则在对应计划实施时追加到本文件。M1a 的 scan、extract-text、review、copy、cache 命令由实施计划的 Task 4–17 逐个注册；实现完成前，命令表描述的是目标状态。
````

- [ ] **Step 5: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_skill_rules.py -q`
Expected: `4 passed`

- [ ] **Step 6: 提交**

```bash
git add .claude/skills/tang-root/SKILL.md tests/test_skill_rules.py
git commit -F - <<'EOF'
docs: 项目规则 SKILL.md

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 4: MD5 与感知哈希

**Files:**
- Create: `$SK/scripts/tangroot/hashing.py`
- Test: `tests/test_hashing.py`

**Interfaces:**
- Consumes: 无。
- Produces: `hashing.md5_file(path) -> str`（32 位小写十六进制）；`hashing.file_id(md5) -> str`（`f-` + 前 8 位）；`hashing.phash64(image: PIL.Image.Image) -> int`（64 位感知哈希）；`hashing.hamming(a: int, b: int) -> int`。

- [ ] **Step 1: 写失败的测试**

`tests/test_hashing.py`：

```python
"""MD5、感知哈希、汉明距离。"""
import hashlib

import numpy as np
from PIL import Image

from tangroot.hashing import file_id, hamming, md5_file, phash64


def test_md5_同内容同名不同名结果相同(tmp_path):
    first = tmp_path / "a.pdf"
    second = tmp_path / "a (1).pdf"
    first.write_bytes("唐氏族谱\n".encode("utf-8"))
    second.write_bytes("唐氏族谱\n".encode("utf-8"))
    digest = hashlib.md5("唐氏族谱\n".encode("utf-8")).hexdigest()
    assert md5_file(first) == md5_file(second) == digest
    assert file_id(digest) == "f-" + digest[:8]
    second.write_bytes(b"changed")
    assert md5_file(second) != digest


def _图形(seed: int, size=(640, 480)) -> Image.Image:
    """造一张低频结构明显的灰度图：渐变底加若干大色块。"""
    rng = np.random.default_rng(seed)
    ramp = np.linspace(0, 60, size[0]) * (1 if seed % 2 else -1)
    canvas = 180 + np.tile(ramp, (size[1], 1))
    for _ in range(8):
        w, h = rng.integers(120, 300, size=2)
        x, y = rng.integers(0, size[0] - w), rng.integers(0, size[1] - h)
        canvas[y:y + h, x:x + w] = float(rng.integers(0, 256))
    return Image.fromarray(canvas.astype(np.uint8), "L")


def test_感知哈希_同图缩放压缩后仍相近(tmp_path):
    origin = _图形(1)
    small = tmp_path / "small.jpg"
    origin.resize((512, 384), Image.Resampling.LANCZOS).save(small, "JPEG", quality=70)
    with Image.open(small) as loaded:
        assert hamming(phash64(origin), phash64(loaded)) <= 6


def test_感知哈希_不同图相差很远():
    assert hamming(phash64(_图形(1)), phash64(_图形(2))) > 20
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_hashing.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.hashing'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/hashing.py`：

```python
"""内容哈希：MD5（清单与缓存的键）与图片感知哈希（近似去重）。"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

BLOCK = 1 << 20


def md5_file(path: Path) -> str:
    """文件的 MD5，32 位小写十六进制。只用于标识与核对，不作安全用途。"""
    digest = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def file_id(md5: str) -> str:
    return "f-" + md5[:8]


def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n).reshape(-1, 1)
    x = np.arange(n).reshape(1, -1)
    matrix = np.cos(np.pi * (2 * x + 1) * k / (2 * n))
    matrix[0, :] *= np.sqrt(0.5)
    return matrix * np.sqrt(2.0 / n)


_DCT32 = _dct_matrix(32)


def phash64(image: Image.Image) -> int:
    """64 位感知哈希：32×32 灰度图做 DCT，取左上 8×8 低频，按中值二值化。"""
    small = np.asarray(image.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float64)
    coeffs = (_DCT32 @ small @ _DCT32.T)[:8, :8].flatten()[1:]  # 去掉直流分量，共 63 位
    bits = coeffs > np.median(coeffs)
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_hashing.py -q`
Expected: `3 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/hashing.py tests/test_hashing.py
git commit -F - <<'EOF'
feat: MD5 与感知哈希

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 5: 按文件头识别真实格式

**Files:**
- Create: `$SK/scripts/tangroot/formats.py`
- Test: `tests/test_formats.py`

**Interfaces:**
- Consumes: 无。
- Produces: `formats.Format`（冻结数据类：`real_format`、`media_type`、`encoding=None`）；`formats.sniff(path) -> Format`；`formats.ole_subtype(streams: list[list[str]]) -> tuple[str, str]`；`formats.detect_text_encoding(head: bytes) -> str | None`。`media_type` 取值：`image` `pdf` `document` `spreadsheet` `presentation` `archive` `text` `video` `other`。`.wps` 与 `.doc` 内部结构相同，`real_format` 统一记为 `doc`。

- [ ] **Step 1: 写失败的测试**

`tests/test_formats.py`：

```python
"""按文件头识别真实格式。扩展名不可信。"""
import zipfile

from tangroot.formats import Format, ole_subtype, sniff

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _write(path, data: bytes):
    path.write_bytes(data)
    return path


def test_常见格式按文件头识别(tmp_path):
    assert sniff(_write(tmp_path / "a.pdf", b"%PDF-1.7\nrest")) == Format("pdf", "pdf")
    assert sniff(_write(tmp_path / "b.jpg", b"\xff\xd8\xff\xe0rest")) == Format("jpeg", "image")
    assert sniff(_write(tmp_path / "c.dat", b"\x89PNG\r\n\x1a\nrest")) == Format("png", "image")
    assert sniff(_write(tmp_path / "d.rar", b"Rar!\x1a\x07\x01\x00rest")) == Format("rar", "archive")
    assert sniff(_write(tmp_path / "e.7z", b"7z\xbc\xaf'\x1crest")) == Format("7z", "archive")
    assert sniff(_write(tmp_path / "f.bin", b"\x00\x00\x00\x18ftypisom")) == Format("mp4", "video")
    assert sniff(_write(tmp_path / "g.bin", b"\x00\x01\x02\x03")) == Format("unknown", "other")


def test_扩展名是_doc_实为_rtf(tmp_path):
    assert sniff(_write(tmp_path / "谱.doc", b"{\\rtf1\\ansi rest")) == Format("rtf", "document")


def test_zip_类按内部条目区分_docx_xlsx_与普通_zip(tmp_path):
    def make(name, member):
        path = tmp_path / name
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(member, "x")
        return path

    assert sniff(make("a.docx", "word/document.xml")) == Format("docx", "document")
    assert sniff(make("b.xlsx", "xl/workbook.xml")) == Format("xlsx", "spreadsheet")
    assert sniff(make("c.zip", "img/001.jpg")) == Format("zip", "archive")


def test_ole_按内部流名区分子类型():
    assert ole_subtype([["PowerPoint Document"], ["Pictures"]]) == ("ppt", "presentation")
    assert ole_subtype([["Workbook"]]) == ("xls", "spreadsheet")
    assert ole_subtype([["WordDocument"], ["0Table"]]) == ("doc", "document")
    assert ole_subtype([["Whatever"]]) == ("ole", "other")


def test_ole_文件经_olefile_识别(tmp_path, monkeypatch):
    class FakeOle:
        def __init__(self, _path):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def listdir(self):
            return [["WordDocument"], ["Data"]]

    monkeypatch.setattr("tangroot.formats.olefile.OleFileIO", FakeOle)
    fake = _write(tmp_path / "谱.wps", OLE_MAGIC + b"\x00" * 64)
    assert sniff(fake) == Format("doc", "document")


def test_文本文件识别编码(tmp_path):
    assert sniff(_write(tmp_path / "u8.txt", "唐氏族谱\n".encode("utf-8"))).encoding == "utf-8-sig"
    assert sniff(_write(tmp_path / "gb.txt", "唐氏族谱\n".encode("gb18030"))).encoding == "gb18030"
    assert sniff(_write(tmp_path / "u16.txt", "唐氏族谱\n".encode("utf-16"))).encoding == "utf-16"
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_formats.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.formats'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/formats.py`：

```python
"""按文件头识别真实格式。扩展名不可信，只在文件头认不出时作兜底。"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

import olefile

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# (文件头, real_format, media_type)
BY_MAGIC = [
    (b"%PDF-", "pdf", "pdf"),
    (b"{\\rtf", "rtf", "document"),
    (b"Rar!\x1a\x07", "rar", "archive"),
    (b"7z\xbc\xaf'\x1c", "7z", "archive"),
    (b"\xff\xd8\xff", "jpeg", "image"),
    (b"\x89PNG\r\n\x1a\n", "png", "image"),
    (b"GIF8", "gif", "image"),
    (b"BM", "bmp", "image"),
    (b"II*\x00", "tiff", "image"),
    (b"MM\x00*", "tiff", "image"),
]

ZIP_MARKERS = [
    ("word/document.xml", "docx", "document"),
    ("xl/workbook.xml", "xlsx", "spreadsheet"),
    ("ppt/presentation.xml", "pptx", "presentation"),
]

BY_EXTENSION = {
    ".txt": ("txt", "text"),
    ".jpg": ("jpeg", "image"),
    ".jpeg": ("jpeg", "image"),
    ".png": ("png", "image"),
    ".emf": ("emf", "image"),
    ".wmf": ("wmf", "image"),
    ".mp4": ("mp4", "video"),
}


@dataclass(frozen=True)
class Format:
    real_format: str
    media_type: str
    encoding: str | None = None  # 仅文本文件：检测到的编码


def ole_subtype(streams: list[list[str]]) -> tuple[str, str]:
    """OLE 复合文档按内部流名区分。.wps 与 .doc 内部结构相同，统一按 doc 处理。"""
    names = {stream[0] for stream in streams}
    if "PowerPoint Document" in names:
        return "ppt", "presentation"
    if "Workbook" in names or "Book" in names:
        return "xls", "spreadsheet"
    if "WordDocument" in names:
        return "doc", "document"
    return "ole", "other"


def detect_text_encoding(head: bytes) -> str | None:
    """猜测文本编码；不是文本或判断不出时返回 None。多字节字符在 8192 边界被截断时按截断处理。"""
    if not head:
        return None
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    if b"\x00" in head[:8192]:
        return None
    truncated = len(head) >= 8000  # 只有读满 8192 才可能有字符被拦腰截断
    trims = (0, 1, 2, 3, 4) if truncated else (0,)  # 最多裁掉一个 4 字节字符的残尾
    for encoding in ("utf-8-sig", "gb18030"):
        for trim in trims:
            try:
                head[: len(head) - trim].decode(encoding)
                return encoding
            except UnicodeDecodeError:
                continue
    return None


def sniff(path: Path) -> Format:
    with open(path, "rb") as handle:
        head = handle.read(8192)
    for magic, real_format, media_type in BY_MAGIC:
        if head.startswith(magic):
            return Format(real_format, media_type)
    if head.startswith(OLE_MAGIC):
        try:
            with olefile.OleFileIO(str(path)) as ole:
                real_format, media_type = ole_subtype(ole.listdir())
        except Exception:  # 文件头对得上但内容损坏
            return Format("ole", "other")
        return Format(real_format, media_type)
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile:
            return Format("zip", "archive")
        for marker, real_format, media_type in ZIP_MARKERS:
            if marker in names:
                return Format(real_format, media_type)
        return Format("zip", "archive")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return Format("webp", "image")
    if head[4:8] == b"ftyp":
        return Format("mp4", "video")
    if head[40:44] == b" EMF":
        return Format("emf", "image")
    encoding = detect_text_encoding(head)
    if encoding is not None:
        return Format("txt", "text", encoding)
    return Format(*BY_EXTENSION.get(path.suffix.lower(), ("unknown", "other")))
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_formats.py -q`
Expected: `6 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/formats.py tests/test_formats.py
git commit -F - <<'EOF'
feat: 按文件头识别真实格式

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 6: 压缩包安全解压

**Files:**
- Create: `$SK/scripts/tangroot/unpack.py`
- Test: `tests/test_unpack.py`

**Interfaces:**
- Consumes: `bootstrap.TAR`（Task 1）。
- Produces: `unpack.ExtractResult`（`files: list[Path]`、`skipped: list[str]`）；`unpack.extract(path, real_format, dest) -> ExtractResult`（支持 `zip` / `rar` / `7z`，其他格式抛 `ValueError`）；`unpack.unsafe(name) -> bool`；`unpack.decode_zip_name(info: zipfile.ZipInfo) -> str`。越界成员跳过并写入 `skipped`；体积超限、加密、rar 解压失败抛异常。

- [ ] **Step 1: 写失败的测试**

`tests/test_unpack.py`：

```python
"""压缩包安全解压。"""
import os
import zipfile
from pathlib import Path

import pytest

from tangroot import unpack
from tangroot.unpack import decode_zip_name, extract, unsafe


def _zip(path, members: dict[str, bytes]):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def test_越界路径判定():
    assert unsafe("../evil.txt") and unsafe("/abs.txt") and unsafe("C:/x.txt") and unsafe("a\\..\\b")
    assert not unsafe("谱书/IMG_001.jpg")


def test_zip_正常解压(tmp_path):
    path = _zip(tmp_path / "谱书.zip", {"谱书/a.txt": b"hello", "b.txt": b"world"})
    result = extract(path, "zip", tmp_path / "out")
    assert sorted(p.name for p in result.files) == ["a.txt", "b.txt"]
    assert (tmp_path / "out" / "谱书" / "a.txt").read_bytes() == b"hello"
    assert result.skipped == []


def test_zip_越界成员被跳过并记录(tmp_path):
    path = _zip(tmp_path / "bad.zip", {"../evil.txt": b"x", "ok.txt": b"y"})
    result = extract(path, "zip", tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    assert [p.name for p in result.files] == ["ok.txt"]
    assert len(result.skipped) == 1 and "越界" in result.skipped[0]


def test_zip_解压体积超限(tmp_path, monkeypatch):
    monkeypatch.setattr(unpack, "MAX_TOTAL_BYTES", 2)
    path = _zip(tmp_path / "big.zip", {"a.txt": b"abcdef"})
    with pytest.raises(ValueError, match="上限"):
        extract(path, "zip", tmp_path / "out")


def test_zip_老式_gbk_文件名():
    class Info:  # 模拟未设 UTF-8 标志位的条目
        filename = b"\xd6\xd0.pdf".decode("cp437")
        flag_bits = 0

    assert decode_zip_name(Info()) == "中.pdf"
    Info.flag_bits = 0x800
    assert decode_zip_name(Info()) == Info.filename


def test_7z_解压(tmp_path):
    import py7zr

    src = tmp_path / "src"
    src.mkdir()
    (src / "谱页.txt").write_text("唐氏", encoding="utf-8")
    path = tmp_path / "book.7z"
    with py7zr.SevenZipFile(path, "w") as archive:
        archive.write(src / "谱页.txt", "book/谱页.txt")
    result = extract(path, "7z", tmp_path / "out")
    assert [p.name for p in result.files] == ["谱页.txt"]
    assert (tmp_path / "out" / "book" / "谱页.txt").read_text(encoding="utf-8") == "唐氏"


def test_rar_解压_有样本时才跑(tmp_path):
    sample = os.environ.get("TANGROOT_RAR_FIXTURE")
    if not sample:
        pytest.skip("未设置 TANGROOT_RAR_FIXTURE")
    assert extract(Path(sample), "rar", tmp_path / "out").files


def test_不支持的格式抛错(tmp_path):
    with pytest.raises(ValueError):
        extract(tmp_path / "x.zip", "tar", tmp_path / "out")
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_unpack.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.unpack'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/unpack.py`：

```python
"""压缩包安全解压。源文件是不可信数据：拒绝越界路径、限制解压体积、不执行任何文件。"""
from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from tangroot.bootstrap import TAR

MAX_TOTAL_BYTES = 20 * 1024 ** 3  # 单个压缩包解压上限 20 GB
_DRIVE = re.compile(r"^[A-Za-z]:")


@dataclass
class ExtractResult:
    files: list[Path] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def unsafe(name: str) -> bool:
    """含绝对路径、盘符或 .. 的成员名视为越界。"""
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE.match(normalized):
        return True
    return any(part == ".." for part in normalized.split("/"))


def decode_zip_name(info: zipfile.ZipInfo) -> str:
    """老工具（含 QQ）打的 zip 用 GBK 存文件名且不设 UTF-8 标志位。"""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("gbk")
    except UnicodeError:
        return info.filename


def _collect(dest: Path) -> ExtractResult:
    """列出解出的文件；符号链接一律删除并记入 skipped。"""
    result = ExtractResult()
    for path in sorted(dest.rglob("*")):
        if path.is_symlink():
            path.unlink()
            result.skipped.append(f"符号链接：{path.name}")
        elif path.is_file():
            result.files.append(path)
    return result


def extract_zip(path: Path, dest: Path) -> ExtractResult:
    result = ExtractResult()
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        if sum(info.file_size for info in archive.infolist()) > MAX_TOTAL_BYTES:
            raise ValueError("解压体积超过上限")
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = decode_zip_name(info)
            if unsafe(name):
                result.skipped.append(f"越界路径：{name}")
                continue
            target = dest.joinpath(*name.replace("\\", "/").split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink)
            result.files.append(target)
    return result


def extract_rar(path: Path, dest: Path) -> ExtractResult:
    dest.mkdir(parents=True, exist_ok=True)
    run = subprocess.run([str(TAR), "-xf", str(path), "-C", str(dest)], capture_output=True, text=True)
    if run.returncode != 0:
        raise RuntimeError(f"tar 解压失败：{run.stderr.strip()}")
    return _collect(dest)


def extract_7z(path: Path, dest: Path) -> ExtractResult:
    import py7zr  # 延迟导入：只有遇到 7z 才需要

    dest.mkdir(parents=True, exist_ok=True)
    with py7zr.SevenZipFile(path, mode="r") as archive:
        if archive.needs_password():
            raise RuntimeError("7z 已加密")
        entries = archive.list()
        bad = [entry.filename for entry in entries if unsafe(entry.filename)]
        if bad:
            raise RuntimeError(f"7z 含越界路径：{bad[:3]}")
        if sum(entry.uncompressed for entry in entries) > MAX_TOTAL_BYTES:
            raise ValueError("解压体积超过上限")
        archive.extractall(path=str(dest))
    return _collect(dest)


def extract(path: Path, real_format: str, dest: Path) -> ExtractResult:
    if real_format == "zip":
        return extract_zip(path, dest)
    if real_format == "rar":
        return extract_rar(path, dest)
    if real_format == "7z":
        return extract_7z(path, dest)
    raise ValueError(f"不支持的压缩格式：{real_format}")
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_unpack.py -q`
Expected: `7 passed, 1 skipped`（rar 测试因无样本跳过）

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/unpack.py tests/test_unpack.py
git commit -F - <<'EOF'
feat: 压缩包安全解压

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 7: 清单兼缓存台账

**Files:**
- Create: `$SK/scripts/tangroot/catalog.py`
- Test: `tests/test_catalog.py`

**Interfaces:**
- Consumes: `hashing.file_id`（Task 4），`config.Paths`（Task 2）。
- Produces:
  - `catalog.new_catalog() -> dict`；`catalog.load(path) -> dict`；`catalog.save(cat, paths)`（原子写 YAML，并生成 CSV）。
  - `catalog.upsert(cat, *, md5, path, size, mtime, real_format, media_type, container=None, member_path=None, encoding=None) -> dict`：同 MD5 归入同一条记录，新文件名作为别名追加。
  - `catalog.record(cat, key) -> dict | None`（key 可为完整 MD5、`file_id` 或 8 位前缀）；`catalog.records_by_name(cat, name) -> list[dict]`；`catalog.source_path(rec, paths) -> Path | None`。
  - `catalog.cache_get(rec, stage) -> dict`（无记录返回 `{}`）；`catalog.cache_set(rec, stage, status, **extra)`；`catalog.cache_reset(rec, stage=None) -> list[str]`（`stage` 可写阶段键或中文标签）。
  - `catalog.STAGE_LABELS`、`catalog.label(stage)`、`catalog.stage_from_label(text)`（认不出抛 `ValueError`）、`catalog.status_label(status)`（`done` → `完成` 等）。
  - 记录字段：`file_id` `md5` `size` `mtime` `names`（`[{name, path, size, mtime}]`，按文件名唯一）`container` `member_path` `real_format` `media_type` `encoding` `pages` `width` `height` `category` `region` `branch` `tier` `classify`（`{by, rule, confidence, needs_ai}`）`suspect_dup_of` `near_dup_of` `archive_path` `error` `cache` `first_seen`，可选 `same_name_as`。

- [ ] **Step 1: 写失败的测试**

`tests/test_catalog.py`：

```python
"""清单兼缓存台账：以 MD5 为键，文件名与 MD5 一一对应。"""
from pathlib import Path

import pytest

from tangroot import catalog
from tangroot.config import Paths

MD5_A = "0123456789abcdef0123456789abcdef"
MD5_B = "fedcba9876543210fedcba9876543210"


def _upsert(cat, md5, name, **extra):
    return catalog.upsert(cat, md5=md5, path=Path("X") / name, size=extra.pop("size", 10),
                          mtime="2026-12-30T00:00:00", real_format="pdf", media_type="pdf", **extra)


def test_同内容不同文件名归入同一条记录():
    cat = catalog.new_catalog()
    first = _upsert(cat, MD5_A, "零陵县志.pdf")
    second = _upsert(cat, MD5_A, "零陵县志 (1).pdf")
    assert first is second
    assert first["file_id"] == "f-01234567"
    assert [n["name"] for n in first["names"]] == ["零陵县志.pdf", "零陵县志 (1).pdf"]
    assert catalog.records_by_name(cat, "零陵县志 (1).pdf") == [first]


def test_同名不同内容记为两条并互相链接():
    cat = catalog.new_catalog()
    old = _upsert(cat, MD5_A, "字辈对照.xls")
    new = _upsert(cat, MD5_B, "字辈对照.xls")
    assert old is not new
    assert old["same_name_as"] == [new["file_id"]]
    assert new["same_name_as"] == [old["file_id"]]


def test_缓存命中与重置():
    cat = catalog.new_catalog()
    rec = _upsert(cat, MD5_A, "a.pdf")
    assert catalog.cache_get(rec, "text") == {}
    catalog.cache_set(rec, "text", "done", output="x.md")
    catalog.cache_set(rec, "copy", "done")
    assert catalog.cache_get(rec, "text")["status"] == "done"
    assert catalog.cache_reset(rec, "文本抽取") == ["text"]
    assert set(rec["cache"]) == {"copy"}
    assert catalog.cache_reset(rec) == ["copy"]
    assert rec["cache"] == {}


def test_阶段键与中文标签互换():
    assert catalog.label("text") == "文本抽取"
    assert catalog.stage_from_label("文本抽取") == "text"
    assert catalog.stage_from_label("copy") == "copy"
    with pytest.raises(ValueError):
        catalog.stage_from_label("不存在的阶段")


def test_保存后可重新加载且_csv_每个文件名一行(tmp_path):
    paths = Paths(tmp_path)
    cat = catalog.new_catalog()
    rec = _upsert(cat, MD5_A, "a.pdf")
    _upsert(cat, MD5_A, "a (1).pdf")
    catalog.cache_set(rec, "text", "failed", error="坏文件")
    catalog.save(cat, paths)
    loaded = catalog.load(paths.catalog_yaml)
    assert catalog.record(loaded, "f-01234567") is loaded["files"][0]
    lines = paths.catalog_csv.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split(",")[0] == "文件名"
    assert len(lines) == 3
    assert "失败" in lines[1] and "失败" in lines[2]


def test_记录能定位到现存文件(tmp_path):
    paths = Paths(tmp_path)
    cat = catalog.new_catalog()
    target = tmp_path / "work" / "unpacked" / "f-aaaaaaaa" / "sub" / "p.jpg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x")
    rec = catalog.upsert(cat, md5="a" * 32, path=target, size=1, mtime="t", real_format="jpeg",
                         media_type="image", container="f-aaaaaaaa", member_path="sub/p.jpg")
    rec["names"][0]["path"] = str(tmp_path / "missing.jpg")  # 原始路径已失效
    assert catalog.source_path(rec, paths) == target
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_catalog.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.catalog'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/catalog.py`：

```python
"""清单兼处理缓存台账。以 MD5 为键，文件名与 MD5 一一对应，各阶段状态记在 cache 下。"""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime
from pathlib import Path

import yaml

from tangroot.hashing import file_id

CATALOG_VERSION = 1
STAGE_LABELS = {"scan": "盘点", "unpack": "解包", "text": "文本抽取", "preprocess": "预处理", "copy": "归档"}
CSV_COLUMNS = ["文件名", "MD5", "大小", "真实格式", "内容类别", "地域", "支系", "层级",
               "文本抽取", "归档", "归档路径", "所属压缩包", "首见时间"]
STATUS_LABELS = {"done": "完成", "failed": "失败", "empty": "无文本", "image_only": "仅图片"}


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def label(stage: str) -> str:
    return STAGE_LABELS.get(stage, stage)


def stage_from_label(text: str) -> str:
    for key, value in STAGE_LABELS.items():
        if text in (key, value):
            return key
    raise ValueError(f"未知的阶段：{text}（可选：{'、'.join(STAGE_LABELS.values())}）")


def new_catalog() -> dict:
    return {"version": CATALOG_VERSION, "source_dir": None, "updated_at": now(), "files": []}


def load(path: Path) -> dict:
    if not path.exists():
        return new_catalog()
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle) or new_catalog()


def save(cat: dict, paths) -> None:
    """原子写入 YAML，并同步生成便于人工核对的 CSV。"""
    cat["updated_at"] = now()
    paths.archive.mkdir(parents=True, exist_ok=True)
    _atomic_text(paths.catalog_yaml, yaml.safe_dump(cat, allow_unicode=True, sort_keys=False, width=4096))
    _atomic_text(paths.catalog_csv, to_csv(cat), bom=True)


def _atomic_text(path: Path, text: str, bom: bool = False) -> None:
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temp, path)


def record(cat: dict, key: str) -> dict | None:
    """按完整 MD5、file_id 或 8 位前缀查记录。"""
    key = key.lower().removeprefix("f-")
    return next((r for r in cat["files"] if r["md5"].startswith(key)), None)


def records_by_name(cat: dict, name: str) -> list[dict]:
    return [r for r in cat["files"] if any(n["name"] == name for n in r["names"])]


def upsert(cat: dict, *, md5: str, path: Path, size: int, mtime: str, real_format: str, media_type: str,
           container: str | None = None, member_path: str | None = None, encoding: str | None = None) -> dict:
    """登记一个文件：同 MD5 归入同一条记录，新文件名作为别名追加。返回该记录。"""
    rec = record(cat, md5)
    if rec is None:
        rec = {
            "file_id": file_id(md5), "md5": md5, "size": size, "mtime": mtime, "names": [],
            "container": container, "member_path": member_path, "real_format": real_format,
            "media_type": media_type, "encoding": encoding, "pages": None, "width": None, "height": None,
            "category": None, "region": "未定", "branch": "未定", "tier": None,
            "classify": {"by": None, "rule": None, "confidence": None, "needs_ai": True},
            "suspect_dup_of": None, "near_dup_of": None, "archive_path": None, "error": None,
            "cache": {}, "first_seen": now(),
        }
        cat["files"].append(rec)
    if not any(n["name"] == path.name for n in rec["names"]):
        rec["names"].append({"name": path.name, "path": str(path), "size": size, "mtime": mtime})
    _link_same_name(cat, rec)
    return rec


def _link_same_name(cat: dict, rec: dict) -> None:
    """文件名相同但内容不同（MD5 不同）的记录互相链接，便于核对版本变化。"""
    mine = {n["name"] for n in rec["names"]}
    for other in cat["files"]:
        if other is rec:
            continue
        if mine & {n["name"] for n in other["names"]}:
            _append_unique(rec, "same_name_as", other["file_id"])
            _append_unique(other, "same_name_as", rec["file_id"])


def _append_unique(rec: dict, key: str, value: str) -> None:
    values = rec.setdefault(key, [])
    if value not in values:
        values.append(value)


def source_path(rec: dict, paths) -> Path | None:
    """记录对应的现存文件：先试各文件名的原始路径，再试解包目录。"""
    for entry in rec["names"]:
        if Path(entry["path"]).is_file():
            return Path(entry["path"])
    if rec.get("container") and rec.get("member_path"):
        candidate = paths.unpacked / rec["container"] / rec["member_path"]
        if candidate.is_file():
            return candidate
    return None


def cache_get(rec: dict, stage: str) -> dict:
    return rec["cache"].get(stage, {})


def cache_set(rec: dict, stage: str, status: str, **extra) -> None:
    rec["cache"][stage] = {"status": status, "at": now(), **extra}


def cache_reset(rec: dict, stage: str | None = None) -> list[str]:
    """清除缓存，使对应阶段重做。stage 为 None 时清全部。返回被清除的阶段键。"""
    stages = list(rec["cache"]) if stage is None else [s for s in (stage_from_label(stage),) if s in rec["cache"]]
    for name in stages:
        rec["cache"].pop(name, None)
    rec["error"] = None
    return stages


def status_label(status: str) -> str:
    """阶段状态的中文标签。"""
    return STATUS_LABELS.get(status, status)


def _status_text(rec: dict, stage: str) -> str:
    entry = rec["cache"].get(stage)
    return status_label(entry["status"]) if entry else "未处理"


def to_csv(cat: dict) -> str:
    """一行一个「文件名 ↔ MD5」，便于用 Excel 核对。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for rec in sorted(cat["files"], key=lambda r: r["names"][0]["name"]):
        for entry in rec["names"]:
            writer.writerow([
                entry["name"], rec["md5"], rec["size"], rec["real_format"], rec["category"] or "未定",
                rec["region"], rec["branch"], rec["tier"] or "", _status_text(rec, "text"),
                _status_text(rec, "copy"), rec.get("archive_path") or "", rec["container"] or "",
                rec["first_seen"],
            ])
    return buffer.getvalue()
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_catalog.py -q`
Expected: `6 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/catalog.py tests/test_catalog.py
git commit -F - <<'EOF'
feat: 清单兼缓存台账

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 8: 近似去重标记与规则分类

**Files:**
- Create: `$SK/scripts/tangroot/dedupe.py`
- Create: `$SK/scripts/tangroot/classify.py`
- Test: `tests/test_classify_dedupe.py`

**Interfaces:**
- Consumes: `hashing.hamming`（Task 4），清单记录字段（Task 7）。
- Produces: `dedupe.near_duplicate_groups(hashes: dict[str, int]) -> list[list[str]]`；`dedupe.choose_canonical(members: list[dict]) -> dict`；`dedupe.mark_suspects(cat, hashes, lookup: dict[str, dict]) -> int`（把非正本的 `suspect_dup_of` 指向正本，并置 `classify.needs_ai = True`；**不改 `near_dup_of`**）；`dedupe.COPY_SUFFIX`。`classify.classify_by_name(name, media_type, cfg) -> dict`（键：`category` `region` `branch` `tier` `rule` `confidence` `needs_ai`）；`classify.inherit_container(rec, container) -> bool`——成员的类别、地域、支系、层级继承所属压缩包，`classify.rule="继承压缩包"`、`needs_ai=False`（继承来的类别不必复核；疑似重复仍会被单独标记）；`classify.UNDETERMINED`。

- [ ] **Step 1: 写失败的测试**

`tests/test_classify_dedupe.py`：

```python
"""近似去重标记与规则分类。"""
from tangroot.classify import UNDETERMINED, classify_by_name, inherit_container
from tangroot.config import load_config
from tangroot.dedupe import COPY_SUFFIX, choose_canonical, mark_suspects, near_duplicate_groups

CFG = load_config()


def test_关键词规则判定类别地域支系层级():
    result = classify_by_name("湖南永州三庙唐氏与外迁后裔世系代次排行字辈对照1.doc", "document", CFG)
    assert (result["category"], result["region"], result["branch"], result["tier"]) == ("zibei", "零陵", "三庙", "T1")
    assert result["needs_ai"] is False

    result = classify_by_name("5359.上海唐氏族谱： 不分卷.pdf", "pdf", CFG)
    assert (result["category"], result["region"], result["tier"]) == ("qita", "其他", "T3")

    result = classify_by_name("荣昌县双河镇唐氏永俊公宗支家谱.zip", "archive", CFG)
    assert (result["category"], result["region"], result["tier"]) == ("zupu", "川渝", "T2")  # 他乡之谱，T1 降 T2

    result = classify_by_name("唐氏明宗家谱.pdf", "pdf", CFG)
    assert (result["category"], result["region"], result["needs_ai"]) == ("zupu", UNDETERMINED, True)

    result = classify_by_name("某某母亲生病情况图片集.doc", "document", CFG)
    assert (result["category"], result["tier"]) == ("wuguan", "T4")


def test_判不出的留未定并交给复核():
    result = classify_by_name("IMG_20140508_122456.jpg", "image", CFG)
    assert result["category"] == UNDETERMINED
    assert result["tier"] is None and result["needs_ai"] is True
    assert classify_by_name("即将进入村庄.mp4", "video", CFG)["category"] == "yingxiang"


def test_压缩包成员继承压缩包的类别():
    container = {"file_id": "f-aaaaaaaa", "category": "zupu", "region": "零陵", "branch": "枫塘", "tier": "T1"}
    member = {"category": UNDETERMINED, "region": UNDETERMINED, "branch": UNDETERMINED, "tier": None, "classify": {}}
    assert inherit_container(member, container) is True
    assert (member["category"], member["branch"], member["tier"]) == ("zupu", "枫塘", "T1")
    assert member["classify"]["needs_ai"] is False  # 类别继承自压缩包，不必再复核


def test_副本后缀识别():
    assert COPY_SUFFIX.search("倡议书 (1).doc")
    assert COPY_SUFFIX.search("朝魁公 (1) (1).docx")
    assert not COPY_SUFFIX.search("姓氏寻源(1-3卷)-[清]张澍.pdf")


def _rec(file_id, width=100, height=100):
    return {"file_id": file_id, "width": width, "height": height, "names": [{"name": file_id}],
            "near_dup_of": None, "suspect_dup_of": None, "classify": {}}


def test_近似重复分组并选分辨率高的为正本():
    hashes = {"f-1": 0b11110000, "f-2": 0b11110001, "f-3": 0xFFFFFFFFFFFFFFFF}
    assert near_duplicate_groups(hashes) == [["f-1", "f-2"]]
    small, big = _rec("f-1", 640, 480), _rec("f-2", 4000, 3000)
    assert choose_canonical([small, big]) is big


def test_清单里只标记疑似重复_不合并():
    cat = {"files": [_rec("f-1", 640, 480), _rec("f-2", 4000, 3000)]}
    lookup = {r["file_id"]: r for r in cat["files"]}
    assert mark_suspects(cat, {"f-1": 0, "f-2": 1}, lookup) == 1
    assert cat["files"][0]["suspect_dup_of"] == "f-2"
    assert cat["files"][0]["near_dup_of"] is None  # 合并与否留给复核
    assert cat["files"][0]["classify"]["needs_ai"] is True
    assert cat["files"][1]["suspect_dup_of"] is None
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_classify_dedupe.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.classify'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/dedupe.py`：

```python
"""近似去重：感知哈希分组并选正本。只做标记，合并与否由复核确认。"""
from __future__ import annotations

import re

from tangroot.hashing import hamming

NEAR_THRESHOLD = 6
COPY_SUFFIX = re.compile(r"\s*\(\d+\)(?=\.[^.]*$)")  # 文件名末尾的 (1)、(2) 等副本后缀


def near_duplicate_groups(hashes: dict[str, int], threshold: int = NEAR_THRESHOLD) -> list[list[str]]:
    """hashes：{file_id: 感知哈希}。返回若干组，每组是 ≥2 个疑似同页的 file_id。"""
    ids = sorted(hashes)
    parent = {i: i for i in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for index, a in enumerate(ids):
        for b in ids[index + 1:]:
            if hamming(hashes[a], hashes[b]) <= threshold:
                parent[find(b)] = find(a)
    groups: dict[str, list[str]] = {}
    for i in ids:
        groups.setdefault(find(i), []).append(i)
    return [group for group in groups.values() if len(group) > 1]


def choose_canonical(members: list[dict]) -> dict:
    """正本：像素面积最大者；并列取不带副本后缀的文件名；再并列取文件名字典序最小者。"""
    def key(rec):
        area = (rec.get("width") or 0) * (rec.get("height") or 0)
        name = rec["names"][0]["name"]
        return (-area, bool(COPY_SUFFIX.search(name)), name)

    return sorted(members, key=key)[0]


def mark_suspects(cat: dict, hashes: dict[str, int], lookup: dict[str, dict]) -> int:
    """在清单里标记疑似重复：非正本的 suspect_dup_of 指向正本。返回本次标记的数量。"""
    marked = 0
    for group in near_duplicate_groups(hashes):
        members = [lookup[i] for i in group]
        canonical = choose_canonical(members)
        for rec in members:
            if rec.get("dup_rejected_of") == canonical["file_id"]:
                continue  # 该记录只驳回过与「这个正本」的重复；新正本仍会标记
            if rec is not canonical and not rec["near_dup_of"]:
                rec["suspect_dup_of"] = canonical["file_id"]
                rec["classify"]["needs_ai"] = True
                marked += 1
    return marked
```

`$SK/scripts/tangroot/classify.py`：

```python
"""规则分类：按文件名关键词推断内容类别、地域、支系、层级。判不出的留「未定」，交给复核。"""
from __future__ import annotations

UNDETERMINED = "未定"


def _first_match(groups: dict[str, list[str]], name: str) -> str:
    for key, keywords in groups.items():
        if any(keyword in name for keyword in keywords):
            return key
    return UNDETERMINED


def classify_by_name(name: str, media_type: str, cfg: dict) -> dict:
    rules = cfg["classification"]
    hit = next((r for r in rules["rules"] if any(k in name for k in r["any"])), None)
    if hit:
        category, rule, confidence = hit["category"], hit["id"], "high"
    elif media_type == "video":
        category, rule, confidence = "yingxiang", "视频", "medium"
    else:
        category, rule, confidence = rules["unknown_category"], None, "low"
    region = _first_match(rules["regions"], name)
    branch = _first_match(rules["branches"], name)
    tier = rules["tier_defaults"].get(category)
    if tier == "T1" and category in rules["downgrade_t1_categories"] and region not in rules["keep_t1_regions"]:
        tier = "T2"
    needs_ai = hit is None or (category == "zupu" and region == UNDETERMINED)
    return {"category": category, "region": region, "branch": branch, "tier": tier,
            "rule": rule, "confidence": confidence, "needs_ai": needs_ai}


def inherit_container(rec: dict, container: dict) -> bool:
    """压缩包成员判不出的字段继承所属压缩包（类别、地域、支系、层级）。"""
    if not container.get("category") or container["category"] == UNDETERMINED:
        return False
    changed = False
    if rec["category"] == UNDETERMINED:
        rec["category"], rec["tier"] = container["category"], container["tier"]
        rec["classify"] = {"by": "rule", "rule": "继承压缩包", "confidence": "medium",
                           "needs_ai": bool(rec["classify"].get("needs_ai"))}  # 疑似重复的标记要留着
        changed = True
    for key in ("region", "branch"):
        if rec[key] == UNDETERMINED and container.get(key) != UNDETERMINED:
            rec[key] = container[key]
            changed = True
    return changed
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_classify_dedupe.py -q`
Expected: `6 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/dedupe.py .claude/skills/tang-root/scripts/tangroot/classify.py tests/test_classify_dedupe.py
git commit -F - <<'EOF'
feat: 近似去重标记与规则分类

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 9: 命令 scan（盘点）

**Files:**
- Create: `tests/helpers.py`
- Create: `$SK/scripts/tangroot/scan.py`
- Modify: `$SK/scripts/tangroot/commands.py`
- Test: `tests/test_scan.py`

**Interfaces:**
- Consumes: `hashing.md5_file` / `phash64`、`formats.sniff`、`unpack.extract`、`catalog.*`、`dedupe.mark_suspects`、`classify.classify_by_name` / `inherit_container`、`config.load_config` / `paths_of`、`cli.register`。
- Produces: `scan.run_scan(paths, src: Path) -> Counter`（统计键：`顶层文件` `已解包` `解包命中缓存` `解包失败` `疑似重复标记` `继承压缩包类别` `记录总数` `文件名总数` `待复核`）；CLI `scan --src <源目录>`，退出码 0 成功、2 表示源目录不存在。命令模块的写法是后续所有命令的范式：写一个接收 parser 的函数 `_add_xxx`（docstring 即帮助文字，内部加参数并 `set_defaults(func=run)`），在它**定义之后**调用 `cli.register("名字", _add_xxx)` 登记——不要写成装饰器，函数定义之前取不到这个名字；并在 `commands.py` 加一行导入。测试辅助 `helpers.make_image(path, color, size, **save_kwargs)`、`helpers.jpeg_bytes(color, size)`、`helpers.make_pdf(path, text, pages, cjk)`。

- [ ] **Step 1: 写失败的测试**

`tests/helpers.py`：

```python
"""造测试用的各类文件。"""
import io
from pathlib import Path

import pymupdf
from PIL import Image


def make_image(path: Path, color=(255, 255, 255), size=(320, 240), **save_kwargs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, **save_kwargs)
    return path


def jpeg_bytes(color=(255, 255, 255), size=(64, 48)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "JPEG")
    return buffer.getvalue()


def make_pdf(path: Path, text: str = "Tang genealogy test page", pages: int = 1, cjk: bool = False) -> Path:
    """生成文字版 PDF。cjk=True 时用内置中文字体，取出的文字层含中文。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page().insert_text((72, 72), text, fontname="china-s" if cjk else "helv")
    doc.save(path)
    doc.close()
    return path
```

`tests/test_scan.py`：

```python
"""命令 scan：盘点、解包、去重标记、规则分类。"""
import zipfile
from pathlib import Path

import yaml
from PIL import Image

from helpers import jpeg_bytes, make_image, make_pdf

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _make_source(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")
    (src / "零陵县志 (1).pdf").write_bytes((src / "零陵县志.pdf").read_bytes())  # 精确重复
    make_image(src / "IMG_0001.jpg", color=(200, 30, 30))
    Image.new("RGB", (320, 240), (200, 30, 30)).save(src / "QQ图片.jpg", quality=60)  # 同图不同压缩：近似重复
    (src / "倡议书.doc").write_bytes(OLE_MAGIC + b"\x00" * 40)  # 伪 OLE 文件
    with zipfile.ZipFile(src / "枫塘谱书.zip", "w") as archive:
        archive.writestr("谱书/p1.jpg", jpeg_bytes((30, 30, 200)))
        archive.writestr("谱书/p2.jpg", jpeg_bytes((30, 200, 30)))
    return src


def _catalog(project: Path) -> dict:
    return yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))


def _by_name(cat: dict) -> dict:
    return {n["name"]: rec for rec in cat["files"] for n in rec["names"]}


def test_scan_登记去重解包并分类(cli, tmp_path):
    src = _make_source(tmp_path)
    project = tmp_path / "proj"
    result = cli("--root", project, "scan", "--src", src)
    assert result.returncode == 0, result.stderr
    assert "7 条记录" in result.stdout

    cat = _catalog(project)
    by_name = _by_name(cat)
    assert by_name["零陵县志.pdf"] is by_name["零陵县志 (1).pdf"]  # 同内容别名
    assert by_name["零陵县志.pdf"]["category"] == "guanfang"
    assert by_name["零陵县志.pdf"]["pages"] == 1
    assert by_name["倡议书.doc"]["category"] == "shiwu"
    assert by_name["倡议书.doc"]["real_format"] == "ole"
    assert by_name["IMG_0001.jpg"]["width"] == 320
    assert by_name["QQ图片.jpg"]["suspect_dup_of"] == by_name["IMG_0001.jpg"]["file_id"]
    assert by_name["QQ图片.jpg"]["near_dup_of"] is None
    assert by_name["枫塘谱书.zip"]["cache"]["unpack"]["status"] == "done"
    assert by_name["p1.jpg"]["container"] == by_name["枫塘谱书.zip"]["file_id"]
    assert (by_name["p1.jpg"]["category"], by_name["p1.jpg"]["region"], by_name["p1.jpg"]["tier"]) == ("zupu", "零陵", "T1")
    assert (project / "work" / "unpacked" / by_name["枫塘谱书.zip"]["file_id"] / "谱书" / "p1.jpg").is_file()


def test_scan_重复运行命中解包缓存(cli, tmp_path):
    src = _make_source(tmp_path)
    project = tmp_path / "proj"
    cli("--root", project, "scan", "--src", src)
    result = cli("--root", project, "scan", "--src", src)
    assert result.returncode == 0, result.stderr
    assert "解包命中缓存：1" in result.stdout
    assert "已解包：" not in result.stdout


def test_scan_源目录不存在时报错(cli, tmp_path):
    result = cli("--root", tmp_path / "proj", "scan", "--src", tmp_path / "nope")
    assert result.returncode == 2
    assert "不存在" in result.stdout
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_scan.py -q`
Expected: FAIL——第一个用例 `assert "7 条记录" in result.stdout` 不成立（命令行还不认识 `scan`，打印的是用法）。

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/scan.py`：

```python
"""命令 scan：盘点——MD5、真实格式、解包、去重标记、规则分类。幂等，可重复运行。"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image

from tangroot import catalog, cli, classify, unpack
from tangroot.config import load_config, paths_of
from tangroot.dedupe import mark_suspects
from tangroot.formats import sniff
from tangroot.hashing import md5_file, phash64

ARCHIVE_FORMATS = {"zip", "rar", "7z"}
JUNK_NAMES = {"thumbs.db", "desktop.ini"}  # 系统垃圾文件：不登记，免得污染待复核队列
SUMMARY_KEYS = ("顶层文件", "登记失败", "已解包", "解包命中缓存", "解包失败", "疑似重复标记", "继承压缩包类别")


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")


def _register_file(cat: dict, path: Path, container: dict | None = None, member_path: str | None = None) -> dict:
    fmt = sniff(path)
    return catalog.upsert(
        cat, md5=md5_file(path), path=path, size=path.stat().st_size, mtime=_mtime(path),
        real_format=fmt.real_format, media_type=fmt.media_type, encoding=fmt.encoding,
        container=container["file_id"] if container else None, member_path=member_path,
    )


def _fill_media_info(rec: dict, paths) -> None:
    """补齐图片像素与 PDF 页数；文件损坏时记下原因，盘点继续。"""
    if rec["width"] is not None or rec["pages"] is not None:
        return
    source = catalog.source_path(rec, paths)
    if source is None:
        return
    try:
        if rec["media_type"] == "image":
            with Image.open(source) as image:
                rec["width"], rec["height"] = image.size
        elif rec["real_format"] == "pdf":
            import pymupdf

            with pymupdf.open(source) as doc:
                rec["pages"] = doc.page_count
        rec["error"] = None  # 本次处理成功：清除旧的失败记录，避免 done 与 error 并存
    except Exception as exc:
        rec["error"] = f"读取媒体信息失败：{exc}"


def run_scan(paths, src: Path) -> Counter:
    cfg = load_config()
    cat = catalog.load(paths.catalog_yaml)
    cat["source_dir"] = str(src)
    stats = Counter()

    # 1. 顶层文件
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        if path.name.lower() in JUNK_NAMES:
            continue
        try:
            _register_file(cat, path)
        except Exception as exc:
            stats["登记失败"] += 1  # 单个文件登记失败（下载未完成、权限等）不拖垮整个扫描
            print(f"  ！登记失败：{path.name}：{exc}")
            continue
        stats["顶层文件"] += 1

    # 2. 解包（命中缓存则跳过）
    for rec in list(cat["files"]):
        if rec["container"] is not None or rec["real_format"] not in ARCHIVE_FORMATS:
            continue
        if catalog.cache_get(rec, "unpack").get("status") == "done":
            stats["解包命中缓存"] += 1
            continue
        source = catalog.source_path(rec, paths)
        dest = paths.unpacked / rec["file_id"]
        rec["error"] = None  # 每次尝试都从干净状态开始，失败再写入
        try:
            result = unpack.extract(source, rec["real_format"], dest)
            for member in result.files:
                _register_file(cat, member, container=rec, member_path=member.relative_to(dest).as_posix())
            catalog.cache_set(rec, "unpack", "done", files=len(result.files), skipped=result.skipped)
            stats["已解包"] += 1
        except Exception as exc:
            catalog.cache_set(rec, "unpack", "failed", error=str(exc))
            rec["error"] = f"解包失败：{exc}"
            stats["解包失败"] += 1

    # 3. 媒体信息与疑似重复
    lookup = {rec["file_id"]: rec for rec in cat["files"]}
    hashes: dict[str, int] = {}
    for rec in cat["files"]:
        _fill_media_info(rec, paths)
        if rec["media_type"] == "image" and not rec["near_dup_of"]:
            source = catalog.source_path(rec, paths)
            if source is not None:
                try:
                    with Image.open(source) as image:
                        hashes[rec["file_id"]] = phash64(image)
                    rec["error"] = None
                except Exception as exc:
                    rec["error"] = f"无法读取图片：{exc}"
    stats["疑似重复标记"] = mark_suspects(cat, hashes, lookup)

    # 4. 规则分类：只覆盖规则判定的记录，AI 与用户做过的判定保留
    for rec in cat["files"]:
        if rec["classify"].get("by") in ("ai", "user"):
            continue
        info = classify.classify_by_name(rec["names"][0]["name"], rec["media_type"], cfg)
        rec.update(category=info["category"], region=info["region"], branch=info["branch"], tier=info["tier"])
        needs_ai = info["needs_ai"] or bool(rec["suspect_dup_of"])
        rec["classify"] = {"by": "rule", "rule": info["rule"], "confidence": info["confidence"], "needs_ai": needs_ai}
        if rec["container"] and classify.inherit_container(rec, lookup[rec["container"]]):
            stats["继承压缩包类别"] += 1
        catalog.cache_set(rec, "scan", "done")

    catalog.save(cat, paths)
    stats["记录总数"] = len(cat["files"])
    stats["文件名总数"] = sum(len(r["names"]) for r in cat["files"])
    stats["待复核"] = sum(1 for r in cat["files"] if r["classify"].get("needs_ai") and not r["near_dup_of"])
    return stats


def _report(stats: Counter, cat: dict) -> None:
    print(f"清单：{stats['记录总数']} 条记录，{stats['文件名总数']} 个文件名 → archive/catalog.yaml、archive/catalog.csv")
    for key in SUMMARY_KEYS:
        if stats[key]:
            print(f"  {key}：{stats[key]}")
    by_category = Counter(r["category"] or classify.UNDETERMINED for r in cat["files"])
    print("  内容类别：" + "，".join(f"{k} {v}" for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])))
    print(f"  待复核：{stats['待复核']} 条（下一步：extract-text，然后 review prepare）")
    for rec in [r for r in cat["files"] if r.get("error")][:20]:
        print(f"  ！{rec['names'][0]['name']}：{rec['error']}")


def run(args) -> int:
    src = Path(args.src).resolve()  # 绝对路径：清单里存的路径与当前工作目录无关
    if not src.is_dir():
        print(f"源目录不存在：{src}")
        return 2
    paths = paths_of(args)
    stats = run_scan(paths, src)
    _report(stats, catalog.load(paths.catalog_yaml))
    return 0


def _add_scan(parser) -> None:
    """盘点源目录：MD5、真实格式、解包、去重标记、规则分类。"""
    parser.add_argument("--src", required=True, help="源目录（只读）")
    parser.set_defaults(func=run)


cli.register("scan", _add_scan)
```

`$SK/scripts/tangroot/commands.py` 整体替换为：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
from tangroot import bootstrap  # noqa: F401
from tangroot import scan  # noqa: F401
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_scan.py -q`
Expected: `3 passed`

- [ ] **Step 5: 提交**

```bash
git add tests/helpers.py tests/test_scan.py .claude/skills/tang-root/scripts/tangroot/scan.py .claude/skills/tang-root/scripts/tangroot/commands.py
git commit -F - <<'EOF'
feat: 命令 scan 盘点源目录

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 10: 命令 cache（核对、查询、重置）

**Files:**
- Create: `$SK/scripts/tangroot/cache_cmd.py`
- Modify: `$SK/scripts/tangroot/commands.py`（加一行 `from tangroot import cache_cmd  # noqa: F401`）
- Test: `tests/test_cache_cmd.py`

**Interfaces:**
- Consumes: `catalog.record` / `records_by_name` / `upsert` / `cache_reset` / `label`、`hashing.md5_file`、`config.paths_of`、`cli.register`。
- Produces: `cache_cmd.verify(cat, directory: Path) -> list[dict]`（每项 `{name, md5, verdict, file_id}`，`verdict` 取 `已处理` / `新别名` / `内容已变` / `新文件`）；`cache_cmd.apply_aliases(cat, results, directory) -> int`。CLI：`cache verify --dir <目录> [--update]`、`cache lookup <关键字>`、`cache reset <MD5|file_id|文件名> [--stage 阶段]`。verify 的汇总行格式为 `已处理：N    新别名：N    内容已变：N    新文件：N`。

- [ ] **Step 1: 写失败的测试**

`tests/test_cache_cmd.py`：

```python
"""命令 cache：按「文件名 ↔ MD5」核对、查询、重置。"""
from pathlib import Path

import yaml

from helpers import make_image, make_pdf


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")
    make_image(src / "三胜字辈表.jpg")
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    return project, src


def _record(project: Path, name: str) -> dict:
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    return next(r for r in cat["files"] if r["names"][0]["name"] == name)


def test_verify_区分四种情况(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    (src / "零陵县志 (1).pdf").write_bytes((src / "零陵县志.pdf").read_bytes())  # 新别名
    (src / "三胜字辈表.jpg").write_bytes(b"changed content")  # 同名、内容已变
    (src / "新资料.txt").write_text("唐氏", encoding="utf-8")  # 新文件
    result = cli("--root", project, "cache", "verify", "--dir", src)
    assert result.returncode == 0, result.stderr
    assert "已处理：1    新别名：1    内容已变：1    新文件：1" in result.stdout
    assert "[内容已变] 三胜字辈表.jpg" in result.stdout


def test_verify_update_把新别名写回清单(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    (src / "零陵县志 (1).pdf").write_bytes((src / "零陵县志.pdf").read_bytes())
    result = cli("--root", project, "cache", "verify", "--dir", src, "--update")
    assert result.returncode == 0, result.stderr
    assert [n["name"] for n in _record(project, "零陵县志.pdf")["names"]] == ["零陵县志.pdf", "零陵县志 (1).pdf"]


def test_lookup_显示文件名_MD5_与各阶段状态(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "cache", "lookup", "零陵县志")
    assert result.returncode == 0, result.stderr
    assert "零陵县志.pdf" in result.stdout and "盘点：完成" in result.stdout


def test_reset_只清指定阶段(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "cache", "reset", "零陵县志.pdf", "--stage", "盘点")
    assert result.returncode == 0, result.stderr
    assert "已清除" in result.stdout
    assert "scan" not in _record(project, "零陵县志.pdf")["cache"]
    assert "scan" in _record(project, "三胜字辈表.jpg")["cache"]  # 其他记录不受影响
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cache_cmd.py -q`
Expected: FAIL——第一个用例的 returncode 不为 0（命令行还不认识 `cache`）。

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/cache_cmd.py`：

```python
"""命令 cache：按「文件名 ↔ MD5」核对、查询、重置。"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import yaml

from tangroot import catalog, cli
from tangroot.config import paths_of
from tangroot.hashing import md5_file

VERDICTS = ("已处理", "新别名", "内容已变", "新文件")


def verify(cat: dict, directory: Path) -> list[dict]:
    """把目录里的每个文件与清单逐个对照。"""
    known_names = {n["name"] for r in cat["files"] for n in r["names"]}
    results = []
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        md5 = md5_file(path)
        rec = catalog.record(cat, md5)
        if rec is not None and any(n["name"] == path.name for n in rec["names"]):
            verdict = "已处理"
        elif rec is not None:
            verdict = "新别名"
        elif path.name in known_names:
            verdict = "内容已变"
        else:
            verdict = "新文件"
        results.append({"name": path.name, "md5": md5, "verdict": verdict,
                        "file_id": rec["file_id"] if rec else None})
    return results


def apply_aliases(cat: dict, results: list[dict], directory: Path) -> int:
    """把“新别名”（同内容、新文件名）写回清单。"""
    added = 0
    for item in results:
        if item["verdict"] != "新别名":
            continue
        path = next(directory.rglob(item["name"]))
        rec = catalog.record(cat, item["md5"])
        catalog.upsert(cat, md5=item["md5"], path=path, size=path.stat().st_size, mtime=rec["mtime"],
                       real_format=rec["real_format"], media_type=rec["media_type"],
                       container=rec["container"], member_path=rec["member_path"])
        added += 1
    return added


def _resolve(cat: dict, key: str) -> dict | None:
    """按 MD5 / file_id 精确取一条；否则按文件名片段匹配，恰有一条才返回。"""
    rec = catalog.record(cat, key)
    if rec is not None:
        return rec
    matches = [r for r in cat["files"] if any(key in n["name"] for n in r["names"])]
    if len(matches) != 1:
        print(f"“{key}”匹配到 {len(matches)} 条记录，请写得更确切些，或改用完整 MD5。")
        return None
    return matches[0]


def run_verify(args) -> int:
    directory = Path(args.dir)
    if not directory.is_dir():
        print(f"目录不存在：{directory}")
        return 2
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    results = verify(cat, directory)
    counts = Counter(r["verdict"] for r in results)
    print(f"核对目录：{directory}")
    print("  " + "    ".join(f"{v}：{counts[v]}" for v in VERDICTS))
    for item in results:
        if item["verdict"] != "已处理":
            print(f"  [{item['verdict']}] {item['name']}    MD5={item['md5']}" + (f"    正本 {item['file_id']}" if item["file_id"] else ""))
    if args.update:
        added = apply_aliases(cat, results, directory)
        catalog.save(cat, paths)
        print(f"  已把 {added} 个新别名写回清单")
    return 0


def run_lookup(args) -> int:
    cat = catalog.load(paths_of(args).catalog_yaml)
    rec = _resolve(cat, args.key)
    if rec is None:
        return 2
    print(yaml.safe_dump(rec, allow_unicode=True, sort_keys=False, width=200).rstrip())
    if rec["cache"]:
        print("阶段：" + "；".join(
            f"{catalog.label(stage)}：{catalog.status_label(entry['status'])}" for stage, entry in rec["cache"].items()))
    return 0


def run_reset(args) -> int:
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    rec = _resolve(cat, args.key)
    if rec is None:
        return 2
    try:
        stages = catalog.cache_reset(rec, args.stage)
    except ValueError as exc:
        print(exc)
        return 2
    catalog.save(cat, paths)
    names = "、".join(catalog.label(s) for s in stages) or "（无可清除的缓存）"
    print(f"已清除 {rec['file_id']}（{rec['names'][0]['name']}）的缓存：{names}")
    return 0


def _add_cache(parser) -> None:
    """缓存核对：verify 逐文件对照，lookup 查询，reset 清除以便重做。"""
    actions = parser.add_subparsers(dest="action", metavar="<操作>")
    check = actions.add_parser("verify", help="把目录里的文件与清单逐个对照")
    check.add_argument("--dir", required=True, help="要核对的目录")
    check.add_argument("--update", action="store_true", help="把“新别名”写回清单")
    check.set_defaults(func=run_verify)
    find = actions.add_parser("lookup", help="按 MD5、file_id 或文件名查记录")
    find.add_argument("key")
    find.set_defaults(func=run_lookup)
    clear = actions.add_parser("reset", help="清除记录的阶段缓存，使其重做")
    clear.add_argument("key", help="MD5、file_id 或文件名")
    clear.add_argument("--stage", help="只清该阶段（写中文标签或英文键）；省略则清全部")
    clear.set_defaults(func=run_reset)


cli.register("cache", _add_cache)
```

`$SK/scripts/tangroot/commands.py`：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
from tangroot import bootstrap  # noqa: F401
from tangroot import cache_cmd  # noqa: F401
from tangroot import scan  # noqa: F401
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cache_cmd.py -q`
Expected: `4 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/cache_cmd.py .claude/skills/tang-root/scripts/tangroot/commands.py tests/test_cache_cmd.py
git commit -F - <<'EOF'
feat: 命令 cache 按文件名与 MD5 核对、查询、重置

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 11: 文本抽取（txt / rtf / docx / xlsx）

**Files:**
- Create: `$SK/scripts/tangroot/extract/__init__.py`
- Create: `$SK/scripts/tangroot/extract/txt_text.py`
- Create: `$SK/scripts/tangroot/extract/rtf_text.py`
- Create: `$SK/scripts/tangroot/extract/docx_text.py`
- Create: `$SK/scripts/tangroot/extract/xlsx_text.py`
- Create: `$SK/scripts/tangroot/extract/media.py`
- Create: `$SK/scripts/tangroot/extract/dispatch.py`
- Test: `tests/test_extract_text.py`

**Interfaces:**
- Consumes: `formats.detect_text_encoding`（Task 5）。
- Produces: `dispatch.Extracted`（数据类：`text: str`、`images: list[Path]`、`engine: str`、`warning: str | None`）；`dispatch.extract_document(path, real_format, encoding=None, outdir=None) -> Extracted`（`outdir` 下建 `images/` 放内嵌图片，命名为 `img-01.png` 这类；格式不支持抛 `ValueError`）；`dispatch.TEXT_FORMATS`；`xlsx_text.format_sheet(title, rows) -> list[str]`；`docx_text.extract_docx(path) -> tuple[str, str]`（正文、取文方式；python-docx 打不开的损坏文件退回直读 `word/document.xml`）。表格一律转成 Markdown 表格，首行之后插入分隔行，保证能渲染。

- [ ] **Step 1: 写失败的测试**

`tests/test_extract_text.py`：

```python
"""文本文档抽取：txt、rtf、docx、xlsx。"""
import zipfile

import docx
import openpyxl
import pytest

from tangroot.extract.dispatch import extract_document
from tangroot.extract.docx_text import extract_docx
from helpers import make_image


def test_txt_按编码读取(tmp_path):
    utf8 = tmp_path / "a.txt"
    utf8.write_text("唐氏字辈\n", encoding="utf-8")
    gb = tmp_path / "b.txt"
    gb.write_bytes("唐氏字辈\n".encode("gb18030"))
    assert extract_document(utf8, "txt", "utf-8-sig").text == "唐氏字辈\n"
    assert extract_document(gb, "txt", "gb18030").text == "唐氏字辈\n"


def test_rtf_转出中文(tmp_path):
    path = tmp_path / "谱.doc"  # 扩展名是 doc，内容其实是 RTF
    path.write_bytes(b"{\\rtf1\\ansi{\\fonttbl{\\f0 SimSun;}}\\f0 \\u21776?\\u27663?\\par \\'cc\\'c6\\'ca\\'cf\\par {\\*\\generator X}done}")
    assert extract_document(path, "rtf").text == "唐氏\n唐氏\ndone"


def test_docx_按顺序取段落与表格并抽出图片(tmp_path):
    make_image(tmp_path / "pic.png", color=(10, 20, 30))
    path = tmp_path / "谱.docx"
    document = docx.Document()
    document.add_paragraph("零陵唐氏世系")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "世次", "字辈"
    table.cell(1, 0).text, table.cell(1, 1).text = "一", "胜"
    document.add_picture(str(tmp_path / "pic.png"))
    document.save(path)
    result = extract_document(path, "docx", outdir=tmp_path / "out")
    assert result.text.splitlines() == ["零陵唐氏世系", "| 世次 | 字辈 |", "|---|---|", "| 一 | 胜 |"]
    assert [p.name for p in result.images] == ["img-01.png"]
    assert (tmp_path / "out" / "images" / "img-01.png").is_file()
    assert result.engine == "python-docx" and result.warning is None


def test_xlsx_转成表格(tmp_path):
    path = tmp_path / "字辈.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "零陵"
    sheet.append(["世次", "字辈", 1])
    sheet.append(["一", "胜", 2.0])
    sheet.append([None, None, None])  # 全空的行跳过
    workbook.save(path)
    assert extract_document(path, "xlsx").text.splitlines() == [
        "## 工作表：零陵", "| 列1 | 列2 | 列3 |", "|---|---|---|", "| 世次 | 字辈 | 1 |", "| 一 | 胜 | 2 |"]


def test_不是文本文档格式时抛错(tmp_path):
    with pytest.raises(ValueError):
        extract_document(tmp_path / "a.jpg", "jpeg")


def test_docx_损坏时退回直读正文_xml(tmp_path):
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           "<w:body><w:p><w:r><w:t>唐氏永俊公宗支</w:t></w:r></w:p></w:body></w:document>").encode("utf-8")
    path = tmp_path / "残缺.docx"  # 只有正文，没有 [Content_Types].xml：python-docx 打不开
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)
    text, engine = extract_docx(path)
    assert text == "唐氏永俊公宗支"
    assert "直读" in engine
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_extract_text.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.extract'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/extract/__init__.py`：

```python
"""文本抽取：把自带文本的文档格式转成 Markdown 文本，并抽出内嵌图片。"""
```

`$SK/scripts/tangroot/extract/txt_text.py`：

```python
"""txt：按检测到的编码读取。"""
from __future__ import annotations

from pathlib import Path

from tangroot.formats import detect_text_encoding


def extract_txt(path: Path, encoding: str | None = None) -> str:
    raw = path.read_bytes()
    encoding = encoding or detect_text_encoding(raw[:65536]) or "utf-8"
    return raw.decode(encoding, errors="replace").replace("\r\n", "\n").replace("\r", "\n")
```

`$SK/scripts/tangroot/extract/rtf_text.py`：

```python
"""rtf：用 striprtf 转纯文本。\\'xx 十六进制转义按 GB18030 解码——中文 Windows 上的 RTF 用的是 GBK 代码页。"""
from __future__ import annotations

from pathlib import Path

from striprtf.striprtf import rtf_to_text


def extract_rtf(path: Path) -> str:
    text = rtf_to_text(path.read_bytes().decode("latin-1"), encoding="gb18030", errors="replace")
    return text.replace("\r\n", "\n").strip("\n")
```

`$SK/scripts/tangroot/extract/docx_text.py`：

```python
"""docx：按正文顺序取段落与表格。python-docx 打不开的文件（关系项缺失等）退回直读 word/document.xml。"""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree

import docx


def _cell_text(cell) -> str:
    return "".join(node.text or "" for node in cell.iter() if _local(node) == "t").strip().replace("\n", " ").replace("|", "／")


def _table_lines(table) -> list[str]:
    rows = []
    for row in table.iter():
        if _local(row) == "tr":
            cells = [_cell_text(cell) for cell in row if _local(cell) == "tc"]
            if not any(cells):  # 全空的行跳过
                continue
            rows.append("| " + " | ".join(cells) + " |")
    if rows:
        rows.insert(1, "|" + "---|" * (rows[0].count("|") - 1))
    return rows


def _paragraph_text(paragraph) -> str:
    return "".join(node.text or "" for node in paragraph.iter() if _local(node) == "t").strip()


def _local(element) -> str:
    tag = getattr(element, "tag", "")
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""  # XML 注释的 tag 是函数，跳过


def _lines_from_body(body) -> list[str]:
    """按正文顺序把段落与表格转成文本行；内容控件（sdt）里的内容一并取出。"""
    lines: list[str] = []
    for child in body:  # 直接迭代子元素：python-docx 的 lxml 元素与标准库 Element 都支持
        tag = _local(child)
        if tag == "p":
            text = _paragraph_text(child)
            if text:
                lines.append(text)
        elif tag == "tbl":
            lines.extend(_table_lines(child))
            lines.append("")
        elif tag == "sdt":
            content = next((node for node in child.iter() if _local(node) == "sdtContent"), None)
            if content is not None:
                lines.extend(_lines_from_body(content))
    return lines


def _from_xml(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    body = next((node for node in root.iter() if _local(node) == "body"), root)
    return _lines_from_body(body)


def extract_docx(path: Path) -> tuple[str, str]:
    """返回 (正文, 取文方式)。"""
    try:
        document = docx.Document(str(path))
    except Exception:  # 关系项缺失等损坏：退回直读正文 XML
        lines = _from_xml(path)
        return "\n".join(lines).strip("\n"), "word/document.xml 直读（python-docx 打不开）"
    return "\n".join(_lines_from_body(document.element.body)).strip("\n"), "python-docx"
```

`$SK/scripts/tangroot/extract/xlsx_text.py`：

```python
"""xlsx：用 openpyxl 按工作表转 Markdown 表格。"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import openpyxl


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        midnight = (value.hour, value.minute, value.second) == (0, 0, 0)
        return value.strftime("%Y-%m-%d" if midnight else "%Y-%m-%d %H:%M:%S")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip().replace("\n", " ").replace("|", "／")


def format_sheet(title: str, rows) -> list[str]:
    """一个工作表转成 Markdown 表格：全空的行跳过，表头用“列1、列2…”占位。"""
    lines = [f"## 工作表：{title}"]
    body = []
    for row in rows:
        cells = [cell_text(value) for value in row]
        while cells and not cells[-1]:
            cells.pop()
        if cells:
            body.append(cells)
    if body:
        width = max(len(cells) for cells in body)
        lines.append("| " + " | ".join(f"列{i}" for i in range(1, width + 1)) + " |")
        lines.append("|" + "---|" * width)
        lines.extend("| " + " | ".join(cells + [""] * (width - len(cells))) + " |" for cells in body)
    lines.append("")
    return lines


def extract_xlsx(path: Path) -> str:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    lines: list[str] = []
    for sheet in workbook.worksheets:
        lines.extend(format_sheet(sheet.title, sheet.iter_rows(values_only=True)))
    workbook.close()
    return "\n".join(lines).strip("\n")
```

`$SK/scripts/tangroot/extract/media.py`：

```python
"""从 zip 类文档（docx / xlsx / pptx）里抽出内嵌图片。"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path


def _natural_key(name: str):
    """image2 排在 image10 前面：按数字大小而不是字典序。"""
    return [(0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", name)]


def extract_zip_media(path: Path, prefix: str, outdir: Path) -> list[Path]:
    with zipfile.ZipFile(path) as archive:
        members = sorted((n for n in archive.namelist() if n.startswith(prefix) and not n.endswith("/")),
                         key=_natural_key)
        if not members:
            return []  # 没有内嵌图片就不建目录
        outdir.mkdir(parents=True, exist_ok=True)
        written = []
        for index, name in enumerate(members, 1):
            target = outdir / f"img-{index:02d}{Path(name).suffix.lower()}"
            target.write_bytes(archive.read(name))
            written.append(target)
    return written
```

`$SK/scripts/tangroot/extract/dispatch.py`（本任务先支持四种，Task 12 再补全）：

```python
"""按真实格式分派文本抽取，并抽出内嵌图片。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tangroot.extract.docx_text import extract_docx
from tangroot.extract.media import extract_zip_media
from tangroot.extract.rtf_text import extract_rtf
from tangroot.extract.txt_text import extract_txt
from tangroot.extract.xlsx_text import extract_xlsx

TEXT_FORMATS = {"txt", "rtf", "docx", "xlsx"}


@dataclass
class Extracted:
    text: str
    images: list[Path] = field(default_factory=list)
    engine: str = ""  # 取文方式，写进归档文件头
    warning: str | None = None  # 取文不完全的原因


def extract_document(path: Path, real_format: str, encoding: str | None = None, outdir: Path | None = None) -> Extracted:
    """只处理自带文本的格式；real_format 不在 TEXT_FORMATS 里时抛 ValueError。"""
    if real_format not in TEXT_FORMATS:
        raise ValueError(f"不是文本文档格式：{real_format}")
    if real_format in ("docx", "xlsx", "pptx") and outdir is None:
        raise ValueError("zip 类文档必须提供 outdir 存放内嵌图片，避免相邻文件相互覆盖")
    images_dir = (outdir or path.parent) / "images"
    if real_format == "docx":
        text, engine = extract_docx(path)
        return Extracted(text, extract_zip_media(path, "word/media/", images_dir), engine)
    if real_format == "xlsx":
        return Extracted(extract_xlsx(path), extract_zip_media(path, "xl/media/", images_dir), "openpyxl")
    if real_format == "rtf":
        return Extracted(extract_rtf(path), [], "striprtf")
    return Extracted(extract_txt(path, encoding), [], "文本文件")
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_extract_text.py -q`
Expected: `6 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/extract tests/test_extract_text.py
git commit -F - <<'EOF'
feat: 文本抽取 txt/rtf/docx/xlsx

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 12: 文本抽取（xls / doc / wps / ppt）与内嵌图片

**Files:**
- Create: `$SK/scripts/tangroot/extract/xls_text.py`
- Create: `$SK/scripts/tangroot/extract/ole_text.py`
- Create: `$SK/scripts/tangroot/extract/ole_text.js`
- Create: `$SK/scripts/tangroot/extract/ole_images.py`
- Modify: `$SK/scripts/tangroot/extract/dispatch.py`（整文件替换）
- Test: `tests/test_extract_ole.py`

**Interfaces:**
- Consumes: `xlsx_text.format_sheet`（Task 11）。
- Produces: `xls_text.extract_xls(path) -> str`；`ole_text.extract_ole_text(path) -> tuple[str | None, str | None]`（正文或失败原因）；`ole_images.carve_images(data: bytes, outdir: Path, prefix="img") -> list[Path]`；`dispatch.TEXT_FORMATS` 扩为 `{txt, rtf, docx, doc, ppt, pptx, xlsx, xls}`；`ppt` / `pptx` 只抽内嵌图片，`warning` 写明不取文字。

- [ ] **Step 0: 确认 Node 依赖已就位**

Node 依赖（word-extractor）已在 Task 1 安装。运行 `bootstrap`，若报告缺 `word-extractor`，先征得用户同意再运行 `npm --prefix .claude/skills/tang-root/scripts install`。

- [ ] **Step 1: 写失败的测试**

`tests/test_extract_ole.py`：

```python
"""xls 取文、doc/wps 取文、按文件签名抠内嵌图片。"""
import io
import os
from pathlib import Path

import pytest
import xlwt
from PIL import Image

from tangroot.extract.dispatch import extract_document
from tangroot.extract.ole_images import carve_images
from tangroot.extract.ole_text import extract_ole_text
from tangroot.extract.xls_text import extract_xls
from helpers import jpeg_bytes


def test_xls_转成表格(tmp_path):
    book = xlwt.Workbook()
    sheet = book.add_sheet("字辈")
    sheet.write(0, 0, "世次")
    sheet.write(0, 1, "字辈")
    sheet.write(1, 0, "一")
    sheet.write(1, 1, "胜")
    path = tmp_path / "谱.xls"
    book.save(str(path))
    assert extract_xls(path).splitlines() == [
        "## 工作表：字辈", "| 列1 | 列2 |", "|---|---|", "| 世次 | 字辈 |", "| 一 | 胜 |"]


def test_按签名抠出内嵌图片并丢弃坏片段(tmp_path):
    good_png = io.BytesIO()
    Image.new("RGB", (20, 10), (1, 2, 3)).save(good_png, "PNG")
    blob = (b"junk\x89PNG\r\n\x1a\nbroken" + good_png.getvalue() + b"middle" + jpeg_bytes((9, 9, 9))
            + b"\xff\xd8\xff\xc0truncated\xff\xd9")
    written = carve_images(blob, tmp_path / "images")
    assert [p.name for p in written] == ["img-01.png", "img-02.jpg"]
    with Image.open(written[0]) as image:
        assert image.size == (20, 10)


def test_doc_取文失败时给出原因(tmp_path):
    bad = tmp_path / "bad.doc"
    bad.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    text, error = extract_ole_text(bad)
    assert text is None and error


def test_ppt_只抽图片并给出提示(tmp_path):
    good_png = io.BytesIO()
    Image.new("RGB", (20, 10), (4, 5, 6)).save(good_png, "PNG")
    path = tmp_path / "幻灯片.ppt"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + good_png.getvalue())
    result = extract_document(path, "ppt", outdir=tmp_path / "out")
    assert result.text == "" and len(result.images) == 1
    assert "不取文字" in result.warning


def test_doc_取文_有真实样本时才跑(tmp_path):
    fixture = os.environ.get("TANGROOT_DOC_FIXTURE")
    if not fixture:
        pytest.skip("未设置 TANGROOT_DOC_FIXTURE")
    result = extract_document(Path(fixture), "doc", outdir=tmp_path / "out")
    assert result.warning is None and result.text
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_extract_ole.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.extract.xls_text'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/extract/xls_text.py`：

```python
"""xls：用 xlrd 按工作表转 Markdown 表格。"""
from __future__ import annotations

from pathlib import Path

import xlrd
from xlrd.xldate import xldate_as_datetime

from tangroot.extract.xlsx_text import format_sheet

EMPTY_KINDS = (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR)


def _cell_text(book, value, kind) -> str:
    if kind in EMPTY_KINDS:
        return ""
    if kind == xlrd.XL_CELL_DATE:
        return xldate_as_datetime(value, book.datemode).strftime("%Y-%m-%d")
    if kind == xlrd.XL_CELL_NUMBER and float(value).is_integer():
        return str(int(value))
    return str(value).strip().replace("\n", " ").replace("|", "／")


def extract_xls(path: Path) -> str:
    book = xlrd.open_workbook(str(path))
    lines: list[str] = []
    for sheet in book.sheets():
        rows = ([_cell_text(book, sheet.cell_value(r, c), sheet.cell_type(r, c)) for c in range(sheet.ncols)]
                for r in range(sheet.nrows))
        lines.extend(format_sheet(sheet.name, rows))
    return "\n".join(lines).strip("\n")
```

`$SK/scripts/tangroot/extract/ole_text.js`：

```js
// 用 word-extractor 从 .doc / .wps 取正文。用法：node ole_text.js <输入文件> <输出 json>
const fs = require("fs");
const WordExtractor = require("word-extractor");

const [input, output] = process.argv.slice(2);

(async () => {
  let payload;
  try {
    const doc = await new WordExtractor().extract(input);
    payload = { ok: true, text: doc.getBody() };
  } catch (err) {
    payload = { ok: false, error: String((err && err.message) || err) };
  }
  fs.writeFileSync(output, JSON.stringify(payload), "utf8");
})();
```

`$SK/scripts/tangroot/extract/ole_text.py`：

```python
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
        run = subprocess.run(["node", str(SCRIPT), str(path), str(output)], capture_output=True, text=True, encoding="utf-8")
        if not output.exists():
            return None, f"word-extractor 没有输出：{(run.stderr or run.stdout).strip()[:200]}"
        data = json.loads(output.read_text(encoding="utf-8"))
    if not data.get("ok"):
        return None, str(data.get("error") or "未知错误")[:200]
    return (data.get("text") or "").replace("\r\n", "\n").strip(), None
```

`$SK/scripts/tangroot/extract/ole_images.py`：

```python
"""从二进制文档（doc / ppt / xls 等 OLE 文件）里按文件签名抠出内嵌图片。"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_START = re.compile(rb"\xff\xd8\xff[\xc0-\xef]")
MAX_IMAGE_BYTES = 50 * 1024 * 1024


def _png_end(data: bytes, start: int) -> int | None:
    pos = start + 8
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        if data[pos + 4:pos + 8] == b"IEND":
            return pos + 12
        if length > len(data):
            return None
        pos += 12 + length
    return None


def _jpeg_end(data: bytes, start: int) -> int | None:
    """JPEG 结尾：逐个标记段走到 SOS，再在熵编码数据里找 ff d9。

    直接找第一个 ff d9 会撞上 EXIF 缩略图、ICC 配置文件里的假结尾，把真图截断。
    """
    pos = start + 2  # 跳过 SOI
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return None  # 标记流结构已坏
        marker = data[pos + 1]
        if marker == 0xD9:
            return pos + 2
        if marker == 0xDA:  # SOS：随后是熵编码数据
            pos += 2 + int.from_bytes(data[pos + 2:pos + 4], "big")
            while pos + 1 < len(data):
                if data[pos] != 0xFF:
                    pos += 1
                elif data[pos + 1] == 0x00 or 0xD0 <= data[pos + 1] <= 0xD7:
                    pos += 2  # ff 00 填充与重启标记不是真正的段
                elif data[pos + 1] == 0xD9:
                    return pos + 2
                else:
                    break  # 熵编码里出现新段（罕见）：交回段解析
            break
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2  # 无长度字段的标记
            continue
        seg_len = int.from_bytes(data[pos + 2:pos + 4], "big")
        if seg_len < 2 or pos + 2 + seg_len > len(data):
            return None
        pos += 2 + seg_len
    return None


def _decode_ok(blob: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(blob)) as probe:
            probe.load()
    except Exception:
        return False
    return True


def carve_images(data: bytes, outdir: Path, prefix: str = "img") -> list[Path]:
    """按签名找出图片字节片段；必须能完整解码才写出。返回写出的文件。"""
    spans = []
    for match in re.finditer(re.escape(PNG_SIGNATURE), data):
        end = _png_end(data, match.start())
        if end:
            spans.append((match.start(), end, ".png"))
    for match in JPEG_START.finditer(data):
        end = _jpeg_end(data, match.start())
        if end is not None and end - match.start() < MAX_IMAGE_BYTES:
            spans.append((match.start(), end, ".jpg"))
    written: list[Path] = []
    reach = -1
    for start, end, suffix in sorted(spans):  # 丢掉嵌在前一张已成功图里的片段
        if start < reach:
            continue
        blob = data[start:end]
        if not _decode_ok(blob):
            continue  # 解码失败的片段不前进 reach：其后紧邻的真图仍有机会被抠出
        reach = end
        outdir.mkdir(parents=True, exist_ok=True)  # 只有真写出时才建目录
        target = outdir / f"{prefix}-{len(written) + 1:02d}{suffix}"
        target.write_bytes(blob)
        written.append(target)
    return written
```

`$SK/scripts/tangroot/extract/dispatch.py`（整文件替换）：

```python
"""按真实格式分派文本抽取，并抽出内嵌图片。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tangroot.extract.docx_text import extract_docx
from tangroot.extract.media import extract_zip_media
from tangroot.extract.ole_images import carve_images
from tangroot.extract.ole_text import extract_ole_text
from tangroot.extract.rtf_text import extract_rtf
from tangroot.extract.txt_text import extract_txt
from tangroot.extract.xls_text import extract_xls
from tangroot.extract.xlsx_text import extract_xlsx

TEXT_FORMATS = {"txt", "rtf", "docx", "doc", "ppt", "pptx", "xlsx", "xls"}


@dataclass
class Extracted:
    text: str
    images: list[Path] = field(default_factory=list)
    engine: str = ""  # 取文方式，写进归档文件头
    warning: str | None = None  # 取文不完全的原因


def extract_document(path: Path, real_format: str, encoding: str | None = None, outdir: Path | None = None) -> Extracted:
    """只处理自带文本的格式；real_format 不在 TEXT_FORMATS 里时抛 ValueError。"""
    if real_format not in TEXT_FORMATS:
        raise ValueError(f"不是文本文档格式：{real_format}")
    if real_format in ("docx", "xlsx", "pptx", "doc", "ppt", "xls") and outdir is None:
        raise ValueError("zip 类文档必须提供 outdir 存放内嵌图片，避免相邻文件相互覆盖")
    images_dir = (outdir or path.parent) / "images"
    if real_format == "docx":
        text, engine = extract_docx(path)
        return Extracted(text, extract_zip_media(path, "word/media/", images_dir), engine)
    if real_format in ("xlsx", "pptx"):
        media = extract_zip_media(path, "xl/media/" if real_format == "xlsx" else "ppt/media/", images_dir)
        if real_format == "pptx":
            return Extracted("", media, "内嵌图片抽取", warning="PPTX 只抽内嵌图片，不取文字")
        return Extracted(extract_xlsx(path), media, "openpyxl")
    if real_format in ("doc", "ppt"):
        media = carve_images(path.read_bytes(), images_dir)
        if real_format == "ppt":
            return Extracted("", media, "内嵌图片抽取", warning="PPT 只抽内嵌图片，不取文字")
        text, error = extract_ole_text(path)
        return Extracted(text or "", media, "word-extractor", warning=error)
    if real_format == "xls":
        return Extracted(extract_xls(path), carve_images(path.read_bytes(), images_dir), "xlrd")
    if real_format == "rtf":
        return Extracted(extract_rtf(path), [], "striprtf")
    return Extracted(extract_txt(path, encoding), [], "文本文件")
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_extract_ole.py -q`
Expected: `4 passed, 1 skipped`（真实 `.doc` 样本未设置，跳过）

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/extract tests/test_extract_ole.py
git commit -F - <<'EOF'
feat: 文本抽取 xls/doc/wps/ppt 与内嵌图片

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 13: PDF 文字层判定与取文

**Files:**
- Create: `$SK/scripts/tangroot/extract/pdf_text.py`
- Modify: `tests/helpers.py`（`make_pdf` 增加 `fontsize` 参数）
- Test: `tests/test_pdf_text.py`

**Interfaces:**
- Consumes: PyMuPDF。
- Produces: `pdf_text.PageText`（数据类：`number` 页码从 1 起、`text`、`ok`）；`pdf_text.extract_pdf(path) -> list[PageText]`——逐页判断文字层是否可靠，不可靠页 `ok=False` 且 `text=""`；`pdf_text.text_layer_ok(text) -> bool`（可靠 = 非空白字符 ≥ 50、其中汉字 ≥ 5，且汉字、字母、数字、常用标点合计占比 ≥ 90%——目录页、对照表这类数字字母多的也算可靠，乱码与私用区字符多的不算）；`pdf_text.is_cjk(char) -> bool`。

- [ ] **Step 1: 写失败的测试**

`tests/helpers.py`（把 `make_pdf` 整个函数替换为下面这版，只多了 `fontsize` 参数）：

```python
def make_pdf(path: Path, text: str = "Tang genealogy test page", pages: int = 1, cjk: bool = False,
             fontsize: int = 11) -> Path:
    """生成文字版 PDF。cjk=True 时用内置中文字体，取出的文字层含中文。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page().insert_text((72, 72), text, fontname="china-s" if cjk else "helv", fontsize=fontsize)
    doc.save(path)
    doc.close()
    return path
```

再写 `tests/test_pdf_text.py`：

```python
"""PDF 文字层判定与取文。"""
import pymupdf

from helpers import jpeg_bytes, make_pdf

from tangroot.extract.pdf_text import extract_pdf, text_layer_ok

CJK_LINE = "唐氏字辈对照表世次排行" * 5  # 55 个汉字，8 号字一行放得下


def _scanned_pdf(path, pages=2):
    """纯图片 PDF，没有文字层。"""
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_image(page.rect, stream=jpeg_bytes())
    doc.save(path)
    doc.close()
    return path


def test_可靠的文字层_要够数_有汉字_没有乱码():
    assert text_layer_ok(CJK_LINE) is True
    assert text_layer_ok("Tang genealogy page " * 10) is False  # 没有汉字
    assert text_layer_ok("唐氏字辈") is False  # 字太少
    listing = "22217-Tang-唐-57-中国-安徽-宿松-唐氏族谱[8 卷]: 10 册: 第10 册, 1794 "
    assert text_layer_ok(listing * 3) is True  # 数字、字母多的目录页也是可靠文字层
    assert text_layer_ok(("唐氏" + chr(0xE000) * 3) * 20) is False  # 一半以上是私用区乱码


def test_文字版_PDF_逐页取出文本(tmp_path):
    path = make_pdf(tmp_path / "字辈对照.pdf", text=CJK_LINE, pages=2, cjk=True, fontsize=8)
    pages = extract_pdf(path)
    assert [page.ok for page in pages] == [True, True]
    assert pages[1].number == 2
    assert "唐氏字辈" in pages[1].text


def test_扫描版_PDF_没有可靠文字层(tmp_path):
    pages = extract_pdf(_scanned_pdf(tmp_path / "扫描谱.pdf"))
    assert [page.ok for page in pages] == [False, False]
    assert pages[0].text == ""
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_pdf_text.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.extract.pdf_text'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/extract/pdf_text.py`：

```python
"""PDF：逐页判断文字层是否可靠；可靠页取文本，其余页留给 AI 识读。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

CJK_RANGES = ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF))
MIN_CHARS = 50  # 可靠文字层：至少 50 个非空白字符
MIN_CJK = 5  # 至少要有汉字
MIN_READABLE_RATIO = 0.9  # 汉字、字母、数字、常用标点合计占比不低于 90%（乱码、私用区字符多的是坏文字层）
PUNCTUATION = set("，。、；：？！“”‘’（）《》〈〉【】〔〕—…·「」『』,.!?;:()[]{}/\\|-_+=*#@&%$~^'\"<>`")


@dataclass
class PageText:
    number: int  # 页码，从 1 起
    text: str  # 文字层文本；不可靠页为空串
    ok: bool


def is_cjk(char: str) -> bool:
    code = ord(char)
    return any(low <= code <= high for low, high in CJK_RANGES)


def _readable(char: str) -> bool:
    return char.isalnum() or char in PUNCTUATION


def text_layer_ok(text: str) -> bool:
    chars = [c for c in text if not c.isspace()]
    if len(chars) < MIN_CHARS or sum(1 for c in chars if is_cjk(c)) < MIN_CJK:
        return False
    return sum(1 for c in chars if _readable(c)) / len(chars) >= MIN_READABLE_RATIO


def extract_pdf(path: Path) -> list[PageText]:
    pages = []
    with pymupdf.open(path) as doc:
        for number, page in enumerate(doc, 1):
            text = page.get_text("text").strip()
            ok = text_layer_ok(text)
            pages.append(PageText(number, text if ok else "", ok))
    return pages
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_pdf_text.py tests/test_scan.py -q`
Expected: `6 passed`（PDF 的 3 个用例，加上依赖 `make_pdf` 的 scan 用例 3 个）

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/extract/pdf_text.py tests/helpers.py tests/test_pdf_text.py
git commit -F - <<'EOF'
feat: PDF 文字层判定与取文

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 14: 缩略图与拼贴图

**Files:**
- Create: `$SK/scripts/tangroot/thumbs.py`
- Test: `tests/test_thumbs.py`

**Interfaces:**
- Consumes: Pillow、PyMuPDF。
- Produces: `thumbs.make_thumb(src, dst, long_side=420) -> Path`（按 EXIF 转正、只缩不放、JPEG；`src` 是 PDF 时取第 1 页按 72 DPI 渲染）；`thumbs.make_contact_sheet(items: list[tuple[int, Path]], dst, cols=4, cell=300) -> Path`（`items` 是 `(编号, 缩略图路径)`，每张最多 12 个，编号画在格子左上角）。

- [ ] **Step 1: 写失败的测试**

`tests/test_thumbs.py`：

```python
"""缩略图与拼贴图。"""
from PIL import Image

from helpers import make_image, make_pdf

from tangroot.thumbs import make_contact_sheet, make_thumb


def test_缩略图_长边不超过上限且只缩不放(tmp_path):
    big = make_image(tmp_path / "big.jpg", size=(1600, 1200))
    small = make_image(tmp_path / "small.jpg", size=(200, 100))
    make_thumb(big, tmp_path / "t_big.jpg", long_side=420)
    make_thumb(small, tmp_path / "t_small.jpg", long_side=420)
    with Image.open(tmp_path / "t_big.jpg") as image:
        assert image.size == (420, 315)
    with Image.open(tmp_path / "t_small.jpg") as image:
        assert image.size == (200, 100)


def test_pdf_缩略图取第一页(tmp_path):
    make_pdf(tmp_path / "a.pdf", pages=2)
    make_thumb(tmp_path / "a.pdf", tmp_path / "thumbs" / "t.jpg")
    with Image.open(tmp_path / "thumbs" / "t.jpg") as image:
        assert image.size[0] < image.size[1]  # 竖版


def test_拼贴图_四列_带编号(tmp_path):
    items = [(number, make_image(tmp_path / f"t{number}.jpg", size=(120, 90))) for number in range(1, 6)]
    sheet = make_contact_sheet(items, tmp_path / "sheets" / "sheet-01.jpg")
    with Image.open(sheet) as image:
        assert image.size == (1200, 600)  # 4 列 × 300，2 行 × 300
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_thumbs.py -q`
Expected: FAIL——`ModuleNotFoundError: No module named 'tangroot.thumbs'`

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/thumbs.py`：

```python
"""缩略图与拼贴图：给分类复核和后续粗筛用的低 token 图。"""
from __future__ import annotations

import math
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont, ImageOps

SHEET_COLS = 4
SHEET_CELL = 300


def _open(src: Path) -> Image.Image:
    if src.suffix.lower() == ".pdf":
        with pymupdf.open(src) as doc:
            pix = doc[0].get_pixmap(dpi=72)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return Image.open(src)


def make_thumb(src: Path, dst: Path, long_side: int = 420) -> Path:
    """缩略图：按 EXIF 转正，只缩不放，存为 JPEG。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    image = _open(src)
    try:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
        image.save(dst, "JPEG", quality=85)
    finally:
        image.close()
    return dst


def make_contact_sheet(items: list[tuple[int, Path]], dst: Path, cols: int = SHEET_COLS, cell: int = SHEET_CELL) -> Path:
    """把缩略图拼成一张带编号的拼贴图。items：[(编号, 缩略图路径)]。"""
    rows = max(1, math.ceil(len(items) / cols))
    sheet = Image.new("RGB", (cols * cell, rows * cell), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=28)
    for index, (number, thumb) in enumerate(items):
        x0, y0 = (index % cols) * cell, (index // cols) * cell
        with Image.open(thumb) as opened:
            image = opened.convert("RGB")
        image.thumbnail((cell - 16, cell - 40), Image.Resampling.LANCZOS)
        sheet.paste(image, (x0 + (cell - image.width) // 2, y0 + 36 + (cell - 40 - image.height) // 2))
        draw.text((x0 + 6, y0 + 2), str(number), fill=(220, 0, 0), font=font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst, "JPEG", quality=88)
    return dst
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_thumbs.py -q`
Expected: `3 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/thumbs.py tests/test_thumbs.py
git commit -F - <<'EOF'
feat: 缩略图与拼贴图

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 15: 命令 extract-text（文本文档取文归档）

**Files:**
- Create: `$SK/scripts/tangroot/naming.py`
- Create: `$SK/scripts/tangroot/textstage.py`
- Modify: `$SK/scripts/tangroot/catalog.py`（只改 `source_path` 一个函数）
- Modify: `$SK/scripts/tangroot/commands.py`（加一行）
- Test: `tests/test_textstage.py`

**Interfaces:**
- Consumes: `dispatch.extract_document` / `TEXT_FORMATS`、`pdf_text.extract_pdf`、`catalog.upsert` / `record` / `cache_get` / `cache_set` / `source_path` / `status_label` / `save` / `load`、`hashing.md5_file`、`config.paths_of`、`cli.register`。
- Produces: `naming.readable_stem(name, limit=40) -> str`；`textstage.run_extract(paths, only=None) -> Counter`（统计键：`成功` `无文本` `仅图片` `失败` `命中缓存` `未找到`）；`textstage.SUPPORTED`；`textstage.page_list(numbers: list[int]) -> str`（页码列表的简短写法，不超过 12 个逐一列出，再多只给首尾与个数）；`textstage.write_index(cat, paths)`（重建对照表，别的命令在撤下文本后调用）。文本写入 `transcripts/text/<file_id>_<可读名>.md`（YAML 文件头含 `file_id` `md5` `文件名` `真实格式` `取文方式` `字符数` `内嵌图片`，有则加 `备注`），对照表 `transcripts/text/_index.csv`（列：`文件名` `MD5` `取文方式` `字符数` `内嵌图片` `状态` `输出文件`）。缓存 `text` 的状态取值：`done` / `empty` / `image_only` / `failed`，一旦有记录就跳过。抽出的内嵌图片登记为清单记录（`media_type=image`，`container` 指向所属文档，类别等字段继承文档，`classify.rule="继承文档"`、`needs_ai=False`——类别继承来的不必复核）。

- [ ] **Step 1: 写失败的测试**

`tests/test_textstage.py`：

```python
"""命令 extract-text：文本文档取文归档。"""
import csv
import hashlib
import zipfile
from pathlib import Path

import docx
import openpyxl
import yaml

from tangroot.textstage import page_list

from helpers import make_image, make_pdf

CJK_LINE = "唐氏字辈对照表世次排行" * 5


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    (src / "寻根笔记.txt").write_text("湖广永州府零陵县唐氏", encoding="utf-8")
    document = docx.Document()
    document.add_paragraph("零陵唐氏字辈")
    make_image(tmp_path / "pic.png", size=(40, 30))
    document.add_picture(str(tmp_path / "pic.png"))
    document.save(src / "唐氏族谱.docx")
    workbook = openpyxl.Workbook()
    workbook.active.append(["世次", "字辈"])
    workbook.save(src / "零陵七甲唐氏来源.xlsx")
    make_pdf(src / "字辈对照.pdf", text=CJK_LINE, pages=2, cjk=True, fontsize=8)
    make_pdf(src / "扫描谱.pdf")  # 英文测试页：文字层不可靠
    with zipfile.ZipFile(src / "坏文件.docx", "w") as archive:  # 取文必然失败
        archive.writestr("word/document.xml", "not xml")
    (src / "招生简章.txt").write_text("招生简章", encoding="utf-8")  # T4：不处理
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    return project, src


def _file_id(source: Path) -> str:
    return "f-" + hashlib.md5(source.read_bytes()).hexdigest()[:8]


def _output(project: Path, source: Path) -> Path:
    return next((project / "transcripts" / "text").glob(f"{_file_id(source)}_*.md"))


def _index(project: Path) -> list[list[str]]:
    with (project / "transcripts" / "text" / "_index.csv").open(encoding="utf-8-sig") as handle:
        return list(csv.reader(handle))


def test_extract_text_产出文本归档与对照表(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "extract-text")
    assert result.returncode == 0, result.stderr
    assert "成功 4，无文本 0，仅图片 1，失败 1，命中缓存 0" in result.stdout

    note = _output(project, src / "寻根笔记.txt").read_text(encoding="utf-8")
    assert '文件名: ["寻根笔记.txt"]' in note
    assert "湖广永州府零陵县唐氏" in note
    assert "<!-- 第 2 页 -->" in _output(project, src / "字辈对照.pdf").read_text(encoding="utf-8")
    genealogy = _output(project, src / "唐氏族谱.docx").read_text(encoding="utf-8")
    assert "内嵌图片: 1" in genealogy and "零陵唐氏字辈" in genealogy

    rows = _index(project)
    assert rows[0] == ["文件名", "MD5", "取文方式", "字符数", "内嵌图片", "状态", "输出文件"]
    assert len(rows) == 7  # 表头加 6 条；T4 的招生简章不在其中
    assert "失败" in [row[5] for row in rows[1:]]

    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    child = next(r for r in cat["files"] if r["names"][0]["name"] == "img-01.png")
    assert child["container"] == _file_id(src / "唐氏族谱.docx")
    assert child["category"] == "zupu" and child["width"] == 40


def test_extract_text_命中缓存不重复处理(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    cli("--root", project, "extract-text")
    result = cli("--root", project, "extract-text")
    assert result.returncode == 0, result.stderr
    assert "命中缓存 6" in result.stdout
    assert "成功 4" not in result.stdout


def test_pdf_不可靠页的提示_页数多时只给首尾与个数():
    assert page_list([1, 2, 3]) == "第 1、2、3 页"
    assert page_list(list(range(1, 101))) == "第 1–100 页等共 100 页"
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_textstage.py -q`
Expected: FAIL——第一个用例的 returncode 不为 0（命令行还不认识 `extract-text`）。

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/naming.py`：

```python
"""文件命名辅助：归档与文本归档共用的“可读名”。"""
from __future__ import annotations

import re
from pathlib import Path

INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
COPY_TAIL = re.compile(r"(\s*\(\d+\))+\s*$")  # 文件名末尾的 (1)、(1) (2) 等副本后缀


def readable_stem(name: str, limit: int = 40) -> str:
    """可读名：原始文件名去扩展名、去副本后缀、替换非法字符、截断到 limit 个字符。"""
    stem = INVALID_CHARS.sub("_", COPY_TAIL.sub("", Path(name).stem)).strip(" .")
    return stem[:limit].rstrip(" .") or "unnamed"
```

`$SK/scripts/tangroot/catalog.py` 里只把 `source_path` 换成下面这个函数（其余不动）：

```python
def source_path(rec: dict, paths) -> Path | None:
    """记录对应的现存文件：先试各文件名的原始路径，再试解包目录与抽取产物目录。"""
    for entry in rec["names"]:
        if Path(entry["path"]).is_file():
            return Path(entry["path"])
    if rec.get("container") and rec.get("member_path"):
        for base in (paths.unpacked, paths.prepared):
            candidate = base / rec["container"] / rec["member_path"]
            if candidate.is_file():
                return candidate
    return None
```

`$SK/scripts/tangroot/textstage.py`：

```python
"""命令 extract-text：先处理数字化完善的文档——自带文本的文档，以及带可靠文字层的 PDF。"""
from __future__ import annotations

import csv
import io
import json
from collections import Counter
from pathlib import Path

from PIL import Image

from tangroot import catalog, cli
from tangroot.config import paths_of
from tangroot.extract import dispatch
from tangroot.extract.pdf_text import extract_pdf
from tangroot.hashing import md5_file
from tangroot.naming import readable_stem

SUPPORTED = dispatch.TEXT_FORMATS | {"pdf"}
STATUS_NAMES = {"done": "成功", "empty": "无文本", "image_only": "仅图片"}
INDEX_COLUMNS = ["文件名", "MD5", "取文方式", "字符数", "内嵌图片", "状态", "输出文件"]


def _register_images(cat: dict, rec: dict, images: list[Path], paths) -> None:
    """把抽出的内嵌图片登记进清单，供后续图像流程处理；类别等字段继承所属文档。"""
    for image in images:
        child = catalog.upsert(
            cat, md5=md5_file(image), path=image, size=image.stat().st_size, mtime=rec["mtime"],
            real_format=image.suffix.lstrip(".").lower(), media_type="image",
            container=rec["file_id"], member_path=image.relative_to(paths.prepared / rec["file_id"]).as_posix())
        if child["container"] != rec["file_id"]:
            continue  # 同字节图片已在别的记录里（散图或另一文档）：不覆盖它的分类
        for key in ("category", "region", "branch", "tier"):
            child[key] = rec[key]
        child["classify"] = {"by": "rule", "rule": "继承文档", "confidence": "medium", "needs_ai": False}
        catalog.cache_set(child, "scan", "done")
        with Image.open(image) as opened:
            child["width"], child["height"] = opened.size


def page_list(numbers: list[int]) -> str:
    """页码列表的简短写法：不超过 12 个逐一列出，再多就只给首尾与个数。"""
    if len(numbers) <= 12:
        return f"第 {'、'.join(map(str, numbers))} 页"
    return f"第 {numbers[0]}–{numbers[-1]} 页等共 {len(numbers)} 页"


def _pdf_text(source: Path) -> tuple[str, str, str | None]:
    """返回 (正文, 取文方式, 提示)。不可靠的页不出正文，只在提示里列出页码。"""
    pages = extract_pdf(source)
    good = [page for page in pages if page.ok]
    if not good:
        return "", f"PDF 无可靠文字层（共 {len(pages)} 页）", "全部页面留给 AI 识读"
    body = "\n\n".join(f"<!-- 第 {page.number} 页 -->\n{page.text}" for page in good)
    bad = [page.number for page in pages if not page.ok]
    warning = f"{page_list(bad)}没有可靠文字层，留给 AI 识读" if bad else None
    return body, f"PDF 文字层（{len(good)}/{len(pages)} 页可靠）", warning


def _write_text(rec: dict, paths, body: str, engine: str, warning: str | None, images: list[Path]) -> str:
    """写出 transcripts/text/<file_id>_<可读名>.md，返回相对项目根的路径（正斜杠）。"""
    paths.text_out.mkdir(parents=True, exist_ok=True)
    target = paths.text_out / f"{rec['file_id']}_{readable_stem(rec['names'][0]['name'])}.md"
    head = [
        "---",
        f"file_id: {rec['file_id']}",
        f"md5: {rec['md5']}",
        "文件名: " + json.dumps([n["name"] for n in rec["names"]], ensure_ascii=False),
        f"真实格式: {rec['real_format']}",
        "取文方式: " + json.dumps(engine, ensure_ascii=False),
        f"字符数: {len(body)}",
        f"内嵌图片: {len(images)}",
    ]
    if warning:
        head.append("备注: " + json.dumps(warning, ensure_ascii=False))
    target.write_text("\n".join([*head, "---", ""]) + body.strip("\n") + "\n", encoding="utf-8")
    return target.relative_to(paths.root).as_posix()


def _process(cat: dict, rec: dict, paths) -> tuple[str, dict]:
    """处理一条记录，返回 (状态, 写入缓存的内容)。"""
    source = catalog.source_path(rec, paths)
    if source is None:
        raise FileNotFoundError("找不到源文件")
    if rec["real_format"] == "pdf":
        body, engine, note = _pdf_text(source)
        images: list[Path] = []
    else:
        result = dispatch.extract_document(source, rec["real_format"], rec.get("encoding"),
                                           outdir=paths.prepared / rec["file_id"])
        body, engine, note, images = result.text, result.engine, result.warning, result.images
        _register_images(cat, rec, images, paths)
    if body.strip():
        status = "done"
    elif images or rec["real_format"] == "pdf":
        status = "image_only"
    elif note:  # 取文明确失败（如 word-extractor 报错），不是真的没有文本
        status = "failed"
    else:
        status = "empty"
    output = _write_text(rec, paths, body, engine, note, images) if status == "done" else None
    entry = {"output": output, "chars": len(body), "images": len(images), "engine": engine, "note": note}
    if status == "failed":  # 取文器报错而非抛异常：原因记到 error，与异常路径一致，报告里以「！」行列出
        entry["error"], entry["note"] = note, None
    return status, entry
    output = _write_text(rec, paths, body, engine, note, images) if status == "done" else None
    return status, {"output": output, "chars": len(body), "images": len(images), "engine": engine, "note": note}


def write_index(cat: dict, paths) -> None:
    """transcripts/text/_index.csv：文件名、MD5 与输出文件的对照表。"""
    rows = sorted(((rec["names"][0]["name"], rec) for rec in cat["files"] if rec["cache"].get("text")),
                  key=lambda row: row[0])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(INDEX_COLUMNS)
    for name, rec in rows:
        entry = rec["cache"]["text"]
        writer.writerow([name, rec["md5"], entry.get("engine") or "", entry.get("chars", 0),
                         entry.get("images", 0), catalog.status_label(entry["status"]), entry.get("output") or ""])
    paths.text_out.mkdir(parents=True, exist_ok=True)
    (paths.text_out / "_index.csv").write_text(buffer.getvalue(), encoding="utf-8-sig")


def run_extract(paths, only: list[str] | None = None) -> Counter:
    """处理清单里所有文本文档。T4、已确认的重复件、命中缓存的一律跳过。"""
    cat = catalog.load(paths.catalog_yaml)
    stats = Counter()
    targets = [catalog.record(cat, key) for key in only] if only else list(cat["files"])
    for rec in targets:
        if rec is None:
            stats["未找到"] += 1
            continue
        if rec["real_format"] not in SUPPORTED or rec["tier"] == "T4" or rec["near_dup_of"]:
            continue
        if catalog.cache_get(rec, "text"):
            stats["命中缓存"] += 1
            continue
        try:
            status, entry = _process(cat, rec, paths)
        except Exception as exc:
            catalog.cache_set(rec, "text", "failed", error=f"{type(exc).__name__}: {exc}")
            rec["error"] = f"取文失败：{exc}"
            stats["失败"] += 1
            continue
        catalog.cache_set(rec, "text", status, **entry)
        stats[STATUS_NAMES[status]] += 1
    catalog.save(cat, paths)
    write_index(cat, paths)
    return stats


def _report(stats: Counter, cat: dict) -> None:
    print(f"文本文档处理：成功 {stats['成功']}，无文本 {stats['无文本']}，仅图片 {stats['仅图片']}，"
          f"失败 {stats['失败']}，命中缓存 {stats['命中缓存']}")
    print("文本归档：transcripts/text/（对照表 _index.csv）")
    for rec in [r for r in cat["files"] if r["cache"].get("text", {}).get("note")][:20]:
        print(f"  ○ {rec['names'][0]['name']}：{rec['cache']['text']['note']}")
    for rec in [r for r in cat["files"] if r["cache"].get("text", {}).get("status") == "failed"][:20]:
        print(f"  ！{rec['names'][0]['name']}：{rec['cache']['text'].get('error')}")


def run(args) -> int:
    paths = paths_of(args)
    stats = run_extract(paths, args.only)
    _report(stats, catalog.load(paths.catalog_yaml))
    return 0


def _add_extract_text(parser) -> None:
    """先处理文本文档：txt/doc/docx/wps/rtf/xls/xlsx/ppt 与带可靠文字层的 PDF。"""
    parser.add_argument("--only", nargs="+", metavar="FILE_ID", help="只处理这些记录（完整 MD5 或 file_id）")
    parser.set_defaults(func=run)


cli.register("extract-text", _add_extract_text)
```

`$SK/scripts/tangroot/commands.py`（整文件替换）：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
from tangroot import bootstrap  # noqa: F401
from tangroot import cache_cmd  # noqa: F401
from tangroot import scan  # noqa: F401
from tangroot import textstage  # noqa: F401
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_textstage.py -q`
Expected: `3 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/naming.py .claude/skills/tang-root/scripts/tangroot/textstage.py .claude/skills/tang-root/scripts/tangroot/catalog.py .claude/skills/tang-root/scripts/tangroot/commands.py tests/test_textstage.py
git commit -F - <<'EOF'
feat: 命令 extract-text 文本文档取文归档

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 16: 命令 review（分类复核）

**Files:**
- Create: `$SK/scripts/tangroot/review.py`
- Modify: `$SK/scripts/tangroot/commands.py`（加一行）
- Test: `tests/test_review.py`

**Interfaces:**
- Consumes: `catalog.record` / `source_path` / `cache_get` / `cache_set` / `status_label` / `now` / `save` / `load`、`thumbs.make_thumb` / `make_contact_sheet`、`textstage.write_index`（Task 15）、`config.load_config` / `category_dirs` / `paths_of`、`cli.register`。
- Produces: `review.prepare(paths, cfg) -> dict`（键：`count` `thumbed` `sheets` `dup_sheets`；产出 `work/review/to_classify.json`（`{"count": n, "items": [{n, file_id, name, media_type, hint, sheet?}]}`）、缩略图 `work/review/thumbs/<file_id>.jpg`、拼贴图 `work/review/sheets/sheet-XX.jpg`（每张至多 12 格，编号即 `n`）与疑似重复对比图 `dups-XX.jpg`（两列：每行左格疑似、右格正本，同一编号））；`review.apply(cat, paths, cfg, decisions: list[dict], by="ai") -> list[str]`（返回问题列表；有问题时清单不变）。CLI：`review prepare`；`review apply <decisions.json> [--by ai|user]`，有问题时退出码 2。判定文件格式：`{"decisions": [{"file_id": "f-…", "category": "…", "region": "…", "branch": "…", "tier": "T1", "duplicate_of": null, "note": "…"}]}`，除 `file_id` 外都可省略；只改 `category` 时层级取该类别的默认值；类别改成 `wuguan` 时该记录（及其抽出的内嵌图片）撤下文本归档并清掉 `text`、`copy` 缓存；类别变化时清掉 `copy` 缓存，下次 `copy` 重新归档。

- [ ] **Step 1: 写失败的测试**

`tests/test_review.py`：

```python
"""命令 review：分类复核的准备与应用。"""
import json
from pathlib import Path

import yaml
from PIL import Image

from helpers import make_image, make_pdf


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")  # 规则判为官方参考：不需要复核
    make_image(src / "IMG_0001.jpg", color=(200, 30, 30))  # 未定：需要复核
    Image.new("RGB", (320, 240), (200, 30, 30)).save(src / "QQ图片.jpg", quality=60)  # 未定，且疑似重复
    (src / "高山流水.txt").write_text("湖北监利思明公后裔分布", encoding="utf-8")  # 未定：看文本开头
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    assert cli("--root", project, "extract-text").returncode == 0
    return project, src


def _records(project: Path) -> dict[str, dict]:
    cat = yaml.safe_load((project / "archive" / "catalog.yaml").read_text(encoding="utf-8"))
    return {rec["names"][0]["name"]: rec for rec in cat["files"]}


def test_prepare_生成待判清单与拼贴图(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    result = cli("--root", project, "review", "prepare")
    assert result.returncode == 0, result.stderr
    review = project / "work" / "review"
    data = json.loads((review / "to_classify.json").read_text(encoding="utf-8"))
    assert data["count"] == 3
    by_name = {item["name"]: item for item in data["items"]}
    assert "湖北监利思明公后裔分布" in by_name["高山流水.txt"]["hint"]["文本开头"]
    assert "疑似重复" in by_name["QQ图片.jpg"]["hint"]
    assert by_name["IMG_0001.jpg"]["sheet"] == "work/review/sheets/sheet-01.jpg"
    assert "sheet" not in by_name["高山流水.txt"]
    assert (review / "sheets" / "sheet-01.jpg").is_file()
    assert (review / "sheets" / "dups-01.jpg").is_file()


def test_apply_写回判定且后续盘点不覆盖(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "review", "prepare")
    recs = _records(project)
    note, image, dup = recs["高山流水.txt"], recs["IMG_0001.jpg"], recs["QQ图片.jpg"]
    decisions = tmp_path / "decisions.json"
    decisions.write_text(json.dumps({"decisions": [
        {"file_id": note["file_id"], "category": "qita", "region": "其他", "tier": "T3", "note": "湖北监利唐氏"},
        {"file_id": image["file_id"], "category": "yingxiang", "region": "零陵", "tier": "T2", "note": "村落照片"},
        {"file_id": dup["file_id"], "category": "yingxiang", "tier": "T2", "duplicate_of": image["file_id"]},
    ]}, ensure_ascii=False), encoding="utf-8")
    result = cli("--root", project, "review", "apply", decisions)
    assert result.returncode == 0, result.stderr
    assert "已应用 3 条判定" in result.stdout

    cli("--root", project, "scan", "--src", src)  # 重跑盘点，AI 的判定不能被规则覆盖
    recs = _records(project)
    assert (recs["高山流水.txt"]["category"], recs["高山流水.txt"]["classify"]["by"]) == ("qita", "ai")
    assert recs["高山流水.txt"]["classify"]["note"] == "湖北监利唐氏"
    assert recs["QQ图片.jpg"]["near_dup_of"] == recs["IMG_0001.jpg"]["file_id"]
    assert recs["QQ图片.jpg"]["suspect_dup_of"] is None
    assert recs["零陵县志.pdf"]["category"] == "guanfang"


def test_apply_有非法值时整体拒绝(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    catalog_path = project / "archive" / "catalog.yaml"
    before = catalog_path.read_text(encoding="utf-8")
    decisions = tmp_path / "bad.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": "f-00000000", "category": "不存在的类别"}]},
                                    ensure_ascii=False), encoding="utf-8")
    result = cli("--root", project, "review", "apply", decisions)
    assert result.returncode == 2
    assert "找不到该记录" in result.stdout and "不存在的类别" in result.stdout
    assert catalog_path.read_text(encoding="utf-8") == before


def test_apply_判为无关时撤下文本归档(cli, tmp_path):
    project, _ = _setup(cli, tmp_path)
    note = _records(project)["高山流水.txt"]
    assert list((project / "transcripts" / "text").glob(f"{note['file_id']}_*.md"))  # 先有文本
    decisions = tmp_path / "t4.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": note["file_id"], "category": "wuguan"}]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    assert not list((project / "transcripts" / "text").glob(f"{note['file_id']}_*.md"))
    assert "高山流水.txt" not in (project / "transcripts" / "text" / "_index.csv").read_text(encoding="utf-8-sig")
    assert _records(project)["高山流水.txt"]["tier"] == "T4"
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_review.py -q`
Expected: FAIL——第一个用例的 returncode 不为 0（命令行还不认识 `review`）。

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/review.py`：

```python
"""命令 review：分类复核。prepare 生成待判清单与缩略图拼贴，apply 把判定写回清单。"""
from __future__ import annotations

import json
from pathlib import Path

from tangroot import catalog, cli, textstage
from tangroot.config import category_dirs, load_config, paths_of
from tangroot.thumbs import make_contact_sheet, make_thumb

SHEET_SIZE = 12
PAIRS_PER_SHEET = 6
DECISION_FIELDS = {"file_id", "category", "region", "branch", "tier", "duplicate_of", "note"}
TIERS = {"T1", "T2", "T3", "T4"}


def _rel(path: Path, paths) -> str:
    return path.relative_to(paths.root).as_posix()


def _thumb(rec: dict | None, paths) -> Path | None:
    """为图片或 PDF 生成缩略图（已有则复用）；不适用或失败时返回 None。"""
    if rec is None or rec["media_type"] not in ("image", "pdf"):
        return None
    source = catalog.source_path(rec, paths)
    if source is None:
        return None
    target = paths.review / "thumbs" / f"{rec['file_id']}.jpg"
    if not target.exists():
        try:
            make_thumb(source, target)
        except Exception:
            return None
    return target


def _text_head(rec: dict, paths) -> str | None:
    entry = rec["cache"].get("text") or {}
    if not entry.get("output"):
        if entry:
            return "取文情况：" + catalog.status_label(entry["status"]) + (
                f"（{entry['error']}）" if entry.get("error") else "")
        return None
    text = (paths.root / entry["output"]).read_text(encoding="utf-8")
    body = text.split("\n---\n", 1)[-1] if text.startswith("---\n") else text
    return " ".join(body.split())[:300]


def _hint(rec: dict, cat: dict, paths) -> dict:
    tier = rec["tier"] or "未定"
    hint = {"当前判定": f"类别 {rec['category'] or '未定'}，地域 {rec['region']}，支系 {rec['branch']}，层级 {tier}",
            "依据": rec["classify"].get("rule") or "文件名没有命中任何规则"}
    if rec.get("suspect_dup_of"):
        origin = catalog.record(cat, rec["suspect_dup_of"])
        hint["疑似重复"] = f"可能与 {rec['suspect_dup_of']}（{origin['names'][0]['name'] if origin else '?'}）是同一页，看 dups 对比图"
    if rec.get("container"):
        parent = catalog.record(cat, rec["container"])
        hint["所属"] = parent["names"][0]["name"] if parent else rec["container"]
    head = _text_head(rec, paths)
    if head:
        hint["文本开头"] = head
    if rec.get("pages"):
        hint["页数"] = rec["pages"]
    return hint


def _pending(cat: dict) -> list[dict]:
    """需要复核的记录：规则判不出的、疑似重复的、继承压缩包类别的；不含已确认的重复件。"""
    return [rec for rec in cat["files"] if rec["classify"].get("needs_ai") and not rec["near_dup_of"]]


def prepare(paths, cfg: dict) -> dict:
    cat = catalog.load(paths.catalog_yaml)
    items = []
    for number, rec in enumerate(_pending(cat), 1):
        item = {"n": number, "file_id": rec["file_id"], "name": rec["names"][0]["name"],
                "media_type": rec["media_type"], "hint": _hint(rec, cat, paths)}
        thumb = _thumb(rec, paths)
        if thumb is not None:
            item["_thumb"] = thumb
        items.append(item)

    thumbed = [item for item in items if "_thumb" in item]
    groups: dict[int, list] = {}
    for index, item in enumerate(thumbed):
        groups.setdefault(index // SHEET_SIZE + 1, []).append((item["n"], item["_thumb"]))
    for sheet_no, members in groups.items():
        target = paths.review / "sheets" / f"sheet-{sheet_no:02d}.jpg"
        make_contact_sheet(members, target)
        for item in thumbed[(sheet_no - 1) * SHEET_SIZE: sheet_no * SHEET_SIZE]:
            item["sheet"] = _rel(target, paths)
    for item in thumbed:
        del item["_thumb"]

    pairs = []
    for rec in cat["files"]:
        if not rec.get("suspect_dup_of") or rec["near_dup_of"] or not rec["classify"].get("needs_ai"):
            continue
        mine = _thumb(rec, paths)
        origin = _thumb(catalog.record(cat, rec["suspect_dup_of"]), paths)
        if mine is not None and origin is not None:
            pairs.append((rec["file_id"], mine, origin))
    number_of = {item["file_id"]: item["n"] for item in items}
    for index in range(0, len(pairs), PAIRS_PER_SHEET):  # 每行：左格疑似（标 n），右格正本（标 n+10000）
        members = []
        for file_id, mine, origin in pairs[index:index + PAIRS_PER_SHEET]:
            members += [(number_of.get(file_id, 0), mine), (number_of.get(file_id, 0) + 10000, origin)]
        target = paths.review / "sheets" / f"dups-{index // PAIRS_PER_SHEET + 1:02d}.jpg"
        make_contact_sheet(members, target, cols=2)

    (paths.review / "to_classify.json").write_text(
        json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"count": len(items), "thumbed": len(thumbed), "sheets": len(groups),
            "dup_sheets": (len(pairs) + PAIRS_PER_SHEET - 1) // PAIRS_PER_SHEET}


def _validate(cat: dict, cfg: dict, decisions: list[dict]) -> list[str]:
    rules = cfg["classification"]
    allowed = {
        "category": set(category_dirs(cfg)) | {rules["unknown_category"]},
        "region": set(rules["regions"]) | {rules["unknown_category"]},
        "branch": set(rules["branches"]) | {rules["unknown_category"]},
        "tier": TIERS,
    }
    problems = []
    for index, decision in enumerate(decisions, 1):
        label = f"第 {index} 条（{decision.get('file_id')}）"
        rec = catalog.record(cat, str(decision.get("file_id", "")))
        if rec is None:
            problems.append(f"{label}：找不到该记录")
        unknown = set(decision) - DECISION_FIELDS
        if unknown:
            problems.append(f"{label}：无法识别的字段 {sorted(unknown)}")
        for key, choices in allowed.items():
            if decision.get(key) is not None and decision[key] not in choices:
                problems.append(f"{label}：{key}={decision[key]} 不在可选范围内")
        if (rec is not None and rec.get("suspect_dup_of") and not rec.get("near_dup_of")
                and decision.get("duplicate_of") is None):
            problems.append(f"{label}：该记录疑似重复必须裁决，duplicate_of 必须填正本 file_id 或 false（驳回）")
        origin = catalog.record(cat, str(decision.get("duplicate_of") or "")) if decision.get("duplicate_of") else None
        if decision.get("duplicate_of"):
            if origin is None or origin is rec:
                problems.append(f"{label}：duplicate_of 指向的记录不存在（或指向了自己）")
            elif origin["near_dup_of"]:
                problems.append(f"{label}：duplicate_of 指向的也是重复件，请指向正本 {origin['near_dup_of']}")
    return problems


def _retire(paths, cat: dict, rec: dict) -> None:
    """判为无关的文件只登记：撤下已产出的文本，清掉文本抽取与归档缓存，连同它抽出的内嵌图片。"""
    rec["tier"] = "T4"
    targets = [rec, *(child for child in cat["files"] if child.get("container") == rec["file_id"])]
    for target in targets:
        entry = target["cache"].get("text")
        if entry and entry.get("output"):
            (paths.root / entry["output"]).unlink(missing_ok=True)
        for stage in ("text", "copy"):
            target["cache"].pop(stage, None)


def apply(cat: dict, paths, cfg: dict, decisions: list[dict], by: str = "ai") -> list[str]:
    """校验并应用判定。有任何问题就原样返回问题列表、不改动清单；成功返回空列表。"""
    problems = _validate(cat, cfg, decisions)
    if problems:
        return problems
    for decision in decisions:
        rec = catalog.record(cat, decision["file_id"])
        previous = rec["category"]
        for key in ("category", "region", "branch", "tier"):
            if key in decision:
                rec[key] = decision[key]
        if "tier" not in decision and "category" in decision:
            rec["tier"] = cfg["classification"]["tier_defaults"].get(decision["category"])
        rec["classify"] = {"by": by, "rule": rec["classify"].get("rule"), "confidence": "high",
                           "needs_ai": False, "note": decision.get("note"), "at": catalog.now()}
        if "duplicate_of" in decision and decision["duplicate_of"] is not None:
            if decision["duplicate_of"] is False:  # 驳回：确认与该正本不是同一页（对其他正本仍会标记）
                rec["dup_rejected_of"] = rec["suspect_dup_of"]
                rec["suspect_dup_of"] = None
                rec["classify"]["dup_rejected"] = True
            elif decision["duplicate_of"]:
                rec["near_dup_of"] = decision["duplicate_of"]
                rec["suspect_dup_of"] = None
        if rec["category"] == "wuguan":
            _retire(paths, cat, rec)
        elif rec["category"] != previous:
            rec["cache"].pop("copy", None)  # 类别变了，归档位置要跟着变：下次 copy 重做
        catalog.cache_set(rec, "classify", "done", by=by)
    catalog.save(cat, paths)
    textstage.write_index(cat, paths)
    return []


def run_prepare(args) -> int:
    stats = prepare(paths_of(args), load_config())
    print(f"待复核 {stats['count']} 条 → work/review/to_classify.json")
    print(f"  图片与 PDF {stats['thumbed']} 条：拼贴图 {stats['sheets']} 张（work/review/sheets/sheet-*.jpg，格子左上角是 n）")
    print(f"  疑似重复对比图 {stats['dup_sheets']} 张（dups-*.jpg：每行左格疑似、右格正本，编号大于 10000 的是正本）")
    print("  文本类只看 hint 里的“文本开头”。判定写入 work/review/decisions.json 后运行 review apply。")
    return 0


def run_apply(args) -> int:
    paths = paths_of(args)
    cat = catalog.load(paths.catalog_yaml)
    decisions = json.loads(Path(args.decisions).read_text(encoding="utf-8"))["decisions"]
    problems = apply(cat, paths, load_config(), decisions, args.by)
    if problems:
        print("判定没有被应用，请修正后重跑：")
        for problem in problems:
            print(f"  - {problem}")
        return 2
    print(f"已应用 {len(decisions)} 条判定（来源 {args.by}）→ archive/catalog.yaml")
    if any(decision.get("category") == "wuguan" for decision in decisions):
        print("  其中判为无关的记录已撤下文本归档（只登记）")
    return 0


def _add_review(parser) -> None:
    """分类复核：prepare 生成待判清单与缩略图拼贴，apply 写回判定。"""
    actions = parser.add_subparsers(dest="action", metavar="<操作>")
    prep = actions.add_parser("prepare", help="生成 work/review/to_classify.json 与拼贴图")
    prep.set_defaults(func=run_prepare)
    app = actions.add_parser("apply", help="把 decisions.json 里的判定写回清单")
    app.add_argument("decisions", help="判定文件路径")
    app.add_argument("--by", choices=("ai", "user"), default="ai",
                     help="判定来源：ai（默认）或 user（用户确认，后续重跑不覆盖）")
    app.set_defaults(func=run_apply)


cli.register("review", _add_review)
```

`$SK/scripts/tangroot/commands.py`（整文件替换）：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
from tangroot import bootstrap  # noqa: F401
from tangroot import cache_cmd  # noqa: F401
from tangroot import review  # noqa: F401
from tangroot import scan  # noqa: F401
from tangroot import textstage  # noqa: F401
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_review.py -q`
Expected: `4 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/review.py .claude/skills/tang-root/scripts/tangroot/commands.py tests/test_review.py
git commit -F - <<'EOF'
feat: 命令 review 分类复核

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

---

### Task 17: 命令 copy（按类别归档）

**Files:**
- Create: `$SK/scripts/tangroot/archive.py`
- Modify: `$SK/scripts/tangroot/commands.py`（加一行）
- Test: `tests/test_archive_copy.py`

**Interfaces:**
- Consumes: `catalog.source_path` / `cache_get` / `cache_set` / `load` / `save`、`config.category_dirs` / `load_config` / `paths_of`、`naming.readable_stem`（Task 15）、`classify.UNDETERMINED`（Task 8）、`cli.register`。
- Produces: `archive.dest_dir(paths, dirs, rec) -> Path`；`archive.run_copy(paths) -> Counter`（统计键：`已归档` `命中缓存` `未定不复制` `无关只登记` `失败`）；CLI `copy`。成功后记录的 `archive_path` 是相对项目根的正斜杠路径。源目录不变；未定与 T4 只登记不复制；已确认的重复件不复制；压缩包按原目录结构复制解包出的成员。

- [ ] **Step 1: 写失败的测试**

`tests/test_archive_copy.py`：

```python
"""命令 copy：按内容类别归档，源目录不变。"""
import hashlib
import json
import zipfile
from pathlib import Path

import yaml
from PIL import Image

from helpers import jpeg_bytes, make_image, make_pdf


def _file_id(source: Path) -> str:
    return "f-" + hashlib.md5(source.read_bytes()).hexdigest()[:8]


def _setup(cli, tmp_path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    make_pdf(src / "零陵县志.pdf")  # 官方参考
    make_image(src / "倡议书.jpg", color=(20, 90, 160))  # 宗族事务
    make_image(src / "IMG_0001.jpg", color=(200, 30, 30))  # 未定，复核后定为影像
    Image.new("RGB", (320, 240), (200, 30, 30)).save(src / "QQ图片.jpg", quality=60)  # 复核后确认为重复
    (src / "招生简章.txt").write_text("招生简章", encoding="utf-8")  # T4
    with zipfile.ZipFile(src / "枫塘谱书.zip", "w") as archive:
        archive.writestr("谱书/p1.jpg", jpeg_bytes((30, 30, 200)))
    project = tmp_path / "proj"
    assert cli("--root", project, "scan", "--src", src).returncode == 0
    decisions = tmp_path / "decisions.json"
    decisions.write_text(json.dumps({"decisions": [
        {"file_id": _file_id(src / "IMG_0001.jpg"), "category": "yingxiang", "tier": "T2"},
        {"file_id": _file_id(src / "QQ图片.jpg"), "category": "yingxiang", "duplicate_of": _file_id(src / "IMG_0001.jpg")},
    ]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    return project, src


def test_copy_按类别归档_未定与无关不复制_源目录不变(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    result = cli("--root", project, "copy")
    assert result.returncode == 0, result.stderr
    assert "已归档 4 项" in result.stdout and "无关只登记 1" in result.stdout
    archive = project / "archive"
    gazetteer = archive / "05_官方参考" / f"{_file_id(src / '零陵县志.pdf')}_零陵县志"
    assert (gazetteer / "零陵县志.pdf").is_file()
    assert (archive / "08_宗族事务" / f"{_file_id(src / '倡议书.jpg')}_倡议书" / "倡议书.jpg").is_file()
    book = archive / "01_谱牒原件" / f"{_file_id(src / '枫塘谱书.zip')}_枫塘谱书"
    assert (book / "谱书" / "p1.jpg").is_file()
    assert not list(archive.rglob("招生简章*"))  # T4 只登记
    assert not list(archive.rglob("QQ图片*"))  # 重复件只登记
    assert len(list(src.iterdir())) == 6  # 源目录原样
    rec = next(r for r in yaml.safe_load((archive / "catalog.yaml").read_text(encoding="utf-8"))["files"]
               if r["names"][0]["name"] == "零陵县志.pdf")
    assert rec["archive_path"] == f"archive/05_官方参考/{_file_id(src / '零陵县志.pdf')}_零陵县志"

    again = cli("--root", project, "copy")
    assert "已归档 0 项" in again.stdout and "命中缓存 4" in again.stdout


def test_copy_改类别后重新归档到新位置(cli, tmp_path):
    project, src = _setup(cli, tmp_path)
    cli("--root", project, "copy")
    gazetteer_id = _file_id(src / "零陵县志.pdf")
    decisions = tmp_path / "move.json"
    decisions.write_text(json.dumps({"decisions": [{"file_id": gazetteer_id, "category": "xingshi"}]}), encoding="utf-8")
    assert cli("--root", project, "review", "apply", decisions).returncode == 0
    result = cli("--root", project, "copy")
    assert "已归档 1 项" in result.stdout
    assert not (project / "archive" / "05_官方参考" / f"{gazetteer_id}_零陵县志").exists()
    assert (project / "archive" / "06_姓氏典籍" / f"{gazetteer_id}_零陵县志" / "零陵县志.pdf").is_file()
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_archive_copy.py -q`
Expected: FAIL——第一个用例的 returncode 不为 0（命令行还不认识 `copy`）。

- [ ] **Step 3: 写实现**

`$SK/scripts/tangroot/archive.py`：

```python
"""命令 copy：把顶层资料单元复制到 archive/<序号_类别>/<file_id>_<可读名>/。源目录只读。"""
from __future__ import annotations

import shutil
from collections import Counter
from pathlib import Path

from tangroot import catalog, cli
from tangroot.classify import UNDETERMINED
from tangroot.config import category_dirs, load_config, paths_of
from tangroot.naming import readable_stem

ARCHIVE_FORMATS = {"zip", "rar", "7z"}


def dest_dir(paths, dirs: dict[str, str], rec: dict) -> Path:
    return paths.archive / dirs[rec["category"]] / f"{rec['file_id']}_{readable_stem(rec['names'][0]['name'])}"


def _remove_old(paths, rec: dict, target_dir: Path | None) -> None:
    """删除旧归档位置（类别变化或改为无关后）。只认 archive/<类别>/<单元> 一层，防路径逃逸。"""
    old_path = rec.get("archive_path")
    if not old_path:
        return
    old = (paths.root / old_path).resolve()
    if target_dir is not None and old == target_dir.resolve():
        return
    if old.parent.parent != paths.archive.resolve():
        return
    if old.exists():
        shutil.rmtree(old)


def _copy_unit(paths, dirs: dict[str, str], rec: dict, members: list[dict]) -> Path:
    target_dir = dest_dir(paths, dirs, rec)
    target_dir.mkdir(parents=True, exist_ok=True)
    if rec["real_format"] in ARCHIVE_FORMATS:
        for member in members:  # 压缩包：按原目录结构复制解包出的成员
            source = catalog.source_path(member, paths)
            if source is None:
                raise FileNotFoundError(f"找不到解包成员：{member['names'][0]['name']}")
            target = target_dir.joinpath(*member["member_path"].split("/"))
            if target_dir.resolve() not in target.resolve().parents:
                raise ValueError(f"成员路径越界：{member['member_path']}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    else:
        source = catalog.source_path(rec, paths)
        if source is None:
            raise FileNotFoundError("找不到源文件")
        shutil.copy2(source, target_dir / rec["names"][0]["name"])
    _remove_old(paths, rec, target_dir)  # 复制全部成功后才清旧位置，避免故障时两头落空
    return target_dir


def run_copy(paths) -> Counter:
    cat = catalog.load(paths.catalog_yaml)
    dirs = category_dirs(load_config())
    stats = Counter()
    members_of: dict[str, list[dict]] = {}
    for rec in cat["files"]:
        if rec["container"]:
            members_of.setdefault(rec["container"], []).append(rec)
    for rec in cat["files"]:
        if rec["container"] or rec["near_dup_of"]:
            continue  # 成员随压缩包归档；已确认的重复件只登记
        if rec["tier"] == "T4":
            _remove_old(paths, rec, None)  # 改判无关：移除此前归档的副本
            rec.pop("archive_path", None)
            stats["无关只登记"] += 1
            continue
        if not rec["category"] or rec["category"] == UNDETERMINED:
            stats["未定不复制"] += 1
            continue
        if catalog.cache_get(rec, "copy").get("status") == "done" and rec.get("archive_path"):
            stats["命中缓存"] += 1
            continue
        try:
            target = _copy_unit(paths, dirs, rec, members_of.get(rec["file_id"], []))
        except Exception as exc:
            catalog.cache_set(rec, "copy", "failed", error=str(exc))
            rec["error"] = f"归档失败：{exc}"
            stats["失败"] += 1
            continue
        catalog.cache_set(rec, "copy", "done")
        rec["archive_path"] = target.relative_to(paths.root).as_posix()
        rec.pop("error", None)  # 重试成功后清除旧错误
        stats["已归档"] += 1
    catalog.save(cat, paths)
    return stats


def run(args) -> int:
    paths = paths_of(args)
    stats = run_copy(paths)
    print(f"归档：已归档 {stats['已归档']} 项，命中缓存 {stats['命中缓存']}，未定不复制 {stats['未定不复制']}，"
          f"无关只登记 {stats['无关只登记']}，失败 {stats['失败']}")
    for rec in [r for r in catalog.load(paths.catalog_yaml)["files"] if r["cache"].get("copy", {}).get("status") == "failed"]:
        print(f"  ！{rec['names'][0]['name']}：{rec['cache']['copy'].get('error')}")
    return 0


def _add_copy(parser) -> None:
    """按内容类别归档复制；未定与 T4 只登记。"""
    parser.set_defaults(func=run)


cli.register("copy", _add_copy)
```

`$SK/scripts/tangroot/commands.py`（整文件替换）：

```python
"""导入全部命令模块以完成注册。新增命令时在这里加一行。"""
from tangroot import archive  # noqa: F401
from tangroot import bootstrap  # noqa: F401
from tangroot import cache_cmd  # noqa: F401
from tangroot import review  # noqa: F401
from tangroot import scan  # noqa: F401
from tangroot import textstage  # noqa: F401
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `.venv/Scripts/python.exe -m pytest tests/test_archive_copy.py -q`
Expected: `2 passed`

- [ ] **Step 5: 提交**

```bash
git add .claude/skills/tang-root/scripts/tangroot/archive.py .claude/skills/tang-root/scripts/tangroot/commands.py tests/test_archive_copy.py
git commit -F - <<'EOF'
feat: 命令 copy 按类别归档

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

### Task 18: 按规则对真实数据跑通 M1a，并收尾

**本任务由主会话亲自执行，不派给子代理**——它包含看图判断（分类复核）以及向用户汇报、等待确认。完成标志：真实数据的清单、文件名↔MD5 缓存、文本归档、分类归档全部产出；`cache verify` 对源目录 278 个文件全部报“已处理”；全量测试通过；用户已过目分类结果。

**Files:**
- Modify: `.gitignore`
- Modify: `README.md`
- Modify: `tests/test_skill_rules.py`
- Modify（仅当实际行为与本计划有出入时）: `$SK/SKILL.md` 及对应脚本

**Interfaces:**
- Consumes: 前面全部任务的命令。
- Produces: 真实数据下的 `archive/catalog.yaml`、`archive/catalog.csv`、`transcripts/text/`、`archive/<序号_类别>/`。

- [ ] **Step 1: 全量测试与语法检查**

Run: `.venv/Scripts/python.exe -I -m pytest tests -q`
Expected: 全部通过，`2 skipped`（rar 与真实 `.doc` 样本尚未指定）。

Run: `.venv/Scripts/python.exe -I -m compileall -q .claude/skills/tang-root/scripts/tangroot`
Expected: 无输出。

- [ ] **Step 2: 用真实样本补跑两个跳过的测试**

Run:

```bash
TANGROOT_RAR_FIXTURE="D:/QQ/QQ下载/宁远毛里坪唐氏家谱.rar" .venv/Scripts/python.exe -I -m pytest tests/test_unpack.py -q
TANGROOT_DOC_FIXTURE="D:/QQ/QQ下载/倡议书.doc" .venv/Scripts/python.exe -I -m pytest tests/test_extract_ole.py -q
```

Expected: `8 passed` 与 `5 passed`。rar 测试若失败：检查 `C:\Windows\System32\tar.exe` 是否存在，把原因写进汇报；**不要自行安装其他解压工具**。

- [ ] **Step 3: 环境自检后盘点真实数据**

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py bootstrap`
Expected: `缺失 0 项`。

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py scan --src "D:/QQ/QQ下载"`
Expected: 退出码 0；首行 `清单：358 条记录，387 个文件名`；`顶层文件：278`、`已解包：6`、`疑似重复标记：4`、`待复核：237`（以上是计划编写时对同一批数据的冒烟结果，实际应一致）；**不应出现 `解包失败：` 一行**（6 个独立压缩包全部解出：2 个 zip、3 个 rar、1 个 7z）；以 `！` 开头的行是读不出媒体信息的文件，逐条记下。

独立核对记录数（冒烟时两条命令的第一个数字都是 251；第二条的第二个数字 = 278 + 解包成员数，冒烟时为 387）：

```bash
.venv/Scripts/python.exe -I -c "import hashlib,pathlib,sys; d=pathlib.Path(sys.argv[1]); print(len({hashlib.md5(p.read_bytes()).hexdigest() for p in d.iterdir() if p.is_file()}))" "D:/QQ/QQ下载"
.venv/Scripts/python.exe -I -c "import pathlib,sys,yaml; c=yaml.safe_load(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')); print(sum(1 for r in c['files'] if not r['container']), sum(len(r['names']) for r in c['files']))" archive/catalog.yaml
```

- [ ] **Step 4: 先处理文本文档**

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py extract-text`
Expected: 首行 `文本文档处理：成功 85，无文本 1，仅图片 50，失败 0，命中缓存 0`（冒烟结果）。已知会出现的情况：`1234.doc` 这类空白文档记为“无文本”；扫描版 PDF 记为“仅图片”并列出留给 AI 识读的页；取文失败的以 `！` 开头逐条列出。把失败项原样写进汇报，不要自行安装额外工具。

核对：`ls transcripts/text/*.md | wc -l` 的数目等于成功数（冒烟时为 85）。

- [ ] **Step 5: 分类复核——按 SKILL.md「分类复核怎么做」执行**

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py review prepare`

Expected: `待复核 237 条`，拼贴图 18 张、对比图 1 张（冒烟结果）。然后用 Read 工具看 `work/review/sheets/sheet-*.jpg` 与 `dups-*.jpg`，读 `work/review/to_classify.json` 里每项的 `hint`，写出 `work/review/decisions.json`，再运行：

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py review apply work/review/decisions.json`
Expected: `已应用 M 条判定`，没有 `判定没有被应用`。

再运行一次 `review prepare`：Expected `待复核 0 条`。若确有拿不准的，保留为未定并在汇报里说明。

**停下汇报，等用户确认**：各类别与层级的数量、判为无关（T4）的名单、确认或否定的疑似重复。用户的口头改动写成判定文件后用 `review apply … --by user` 落盘。

- [ ] **Step 6: 归档与核对（用户确认后）**

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py copy`
Expected: `归档：已归档 X 项，命中缓存 0，未定不复制 0，无关只登记 4，失败 0`。

Run: `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py cache verify --dir "D:/QQ/QQ下载"`
Expected: `已处理：278    新别名：0    内容已变：0    新文件：0`。

- [ ] **Step 7: 幂等性验证**

依次重跑 `scan --src "D:/QQ/QQ下载"`、`extract-text`、`copy`。
Expected: `scan` 输出 `解包命中缓存：6` 且没有 `已解包：`；`extract-text` 的成功数为 0、`命中缓存` 等于成功+无文本+仅图片+失败之和（冒烟时为 136）；`copy` 输出 `已归档 0 项`。重跑后 `git status --short` 里 `archive/catalog.yaml` 没有出现非预期变化。

- [ ] **Step 8: 收尾——让清单与对照表入库、更新说明、提交**

`.gitignore`（整文件替换；原件与中间产物不入库，清单与对照表入库）：

```
# 原始资料与中间产物：体积大且含原件，不入库（清单与对照表除外）
/archive/*
!/archive/catalog.yaml
!/archive/catalog.csv
/work/

# 网站可选的页图副本
/site/pages/

# Python
.venv/
__pycache__/
*.pyc
.pytest_cache/

# Node
node_modules/
```

`tests/test_skill_rules.py` 里把 `test_已实现的命令都写进了规则` 整个函数替换为：

```python
def test_规则与命令行完全一致():
    documented = set(re.findall(r"^\| `([a-z-]+)` \|", _text(), flags=re.M))
    assert documented == set(cli.command_names()) == M1A_COMMANDS
```

`README.md`（整文件替换）：

````markdown
# 唐根录 · TangRoot

零陵唐氏族谱资料的归档、AI 识读、可信度评估与寻根可视化。

把家族 QQ 群十几年累积的族谱资料（谱牒原件照片与扫描、手写谱页、字辈汇总、源流考证、方志与谱目等）整理成可追溯、可评估、可检索的族谱知识库，并生成离线网站与报告。

> 状态：M1a（盘点归档与文本文档）已实现；M1b（图像预处理）起待实施。
> 项目规则见 [SKILL.md](.claude/skills/tang-root/SKILL.md)，设计见[设计规格](docs/superpowers/specs/2026-12-30-tang-root-design.md)。

## 怎么用

在项目根目录执行，命令前缀统一如下：

```bash
PY=.venv/Scripts/python.exe
$PY -I .claude/skills/tang-root/scripts/tr.py bootstrap                              # 环境自检
$PY -I .claude/skills/tang-root/scripts/tr.py scan --src "D:/QQ/QQ下载"               # 盘点：MD5、真实格式、解包、去重标记、规则分类
$PY -I .claude/skills/tang-root/scripts/tr.py extract-text                           # 先处理文本文档
$PY -I .claude/skills/tang-root/scripts/tr.py review prepare                         # 准备分类复核材料
$PY -I .claude/skills/tang-root/scripts/tr.py copy                                   # 按类别归档
$PY -I .claude/skills/tang-root/scripts/tr.py cache verify --dir "D:/QQ/QQ下载"      # 文件名 ↔ MD5 逐个核对
```

也可以直接让 Claude Code 按规则办事：对它说“按 tang-root 规则处理族谱资料”。

## 目录

| 路径 | 内容 |
|---|---|
| `.claude/skills/tang-root/` | 项目规则（`SKILL.md`）、领域配置、脚本 |
| `docs/superpowers/` | 设计规格与实施计划 |
| `archive/` | 归档原件（不入库）；`catalog.yaml`、`catalog.csv` 是清单兼「文件名 ↔ MD5」缓存台账（入库） |
| `work/` | 中间产物：解包、缩略图、抽取产物（不入库，可重建） |
| `transcripts/text/` | 脚本抽取的文本文档；`_index.csv` 是对照表 |
| `tests/` | pytest 测试 |

## 开发

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r tests/requirements.txt
npm --prefix .claude/skills/tang-root/scripts install
.venv/Scripts/python.exe -I -m pytest tests -q
```

## 注意

仓库含家族资料（`transcripts/`、`archive/catalog.*`）。把仓库公开之前，先确认这些内容是否应当公开。
````

Run: `.venv/Scripts/python.exe -I -m pytest tests -q`
Expected: 全部通过。

```bash
git add .gitignore README.md tests/test_skill_rules.py .claude/skills/tang-root archive/catalog.yaml archive/catalog.csv transcripts
git commit -F - <<'EOF'
feat: 按规则跑通 M1a——真实数据的清单、文本归档与分类归档

Co-Authored-By: Claude Code <noreply@anthropic.com>
EOF
```

Expected: 提交成功；`git status --short` 无输出。

- [ ] **Step 9: 向用户汇报**

按铁律 9 汇报：清单记录数与文件名数、解包结果、文本文档的成功/无文本/仅图片/失败数、分类汇总与 T4 名单、归档目录结构、`cache verify` 结果、测试结果、已知问题。然后等用户决定是否合并回 `main`（走 `superpowers:finishing-a-development-branch`）以及是否开始 M1b 计划。
