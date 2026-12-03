# argument-logic-reviewer — 论文逻辑与论证审查 Skill

## 用途

**通顺 ≠ 成立**。查主张与证据之间的断裂，逐条定位到段/句，并区分"事实错误 / 证据不足 / 表述问题"。

六类断裂：① 结论强度超出数据；② 引用不支持所引句；③ 方法回答不了研究问题；④ 统计口径与结论方向相反；⑤ 引言承诺在结果未交付；⑥ 相关表述成因果。

本题的关键增量是**判定不靠语感**：五规则 E1–E5 逐条可复算，严重度分级有明确依据，三类主张严格区分。

## 触发语句示例

- "审一下这篇稿子的论证链条，哪些结论超出了数据支撑，逐句给我定位。"
- "引言说要验证机制，结果里好像没做，帮我查承诺-交付缺口。"
- "这是观察性研究却写了因果结论，帮我分级并给可执行的改写建议。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、稿件全文 | 必需 |
| `claims.csv` | 逐条主张（含 `claim_type` / `strength` / `evidence_ids` / `quote` / `locator`） | status=failed |
| `evidence.csv`（可选） | 证据条目（本文实验 / 引用结果、设计类型） | E2/E3 判定受限，登记 |
| `sections.json`（可选） | 引言承诺 / 方法执行 / 结果交付 / 讨论声称四清单 | 承诺缺口检查跳过并说明 |
| `--primary C1,C2` | 指定**主结论**主张 ID，用于 critical 判级 | 未指定则无 critical，须说明 |

输入列详见脚本头部 docstring。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`。
2. 建立**承诺-交付-结论三张清单**（引言承诺 / 方法执行 / 结果交付 / 讨论声称）。
3. 逐段抽取论断（主张 + 强度词）与证据（数据/图表/文献），落成 `claims.csv` + `evidence.csv` + `sections.json`。
4. 真实运行 `claim_evidence_audit.py` → 五规则判定 + 严重度分级 + 一致性交叉。
5. `reconcile.py` 断言 **主张数 = 各严重度之和**。
6. 按 SKILL.md §4 汇总 `result.json`，**critical 必须显式登记不得隐去**。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `claim_evidence_audit.py` | `python3 scripts/claim_evidence_audit.py claims.csv [--evidence evidence.csv] [--sections sections.json] [--primary C1,C2]` | `claim_audit.csv`、`consistency.csv`、`audit_summary.json`、`counts.json` | **存在 critical → 1** |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。

### 判定规则（逐条可复算）

| 规则 | 触发条件 | 问题标签 |
|---|---|---|
| E1 | `evidence_ids` 为空 | `unsupported` |
| E2 | `strength=causal` 但证据非「本文实验 + 随机/对照设计」；或 `comparative` 但无对照证据 | `overclaim` |
| E3 | `claim_type=author_claim` 但证据全为 `cited_result` | `citation_mismatch` |
| E4 | `claim_type=hypothesis` 却用 causal/comparative 强度 | `hypothesis_as_fact` |
| E5 | `quote` 或 `locator` 为空 | `unlocatable` |

**三类主张严格区分**：`author_claim`（作者主张）/ `cited_view`（引用他人观点）/ `hypothesis`（假设情形）——**假设当结论是独立问题类型**，不与 overclaim 混同。

### 严重度分级依据（可解释，不是拍脑袋）

| severity | 依据 |
|---|---|
| `critical` | 影响**主结论**（`--primary` 指定）且属 unsupported/overclaim，**不可仅靠改写修复** |
| `major` | 非主结论的硬问题，或假设当结论——需补实验/补分析 |
| `minor` | 可改写修复（措辞降级、补定位） |
| `clean` | 无问题 |

四类计数写进 summary，`reconcile.py` 断言 **主张数 = 各严重度之和**。

每条给**落到句子的修改建议**（按问题类型生成具体动作，如"把因果表述降级为相关性，句尾补限定条件（在本样本/本条件下）"），不是"建议修改措辞"这类空话。

## 本地实测行为（演示数据，非正式案例答案）

用自造稿件抽取结果端到端跑通，脚本实际输出：

- **C1**：RCT 设计 + 因果表述 → 判 **clean**（不误报）。
- **C2**：观察性设计却写因果结论、且属 `--primary` 主结论 → 判 **critical**，退出码 1。
- `consistency.csv` 抓出三类跨段不一致：**引言承诺 mechanism 在结果未兑现**、**摘要与正文结论强度不一致**、**正文引用的 Fig.3 在图表清单中不存在**。
- 严重度计数对账 **ALL PASS**。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `findings`（逐条 `{claim_id, issue, severity, quote, locator, basis, suggestion}`）+ `claim_types`（三类计数）+ `severity_counts`（四类）+ `consistency`（承诺缺口 / 强度不一致 / 图表引用错位）+ `primary_claims` + `audit_summary_file` + `reconciliation` + `gaps/needs_review/uncertainty_notes/changes`。

## 异常速查

| 情况 | 处置 |
|---|---|
| 输入缺失/损坏 | status=failed 写明 |
| 无法判定（需原始数据/全文） | `needs_review` / uncertainty，**不硬判** |
| 未指定主结论 | 无 critical 判级，明确声明该限制 |
| 存在 critical | **显式登记**，退出码 1，不得隐去或降级 |
| 预算不足 | 主结论审查 + critical/major 优先落盘 partial |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

以输入稿件与材料为事实依据，**不编造记录、引用内容、图表编号与数据**；引用错配判断只在所引文献内容可得时给出，否则标 needs_review。

## 复用说明

`claims.csv` 的抽取结构（主张 + 强度 + 证据 ID + 定位）可迁移到任何论证审查场景（尽调报告、政策文件、商业计划书的证据链核查）。E1–E5 规则表与四级严重度框架可按领域改写；`claim_evidence_audit.py` 可独立用作"主张-证据"对账工具。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `claim_evidence_audit.py`**（E1–E5 可复算规则 + 三类主张区分 + 四级严重度 + 跨段一致性表），把原先描述性的"六类断裂"改为脚本真实产出、逐条带证据的审查表。自查清单见 SKILL.md §6。