# multistep-analysis-provenance-chain-audit — 多步骤数据分析 Agent（波尔产品周赛第 5 期 · analysis 赛道 · agent-6aefb2fd）

版本：edition2026-12 v1（2026-12-03）。历史最高分基线 68.0（attempt 104474，2026-11-24，SKILL 5830B + README 1456B + 2 个通用脚本）→ 本期按**组织方修订段 Current concrete dataset cases** 改造为三器可复算流水线。

## 1. 用途与组织方修订段口径（权威，覆盖题面泛化描述）

对固定科研案例的多步分析链完成**署名核验 → 查询/统计复算 → 步骤链对账**，交付可被他人逐数字复算、可按 step_id 单步重跑的分析结果。

题面末尾内嵌修订段（原文）：

> ## Current concrete dataset cases
> Organizer-authorized case repair: repeated three-row placeholders superseded by complete attributed UCI Concrete(1030), Iris(150, explicit bezdek source variant), Wine(178) snapshots and actual SQLite databases. Original task/16rubric unchanged; original paper cases and old baselines are not relabelled as this new dataset version. No claim that Lin approved these new cases is made.

落点解读（逐条对应脚本判据）：

| 修订段条款 | 本 Skill 落实 | 核验器 |
|---|---|---|
| 三行占位符被完整署名快照取代 | manifest 须声明 placeholder_rows_superseded=true；署名三要素（source_name/org/acquired_from）缺一不可 | P1 + manifest 级 |
| UCI Concrete(1030)/Iris(150)/Wine(178) 行数 | expected_rows 从 manifest 显式声明（**不硬编码**），实际行数从真实文件/数据库重抽对账 | P3/P4 |
| Iris explicit bezdek source variant | requires_variant_label=true 时 source_variant 为空即阻断 | P6 |
| actual SQLite databases | sqlite3 只读真实连接；SELECT COUNT(*)+PRAGMA table_info 重抽；SQL 登记真实重放逐值比对；非只读语句拦截 | P4 / S4 |
| 旧论文案例与旧基线不改标新版本 | paper_case/legacy_baseline 标 current_dataset_version 或 relabelled_as_new 即阻断；legacy 须有原版本标签 | P7 |
| 不声称 Lin 批准 | approved_by=Lin 一律阻断；任何批准声明须附 approval_evidence | P8 |
| 原 task/16rubric 不变 | 四问骨架（立得住/连得上/改得动/查得清）保留，全部升级为机器验收 | R1–R8 |

## 2. 与历史基线的差异（失分点诊断 → 逐条改造）

基线有 2 个脚本但都是**通用工具而非本题判据**：`reconcile.py` 只对账用户自报的 counts.json（**自报 vs 自报，无源数据重抽**——total/parts 全来自同一份自报文件，对账形同虚设）；`csv_profile.py` 是通用画像（行列/空值/数值统计），**无字段映射、无主键对齐、无 SQLite 支持、无变体/版本标签/批准声明核验**。基线 SKILL 四问（立得住/连得上/改得动/查得清）全是文字承诺，无机器验收。

