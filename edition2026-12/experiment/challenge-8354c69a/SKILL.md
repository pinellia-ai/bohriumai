---
name: experiment-result-trend-anomaly-attribution-audit
description: |
  实验结果解释与异常分析 Skill（组织方修订口径：真实实验结果输入——197 条原始弯曲
  traces + 原始样本 workbook/MATLAB、新 5-split/2-estimator Iris 计算实验、Cefixime
  12-sheet workbook + 全文论文；不编造湿实验测量/原因/重复数；源单位/方法/阈值歧义保留）。
  三器流水线：趋势与异常判定可复算审计（幅度/σ 偏离脚本复算、正常波动不得当异常、
  全量扫描漏报检出）、排除式归因与证据强度审计（候选≥2、证据回链真实数据行/日志、
  编造测量值/重复数检出、相关≠因果）、复核步骤可执行性审计（拒绝空话、具体对象+步骤+
  分辨力回链假设矩阵、开放假设全覆盖、源歧义保留登记）。
---

# Experiment Result Trend-Anomaly-Attribution Audit — 实验结果解释与异常分析 Skill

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

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §5 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订（本题权威口径，题面末尾「Concrete actual experimental result inputs」段）**：
   - 输入是**真实实验结果**：197 条原始弯曲 traces + 原始样本 workbook/MATLAB；显式新 5-split/2-estimator Iris 计算实验；显式替代 Cefixime 主 12-sheet workbook + 全文论文；
   - **不编造湿实验测量/原因/重复数**（no fabricated wet measurements/cause/replicates）——证据引用值必须等于原始行真值；归因候选须有证据回链；声称重复数须与原始数据行数对账；
   - **源单位/方法/阈值歧义保留**（source units/method/threshold ambiguities retained）——歧义逐条登记处置口径，不得静默假定；
   - Original16 LLM Judge 不变。
4. **事实依据**：实际输入文件（workbook/MATLAB/论文全文）是事实依据；读实际文件而不是从标签假设内容；不编造数据、运行结果、软件状态。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（台账 CSV/审计 JSON + result.json）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。三器脚本化批处理（σ/幅度/对账全自动），模型只做趋势判读与归因裁决。
8. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

四问闭环：**趋势**（方向+幅度+对照+数据定位，不是读数复述）→ **异常**（判定标准前置+偏离量化+正常波动区分）→ **归因**（排除式候选清单，证据强度分级，不是单猜机理）→ **下一步**（可执行复核动作+分辨力说明+后续实验建议）。

**适用**：读数/曲线/图谱/设备日志的结果解释；计算实验（如 Iris 分裂/估计器对比）的指标解释；workbook 多 sheet 数据的结果核验。
**不适用**（题面边界）：不覆盖整个实验方案设计领域；不做湿实验操作本身；不替代专家对因果的最终裁决。

失败模式全防：趋势写成读数复述、正常波动当异常、异常归错样本/批次、单猜机理无排除过程、复核步骤写「检查数据质量」式空话、编造测量值/日志/重复数、静默假定源歧义口径。

## 2. 输入识别（Step 0 续）

1. 读 `/input/case.json`：output_contract、case_id、`readings`（sample/batch/timepoint/metric/value/unit/row_id）、`device_logs`（log_id/device/date/entry）、`source_ambiguities`（单位/方法/阈值歧义）、实验方案与判读标准（如有）。
2. 读 task.md 与随附 workbook/MATLAB/论文文件；**读实际文件**。
3. **真实输入归一化（本期必需，先于一切判读）**：输入常是 workbook（xlsx 多 sheet）、MATLAB 导出、CSV、自由格式 traces，而非现成 readings JSON。运行：
   ```bash
   python3 "$SKILL_DIR/scripts/input_normalize.py" --inputs /input/ --out /app/work/case_normalized.json
   ```
   - 自动探测形态：CSV/文本表格（表头含 sample/batch/metric/value 等）→ readings；device/date/entry 表 → device_logs；xlsx 多 sheet（zip+xml 直读，无需 openpyxl）逐 sheet 判定 readings 或 logs；自由文本 traces 逐行抽数值行；JSON 直通或拍平；.mat 有 scipy 则用之否则按文本行。
   - 多源同 key（sample/batch/timepoint/metric）值冲突 → 自动登记 `source_ambiguities[kind=value_conflict]`，不静默取舍；case.json 已有歧义合并去重。
   - 退出码 0=解析出 readings/logs；1=无可解析数据（仍落盘 blocked JSON，unparsed_files 逐文件登记原因）。
   - 之后三器一律用 `--case /app/work/case_normalized.json`（而非 /input/case.json），审计器的 readings/device_logs/source_ambiguities 与真实文件对齐。
