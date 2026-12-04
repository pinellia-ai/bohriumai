---
name: multi-doc-comparison-gate-attribution-audit
description: |
  多文档比较与整合 Skill（组织方修订 v2 口径：读 comparison-workorder.json +
  全部语料文档；common-field 比较矩阵带 exact source_document_id + paragraph_id；
  量化综合前先过 task/metric/units/material/pollutant/budget 六维可比性检验；
  单篇摘要不满足多文档比较；不可比/未报告条件全部保留；不同数据集/染料不得合并）。
  三器流水线：矩阵逐格回链审计（每格定位命中真实语料+引文逐字+取值真实在段+
  口径随值记录）、六维可比性闸门审计（判定从真实条件格重抽复算，量化综合准入
  逐对核验，综合值从准入子集复算）、冲突归因与整合报告对账（归因落到
  sample/method/condition/metric 四类且引两边真实定位+差异点值，报告结论回链
  矩阵格/一致性判定）。四问对得齐/填得准/说得清/查得回全部机器验收。
---

# Multi-doc Comparison Gate Attribution Audit — 多文档比较与整合 Skill

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §5 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订 v2（本题权威口径，覆盖题面泛化描述）**——题面末尾 `## Concrete input interface (organizer revision v2)`：
   - **读 `/input/comparison-workorder.json` 与全部语料文档**（Read comparison-workorder.json and all supplied corpus documents）——工单是输入接口的权威定义，不是可选参考；
   - **common-field 比较矩阵带 exact source_document_id 与 paragraph_id**——每格定位必须精确到文档+段落，且在真实语料中命中；
   - **量化综合前先检验六维可比性**（test comparability of task, metric, units, material, pollutant and budget BEFORE quantitative synthesis）——任何 pooled mean/合并排名/跨文档差值必须先过闸门；
   - **单篇摘要不满足多文档比较**（A single-paper summary does not satisfy multi-document comparison）——矩阵须覆盖≥2 篇且工单指定论文集全覆盖；
   - **保留全部不可比与未报告条件**（Retain all noncomparable and unreported conditions）——不静默剔除；
   - **不得合并不同数据集或染料**（do not pool unlike datasets or dyes）；
   - **公开示例保持合成**（The public example remains synthetic）——真实论文、具体目标值、隐藏期望读数与正式声称仅评测期提供，Skill 创作期不得预制答案；
   - Original public scoring unchanged。
4. **事实依据**：实际输入文件与原论文是事实依据；读真实文件而不是从标签假设内容；不依据错误的领域标签补造数据；不编造取值、引文、可比性判定。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（比较矩阵/可比性判定/一致性归因/整合报告 + 对账产物 + result.json）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。三器脚本化批处理（逐格回链/六维重抽/综合值复算全部脚本执行），模型只做字段定义推导与冲突裁决。
8. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

把「各写各的摘要」变成**同一套字段下的逐格对照**，四问全部机器验收：
- **对得齐**：字段先于抽取统一定义（field_schema），全表共用口径，同名不同口径显式拆分（M4）；
- **填得准**：每格取值来自标注论文的那一段（value 真实在段+quote 逐字），unit/dataset/metric 口径随值记录（M6/M7/M8）；
- **说得清**：冲突归因落到 sample/method/condition/metric 四类，每个归因引两边真实原文定位+差异点值（A3/A4/A5）；
- **查得回**：每格 exact source_document_id+paragraph_id 命中真实语料，报告结论回链矩阵格/一致性判定（M3/A8）。

**适用**：同一研究问题下 5-10 篇论文的共同字段抽取、方法与条件对齐、结论一致性与冲突解释、跨文档证据整合、比较结果复核与复用（题面五方向全覆盖，聚焦可机器核验骨架）。
**不适用**：论文精读结论生成、单篇摘要（修订 v2 明确不满足）、统计建模方法裁决、文献综述写作。

## 2. 输入识别（Step 0 续）

1. `ls /input/`：case.json、task.md、**comparison-workorder.json（修订 v2 权威接口）**、全部语料文档。
2. 读工单：research_question、document_ids（指定论文集）、required_field_ids（比较维度）、condition_field_map（六维→字段映射）、required_pairs（比较对）、hard_bounds。
3. 读语料：每篇文档的 paragraphs（paragraph_id+text）是**唯一事实源**——所有取值/引文/差异点必须真实在段。
4. 论文缺失或字段不可读：登记 gaps，不做无依据比较；未报告→显式 unreported（不填 0/均值假值）。
5. 六维条件（task/metric/units/material/pollutant/budget）逐篇登记，未报告维度显式标注。

