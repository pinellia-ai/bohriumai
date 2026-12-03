# aggregate-table-cleaning-fault-audit — 科研数据清洗与处理（波尔产品周赛第 5 期 · analysis 赛道 · challenge-a0e888fa）

版本：edition2026-12 v1（2026-12-03）。历史最高分基线 67.0（attempt 87818，2026-11-18，零脚本文字框架）→ 本期按**组织方修订2**改造为三器可复算流水线。

## 1. 用途与组织方修订2口径（权威，覆盖题面泛化描述）

对固定科研案例完成**故障清点 → 规则化清洗 → 质量报告对账**，交付可被他人逐字段复算的清洗结果。

题面末尾内嵌修订段（原文）：

> Organizer concrete cleaning revision2: actual published aggregate table transcriptions with explicitly injected storage/encoding faults, dictionary, per-metric unit/QC rules and an explicit cleaning workorder. Not raw experiments. **Do not infer population statistics or impute missing/invalid source values.** There is no promised quality-gold.md runtime file; hidden source/fault provenance supports grading. Public16 rubric unchanged.

落点解读（逐条对应脚本判据）：

| 修订2条款 | 本 Skill 落实 | 核验器 |
|---|---|---|
| 已发表聚合表转录，非原始实验 | 输入=table_rows+dictionary+workorder；不做实验数据缺失填补策略 | 三器共同口径 |
| 显式注入存储/编码故障 | 故障类受控枚举；工单声明注入类；脚本逐单元格重抽对账 | fault_inventory F1/F4 |
| 字典+逐指标单位/QC 规则 | 哨兵语义须字典登记；单位换算目标=字典单位；QC 物理界限重抽 | F2 / C6 / C8 |
| 显式清洗工单 | 每条故障/变换回链 workorder_rule；工单缺处置动作即阻断 | F1/F3 / C4 |
| **不得推断总体统计** | aggregation_scope=transcribed；population mean/pooled estimate 一律阻断；转录均值脚本复算 | C9 |
| **不得填补缺失/无效源值** | impute/fill_mean/fill_median/interpolate/fill_zero 一律阻断；只允许 keep_flag/quarantine/escalate | F3 / C3 / Q7 |
| 无 quality-gold.md 运行时文件 | 对账基准=源表+日志；不声称金标准对账 | Q1–Q6 |
| 隐藏来源/故障 provenance 支持评分 | 原始值全程保留（original_raw/before）；digest 锁定输入版本 | F3 / C5 / Q1 |

## 2. 与历史基线的差异（失分点诊断 → 逐条改造）

基线 SKILL.md 4626 字节 + README 2465 字节，**零脚本**：「体检报告先行」「规则编号」「对账成立」「异常值不删只标」全是文字承诺，无任何真实核验器；且基线按题面泛化描述写「缺失值按字段分布与量纲选择填补或标记策略」——**与修订2「禁止填补」直接冲突**，照基线执行会在隐藏 provenance 核对时违规。

| # | 基线病灶 | 本期改造 |
|---|---|---|
| 1 | 允许填补策略（与修订2冲突） | impute 类动作三器全阻断；imputed_values 必须=0 |
| 2 | 故障清点靠自然语言体检报告 | 脚本逐单元格重抽（哨兵/mojibake/空白/千分位），漏登记/幻影登记全检出 |
| 3 | 规则编号无回链核验 | 每条故障/变换必须回链 workorder_rule+字典，缺失即阻断 |
| 4 | 单位换算「精度留痕」无复算 | after==before×factor 且 round-trip 可逆（容差 1e-6），目标单位=字典单位 |
| 5 | 异常值「标记不删」无核验 | QC 以清洗表口径重抽；哨兵不参与判定；越界须标记+标记列；删除/静默盖帽阻断 |
| 6 | 报告对账「quality_report_match:true」自报标志 | 报告每个数字脚本复算（行数/故障数/字段缺失/QC 数/换算数/digest），自报≠重算即阻断 |
| 7 | 无输入版本锁定 | source_digest=SHA256(源表)，报告锁定版本不符即阻断 |
| 8 | 无行数守恒核验 | before=after+quarantined；丢行/造行全检出 |
| 9 | 无总体统计边界 | aggregation_scope=transcribed 强制；population 口径词正则阻断 |
| 10 | 无确定性保证 | 集合遍历 sorted()；跨哈希种子 7 产物 SHA256 一致（实测） |

## 3. 触发语句示例

