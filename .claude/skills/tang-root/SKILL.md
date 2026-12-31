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
3. `preprocess`：对 T1～T3 及未定的图片与扫描页做判向、裁边、增强与分档估算（零 token），产出 `work/prepared/` 与 `work/preprocess_report.yaml`；M1a 遗留的未定记录会拼出补判拼贴。
4. `budget`：读预处理报告输出识读预算表；进入识读（M2）之前必须先看预算表并确定范围。
5. `recognize plan` → 逐批派子代理粗筛 → `recognize ingest` → `recognize prepare-images` → 逐批派子代理转写 → `recognize ingest-transcribe` → 逐批派子代理校对 → `recognize compare`：AI 识读循环；提示词见 `.claude/skills/tang-root/references/`（coarse/transcribe/proofread-prompt.md，手写谱页另有 transcription-handwritten.md）；断点续跑，低置信与差异超阈的页进待复核。
6. `review prepare` → 看材料做判断 → `review apply`：把规则判不出的文件、疑似重复的图片定下来。
7. `copy`：按内容类别归档。
8. `cache verify`：拿源目录（或新下载的目录）与清单逐文件核对。
9. 向用户汇报，等用户确认后再进入下一里程碑。

## 命令

在项目根目录执行，前缀统一为 `.venv/Scripts/python.exe -I .claude/skills/tang-root/scripts/tr.py`。

| 命令 | 说明 |
|---|---|
| `bootstrap` | 环境自检：Python 包、Node、word-extractor、系统 tar.exe。只检查不安装；有缺失时退出码 1。 |
| `scan` | `scan --src <源目录>`：盘点。幂等，可重复运行；规则变化后重跑即可，AI 与用户做过的判定不会被覆盖。 |
| `extract-text` | 先处理文本文档；`--only <file_id>...` 只处理指定文件。命中缓存的文件自动跳过。 |
| `preprocess` | 图片与扫描页预处理：判向、裁边、增强、分档估算。零 token；重跑命中缓存自动跳过。 |
| `budget` | `budget [--tier T1] [--category zupu] [--max-tokens N]`：识读预算表，分项与合计，超软上限提示缩小范围。 |
| `recognize` | `recognize plan / prepare-images / ingest / ingest-transcribe / compare / status`：AI 识读的规划、落账与双路比对；看图由子代理按 references/ 提示词完成。 |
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

M1a（盘点归档与文本文档）与 M1b（图像预处理与预算表）已实施；M2 AI 识读、M3 融合与可信度、M4 产出未实施，各自的规则在对应计划实施时追加到本文件。
