---
name: aggregate-table-cleaning-fault-audit
description: |
  科研数据清洗与处理 Skill（组织方修订2口径：已发表聚合表转录 + 显式注入的
  存储/编码故障 + 数据字典 + 逐指标单位/QC 规则 + 显式清洗工单）。
  三器流水线：故障清点与工单覆盖审计（脚本逐单元格重抽对账）、清洗动作合规与
  转换无损审计（禁止填补/禁止推断总体统计/单位换算 round-trip 可逆/QC 越界只标不删）、
  质量报告与清洗表逐项对账（报告每个数字由脚本复算，自报≠重算即阻断）。
  原始值全程保留，每条处置回链工单规则与字典，缺失/异常/无法解释如实登记。
---

# Aggregate Table Cleaning Fault Audit — 科研数据清洗与处理 Skill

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
3. **组织方修订2（本题权威口径，覆盖题面泛化描述）**：
   - 输入是**已发表聚合表的转录**（actual published aggregate table transcriptions），**不是原始实验数据**；
   - 故障是**显式注入的存储/编码故障**（explicitly injected storage/encoding faults），随附**字典、逐指标单位/QC 规则、显式清洗工单**（cleaning workorder）；
   - **不得推断总体统计**（Do not infer population statistics）——聚合表只能做转录口径的描述性汇总，且标 `aggregation_scope=transcribed`；
   - **不得填补缺失/无效源值**（Do not impute missing/invalid source values）——只允许标记（keep_flag）、隔离（quarantine）、升级人工确认（escalate）；任何 impute/均值填充/插值/填零一律违规；
   - **不存在 quality-gold.md 运行时文件**——对账基准=源表+故障日志+变换日志，不是金标准文件；不得声称与金标准对过账；
   - 隐藏的来源/故障 provenance 支持评分（hidden source/fault provenance supports grading）——每条故障处置必须留原始值+工单规则回链，供隐藏 provenance 核对。
4. **事实依据**：实际输入文件是事实依据；不编造数据、运行结果、软件状态；不依据错误的领域标签补造数据。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（清洗表 CSV/日志 JSON/对账产物 + result.json）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。三器脚本化批处理，模型只做规则推导与异常裁决，不逐行手改数据。
8. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

对固定科研案例的聚合表转录完成**故障清点 → 规则化清洗 → 质量对账**三段流水线，交付可被他人逐字段复算的清洗结果。

**适用**：已发表聚合表/汇总表转录，带数据字典与清洗工单，故障为存储/编码类注入（缺失哨兵、mojibake、千分位/格式毛刺、单位混写、重复导出）。
**不适用**（题面明确排除）：统计建模与假设检验、图表美化与出版级排版、数据库运维与权限治理、实验方案设计、论文写作与投稿。原始实验数据的缺失填补策略**不在本题口径内**（修订2 禁止填补）。

铁律：原始数据只读快照；每条处置编号留痕回链工单；报告数字与清洗表**脚本对账**一致；异常不静默修改或掩盖。

## 2. 输入识别（Step 0 续）

1. 读 `/input/case.json`：output_contract、case_id、`table_rows`（源表转录）、`dictionary`（字段语义/单位/缺失哨兵登记/物理界限）、`qc_rules`（逐指标 QC）、`workorder`（注入故障类声明+逐类处置动作+硬边界）。
2. 读 `task.md` 与随附数据文件；**读实际文件而不是从标签假设内容**。
3. 原始数据只读快照 `/app/work/raw_snapshot/`，计算源表 SHA256 digest 锁定输入版本；清洗在副本进行。
4. 字典缺失 → 按值域推断+uncertainty 声明，**不得静默把可疑标记当缺失**（脚本会升级人工确认）。

## 3. 三器流水线（全部捆绑脚本真实执行，纯 Python3 标准库）

### Step 1 故障清点 — `scripts/fault_inventory_audit.py`（F1–F8）

```bash
python3 "$SKILL_DIR/scripts/fault_inventory_audit.py" --case /input/case.json \
  --faults /app/work/fault_log.json --out /app/output/
```

