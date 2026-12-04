# multi-doc-comparison-gate-attribution-audit — 多文档比较与整合（波尔产品周赛第 5 期 · reading 赛道 · challenge-95061011）

版本：edition2026-12 v1（2026-12-03）。历史最高分基线 68.33（attempt 92445，2026-11-20，SKILL+README 零脚本）→ 本期按**组织方修订 v2（Concrete input interface）**改造为三器可复算流水线。

## 1. 用途与组织方修订 v2 口径（权威，覆盖题面泛化描述）

把「各写各的摘要」变成同一套字段下的逐格对照，四问（对得齐/填得准/说得清/查得回）全部机器验收。

题面末尾内嵌修订段（原文）：

> ## Concrete input interface (organizer revision v2)
> Read /input/comparison-workorder.json and all supplied corpus documents. Build a common-field comparison matrix with exact source_document_id and paragraph_id, then test comparability of task, metric, units, material, pollutant and budget before quantitative synthesis. A single-paper summary does not satisfy multi-document comparison. Retain all noncomparable and unreported conditions; do not pool unlike datasets or dyes.
> The public example remains synthetic. Real papers, concrete target values, hidden expected readings and formal claims are supplied only during evaluation, never during Skill authoring. Original public scoring remains unchanged.

落点解读（逐条对应脚本判据）：

| 修订 v2 条款 | 本 Skill 落实 | 核验器 |
|---|---|---|
| 读 comparison-workorder.json + 全部语料 | 工单是权威接口：document_ids/required_field_ids/condition_field_map/required_pairs/hard_bounds 逐项落实 | M1/C1/A1 |
| common-field 矩阵 exact source_document_id + paragraph_id | 每格定位命中真实语料（幻影文档/段落阻断）；字段在统一 schema | M3/M4 |
| 量化综合前六维可比性检验（task/metric/units/material/pollutant/budget） | 六维条件逐篇登记；判定脚本重抽复算；synthesis 成员两两 comparable 准入 | C1/C2/C5 |
| 单篇摘要不满足多文档比较 | 引用文档≥2 篇+工单论文集全覆盖 | M1 |
| 保留全部不可比/未报告条件 | retained_noncomparable 全覆盖；未报告显式登记不填假值；报告计数=重抽 | C4/M5/A8 |
| 不得合并不同数据集/染料 | synthesis members 的 material/pollutant 值集合>1 阻断 | C6 |
| 公开示例保持合成；真实论文仅评测期提供 | 演示为合成模拟论文；不预制正式答案 | 边界声明 |

## 2. 与历史基线的差异（失分点诊断 → 逐条改造）

基线 SKILL.md + README **零脚本**：「对得齐/填得准/说得清/查得回」四问全是文字承诺；matrix/comparable_subsets/consistency 全为自报字段，无与真实语料比对；无六维可比性闸门（修订 v2 新增硬口径）；无量化综合准入核验；无单篇硬约束；无不可比保留核验。

| # | 基线病灶 | 本期改造 |
|---|---|---|
| 1 | matrix 自报 locator+quote 无回链 | M3 exact 定位命中真实语料；M6 quote 逐字；M7 value 真实在段（张冠李戴/编造检出） |
| 2 | 字段「统一定义」无核验 | M4 每格字段须在 field_schema；工单比较维度全覆盖 |
| 3 | 口径「随值记录」无核验 | M8 unit/dataset/metric 按 schema 必填+allowed_units 受控 |
| 4 | 未报告「不填 0」无核验 | M5 空值须标未报告；unreported 填假值阻断 |
| 5 | 无多文档硬约束（修订 v2） | M1 单篇摘要阻断+工单论文集全覆盖 |
| 6 | 可比子集「判定有依据」无重抽 | C1 六维条件逐篇登记；C2 判定脚本六维重抽复算（自报≠复算阻断） |
| 7 | 无量化综合 BEFORE 闸门（修订 v2 核心） | C5 synthesis 成员两两 comparable 准入；不可比进入综合阻断 |
| 8 | 无「不同数据集/染料不合并」判据 | C6 material/pollutant 值集合>1 阻断 |
| 9 | 综合值自报无复算 | C7 pooled_mean/range/delta/rank 从准入成员真实指标格复算 |
| 10 | 不可比「显式标注」无保留核验 | C4 retained_noncomparable 全覆盖；A8 报告计数=重抽 |
| 11 | 冲突归因「四类之一」无证据核验 | A3 冲突必须归因；A4 两边真实定位+quote 逐字；A5 差异点值真实在源 |
| 12 | 一致判定无共同证据 | A6 consistent 须 shared_evidence（空口一致阻断） |
| 13 | 报告结论可脱离出处 | A8 每条 finding refs 回链真实矩阵格/一致性判定 |
| 14 | 无确定性保证 | 集合遍历 sorted()；跨哈希种子 6 产物 SHA256 一致（实测） |

## 3. 触发语句示例

