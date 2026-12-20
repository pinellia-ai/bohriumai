---
name: experiment-plan-versions
description: |
  实验方案生成与优化。把研究目标做成"能排期、能报价、能被同行评审"的实验方案：
  每案产出 3 个版本化候选方案（P1 保守 / P2 基准 / P3 进取），变量给操作定义，
  对照说明排除哪类混杂，参数落在组织方给定的有限参数域内，成本与工期用真实算术
  从资源/报价/排期合同算出并逐项对账，失败模式给判据-止损点-替代路径。
  规划情景不冒充真实实验室、真实报价、安全审批或已测响应。
  触发：实验方案设计、方案优化、实验排期、对照设计、参数域校验、方案版本比较。
---

# Experiment Plan Versions — 实验方案生成与优化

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

## 0. 运行契约（最高优先，先做再想）

1. **Step 0**：`ls /input/` → 读 `/input/case.json`。取出 `output_contract`，**result.json 的字段名与嵌套结构逐字段原样落实，一个不缺**；`case_id` 原样复制，禁止自造。contract 缺字段时按 §5 结构补齐并在 `uncertainty_notes` 登记。
2. 过程写 `/app/work/`，最终产物写 `/app/output/`（result.json + 全部对账表 + 方案文档）。
3. 只依据 `/input/` 实际文件。先读真实内容再下判断，**不依据领域标签补造数据**。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token。**先落盘 status=partial 的最小可用 result.json，再增量增强**；任何时刻中断都有诚实产物。
5. 不虚构实验数据、文献、设备状态、报价、审批。材料外内容一律 `gap` / `assumption` / `needs_expert_confirmation`。

## 1. 本题的任务边界（读题面的组织方修订，逐条对应）

本期组织方修订把本题定成 **source-grounded `generate_and_revise_plan`** 场景，六条硬约束：

| 组织方约束 | 本 Skill 的落实动作 | 产物 |
|---|---|---|
| actual scientific sources（真实科学来源） | 每条参数/假设登记来源定位（文件+页/段/表号），无来源标 assumption | `evidence.csv` |
| organizer prospective resource / price / booking contracts | **只读不改**地解析组织方给的资源清单、单价表、排期合同，作为算术输入 | `contracts_parsed.json` |
| **3 versioned candidate plans per case** | 每案必须产出 P1/P2/P3 三个版本，各有版本号、变更理由、差异表 | `plans/P1.json`…`P3.json` + `plan_diff.csv` |
| finite parameter domains（有限参数域） | 每个参数取值必须落在给定枚举/区间内，越界即 FAIL 并给回退值 | `domain_check.csv` |
| real arithmetic and required validation | 成本/工期/样本量用脚本真实算，逐行可复算；不口算不估猜 | `cost_sheet.csv`、`schedule.csv` |
| planning scenarios ≠ actual labs / vendor quotes / safety approvals / measured responses | 全局声明 `scenario_type: prospective_planning`；所有数字标"规划估算"，不得写成已发生事实 | result.json 顶层声明 |

**本题四问的验收口径**：立得住＝六要素齐全且每项有据；连得上＝目标→假设→变量→对照→判读闭环无断链；改得动＝任一要素单点改动可传播到成本/工期/风险三张表；查得清＝任一数字可沿 `rule_id`/`source_ref` 回到输入行。

**不做**：文献综述、数据分析建模、论文写作；不代替实验人员做安全与伦理审查（只输出待确认项）。

## 2. 输入识别

1. `ls -R /input/`；读 `task.md` 的任务动作。
2. 读 `case.json`：`case_id`、`output_contract`、研究目标、约束、**资源/单价/排期合同**、**参数域定义**。
3. 分类登记输入：科学来源（PDF/文本，需真实读取）、组织方合同（结构化 JSON/CSV）、参数域（枚举或 min/max/step）。
4. 合同或参数域缺失 → 不臆造：在 `gaps` 写明"组织方未提供 X"，该维度只给带 `assumption` 标记的占位并把 status 降 partial。

## 3. 执行流水线（每步真实落盘，逐步留痕）

