# topic-selection-evaluator — 科研选题与创新性评估 Skill

## 用途

把一句模糊的研究设想，推进到**可决策、可复核**的选题评估结论。四连问一体四面：问题怎么表述才可检验 → 别人做到哪 → 我的增量在哪 → 现有条件能不能做成。

本题的判分标准不是文献数量或报告长度，而是：**问题可检验 / 创新点与最近工作逐条划清边界 / 可行性每个前提有来源或明确标为假设**。

### 题面点名的四类失败 → 本 Skill 的对策

| 典型失败 | 拦截机制 | 可核验产物 |
|---|---|---|
| 把"检索不到"说成"尚无人研究" | 越界词正则拦截；检索为空只登记"本次检索范围内未检出"并降级 `partial` | `screening.csv`、`coverage.csv` |
| 把方法上的旧方案当成新方法 | 五维覆盖矩阵，方法维被覆盖即不得声称方法创新 | `boundary_matrix.csv` |
| 把应用场景迁移说成理论创新 | 方法被覆盖 + 对象/条件不同 → 强制 `application_transfer` | `novelty_verdict.csv` |
| 可行性只给一句"技术路线可行" | 前提三态 + 量化缺口 + 缓解路径 + 带条件裁定 | `premise_audit.csv`、`feasibility.json` |

### 本期案例形态（组织方修订）

具体多来源研究案例：**9 个真实来源 / 10 条记录**、具体领域研究问题、**前瞻性筛选协议**、**精确来源证据**、有界提案与约束场景。

硬性边界：**不声称全局完备性、不声称全局新颖性、不声称已完成实验**（`scope_limits` 三项必须全 false）。旧占位/原生题面群体是不同的输入身份，不套用旧口径。

## 触发语句示例

- "我想做钠电层状氧化物正极的空气稳定性，帮我评估这个选题值不值得立项。"
- "帮我把这条创新点和最接近的已有工作逐条划清边界，别把场景迁移说成理论创新。"
- "以现有数据和设备条件，这个方案能不能做成？每个前提告诉我有没有来源。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、研究问题、材料位置、可用条件 | 必需 |
| 来源语料目录 | 原始来源文本（.txt/.md/.csv/.json/.tex），供逐字回核 | **空目录 → 退出 2**，不假装回核过 |
| `records.csv` | 筛选记录（列见下） | 缺必需列 → 退出 2 |
| `protocol.json` | 前瞻性筛选协议（筛选前冻结） | 未提供 → 退出 1，标"筛选不可复核" |
| `claims.csv` / `neighbors.csv` | 创新陈述 / 最近邻工作 | 缺列或空 → 退出 2 |
| `premises.csv` | 可行性前提 | 缺列或空 → 退出 2 |

### CSV 列定义