- 「把这 5 篇论文落到同一套字段做比较表，每格要能回到原文段落，量化合并前先检验条件可比性」
- 「多文档比较：六维条件对齐（任务/指标/单位/材料/污染物/预算），不可比的保留不剔除，不同染料不合并」
- 「comparison-workorder 执行 + 矩阵逐格回链 + 冲突归因到样本/方法/条件/指标」

## 4. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id） | /input/case.json | contract 缺失→SKILL §5 兜底+uncertainty 登记 |
| **comparison-workorder.json（修订 v2 权威接口）** | /input/ | 工单缺失→题面四问兜底+口径降级声明 |
| 全部语料文档（paragraphs 唯一事实源） | /input/ | 读真实文件；PDF 解析失败换路径+置信度登记 |
| field_schema.json | Agent 定义（先于抽取） | 空 schema→M4 阻断 |
| matrix/comparability/synthesis/consistency/report | Agent 产出（/app/work/） | 空输入→退 1 如实 |

## 5. 调用步骤

1. Step 0 读契约+工单+全部语料；落盘最小 result.json（partial）。
2. 定义统一字段表（先于抽取）；逐篇抽取六维条件格+指标格（quote 真实截取、value assert 在段、未报告显式）→ 跑器 1。
3. 六维可比性判定（脚本重抽口径）；量化综合仅准入 comparable 子集（综合值脚本复算）→ 跑器 2。
4. 一致性逐对判定+冲突归因（四类+两边真实定位+差异点值）；报告结论回链 → 跑器 3。
5. 汇总 result.json，status 按三器诚实定级；自查清单逐项过。

## 6. 捆绑脚本用法表（全部已本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 判据 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/matrix_provenance_audit.py | 9432 | M1–M8：多文档硬约束+工单论文集覆盖/格唯一/exact 定位命中/字段在 schema/未报告不填假值/quote 逐字/value 真实在段/口径随值+allowed_units | `--workorder comparison-workorder.json --corpus corpus.json --schema field_schema.json --matrix matrix.json --out OUTDIR` | matrix_provenance.csv + matrix_provenance_summary.json |
| scripts/comparability_gate_audit.py | 12582 | C1–C8：六维条件全覆盖/判定重抽复算/不可比须解释/不可比全部保留/量化综合准入闸门/不同数据集染料不合并/综合值复算（mean/range/delta/rank）/gate_basis | `--workorder ... --corpus ... --matrix ... --comparability comparability.json --synthesis synthesis.json --out OUTDIR` | comparability_gate.csv + comparability_gate_summary.json |
| scripts/conflict_attribution_audit.py | 11019 | A1–A8：逐对全覆盖/判定受控/冲突必须归因/归因两边真实定位+逐字/差异点值在源/一致须共同证据/不可比对限定口径/报告回链+不可比未报告计数对账 | `--corpus ... --matrix ... --comparability ... --consistency consistency.json --report integration_report.json --out OUTDIR` | conflict_attribution.csv + conflict_attribution_summary.json |

退出码分层（三器一致）：**0**=全部通过；**1**=有阻断或空输入；**2**=输入不可用（JSON 坏/NaN/文件缺失）。blocking_issues>0 时 result.json 不得声称 success。

## 7. 判定枚举表

- 六维条件（修订 v2）：task / metric / units / material / pollutant / budget
- 可比性判定：comparable / noncomparable / unreported（脚本六维重抽：全同→comparable；有未报告维→unreported；有差异维→noncomparable）
- 一致性判定：consistent / partial / conflict
- 归因四类：sample / method / condition / metric
- 不可比对限定口径：within_condition / qualitative_only
- 综合类型：pooled_mean / pooled_range / rank / delta / qualitative_only
- 未报告标记：未报告 / not_reported / nr / n/a / unreported（显式登记+理由，不填假值）
- 审计状态：pass / blocked；result.status：success / partial / failed

## 8. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：**合成模拟论文**（光催化降解染料废水，4 篇 dA/dB/dC/dD）——dA/dB 同条件（TiO2 P25/亚甲基蓝/120 min/降解率%）可比；dC 染料不同（ZnO/罗丹明B）不可比；dD 预算未报告。28 格矩阵（六维条件格×4 篇+指标格×4 篇），每格 quote 由脚本从段落真实截取、value assert 在段；可比性判定脚本六维重抽生成；pooled_mean=90.3 从 dA/dB 准入子集真实复算；冲突归因引两边 p1/p2 真实定位+差异点值（92.5/88.1/亚甲基蓝/罗丹明B/120 min/未报告）。