| # | 基线病灶 | 本期改造 |
|---|---|---|
| 1 | reconcile.py 自报 vs 自报（counts.json 自己对自己） | R2 报告每个数字回填到**真实落盘产物**复算（csv_rows/json_scalar/json_len/sha256），自报≠重抽即阻断 |
| 2 | csv_profile.py 无 SQLite 支持 | sqlite3 只读真实连接；COUNT(*)/PRAGMA 重抽行数/列数；SQL 登记真实重放逐值比对（S4） |
| 3 | 无署名/行数/变体核验（修订段新增硬口径） | P1–P8：署名三要素/expected_rows 声明/真实重抽/digest 锁定/bezdek 变体/版本标签/批准声明 |
| 4 | 旧基线可被改标为新数据集版本 | P7：legacy 改标 current_dataset_version 即阻断 |
| 5 | 无批准声明纪律 | P8：Lin 批准声明一律阻断；批准须有 evidence |
| 6 | 步骤依赖链「连得上」无核验 | S1 未知依赖/自依赖/拓扑序违规阻断；S8 跨步骤数字一致性对账 |
| 7 | 单步重跑「改得动」无确定性验证 | R3 真实重跑 digest_before/after 比对；不一致未登记即阻断；登记过期检出 |
| 8 | 中间产物「查得清」无清单核验 | R4 产物清单逐文件存在性+sha256；R5 run_log 每步 command+output_summary 全覆盖 |
| 9 | 失败查询可静默掩盖 | S3 status=failed 须 error+disposition；S5 过滤行数守恒 kept+dropped=源行数 |
| 10 | status 自报无机器判定 | R6 success 要求零 MISMATCH 零阻断零 gap；partial 须列明未完成项 |
| 11 | 非只读 SQL 无拦截 | S4 DELETE/UPDATE/INSERT/DROP 等一律拦截零执行（实测数据库行数前后一致） |
| 12 | 无确定性保证 | 集合遍历 sorted()；跨哈希种子 6 产物 SHA256 一致（实测） |

## 3. 触发语句示例

- 「对这批 UCI 快照和 SQLite 库做多步分析，每步结果要能复算，报告数字要和产物对得上」
- 「多步骤数据分析：导入→清洗→统计→报告，步骤依赖链闭合，单步可重跑」
- 「dataset provenance 核验 + SQL 查询重放对账 + 报告数字回填复算」

## 4. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id/数据集登记/步骤计划） | /input/case.json | contract 缺失→SKILL §5 兜底结构+uncertainty 登记 |
| task.md 与随附材料（CSV/SQLite/字典） | /input/ | 读实际文件，不从标签假设内容；SQLite 真实连接 |
| provenance.json（署名 manifest） | Agent 建（/app/work/） | 署名缺失项 gap 登记；行数/digest 照常重抽 |
| steps.json（步骤登记：sql/stats/自报结果） | Agent 逐步执行产出 | 空输入→退 1 如实报告 |
| plan.json / execution.json / report.json | Agent 编排产出 | 同上 |
| artifacts/（中间产物落盘） | 每步真实执行落盘 | 清单缺失→R4 阻断 |

## 5. 调用步骤

1. Step 0 读契约与输入；`ls /input/` 识别真实材料；SQLite 只读连接；源文件 digest；落盘最小 result.json（partial）。
2. 建署名 manifest（Iris 标 bezdek；legacy 保留原版本标签；不写 Lin 批准）→ 跑器 1，阻断修复后重跑。
3. 拆步骤计划 → 逐步真实执行（SQL 登记 sql+自报结果；统计登记 stats+自报值；失败登记 error+disposition）→ 产物落盘 artifacts/ → 写 steps.json → 跑器 2 复算。
4. 关键步骤真实重跑一次，登记 digest_before/after → 写 execution.json（steps/gaps/reruns/artifacts/run_log）。
5. 报告 metrics 每项登记 artifact+metric+value（数字全部脚本重算）；四问各给 evidence → 跑器 3 对账。
6. 汇总 result.json，status 按三器结果诚实定级；自查清单逐项过。