4. 建立**正常范围基线**：对照/历史数据/方案判读标准——异常判定的锚。无基线时显式降级声明（degraded+degradation_note），异常判定降级为描述性，不得静默用自造阈值。
5. 数据 digest 锁定版本。

## 3. 三器流水线（全部捆绑脚本真实执行，纯 Python3 标准库）

### Step 1 趋势与异常 — `scripts/trend_anomaly_recompute_audit.py`（T1–T6 / A1–A6）

```bash
python3 "$SKILL_DIR/scripts/trend_anomaly_recompute_audit.py" --case /input/case.json \
  --interpretation /app/work/interpretation.json --out /app/output/
```

- **基线前置（A1）**：source 非空；normal_range 或显式降级声明；判定方法受控（control_limit/sigma/baseline_range/protocol_threshold）。
- **T2 趋势三要素**：direction 受控（increase/decrease/flat/non_monotonic）+magnitude 非空+对照或条件限定——读数罗列不算趋势。
- **T3 数据定位回链**：data_loc.reading_ids 逐条命中原始读数四元组（sample/batch/timepoint/metric），幻影行检出。
- **T4 幅度复算**：percent_change 由脚本按 data_loc 声明序列首末点复算（相对容差 2%），自报≠复算阻断。
- **T5 方向-数据一致**：increase 但复算为负/decrease 但复算为正 → 阻断；flat 但变化>5% → recovery 确认平台期口径。
- **T6 拟合方式**：声称拐点/平台期须给 fit_method。
- **A2 异常定位回链**：异常点四元组必须是真实原始行——**归错样本/批次检出**。
- **A3 报告值==原始值**：不得改值后判异常（编造测量阻断）。
- **A4 偏离度复算**：sigma 法按同批同指标群（排除该点自身）脚本复算 z=|v-mean|/sd；control_limit/baseline_range 法按上下限复算超限幅度；自报≠复算阻断。
- **A5 正常波动不得当异常**：阈值内点标 true_anomaly 阻断；超阈值点标 normal_fluctuation 阻断（漏判）。
- **A6 真异常须确认依据**：confirmation_basis 非空（对照/同批其余正常等排除正常波动的证据）。
- **全量扫描漏报检出**：脚本按批+指标全群扫描，超阈值点未登记 anomalies → anomaly_unreported 阻断。
- 产物：trend_ledger.csv + anomaly_register.csv + trend_anomaly_summary.json。

### Step 2 排除式归因 — `scripts/attribution_evidence_audit.py`（E1–E8）

```bash
python3 "$SKILL_DIR/scripts/attribution_evidence_audit.py" --case /input/case.json \
  --attribution /app/work/attribution.json --out /app/output/
```

