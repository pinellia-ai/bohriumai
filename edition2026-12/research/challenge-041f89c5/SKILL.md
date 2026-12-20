---
name: topic-selection-evaluator
description: |
  科研选题与创新性评估 Skill。四连问一体四面：问题可检验表述 → 别人做到哪（比较矩阵）→
  增量在哪（与最近邻工作逐维划界）→ 现有条件能否做成（前提三态核查）。
  捆绑三个可运行审计脚本：前瞻性筛选协议与逐字证据回链、创新点覆盖矩阵与越界分级拦截、
  可行性前提 sourced/assumed/unknown 三态与带条件裁定。
  专治四类典型错误：把检索不到说成无人研究、旧方法当新方法、场景迁移当理论创新、
  可行性只给一句"技术路线可行"。所有结论可回到具体来源位置，不声称全局完备性或新颖性。
---

# Topic Selection Evaluator — 科研选题与创新性评估 Skill

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），
**当前工作目录通常不是包目录**，因此直接写 scripts/xxx.py 这样的相对路径会失败。

先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下都有同名入口，二者等价）：

```bash
python3 "$SKILL_DIR/scripts/<脚本名>.py" <参数...>
python3 "$SKILL_DIR/<脚本名>.py" <参数...>      # 等价
```

本文档后续示例中的 `$SKILL_DIR` 均指上面确定的包根。

## 1. 用途与适用范围

立项/投稿/申报前的四连问：① 问题怎么表述才可检验；② 别人做到哪；③ 我的增量在哪；④ 现有条件能不能做成。四面互证——任何一面含糊即指出并给补强建议。

**本题的判分标准不是"列了多少篇文献、写了多长的报告"**，而是三件事：
1. 研究问题是否被拆成**可检验**的表述；
2. 创新点是否与**最近的工作逐条划清了边界**；
3. 可行性结论的**每个前提**是否有来源或被明确标为假设。

### 1.1 本期案例形态（组织方修订，必读）

本期为**具体多来源研究案例**：`9 个真实来源 / 10 条记录`、具体领域研究问题、**前瞻性筛选/检索协议**、**精确来源证据**、**有界提案与约束场景**。原始公开评分口径不变。

硬性边界（修订段明确要求）：
- **不声称全局完备性**（不能说"该领域全部工作已覆盖"）；
- **不声称全局新颖性**（新颖性只相对本次纳入的最近邻工作）；
- **不声称已完成实验**（本 Skill 做评估，不做实验）。
- 旧占位/原生题面群体是**不同的输入身份**，不可套用旧答案口径。

### 1.2 四类典型失败与本 Skill 的对策

| 题面点名的失败 | 本 Skill 的拦截机制 | 产物 |
|---|---|---|
| 把"检索不到"说成"尚无人研究" | 越界词正则拦截 + 检索为空只登记"本次检索范围内未检出"并降级 partial | `screening.csv`、`coverage.csv` |
| 把方法上的旧方案当成新方法 | 五维覆盖矩阵，方法维被覆盖即不得声称方法创新 | `boundary_matrix.csv` |
| 把应用场景迁移说成理论创新 | 方法被覆盖 + 对象/条件不同 → 强制归类 `application_transfer` | `novelty_verdict.csv` |
| 可行性只给一句"技术路线可行" | 每个前提三态 + 量化缺口 + 缓解路径 + 带条件裁定 | `premise_audit.csv`、`feasibility.json` |

## 2. 输入识别（Step 0，必做，优先级最高）

1. 读 `/input/case.json`：**`output_contract` 全部字段**、`case_id`（原样）、研究问题、来源材料位置、可用条件（数据/设备/人员/时间）。
2. `ls /input/` 清点实际文件。**读真实文件，不从标签推断内容**。
3. 确认来源数与记录数（本期口径 9 来源 / 10 记录）；实际不符时**以实际文件为准**并在 `uncertainty_notes` 登记差异。
4. contract 与本文件冲突时**以 case.json 的 output_contract 为准**。

## 3. 工作流程

### Step 1 问题可检验化（四面之一）

选题表述 → 可检验命题：`{研究对象, 自变量, 因变量/指标, 比较基线, 判定标准, 可证伪条件}`。

- 不可检验表述（"探索 X 的应用"）→ 给改写建议 + 说明原表述哪里不可判定。
- **可证伪条件必填**：什么观测结果会推翻该命题。写不出可证伪条件 = 问题尚未定义清楚，登记为缺口。

### Step 2 前瞻性筛选协议 + 证据回链（真实执行）

```
python3 "$SKILL_DIR/scripts/screening_audit.py" records.csv --corpus corpus/ \
    --protocol protocol.json --out /app/output/
```