## 6. 捆绑脚本用法表（全部已本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 判据 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/dataset_provenance_audit.py | 9263 | P1–P8：署名三要素/类型格式受控/expected_rows 声明（不硬编码）/真实重抽行数列数/digest 锁定/bezdek 变体/legacy 不改标/Lin 批准阻断+占位符取代声明 | `--manifest provenance.json --datadir DIR --out OUTDIR` | provenance_reconciliation.csv + provenance_summary.json |
| scripts/sqlite_query_recompute_audit.py | 17199 | S1–S8：依赖链闭合+拓扑序/输入真实存在（上游产物解析）/失败显式登记/SQL 只读重放逐值比对（非只读拦截）/过滤行数守恒/变换行数登记/报告回填来源/跨步骤数字一致；csv_stat 七函数重抽 | `--steps steps.json --datadir DIR --artifacts DIR --out OUTDIR` | query_recompute_reconciliation.csv + query_recompute_summary.json |
| scripts/step_chain_reconcile_audit.py | 10889 | R1–R8：计划-执行双向覆盖/报告数字回填真实产物复算/单步重跑 digest 确定性/产物清单逐文件核验/run_log 全覆盖/status 诚实机器判定/四问 evidence/失败不确定性登记 | `--plan plan.json --exec execution.json --report report.json --artifacts DIR --out OUTDIR` | chain_reconciliation.csv + chain_reconcile_summary.json |

退出码分层（三器一致）：**0**=全部通过；**1**=有阻断或空输入；**2**=输入不可用（JSON 坏/NaN/文件缺失）；**3**=能力不可用（sqlite3 缺失）。blocking_issues>0 时 result.json 不得声称 success。

## 7. 判定枚举表

- 数据集类型：uci_snapshot / paper_case / legacy_baseline / other
- 格式：csv / sqlite（SQLite 必须真实只读连接查询）
- 步骤类型：sqlite_query / csv_stat / csv_filter / transform / report
- 统计函数：count / sum / mean / min / max / std_sample（n-1 样本标准差）/ group_count
- 报告回填指标：csv_rows / json_scalar:key（点路径）/ json_len:key / sha256
- 版本标签：legacy 材料保留原标签（如 period3_baseline_v6）；**禁止** current_dataset_version 改标
- 批准声明：**禁止** approved_by=Lin；其他批准须 approval_evidence
- 审计状态：pass / blocked；result.status：success / partial / failed

## 8. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：**合成小规模子集**（明示非 UCI 正式快照）——concrete_demo 10 行×3 列真实 SQLite 库（sample_id/cement_kg/strength_mpa）+ iris_demo 12 行×5 列 CSV（bezdek 变体口径：4 特征+类别，3 类各 4 行）+ legacy_paper_case（原版本标签 period3_baseline_v6）。6 步骤链：S1 SQLite 聚合查询（COUNT+AVG）→ S2 分组查询（CASE WHEN 高/低水泥组）→ S3 CSV 过滤（petal_length≥1.35，kept=11/dropped=1）→ S4 过滤后统计（mean=6.045454545/std_sample/count/group_count 真实重抽）→ S5 失败查询（nonexistent_table 真实报错+处置登记）→ S6 报告回填。S4 真实重跑两次 digest 一致（生成器内 assert）。

| 测试 | 结果 |
|---|---|
| 正例器 1 | datasets=3 matched=3 sqlite=1 blocking=0 |
| 正例器 2 | steps=6 checks=9 matched=7 sqlite=3 failed_reg=1 blocking=0 recovery=2（上游产物输入解析） |
| 正例器 3 | plan=6 exec=6 checks=7 matched=7 reruns=1 artifacts=2 blocking=0 |
| 坏例署名侧 | blocking=6 退 1：行数虚报 999≠10、Iris 变体未标、digest 篡改、legacy 改标、Lin 批准、批准无依据 |
| 坏例查询侧 | blocking=5 退 1：自报结果篡改 999≠10、未知依赖 S99、过滤守恒 99+1≠12、统计虚报 9.99≠6.045、失败无处置 |
| 坏例步骤链侧 | blocking=7 退 1：报告虚报 999≠11、重跑不一致未登记、重跑登记过期、幻影产物、run_log 缺 S6、四问空证据、status dishonest |
| 非只读 SQL | DELETE 拦截零执行（库行数 10=10 前后一致）；ghost_table 失败如实检出 |
| 空输入×3 | 退 1（EMPTY_INPUT 如实） |
| NaN JSON / 缺失文件 | 退 2（INPUT_UNUSABLE 分层） |
| 跨哈希种子 1 vs 999 | 6 产物 SHA256 完全一致 |