- 「对这份发表聚合表转录做清洗，按工单处置注入故障，报告数字要和表对得上」
- 「科研数据清洗：缺失哨兵/编码乱码/单位混写，禁止填补，QC 越界只标不删」
- 「cleaning workorder 执行 + 质量报告逐项对账」

## 4. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id/table_rows/dictionary/qc_rules/workorder） | /input/case.json | contract 缺失→SKILL §5 兜底结构+uncertainty 登记 |
| task.md 与随附数据文件 | /input/ | 读实际文件，不从标签假设内容 |
| fault_log.json | Agent 清点产出（/app/work/） | 空输入→退 1 如实报告 |
| transform_log.json（含 cleaned_rows） | Agent 清洗产出 | 同上 |
| quality_report.json | Agent 汇总产出（数字来自脚本） | 同上 |

**不存在 quality-gold.md**（修订2 明确）；对账基准=源表+故障日志+变换日志。

## 5. 调用步骤

1. Step 0 读契约与输入；原始快照 `/app/work/raw_snapshot/`+digest；落盘最小 result.json（partial）。
2. 读字典/工单推导字段级规则（R## 编号，依据=工单条款/字典登记）。
3. 逐格故障清点→fault_log.json→跑器 1，阻断修复后重跑。
4. 按工单清洗→transform_log.json（cleaned_rows）→跑器 2。
5. 质量报告（数字全部脚本重算）→跑器 3 对账。
6. 汇总 result.json，status 按三器结果诚实定级；自查清单逐项过。

## 6. 捆绑脚本用法表（全部已本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 判据 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/fault_inventory_audit.py | 11134 | F1–F8：工单覆盖/字典哨兵登记/故障回链/impute 阻断/逐格重抽对账/count 对账/编码修复留痕/重复键 | `--case case.json --faults fault_log.json --out OUTDIR` | fault_inventory.csv + fault_inventory_summary.json |
| scripts/cleaning_transform_audit.py | 14907 | C1–C9：行数守恒/变换回链/原值一致/换算 round-trip/keep_flag 不改值/变换落地对账/QC 只标不删（清洗表口径，哨兵豁免）/禁止总体统计+转录均值复算 | `--case ... --faults ... --transforms transform_log.json --out OUTDIR` | transform_ledger.csv + qc_outlier_register.csv + transform_summary.json |
| scripts/quality_report_reconcile_audit.py | 10110 | Q1–Q8：digest 锁定/行数守恒/故障计数/字段级清单全覆盖+缺失重抽/QC 数/换算数/禁止填补口径/不确定性登记 | `--case ... --faults ... --transforms ... --report quality_report.json --out OUTDIR` | report_reconciliation.csv + report_reconcile_summary.json |

退出码分层（三器一致）：**0**=全部通过；**1**=有阻断或空输入；**2**=输入不可用（JSON 坏/NaN/文件缺失）；**3**=能力不可用。blocking_issues>0 时 result.json 不得声称 success。

## 7. 判定枚举表

- 故障类（工单声明受控）：missing_sentinel / encoding_garble / whitespace / format_glitch / duplicate_export / unit_mixed
- 处置动作：keep_flag / decode_fix / normalize_format / quarantine / escalate / unit_convert / qc_flag
- **禁止动作**：impute / fill_mean / fill_median / interpolate / fill_zero（修订2 硬边界，三器全阻断）
- 汇总口径：aggregation_scope=transcribed（唯一合法）；population/pooled/推断口径一律阻断
- 审计状态：pass / blocked；result.status：success / partial / failed

## 8. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：模拟水环境重金属发表聚合表转录，8 行×6 字段（station/sample_date/Pb_mgL/Cd_mgL/As_mgL/note），字典登记 -999/空串哨兵与物理界限（Pb≤10.0 mg/L 等），工单声明 4 类注入故障。故障覆盖：mojibake（Station BÃ©ta）、-999×3、空串、千分位+单位混写复合链（1,250 μg/L→1.25 mg/L 因子 0.001）、QC 越界（Pb=25.0 真实高值待复核，只标不删）。

