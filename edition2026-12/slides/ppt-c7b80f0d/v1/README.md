# paper-to-slides-converter — 论文转学术 PPT Skill

## 用途

把连续的论文叙述**重写为页级离散表达**（不是按段落搬运）。三条交付标准：

1. **主线与论文自身贡献一致**——先定"整份 PPT 要讲清的一句主线"，再分配到页；
2. **每页内容可回溯论文位置**——图/表/公式/章节编号逐页登记；
3. **成品可打开、播放、编辑，他人可复跑同一版式**。

本题的关键增量是 **F1–F6 真实 OOXML 核验**：不采信"声称用了模板占位符 / 声称有备注 / 声称字号达标"，直接读 pptx 内部结构。

不负责：论文精读结论生成、科研绘图的图形设计与美化、学术写作润色。

## 触发语句示例

- "把这篇论文转成 10 页学术 PPT，每页一个主张，图表编号别错位，备注不要复述页面文字。"
- "用这个模板生成可编辑 pptx，帮我校验是不是真的用了母版占位符而不是文本框堆砌。"
- "导出 PDF 后帮我核对页数、字号和备注是不是都真的落进文件里了。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` + `task.md` | `case_id`、`output_contract`、页数/时长/受众约束 | 必需 |
| 论文材料 | 正文 / 图表 / 图注 | status=failed，**不虚构内容** |
| 目标模板 pptx | 母版/版式/占位符结构、主题字体色、字号层级、页脚规则 | 登记 gaps |
| `plan.json` | 页级设计（claim / role / source / bullets / notes） | 无法审计 |
| 论文图表清单 | `--paper-figures Fig.1,…,Table1,…` 供 P3 防张冠李戴 | P3 跳过并说明 |

`plan.json` 结构详见脚本头部 docstring。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；盘点论文与模板，记录模板约束。
2. Step 1 主线提取（问题/做法/证据/限制）→ Step 2 页级设计与信息分层（≤4 条/页）→ Step 3 图表引用与证据保留 → Step 4 讲稿备注（**不重复页面文字**）。
3. Step 5 用 python-pptx 在**正确占位符**内生成可编辑 pptx + 导出 PDF。
4. Step 6 真实运行 `deck_audit.py`（内容层 P1–P8 + 文件层 F1–F6）。
5. **存在 FAIL 即不得宣称可交付**（退出码 1）→ 修完重跑再交付。
6. `reconcile.py` 对账。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `deck_audit.py` | `python3 scripts/deck_audit.py plan.json [--pptx deck.pptx] [--pdf deck.pdf] [--paper-figures Fig.1,…]` | `deck_audit.csv`、`deck_summary.json`、`counts.json` | **有 FAIL → 1** |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1 |

审计脚本**只读 OOXML**（`zipfile` + `ElementTree`），无第三方依赖；生成 pptx 用 python-pptx（评测环境预装）。

### 内容层规则 P1–P8

| 规则 | 检查点 | 判级 |
|---|---|---|
| P1 | 一页一主张（claim 非空） | FAIL |
| P2 | 非标题/结论页必须有论文来源定位 | FAIL |
| P3 | **引用的图表编号必须存在于论文清单**（防张冠李戴） | FAIL |
| P4 | 搬运数值必须带单位 + 论文定位（表号行号） | FAIL |
| P5 | 要点数超上限 FAIL；单条 >120 字 WARN | FAIL/WARN |
| P6 | 备注与页面文字重合度 >0.6（复述而非补充） | WARN |
| P7 | 主线缺 method/result/limitation 环节 | WARN |
| P8 | 页数超约束 | FAIL |

### 真实文件层核验 F1–F6

| 规则 | 读什么 | 判级 |
|---|---|---|
| F1 | `ppt/slides/slideN.xml` 实际页数 vs plan | 不符 FAIL |
| F2 | 每页 `_rels` 是否链接 slideLayout + 是否存在 `p:ph` 占位符 | **纯文本框堆砌 FAIL** |
| F3 | `notesSlides` 实际存在且文本非空的条数 | 少于页数 FAIL |
| F4 | 遍历 `a:rPr/@sz` 取**实测最小字号** | < 下限 FAIL |
| F5 | `ppt/media/` 嵌入媒体数 | 记录 |
| F6 | PDF 真实页数（数 `/Type /Page`） | 不符 FAIL |

## 本地实测行为（演示数据，非正式案例答案）

用 python-pptx 真实生成的 deck 端到端跑通：

- **正例**：4 页全部母版继承（`layouts_linked=4`、`textboxes_only_slides=0`）、**4 条非空备注**、实测最小字号 **20pt** → 全 **PASS**。
- **坏例**：引用不存在的 **Fig.9**（张冠李戴）、数值无单位无定位、单页 5 要点超密度、**0 条备注**、实测 **10pt** → **5 类 FAIL 全部精准检出**，退出码 1。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `outline`（`main_line` + 逐页 `claim`/`role`）+ `page_evidence`（逐页论文定位）+ `numbers_audit`（数值 + `paper_locator` + `match`）+ `files`（pptx 可编辑 / pdf / notes_included）+ `template_compliance` + `export_check` + **`pptx_measured`**（slides / layouts_linked / textboxes_only_slides / notes_nonempty / min_font_pt / media_embedded）+ **`pdf_measured_pages`** + `deck_audit_file` + `audit_counts` + `deliverable_ready` + `blocking_failures` + `gaps/uncertainty_notes/changes`。

硬性要求：`page_evidence` 覆盖全部内容页；`numbers_audit` 全对；`template_compliance` 无违规才允许 success；讲稿备注每页都有且不重复页面文字。

## 异常速查

| 情况 | 处置 |
|---|---|
| 论文或模板缺失 | status=failed 说明，**不虚构内容** |
| 图表无法嵌入（仅文字材料） | 引用编号 + 文字描述，登记 gaps |
| 页数约束与内容冲突 | 按主线优先级取舍，取舍记录 changes |
| 未提供 pptx/pdf 文件 | F1–F6 跳过并说明，**不凭 plan 声明判 PASS** |
| 存在 FAIL | 退出码 1，`blocking_failures` 列明，不得宣称可交付 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 复用说明

`plan.json` 的页级结构（claim / role / source / bullets / notes）可迁移到任何"长文档转演示"场景（研报转路演、技术方案转评审汇报）。**纯标准库 OOXML 核验**（占位符继承、备注非空、实测最小字号、PDF 页数）可独立用作 pptx 交付前的体检工具，无需安装 Office。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `deck_audit.py`**（P1–P8 内容规则 + F1–F6 真实 OOXML/PDF 核验），把原先描述性的"模板合规与导出检查"改为读真实文件、逐规则可核对的审计表。自查清单见 SKILL.md §6。