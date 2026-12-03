---
name: feasibility-assessor
description: |
  实验方案可行性评估 Skill。纸面通过≠能开工：设备到位与排期、材料货期、样本来源与量、
  人时占用、参数容差依据、异常处置、伦理与安全审批——分散在方案文档/设备清单/采购记录/
  SOP/审批表单里的约束逐条对上。输出可开工判定：每条约束 已满足/缺口/未知 + 开工建议。
---

# Feasibility Assessor — 实验方案可行性评估 Skill

## 1. 用途与适用范围

把"纸面通得过"变成"能不能开工"：七类约束逐条核对——设备（到位/排期）、材料（货期）、样本（来源/量）、人时、参数容差（依据）、异常处置、伦理安全审批。约束分散在多文档 → 逐文档抽取逐条对上。

### 1.1 本期形态（edition 2026-12 组织方修订，优先级高于通用流程）

本期案例是 **source-grounded `versioned_feasibility_review`**：不是评一份方案，而是**对每案 3 个版本化候选方案（P1/P2/P3）分别评审并横向比较**。六条硬约束逐条落实：

| 组织方约束 | 落实动作 | 产物 |
|---|---|---|
| actual scientific sources | 每条需求与供给判定带来源定位（文件+页/段/表） | `constraint_check.csv` 的 `doc_loc` 列 |
| organizer prospective resource/price/booking contracts | **只读**解析组织方资源清单、单价表、可预订时段，作为供给侧唯一事实 | `contracts_parsed.json` |
| **3 versioned candidate plans per case** | 三版各自独立走一遍七类核对，**不得只评一版再套用到另两版** | `feasibility_P1/P2/P3.csv` |
| finite parameter domains | 每版参数逐条过域校验，越界即硬缺口 | `domain_check.csv` |
| real arithmetic and required validation | 成本/工期/机时/人时用脚本从合同真实算，总计=明细和 | `cost_sheet.csv`、`schedule.csv`、`reconciliation.csv` |
| planning ≠ actual labs/quotes/approvals/measured responses | 顶层声明 `scenario_type: prospective_planning`；所有判定是"按合同推演"，不写成已核实事实 | result.json 声明 + disclaimer |

**横向裁决**：三版评审完必须给 `verdict_matrix`（版本 × 七类约束的三态矩阵）与 `recommended_version`，并写明"为什么推荐这版而不是另两版"——依据是硬阻断项数量、缺口补齐成本、参数域合规率的**可比较数字**，不是主观偏好。

**三版差异必须体现在评审判定上**：若三版 verdict 完全一致且缺口集合相同，说明没有真正逐版核对，须复查（`scripts/version_review_diff.py` 会告警）。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、方案文档、约束文档（设备清单/采购记录/SOP/审批表）。
2. 从方案抽取**需求侧清单**：要什么设备/材料/样本/人时/审批——逐条编号。

## 3. 工作流程

### Step 1 需求侧抽取
- 方案逐步骤抽：`{需要什么, 数量/规格, 何时需要, 依赖哪步}`。

### Step 2 供给侧核对（逐条对上）
- 每条需求 vs 约束文档：`{constraint_id, 需求, 供给(文档+位置), 状态: satisfied | gap | unknown}`。
- 具体核对：设备型号匹配？货期 vs 需要日期？样本量 vs 来源量？容差有 SOP 依据？

### Step 3 伦理与安全
- 动物/人体样本 → 审批状态核对（审批表单）；安全边界（危化品/生物安全等级）与 SOP 对照。
- 审批缺失 = 硬性阻断项（不改判"可以开工"）。

### Step 4 判定与建议（逐版本）
- 每版给 `可开工 | 有条件开工（列缺口+补齐路径） | 暂缓（硬阻断项）`；每条 gap 给补齐动作与责任人建议。
- **参数域校验**（本期必需）：`python3 scripts/domain_check.py domains.json plan_P1.json plan_P2.json plan_P3.json` → `domain_check.csv`；任一越界即计入该版硬缺口，给域内回退值。
- **真实算术**（本期必需）：`python3 scripts/plan_cost.py contracts.json plan_P*.json` → `cost_sheet.csv` / `schedule.csv` / `counts.json`；再 `python3 scripts/reconcile.py counts.json` 断言总计=明细和。工期取关键路径，不是各步相加。
- 排期合同冲突（设备时段已满、货期晚于需要日期）逐条登记 `booking_conflicts`，给改期与替代两条路径。