### Step 1 目标形式化 → `spec.csv`
把研究目标拆成可检验假设：`{hypothesis_id, statement, 判真标准, 判假标准, source_ref}`。
概念落成变量：`{variable, role(independent/dependent/confounder), 操作定义, 测量方法, 单位, 精度, 允许域, source_ref}`。
**门槛**：每个假设至少 1 个 dependent 变量与之绑定；每个 confounder 必须在 Step 3 有控制措施。

### Step 2 对照与判读 → `controls.csv`
逐条 `{control_id, type(blank/negative/positive/dose_gradient), 设计, 排除的混杂, 对应hypothesis_id, source_ref}`。
**门槛**：不允许只有空白对照；每个假设至少一个能排除其主要混杂的对照。判读映射 `{结果模式 → 支持/推翻/需复核}` 写入 `readout.csv`。

### Step 3 三版本候选方案 → `plans/P1.json` `P2.json` `P3.json`
每版结构一致，便于机器 diff：

```
{ "version":"P2", "label":"基准", "rationale":"...",
  "steps":[{"n":1,"action":"...","equipment":{"model":"...","range":"...","substitutable":true},
            "reagents":[{"name":"...","spec":"...","amount":5,"unit":"mL","unit_price_ref":"price#r3"}],
            "params":[{"name":"温度","value":37,"unit":"degC","domain_ref":"domain#temp","basis":"source#2"}],
            "duration_h":2,"depends":[],"parallel_group":"A"}],
  "controls":[...], "n_samples":..., "failure_modes":[...] }
```

三版的差异必须**有目的地设计**，不是随机改数：
- **P1 保守**：全部参数取域内中位、用不可替代项的原型号、样本量满足最低功效、留冗余时间；风险最低、成本/工期最高。
- **P2 基准**：在 P1 基础上按合同排期与预算做一轮裁剪（可替代设备替换、并行化、样本量按功效公式重算）。
- **P3 进取**：进一步压缩（减少重复数或缩短孵育），**必须同时给出被牺牲的功效/可靠性与触发回退的判据**。

每版写 `change_from_prev`（改了哪些要素、为什么、影响哪些下游表）。`plan_diff.csv` 由 `scripts/plan_diff.py` 真实生成，逐要素列出 P1/P2/P3 取值与差异标记。

### Step 4 参数域校验 → `domain_check.csv`（必需校验，不可跳过）
```bash
python3 "$SKILL_DIR/scripts/domain_check.py" domains.json plans/P1.json plans/P2.json plans/P3.json --out-dir /app/output/
```
逐参数输出 `{version, step, param, value, domain, in_domain(PASS/FAIL), fallback}`。
**任一 FAIL 必须修**：回退到域内最近合法值并记入 `change_log`；无法回退则该版本标 `invalid`，不得作为推荐方案。

### Step 5 真实算术：成本与排期 → `cost_sheet.csv` `schedule.csv`
```bash
python3 "$SKILL_DIR/scripts/plan_cost.py" contracts.json plans/P1.json plans/P2.json plans/P3.json --out-dir /app/output/
python3 "$SKILL_DIR/scripts/plan_diff.py" plans/P1.json plans/P2.json plans/P3.json --out-dir /app/output/
python3 "$SKILL_DIR/scripts/reconcile.py" /app/output/counts.json --out-dir /app/output/
```
- 成本：逐行 `{version, step, item, qty, unit, unit_price, source_ref, line_cost}`；`line_cost = qty × unit_price` 由脚本算，末行给 version 小计与总计；**总计 = 各行之和**由 `reconcile.py` 断言（v4 落 `reconciliation.json` 对账三件套：artifacts/sources/evidence；空输入退 1 落 blocked，不虚报 ALL PASS）。
- 排期：按 `depends` 与 `parallel_group` 做拓扑排序算关键路径，输出 `{version, step, start_h, end_h, on_critical_path}`；总工期 = 关键路径长度，不是各步时长简单相加。
- 样本量：给计算口径（效应量/α/power 或组织方给定规则），写进 `sample_size_basis`；无依据则标 assumption，不假装有功效分析。
- 排期合同冲突（设备时段已满/时间窗与样本量冲突）→ 登记 `booking_conflicts`，给改期或替代设备两条路径。