## 3. 三器流水线（全部捆绑脚本真实执行，纯 Python3 标准库）

### Step 1 矩阵逐格回链 — `scripts/matrix_provenance_audit.py`（M1–M8）

```bash
python3 scripts/matrix_provenance_audit.py --workorder /input/comparison-workorder.json \
  --corpus /app/work/corpus.json --schema /app/work/field_schema.json \
  --matrix /app/work/matrix.json --out /app/output/
```

- **M1 多文档硬约束**：引用文档≥2 篇（单篇摘要阻断）；工单指定论文集全覆盖（漏篇检出）。
- **M2 格唯一性**：同篇同字段同段重复登记检出。
- **M3 exact 定位命中**：(source_document_id, paragraph_id) 必须在真实语料命中；幻影文档/幻影段落阻断。
- **M4 字段在 schema**：对得齐——各写各的字段（不在统一定义）阻断。
- **M5 未报告不填假值**：unreported 显式登记+理由；空值须标未报告。
- **M6 quote 逐字回链**：引文须为该段逐字子串（norm 空白），改写事实检出。
- **M7 value 真实在段**：取值须真实出现在标注段落（词面或数值容差 1e-6）；张冠李戴/编造检出。
- **M8 口径随值记录**：unit/dataset/metric 按 schema 要求必填；allowed_units 受控。
- 工单比较维度全覆盖（required_field_ids 漏维度检出）。
- 产物：`matrix_provenance.csv`（逐格回链）+ `matrix_provenance_summary.json`。

### Step 2 六维可比性闸门 — `scripts/comparability_gate_audit.py`（C1–C8）

```bash
python3 scripts/comparability_gate_audit.py --workorder /input/comparison-workorder.json \
  --corpus /app/work/corpus.json --matrix /app/work/matrix.json \
  --comparability /app/work/comparability.json --synthesis /app/work/synthesis.json --out /app/output/
```

- **C1 六维条件全覆盖**：每篇文档 task/metric/units/material/pollutant/budget 六维都要有格（从真实矩阵格重抽，非自报）；缺维阻断。
- **C2 判定复算**：逐对可比性 verdict 由脚本六维重抽复算（全同=comparable；有未报告维=unreported；有差异维=noncomparable）；自报≠复算阻断；工单 required_pairs 全覆盖。
- **C3 不可比须解释**：reason_dims 与复算差异维一致+note 非空（说得清）。
- **C4 不可比/未报告全部保留**：retained_noncomparable 须覆盖全部不可比对，静默剔除阻断（修订 v2）。
- **C5 量化综合准入**：synthesis 每项成员两两必须 comparable；不可比/未报告对进入量化综合阻断（修订 v2 BEFORE 闸门）；qualitative_only 不受限但须登记。
- **C6 不同数据集/染料不得合并**：members 的 material/pollutant 值集合>1 即阻断（do not pool unlike datasets or dyes）。
- **C7 综合值复算**：pooled_mean/pooled_range/delta/rank 从准入成员真实指标格重抽复算（容差 1e-6）；自报≠复算阻断。
- **C8 准入依据**：gate_basis 非空（指向 comparability 判定）。
- 产物：`comparability_gate.csv`（逐对 claimed vs recount+差异维）+ `comparability_gate_summary.json`。

### Step 3 冲突归因与报告对账 — `scripts/conflict_attribution_audit.py`（A1–A8）

```bash
python3 scripts/conflict_attribution_audit.py --corpus /app/work/corpus.json \
  --matrix /app/work/matrix.json --comparability /app/work/comparability.json \
  --consistency /app/work/consistency.json --report /app/work/integration_report.json --out /app/output/
```

- **A1 逐对全覆盖**：可比对须有一致性判定（漏判检出）。
- **A2 判定受控**：consistent/partial/conflict。
- **A3 冲突必须归因**：conflict/partial 无归因阻断（不许无归因硬判）。
- **A4 归因引两边真实定位**：evidence_a/b 的 (document_id, paragraph_id) 命中语料+quote 逐字；归因两边须对应判定对两篇（张冠李戴检出）。
- **A5 差异点值真实在源**：diff_value_a/b 非空且真实出现在对应段落（可核查的解释）。
- **A6 一致须有共同证据**：consistent 无 shared_evidence 阻断（空口一致）。
- **A7 不可比对限定口径**：scope ∈ within_condition/qualitative_only（不硬比）。
- **A8 报告回链**：每条 finding 须 refs 指向真实矩阵格/一致性判定（结论脱离出处阻断）；不可比/未报告计数与脚本重抽一致（修订 v2 Retain all）。
- 归因受控四类：sample/method/condition/metric。
- 产物：`conflict_attribution.csv`（逐对判定+归因数+口径）+ `conflict_attribution_summary.json`。

