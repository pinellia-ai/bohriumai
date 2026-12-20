# SUBMISSION — 实验方案可行性评估（challenge-2e2c5820）

## 好任务

实验方案纸面上都通得过，能不能开工取决于设备排期、材料货期、样本来源、人时、审批——这些约束分散在设备清单、采购记录、SOP、审批表单里，没人逐条对上就开工，返工和停等是常态。通用 Agent 只评「技术上是否合理」、把「方案没写」默认成「方案满足」、时间成本靠感觉。本题要求逐条核对并给出可开工判定，是评审送审前的刚需自查。

## 好作品

`SKILL.md` + 4 个纯标准库脚本（Python3，无第三方依赖）：

- **七类约束逐条核对**：需求侧抽取 → 供给侧（satisfied / gap / unknown 三态+文档定位）→ 伦理安全（缺审批=硬阻断，任何版本不放行）。
- **三版独立评审**（P1/P2/P3 各走一遍，不套用结论）：`version_review_diff.py` 出 `verdict_matrix.csv/json`（版本×七类三态计数、硬阻断、域违规、成本、工期、推荐），三版判定雷同会告警——防「评一版抄两版」。
- **真实算术与对账**：`plan_cost.py` 从合同算成本/关键路径；`reconcile.py` 断言总计=明细和，v4 落 `reconciliation.json` 对账三件套（artifacts/sources/evidence），空输入退 1 落 blocked 不虚报。
- **域校验**：`domain_check.py` 逐参数判 in_domain，越界计入该版硬缺口并给回退值。
- **确定性落盘**：全部脚本支持 `--out-dir`，产物落 `/app/output/` 绝对路径。

## 好效果

**实际做过的验证**（演示材料由 `scripts/make_demo.py` 生成：自造三版可行性
评审 CSV + 同方案族的域校验/成本/排期交叉证据，非官方基准分数，可一键复现）：

- **三版横向裁决有实质区分**（verdict_matrix.csv 九列三态计数+四项硬数字）：
  P1 = **ready**（hard=0 gaps=0 unk=0 domain_fail=0 cost=1652.0）；
  P2 = **hold**（hard=1「65C 高温无 SOP 覆盖」+ gaps=6 + unknown=2 +
  domain_fail=3）；P3 = **conditional**（hard=0 gaps=0 unknown=3「菌种来源
  待确认」）。recommended=P1，依据引用具体数字（hard_blocks=0,
  domain_violations=0, gaps+unknown=0, cost=1652.0）。
- **域违规与硬阻断联动**：domain_check 的 3 FAIL（65C>42 / 96h>72 / "C" 非法）
  全部计入 P2 硬缺口；安全审批缺（hard_block=true）直接 hold，不放行。
- **三版判定雷同探针**：同一 CSV 传三遍 → WARN「all versions have identical
  verdicts」提示逐版独立复核（防模板复制假评审）。
- **对账器正反例**：counts 三方小计 vs total 对账 ALL PASS（4 checks rc=0）；
  篡改 total → 1 FAIL all_pass=false rc=1；空输入/缺文件 EMPTY_INPUT blocked
  也落 reconciliation.json（artifacts/sources/evidence 三件套）rc=1。
- 相比通用 Agent：每条判定有文档定位（doc_loc 列）、三态判定不把「没写」当
  「满足」、硬阻断不放行、推荐依据引用具体数字。
- 诚实边界：前瞻性推演不写成已核实事实；约束文档缺失按 unknown+
  needs_human_review 处理；演示材料为自造样例。
