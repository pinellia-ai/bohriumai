# study-quality-appraiser — 文献研究质量评价 Skill

## 用途

让**同一篇文献不同人评出同一结果**：固定维度 + 统一分级规则 + 每个判断锚定原文位置。评价的是**研究设计对结论的支撑度**，不是论文写作好坏。

本题最容易失分的地方是**把"没报告"当成"没问题"**。本 Skill 用四态强制区分：

| `judgment` | 含义 | factor |
|---|---|---|
| `present` | 明确存在该偏倚/缺陷 | 1.0 |
| `possible` | 可能存在（有迹象但不确证） | 0.5 |
| `not_seen` | **有足够证据表明不存在** | 0.0 |
| `insufficient` | **证据不足，材料未报告** | 0.5（保守计入，**单列统计**） |

`insufficient` **绝不能被当成 `not_seen`**。脚本强制四态枚举，非法值一律归入 `insufficient`。

## 触发语句示例

- "按固定维度评价这篇文献的研究质量，每个判断给出原文位置和分级依据。"
- "这篇只有摘要，帮我评能评的部分，评不了的明确标出来别硬判。"
- "两位评审对同一篇给了不同等级，帮我定位分歧条目并按量表裁决。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、待评文献、评价维度要求 | 必需 |
| `items.csv` | 列 `item_id,domain,question,judgment,evidence_quote,locator,weight` | status=failed |
| `rubric.json` | 各域权重 + 阈值 + 证据不足占比上限 | 用默认 rubric 并声明 |
| `review.csv`（可选） | 列 `item_id,reviewer_judgment,reason` | 无复核则跳过 disagreements |

**默认 rubric**：design 权重 3；sampling / measurement / analysis 权重 2；reporting 权重 1；阈值 `high=0.5` / `some=0.2`；证据不足占比上限 `0.4`。换文献类型改 `rubric.json` 即可，**改动须随产物交付留痕**。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；建立分级标准的**可观察判据**。
2. 五维评价（D1 设计-结论匹配 / D2 样本与统计 / D3 偏倚风险落到环节 / D4 报告完整性 / D5 结论边界），逐条抽原文证据与句级定位，落成 `items.csv`。
3. 真实运行 `quality_grade.py` → 四态矩阵 + 域分数 + 可复算分级 + 分歧裁决。
4. `reconcile.py` 断言 **条目数 = 四态计数和**。
5. 按 SKILL.md §4 汇总 `result.json`（每维度带 `rule_applied` + 原文证据定位）。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `quality_grade.py` | `python3 scripts/quality_grade.py items.csv [--rubric rubric.json] [--review review.csv]` | `quality_matrix.csv`、`domain_scores.csv`、`grade_breakdown.csv`、`disagreements.csv`、`quality_summary.json`、`counts.json` | 有未处置项 → 1 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv`（断言 条目数 = 四态计数和） | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。

### 分级算法（每一步可复算，不给孤立标签）

```
risk_score = Σ(weight × factor) / Σ(weight)
grade      = high (≥0.5) | some (≥0.2) | low
若 insufficient 加权占比 > 0.4 → 等级封顶为 some 并标 evidence_limited
```

`grade_breakdown.csv` 逐步列出：加权和、权重和、分数、两个阈值、原始等级、证据不足占比、封顶阈值、是否封顶、最终等级——**他人拿这张表能复算出同一个等级**。`domain_scores.csv` 给每域四态计数与加权分，说明等级由哪些域贡献。

### 证据定位与复核沉淀

- `locator` 必须是**页+段+句或表号**，不能只到章节。非 `insufficient` 条目缺 `locator` 或 `evidence_quote` → 列入 `unlocatable_items` 告警。
- `review.csv` 与初判不一致 → 记入 `disagreements.csv`，按**复核者优先**裁决并标 `rubric_refinement_candidate`：分歧变成量表改进线索，而不是一次性修补。

## 本地实测行为（演示数据，非正式案例答案）

用自造条目端到端跑通，脚本实际输出：

- 正常场景 `risk_score = 0.4667` → 落在 `[0.2, 0.5)` → 判 **some**，`grade_breakdown.csv` 每一步数字可复算。
- **封顶实测**：把 `insufficient` 加权占比调到 **0.6**（> 0.4）→ 原始等级被**封顶为 some** 并标 `evidence_limited`，避免把"材料没报告"直接算成"高偏倚风险"。
- 四态计数对账 **ALL PASS**；非法 judgment 值被归入 `insufficient` 而非静默丢弃。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `study_snapshot` + `dimensions`（逐维 `grade`/`rule_applied`/`evidence` 含 `quote`+`loc`）+ `bias_risks`（落到 selection/measurement/confounding/attrition 环节）+ `reporting_gaps` + `overall`（grade + justification）+ `rubric`（前置可复核）+ `judgment_counts`（四态）+ `grade_breakdown_file` + `evidence_limited` + `unlocatable_items` + `disagreements` + `reconciliation` + `gaps/uncertainty_notes/changes`。

硬性要求：每维度有 `rule_applied` + 原文定位；`bias_risks` 落到环节；rubric 前置；`overall` 与维度一致不自相矛盾。

## 异常速查

| 情况 | 处置 |
|---|---|
| 仅摘要可评 | 正文级维度标 `insufficient`，overall 注明受限（可能触发封顶） |
| 原文与评价要求冲突 | 以原文为准，冲突登记 |
| 条目缺句级定位 | 进 `unlocatable_items` 告警，不假装已锚定 |
| 复核分歧 | 复核者优先 + 标量表改进候选，留痕 |
| 预算不足 | D1/D3（设计匹配 + 偏倚）优先落盘 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

仅依据组织方提供的语料快照，**不声称实时检索与全球覆盖**；不编造原文内容、样本量、统计结果。材料未报告的一律 `insufficient`，不推断为"无问题"。

## 复用说明

`rubric.json` 换成自己的维度权重与阈值即可用于其他文献类型（RCT / 队列 / 诊断准确性研究各有量表）。四态区分 + 可复算分级 + 证据不足封顶这套结构可迁移到任何"证据不齐也要给评级"的场景（供应商风险评级、合规检查、代码审计打分）。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `quality_grade.py`**（四态强制枚举 + 加权可复算分级 + 证据不足封顶 + 分歧裁决），把原先描述性的"三档评价"改为脚本真实产出、他人可复算的等级推导链。自查清单见 SKILL.md §6（10 条）。