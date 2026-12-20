# SUBMISSION｜深度研究 Agent 全链路审计 Skill（agent-f8fb8bda）

## 好任务

**面向的任务**：深度研究 Agent（deep research agent）执行全链路的**可复核性审计**——
研究问题是否拆成了可独立检索的子问题、工具调用是否步步留痕、每条结论能否回链到
具体文献段落、证据综合有没有越界。适用对象是部署研究 Agent 的团队、Agent 输出
质量评审、以及需要把"AI 帮我调研"变成可审计交付物的场景。

**典型输入**：`case.json`（output_contract + 9 来源/10 记录研究材料 + 具体领域研究问题）、
拆解规划 `research_plan.json`（subquestions + depends + protocol）、执行留痕
`trace_evidence.json`（steps/evidence/conclusions）、证据综合 `synthesis.json`
（synthesis/conflicts/gaps）。

**期望产出**：`dag_audit.csv` + `execution_order.csv` + `plan_summary.json`（D1-D7）、
`trace_audit.csv` + `evidence_backlink.csv` + `conclusion_audit.csv` + `trace_summary.json`
（T1-T7）、`synthesis_audit.csv` + `conflict_audit.csv` + `gap_audit.csv` +
`synthesis_summary.json`（S1-S5）共 **10 个对账产物** + result.json。

**明确不处理**：不代替研究本身（检索/阅读/综合仍由 Agent 做，本 Skill 只审计其留痕）、
不判断学术观点对错、不声称全局完备/新颖/已完成实验（禁则写进两台审计器，否定语境豁免）。

**为什么值得做**：现有研究 Agent 的四类典型事故：①问题拆解停在表层——只把原句
改写成几个关键词，子问题与原问题 Jaccard 相似度 1.00；②工具调用不留参数与返回
记录，事后说不清某个结论从哪一步来；③证据表与正文脱节——quote 不是逐字引用，
结论句找不到对应文献段落；④遇到冲突结论直接取一方，或写成"尚存争议"了事。
本 Skill 把四类事故全部变成**脚本真算**：Jaccard 相似度+DAG 拓扑+检索省重、
步骤产出登记+quote 逐字命中、三层结论回链数字池、冲突双方并列+差异分析强制。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（187 行）：三器流水线（拆解规划→留痕回链→
综合边界），全部脚本真实执行，输出契约优先。

| 文件 | 职责 |
|---|---|
| `scripts/research_dag_audit.py` | D1-D7：拆解深度（子问题≥3+aspect 覆盖≥3 类+surface_rewrite 相似度检测）、依赖 DAG（悬空依赖+拓扑排序）、检索省重（无依赖子问题检索词重合>0.7 同 scope=重复检索；有依赖复用合规登记 recovery）、停止条件、前瞻协议（frozen_before_run+纳排+search_log 计数）、边界禁则、并行组一致性 |
| `scripts/tool_trace_evidence_audit.py` | T1-T7：步骤留痕（action 枚举+inputs+产出真实+失败须恢复计划+retried 须指向真实步骤+检索/抓取须 return_digest）、来源身份（record.source_id 须存在）、证据回链（quote 逐字命中 record.text+可追溯某步骤产出+comparable_fields）、结论回链（三层 material_fact/inference/undetermined；material_fact 数字必须在证据数字池；inference 须 inference_chain；undetermined 不得携带证据）、冲突不抹平（conflict_note 只写"尚存争议"无双方证据=FAIL）、子问题覆盖（--plan 传入对照） |
| `scripts/synthesis_boundary_audit.py` | S1-S5：综合回链（strength 枚举+basis；strong 须≥2 证据）、冲突不抹平（sides≥2 双方证据存在+picked_side 必须为 null+note 须含条件/方法/样本差异词）、空白有据（basis 枚举+search_evidence 非空+套话检测+有界提案+constraints）、边界禁则+scope 越界检测、可比字段（method/n/effect 三键强制） |
| `scripts/make_demo.py` | 演示生成器：正例 3 份 + 坏例 3 份（各器独立，互不联动） |