**协议必须在筛选前冻结**（`frozen_at`），含研究问题、数据库、检索式、时间窗、纳入/排除规则。脚本检查：
- 协议六要素是否齐全、是否冻结；
- 纳入记录的年份是否落在协议时间窗内（窗外纳入 = 协议违背）；
- **每条 quote 在原始语料中独立回核**（不复用中间产物），七类判定：

| verdict | 含义 | 判据 |
|---|---|---|
| `exact` | 原文逐字命中 | 归一后精确子串 |
| `whitespace` | 仅空白差异 | 去空白后相等 |
| `truncated` | 断章取义风险 | 命中但原文其后仍有同句续文 |
| `paraphrase` | 转述冒充原文 | 未逐字命中但词覆盖率 ≥0.80 |
| `mismatch` | 实质不符 | 未命中且词覆盖率低 |
| `missing` | 无证据 | quote 为空 |
| `too_short` | 证据不足 | 短于 `--min-quote`（默认 12 字符） |

- **纳入（include）必须 `exact`/`whitespace`**，否则 FAIL。
- 重复登记必须指向同题首条；**同题却判 include = 虚增证据条数**，检出为 `undeclared_duplicates`。
- 越界词（尚无人研究/填补空白/首次提出/国际领先…）逐条拦截。
- **检索为空不是失败**：`included=0` 时输出 `status_hint=partial`，只登记"本次检索范围与时间窗内未检出"，**禁止推断学界空白**。

产物：`screening.csv`、`evidence_verify.csv`、`coverage.csv`、`protocol_status.json`、`counts.json`。

### Step 3 已有工作比较矩阵 + 最近邻识别

按 `任务 / 方法 / 数据 / 评价方式 / 结论` 建比较矩阵，逐条给来源定位。
- **标出无法直接比较的原因**（指标不同、工况不同、数据规模不可比），不强行并列。
- **最近邻工作 = 五维最接近的工作**，不是随便挑的弱对照。脚本算五维相似度，最高相似度 <0.40 判「最近邻选取不当（疑似挑软柿子）」。

### Step 4 创新点逐维划界（真实执行，本题核心）

```
python3 "$SKILL_DIR/scripts/novelty_boundary.py" claims.csv neighbors.csv --out /app/output/
```

每条创新陈述 × 每个最近邻 × 五维（`object / method / data / metric / condition`）生成覆盖矩阵，每格 `covered / different / unknown` **并附判据**（归一相同 / jaccard 值 / 包含关系）。

**关键防呆**：
- **`unknown` 绝不默认算 `different`**。信息不足就是不足，≥3 维 unknown 直接判 `undetermined`，须补材料。
- **取覆盖最多的邻居作裁定基准**（最严格），不能用最弱的邻居抬高创新。
- 包含关系（`graphene` vs `graphene oxide`）判 `different` 但注明范围不同，不当作相同。

分级由矩阵算出，**不由自述决定**：

| computed_grade | 判据 |
|---|---|
| `covered` | 五维全被覆盖 → 不构成创新 |
| `application_transfer` | **方法被覆盖 + 对象/条件不同 → 场景迁移**，不得升格为 method/theory |
| `incremental` | ≥1 维实质不同且有维被覆盖 |
| `combinatorial` | 差异集中于组合方式而非单维突破 |
| `novel_candidate` | ≥`--min-diff`（默认2）维实质不同且方法未被覆盖；**仅本检索范围内候选，不声称全局新颖** |
| `undetermined` | ≥3 维信息不足 |

自述 `method`/`theory` 但方法已被覆盖 → 报「越界分级」FAIL；自述 `data` 创新但数据维被覆盖 → 同样 FAIL。

产物：`boundary_matrix.csv`、`novelty_verdict.csv`、`nearest_check.csv`、`counts.json`。

### Step 5 可行性前提三态核查（真实执行）

```
python3 "$SKILL_DIR/scripts/feasibility_premise.py" premises.csv --out /app/output/ [--have have.json]
```

七类前提（`data / compute / equipment / time / personnel / method / ethics`）逐条核查，**每个前提必须是三态之一**：

| status | 硬性要求 |
|---|---|
| `sourced` | **必须给可核来源定位**，无定位等于无来源 → FAIL |
| `assumed` | **必须给验证方式 + 失效后果**，缺一即 FAIL |
| `unknown` | 不得视为满足；属硬约束类别（data/ethics）时直接 FAIL |

- `need` vs `have` 做**真实量化比较**（取数值算缺口）；非数值只做存在性判断并标 `qualitative` 待人工确认，**绝不猜数**。
- 缺口必须给缓解路径，否则 FAIL。
- **硬约束（data/ethics）不可用"假设"绕过**。

裁定由状态算出：

| verdict | 判据 |
|---|---|
| `hold` | 存在硬约束未满足 |
| `conditional` | 有 assumed/unknown 或中等风险 → **结论仅在 risk_register 所列条件成立时有效** |
| `go` | 全部前提有来源且量化满足 |