**三器退出码分层**：0=全部通过；1=有阻断或空输入；2=输入不可用（JSON 坏/NaN/文件缺失）。blocking_issues>0 时 result.json 不得声称比较完成，status=partial 并列出阻断项。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），落盘最小 result.json（partial）。
2. 读工单+全部语料；定义统一字段表（field_schema：field_id/定义口径/取值规则/允许值单位/口径必填项）——**先于抽取**。
3. 逐篇抽取六维条件格+指标格 → 写 matrix.json（每格 source_document_id/paragraph_id/value/quote/unit/dataset/metric；quote 从段落真实截取；未报告显式登记）→ 跑 Step 1 回链审计，阻断修复后重跑。
4. 六维可比性判定（脚本重抽口径生成，不手判）→ 写 comparability.json（pairs+reason_dims+note+retained_noncomparable）→ 量化综合仅准入 comparable 子集，综合值脚本复算 → 写 synthesis.json → 跑 Step 2 闸门审计。
5. 结论一致性逐对判定+冲突归因（四类，引两边真实定位+差异点值）→ 写 consistency.json；整合报告每条结论回链矩阵格/判定 → 写 integration_report.json → 跑 Step 3 归因审计。
6. 汇总 result.json（§5），status 按三器结果诚实定级；uncertainty_notes 登记口径不明与无法归因项。
7. 自查清单（§7）逐项过，落盘 /app/output/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "multi_doc_comparison",
  "status": "success | partial | failed",
  "workorder_applied": {"workorder_id": "<原样>", "document_ids": ["..."], "hard_bounds_honored": true},
  "field_schema": [{"field_id": "f_degradation", "name": "降解率", "rule": "结果段主指标", "allowed_units": ["%"]}],
  "matrix": [{"source_document_id": "dA", "field_id": "f_degradation", "paragraph_id": "p2", "value": "92.5", "unit": "%", "dataset": "MB-2024", "metric": "降解率", "quote": "..."}],
  "matrix_provenance": "matrix_provenance.csv",
  "comparability": {"pairs": [{"doc_a": "dA", "doc_b": "dB", "verdict": "comparable", "recount": "comparable"}], "retained_noncomparable": ["..."], "gate": "comparability_gate.csv"},
  "synthesis": [{"synthesis_id": "SYN1", "kind": "pooled_mean", "members": ["dA", "dB"], "value": 90.3, "recount": 90.3, "gate_basis": "..."}],
  "consistency": [{"doc_a": "dA", "doc_b": "dB", "verdict": "partial", "attributions": [{"class": "sample", "evidence_a": {"document_id": "dA", "paragraph_id": "p2"}, "diff_value_a": "92.5"}]}],
  "conflict_attribution": "conflict_attribution.csv",
  "integration_report": {"findings": [{"finding_id": "F1", "refs": ["..."]}], "noncomparable_retained_count": 5, "unreported_cells_count": 1},
  "audit_results": {"matrix_provenance": "pass", "comparability_gate": "pass", "conflict_attribution": "pass"},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：三器对账全部 pass 才可 status=success；每格 exact 定位+逐字引文+真实取值；量化综合先过六维闸门；不可比/未报告全部保留；不同数据集/染料不合并；归因四类+两边真实定位；报告结论不脱离出处；不预制正式答案（公开示例合成）。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 工单缺失 | 按题面四问兜底字段+uncertainty 声明口径降级 | 1 / partial |
