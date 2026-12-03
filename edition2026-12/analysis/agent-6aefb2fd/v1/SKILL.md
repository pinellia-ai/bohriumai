---
name: multistep-analysis-provenance-chain-audit
description: |
  多步骤数据分析 Agent Skill（组织方修订口径：完整署名 UCI Concrete/Iris(bezdek
  source variant)/Wine 快照 + 真实 SQLite 数据库；旧论文案例与旧基线不得改标为
  新数据集版本；不声称 Lin 批准）。三器流水线：数据集署名/行数/变体/版本标签
  审计（expected_rows 从 manifest 声明读取不硬编码，实际行数从真实文件/数据库
  重抽）、真实 SQLite 查询重放与步骤依赖链复算（只读重放自报结果逐值比对，
  CSV 统计量从源文件重抽，失败查询显式登记）、步骤链/单步重跑/报告回填对账
  （报告每个数字回填到真实落盘产物复算，重跑 digest 前后比对验证确定性）。
  立得住/连得上/改得动/查得清四问全部机器验收，异常不静默掩盖。
---

# Multistep Analysis Provenance Chain Audit — 多步骤数据分析 Agent Skill

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §5 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订段（本题权威口径，覆盖题面泛化描述）**——题面末尾 `## Current concrete dataset cases`：
   - 三行占位符已被**完整署名快照**取代：UCI Concrete(1030 行)、Iris(150 行，**explicit bezdek source variant**)、Wine(178 行)，以及**真实 SQLite 数据库**（actual SQLite databases）；
   - **行数/列数一律从真实文件与数据库重抽对账**，不得沿用占位符行数，不得自报行数冒充；
   - **Iris 必须显式标注 bezdek source variant**——变体口径（4 特征+类别，150 行）与 fisher 变体不同，未标注即阻断；
   - **旧论文案例与旧基线不得改标为新数据集版本**（original paper cases and old baselines are not relabelled as this new dataset version）——legacy 材料保留原版本标签；
   - **不声称 Lin 批准这些新案例**（No claim that Lin approved these new cases is made）——任何 approved_by=Lin 的声明一律阻断；其他批准声明须有可核验依据；
   - 原 task/16 rubric 不变（Original task/16rubric unchanged）。
4. **事实依据**：实际输入文件与原论文是事实依据；**读真实文件而不是从标签假设内容**；不依据错误的领域标签补造数据；不编造查询结果、软件状态、批准记录。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（对账 CSV/JSON + result.json）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。三器脚本化批处理（SQLite 重放/CSV 重抽/digest 全部脚本执行），模型只做步骤编排与异常裁决，不逐行手算。
8. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

对固定科研案例的多步分析链（导入→字段核对→清洗→统计→报告）完成**署名核验 → 查询/统计复算 → 步骤链对账**三段流水线，交付可被他人逐数字复算、可按 step_id 单步重跑的分析结果。

**适用**：带署名 manifest 的数据集快照（CSV/SQLite）、多步骤分析计划与执行记录、需要数字回填对账的分析报告。题面五方向（字段对齐/清洗异常/统计假设/图表选型/报告回填）中，本 Skill 聚焦**可核验性骨架**：任何方向的分析步骤都接入同一套「自报 vs 重抽」对账纪律。
**不适用**：统计建模方法本身的正确性裁决（本 Skill 复算口径一致性，不裁决方法选择）、图表美化、数据库运维与权限治理、论文写作。

铁律（基线四问，全部机器验收）：**立得住=每步验收对账（R2 报告数字回填复算）；连得上=步骤依赖链闭合（S1 依赖+拓扑序+S8 跨步数字一致）；改得动=按 step_id 单步重跑（R3 重跑 digest 前后一致）；查得清=中间产物全留痕（R4 产物清单 digest+R5 run_log 全覆盖）**。

## 2. 输入识别（Step 0 续）

