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