- **E1 候选≥2**：单猜机理（只有 1 个候选）阻断；hypothesis_id 唯一。
- **E2 三态证据**：status 受控（excluded/possible/needs_review）；排除须排除证据；可能/待复核须支持证据或证据缺口说明。
- **E3 证据回链真实数据/日志**：kind 受控（reading_row/device_log/batch_record/protocol_clause/control_group/literature）；reading_row 定位四元组命中原始行且**引用值==原始真值**（编造湿实验测量检出）；device_log 定位 log_id 命中且**日志解读词面大部分在日志原文**（编造日志内容检出）；其余类型 locator 非空；claim 非空。
- **E4 证据强度分级**：strong/moderate/weak 受控；排除结论但 weak → recovery 人工确认充分性。
- **E5 相关≠因果**：confirmed_cause 须有排除竞争假设过程（exclusion_evidence 非空）+因果机理说明；仅时序共现不得确认因果。
- **E6 归因到具体样本/批次须有证据定位**。
- **E7 排除过程存在**：候选全部保留且零排除证据/零证据缺口说明 → 排除式归因未执行，阻断。
- **E8 重复数对账**：claimed_replicates 须等于该样品原始数据行数（**不编造重复数**）。
- 产物：hypothesis_matrix.csv（候选×状态×强度×证据数）+ evidence_ledger.csv（逐证据回链）+ attribution_summary.json。

### Step 3 复核步骤与后续实验 — `scripts/next_step_executability_audit.py`（X1–X8）

```bash
python3 "$SKILL_DIR/scripts/next_step_executability_audit.py" --case /input/case.json \
  --attribution /app/work/attribution.json --steps /app/work/next_steps.json --out /app/output/
```

- **X1 拒绝空话**：「检查数据质量」「进一步分析」「优化实验」等泛化短语正则检出阻断；kind 受控（recheck_data/recheck_log/remeasure/add_control/add_replicate/adjust_parameter/expert_confirm）。
- **X2 具体对象**：target 须有样品/文件/字段/设备/日志/指标至少一项，且样品/日志/指标真实在语料（幻影对象检出）。
- **X3 具体步骤**：procedure 非空（第二人可执行）。
- **X4 分辨力回链**：distinguishes 逐条命中假设矩阵 hypothesis_id；**每个 possible/needs_review 开放假设至少一个动作能区分（X6 全覆盖）**。
- **X5 成本量级**：估算标 cost_is_estimate（未标 → recovery）。
- **X7 后续实验**：addresses_gap 针对证据缺口；调参须 range+basis；add_replicates>0 且 existing_n 与原始行数对账（不编造现有重复数）；expected_resolution 非空。
- **X8 源歧义保留**：case.source_ambiguities 逐条登记 handling；silently_assumed=true 阻断；漏登记阻断（修订：单位/方法/阈值歧义保留）。
- 产物：next_step_ledger.csv + followup_register.csv + next_step_summary.json。

