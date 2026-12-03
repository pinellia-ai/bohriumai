# experiment-result-trend-anomaly-attribution-audit — 实验结果解释与异常分析（波尔产品周赛第 5 期 · experiment 赛道 · challenge-8354c69a）

版本：edition2026-12 v1（2026-12-03）。历史最高分基线 67.67（attempt 92509，2026-11-20，零脚本文字框架）→ 本期按**组织方修订「Concrete actual experimental result inputs」**改造为三器可复算流水线。

## 1. 用途与组织方修订口径（权威）

四问闭环（趋势/异常/归因/下一步），对真实实验结果输入完成**趋势与异常可复算 → 排除式归因证据回链 → 复核步骤可执行性**三段审计。

题面末尾内嵌修订段（原文）：

> ## Concrete actual experimental result inputs
> Actual experimental-result interpretation:197rawbendingtraces+originalsampleworkbook/MATLAB; explicitnew5split/2estimatorIriscomputationalexperiment; explicitalternativeCefiximeprimary12sheetworkbook+fullpaper. Original16LLMJudge, no fabricatedwetmeasurements/cause/replicates, sourceunits/method/thresholdambiguities retained.

落点解读（逐条对应脚本判据）：

| 修订条款 | 本 Skill 落实 | 核验器 |
|---|---|---|
| 真实实验结果输入（197 弯曲 traces/workbook/MATLAB/Iris 计算实验/Cefixime 12-sheet+论文） | readings 四元组定位+device_logs 回链；读实际文件不从标签假设 | T3/A2/E3 |
| **no fabricated wet measurements** | 证据引用值==原始行真值；异常报告值==原始值；改值判异常阻断 | A3/E3 |
| **no fabricated cause** | 归因候选≥2+三态证据+排除过程；因果声称须排除竞争假设+机理说明；日志解读词面锚 | E1/E2/E5/E7 |
| **no fabricated replicates** | claimed_replicates/existing_n 与原始数据行数对账 | E8/X7 |
| **source units/method/threshold ambiguities retained** | case.source_ambiguities 逐条登记 handling；silently_assumed 阻断；漏登记阻断 | X8 |
| Original16 LLM Judge unchanged | 四问输出契约齐备，解释可复核 | 三器共同 |

## 2. 与历史基线的差异（失分点诊断 → 逐条改造）

基线 SKILL.md 5486 字节 + README 2482 字节，**零脚本**：「异常检测脚本化（阈值/σ）」「归因矩阵批处理」是文字承诺无脚本；「趋势三要素」「排除式」「可执行」全靠模型自觉无核验器。基线对修订三项硬边界（不编造测量/原因/重复数、源歧义保留）均无判据。

| # | 基线病灶 | 本期改造 |
|---|---|---|
| 1 | 趋势幅度无复算（读数复述风险） | percent_change 脚本按 data_loc 首末点复算；方向-数据符号一致核验 |
| 2 | 趋势/异常定位无回链 | reading_ids 四元组逐条命中原始行，幻影行/归错样本批次检出 |
| 3 | σ 偏离「几倍σ」自报 | 同批同指标群（排除自身）脚本复算 z，自报≠复算阻断 |
| 4 | 正常波动当异常无防护 | 阈值内标 true_anomaly 阻断；超阈值标 normal_fluctuation 阻断 |
| 5 | 异常漏报无扫描 | 全量扫描批+指标群，超阈值未登记检出 |
| 6 | 归因「排除式」无核验 | 候选≥2+三态证据+排除过程存在性；单猜机理阻断 |
| 7 | 证据无回链（编造测量/日志风险） | reading_row 值==原始真值；device_log 解读词面锚>50%；幻影定位检出 |
| 8 | 相关当因果无防护 | confirmed_cause 须排除证据+机理说明 |
| 9 | 重复数编造无对账 | claimed_replicates/existing_n==原始行数 |
| 10 | 复核「可执行」无核验 | 空话正则检出+具体对象真实+procedure 非空+分辨力回链假设矩阵 |
| 11 | 开放假设无动作覆盖 | possible/needs_review 假设全覆盖核验 |
| 12 | 后续实验无缺口针对 | addresses_gap+调参 range/basis+expected_resolution |
| 13 | 源歧义静默假定 | 逐条登记 handling；silently_assumed/漏登记阻断 |
| 14 | 无确定性保证 | sorted() 遍历；跨哈希种子 9 产物 SHA256 一致（实测） |

## 3. 触发语句示例

