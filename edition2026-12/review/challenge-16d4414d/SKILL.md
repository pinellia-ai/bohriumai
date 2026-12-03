---
name: argument-logic-reviewer
description: |
  论文逻辑与论证审查 Skill。查主张与证据的断裂：结论强度超出数据支撑、引用不支持所引
  句、方法回答不了研究问题、统计口径与结论方向相反、承诺未交付、相关写成因果。
  论断-证据清单逐条抽取比对；判断指回原文；区分事实错误/证据不足/表述问题。
---

# Argument & Logic Reviewer — 论文逻辑与论证审查 Skill

## 1. 用途与适用范围

通顺≠成立。六类断裂检测：① 结论强度超出数据；② 引用不支持所引句；③ 方法回答不了研究问题；④ 统计口径与结论方向相反；⑤ 引言承诺在结果未交付；⑥ 相关表述成因果。逐条定位到段/句。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、稿件全文。
2. 建立**承诺-交付-结论三张清单**：引言承诺的研究问题/分析；方法实际执行的；结果交付的；讨论声称的结论。

## 3. 工作流程

### Step 1 论断-证据清单
- 逐段抽取论断（主张+强度词）与证据（数据/图表/文献）——断裂检测的基础。

### Step 2 六类断裂比对
- 强度越界：结论句 vs 数据支撑范围（样本/条件/显著性）。
- 引用错配：所引文献内容 vs 被支撑句。
- 方法-问题错配：研究问题需要因果/比较，方法只能给相关/描述。
- 口径反向：统计口径与结论描述方向矛盾。
- 承诺缺口：三清单交叉（承诺∧未交付；交付∧未讨论）。
- 因果越界：相关设计+因果表述。

### Step 3 分级输出（脚本执行，严重度可解释）
把 Step 1/2 的抽取结果落成 `claims.csv` + `evidence.csv` + `sections.json`，运行：

```
python3 scripts/claim_evidence_audit.py claims.csv --sections sections.json --primary C1,C2
```

→ `claim_audit.csv` / `consistency.csv` / `audit_summary.json` / `counts.json`。

**判定规则（逐条可复算，不靠语感）**

| 规则 | 触发条件 | 问题标签 |
|---|---|---|
| E1 | `evidence_ids` 为空 | `unsupported` |
| E2 | `strength=causal` 但证据非「本文实验 + 随机/对照设计」；或 `comparative` 但无对照证据 | `overclaim` |
| E3 | `claim_type=author_claim` 但证据全为 `cited_result` | `citation_mismatch` |
| E4 | `claim_type=hypothesis` 却用 causal/comparative 强度 | `hypothesis_as_fact` |
| E5 | `quote` 或 `locator` 为空 | `unlocatable` |

**三类主张严格区分**：`author_claim`（作者主张）/ `cited_view`（引用他人观点）/ `hypothesis`（假设情形）——假设当结论是独立问题类型，不与 overclaim 混同。

**严重度分级依据（可解释，不是拍脑袋）**
- `critical`：影响**主结论**（`--primary` 指定）且属 unsupported/overclaim，不可仅靠改写修复。
- `major`：非主结论的硬问题，或假设当结论——需补实验/补分析。
- `minor`：可改写修复（措辞降级、补定位）。
- `clean`：无问题。四类计数写进 summary，`reconcile.py` 断言 **主张数 = 各严重度之和**。

**每条给落到句子的修改建议**（脚本按问题类型生成具体动作，如"把因果表述降级为相关性，句尾补限定条件（在本样本/本条件下）"），不是"建议修改措辞"这类空话。

### Step 4 章节衔接与前后一致性（脚本比对）
`sections.json` 提供 `intro_promises` / `methods_delivered` / `abstract_conclusion` / `body_conclusion` / `figure_refs` / `text_figure_refs`，脚本逐项比对生成 `consistency.csv`：
- **承诺缺口**：引言承诺但方法/结果未交付 → FAIL（逐条列出缺哪个）。
- **摘要 vs 正文**：结论表述不一致 → FAIL，提示核对强度与限定条件。
- **图表引用**：正文引用了不存在的图表编号 → FAIL；图表存在但正文从未引用 → WARN。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "argument_logic_review",
  "status": "success | partial | failed",
  "claim_evidence_map": [{"claim_id":"c3","loc":{"section":5,"para":2},"claim":"...","strength_word":"证明","evidence":"Fig.3（相关性）","gap":"因果越界"}],
  "breaks": [
    {"break_id":"b1","type":"overclaim | citation_mismatch | method_question_mismatch | metric_direction | promise_gap | correlation_as_causal",
     "loc":{"section":5,"paragraph":2,"sentence":3},"quote":"This proves...","evidence_gap":"数据仅支持相关",
     "severity":"major","fix_direction":"改为'与…相关'并注明设计限制"}
  ],
  "promises": {"intro_promises":["X分析"],"delivered":["X分析"],"missing":["Y分析"]},
  "stats": {"by_type":{"overclaim":2,"promise_gap":1},"major":3,"minor":2},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：claim_evidence_map 覆盖实质论断；六类断裂逐类检查；每条 quote+gap+fix；承诺缺口用三清单对账。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 论证链跨多节 | 依赖关系图化，断点定位 |
| 意图不明（作者可能有理） | needs_review 不硬判 |
| 预算不足 | overclaim/promise_gap 优先 |

## 6. 自查清单

1. [ ] 论断-证据清单完整？
2. [ ] 六类逐类查过？
3. [ ] 每条判断指回原文（quote + locator 非空）？
4. [ ] 修改方向具体到句子？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] 三类主张（作者/引用/假设）区分？假设未当结论？
7. [ ] 严重度依据可解释？主结论已用 --primary 指定？
8. [ ] claim_audit.csv / consistency.csv 真实生成？严重度计数对账 PASS？
9. [ ] 承诺缺口、摘要-正文一致性、图表引用三项都比过？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**强度-证据匹配判定、严重度分级、集合比对一律脚本执行**（`scripts/` 已捆绑）；模型请求只用于从原文抽取主张与证据、判定证据设计类型。输出按 severity 排序，critical 优先落盘。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `claim_evidence_audit.py` | `python3 scripts/claim_evidence_audit.py claims.csv [--evidence evidence.csv] [--sections sections.json] [--primary C1,C2]` | `claim_audit.csv`、`consistency.csv`、`audit_summary.json`、`counts.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

输入列见脚本头部 docstring。存在 critical 时退出码 1，须在结果中显式登记而非隐去。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：输入文件与材料是事实依据；不编造记录/引用/软件状态/数据。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：每条结果/判定保留来源定位（文件/记录/原文短句）。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
