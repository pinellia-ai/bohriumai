# Experiment Plan Versions — 实验方案生成与优化 Skill

## 用途

把一个研究目标做成**能排期、能报价、能被同行评审**的实验方案。每案产出 **3 个版本化候选方案**（P1 保守 / P2 基准 / P3 进取），参数落在组织方给定的**有限参数域**内，成本与工期由脚本从**资源/单价/排期合同**真实算出并逐项对账。

对应本题组织方修订的六条硬约束：真实科学来源、组织方前瞻合同、每案三版方案、有限参数域、真实算术与必需校验、规划情景不冒充真实实验室/报价/安全审批/已测响应。

## 触发语句示例

- "根据 /input 的研究目标和资源约束，设计实验方案，给出三个候选版本并比较成本与工期。"
- "帮我把这个研究目标拆成可检验假设和可操作变量，设计对照，校验参数是否在允许范围内。"
- "这份实验方案排期能不能压到一周？给出压缩版本和牺牲了什么。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、研究目标、约束 | 必需 |
| 科学来源材料 | PDF/文本，参数与假设的事实依据 | 标 assumption |
| 资源/单价/排期合同 | 设备清单、试剂单价、可预订时段 | 不臆造报价，成本表 `unit_price=null` + partial |
| 参数域定义 | 枚举或 min/max/step | 标 `domain_unbounded`，不声称通过域校验 |

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（字段逐字段原样落实）与 `case_id`。
2. 按 SKILL.md §3 七步执行：目标形式化 → 对照判读 → 三版方案 → **参数域校验** → **成本/排期算术** → 风险与确认项 → 汇总。
3. 真实运行脚本（见下表），产物落 `/app/output/`。
4. 跑 `reconcile.py` 对账；G1–G8 门槛未过按 §6 处置，status 诚实降 partial。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `domain_check.py` | `python3 scripts/domain_check.py domains.json plan_P1.json plan_P2.json plan_P3.json` | `domain_check.csv`（含越界回退值） | 有 FAIL → 1 |
| `plan_cost.py` | `python3 scripts/plan_cost.py contracts.json plan_P1.json …` | `cost_sheet.csv`、`schedule.csv`、`counts.json` | 缺单价/依赖成环 → 1 |
| `plan_diff.py` | `python3 scripts/plan_diff.py plan_P1.json plan_P2.json plan_P3.json` | `plan_diff.csv` | 版本重复/无差异 → 1 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。排期取**关键路径**长度（拓扑排序），不是各步时长简单相加。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `scenario_type: prospective_planning` + `disclaimer` + `plans[3]` + `recommended_version` + `hypotheses/variables/controls/readout/failure_modes/expert_confirmation` + `booking_conflicts` + `deliverables/reconciliation/gaps/needs_review/uncertainty_notes/change_log`。

随附 11 张对账 CSV、三份可读方案书（`plan_P1/P2/P3.md`）、`run_log.md`、`scoring_sheet.csv`。

## 数字门槛（G1–G8）

三版齐全 / 参数域 0 未处置 FAIL / 成本总计=明细和 / 工期=关键路径 / 六要素非空 / 每假设有对照与判读 / 数字来源覆盖 100% / 安全伦理只在确认项。

## 异常与限制

- 无单价合同 → 不编报价；参数域开放 → 不声称已校验；越界无回退 → 该版本标 `invalid` 剔出推荐。
- 时间窗与样本量冲突 → 并列两条路径（减样本量+功效损失 / 延长工期+成本增量）交人决策。
- **不做**文献综述、数据分析建模、论文写作；**不代替**安全与伦理审查，只输出 `expert_confirmation`。
- 所有数字为**规划估算**，不代表真实实验室条件、供应商报价、安全审批或已测响应。

## 复用说明

`domains.json` / `contracts.json` 换成自己实验室的参数域与报价表即可复用；三版方案骨架（保守/基准/进取）可迁移到任何需要成本-可靠性权衡的方案设计场景。脚本可独立用于参数校验与项目排期。

## 版本

第 5 期（edition 2026-12）定制版：按本期组织方修订重写工作流，新增 `domain_check.py` / `plan_cost.py` / `plan_diff.py` 三个本题专用脚本。