- 「这批实验数据说明什么趋势、哪个点真异常、可能因为什么、下一步复核什么」
- 「结果解释：异常判定标准前置，归因排除式，复核步骤要第二个人能执行」
- 「OD 读数/弯曲 traces/Iris 指标解释 + 证据回链 + 不编造测量」

## 4. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id/readings/device_logs/source_ambiguities） | /input/case.json | contract 缺失→SKILL §5 兜底+uncertainty |
| task.md 与 workbook/MATLAB/论文文件 | /input/ | 读实际文件，不从标签假设内容 |
| interpretation.json | Agent 产出（/app/work/） | 空输入→退 1 |
| attribution.json | Agent 产出 | 同上 |
| next_steps.json | Agent 产出 | 同上 |

无基线/判读标准 → degraded=true+degradation_note，异常判定降级描述性（不静默自造阈值）。

## 5. 调用步骤

1. Step 0 读契约与输入；基线登记；数据 digest；落盘最小 result.json（partial）。
2. 趋势判读+异常识别→interpretation.json→跑器 1，阻断修复重跑。
3. 归因候选（≥2）逐个证据排除/保留→attribution.json→跑器 2。
4. 复核动作+后续实验+源歧义登记→next_steps.json→跑器 3。
5. 汇总 result.json 四问齐备；status 诚实定级；自查清单逐项过。

## 6. 捆绑脚本用法表（全部已本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 判据 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/trend_anomaly_recompute_audit.py | 14638 | T1–T6/A1–A6：基线前置/趋势三要素/定位回链/幅度复算/方向一致/拟合声明/异常定位/值一致/σ 复算/正常波动区分/确认依据/全量扫描漏报 | `--case case.json --interpretation interpretation.json --out OUTDIR` | trend_ledger.csv + anomaly_register.csv + trend_anomaly_summary.json |
| scripts/attribution_evidence_audit.py | 11516 | E1–E8：候选≥2/三态证据/证据回链+值真值+日志词面锚/强度分级/相关≠因果/对象证据/排除过程/重复数对账 | `--case ... --attribution attribution.json --out OUTDIR` | hypothesis_matrix.csv + evidence_ledger.csv + attribution_summary.json |
| scripts/next_step_executability_audit.py | 10988 | X1–X8：拒绝空话/具体对象真实/步骤非空/分辨力回链/成本估算标注/开放假设全覆盖/后续缺口+调参范围+existing_n 对账/源歧义保留 | `--case ... --attribution ... --steps next_steps.json --out OUTDIR` | next_step_ledger.csv + followup_register.csv + next_step_summary.json |

退出码分层（三器一致）：**0**=全部通过；**1**=有阻断或空输入；**2**=输入不可用（JSON 坏/NaN/文件缺失）；**3**=能力不可用。blocking_issues>0 时 result.json 不得声称 success。

## 7. 判定枚举表

- 趋势方向：increase / decrease / flat / non_monotonic
- 异常判定方法：control_limit / sigma / baseline_range / protocol_threshold
- 异常判定：true_anomaly / normal_fluctuation / borderline / undetermined
- 归因状态：excluded / possible / needs_review；证据强度：strong / moderate / weak
- 证据类型：reading_row / device_log / batch_record / protocol_clause / control_group / literature
- 复核动作：recheck_data / recheck_log / remeasure / add_control / add_replicate / adjust_parameter / expert_confirm

## 8. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：模拟 96 孔板 OD600 生长曲线——24 读数（2 批 B1/B2 × 6 样品 S01–S06 × 2 时间点 t0/t24）；B2 S03 t24=1.85 真异常（同批同指标群排除自身 z=6.476>3σ，移液器 P2 校准超期日志 LOG01 支持）；B2 S05 t24=0.58 正常波动（z=0.299<3σ）；B1 S01 轨迹 t0=0.10→t24=0.52（+420% 脚本复算）；3 日志+2 源歧义（单位口径/阈值口径）；归因 3 候选（H1 加样失误 possible/H2 仪器漂移 excluded/H3 污染 needs_review）；复核 3 动作+后续 2 实验。