1. `ls /input/`：case.json、task.md 与本题材料（CSV 快照/SQLite 数据库/数据字典/任务说明）。
2. 读 case.json：output_contract、case_id、数据集登记（署名/行数/变体/版本标签）、步骤计划。
3. **SQLite 数据库必须真实连接查询**（`sqlite3` 只读模式 `file:...?mode=ro`），不得把 .sqlite 文件当 CSV 假设内容；表名/列名从 `PRAGMA table_info` 与真实查询获取。
4. 署名 manifest 缺失 → 按 §6 异常表处置：能从文件重抽的行数/列数/digest 照常对账，署名缺失项显式登记 gap，不虚构来源。
5. 原始数据只读；计算每个源文件 SHA256 digest 锁定快照版本。

## 3. 三器流水线（全部捆绑脚本真实执行，纯 Python3 标准库）

### Step 1 数据集署名审计 — `scripts/dataset_provenance_audit.py`（P1–P8）

```bash
python3 scripts/dataset_provenance_audit.py --manifest /app/work/provenance.json \
  --datadir /input/ --out /app/output/
```

- **P1 署名完整性**：source_name/source_org/acquired_from 缺一不可——修订段要求 complete attributed snapshots，无署名即阻断。
- **P2 类型与格式受控**：dataset_kind ∈ uci_snapshot/paper_case/legacy_baseline/other；format ∈ csv/sqlite。
- **P3 期望行数显式声明**：expected_rows 必须来自 manifest 声明（**脚本不硬编码 1030/150/178**，对任何署名快照通用）；未声明即阻断。
- **P4 真实重抽对账**：CSV 逐行计数（utf-8-sig 容错 BOM）；SQLite `SELECT COUNT(*)` + `PRAGMA table_info` 重抽行数/列数；declared≠recount 即阻断。
- **P5 digest 锁定**：登记 sha256 ≠ 实际文件哈希即阻断（快照版本被换/被改全检出）。
- **P6 变体显式标注**：requires_variant_label=true 的数据集（Iris bezdek）source_variant 为空即阻断。
- **P7 版本标签纪律**：paper_case/legacy_baseline 不得标 current_dataset_version 或 relabelled_as_new；legacy 材料必须有原版本标签。
- **P8 批准声明纪律**：approved_by=Lin 一律阻断（修订段明确不声称 Lin 批准）；任何批准声明须附 approval_evidence。
- manifest 级：placeholder_rows_superseded 必须显式声明 true（占位符已被完整快照取代）；声称 SQLite 但无一可查询即阻断。
- 产物：`provenance_reconciliation.csv`（逐数据集 declared vs recount）+ `provenance_summary.json`。

### Step 2 查询重放与步骤复算 — `scripts/sqlite_query_recompute_audit.py`（S1–S8）

```bash
python3 scripts/sqlite_query_recompute_audit.py --steps /app/work/steps.json \
  --datadir /input/ --artifacts /app/work/artifacts/ --out /app/output/
```

- **S1 依赖链闭合**：depends_on 必须指向已登记步骤（未知依赖/自依赖阻断）；order 拓扑序检查（依赖必须先执行）。
- **S2 输入真实存在**：input.path 必须指向真实文件；上游产物型输入可在 artifacts/out 目录解析（重跑链），否则阻断。
- **S3 失败查询显式登记**：status=failed 必须有 error+disposition（处置/降级路径），静默失败阻断；失败步骤不计入复算但保留 REGISTERED 行。
- **S4 SQL 只读重放逐值比对**：登记的 sql 真实重放到只读数据库；**非只读语句（DELETE/UPDATE/INSERT/DROP 等）一律拦截**；自报 columns/rows 与重放结果逐值比对（数值相对容差 1e-9），行数/列名/单元格不符即阻断。
- **S5 过滤行数守恒**：csv_filter 步骤 kept+dropped=源行数（脚本重抽），filter_rule 非空；守恒破坏即阻断。
- **S6 变换行数登记**：transform 步骤 rows_in/rows_out+rule 必填；行数增加须 row_gain_explained。
- **S7 报告回填来源**：report 步骤 backfill 每项 from_step 必须指向已登记步骤。
- **S8 跨步骤数字一致性**：upstream_checks 声明的 value 与上游步骤实际产物（reported_result.scalar / rows_out）对账，不符即阻断。
- csv_stat 统计量全部从源 CSV 重抽复算：count/sum/mean/min/max/std_sample（样本标准差 n-1）/group_count；统计函数/列名/分组列不存在即阻断；自报≠重算即阻断。
- 产物：`query_recompute_reconciliation.csv`（逐步骤/逐统计量 reported vs replay/recount）+ `query_recompute_summary.json`。

