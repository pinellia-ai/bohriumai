---
name: deep-research-dag-trace-synthesis-audit
description: |
  深度研究 Agent：拆解DAG-工具留痕-证据回链-综合边界四类可执行审计 Skill。
  子问题按 aspect 六类拆解+依赖 DAG 拓扑排序+检索省重；每步工具调用留参数/返回哈希/
  失败恢复；证据 quote 逐字+定位可复算+可追溯到步骤产出；结论三层（材料事实/推断/无法确定）
  数字有据+推断链；冲突双方并列不抹平；研究空白基于检索缺口+有界提案。
  不声称全局完备/新颖/已完成实验。全部判定脚本真实产出 CSV/JSON 对账产物。
---

# 深度研究 Agent — 拆解DAG与证据回链审计版 Skill（p5 v1）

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

## 0. 运行契约（最高优先）

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`——result.json 的字段名与嵌套结构**逐字段原样落实**，一个不缺；`case_id` 从 case.json 原样读取，禁止自造。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与全部对账产物）。
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实内容，**不依据错误的领域标签补造数据**。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**。
5. 不虚构文献、记录、工具返回、实验状态；**不声称全局完备/新颖、不声称已完成实验**；材料不足标 undetermined。

## 1. 输入识别与组织方修订口径

`ls /input/` → case.json、task.md 与研究材料。**本题组织方修订段（题面内嵌，权威口径）**：
> Organizer-authorized repair: 9 actual sources/10 records, concrete domain research questions, prospective screening/search protocols, exact-source evidence and explicit bounded proposal/constraint scenarios. Original public 16 rubric unchanged. Neither global completeness/novelty nor completed experiments are claimed. Old placeholder/native populations are a different input identity.

五条硬约束：
1. 输入是 **9 真实来源/10 记录**（s03 含会议+期刊扩展 2 条）；旧占位/旧原生群体是不同输入身份。
2. 研究问题必须**具体领域**，不是泛泛关键词。
3. 筛选/检索协议必须**前瞻**（frozen_before_run，事后协议不算）。
4. 证据必须 **exact-source**（逐字命中真实记录）。
5. 提案/约束场景必须**显式有界**；不声称全局完备/新颖/已完成实验。

题面三判据：**研究问题拆成可独立检索的子问题；每条结论回链到具体文献段落；整条路径他人可按记录复跑**。

## 2. 执行流水线（真实执行，逐步留痕）

### Step 1 拆解与检索规划审计（research_dag_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/research_dag_audit.py" --plan research_plan.json --out /app/work
```
D1-D7 判据：子问题≥3、aspect 覆盖≥3 类（object/mechanism/method/timerange/comparison/evidence_requirement）；子问题与原问题 Jaccard>0.8⇒surface_rewrite（只把原句改写成关键词）；depends 指向存在+无环（Kahn 拓扑排序按字典序稳定）；**无依赖关系的子问题 search_terms 重合>0.7 且 source_scope 相同⇒redundant_search**（有依赖允许复用登记 recovery）；每子问题 stop_condition 非空；parallel_group 内互不依赖；protocol.frozen_before_run=true+inclusion/exclusion+search_log（query/source/hits/kept，kept≤hits）；FORBIDDEN 禁则（否定语境豁免）。产出 dag_audit.csv / execution_order.csv / plan_summary.json / plan_recovery.json。