**三器退出码分层**：0=全部通过；1=有阻断或空输入；2=输入不可用（JSON 坏/NaN/文件缺失）；3=能力不可用。blocking_issues>0 时 result.json 不得声称解释完成，status=partial 并列出阻断项。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），**先跑 input_normalize 归一化真实输入**，落盘最小 result.json（partial）。
2. 基线登记（对照/历史/方案标准；无基线显式降级）；数据 digest。
3. 趋势判读（方向+幅度+对照+定位）+异常识别（标准前置+偏离量化）→ 写 interpretation.json → 跑器 1（--case 归一化 JSON），阻断修复后重跑。
4. 归因候选清单（≥2）逐个证据排除/保留 → 写 attribution.json → 跑器 2。证据 locator 一律四元组 `[sample,batch,timepoint,metric]` 且 value 字段引用原始行真值。
5. 复核动作（对象+步骤+分辨力）+后续实验（缺口+参数范围）+源歧义登记（含归一化器新登记的 value_conflict）→ 写 next_steps.json（字段名 `steps`）→ 跑器 3。
6. 汇总 result.json（§5），四问各有结论或如实 no_data；status 按三器结果诚实定级。
7. 自查清单（§7）逐项过，落盘 /app/output/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "result_interpretation",
  "status": "success | partial | failed",
  "data_digest": "<脚本对原始读数重算的 SHA256>",
  "baseline": {"source": "对照组+方案判读标准", "method": "sigma", "sigma_threshold": 3.0, "normal_range": {"metric": "OD600", "min": 0.1, "max": 0.9}, "degraded": false},
  "trends": [{"trend_id": "TR1", "direction": "increase", "magnitude": "+420%", "percent_change": 420.0, "comparison": "相对 t0 基线", "data_loc": {"reading_ids": [["S01", "B1", "t0", "OD600"], ["S01", "B1", "t24", "OD600"]]}, "statement": "..."}],
  "anomalies": [{"anomaly_id": "AN1", "sample": "S03", "batch": "B2", "timepoint": "t24", "metric": "OD600", "value": 1.85, "deviation_sigma": 6.476, "verdict": "true_anomaly", "confirmation_basis": "同批对照群..."}],
  "attribution": [{"hypothesis_id": "H1", "hypothesis": "加样失误", "status": "possible", "evidence_strength": "moderate", "support_evidence": [{"kind": "device_log", "locator": "LOG01", "claim": "..."}], "exclusion_evidence": [], "confirmed_cause": false}],
  "next_steps": [{"step_id": "X1", "kind": "remeasure", "action": "S03 留样重测...", "target": {"sample": "S03"}, "procedure": "...", "distinguishes": ["H1", "H3"], "cost_estimate": "半天", "cost_is_estimate": true}],
  "followup_experiments": [{"followup_id": "F1", "addresses_gap": "...", "change": {"parameter": "...", "range": "...", "basis": "..."}, "expected_resolution": "..."}],
  "source_ambiguities": [{"ambiguity_id": "AMB1", "handling": "保留两种口径登记，不静默假定"}],
  "gaps": [], "uncertainty_notes": ["异常判定阈值为登记口径非源方案规定，须专家确认"], "changes": []
}
```

硬性要求：四问齐备或如实 no_data；趋势幅度/σ 偏离脚本可复算；归因排除式+证据回链+不编造测量/重复数；复核可执行+分辨力+开放假设全覆盖；源歧义保留登记；无基线显式降级。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 无基线/判读标准 | degraded=true+degradation_note，异常判定降级描述性 | 0（降级声明） |
| 对照群不足/零方差 | σ 偏离 recovery 降级人工确认 | recovery |
| 日志缺失 | 归因受限如实声明，只列数据侧证据 | evidence_gap |
| 异常定位不到原始行 | 阻断（归错样本/批次嫌疑） | 1 |
| 源单位/方法/阈值歧义 | 逐条登记 handling，不静默假定 | 1 若漏登记 |
| 计算实验指标（Iris 类） | 同口径：分裂/估计器配置留痕，指标复算 | 同上 |
| 空数据/坏 JSON/缺失文件 | EMPTY_INPUT/INPUT_UNUSABLE 分层 | 1/2 |
| 预算不足 | 趋势+异常识别优先，归因其次，partial 落盘 | partial |
| 无法解释的结果 | uncertainty_notes 如实，不掩盖 | — |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] **真实输入已跑 input_normalize**（workbook/MATLAB/CSV/traces → 归一化 JSON）？value_conflict 歧义已登记？
3. [ ] 基线来源登记？无基线显式降级？判定方法受控？
4. [ ] 趋势三要素（方向/幅度/对照）齐？幅度脚本复算一致？非读数复述？
5. [ ] 趋势/异常定位回链真实原始行？报告值==原始值？
6. [ ] σ 偏离/超限幅度脚本复算一致？正常波动未当异常？超阈值未漏判？
7. [ ] 全量扫描漏报=0？真异常有确认依据？
8. [ ] 归因候选≥2？三态各有证据？排除式过程存在？
9. [ ] 证据回链真实数据行/日志？引用值==原始真值（不编造测量）？日志解读有原文锚？
10. [ ] 相关≠因果（confirmed_cause 须排除过程+机理说明）？
11. [ ] 重复数与原始行数对账（不编造）？
12. [ ] 复核动作无空话？具体对象+步骤+分辨力回链？开放假设全覆盖？
13. [ ] 后续实验针对缺口？调参有范围依据？existing_n 对账？
14. [ ] 源歧义逐条保留登记（含 value_conflict）？未静默假定？
15. [ ] 三器退出码与 status 诚实对应？产物落 /app/output/？跨重复运行字节一致？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：三器批处理（24 读数演示集三器合计 <1 秒），模型只做判读与裁决。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示数据 p5/data/demo_8354c69a/，模拟 96 孔板 OD600 生长曲线，非真实湿实验测量，非正式案例答案）**：
- 正例三器全 PASS：趋势异常 `readings=24 trends=1 anomalies=2 method=sigma missed_scan=0 blocking=0`（S03 z=6.476 真异常、S05 z=0.299 正常波动）；归因 `hypotheses=3 excluded=1 evidence=6 blocking=0`；步骤 `steps=3 followups=2 open_h=2 covered=2 ambiguities=2/2 blocking=0`。合计 **9 个对账产物**。
- 坏例全检出退 1：趋势异常侧 blocking=6（幅度 99≠复算、幻影行 S99/B9、报告值 1.90≠原始 1.85、正常波动 0.299σ 判真异常、真异常无确认依据、全量扫描漏报 S06/B1/t24 3.175σ 未登记）；独立方法坏例 anomaly_method_unknown 检出；归因侧 blocking=9（编造测量值 2.5≠1.85、幻影读数行、幻影日志 LOG99、排除无证据、可能无支持、因果过度声称+机理缺失、重复数 5≠实际行数、归因对象无证据）；步骤侧 blocking=15（空话「检查数据质量」、无对象、幻影样品 S99/日志 LOG99、分辨力回链幻影 H99、步骤缺失、开放假设 H3 无动作、后续无缺口、调参无范围依据、existing_n 9≠4、预期分辨缺失、歧义静默假定+handling 缺失+AMB2 漏登记）。
- 空输入×3 退 1（**并落最小产物**：`status=blocked`+`EMPTY_INPUT` blocking + 输入哈希 + 零值 evidence，不虚报成功）；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：9 产物 SHA256 完全一致。
- 实测驱动修复 3 处：① 趋势幅度复算口径——原按 timepoint 排序首末点，多时间点混排时首末点不确定 → 改按 data_loc 声明序列顺序取首末（演示同步改为单样品轨迹口径，批均值背景另行给出）；② σ peer 群口径对齐——演示初稿用 t24 同时间点群而审计器用同批同指标全群（排除自身），z 值不符 → 演示生成器改为与审计器完全一致的过滤口径（经验：**复算类判据的演示数据必须与审计器同口径生成，口径差异本身就是缺陷**）；③ 坏例埋点隔离——未知判定方法会让 σ 分支与全量扫描整体跳过，掩盖其他埋点 → 方法坏例独立成文件；漏报埋点原用极端值（群 σ 被拉大自掩蔽 z<3）→ 改低方差群+中度偏离点（z=3.175>3 触发）。经验：**极端值在全群 σ 口径下自掩蔽，漏报判据测试须用低方差群+中度偏离**。
v3 对账三件套已下沉脚本（agent 无需手填）：三审计器 summary 自动含 `artifacts`（同目录产物绝对路径映射，排除 summary 自身）+ `sources`（输入与 artifacts 的 SHA256）+ `evidence`（计数/分布等同源统计）。组装 result.json 时合并进顶层即可（§附）。

## 9. 边界声明

- 本 Skill 解释**已提供的实验结果数据**，不做湿实验操作、不编造测量/原因/重复数。
- 异常判定阈值须登记来源（方案/对照/显式声明口径）；无基线降级为描述性，不静默自造阈值。
- 归因为**候选清单+证据强度**，不是最终因果裁决；confirmed_cause 须排除过程，最终确认须专家复核。
- σ 法假设近似正态/同群可比；偏态分布/小样本群须人工确认（recovery 提示）。
- 源单位/方法/阈值歧义保留登记，不静默假定口径。证据核验为词面锚定+数值复算（非深层语义），日志解读须人工确认。
- 演示数据为模拟读数，非真实湿实验测量；正式运行以 /input/case.json 与随附 workbook/MATLAB/论文为准。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
