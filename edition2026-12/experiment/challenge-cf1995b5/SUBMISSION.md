# SUBMISSION — 实验方案生成与优化（challenge-cf1995b5）

## 好任务

实验方案是科研执行的第一张图纸。通用 Agent 生成的方案常常「读起来像教科书目录」：变量只有名字没有操作定义，对照只有空白组，参数不写量程单位，成本工期靠感觉。实验人员无法据此排期，也无法判断哪一步失败该改什么。本题要求把研究目标变成**能排期、能报价、能被同行评审**的方案，并给出依据和风险——这是每个课题组每周都在发生、却很少有工具稳定做好的高频任务。

## 好作品

`SKILL.md` + 4 个纯标准库脚本（Python3，无第三方依赖）：

- **七步流水线**：目标形式化（假设/变量/来源）→ 对照与判读 → 三版本候选方案（P1 保守 / P2 基准 / P3 进取，差异有目的设计）→ 参数域校验 → 真实算术成本与关键路径排期 → 风险与确认项 → 汇总交付。
- **真实算术与对账**：`plan_cost.py` 从组织方合同单价逐行算成本（`line_cost = qty × unit_price`），按依赖拓扑排序算关键路径工期（不是各步相加）；`reconcile.py` 断言总计=明细和，空输入退 1 落 blocked 产物不虚报。
- **域校验**：`domain_check.py` 逐参数判 in_domain，越界给域内最近回退值。
- **版本差异表**：`plan_diff.py` 逐要素 diff 三版本，无差异告警（防止换汤不换药）。
- **确定性落盘**：全部脚本支持 `--out-dir`，产物落 `/app/output/` 绝对路径。
- 对账三件套：`reconciliation.json` 含 artifacts（产物绝对路径+SHA256）/ sources / evidence。

## 好效果

**实际做过的验证**（演示材料由 `make_demo.py` 生成：自造合同单价表 + 三版方案
P1 合规 / P2 超域+缺价 / P3 依赖缺失，非官方基准分数，可一键复现）：

- **域校验 12 参数 3 FAIL 全检出并给回退值**：P2 温度 65C>42C 上限 → 回退 42.0
  （above_max）；P2 培养时长 96h>72h → 回退 72.0（above_max）；P2 操作员
  "C" 非法（枚举 {A,B}）→ 回退 A（non_numeric）。P1 五步 7 参数全 PASS。
- **成本对账逐行可复算**：P1 小计 1652.0 / P2 310.0 / P3 0.0，GRAND_TOTAL
  1962.0 CNY，每行带 qty×unit_price=line_cost 与 contract.json#prices/xxx
  的 source_ref；P2 的「专用诱导剂」引用合同外价格 → MISSING_PRICE 显式登记
  （不编造单价）；P3 引用不存在的 step99 → unknown_dep_99_in_1 登记，不崩。
- **排期关键路径**：P1 五步拓扑排序 3 个关键节点，总工期正确累计；
  plan_diff 三版 28 要素 23 处差异，版本唯一性校验通过。
- **对账器正反例**：counts 三方小计 vs total 对账 ALL PASS（4 checks，
  rc=0）；篡改 total 1962→2000 → 1 FAIL，all_pass=false，rc=1；空输入
  EMPTY_INPUT blocked 也落 reconciliation.json（artifacts/sources/evidence）。
- 相比通用 Agent：变量带操作定义与允许域、每假设≥1 对照、参数逐条过域校验、成本可复算、工期来自关键路径、每个数字有 source_ref。
- 诚实边界：规划情景不冒充真实报价/审批/已测响应；缺合同单价时 MISSING_PRICE
  登记 + gaps，不编造；演示材料是自造样例，非官方案例。