### Step 3 步骤链与报告对账 — `scripts/step_chain_reconcile_audit.py`（R1–R8）

```bash
python3 scripts/step_chain_reconcile_audit.py --plan /app/work/plan.json \
  --exec /app/work/execution.json --report /app/work/report.json \
  --artifacts /app/work/artifacts/ --out /app/output/
```

- **R1 计划-执行双向覆盖**：计划步骤须有执行记录或显式 gap；执行步骤须在计划内（计划外步骤阻断）。
- **R2 报告数字回填复算**：报告 metrics 每项从**真实落盘产物文件**重抽——csv_rows（CSV 行数）/json_scalar:key（JSON 标量，支持点路径）/json_len:key（JSON 容器长度）/sha256；自报≠重算即阻断。**基线 reconcile.py 只对账自报 counts.json（自报 vs 自报），本器全部从真实产物重抽，这是本题核心改造。**
- **R3 单步重跑确定性**：reruns 记录 digest_before/digest_after；前后不一致且未登记 diff_registered 即阻断（改得动=重跑结果可预期）；digest_after ≠ 当前产物哈希即阻断（登记过期）。
- **R4 产物清单逐文件核验**：artifacts 清单每项存在性+sha256 对账；缺失/哈希不符即阻断（查得清）。
- **R5 run_log 全覆盖**：每个执行步骤须有日志条目（command+output_summary 非空）；缺步/空日志阻断。
- **R6 status 诚实性机器判定**：success 要求零 MISMATCH 零阻断零 gap；partial 必须列明未完成项；有 gap 不得宣称 success。
- **R7 四问验收登记**：verifiable/chain_closed/rerunnable/traceable 每问须有 evidence 指针，空证据阻断。
- **R8 不确定性登记**：有 failed 步骤而报告 uncertainty_notes 为空即阻断。
- 产物：`chain_reconciliation.csv`（逐项 reported vs recount vs verdict）+ `chain_reconcile_summary.json`。