### Step 6 风险、异常与确认项 → `risks.csv` `confirmations.csv`
逐条 `{risk_id, 失败模式(污染/无信号/重复性差/样本不足/设备故障), 触发判据(可观测阈值), 止损点, 替代路径, 对结论的影响, 增加工期, 增加成本}`。
`confirmations.csv`：`{item, 类别(safety/ethics/equipment_availability/key_param), 为什么需要人确认, 未确认时的保守处置}`。
**硬规则**：未经确认的安全/伦理内容只能出现在 confirmations，**不得写进 steps 当作可执行事实**。

### Step 7 汇总交付
`result.json` + `spec/controls/readout/domain_check/cost_sheet/schedule/risks/confirmations/plan_diff/evidence/reconciliation` CSV + `plan_P1/P2/P3.md`（可读方案书）+ `run_log.md` + `scoring_sheet.csv`。
每步执行后把「命令 / 输入文件 / 输出摘要 / 关键计数」追加进 `/app/work/run_log.md`，随产物交付。

## 4. 数字门槛（全部 PASS 才允许 status=success）

| # | 门槛 | 校验方式 |
|---|---|---|
| G1 | 每案恰好 3 个版本化方案，结构完整 | `plan_diff.py` 计数断言 |
| G2 | 参数域校验 0 个未处置 FAIL | `domain_check.csv` 全 PASS 或已回退并记 change_log |
| G3 | 成本总计 = 明细行求和；三版各自对账 | `reconcile.py counts.json` |
| G4 | 工期 = 关键路径长度，依赖无环 | `plan_cost.py` 拓扑校验 |
| G5 | 六要素（假设变量/对照/设备材料/时间成本/参数范围/风险异常）逐项非空 | `scoring_sheet.csv` 六行逐项 |
| G6 | 每个假设 ≥1 对照 + 判读映射；每个 confounder 有控制措施 | 脚本交叉计数 |
| G7 | 每个数字有 source_ref 或显式 assumption | `evidence.csv` 覆盖率 = 100% |
| G8 | 安全/伦理项全在 confirmations，未混入 steps | 关键词扫描 + 人工抽查 |

未过门槛：能修则修；不能修则在 `gaps`/`needs_review` 显式登记、status 降 `partial`，**不得带病宣称 success**。`reconciliation.csv` 保留 FAIL 行，不掩盖。

## 5. 输出契约

result.json 顶层必须含 case.json `output_contract` 的**全部字段（原样字段名与嵌套）**，并追加下列对账与诚实性字段：

```json
{
  "case_id": "<原样读取>",
  "scenario_type": "prospective_planning",
  "disclaimer": "本方案为规划情景估算，不代表真实实验室条件、供应商报价、安全审批或已测响应。",
  "status": "success | partial | failed",
  "plans": [
    {"version":"P1","label":"保守","file":"plan_P1.md","total_cost":0,"currency":"<按合同>",
     "duration_h":0,"n_samples":0,"domain_violations":0,"tradeoff":"..."}
  ],
  "recommended_version": "P2",
  "recommendation_basis": "在参数域与排期合同约束下成本/可靠性权衡，依据 cost_sheet 与 risks",
  "hypotheses": [], "variables": [], "controls": [], "readout": [],
  "failure_modes": [], "expert_confirmation": [],
  "booking_conflicts": [],
  "deliverables": {"spec":"spec.csv","controls":"controls.csv","domain_check":"domain_check.csv",
                   "cost_sheet":"cost_sheet.csv","schedule":"schedule.csv","risks":"risks.csv",
                   "plan_diff":"plan_diff.csv","evidence":"evidence.csv",
                   "reconciliation":"reconciliation.csv","run_log":"run_log.md"},
  "reconciliation": {"checks": 0, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": [], "change_log": []
}
```

（示意结构，非任何真实案例答案；正式字段以 case.json 的 output_contract 为准。）

## 6. 异常处理

