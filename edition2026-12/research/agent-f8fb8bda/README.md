# deep-research-dag-trace-synthesis-audit

深度研究 Agent（agent-f8fb8bda）第 5 期改造版 v1。
把基线的「拆解→规划→取材→综合」文字流程，升级为本期修订口径下的 **拆解DAG审计 → 工具留痕与证据回链审计 → 综合边界与空白审计** 三器可执行流水线。

## 用途与触发

- 把一段多步研究任务跑成可复核流水线：研究问题拆成可独立检索的子问题（带依赖 DAG）、检索规划省重、多步工具调用步步留痕、证据综合有依据有边界。
- 触发语句示例：「把这个研究问题拆成子问题并规划检索」「深度研究这批文献给出有边界的结论」「检查工具调用留痕和证据回链」「研究空白是基于检索缺口还是凭空判断」。
- 题面三判据：拆成可独立检索的子问题；每条结论回链到具体文献段落；整条路径他人可按记录复跑。
- 本课题不负责单篇逐句精读、元数据方法学审查、全文翻译、写作润色（属相邻课题）。

## 组织方修订口径（本题权威输入身份）

> Organizer-authorized repair: 9 actual sources/10 records, concrete domain research questions, prospective screening/search protocols, exact-source evidence and explicit bounded proposal/constraint scenarios. Original public 16 rubric unchanged. Neither global completeness/novelty nor completed experiments are claimed. Old placeholder/native populations are a different input identity.

- 9 真实来源/10 记录（s03 含会议+期刊扩展 2 条）；具体领域研究问题；前瞻筛选/检索协议；exact-source 证据；显式有界提案/约束场景。
- 不声称全局完备/新颖、不声称已完成实验；旧占位/旧原生群体是不同输入身份。
- 与 challenge-073af7d3（研究前沿趋势）共用修订段，但本题落点完全不同：073=语料年份/主题演化/空白协议，本题=拆解DAG/工具留痕/证据回链/综合边界。

## 与基线（65.0 分包）的差异

| 基线病灶 | 本版改造 |
|---|---|
| **零脚本**（SKILL.md 4438 字节 + README，无 scripts/），拆解/留痕/回链全靠模型手做 | 3 个本题专属审计器（D1-D7 / T1-T7 / S1-S5），共 19 类可复算判据 |
| 「子问题 DAG」无依赖校验/环检测/省重判据 | Kahn 拓扑排序（字典序稳定）；dependency_unknown/dag_cycle；无依赖子问题检索重合>0.7⇒redundant_search；aspect 六类覆盖；surface_rewrite 拦表层改写 |
| 「工具调用失败重试一次」无留痕判据 | 每步 inputs/outputs/status/return_digest；failed 必须 reason+resume_from；retried 必须 retry_of；output_unknown 拦幻影产出 |
| 「证据表与正文脱节」无回链核验 | quote 逐字+char 切片可复算+**record 必须被步骤 outputs 覆盖**（evidence_not_from_steps，结论可追溯到哪一步） |
| 「冲突并列不抹平」无判据 | picked_side=null 强制；conflict_note_empty 拦「尚存争议」了事；resolution 与差异分析匹配 |
| 「研究空白」无据核验 | basis 枚举+search_evidence 非空+gap_boilerplate 套话检测+bounded_proposal/constraints 有界提案 |
| 无越权声称拦截 | FORBIDDEN 正则（全局完备/新颖/已完成实验）+否定语境豁免；scope_overreach 拦结论越界 |

## 输出契约速览

result.json 含 case.json `output_contract` 全部字段（原样）+ case_id 原样 + plan/steps_log/evidence_table/conclusions/conflicts/gaps + status + deliverables + reconciliation（三器 blocking）+ failure_recovery/uncertainty_notes/changes。blocking 合计>0 ⇒ status=partial。

## 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 调用 | 产物 | 判据 |
|---|---|---|---|
| research_dag_audit.py | `--plan research_plan.json --out DIR` | dag_audit.csv / execution_order.csv / plan_summary.json / plan_recovery.json | D1-D7：拆解深度/aspect/表层改写/DAG无环/检索省重/停止条件/前瞻协议/并行组/禁则 |
| tool_trace_evidence_audit.py | `--trace trace_evidence.json [--plan plan.json] --out DIR` | trace_audit.csv / evidence_backlink.csv / conclusion_audit.csv / trace_summary.json | T1-T7：步骤留痕/产出真实/来源身份/证据回链/结论三层/冲突/子问题覆盖 |
| synthesis_boundary_audit.py | `--synthesis synthesis.json --out DIR` | synthesis_audit.csv / conflict_audit.csv / gap_audit.csv / synthesis_summary.json / synthesis_recovery.json | S1-S5：综合强度/冲突不抹平/空白有据/有界提案/越界/可比字段 |

退出码分层：0 全过 / 1 有阻断或空输入 / 2 输入不可用。

## 关键判据设计（创新落点）