| 测试 | 结果 |
|---|---|
| 正例器 1 | cells=28 matched=27 unreported=1 docs=4/4 fields=7 blocking=0 |
| 正例器 2 | pairs=6 matched=6 comparable=1 retained=5/5 syntheses=2 blocking=0 |
| 正例器 3 | pairs=6 matched=6 findings=3 noncomparable=5 unreported=1 blocking=0 |
| 坏例矩阵侧 | blocking=4 退 1：幻影段落 dA/p99、引文非逐字、工单论文 dC/dD 未进矩阵 |
| 坏例闸门侧 | blocking=12 退 1：不可比未保留×4、dA/dC 自报 comparable≠重抽 noncomparable、reason_dims 不符、note 缺失、准入违规 dA/dC、合并不同染料/材料、综合值 99.9≠93.9、gate_basis 缺失 |
| 坏例归因侧 | blocking=4 退 1：冲突无归因、归因幻影定位 dB/p99、报告结论无回链、不可比计数 0≠4 |
| 单篇硬约束 | 仅 dA 格→single_document_not_comparison 退 1 |
| 空输入×3 | 退 1（EMPTY_INPUT 如实） |
| NaN JSON / 缺失文件 | 退 2（INPUT_UNUSABLE 分层） |
| 跨哈希种子 1 vs 999 | 6 产物 SHA256 完全一致 |

坏例埋点一律按 document_id/field_id/pair 字典定位；M 坏例隔离为 matrix_bad.json（C/A 用完整矩阵），避免删格掩盖闸门/归因埋点。

## 9. 实测驱动缺陷修复清单（2 处）

1. **演示 p1 段 units 口径缺失**：原段落「指标：降解率。」无「%」文本，cond_units 值「%」不在段 assert 失败 → 段落补「单位 %」使六维条件值全部真实在段。**判据有效修数据不放宽判据**——值必须在标注段落真实存在是修订 v2「填得准」的硬口径。
2. **M 坏例删格掩盖 C/A 埋点**：原直接删 dC/dD 格写回 matrix.json，致 C 器 12 条 condition_dim_missing 先触发，掩盖可比性自报不符/准入违规/合并染料/综合值虚报埋点 → M 坏例隔离为 matrix_bad.json，C/A 器用完整 matrix.json，隔离后 C 器 12 项、A 器 4 项判据全检出。经验沿用：**坏例埋点须隔离，避免其他判据分支整体跳过掩盖目标埋点**。

## 10. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / workorder_applied（hard_bounds_honored）/ field_schema / matrix（逐格 exact 定位+value+quote+口径）/ matrix_provenance / comparability（pairs+retained_noncomparable+gate）/ synthesis（准入+复算值+gate_basis）/ consistency（归因四类+两边定位+差异点）/ conflict_attribution / integration_report（findings refs+不可比/未报告计数）/ audit_results（三器）/ gaps / uncertainty_notes / changes。

## 11. 异常速查

| 情况 | 处置 |
|---|---|
| 工单缺失 | 题面四问兜底+口径降级声明 |
| 论文缺失/字段不可读 | gaps 登记，不做无依据比较 |
| 未报告 | 显式 unreported+理由，不填假值 |
| 口径不明 | uncertain+uncertainty_notes |
| 幻影定位/引文改写/值不在段 | 阻断，修数据不放宽判据 |
| 六维缺维 | 补抽或显式 unreported |
| 可比性自报≠重抽 | 以脚本六维重抽为准 |
| 不可比被剔除 | 全部保留登记 |
| 不可比进入量化综合 | 降为 qualitative_only |
| 不同数据集/染料合并 | 拆分或仅定性 |
| 冲突无法归因 | uncertainty 如实，不硬归因 |
| 空矩阵/坏 JSON/缺失文件 | 退 1/退 2 分层 |
| 预算不足 | 字段表+核心矩阵先行 partial |

## 12. 复用与生态

- 三器纯标准库（json/csv/re/os/math），无第三方依赖，Python3 直接运行；可独立用于任何「工单+语料+矩阵+可比性+归因+报告」的多文档比较审计。
- 口径外置：condition_field_map（六维→字段映射）/required_field_ids/required_pairs/allowed_units 全在工单与 schema 声明，换研究问题不改脚本。
- 演示生成器 p5/data/demo_95061011/make_demo.py 可复现正反例（quote 真实截取+value assert 在段+判定脚本重抽生成，明示合成材料）。
- 对账产物 CSV 可直接给下游人工复核；schema/data/rules 分离支持增量加入新论文复算（题面方向5）。

## 13. 边界声明

核验取值回链/可比性口径/归因证据的文件事实，不裁决论文科学结论正确性；六维比对为词面口径，单位换算须显式登记后才视为同口径（不自动换算，保守判不可比）；数值容差 1e-6 相对；公开示例保持合成（修订 v2），真实论文/目标值/隐藏期望读数仅评测期提供，不预制正式答案；语料段落文本是唯一事实源，PDF 解析失败换路径+置信度登记不虚构段落。

## 14. 版本与维护

- edition2026-12 v1：三器流水线+6 对账产物+修订 v2 硬口径（工单权威接口/exact 定位/六维 BEFORE 闸门/单篇不满足/不可比未报告全保留/不同数据集染料不合并/公开示例合成）。
- 维护：六维枚举（DIMS）/归因四类（ATTRIB_CLASSES）/综合类型（SYNTH_KINDS）扩展时须同步三器与 README；实测记录以可复算输出为准。
