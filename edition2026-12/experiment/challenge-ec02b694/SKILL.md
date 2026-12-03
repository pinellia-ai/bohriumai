---
name: parameter-optimizer
description: |
  实验参数优化建议 Skill。交付"能拿去开机"的方案：关键参数识别（牵制关系显式）、每个
  参数建议值+浮动区间+响应指标测量方法、搜索策略（单变量/正交/响应面，按预算选）、
  时间与成本估算。约束联合可行（设备量程/材料耐温/安全阈值不越界）；依据标注（文献/SOP/
  预实验）。
---

# Parameter Optimizer — 实验参数优化建议 Skill

## 1. 用途与适用范围

在相互牵制的量之间给出可执行取舍：温度↑转化率好看但副产物/能耗↑；采样密结论稳但成本翻倍；单参数最优联合不可行。交付不是解释，是**开机方案**。

### 1.1 本期形态（edition 2026-12 组织方修订，优先级高于通用流程）

本期案例是 **source-grounded `bounded_parameter_optimization`**：参数取值被限定在**有限参数域**（枚举或 min/max/step 网格）内，必须**真实枚举域内组合、逐条过联合约束、用真实算术算成本**，而不是凭经验给一个建议值。六条硬约束：

| 组织方约束 | 落实动作 | 产物 |
|---|---|---|
| actual scientific sources | 每个参数的边界与响应关系带来源定位 | `param_bounds.csv` 的 `basis` 列 |
| organizer prospective resource/price/booking contracts | **只读**解析单价与机时合同，成本从合同算 | `contracts_parsed.json` |
| **3 versioned candidate plans per case** | 输出 P1 保守 / P2 基准 / P3 进取三套参数组合，各有域内合法取值与代价说明 | `candidates.csv` + `plan_P1/P2/P3.json` |
| **finite parameter domains** | 域内**网格枚举**，域外组合直接排除并计数 | `grid_search.csv` |
| real arithmetic and required validation | 试验点数、机时、试剂成本用脚本算；总计=明细和 | `cost_sheet.csv`、`reconciliation.csv` |
| planning ≠ actual labs/quotes/approvals/measured responses | 声明 `scenario_type: prospective_planning`；**响应值是模型外推不是实测**，必须标 `predicted_not_measured` | result.json 声明 |

**本题最容易失分的地方**：给出"看起来合理"的建议值但没有证明它在域内、没有证明联合可行、没有算过成本。本 Skill 用 `scripts/grid_feasible.py` 把这三件事变成可复算的表格。

**严禁**：把外推的响应值（转化率、产率）写成实测结果；没有响应数据时只能给搜索设计，不能编造响应曲线。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、实验目标、已有数据/文献参数、约束（设备量程/材料耐温/安全阈值/预算机时）。
2. 建立参数清单：`{param, 当前值, 可调范围, 约束边界, 牵制关系}`。

## 3. 工作流程

### Step 1 关键参数识别
- 对目标指标影响大 + 存在牵制 → 关键参数；依据（文献/预实验/机理）标注。
- 牵制关系显式：`{参数A↑ → 指标↑ 但 参数B代价↑}`——联合可行域概念建立。

### Step 2 域内网格枚举与联合可行筛选（本期必需，脚本执行）
- 每个关键参数：`{建议值, 浮动区间, 响应指标, 测量方法, 依据(文献[2]/SOP/预实验)}`。
- **真实枚举**：`python3 scripts/grid_feasible.py domains.json constraints.json` → `grid_search.csv`，逐组合输出 `{combo_id, 各参数取值, in_domain, 逐条约束判定, joint_feasible, violated}`。
  - `domains.json`：每参数 `{type: enum|range, values|min/max/step, unit}`。
  - `constraints.json`：联合约束列表，支持 `{"expr":"temp <= material_limit", "vars":{...}}` 与 `{"type":"linear","lhs":{"temp":1,"time":0.5},"op":"<=","rhs":60}` 两种写法；**约束必须来自材料或组织方合同，不自造**。
  - 网格规模超 5000 组时按 step 粗化并在 run_log 记明粗化口径与覆盖率，**不静默抽样冒充全枚举**。
- 输出 `feasible_count / total_count / 各约束违反计数`——这是"联合可行"的量化证据，不是一句"已考虑约束"。
- **联合可行**：只有 `joint_feasible=true` 的组合才允许进入建议；越界组合逐条登记违反的约束编号。

### Step 3 搜索策略
- 按预算选：单变量扫描（预算小）→ 正交设计（多参数）→ 响应面（需精细曲面）；给出试验点数、机时/成本估算、判优标准（响应指标+阈值）。