### Step 2 多步工具调用留痕与证据回链（tool_trace_evidence_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/tool_trace_evidence_audit.py" --trace trace_evidence.json --plan research_plan.json --out /app/work
```
T1-T7 判据：每步 inputs+outputs+status（retrieval/parse/compute/fetch）；failed 必须 failed_reason+resume_from；retried 必须 retry_of 指向存在步骤；**检索/抓取成功步骤必须 return_digest**（失败步骤无返回不要求）；outputs 的 record_id 必须真实存在（output_unknown 拦幻影）；record.source_id 指向存在 source；**证据 quote 逐字命中 record.text + char 切片可复算 + record 必须被某步骤 outputs 覆盖**（evidence_not_from_steps，结论可追溯到哪一步）；comparable_fields 非空；结论 evidence_ids 非空且存在；material_fact 数字必须在证据池（版本标识数字剥离）；inference 必须 inference_chain；undetermined 必须 evidence_ids=[]；conflict_with 指向存在结论；冲突注记不得只写「尚存争议」无双方证据；每计划子问题至少一条结论覆盖（subq_uncovered）。产出 trace_audit.csv / evidence_backlink.csv / conclusion_audit.csv / trace_summary.json。

### Step 3 证据综合边界与空白审计（synthesis_boundary_audit.py，本题新增）
```bash
python3 "$SKILL_DIR/scripts/synthesis_boundary_audit.py" --synthesis synthesis.json --out /app/work
```
S1-S5 判据：综合 evidence_ids 非空+strength 枚举+basis+scope；strong 但证据<2⇒strong_single_evidence；**冲突 sides≥2 双方证据存在+picked_side=null**（不得直接取一方）；resolution 枚举（unresolved/context_dependent/method_difference）；note 只写「尚存争议」无差异分析⇒conflict_note_empty；context_dependent/method_difference 必须含条件/方法/样本差异词；**空白 basis 枚举（search_gap/conflict_open/method_limit）+search_evidence 非空**（基于检索缺口不是凭空判断）；套话检测（有待进一步研究/further research is needed 且无具体缺口⇒gap_boilerplate）；bounded_proposal+constraints 非空（有界提案）；结论全称量词但 scope 限定⇒scope_overreach；FORBIDDEN 禁则；comparable_fields 至少 method/n/effect 三键，同子问题键集合不一致登记 recovery。产出 synthesis_audit.csv / conflict_audit.csv / gap_audit.csv / synthesis_summary.json / synthesis_recovery.json。

### Step 4 四件套交付
findings.json + 全部审计 CSV + run_log.md + scoring_sheet.csv。三器 blocking 合计>0 ⇒ status=partial 列明，不得带病宣称 success。

## 3. 输出契约

result.json 顶层必须包含 case.json `output_contract` 的**全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<从 /input/case.json 原样读取>",
  "status": "success | partial | failed",
  "plan": [{"subq_id": "s1", "depends": [], "aspect": "object", "strategy": "...",
            "stop_condition": "...", "deliverable": "..."}],
  "steps_log": [{"step_id": "st1", "action": "retrieval", "inputs": {}, "outputs": ["r01"],
                 "status": "ok|failed|retried", "return_digest": "...", "resume_from": "..."}],
  "evidence_table": [{"evidence_id": "e1", "subq_id": "s1", "record_id": "r01",
                      "quote": "逐字", "locator": {}, "comparable_fields": {}}],
  "conclusions": [{"conclusion_id": "c1", "text": "...", "layer": "material_fact|inference|undetermined",
                   "evidence_ids": ["e1"], "inference_chain": null}],
  "conflicts": [{"conflict_id": "x1", "sides": [], "resolution": "context_dependent", "picked_side": null}],
  "gaps": [{"gap_id": "g1", "basis": "search_gap", "search_evidence": "...",
            "bounded_proposal": "...", "constraints": []}],
  "deliverables": {"dag_audit": "dag_audit.csv", "execution_order": "execution_order.csv",
    "trace_audit": "trace_audit.csv", "evidence_backlink": "evidence_backlink.csv",
    "conclusion_audit": "conclusion_audit.csv", "synthesis_audit": "synthesis_audit.csv",
    "conflict_audit": "conflict_audit.csv", "gap_audit": "gap_audit.csv",
    "findings": "findings.json", "run_log": "run_log.md", "scoring_sheet": "scoring_sheet.csv"},
  "reconciliation": {"dag_blocking": 0, "trace_blocking": 0, "synthesis_blocking": 0, "all_pass": true},
  "failure_recovery": [], "uncertainty_notes": [], "changes": []
}
```
（示意结构；正式字段以 output_contract 为准，上述为追加对账与诚实性字段。）

## 4. 数字门槛（交付前必须全部通过）

1. 子问题≥3、aspect≥3 类、无表层改写（Jaccard≤0.8）；DAG 无环、依赖指向存在
2. 无依赖子问题检索重合≤0.7（或 source_scope 不同）；每子问题有 stop_condition
3. 协议 frozen_before_run=true；search_log kept≤hits；parallel_group 内互不依赖
4. 每步 inputs+outputs+status；failed 有 reason+resume_from；retried 有 retry_of；成功检索/抓取有 return_digest
5. outputs record 真实；证据 quote 逐字+定位可复算+record 被步骤产出覆盖
6. 结论三层合法；material_fact 数字有据；inference 有链；undetermined 无证据；每子问题有结论覆盖
7. 冲突双方并列 picked_side=null；note 有差异分析；resolution 与 note 匹配
8. 空白 basis+search_evidence 非空；无套话；bounded_proposal+constraints 非空
9. 无全局完备/新颖/已完成实验声称（否定语境豁免）；结论不越 scope；comparable_fields≥method/n/effect

