# Parameter Optimizer — 实验参数优化建议 Skill

> 波尔产品周赛第 5 期（edition 2026-12）· experiment 赛道 · 本期定制版

## 1. 这是什么

在相互牵制的量之间给出可执行取舍：温度↑转化率好看但副产物/能耗↑；采样密结论稳但成本翻倍；**单参数最优往往联合不可行**。交付不是解释，是**能拿去开机的方案**。

**本期形态**：案例是 `bounded_parameter_optimization` —— 参数被限定在**有限参数域**（枚举或 min/max/step 网格）内。本 Skill **真实枚举域内组合、逐条过联合约束、用真实算术算成本**，把"联合可行"从一句话变成可复算的表格。

## 2. 快速调用

- 触发："在设备量程和材料耐温限制内，帮我找一组联合可行的实验参数，给三个候选版本并算出机时和成本。"
- 输入：`/input/case.json`（`case_id`、`output_contract`）+ 参数域定义 + 联合约束（来自材料/合同）+ 单价与机时合同。
- 输出：`/app/output/result.json`（字段以 `output_contract` 为最高优先）+ `grid_search.csv` + `candidates.csv` + 成本/排期/域校验表。

评测：安装后由官方 DeepSeek Harness 在 3 个固定案例运行（64 请求 / 900 秒 / 16384 token），与基础 Agent 对照。本包不含预制答案。

## 3. 工作流

1. **关键参数识别**：对目标影响大 + 存在牵制 → 关键参数；牵制关系显式写成 `{参数A↑ → 指标↑ 但 参数B代价↑}`。
2. **域内网格枚举 + 联合可行筛选**（脚本执行，本期核心）：逐组合输出 `in_domain / violated / not_applicable / joint_feasible`，给可行数与总数、各约束违反计数。
3. **搜索策略**：按预算选单变量扫描 / 正交设计 / 响应面，给试验点数、机时、成本、判优标准。
4. **取舍说明**：每个建议的代价明说，决策留给用户但利弊算清。
5. **三版本候选**（P1 保守 / P2 基准 / P3 进取）+ 域校验 + 真实成本算术 + 推荐依据。

## 4. 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `grid_feasible.py` | `python3 scripts/grid_feasible.py domains.json constraints.json [--max 5000]` | `grid_search.csv`、`grid_summary.json` |
| `domain_check.py` | `python3 scripts/domain_check.py domains.json plan_P1.json plan_P2.json plan_P3.json` | `domain_check.csv` |
| `plan_cost.py` | `python3 scripts/plan_cost.py contracts.json plan_P*.json` | `cost_sheet.csv`、`schedule.csv`、`counts.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

全部 UTF-8 Python3 标准库。

### 约束的三种写法（必须来自材料或合同，不自造）

```json
{"id":"C1","type":"bound","param":"temp","op":"<=","value":40,"basis":"材料耐温40C"}
{"id":"C2","type":"linear","lhs":{"temp":1,"time":2},"op":"<=","rhs":46,"basis":"热累积上限"}
{"id":"C3","type":"expr","expr":"conc <= 0.8","basis":"溶解度"}
```

`expr` 使用受限求值（仅算术与比较，无内建函数），不接受任意代码。

### 实测行为

- 3 参数 60 组网格 → 33 组联合可行，违反计数 `{C1:12, C2:16, C3:15}`，逐组可查。
- 网格超 5000 组时按 step 倍增粗化，**在 summary 与日志记明粗化倍数**，明说是子集不是全枚举，不静默抽样冒充。
- 约束引用了当前参数集里不存在的变量时判 `NOT_APPLICABLE`（单列一栏），**不误判为违反**。
- 0 个可行组合时退出码 1，提示放宽约束或扩域，交人决策。

## 5. 契约速览

`result.json` = `output_contract` 全部字段（原样）+ `case_id`（原样）+ `scenario_type: prospective_planning` + `disclaimer` + `key_params` / `recommendations` / `grid_search`（计数）/ `candidates[3]` / `recommended_version` / `recommendation_basis` / `search_strategy` / `tradeoffs` / `annotations` / `reconciliation` / `gaps` / `uncertainty_notes`。

`status ∈ success|partial|failed`；partial 时已完成部分完整可交；**不编造**。

## 6. 异常速查

| 情况 | 处置 |
|---|---|
| 约束边界材料缺失 | 范围按文献保守值 + `needs_human_review` |
| 无响应数据可依据 | 降级为搜索设计（先测基线），**不编造响应曲线** |
| 网格过大 | step 粗化并记口径与覆盖率 |
| 0 个联合可行组合 | 退出码 1，给放宽约束/扩域两条路径交人决策 |
| 组织方未给单价合同 | 不臆造报价，`unit_price=null` + partial |
| 预算不足 | 关键参数 + 建议值优先，落盘 partial |
| contract 与本文件冲突 | 以 `case.json` 的 `output_contract` 为准 |

## 7. 边界与声明

**响应值（转化率、产率）是模型外推，一律标 `predicted_not_measured`，绝不冒充实测。** 所有参数建议与成本为规划推演，不代表真实实验室条件、供应商报价、安全审批或已测响应。不代替安全审查，超安全阈值的组合直接排除。

## 8. 复用与版本

`domains.json` / `constraints.json` 换成自己的设备量程与工艺约束即可复用；`grid_feasible.py` 可迁移到任何"有限取值 + 联合约束"的选型问题（配方设计、工艺窗口、资源配比）。

第 5 期定制：新增 §1.1 本期形态、Step 2 网格枚举、Step 5 三版候选与真实成本，捆绑 4 个脚本（其中 `grid_feasible.py` 为本题专属新写）。自查清单见 SKILL.md §6（10 条）。