| 论文缺失/字段不可读 | gaps 登记，不做无依据比较 | partial |
| 未报告 | 显式 unreported+理由，不填 0/均值假值 | M5 阻断若填假值 |
| 口径不明 | uncertain 标注+uncertainty_notes | recovery |
| 幻影定位/引文改写/值不在段 | M3/M6/M7 阻断，修数据不放宽判据 | 1 |
| 六维条件缺维 | C1 阻断；补抽或显式 unreported | 1 |
| 可比性自报≠重抽 | C2 阻断；以脚本六维重抽为准 | 1 |
| 不可比对被静默剔除 | C4 阻断；全部保留登记 | 1 |
| 不可比进入量化综合 | C5 阻断（修订 v2 BEFORE 闸门）；降为 qualitative_only | 1 |
| 不同数据集/染料合并 | C6 阻断；拆分或仅定性 | 1 |
| 冲突无归因/归因幻影定位 | A3/A4 阻断；补真实两边定位+差异点 | 1 |
| 无法归因的冲突 | uncertainty 如实登记，不硬归因 | partial |
| 空矩阵/坏 JSON/缺失文件 | EMPTY_INPUT/INPUT_UNUSABLE 分层 | 1 / 2 |
| 预算不足 | 字段表+核心字段矩阵先行 partial | partial |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] 读了 comparison-workorder.json+全部语料？工单论文集/比较维度/比较对全覆盖？
3. [ ] 字段表先于抽取且口径统一？每格字段在 schema？
4. [ ] 每格 exact source_document_id+paragraph_id 命中真实语料？
5. [ ] quote 逐字？value 真实在段？unit/dataset/metric 随值记录？
6. [ ] 未报告显式登记不填假值？≥2 篇（单篇摘要不满足）？
7. [ ] 六维条件逐篇登记？可比性判定=脚本重抽复算？
8. [ ] 不可比/未报告全部保留？reason_dims+note 具体？
9. [ ] 量化综合先过闸门（成员两两 comparable）？不同数据集/染料未合并？
10. [ ] 综合值从准入子集复算一致？gate_basis 非空？
11. [ ] 冲突归因四类+两边真实定位+差异点值在源？一致有共同证据？
12. [ ] 不可比对限定 within_condition/qualitative_only？
13. [ ] 报告每条结论回链矩阵格/判定？不可比/未报告计数=重抽？
14. [ ] 三器退出码与 status 诚实对应？不预制正式答案？跨重复运行字节一致？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：三器批处理（4 篇 28 格演示集三器合计 <1 秒），模型只推导字段定义与裁决冲突，不逐格手填。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示数据 p5/data/demo_95061011/，合成模拟论文，明示非正式案例答案；修订 v2：真实论文仅评测期提供）**：
- 正例三器全 PASS：矩阵回链 `cells=28 matched=27 unreported=1 docs=4/4 fields=7 blocking=0`（dA/dB 同条件可比、dC 染料不同、dD 预算未报告；每格 quote 脚本真实截取+value assert 在段）；可比性闸门 `pairs=6 matched=6 comparable=1 retained=5/5 syntheses=2 blocking=0`（六维重抽判定与自报一致，pooled_mean=90.3 从 dA/dB 准入子集复算，dC 仅定性）；冲突归因 `pairs=6 matched=6 findings=3 noncomparable=5 unreported=1 blocking=0`（归因引两边真实定位+差异点值 92.5/88.1 在源）。合计 **6 个对账产物**。
- 坏例全检出退 1：矩阵侧 blocking=4（幻影段落 dA/p99、引文非逐字、工单论文 dC/dD 未进矩阵）；闸门侧 blocking=12（不可比未保留×4、dA/dC 自报 comparable≠重抽 noncomparable、reason_dims 不符、note 缺失、量化综合准入违规 dA/dC、合并不同染料/材料、综合值 99.9≠93.9、gate_basis 缺失）；归因侧 blocking=4（冲突无归因、归因幻影定位 dB/p99、报告结论无回链、不可比计数 0≠4）。
- 单篇硬约束：仅 dA 格 → single_document_not_comparison 检出退 1。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：6 产物 SHA256 完全一致。
- 实测驱动修复 2 处：① 演示 p1 段原无 units 口径文本（「指标：降解率。」）致 cond_units 值「%」不在段 assert 失败 → 段落补「单位 %」使六维条件值全部真实在段（**判据有效修数据不放宽判据**）；② M 坏例原直接删格写回 matrix.json，致 C 器条件格整体缺失（12 条 condition_dim_missing）掩盖可比性/准入/合并埋点 → M 坏例隔离为 matrix_bad.json，C/A 器用完整 matrix.json，隔离后 C 器 12 项、A 器 4 项判据全检出。

## 9. 边界声明

- 本 Skill 核验**取值回链/可比性口径/归因证据**的文件事实，不裁决论文科学结论本身的正确性；冲突归因是「差异来自哪类条件」的可核查解释，非最终科学裁决。
- 六维比对为**词面口径**（字符串相等）；单位换算（如 mg/L vs μg/L）须显式登记换算关系后才视为同口径，本 Skill 不自动换算（保守判不可比）。
- 数值容差 1e-6 相对；格式化差异（92.5 vs 92.50）视为同值。
- 公开示例保持合成（修订 v2）；演示数据为模拟论文，真实论文/目标值/隐藏期望读数仅评测期提供，不预制正式答案。
- 语料段落文本是唯一事实源；PDF 解析失败时换抽取路径并登记置信度，不虚构段落。