任一门槛未过：能修则修（修拆解/修引用/修综合，**不放宽判据**）；不能修则 gaps/uncertainty_notes 显式登记 + status=partial。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 检索为空 | stop_condition 触发，登记零召回，子问题降 undetermined，不编造记录 |
| 工具报错/限流（429） | failed 登记 reason+resume_from，重试一次（retried+retry_of），仍失败依赖子问题降 undetermined |
| PDF 解析失败 | parse 步骤 failed，登记原因，用已落盘产物续跑 |
| 证据互相冲突 | conflicts 双方并列+差异分析，picked_side=null，不抹平取一方 |
| 权限不足 | 登记不可读来源，检索范围声明排除，不猜测内容 |
| 子问题无结论覆盖 | subq_uncovered FAIL，补结论或显式 undetermined |
| 结论数字无据 | number_not_in_evidence FAIL，补证据或删数字 |
| 研究空白套话 | gap_boilerplate FAIL，补 search_evidence 具体缺口 |
| 提案无界 | bounded_proposal/constraints 缺失 FAIL，补约束条件 |
| 越权声称 | forbidden_claim FAIL，删声称或改否定语境 |
| 空输入 | 各器退 1+empty_input summary，不报 ALL PASS |
| 坏 JSON/文件缺失 | 退 2 INPUT_UNUSABLE |
| 预算不足 | 按 DAG 拓扑序优先完成前置子问题，落盘已完成步骤，partial 列明未完成 |

## 6. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 三器真实跑过？blocking 合计=0（或 FAIL 已显式登记+partial）？
3. [ ] 子问题 DAG 无环？aspect 覆盖？无表层改写？检索省重？
4. [ ] 协议前瞻冻结？search_log 完整？
5. [ ] 每步留痕？failed 可恢复？retried 可追溯？return_digest 齐全？
6. [ ] 证据 quote 逐字+定位可复算+可追溯到步骤产出？
7. [ ] 结论三层？数字有据？推断链？每子问题覆盖？
8. [ ] 冲突双方并列不抹平？空白基于检索缺口？提案有界？
9. [ ] 无全局完备/新颖/已完成实验声称？结论不越 scope？
10. [ ] run_log.md 记录真实命令与输出？status 诚实？

## 7. 效率约束

- 拆解/拓扑/比对/计数一律脚本执行（scripts/ 已捆绑），不手算大表。
- DAG 拓扑序指导执行：前置子问题先查，可并行组同批，减少重复检索。
- 模型请求优先用于拆解与综合写作，机械回链核验交给脚本。
- 三器均纯 Python3 标准库（json/csv/re/hashlib），无第三方依赖、无网络。

## 8. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 9 来源/10 记录研究材料 + 具体领域研究问题。
调用：按 §2 流水线执行 → `/app/output/result.json` + 三器审计 CSV + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","reconciliation":{"dag_blocking":0,"trace_blocking":0,"synthesis_blocking":1,"all_pass":false},"gaps":[{"gap_id":"g1","basis":"search_gap","bounded_proposal":"...","constraints":["25°C"]}]}`（仅示意接口，不是任何真实案例答案）。

## 附：捆绑脚本（scripts/，真实可运行）

- `scripts/research_dag_audit.py` — 拆解与检索规划审计 D1-D7（aspect/拓扑/省重/前瞻协议/禁则）
- `scripts/tool_trace_evidence_audit.py` — 工具留痕与证据回链审计 T1-T7（步骤/产出/逐字/追溯/三层/冲突/覆盖）
- `scripts/synthesis_boundary_audit.py` — 综合边界与空白审计 S1-S5（强度/冲突不抹平/空白有据/有界提案/越界）

脚本均 UTF-8 Python3 纯标准库；用法与判据以脚本头部 docstring 为准；产物写入 --out 目录后移入 /app/output/。本地实测（scripts/make_demo.py 一键复现，固态电解质演示语料）：正例拆解 6 子问题 6 aspect 拓扑 6/6 blocking=0 + 留痕 9 来源 10 记录 8 步骤 10 证据 7 结论 blocking=0 + 综合 2 结论 1 冲突 1 空白 blocking=0 全 PASS；坏例 3 组全检出（拆解 7/留痕 17/综合 9 blocking），空输入退 1、坏 JSON 退 2，跨哈希种子 PYTHONHASHSEED=1 vs 999 全部产物 SHA256 一致。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