- **F1 工单覆盖**：工单须声明注入故障类（受控枚举 missing_sentinel/encoding_garble/whitespace/format_glitch/duplicate_export/unit_mixed）且逐类有处置动作；故障类超出工单声明即阻断。
- **F2 字典哨兵登记**：-999/空串等缺失标记必须在字典登记语义后才允许按缺失处置；未登记的可疑标记 → recovery 升级人工确认，不静默处理。
- **F3 故障记录结构**：fault_id 唯一；每条故障回链 workorder_rule；original_raw 保留（含空串原值）；impute 动作一律阻断（修订2）；escalate 须给理由。
- **F4 脚本逐单元格重抽对账**：扫描源表全部单元格（哨兵/mojibake Ã©/空白/千分位/限定符），漏登记 `fault_unregistered`、幻影登记 `fault_phantom` 全检出；同格复合故障链（千分位+单位混写）支持多条登记。
- **F5 count 对账**：自报总数/分类数 ≠ 脚本重算即阻断。
- **F6 编码修复可逆留痕**：decode_fix 前后值不得相同（相同=没修），修复结果非空。
- **F7 重复导出须给判定键**。
- 产物：`fault_inventory.csv`（逐格清点）+ `fault_inventory_summary.json`。

### Step 2 规则化清洗 — `scripts/cleaning_transform_audit.py`（C1–C9）

```bash
python3 "$SKILL_DIR/scripts/cleaning_transform_audit.py" --case /input/case.json \
  --faults /app/work/fault_log.json --transforms /app/work/transform_log.json \
  --out /app/output/
```

清洗动作受控枚举：keep_flag / decode_fix / normalize_format / quarantine / escalate / unit_convert / qc_flag。**禁止填补**（impute/fill_mean/fill_median/interpolate/fill_zero 一律阻断）。

- **C1 行数守恒**：源行丢失且无 quarantine 登记 → 阻断；清洗表出现源表没有的行（造行）→ 阻断。
- **C2–C5 逐变换回链**：改值/隔离动作必须对应故障登记且 fault_id 一致；rule_basis 回链工单/字典；original_raw 登记值必须等于源单元格真值。
- **C6 单位换算可逆复算**：`after == before × factor`（相对容差 1e-6）且 `before == after / factor` round-trip 还原；from/to 单位留痕，目标单位必须等于字典单位。
- **C7 keep_flag 不得改值**：标记动作值必须原样；flag 标签非空。**C7b 变换落地对账**：改值动作的 value_after 必须真正出现在清洗表（日志≠表=对不上）。
- **C8 QC 越界只标不删**：以**清洗表口径**（单位换算后）按字典物理界限重抽；哨兵不是测量值不参与判定；越界须 qc_flag/escalate 标记+`{field}__flag` 标记列；删除越界行、无登记静默改值（盖帽）均阻断。真实高值保留，交人工复核。
- **C9 禁止推断总体统计**：descriptive_stats 须标 `aggregation_scope=transcribed`；population mean/pooled estimate/总体率等口径一律阻断；转录口径均值由脚本从清洗表排除哨兵后重算对账。
- 产物：`transform_ledger.csv`（逐变换台账）+ `qc_outlier_register.csv`（脚本重抽越界清单）+ `transform_summary.json`。

### Step 3 质量报告对账 — `scripts/quality_report_reconcile_audit.py`（Q1–Q8）

```bash
python3 "$SKILL_DIR/scripts/quality_report_reconcile_audit.py" --case /input/case.json \
  --faults /app/work/fault_log.json --transforms /app/work/transform_log.json \
  --report /app/work/quality_report.json --out /app/output/
```

- **Q1 输入版本锁定**：报告 source_digest 必须等于脚本对源表重算的 SHA256。
- **Q2 行数守恒对账**：rows_before == rows_after + rows_quarantined，且逐项等于脚本重算。
- **Q3 故障计数对账**：总数+分类数自报≠重算即阻断。
- **Q4 字段级清单全覆盖**：每个字典字段一行；缺失计数按清洗表口径（字典哨兵+空串）脚本重抽对账；字段级变换计数与变换日志对账；清单漏字段/幻影字段/重复行全检出。
- **Q5/Q6 QC 越界数与单位换算数对账**。
- **Q7 禁止填补口径自检**：报告声称 imputed>0 或变换日志含填补动作即阻断。
- **Q8 不确定性登记**：有 escalate 而报告 uncertainty_notes 为空即阻断。
- 产物：`report_reconciliation.csv`（逐项 reported vs recount vs verdict）+ `report_reconcile_summary.json`。