| 测试 | 结果 |
|---|---|
| 正例器 1 | rows=8 fields=6 suspicious_recount=6 registered=7 blocking=0（同格复合故障链 2 条登记） |
| 正例器 2 | rows=8 cleaned=8 transforms=7 qc_outliers=1 blocking=0 |
| 正例器 3 | metrics=11 matched=11 fields=6 blocking=0 |
| 坏例故障侧 | blocking=10 退 1：漏登记 s07/-999、幻影 s08+s01、impute、哨兵未登记×3、count 99≠8、分类数不符、回链缺失 |
| 坏例清洗侧 | blocking=14 退 1：fill_mean、换算 1.30≠1.25 不可逆、keep_flag 改值、无故障改值、丢行 s08、造行 s99、越界未标、清洗表未落地×2、population 推断、汇总不可复算、scope=inferred、依据缺失 |
| 坏例报告侧 | blocking=6 退 1：digest 错、rows_after 7≠8、faults 3≠7、Cd 缺失 0≠2、清单漏 note、声称填补 2 |
| 空输入×3 | 退 1（EMPTY_INPUT 如实） |
| NaN JSON / 缺失文件 | 退 2（INPUT_UNUSABLE 分层） |
| 跨哈希种子 1 vs 999 | 7 产物 SHA256 完全一致 |

坏例埋点一律按 row_id/field 字典定位，不硬编码索引。

## 9. 实测驱动缺陷修复清单（4+2 处）

1. **fault 侧 ACTIONS 枚举漏 unit_convert**：正例 FT04 被误报 fault_action_unknown → 补齐受控枚举（单位换算是工单合法动作）。
2. **original_raw 空串误判缺失**：`not str(...).strip()` 把合法空串原值（s05 空格哨兵）判为未保留 → 改判键存在性 `'original_raw' not in ft`。
3. **描述性均值口径错误**：脚本用源表口径把 -999 算进均值（calc=-142.7 误报）→ 改清洗表口径+排除字典哨兵；演示 cd_mean=0.000983333 复算一致。
4. **QC 把哨兵当测量值**：-999 < min=0 误报 3 条越界 → 哨兵不参与物理界限判定；QC 以清洗表口径（单位换算后）重抽，源表越界静默改值/盖帽另行阻断。
5. **同格复合故障误报 duplicate**：千分位+单位混写同格两条登记被 (row,field) 去重拦截 → 改 fault_id 唯一+同格多故障链支持（复合处置 recovery 提示核对留痕）。
6. **文本/日期字段单位误报**：station/note/sample_date 无单位属正常 → 单位缺失 recovery 仅限数值字段（dtype float/int/numeric）。

经验沉淀：**判据有效时修数据/修口径，不放宽判据**；哨兵（缺失标记）与测量值必须分域判定；复合故障链按 fault_id 而非单元格去重。

## 10. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / source_digest / data_dictionary_applied / workorder_applied / fault_log / cleaned_table / transform_ledger / quality_report（含 imputed_values=0 与 report_reconciliation 路径）/ audit_results（三器）/ gaps / uncertainty_notes / changes（行级 before/after/rule_id/original_kept）。

## 11. 异常速查

| 情况 | 处置 |
|---|---|
| 字典缺失 | 值域推断+uncertainty；可疑标记升级人工确认 |
| 工单缺失 | 阻断登记+题面五类兜底+口径降级声明 |
| 哨兵未登记 | recovery 升级人工确认，不静默当缺失 |
| 编码无法确定 | escalate+理由，保留原值不猜修 |
| 单位不明 | escalate，不擅自换算 |
| QC 越界 | qc_flag 保留+标记列+uncertainty 待人工复核 |
| 空表/坏 JSON/缺失文件 | 退 1/退 2 分层如实 |
| 预算不足 | 快照+清点+核心规则先行 partial |

## 12. 复用与生态

- 三器纯标准库（json/csv/re/os/hashlib），无第三方依赖，Python3 直接运行；可独立用于任何「字典+工单+注入故障」的聚合表转录清洗审计。
- 规则外置：工单 actions/hard_bounds 与字典 sentinels/qc 即配置，换数据集不改脚本。
- 演示生成器 p5/data/demo_a0e888fa/make_demo.py 可复现正反例（明示为模拟数据）。
- 对账产物 CSV 可直接给下游统计/人工复核；digest+台账支持增量复跑。

## 13. 边界声明

不做原始实验数据填补（修订2 禁止）、不推断总体统计、不做统计建模/假设检验/图表美化/数据库运维/实验设计/论文写作。哨兵语义以字典为准；单位判定须工单/脚注依据；QC 越界真实性须人工对照原表复核，本 Skill 不裁决。不存在 quality-gold.md，不声称金标准对账。词面/数值判据非语义理解， mojibake 检测覆盖常见 latin1→utf-8 形态（Ã©/â€/ï»¿/\ufffd），罕见编码形态须人工确认。

## 14. 版本与维护

- edition2026-12 v1：三器流水线+7 对账产物+修订2 硬边界（禁填补/禁总体统计/无金标准文件）。
- 维护：判据枚举（KINDS/ACTIONS）随工单口径扩展时须同步三器与 README；实测记录以可复算输出为准。