| 情况 | 处置 |
|---|---|
| 组织方未给单价/排期合同 | 不臆造报价：`gaps` 登记，成本表只给数量与单位、`unit_price=null`，status=partial |
| 参数域缺失或为开放区间 | 标 `domain_unbounded`，取值给依据；不得声称已通过域校验 |
| 参数越界且无合法回退 | 该版本标 `invalid`，从推荐中剔除，写明原因 |
| 时间窗与样本量冲突 | 两条路径并列（减样本量+功效损失量化 / 延长工期+成本增量），交人决策 |
| 设备排期已满/试剂缺货 | 查合同可替代项；不可替代则登记阻塞点与最早可行时段 |
| 安全边界不明 | 只进 confirmations，steps 中该步标 `blocked_pending_confirmation` |
| 材料冲突 | 双方逐字登记 `needs_review`，不擅自取舍 |
| 脚本依赖不可用 | 降级为逐条人工清点并在 run_log 写明口径与局限，不虚构脚本输出 |
| 预算不足 | 按 Step 1→2→3(P2)→5→6 优先落盘，其余标未完成，status=partial |

## 7. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 三个版本都在？差异是有意设计而非随机改数？plan_diff.csv 真实生成？
3. [ ] domain_check 全 PASS 或已回退并留痕？
4. [ ] 成本总计与明细对账 PASS？工期来自关键路径而非简单相加？
5. [ ] 六要素逐项非空？每假设有对照与判读？每混杂有控制？
6. [ ] 每个数字有来源或显式 assumption？evidence 覆盖率 100%？
7. [ ] 安全/伦理只在 confirmations？scenario_type 与 disclaimer 已声明？
8. [ ] run_log.md 记录真实命令与输出？status 诚实？

## 8. 效率约束

- 计数、算术、拓扑排序、域校验一律脚本执行（`scripts/` 已捆绑），不手算大表。
- 三版方案共享 Step 1/2 的假设与对照，只在参数/资源层分叉——避免重复推理消耗请求。
- 单步产物落盘后再进下一步；同一文件重复读取用缓存摘要。
- 模型请求优先用于科学判定与权衡写作，机械计算交给脚本。

## 9. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract、资源/单价/排期合同、参数域）+ 科学来源材料。
调用：按 §3 七步执行 → `/app/output/result.json` + 11 张对账表 + 三份方案书 + run_log.md。
示意片段：`{"case_id":"demo","scenario_type":"prospective_planning","status":"partial","plans":[{"version":"P1","domain_violations":0}],"reconciliation":{"checks":8,"all_pass":true},"gaps":["示例：未提供单价表"]}`

## 附：捆绑脚本（scripts/，UTF-8 Python3，标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `domain_check.py` | `python3 "$SKILL_DIR/scripts/domain_check.py" domains.json plans/P1.json plans/P2.json plans/P3.json --out-dir DIR` | `domain_check.csv` |
| `plan_cost.py` | `python3 "$SKILL_DIR/scripts/plan_cost.py" contracts.json plans/P1.json … --out-dir DIR` | `cost_sheet.csv`、`schedule.csv`、`counts.json` |
| `plan_diff.py` | `python3 "$SKILL_DIR/scripts/plan_diff.py" plans/P1.json plans/P2.json plans/P3.json --out-dir DIR` | `plan_diff.csv` |
| `reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json --out-dir DIR` | `reconciliation.csv` + `reconciliation.json`（全 PASS 退出 0；空输入退 1 落 blocked） |

产物一律 `--out-dir /app/output/` 确定性落盘（缺省当前目录向后兼容）。用法与字段以脚本头部 docstring 为准。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 演示材料复现（make_demo.py，自造样例）

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"   # 生成 contract/domains/plan_P1..P3.json
python3 "$SKILL_DIR/scripts/domain_check.py" domains.json plan_P1.json plan_P2.json plan_P3.json --out-dir out
python3 "$SKILL_DIR/scripts/plan_cost.py" contract.json plan_P1.json plan_P2.json plan_P3.json --out-dir out
python3 "$SKILL_DIR/scripts/plan_diff.py" plan_P1.json plan_P2.json plan_P3.json --out-dir out
python3 "$SKILL_DIR/scripts/reconcile.py" counts.json --out-dir out
```

实测（SUBMISSION「好效果」数字来源）：域校验 12 参数 3 FAIL 全检出并给回退值
（65C→42 / 96h→72 / "C"→A）；成本 P1=1652.0 / P2=310.0 / P3=0.0，
GRAND_TOTAL=1962.0，合同外试剂 MISSING_PRICE 显式登记；对账正例 ALL PASS
（4 checks）、篡改 total 即 1 FAIL rc=1；P3 引用 step99 → unknown_dep 登记
不崩。材料为自造样例，非官方基准。