### Step 4 取舍说明
- 每个建议的代价明说：转化率 vs 副产物/能耗、采样密度 vs 成本——决策留给用户但利弊算清。

### Step 5 三版本候选与真实成本（本期新增，不可跳过）
从 `joint_feasible=true` 的组合中挑三套，写成 `plan_P1/P2/P3.json`（结构同 §4 附录）：
- **P1 保守**：全部参数取域内中位、留最大安全裕度、试验点数最多；成本/机时最高。
- **P2 基准**：在可行域内按判优标准取最优组合，试验点数按预算裁剪。
- **P3 进取**：贴近约束边界取极值压缩成本/机时，**必须写明牺牲了什么裕度、触发回退的判据**。

每套跑：
- `python3 scripts/domain_check.py domains.json plan_P1.json plan_P2.json plan_P3.json` → `domain_check.csv`（0 未处置 FAIL）
- `python3 scripts/plan_cost.py contracts.json plan_P*.json` → `cost_sheet.csv` / `schedule.csv` / `counts.json`
- `python3 scripts/reconcile.py counts.json` → 断言成本总计=明细和

输出 `candidates.csv`：`{version, 各参数取值, 可行域位置(中心/边缘), 安全裕度, 试验点数, 机时, 成本, 预测响应(predicted_not_measured), 代价说明}`，给 `recommended_version` + 引用具体数字的依据。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "parameter_optimization",
  "scenario_type": "prospective_planning",
  "disclaimer": "参数建议与响应为基于来源材料的规划外推，不代表真实实验室条件、供应商报价、安全审批或已测响应。",
  "status": "success | partial | failed",
  "grid_search": {"total_combos":0,"in_domain":0,"joint_feasible":0,
                  "violation_counts":{},"coarsened":false,"file":"grid_search.csv"},
  "candidates": [
    {"version":"P1","label":"保守","params":{},"margin":"中心/边缘","trials":0,
     "machine_hours":0,"cost":0,"predicted_response":null,
     "response_status":"predicted_not_measured","tradeoff":"..."}
  ],
  "recommended_version": "P2",
  "recommendation_basis": "引用 candidates.csv 的可行裕度/试验点数/机时/成本具体数字",
  "domain_check_file": "domain_check.csv",
  "reconciliation": {"checks":0,"all_pass":true},
  "key_params": [{"param":"温度","current":30,"range":[25,45],"constraint":"材料耐温≤40°C","tradeoff":"↑转化率↑ / 副产物↑"}],
  "recommendations": [
    {"param":"温度","suggested":35,"float":"±2","response_metric":"转化率(%)","measure":"HPLC 定量",
     "basis":"文献[2] 在 35°C 报告最优；35<40°C 耐温边界","joint_feasible":true}
  ],
  "search_strategy": {"type":"orthogonal (L9)","trials":9,"cost":{"machine_hours":18,"reagents":"约X元"},"criterion":"转化率≥目标且副产物<阈值"},
  "tradeoffs": [{"choice":"温度35而非40","gain":"转化率+8%","cost":"副产物+3%、能耗+10%"}],
  "annotations": {"basis":["文献[2]","SOP-S12"],"assumptions":["线性响应区间"],"expert_confirm":["40°C 以上材料形变风险"]},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：recommendations 联合可行（过约束边界）；每条有 basis 与响应测量方法；search_strategy 含成本与判优；tradeoffs 利弊算清；专家确认项标注。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 约束边界材料缺失 | 范围按文献保守值 + needs_human_review |
| 无响应数据可依据 | 建议降级为搜索设计（先测基线） |
| 预算不足 | 关键参数+建议值优先（partial） |

## 6. 自查清单

1. [ ] 关键参数+牵制关系识别？
2. [ ] 建议值联合可行（越界组合未给出）？
3. [ ] 搜索策略含成本与判优标准？
4. [ ] 取舍利弊算清？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] **grid_search.csv 真实枚举**？可行/总数计数写明？粗化已记口径？
7. [ ] 三版候选都在域内（domain_check 0 未处置 FAIL）？
8. [ ] 成本总计=明细和（reconcile PASS）？机时来自合同单价？
9. [ ] 响应值标 `predicted_not_measured`，未冒充实测？
10. [ ] recommended_version 依据引用具体数字？scenario_type 已声明？

## 7. 效率约束

预算 64 请求 / 900 秒。参数清单与牵制图先行；建议值逐条过约束脚本化；策略按预算裁剪。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：数据/配置/日志/文献是事实依据；不编造数据、运行结果、软件状态。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（数据/图/代码文件 + result.json）。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：保留原始值、规则、结果、图表/代码和质量检查；每条结论带来源定位。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