**核心判定规则（决定本题成败）**：
1. **结论数字池回链**：material_fact 结论中的每个数字必须出现在所引证据 quote 或
   对应 record.text 的数字池中——"看起来有依据"没用，数字对得上才算回链。
2. **undetermined 的纪律**：不能确定就明说缺什么（evidence_ids=[] + missing 字段），
   带着证据还标 undetermined = 降级或说明缺什么，两头骑墙直接检出。
3. **冲突必须并列双方**：picked_side 非 null（直接取一方）、note 只写"尚存争议"
   无差异分析，都是 FAIL——冲突是信息不是噪音，抹平即审计失败。
4. **检索省重区分依赖**：有依赖关系的子问题复用检索合规（登记 recovery 不阻断），
   无依赖却查同一批文献（词重合>0.7 且同 scope）= redundant_search。

## 好效果

全部结论来自**本机真跑**，两条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/research_dag_audit.py" --plan plan.json --out out_p/
python3 "$SKILL_DIR/scripts/tool_trace_evidence_audit.py" --trace trace.json --plan plan.json --out out_t/
python3 "$SKILL_DIR/scripts/synthesis_boundary_audit.py" --synthesis synthesis.json --out out_s/
```

**实测（演示：固态电解质离子电导率×界面稳定性研究规划，9 来源/10 记录，
6 子问题 6 aspect 全覆盖，拓扑 6/6，8 步骤含 1 条 failed 留恢复计划）**：

| 项 | 结果 |
|---|---|
| 正例拆解器 | subquestions=6 aspects=6 topo=6/6 **blocking=0**（rc=0） |
| 正例留痕器 | sources=9 records=10 steps=8 evidence=10 conclusions=7 **blocking=0**（rc=0） |
| 正例综合器 | synthesis=2 conflicts=1 gaps=1 **blocking=0**（rc=0） |
| 坏例拆解器（子问题=原句改写 Jaccard=1.00/aspect 不足/悬空依赖/无停止条件/重复检索 overlap=1.00/未冻结） | **blocking=7 全检出**（rc=1） |
| 坏例留痕器（action 非法/凭空产出 r99/无输入/无返回哈希/retry 指向不存在/来源悬空/quote 非逐字/证据脱离步骤/结论无回链/数字无据/无推断链/undetermined 带证据/冲突目标不存在/子问题失覆盖） | **blocking=17 全检出**（rc=1） |
| 坏例综合器（strong 单证据/结论无回链/scope 越界/冲突取一方/差异分析缺失/空白凭空/提案无界/无约束/可比字段缺失） | **blocking=9 全检出**（rc=1） |
| 空输入×3 器 | 全部 rc=1（EMPTY_INPUT，不假成功） |
| 坏 JSON×3 器 | 全部 rc=2（INPUT_UNUSABLE） |
| 跨哈希种子 PYTHONHASHSEED=1 vs 999 | **全部产物 SHA256 完全一致** |

**诚实性声明**：演示语料是自造的固态电解质研究语料（模拟 argyrodite/garnet 文献
形态），坏例的"错"是构造进输入的真实缺陷（悬空依赖、非逐字引用、凭空数字、
冲突取一方），每一条都对应审计器的一条判据，不是编造的失败；审计器不采信自报——
拓扑、数字池、quote 命中全部脚本重算。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **scope_overreach 靠全称词面触发**：结论加"This holds for all scenarios"才检出
   ——全称越界检测依赖 UNIVERSAL 词面，构造坏例时必须给出全称表述，
   "数据没变所以以为不会触发"是错误预期。
2. **comparable_fields 只强制 method/n/effect 三键**：删 condition 键不触发
   S5（三键之外的键不在强制集），如实记录 blocking 数不虚报——
   坏例数字以实测为准，不按"预期该触发"填写。
3. **retried 步骤仍须 return_digest**：把 failed 改成 retried 后，
   retry_of_unknown 与 return_digest_missing 同时触发——状态机判据是叠加的，
   构造单缺陷坏例时要避开状态机联动。