**三器退出码分层**：0=全部通过；1=有阻断或空输入；2=输入不可用（JSON 坏/NaN/文件缺失）；3=能力不可用。blocking_issues>0 时 result.json 不得声称清洗完成，status=partial 并列出阻断项。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），落盘最小 result.json（partial）。
2. 原始快照+digest；读字典/工单，推导字段级处置规则（每条规则编号 R##，依据=工单条款或字典登记）。
3. 逐单元格故障清点 → 写 fault_log.json（fault_id/row/field/kind/original_raw/action/workorder_rule）→ 跑 Step 1 审计，阻断项修复后重跑。
   **fault_log.json schema（实测踩过的坑，字段缺失=BLOCK）**：
   ```json
   {"faults": [{"fault_id": "F1", "kind": "missing_sentinel", "row": 2, "field": "value",
                "original_raw": "-999", "action": "keep_flag",
                "workorder_rule": "W1: missing_sentinel→keep_flag 不填补"}],
    "count": 1, "count_by_kind": {"missing_sentinel": 1}}
   ```
   - `original_raw` 必填（缺=fault_original_raw_missing BLOCK）；哨兵值必须已在
     字典 `missing_sentinels` 登记（否则 sentinel_not_in_dictionary BLOCK）；
     `row` 用源表的 **row_id**；重复 `fault_id`、幻影登记（源格无异常）、
     重抽发现未登记三类全部 BLOCK；`count`/`count_by_kind` 与 faults 实际
     数量不符即 BLOCK（自报对账）。