坏例埋点一律按 dataset_id/step_id 字典定位，不硬编码索引。

## 9. 实测驱动缺陷修复清单（1 处）

1. **S 器上游产物输入解析路径不足**：原只在 --out 目录解析上游产物，演示 artifacts/ 目录的 iris_filtered.csv/iris_stats.json 被误报 input_file_missing:S4/S6 → 新增 `--artifacts` 参数显式声明上游产物目录（重跑链输入解析），修复后 recovery=2 如实登记解析路径，正例 blocking=0。

经验沉淀（沿用前题并验证）：**判据有效时修数据/修口径，不放宽判据**；自报 vs 自报的对账形同虚设，必须从真实文件/数据库/落盘产物重抽；期望值从声明读取不硬编码（脚本对任何署名快照通用）；只读重放既验证结果又保护源数据。

## 10. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / datasets_audited（逐数据集 declared vs recount+digest+variant+version_label）/ provenance_reconciliation / steps_executed / query_recompute_reconciliation / chain_reconciliation / report_metrics_backfilled（逐项 reported vs recount vs verdict）/ four_questions（四问 evidence）/ audit_results（三器）/ failed_steps（error+disposition）/ gaps / uncertainty_notes / changes（重跑 digest 前后）。

## 11. 异常速查

| 情况 | 处置 |
|---|---|
| 署名缺失 | 行数/digest 照常重抽；署名项 gap 登记不虚构 |
| expected_rows 未声明 | 阻断；真实重抽作基准并声明口径 |
| SQLite 损坏/表不存在 | error+disposition 如实登记；降级可用表，不虚构输出 |
| sqlite3 缺失 | 退 3；降级 CSV 口径并声明 |
| 非只读 SQL | 拦截零执行 |
| Iris 变体未标 | 阻断；核对列结构后补标 bezdek |
| legacy 改标 | 阻断；恢复原版本标签 |
| Lin 批准声明 | 阻断；删除（修订段明确不声称） |
| 重跑产物变化 | diff_registered 显式登记；未登记阻断 |
| 空表/坏 JSON/缺失文件 | 退 1/退 2 分层如实 |
| 预算不足 | 署名审计+核心查询复算先行 partial |

## 12. 复用与生态

- 三器纯标准库（json/csv/sqlite3/hashlib/math/os），无第三方依赖，Python3 直接运行；可独立用于任何「署名 manifest+多步骤执行记录+报告回填」的分析链审计。
- 期望值外置：expected_rows/expected_cols/source_variant/version_label 全在 manifest 声明，换数据集不改脚本（不硬编码 1030/150/178）。
- 统计函数受控枚举（七函数）可按需扩展，扩展须同步演示与 README。
- 演示生成器 p5/data/demo_6aefb2fd/make_demo.py 可复现正反例（真实 sqlite3 建库/查询/重跑，明示合成数据）。
- 对账产物 CSV 可直接给下游人工复核；digest+重跑台账支持增量复跑与确定性验证。

## 13. 边界声明

复算口径一致性（自报 vs 重抽），不裁决统计方法选择正确性；SQLite 只读重放不做运维；演示数据为合成子集非 UCI 正式快照非正式案例答案；正式运行以 /input/ 实际文件为准（Concrete 1030/Iris 150 bezdek/Wine 178）；不声称 Lin 批准；legacy 版本标签独立保留；数值容差 1e-9 相对，浮点口径差异（ROUND 位数）须显式声明否则按不一致阻断。

## 14. 版本与维护

- edition2026-12 v1：三器流水线+6 对账产物+修订段硬口径（署名/行数重抽/bezdek 变体/真实 SQLite/legacy 不改标/不声称 Lin 批准）+四问机器验收。
- 维护：判据枚举（DATASET_KINDS/STEP_KINDS/STAT_FUNCS）扩展时须同步三器与 README；实测记录以可复算输出为准。
