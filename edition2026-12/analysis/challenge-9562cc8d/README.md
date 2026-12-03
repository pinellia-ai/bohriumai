# publication-figure-builder — 科研数据可视化 Skill

## 用途

从数据表到**可投稿图件**的完整链条：口径确认 → 假设检查 → 类型与编码 → 标注齐全 → 合规导出。

铁律：**图不错误改变结论**（截断轴 / 双轴混淆 / 色阶非线性都算）。

本题的关键增量是 **R10/R11 实测 DPI**：只看声明值会漏掉"声称 300dpi 但图只有 300px"的情况。脚本读真实 PNG 的 IHDR 像素与 pHYs 元数据，再按实际输出栏宽反算有效 DPI。

## 触发语句示例

- "按本 Skill 把这张数据表做成可投稿的图，先声明缺失/异常处理口径。"
- "帮我审一下这几张图是否符合期刊规格，分辨率、字号、色盲友好都要查。"
- "这张图声称 300dpi，但按单栏 85mm 输出到底够不够？给我算实际有效 DPI。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、数据表、目标期刊/报告要求 | 必需 |
| 数据表 | 画图前口径定稿（缺失/异常/重复如何处理） | status=failed |
| `spec.json` | `figures[]` 含 `data_type/purpose/chart/encoding/labels/style/export` | 无法审计，登记 |
| 真实图片文件 | `--images fig1.png …` 供 R10/R11 实测 | R10/R11 标 SKIPPED，不凭声明下结论 |

`spec.json` 结构详见脚本头部 docstring。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；**数据口径声明先定稿**。
2. Step 1 假设与类型选择 → Step 2 编码正确性 → Step 3 标注齐全 → Step 4 导出与复现（绘图代码交付，数据→图可一键重绘）。
3. 把每张图的选型/编码/标注/样式/导出写成 `spec.json`，真实运行 `figure_spec_check.py`。
4. **存在 FAIL 即不得宣称发表级**（退出码 1）→ 修完重跑再交付。
5. `reconcile.py` 断言 **检查数 = PASS + WARN + FAIL**。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `figure_spec_check.py` | `python3 scripts/figure_spec_check.py spec.json [--images fig1.png …]` | `figure_audit.csv`（逐规则 PASS/WARN/FAIL + 依据）、`figure_summary.json`、`counts.json` | **有 FAIL → 1** |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv`（断言 检查数 = PASS+WARN+FAIL） | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖（PNG 解析用 `struct` + `zlib`）。

### R1–R11 规格规则

| 规则 | 检查点 | 判级 |
|---|---|---|
| R1 图型适配 | pie/radar 用于 comparison/trend（角度面积夸大差异） | FAIL |
| R2 零基线 | 柱状图 y 轴非零起点（长度编码夸大） | FAIL |
| R3 面积编码 | 用面积表达数值大小 | WARN |
| R4 双轴 | 未说明两轴口径 | WARN |
| R5 类别数 | > 8 类靠颜色区分 | WARN |
| R6 标注完整 | 轴标目/单位/图例/误差线定义/n/统计方法/独立图注 缺项 | FAIL |
| R7 可读性 | 最小字号 < 7pt、非色盲友好、灰度不可辨 | FAIL |
| R8 导出规格 | 位图 dpi < 300；矢量未声明字体嵌入 | FAIL |
| R9 画布宽度 | 单栏 > 90mm / 双栏 > 190mm | WARN |
| **R10 实测 DPI** | **读真实 PNG 的 IHDR 像素与 pHYs 元数据** | FAIL/WARN |
| **R11 有效 DPI** | **按实际输出栏宽反算 `像素宽 / (mm/25.4)`** | FAIL |

## 本地实测行为（演示数据，非正式案例答案）

用自造 spec 与真实 PNG 端到端跑通，脚本实际输出：

- **fig1**：真实像素宽 **1004px**，按 **85mm** 单栏输出 → 有效 **300 dpi** → **PASS**。
- **fig2**：声明 150dpi，但真实像素宽仅 **300px**，按 **120mm** 输出 → 有效 **63.5 dpi** → **FAIL**（纯声明式检查抓不到）。
- 检查数对账 **ALL PASS**。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `data_conventions`（缺失/异常/重复处理声明）+ `figures`（逐图 `{chart_type, rationale, encoding, labels, export}`）+ `figure_audit`（R1–R11 逐项结果 + 依据）+ `measured_dpi` / `effective_dpi` + `publication_ready`（有 FAIL 则 false）+ `code_file` / `data_mapping` + `reconciliation` + `gaps/uncertainty_notes/changes`。

保留原始值、规则、结果、图表/代码与质量检查；每条结论带来源定位。

## 异常速查

| 情况 | 处置 |
|---|---|
| 数据/材料缺失 | status=failed 写明 |
| 图片文件不可读 | R10/R11 标 SKIPPED + 说明，**不凭声明判 PASS** |
| 无法解释的结果 | uncertainty 如实登记 |
| 存在 FAIL | 退出码 1，**不得宣称发表级**，修完重跑 |
| 预算不足 | 核心图 + 审计优先落盘 partial |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

数据/配置/日志/文献是事实依据，**不编造数据、运行结果与软件状态**；DPI 与像素数一律来自真实文件解析，不采信 spec 中的声明值。

## 复用说明

`spec.json` 换成自己期刊的规格要求即可复用（不同出版社 dpi/栏宽/字号门槛不同）。**纯标准库 PNG 元数据解析（IHDR/pHYs）+ 按栏宽反算有效 DPI** 这套实现可独立用于任何投稿前的图件体检，无需 PIL/ImageMagick。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `figure_spec_check.py`**（R1–R9 规格规则 + R10 真实 PNG 元数据解析 + R11 有效 DPI 反算），把原先描述性的"导出合规"改为读真实文件、逐规则可核对的审计表。自查清单见 SKILL.md §6。