**三器退出码分层**：0=全部通过；1=有阻断或空输入；2=输入不可用（JSON 坏/NaN/文件缺失）；3=能力不可用（sqlite3 模块缺失）。blocking_issues>0 时 result.json 不得声称分析完成，status=partial 并列出阻断项。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），落盘最小 result.json（partial）。
2. `ls /input/` 识别真实材料；SQLite 库真实连接（只读），CSV 真实读取；计算源文件 digest。
3. 建署名 manifest（provenance.json）：逐数据集登记 source_name/source_org/acquired_from/expected_rows/expected_cols/sha256/version_label/source_variant；Iris 标 bezdek；legacy 材料保留原版本标签；不写任何 Lin 批准声明 → 跑 Step 1 审计，阻断项修复后重跑。
4. 拆步骤计划（plan.json：step_id/目标/输入/输出/验收标准/依赖）→ 逐步真实执行：SQLite 查询登记 sql+自报结果；CSV 统计登记 stats+自报值；过滤登记 kept/dropped/rule；每步产物落盘 /app/work/artifacts/；失败步骤登记 error+disposition → 写 steps.json → 跑 Step 2 复算审计。
5. 单步重跑验证：选关键步骤（如统计步）真实重跑一次，登记 digest_before/after → 写 execution.json（steps/gaps/reruns/artifacts 清单/run_log）。
6. 生成报告 report.json：metrics 每项登记 artifact+metric+value（数字全部来自脚本重算，不手数）；four_questions 四问各给 evidence 指针；uncertainty_notes 登记失败步骤与口径边界 → 跑 Step 3 对账。
7. 汇总 result.json（§5），status 按三器结果诚实定级；自查清单（§7）逐项过，落盘 /app/output/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "multistep_data_analysis",
  "status": "success | partial | failed",
  "datasets_audited": [{"dataset_id": "...", "format": "sqlite|csv", "declared_rows": 1030, "recount_rows": 1030, "sha256": "...", "source_variant": "bezdek(仅Iris)", "version_label": "..."}],
  "provenance_reconciliation": "provenance_reconciliation.csv",
  "steps_executed": [{"step_id": "S1", "kind": "sqlite_query", "status": "ok", "recompute": "match"}],
  "query_recompute_reconciliation": "query_recompute_reconciliation.csv",
  "chain_reconciliation": "chain_reconciliation.csv",
  "report_metrics_backfilled": [{"name": "...", "artifact": "...", "metric": "csv_rows|json_scalar:key", "value": 0, "recount": 0, "verdict": "match"}],
  "four_questions": {"verifiable": {"evidence": "..."}, "chain_closed": {"evidence": "..."}, "rerunnable": {"evidence": "..."}, "traceable": {"evidence": "..."}},
  "audit_results": {"dataset_provenance": "pass", "query_recompute": "pass", "chain_reconcile": "pass"},
  "failed_steps": [{"step_id": "...", "error": "...", "disposition": "..."}],
  "gaps": [], "uncertainty_notes": [],
  "changes": [{"step_id": "...", "artifact": "...", "before_digest": "...", "after_digest": "...", "diff_registered": false}]
}
```

硬性要求：三器对账全部 pass 才可 status=success；行数/统计量/报告数字全部脚本重抽；失败查询显式登记不掩盖；不声称 Lin 批准；legacy 材料不改标新版本；Iris 变体显式标注。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 署名 manifest 缺失 | 行数/digest 照常重抽对账；署名缺失项 gap 登记，不虚构来源 | 1 / partial |
| expected_rows 未声明 | 阻断登记；从真实文件重抽行数作为对账基准并声明口径 | 1 |
| SQLite 文件损坏/表不存在 | 真实连接报错如实登记 error+disposition；降级为可用表查询，不虚构输出 | 1 若未登记 |
| sqlite3 模块缺失 | CAPABILITY_UNAVAILABLE 分层报告；降级为 CSV 口径并声明 | 3 |
| 非只读 SQL（DELETE/UPDATE 等） | 一律拦截不执行；登记 sql_not_readonly | 1 |
| Iris 变体未标注 | 阻断；从源文件列结构核对（bezdek=4特征+类别）后补标 | 1 |
| legacy 材料被改标新版本 | 阻断；恢复原版本标签，新旧版本分开登记 | 1 |
| 声称 Lin 批准 | 阻断；删除该声明（修订段明确不声称） | 1 |
| 空表/无步骤登记 | EMPTY_INPUT 如实报告，不造行不造步骤 | 1 |
| JSON 损坏/NaN/文件缺失 | INPUT_UNUSABLE 分层报告 | 2 |
| 重跑产物变化 | diff_registered 显式登记差异原因；未登记即阻断 | 1 |
| 预算不足 | 署名审计+核心查询复算先行，partial 落盘并列明未完成步骤 | partial |
| 无法解释的结果 | uncertainty_notes 如实，不掩盖 | — |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] 每个数据集署名完整（source_name/org/acquired_from）？expected_rows 显式声明？
3. [ ] 行数/列数=真实文件/数据库重抽（declared vs recount 全 match）？digest 锁定？
4. [ ] Iris 标 bezdek source variant？legacy 材料保留原版本标签未改标？
5. [ ] 无 Lin 批准声明？任何批准声明有 approval_evidence？
6. [ ] SQLite 真实只读连接查询（非 CSV 假设）？非只读 SQL 零执行？
7. [ ] 每条查询自报结果=重放结果逐值比对？统计量=源 CSV 重抽复算？
8. [ ] 依赖链闭合（未知依赖/自依赖/拓扑序违规零）？跨步骤数字一致？
9. [ ] 过滤行数守恒（kept+dropped=源行数）？filter_rule 非空？
10. [ ] 失败查询有 error+disposition？不静默掩盖？
11. [ ] 报告每个数字回填到真实产物复算（chain_reconciliation 全 match）？
12. [ ] 单步重跑 digest 前后一致（或差异显式登记）？产物清单+run_log 全覆盖？
13. [ ] 四问各有 evidence 指针？status 诚实（partial 不冒充 success）？
14. [ ] 产物全部落 /app/output/？跨重复运行字节一致（确定性）？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：三器批处理执行（演示集 3 数据集+6 步骤三器合计 <2 秒），模型只编排步骤与裁决异常，不逐行手算。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示数据 p5/data/demo_6aefb2fd/，合成小规模子集，明示非 UCI 正式 1030/150/178 行快照、非正式案例答案）**：
- 正例三器全 PASS：署名审计 `datasets=3 matched=3 sqlite=1 blocking=0`（concrete_demo 10 行 SQLite 真实库+iris_demo 12 行 CSV bezdek 变体标注+legacy_paper_case 原版本标签）；查询复算 `steps=6 checks=9 matched=7 sqlite=3 failed_reg=1 blocking=0 recovery=2`（S1/S2 SQL 真实重放逐值一致，S4 统计量 mean=6.045454545/std_sample 从过滤后 CSV 重抽一致，S5 失败查询真实报错登记处置，recovery=上游产物输入解析）；步骤链对账 `plan=6 exec=6 checks=7 matched=7 reruns=1 artifacts=2 blocking=0`（S4 真实重跑两次 digest 一致，报告 4 数字全部回填复算 match）。合计 **6 个对账产物**。
- 坏例全检出退 1：署名侧 blocking=6（行数虚报 999≠10、Iris 变体未标、digest 篡改、legacy 改标 current_dataset_version、声称 Lin 批准、批准无依据）；查询侧 blocking=5（自报查询结果篡改 999≠10、未知依赖 S99、过滤守恒 99+1≠12、统计量虚报 9.99≠6.045、失败无处置）；步骤链侧 blocking=7（报告数字虚报 999≠11、重跑 digest 不一致未登记、重跑登记过期、幻影产物 ghost_artifact.csv、run_log 缺 S6、四问 rerunnable 空证据、status dishonest）。
- 非只读 SQL 拦截：DELETE 语句被拦截零执行（数据库行数前后一致 10=10），ghost_table 查询失败如实检出。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：6 产物 SHA256 完全一致。
- 实测驱动修复 1 处：S 器上游产物输入原只在 out 目录解析，演示 artifacts 目录的 iris_filtered.csv/iris_stats.json 被误报 input_file_missing → 新增 --artifacts 参数显式声明上游产物目录（重跑链输入解析），修复后 recovery=2 如实登记解析路径。

## 9. 边界声明

- 本 Skill 复算**口径一致性**（自报 vs 重抽），不裁决统计方法选择本身的正确性；方法选择依据须在步骤登记中写明，供人工复核。
- expected_rows 从 manifest 声明读取，脚本不硬编码任何数据集行数——对 UCI 三数据集之外的任何署名快照同样适用。
- SQLite 只读重放（mode=ro），不执行任何写操作；数据库运维/权限治理不在范围。
- 演示数据为合成小规模子集（concrete_demo 10 行/iris_demo 12 行），**非 UCI 正式快照、非正式案例答案**；正式运行以 /input/ 实际文件为准（Concrete 1030/Iris 150 bezdek/Wine 178）。
- 不声称 Lin 批准新案例；legacy 材料版本标签独立保留。
- 数值比对容差 1e-9 相对；浮点口径差异（如 ROUND 位数）须在步骤登记中声明，否则按不一致阻断。
