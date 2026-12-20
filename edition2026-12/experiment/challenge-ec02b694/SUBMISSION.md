# SUBMISSION — challenge-ec02b694 实验参数优化建议

## 好任务

科研人员设计实验时要在相互牵制的量之间做取舍：温度提上去转化率好看，副产物和能耗一起上来；采样点密结论更稳，机时和试剂成本翻倍；单参数最优，放进设备量程、材料耐温、安全阈值的联合约束就不可执行。现有 AI 工具在此场景的失败很有规律：参数建议写成泛泛经验清单、与任务设备材料对不上；只盯一个响应指标忽略成本预算；推荐值越界不作提示；搜索策略没有收敛依据；过程不可复核。

判断这类任务做没做对，不看参数表多长，而看三件事：**建议参数是否落在真实可行域内、每条权衡是否有响应指标与成本口径支撑、整条建议链路能否被他人按记录复跑**。这三件事都可以机器核验，正是本 Skill 的全部设计目标。

## 好作品

**用法**（四脚本流水线，全部纯 Python3 标准库，无第三方依赖）：

```
# 1. 有限域网格枚举 + 联合可行筛选（核心证据）
python3 "$SKILL_DIR/scripts/grid_feasible.py" domains.json constraints.json --out /app/output/grid_search.csv
# 2. 三版候选域内校验（越界给最近合法回退值）
python3 "$SKILL_DIR/scripts/domain_check.py" domains.json plan_P1.json plan_P2.json plan_P3.json --out-dir /app/output/
# 3. 真实算术成本 + 关键路径排期（单价只读组织方合同）
python3 "$SKILL_DIR/scripts/plan_cost.py" contracts.json plan_P*.json --out-dir /app/output/
# 4. 对账断言：成本总计=明细和
python3 "$SKILL_DIR/scripts/reconcile.py" /app/output/counts.json --out-dir /app/output/
```

**输入**：domains.json（有限参数域：enum 或 min/max/step）、constraints.json（联合约束，须来自材料或组织方合同）、contracts.json（组织方 prospective 单价/机时合同，只读）、三版 plan_*.json。
**输出**：grid_search.csv（逐组合可行判定）、grid_summary.json（可行/总数计数）、domain_check.csv、cost_sheet.csv、schedule.csv（关键路径）、counts.json、reconciliation.csv+json、result.json。

**核心设计**：
- **三版候选**（组织方修订口径）：P1 保守（域内中位、最大安全裕度）/ P2 基准（判优最优）/ P3 进取（贴近约束边界，写明牺牲的裕度与回退判据）；
- **真实枚举**：域内组合逐条过联合约束（linear/expr/bound 三型），越界组合计数登记；网格超 5000 组按 step 粗化并记口径，不静默抽样；
- **成本真实算术**：line_cost = qty × unit_price（单价来自合同 source_ref 可溯），总计=明细和由 reconcile 断言；排期取关键路径而非简单相加；
- **诚实声明**：scenario_type=prospective_planning，响应值标 `predicted_not_measured`，不冒充实测，规划≠真实实验室/报价/审批。

**异常处理**：零可行组合退 1（须放宽约束或扩域，交人决策）；约束引用未知变量判 NOT_APPLICABLE 而非违反；reconcile 无可核断言（EMPTY_INPUT）退 1 落 blocked 最小产物，不虚报通过；缺文件/坏 JSON 如实报 INPUT_UNUSABLE。产物统一 `--out-dir /app/output/` 确定性落盘。

**v4 对账三件套**：reconciliation.json 自带 `artifacts`（产物绝对路径映射）/ `sources`（输入与产物 SHA256）/ `evidence`（checks/fails/empty_input），评测方不看文件即可对账。

## 好效果

**本地实测**（演示材料由 `scripts/make_demo.py` 生成——自造 4 参数域
temp/ph/rpm/hours + 3 条约束，明示非正式案例答案，可一键复现）：

- **网格枚举 648 组合**（6×6×6×3）全 in_domain → joint_feasible=270（41.7%）；
  逐约束违反计数 C2×324（pH 窗口 6.0–7.0）/ C1×108（材料耐温 40degC），
  每个不可行组合给出违反的约束 id（grid_search.csv 逐行可对账）。
- **domain_check 越界检出**：P3 temp=60 > 上限 45 → FAIL 并给域内回退值
  45.0（above_max）；ph=6.5 PASS。
- **成本与对账**：plan_cost 出 cost_sheet/schedule/counts；reconcile
  ALL PASS（总计=明细和）；对 total≠sum(parts) 的篡改退 1；
  空 counts/坏 JSON/缺文件退 1 落 blocked 产物（不虚报 ALL PASS）。
- 跨哈希种子（PYTHONHASHSEED=1 vs 999）全部产物字节一致。
- 秒级运行，不占模型请求预算。

**对照说明**：以上为本地演示数据的可复现验证；平台 3 个固定案例的正式对照由组织方 Harness 运行，本文件不虚构平台评分。

**边界（诚实声明，属「好效果」的失败与限制部分）**：规划场景不是真实实验室/
供应商报价/安全审批，响应值是模型外推非实测；expr 求值用受限 eval（仅算术
比较，无内建函数）；约束必须来自材料或组织方合同，脚本不自造约束。