| 测试 | 结果 |
|---|---|
| 正例器 1 | readings=24 trends=1 anomalies=2 method=sigma missed_scan=0 blocking=0 |
| 正例器 2 | hypotheses=3 excluded=1 evidence=6 blocking=0 |
| 正例器 3 | steps=3 followups=2 open_h=2 covered=2 ambiguities=2/2 blocking=0 |
| 坏例趋势异常侧 | blocking=6 退 1：幅度 99≠复算、幻影行、值 1.90≠1.85、0.299σ 判真异常、确认依据空、漏报 S06/B1/t24 3.175σ |
| 坏例方法侧（独立文件） | anomaly_method_unknown:' eyeball' 检出退 1 |
| 坏例归因侧 | blocking=9 退 1：编造测量 2.5≠1.85、幻影行、幻影日志 LOG99、排除无证据、可能无支持、因果过度声称、机理缺失、重复数 5≠实际、对象无证据 |
| 坏例步骤侧 | blocking=15 退 1：空话、无对象、幻影 S99/LOG99、幻影 H99、步骤空、H3 无动作、后续无缺口、调参无范围、existing_n 9≠4、分辨缺失、歧义静默假定+handling 空+AMB2 漏登记 |
| 空输入×3 | 退 1（EMPTY_INPUT 如实） |
| NaN JSON / 缺失文件 | 退 2（INPUT_UNUSABLE 分层） |
| 跨哈希种子 1 vs 999 | 9 产物 SHA256 完全一致 |

坏例埋点一律按 sample/hypothesis_id/step_id 字典定位，不硬编码索引。

## 9. 实测驱动缺陷修复清单（3 处）

1. **趋势幅度复算口径**：原按 timepoint 字符串排序取首末点，多时间点混排时首末不确定 → 改按 data_loc 声明序列顺序取首末；演示同步改为单样品轨迹口径（批均值背景在 statement 另行给出）。经验：**复算判据的输入序列口径须显式声明，不依赖隐式排序**。
2. **σ peer 群口径对齐**：演示初稿用 t24 同时间点群而审计器用同批同指标全群（排除自身四元组），z 值不符（0.387 vs 0.299）→ 演示生成器改为与审计器完全一致的过滤口径。经验：**复算类判据的演示数据必须与审计器同口径生成，口径差异本身就是缺陷**。
3. **坏例埋点隔离与自掩蔽**：未知判定方法会让 σ 分支与全量扫描整体跳过，掩盖其他埋点 → 方法坏例独立成文件；漏报埋点原用极端值 5.0/2.60（群 σ 被拉大，z<3 自掩蔽不触发）→ 改低方差群（B1 全群 0.50）+中度偏离点 0.62（z=3.175>3 触发）。经验：**极端值在全群 σ 口径下自掩蔽，漏报判据测试须用低方差群+中度偏离**。

## 10. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / data_digest / baseline（source/method/threshold/normal_range/degraded）/ trends（方向+幅度+percent_change+对照+data_loc）/ anomalies（四元组定位+原始值+偏离+verdict+确认依据）/ attribution（候选≥2+三态+证据回链+强度+confirmed_cause 约束）/ next_steps（kind+对象+procedure+distinguishes+成本估算）/ followup_experiments（缺口+改动+范围依据+分辨）/ source_ambiguities（逐条 handling）/ gaps / uncertainty_notes / changes。

## 11. 异常速查

| 情况 | 处置 |
|---|---|
| 无基线 | degraded+note，降级描述性 |
| 对照群不足/零方差 | recovery 人工确认 |
| 日志缺失 | evidence_gap 如实，只列数据侧证据 |
| 异常定位不到原始行 | 阻断（归错样本/批次） |
| 源歧义 | 逐条登记 handling，不静默假定 |
| 空数据/坏 JSON | 退 1/退 2 分层 |
| 预算不足 | 趋势+异常优先 partial |

## 12. 复用与生态

- 三器纯标准库（json/csv/re/os/math），无第三方依赖；可独立用于任何「读数+日志+基线」的结果解释审计。
- σ 复算器/全量扫描漏报检出可复用于 QC 异常筛查；证据回链核验可复用于任何归因类报告质检。
- 演示生成器 p5/data/demo_8354c69a/make_demo.py 可复现正反例（明示模拟数据）。
- 台账 CSV（趋势/异常/假设矩阵/证据/步骤/后续）可直接给实验复核人工执行。

## 13. 边界声明

不做湿实验操作、不编造测量/原因/重复数；异常阈值须登记来源，无基线降级描述性；归因为候选清单+证据强度非最终因果裁决，confirmed_cause 须排除过程且最终确认须专家复核；σ 法假设近似正态/同群可比，偏态/小样本须人工确认；源单位/方法/阈值歧义保留登记不静默假定；证据核验为词面锚定+数值复算非深层语义；演示数据为模拟读数，正式运行以 /input/case.json 与随附 workbook/MATLAB/论文为准。

## 14. 版本与维护

- edition2026-12 v1：三器流水线+9 对账产物+修订三项硬边界（不编造测量/原因/重复数、源歧义保留）。
- 维护：判定枚举/空话模式/证据类型扩展时须同步三器与 README；实测记录以可复算输出为准。