1. **检索省重（redundant_search）**：无依赖关系的两个子问题 search_terms Jaccard>0.7 且 source_scope 相同⇒重复查同一批文献；有依赖关系允许复用（登记 recovery 不阻断）——直接对应题面「多个子问题重复查同一批文献」。
2. **证据可追溯到步骤（evidence_not_from_steps）**：证据 record 必须被某步骤 outputs 覆盖，事后说不清「结论从哪一步来」被硬拦。
3. **失败步骤不要求 return_digest**：failed 步骤无返回是诚实状态，不要求哈希（实测修出的误报）；成功检索/抓取必须留返回哈希。
4. **冲突不抹平三重判据**：picked_side=null + note 含差异分析词（条件/方法/样本）+ resolution 与 note 匹配；只写「尚存争议」⇒conflict_note_empty。
5. **空白有据 + 有界提案**：search_evidence 必须写明查过什么/零召回；bounded_proposal+constraints 非空；套话（有待进一步研究）且无具体缺口⇒gap_boilerplate。
6. **结论数字池（版本标识剥离）**：material_fact 数字综合全部证据 quote+record 全文；v1/v2 版本标识数字先剥离不当测量值（与 80dd5ddc 同法）。
7. **子问题覆盖（subq_uncovered）**：每个计划子问题至少一条结论（含 undetermined），实测修出 s2 漏覆盖。

## 本地实测记录（自造演示数据，非正式案例答案）

演示：锂金属负极枝晶抑制领域，9 来源/10 记录（s03 会议+期刊扩展）、5 子问题 DAG（s1/s2 并行 g1，s3/s4 依赖 s1+s2，s5 依赖 s3+s4）、6 步骤（st3 fetch 429 failed→st4 retried）、8 证据、6 结论（material_fact×3/inference×2/undetermined×1）、2 冲突（context_dependent/method_difference）、2 空白（search_gap/conflict_open，有界提案+约束）；random.seed(42)。

| 测试 | 结果 |
|---|---|
| 正例拆解 | subquestions=5 aspects=5 topo=5/5 blocking=0 recovery=0，退出 0 |
| 正例留痕回链 | sources=9 records=10 steps=6 evidence=8 conclusions=6 blocking=0，退出 0 |
| 正例综合边界 | synthesis=3 conflicts=2 gaps=2 blocking=0 recovery=0，退出 0 |
| 坏例拆解（表层改写/依赖未知/环/重复检索/无停止条件/协议事后/越权） | blocking=8，退出 1（surface_rewrite:jaccard=1.00、dependency_unknown:s99、dag_cycle:s3,s4,s5、redundant_search:overlap=1.00、not_frozen_before_run、forbidden_claim×2） |
| 坏例留痕（failed无恢复/幻影产出/quote篡改/证据非步骤产出/结论无链/inference无链/数字无据） | blocking=10，退出 1，全部埋点检出 |
| 坏例综合（strong单证据/冲突取一方/尚存争议了事/空白套话/无界提案/越界/越权） | blocking=11，退出 1，全部埋点检出 |
| 空输入×3 | 均退出 1 + empty_input summary |
| 坏 JSON | 退出 2 INPUT_UNUSABLE |
| 跨哈希种子（PYTHONHASHSEED=1 vs 999，每轮重生成演示） | 13 产物 SHA256 完全一致 |

正例合计 13 个对账产物（拆解 4 + 留痕 4 + 综合 5）。

## 实测暴露并修复的缺陷（2 处）

1. **失败步骤误报 return_digest_missing**：st3 fetch 429 failed 无返回是诚实状态，原判据对 retrieval/fetch 一律要求 return_digest 导致正例 FAIL；改为 st_status != 'failed' 才要求。修复后正例 blocking=0，坏例 failed_without_recovery 仍正确检出。
2. **子问题 s2 漏覆盖**：正例 conclusions 无 s2 结论，subq_uncovered:s2 正确检出（判据有效）；修演示数据补 c6（FEC 200 cycles vs LiNO3 failed，material_fact，e3+e4）。**修数据不放宽判据**。

## 复用与生态

- 三器输入输出均为约定 JSON/CSV，判据 docstring 齐全，可独立嵌入其他深度研究/综述流水线。
- 拆解模板（aspect 六类+DAG+stop_condition）、检索计划模板（protocol+search_log）、证据表结构（comparable_fields method/n/effect/condition）可被他人直接复用。
- 演示生成器 make_demo.py 可作题集模板（9 来源/10 记录、failed+retried 分支、冲突、有界空白齐全）。

## 边界声明

- 审计器核验拆解结构、留痕完整、回链真实、综合有界，不替代领域专家对结论科学真值的判断。
- 演示数据为自造（锂金属负极领域），非任何真实案例答案；正式案例以平台 /input/ 为准。
- 不声称全局完备/新颖、不声称已完成实验（组织方修订明确禁止）；检索为材料内确定性核验，非实时联网检索。
- 本课题不负责单篇逐句精读、元数据方法学审查、全文翻译、写作润色（属相邻课题，只使用其输入）。
- 旧占位/旧原生群体是不同输入身份，不得套用旧口径。

## 版本

p5 v1（2026-12）。基线：第 4 期 65.0 分包（零脚本）。修订段来源：题面 content 内嵌 Organizer-authorized 段（与 073af7d3/51977f9b 共用，b2_revisions.json rev 字段为空，以题面全文为准）。