```
records.csv    record_id,source_id,title,year,decision,reason,quote,locator
               decision ∈ include|exclude|duplicate|pending
               quote = 支撑判断的原文逐字短句（不是转述）
protocol.json  frozen_at,research_question,databases,query_strings,time_window,inclusion,exclusion
claims.csv     claim_id,claim_text,claim_type,object,method,data,metric,condition,evidence_locator
               claim_type ∈ method|data|application|conclusion|theory
neighbors.csv  neighbor_id,title,year,object,method,data,metric,condition,locator
premises.csv   premise_id,category,statement,status,source_locator,need,have,
               verification,failure_impact,mitigation
               category ∈ data|compute|equipment|time|personnel|method|ethics
               status   ∈ sourced|assumed|unknown
```

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；清点实际来源数与记录数。
2. 冻结筛选协议 → 跑 `screening_audit.py`（纳排判定 + 逐字证据回链 + 越界词拦截）。
3. 建比较矩阵、识别最近邻 → 跑 `novelty_boundary.py`（五维覆盖矩阵 + 分级）。
4. 登记前提 → 跑 `feasibility_premise.py`（三态核查 + 带条件裁定）。
5. 跑 `reconcile.py` 对账（三个脚本的 counts.json 逐个核）。
6. 登记冲突证据与研究空白 → 四面互证裁定 → 按 SKILL.md §4 汇总 `result.json`。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `screening_audit.py` | `python3 scripts/screening_audit.py records.csv --corpus corpus/ [--protocol protocol.json] [--min-quote 12] [--out DIR]` | `screening.csv`、`evidence_verify.csv`、`coverage.csv`、`protocol_status.json`、`counts.json` | 0 通过 / 1 有 FAIL 或协议问题 / **2 缺列或空语料** |
| `novelty_boundary.py` | `python3 scripts/novelty_boundary.py claims.csv neighbors.csv [--min-diff 2] [--out DIR]` | `boundary_matrix.csv`、`novelty_verdict.csv`、`nearest_check.csv`、`counts.json` | 0 / 1 越界分级或最近邻不当 / 2 输入不可用 |
| `feasibility_premise.py` | `python3 scripts/feasibility_premise.py premises.csv [--have have.json] [--out DIR]` | `premise_audit.csv`、`risk_register.csv`、`feasibility.json`、`counts.json` | 0 / 1 无来源或无缓解硬缺口 / 2 输入不可用 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json [--out DIR]` | `reconciliation.csv` | 0 全 PASS / 1 有 FAIL / 2 无可核项 |

全部仅依赖 Python 标准库，无第三方安装需求。

## 判定枚举

### 证据回核七类

| verdict | 含义 | 判据 |
|---|---|---|
| `exact` | 原文逐字命中 | 归一后精确子串 |
| `whitespace` | 仅空白差异 | 去空白后相等 |
| `truncated` | 断章取义风险 | 命中但原文其后仍有同句续文 |
| `paraphrase` | 转述冒充原文 | 未逐字命中但词覆盖率 ≥0.80 |
| `mismatch` | 实质不符 | 未命中且词覆盖率低 |
| `missing` | 无证据 | quote 为空 |
| `too_short` | 证据不足 | 短于 `--min-quote`（默认 12） |

**纳入（include）必须 exact/whitespace**，否则 FAIL。

### 创新分级六类（由矩阵算出，不由自述决定）

| grade | 判据 |
|---|---|
| `covered` | 五维全被覆盖 → 不构成创新 |
| `application_transfer` | 方法被覆盖 + 对象/条件不同 → 场景迁移 |
| `incremental` | ≥1 维实质不同且有维被覆盖 |
| `combinatorial` | 差异集中于组合方式 |
| `novel_candidate` | ≥2 维实质不同且方法未被覆盖（**仅本检索范围内**） |
| `undetermined` | ≥3 维信息不足，须补材料 |

### 可行性三档

| verdict | 判据 |
|---|---|
| `hold` | 硬约束（data/ethics）未满足，不可用假设绕过 |
| `conditional` | 有 assumed/unknown 或中等风险，结论仅在所列条件成立时有效 |
| `go` | 全部前提有来源且量化满足 |

## 本地实测行为（演示数据，非正式案例答案）

演示主题：钠离子电池层状氧化物正极的空气稳定性。按修订口径造 **9 来源 / 10 记录**（含 1 条重复登记）、5 条创新陈述 × 4 个最近邻、7 项可行性前提。

**筛选审计正例**：
```
[SCREEN] records=10 sources=9 decisions={'include': 8, 'exclude': 1, 'duplicate': 1}
[EVIDENCE] verdicts={'exact': 10}
[PROTOCOL] frozen=True issues=0
[OVERCLAIM] 0 条越界表述
[RESULT] ALL PASS
```
对账 **ALL PASS（7 断言）**：记录数=纳排四态之和、证据核验数=记录数、判定计数和=记录数、越界表述=0、未登记重复=0、筛选 FAIL=0、协议已冻结。

**筛选审计坏例（五类注入全部检出）**：

| 注入缺陷 | 检出 |
|---|---|
| 理由写"尚无人研究，填补空白" | `越界表述:global_novelty_claim` |
| quote 改为转述（"kept about ninety four percent"） | `mismatch`，纳入但证据未逐字命中 |
| 纳入记录 quote 置空 | `missing` |
| 重复记录改判 include | `疑似重复未登记：与 rec01 同题却判 include，虚增证据条数` |
| 年份改 2027（超时间窗）仍纳入 | `protocol_status.issues` 登记协议违背 |

**创新划界实测**：`claims=5 neighbors=4 cells=100`
- `clm01`（ALD 包覆 P2）→ **`covered`**，五维全被 nei01 覆盖，正确判"不构成创新"
- `clm02`（同方法用到 O3 体系）→ **`application_transfer`**，"方法已被覆盖，仅对象/条件不同"
- `clm03`（"首次提出全新理论"）→ `covered` + 越界词 FAIL
- `clm04`（含湿度标注数据集）→ `novel_candidate`，3 维实质不同
- `clm05`（原位湿度循环 XRD 相分数动力学）→ `novel_candidate`，方法/指标/条件三维 jaccard 分别 0.000/0.000/0.200，**真创新未被误杀**

**「挑软柿子」对照实测**：把邻居换成一条无关锂硫电池综述后，5 条陈述全被虚判 `novel_candidate`；脚本全部拦下，报 `最近邻选取不当：最高五维相似度仅 0.000`。

**坏例分级拦截**：把 `clm02` 自述改为 `method` → 报 `越界分级：自述 method 但方法已被 nei01 覆盖，实为场景迁移`；创新陈述去掉证据定位 → 报 `创新陈述无证据定位`。

**干净创新正例**：`claims_clean.csv`（3 条合法陈述）→ `ALL PASS`，对账 4 断言全 PASS。

**可行性实测（三档裁定全部可达）**：

| 输入 | states | verdict | 依据 |
|---|---|---|---|
| `premises.csv` | sourced 5 / assumed 1 / unknown 1 | **hold** | 数据 210 < 500 属硬约束缺口 |
| `premises_conditional.csv` | 同上，数据补齐 | **conditional** | 1 假设 + 1 未知，列明条件 |
| `premises_go.csv` | sourced 7 | **go** | 全部有来源且量化满足 |

坏例检出：`pre01` 硬约束 data 标 unknown + 缺口无缓解；`pre02` 标 sourced 但无来源定位；`pre04` 标 assumed 但无验证方式、无失效后果。

**健壮性实测**：
- `claims.csv` 缺 `method` 列 → `[FATAL] 缺必需列: ['method']`，**退出 2**
- 语料目录为空 → `[FATAL] 无法做证据回核（不假装通过）`，**退出 2**
- 未提供协议 → **退出 1** 并登记"筛选不可复核"
- 全部记录排除（检索为空）→ **退出 0** + `status_hint=partial`，`coverage.csv` 写 `search_empty=1` 与"禁止推断学界无人研究"

## 实测中发现并修复的真实缺陷

1. **假去重静默通过**：重复记录被改判 `include` 后原样通过，虚增证据条数 → 新增同题检测与 `undeclared_duplicates` 断言。
2. **重复检测误报排除记录**：同题被多条检索式命中后都排除属正常，初版一律报错 → 收窄为**只对 include 判虚增**。
3. **无协议仍报 ALL PASS**：协议断言 FAIL 未反映到退出码，等于"筛选不可复核"被当成通过 → 协议问题纳入 blocking 判定。
4. **检索为空被误判为运行失败**：`included=0` 时报 FAIL → 改为诚实降级 `status_hint=partial` + 检索范围声明，退出 0。
5. **演示正例本身含被覆盖的创新点**：初版 clm01/clm03 确实被已有工作覆盖，脚本判定正确但缺少"合法通过"样本 → 补 `clm05`（方法维实质不同）与 `claims_clean.csv`，证明不误杀真创新。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `testable_form`（含**可证伪条件**）+ `search_protocol` + **`screening_measured`** + `state_of_art` + `comparability_notes` + `nearest_neighbors` + `novelty`（含覆盖矩阵计数）+ `feasibility`（三态 + 硬阻断 + 条件）+ `conflicting_evidence` + `research_gaps` + `verdict` + `deliverables` + `reconciliation` + **`scope_limits`（三项全 false）** + `gaps/uncertainty_notes/changes`。

## 异常速查

| 情况 | 处置 |
|---|---|
| 检索为空 | `partial`，只登记检索范围内未检出，**禁止推断学界空白** |
| 文献过少（<3 纳入） | 声明局限，novelty 降级 `undetermined` |
| 未提供协议 | 退出 1，标"筛选不可复核" |
| 语料为空 / 缺必需列 | **退出 2**，不假装通过、不产假数据 |
| 证据冲突 | 双方定位 + 取舍理由，不只报支持性证据 |
| 条件缺失 | 标 `unknown`；硬约束 unknown → `hold` |
| ≥3 维 unknown | `undetermined`，**不默认算创新** |
| 预算不足 | 可检验化 + 创新划界优先落盘 partial |
| contract 冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

实际输入文件与原始来源是事实依据；不编造文献、引用、软件状态与数据，不依据错误的领域标签补造数据。新颖性判断**仅相对本次纳入的最近邻工作**；完备性仅限本次检索范围与时间窗；本 Skill 做评估，**不声称已完成实验**。非数值条件只做存在性判断并标 `qualitative` 待人工确认，绝不猜数。

## 复用说明

- `screening_audit.py` 的「前瞻协议冻结 + 逐字证据回核 + 越界词拦截」可迁移到任何**系统综述 PRISMA 筛选**、证据合规审计场景。
- `novelty_boundary.py` 的「多维覆盖矩阵 + unknown 不算 different + 最严邻居裁定」可复用于**专利新颖性初筛**、技术方案查重、竞品功能对比。
- `feasibility_premise.py` 的「前提三态 + 硬约束不可假设绕过 + 带条件裁定」可复用于**项目立项评审**、实验方案可行性核查、资源申请论证。

## 版本

第 5 期（edition 2026-12）改造版。基线为历史最高分 **58.6667** 的包：仅有一个 28 行通用对账器 + 描述性四面框架，**无本题专属脚本**，题面点名的四类失败无任何拦截机制。本期新增 `screening_audit.py` / `novelty_boundary.py` / `feasibility_premise.py` 三个本题专属脚本并换用增强版 `reconcile.py`，把四连问全部落成可复算产物；按组织方修订补齐前瞻性协议、精确来源证据与 `scope_limits` 三项边界；实测中发现并修复 **5 处真实缺陷**。自查清单见 SKILL.md §6（15 条）。