产物：`premise_audit.csv`、`risk_register.csv`（按 critical/high/medium 排序）、`feasibility.json`、`counts.json`。

### Step 6 冲突证据与研究空白

- **登记结论相反的文献**并说明取舍理由，避免只报告支持性证据。冲突项进 `conflicting_evidence`，每条给双方定位。
- 研究空白分两类：`search_gap`（本次检索未检出，可能是检索式问题）与 `evidence_gap`（有文献但缺关键数据）。**只有前者不得推断学界空白**。

### Step 7 对账与综合裁定

```
python3 "$SKILL_DIR/scripts/reconcile.py" /app/output/counts.json --out /app/output/
```

三个脚本各自产出 `counts.json`（建议分别放 `screening/` `novelty/` `feasibility/` 子目录后逐个对账）。断言全 PASS 才允许 `status=success`。

四面互证裁定：问题清晰但增量弱 → 建议聚焦差异；增量强但硬约束缺 → `hold`；有假设未验证 → `conditional` 并列明条件。

## 4. 输出契约

`result.json` = **case.json `output_contract` 全部字段（原样保留字段名与嵌套结构）** + `case_id`（原样）+ 下列本题字段：

```json
{
  "case_id": "<原样>",
  "task": "topic_selection_evaluation",
  "status": "success | partial | failed",
  "testable_form": {"statement":"可检验命题","object":"...","variables":{"iv":"...","dv":"..."},
                    "baseline":"...","criteria":"...","falsifiable_condition":"..."},
  "search_protocol": {"frozen_at":"...","databases":[],"query_strings":[],
                      "time_window":{"from":"","to":""},"inclusion":[],"exclusion":[],
                      "frozen": true, "issues": []},
  "screening_measured": {"records_total":10,"sources_distinct":9,
                         "decisions":{"include":8,"exclude":1,"duplicate":1,"pending":0},
                         "evidence_verdicts":{"exact":10},
                         "undeclared_duplicates":0,"overclaim_records":0},
  "state_of_art": [{"paper":"...","task":"...","method":"...","data":"...","metric":"...",
                    "conclusion":"...","limitation":"...","locator":"..."}],
  "comparability_notes": [{"papers":["A","B"],"not_comparable_because":"指标口径不同"}],
  "nearest_neighbors": [{"neighbor_id":"...","similarity":0.8,"selection_check":"PASS"}],
  "novelty": {"claims":[{"claim_id":"...","claimed_type":"...","computed_grade":"...",
                         "covered_dims":5,"different_dims":0,"unknown_dims":0,
                         "strictest_neighbor":"...","basis":"...","evidence_locator":"..."}],
              "grade_counts":{"covered":2,"application_transfer":1},
              "boundary_fail":0,"banned_phrasing_removed":true},
  "feasibility": {"verdict":"go | conditional | hold","basis":"...",
                  "premises_total":7,"states":{"sourced":5,"assumed":1,"unknown":1},
                  "hard_blockers":[],"conditions":[],
                  "risks_by_severity":{"critical":1,"high":1}},
  "conflicting_evidence": [{"topic":"...","pro":"...","con":"...","locator_pro":"...",
                            "locator_con":"...","resolution":"..."}],
  "research_gaps": [{"type":"search_gap | evidence_gap","description":"...","scope":"本次检索范围内"}],
  "verdict": {"recommendation":"go | strengthen | pass","basis":"四面互证结论"},
  "deliverables": ["screening.csv","evidence_verify.csv","coverage.csv","boundary_matrix.csv",
                   "novelty_verdict.csv","nearest_check.csv","premise_audit.csv",
                   "risk_register.csv","feasibility.json","reconciliation.csv","run_log.md"],
  "reconciliation": {"all_pass": true, "checks": []},
  "scope_limits": {"global_completeness_claimed": false, "global_novelty_claimed": false,
                   "experiments_claimed": false},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：`testable_form` 含可证伪条件；`nearest_neighbors` 通过选取检查；`novelty` 分级由矩阵算出且无禁用词；`feasibility` 每个前提三态明确、缺口有缓解；`scope_limits` 三项**必须全 false**。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 检索为空（included=0） | `status=partial`，只登记"本次检索范围内未检出"，**禁止推断学界无人研究** |
| 文献过少（<3 条纳入） | 现状盘点声明局限，novelty 结论降级为 `undetermined` |
| 未提供筛选协议 | 脚本退出 1，`protocol_status.issues` 登记；结论标"筛选不可复核" |
| 语料目录为空 | **退出码 2**，不假装回核过 |
| records/claims/premises 缺必需列 | **退出码 2**，不静默产出假数据 |
| 证据互相冲突 | 双方登记 + 取舍理由，不只报支持性证据 |
| 条件信息缺失 | 该前提标 `unknown`；硬约束类别 unknown → `hold` |
| 三态信息不足（≥3维 unknown） | 判 `undetermined`，须补材料，**不默认算创新** |
| 接口异常/权限不足 | 登记失败来源与影响范围，`status=partial` |
| 预算不足 | 可检验化 + 创新划界优先落盘，可行性其次，裁定最后 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 6. 自查清单

1. [ ] Step 0 已读 `output_contract`，result.json 逐字段落实、`case_id` 原样？
2. [ ] 命题含**可证伪条件**，不是"探索 X 的应用"？
3. [ ] 筛选协议**筛选前冻结**、六要素齐全、纳入记录年份在时间窗内？
4. [ ] 每条纳入证据**逐字命中原文**（exact/whitespace），无转述冒充？
5. [ ] 无未登记重复（同题判 include）虚增证据条数？
6. [ ] 无越界词（首次/领先/填补空白/尚无人研究）？
7. [ ] 最近邻是**五维最接近**的工作，通过选取检查（不是挑软柿子）？
8. [ ] 每条创新有**五维覆盖矩阵**，`unknown` 未被当成 `different`？
9. [ ] 场景迁移未被升格为 method/theory 创新？
10. [ ] 每个可行性前提三态明确：sourced 有定位 / assumed 有验证+后果 / unknown 不当满足？
11. [ ] 每个缺口有缓解路径；硬约束未满足时裁定为 `hold`？
12. [ ] 冲突证据已登记双方定位与取舍？
13. [ ] `scope_limits` 三项全 false（不声称全局完备/全局新颖/已完成实验）？
14. [ ] 三个脚本**真实运行**、`run_log.md` 记录命令与输出摘要、对账全 PASS？
15. [ ] 检索为空时诚实降级 partial，未推断学界空白？

## 7. 效率约束

预算 **64 请求 / 900 秒 / 单响应 16384 token**。
- 优先级：Step 0 契约 → Step 1 可检验化 → Step 2 筛选回链 → Step 4 创新划界 → Step 5 可行性 → Step 7 裁定。
- **尽早落盘**：先写最小可用 `result.json`（含 case_id、status=partial、已完成部分），再增量补强。
- 三个脚本为纯标准库实现，单次运行秒级，不占用模型请求预算。
- 语料回核为字符串匹配，10 记录 × 9 来源规模下开销可忽略。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 退出码 |
|---|---|---|
| `scripts/screening_audit.py` | `python3 "$SKILL_DIR/scripts/screening_audit.py" records.csv --corpus corpus/ [--protocol protocol.json] [--min-quote 12] [--out DIR]` | 0 通过 / 1 有 FAIL 或协议问题 / 2 缺列或空语料 |
| `scripts/novelty_boundary.py` | `python3 "$SKILL_DIR/scripts/novelty_boundary.py" claims.csv neighbors.csv [--min-diff 2] [--out DIR]` | 0 通过 / 1 越界分级或最近邻不当 / 2 输入不可用 |
| `scripts/feasibility_premise.py` | `python3 "$SKILL_DIR/scripts/feasibility_premise.py" premises.csv [--have have.json] [--out DIR]` | 0 通过 / 1 无来源或无缓解硬缺口 / 2 输入不可用 |
| `scripts/reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json [--out DIR]` | 0 全 PASS / 1 有 FAIL / 2 无可核项 |

全部脚本仅依赖 Python 标准库，无第三方安装需求。输入 CSV 列定义见 README.md。

本地实测（scripts/make_demo.py 一键复现，低资源语言蒸馏压缩 RAG 演示选题，
9 来源/10 记录/2 最近邻/6 前提/2 主张）：正例 screening ALL PASS（exact=10，
reconcile 7 checks 全 PASS）+ feasibility **conditional**（3 assumed，风险登记 2 high）
+ novelty ALL PASS（application_transfer + novel_candidate）；坏例三发全检出
（screening 5 FAIL+协议 1 issue / feasibility hold+4 FAIL / novelty 4 FAIL），
空/坏输入退 2，reconcile 可核项全 PASS；跨哈希种子 PYTHONHASHSEED=1 vs 999
全部产物 SHA256 一致。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract`。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 `uncertainty_notes` 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：输入文件与材料是事实依据；不编造记录/引用/软件状态/数据；**不依据错误的领域标签补造数据**。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json` 与各 CSV。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（`status=partial`）并说明局限。
6. **可追溯**：每条结果/判定保留来源定位（文件/记录/原文短句）。
7. **真实执行**：任何统计/计数由脚本产出，`run_log.md` 逐条记录命令与输出摘要，**不虚构行数与计数**。
8. **不声称全局**：完备性、新颖性、已完成实验三项一律不声称（本期修订段硬要求）。
9. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