### Step 5 三版横向裁决（本期新增，不可跳过）
- `python3 scripts/version_review_diff.py feasibility_P1.csv feasibility_P2.csv feasibility_P3.csv` → `verdict_matrix.csv`，输出每版七类约束三态计数、硬阻断数、域违规数、总成本、总工期。
- 给 `recommended_version` + `recommendation_basis`（引用上表具体数字）。三版判定完全雷同则脚本告警，须复查是否真的逐版核对。
- 硬阻断项（伦理/安全审批缺失）**在任何版本都不放行**，不因某版成本低就推荐。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "feasibility_assessment",
  "status": "success | partial | failed",
  "requirements": [{"req_id":"r1","item":"低温离心机","spec":"4°C, 15000g","when":"步骤2","doc_loc":"方案步骤2"}],
  "constraint_check": [
    {"req_id":"r1","supply":{"doc":"设备清单 p2","item":"离心机 X 型 15000g"},"status":"satisfied"},
    {"req_id":"r2","item":"酶试剂 10mL","supply":{"doc":"采购记录","item":"已订，到货 3/15"},"status":"gap","impact":"步骤2顺延","mitigation":"先做步骤1"},
    {"req_id":"r5","item":"伦理批件","supply":null,"status":"unknown","hard_block":true}
  ],
  "scenario_type": "prospective_planning",
  "disclaimer": "本评审基于组织方给定的前瞻性资源/单价/排期合同推演，不代表真实实验室条件、供应商报价、安全审批或已测响应。",
  "verdict": {"level":"ready | conditional | hold","gaps_to_close":[{"item":"酶试剂","action":"等货期或改供应商"}]},
  "version_reviews": [
    {"version":"P1","level":"conditional","hard_blocks":0,"gaps":2,"domain_violations":0,
     "total_cost":0,"duration_h":0,"file":"feasibility_P1.csv"}
  ],
  "verdict_matrix_file": "verdict_matrix.csv",
  "recommended_version": "P2",
  "recommendation_basis": "引用 verdict_matrix 的硬阻断数/缺口数/域违规数/成本/工期具体数字",
  "booking_conflicts": [],
  "domain_check_file": "domain_check.csv",
  "reconciliation": {"checks":0,"all_pass":true},
  "param_tolerance_check": [{"param":"37±1°C","basis":"SOP-S12 有依据"}],
  "safety_ethics": {"approval_status":"unknown","blocked":true,"note":"审批表单未包含批件"},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：requirements 逐条编号核对（不漏项）；status 三态+文档定位；硬阻断项（伦理/安全）不改判；verdict 与缺口一致。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 约束文档缺失 | 该类 unknown + needs_human_review |
| 约束相互冲突 | 并列记录，保守判定 |
| 预算不足 | 硬阻断项（伦理/设备/材料）优先 |

## 6. 自查清单

1. [ ] 七类约束逐条核对？
2. [ ] 每条有文档定位？三态判定？
3. [ ] 硬阻断未放行（任何版本都不放行）？
4. [ ] gap 有补齐路径？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] **三版各自独立评审**（feasibility_P1/P2/P3.csv 都在）？判定有实质差异？
7. [ ] 参数域校验跑过？越界计入硬缺口并给回退值？
8. [ ] 成本总计=明细和（reconcile PASS）？工期来自关键路径？
9. [ ] recommended_version 的依据引用了 verdict_matrix 的具体数字？
10. [ ] scenario_type 与 disclaimer 已声明，判定未写成已核实事实？

## 7. 效率约束

预算 64 请求 / 900 秒。需求抽取先行；供给侧核对脚本辅助（文档关键词定位）；判定最后。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：数据/配置/日志/文献是事实依据；不编造数据、运行结果、软件状态。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（数据/图/代码文件 + result.json）。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：保留原始值、规则、结果、图表/代码和质量检查；每条结论带来源定位。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