4. 按工单执行清洗 → 写 transform_log.json（含 cleaned_rows）→ 跑 Step 2 审计。缺失哨兵 keep_flag 保留原值加标记列；编码修复留前后值；单位换算留因子与 round-trip；QC 越界 qc_flag 不删不改。
5. 生成质量报告 quality_report.json（全部数字来自脚本重算，不手数）→ 跑 Step 3 对账。
6. 汇总 result.json（§5），status 按三器结果诚实定级；uncertainty_notes 登记人工确认项与口径边界。
7. 自查清单（§7）逐项过，落盘 /app/output/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "data_cleaning",
  "status": "success | partial | failed",
  "source_digest": "<脚本对源表重算的 SHA256>",
  "data_dictionary_applied": [{"field": "Pb_mgL", "semantic": "铅浓度", "unit": "mg/L", "sentinels": ["-999"], "qc": {"min": 0, "max": 10}}],
  "workorder_applied": {"workorder_id": "<原样>", "injected_fault_classes": ["..."], "hard_bounds_honored": true},
  "fault_log": "fault_inventory.csv",
  "cleaned_table": "cleaned.csv",
  "transform_ledger": "transform_ledger.csv",
  "quality_report": {"rows_before": 8, "rows_after": 8, "faults_total": 7, "qc_outliers_flagged": 1, "imputed_values": 0, "report_reconciliation": "report_reconciliation.csv"},
  "audit_results": {"fault_inventory": "pass", "cleaning_transform": "pass", "quality_report_reconcile": "pass"},
  "gaps": [], "uncertainty_notes": ["s03 Pb=25.0 超物理上限，发表表原文保留并标记，须人工对照原表复核"],
  "changes": [{"row": "s04", "field": "Pb_mgL", "before": "1,250", "after": "1.25", "rule_id": "R03", "original_kept": true}]
}
```

硬性要求：原始值保留（before/original_raw）；三器对账全部 pass 才可 status=success；异常值不删只标；imputed_values 必须为 0；不声称与 quality-gold.md 对账（该文件不存在）；不输出总体统计推断。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 数据字典缺失 | 按值域推断+uncertainty 声明；可疑标记升级人工确认 | recovery |
| 工单缺失/未声明故障类 | 阻断登记，按题面五类处理兜底并声明口径降级 | 1 / partial |
| 哨兵未在字典登记 | 不静默当缺失；recovery 升级人工确认语义 | recovery |
| 编码乱码无法确定原编码 | escalate+理由，保留原值不猜修 | 1 若未登记 |
| 单位不明（无脚注/工单依据） | escalate 人工确认，不擅自换算 | 1 若擅自换算 |
| QC 越界（真实高值 vs 转录错误） | qc_flag 保留原值+标记列，uncertainty 登记待人工复核 | 0（标记合规） |
| 空表/全列缺失 | EMPTY_INPUT 如实报告，不造行 | 1 |
| JSON 损坏/NaN/文件缺失 | INPUT_UNUSABLE 分层报告 | 2 |
| 主键冲突/重复导出 | 判定键留痕，合并建议不直接删 | 须 dedup_key |
| 预算不足 | 快照+故障清点+核心规则先行，partial 落盘 | partial |
| 无法解释的结果 | uncertainty_notes 如实，不掩盖 | — |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] 原始快照只读+digest 锁定？每条处置回链工单规则？
3. [ ] 故障清点=脚本逐格重抽（漏登记/幻影登记零）？count 对账成立？
4. [ ] 缺失/无效源值零填补（imputed_values=0）？哨兵语义有字典登记？
5. [ ] 单位换算 round-trip 可逆？目标单位=字典单位？
6. [ ] QC 越界只标不删？标记列在清洗表里？真实高值保留待复核？
7. [ ] 无总体统计推断？描述性汇总标 transcribed 且可复算？
8. [ ] 质量报告每个数字=脚本重算（report_reconciliation 全 match）？
9. [ ] 行数守恒（before=after+quarantined）？无造行/丢行？
10. [ ] 三器退出码与 status 诚实对应？blocking>0 不声称 success？
11. [ ] 不声称 quality-gold.md 对账？uncertainty/gaps 如实？
12. [ ] 产物全部落 /app/output/？跨重复运行字节一致（确定性）？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：三器批处理执行（8 行×6 字段演示集三器合计 <1 秒），模型只推导规则与裁决异常，不逐行手改。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示数据 p5/data/demo_a0e888fa/，非正式案例答案）**：
- 正例三器全 PASS：故障清点 `rows=8 fields=6 suspicious_recount=6 registered=7 blocking=0`（s04 千分位+单位混写复合故障链 2 条登记同格）；清洗审计 `rows=8 cleaned=8 transforms=7 qc_outliers=1 blocking=0`（s03 Pb=25.0 越界标记保留）；报告对账 `metrics=11 matched=11 blocking=0`。合计 **7 个对账产物**。
- 坏例全检出退 1：故障侧 blocking=10（漏登记 s07/-999、幻影登记 s08+s01、impute 动作、哨兵未登记字典×3、count 99≠8、分类数不符、工单回链缺失）；清洗侧 blocking=14（fill_mean 填补、换算 1.30≠1.25 不可逆、keep_flag 改值、无故障改值、丢行 s08、造行 s99、越界未标、清洗表未落地×2、总体统计推断、汇总不可复算、scope=inferred、依据缺失）；报告侧 blocking=6（digest 错、行数 7≠8、故障数 3≠7、Cd 缺失 0≠2、清单漏 note、声称填补 2）。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：7 产物 SHA256 完全一致。
- 实测驱动修复 4 处：① fault 侧 ACTIONS 枚举漏 unit_convert 致正例误报 → 补齐受控枚举；② original_raw 空串被误判缺失 → 改判键存在性（`'original_raw' not in ft`）；③ 描述性均值误用源表口径把 -999 算进均值（calc=-142.7）→ 改清洗表口径+排除字典哨兵；④ QC 判定把哨兵 -999 当测量值（min=0 误报 3 条越界）→ 哨兵不参与物理界限判定，且 QC 以清洗表口径（换算后）重抽。另：同格复合故障（千分位+单位）原按 (row,field) 去重误报 duplicate → 改 fault_id 唯一+同格多故障链支持；文本/日期字段无单位属正常 → 单位缺失 recovery 仅限数值字段。

## 9. 边界声明

- 本 Skill 处理**聚合表转录+注入故障**，不做原始实验数据的缺失填补（修订2 禁止）、不推断总体统计、不做统计建模/假设检验。
- 哨兵语义以字典登记为准；未登记标记升级人工确认，不猜。
- 单位判定依据工单/发表表脚注；无依据不擅自换算。
- QC 越界值保留原值+标记，真实性（真实高值 vs 转录错误）须人工对照原表复核，本 Skill 不裁决。
- 对账基准=源表+日志（隐藏 provenance 支持评分），不存在 quality-gold.md，不声称金标准对账。
- 演示数据为模拟转录，非真实发表数据；正式运行以 /input/case.json 为准。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
