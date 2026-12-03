# Feasibility Assessor — 实验方案可行性评估 Skill

> 波尔产品周赛第 5 期（edition 2026-12）· experiment 赛道 · 本期定制版

## 1. 这是什么

把「纸面通得过」变成「能不能开工」。七类约束逐条核对：**设备**（到位/排期）、**材料**（货期）、**样本**（来源/量）、**人时**、**参数容差**（依据）、**异常处置**、**伦理安全审批**。约束分散在方案文档/设备清单/采购记录/SOP/审批表里，逐文档抽取逐条对上，每条给 `satisfied | gap | unknown` 三态 + 文档定位。

**本期形态**：案例是 `versioned_feasibility_review` —— 对每案 **3 个版本化候选方案（P1/P2/P3）分别评审并横向裁决**，不是评一份方案。

## 2. 快速调用

- 触发："这三个实验方案版本哪个能开工？逐条核对设备、材料、样本、人时、参数容差、异常处置和伦理审批。"
- 输入：`/input/case.json`（`case_id`、`output_contract`、三版方案）+ 组织方资源/单价/排期合同 + 参数域定义 + 约束文档。
- 输出：`/app/output/result.json`（字段以 `output_contract` 为最高优先）+ 三版评审表 + 裁决矩阵 + 成本/排期/域校验表。

评测：安装后由官方 DeepSeek Harness 在 3 个固定案例运行（64 请求 / 900 秒 / 16384 token），与基础 Agent 对照。本包不含预制答案。

## 3. 工作流

1. **需求侧抽取**：方案逐步骤抽 `{需要什么, 数量/规格, 何时需要, 依赖哪步}`，逐条编号。
2. **供给侧核对**：每条需求 vs 约束文档，三态判定 + 文档定位。设备型号匹配？货期 vs 需要日期？样本量 vs 来源量？容差有 SOP 依据？
3. **伦理与安全**：审批缺失 = **硬阻断**，任何版本都不放行。
4. **逐版本判定** + **参数域校验** + **真实成本/排期算术**。
5. **三版横向裁决**：输出 `verdict_matrix.csv`，给 `recommended_version` 与引用具体数字的依据。

## 4. 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `domain_check.py` | `python3 scripts/domain_check.py domains.json plan_P1.json plan_P2.json plan_P3.json` | `domain_check.csv`（越界给回退值） |
| `plan_cost.py` | `python3 scripts/plan_cost.py contracts.json plan_P*.json` | `cost_sheet.csv`、`schedule.csv`、`counts.json` |
| `version_review_diff.py` | `python3 scripts/version_review_diff.py feasibility_P1.csv feasibility_P2.csv feasibility_P3.csv --domain domain_check.csv --cost cost_sheet.csv --schedule schedule.csv` | `verdict_matrix.csv`、`verdict_matrix.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

全部 UTF-8 Python3 标准库。工期取**关键路径**（拓扑排序），不是各步时长相加。

### 裁决优先级（可复算，非主观）

`硬阻断数 → 参数域违规数 → 缺口+未知数 → 总成本`，逐级比较。实测样例中 P3 虽工期最短（4h），但因伦理批件缺失（硬阻断）+ 温度越界被判 `hold`，推荐 P1。

**防呆**：三版 verdict 完全雷同时脚本告警并退出码 1，提示复查是否真的逐版独立核对。

## 5. 契约速览

`result.json` = `output_contract` 全部字段（原样）+ `case_id`（原样）+ `scenario_type: prospective_planning` + `disclaimer` + `requirements` / `constraint_check` / `verdict` / `version_reviews[3]` / `verdict_matrix_file` / `recommended_version` / `recommendation_basis` / `booking_conflicts` / `param_tolerance_check` / `safety_ethics` / `reconciliation` / `gaps` / `uncertainty_notes`。

`status ∈ success|partial|failed`；缺失、异常、无法解释如实说明；partial 时已完成部分完整可交；**不编造**。

## 6. 异常速查

| 情况 | 处置 |
|---|---|
| 约束文档缺失 | 该类 `unknown` + `needs_human_review` |
| 约束相互冲突 | 并列记录，保守判定 |
| 组织方未给单价/排期合同 | 不臆造报价，`unit_price=null` + partial |
| 参数越界无合法回退 | 该版本标 `invalid`，剔出推荐 |
| 伦理/安全审批缺失 | 硬阻断，任何版本都不放行 |
| 预算不足 | 硬阻断项优先，落盘 partial |
| contract 与本文件冲突 | 以 `case.json` 的 `output_contract` 为准 |

## 7. 边界与声明

所有判定基于组织方给定的**前瞻性合同推演**，不代表真实实验室条件、供应商报价、安全审批或已测响应。本 Skill 不代替安全与伦理审查，只输出待确认项。

## 8. 复用与版本

`domains.json` / `contracts.json` / `feasibility_*.csv` 换成自己的项目数据即可复用；`version_review_diff.py` 可迁移到任何多方案横向评审场景（供应商比选、技术路线选型）。

第 5 期定制：新增 §1.1 本期形态、Step 5 三版横向裁决，捆绑 4 个脚本（其中 `version_review_diff.py` 为本题专属新写）。自查清单见 SKILL.md §6（10 条）。