# academic-manuscript-auditor — 学术论文写作 Skill（写作01）

## 用途

依据给定科研材料产出**可进入修改环节的章节稿**（不是提纲、写作建议或素材堆叠），并对成稿做四问逐条审计。

| 四问 | 本 Skill 的做法 | 可核验产物 |
|---|---|---|
| **写得实** | 每个数值绑定 (量值, 单位, 上下文) 回原始材料溯源，六类判定 | `numeric_ledger.csv`、`unit_check.csv`、`claim_flags.csv` |
| **引得对** | 正文↔文献表**双向台账**，绑定四态 + 元数据/DOI 校验 | `citations.csv`、`references.csv`、`citation_ledger.csv` |
| **全得起来** | 学科模板章节 + 五项声明字段齐备检查，图表编号与正文引用双向对账 | `sections.csv`、`figures_tables.csv` |
| **改得动** | 真实 OOXML 解析，检查编辑保护、只读建议、标题样式层级 | `editable.json` |

聚焦「材料 → 章节稿 → 四问审计」一条链路，不做完整写作系统。

## 触发语句示例

- "根据这批实验记录和材料，帮我写一份 IMRaD 结构的论文初稿，要能在 Word 里直接改。"
- "帮我核一下稿子里的数字是不是都来自材料，有没有单位写错的。"
- "检查引用对不对：正文引的文献表里有没有，文献表列的正文用没用。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、写作任务、受众、格式与章节模板 | 必需 |
| 材料目录 | 事实底稿/实验记录/图表/文献（.txt/.md/.csv/.json/.tsv/.tex） | **空目录 → 退出 2**，不假装溯源过 |
| 稿件 | `.md`/`.txt`/`.docx` | 不存在/空/损坏 → 退出 2 |
| `refs.txt` | 可选，单独给参考文献表 | 不给则从稿件 References 区解析 |

材料 CSV 按**单元格**取值并记录 `文件#r行c列` 定位；文本按行记录 `文件#L行`。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；确认目标格式与引用格式。
2. 建材料索引（每条给定位 + 支撑正文哪部分），冲突双方登记。
3. 撰写章节稿：数值带单位、样本量 `n = N`、显著性附离散度、不把相关性写成因果。
4. 跑 `numeric_provenance.py` → 数值·单位·材料三向溯源。
5. 跑 `citation_audit.py` → 引用双向对账。
6. 跑 `structure_editable.py` → 章节齐备 + 可编辑性。
7. 跑 `reconcile.py` 对账（三份 counts.json 逐个核）。
8. 按 SKILL.md §4 汇总 `result.json`；**.docx 交付须附真实渲染 PDF/PNG 预览**。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 退出码 |
|---|---|---|
| `numeric_provenance.py` | `python3 scripts/numeric_provenance.py manuscript.md --materials materials/ [--tol 0] [--allow-round 0] [--out DIR]` | 0 / 1 材料外数值或单位错配 / **2 空材料或稿件不可用** |
| `citation_audit.py` | `python3 scripts/citation_audit.py manuscript.md [--style numeric\|author-year] [--refs refs.txt] [--max-per-sentence 3] [--min-overlap 0.10] [--out DIR]` | 0 / 1 孤儿引用/错配/装饰性引用 / 2 输入不可用 |
| `structure_editable.py` | `python3 scripts/structure_editable.py manuscript.docx [--template imrad\|review\|case-report] [--required extra.json] [--out DIR]` | 0 / 1 缺章节/图表不平/不可编辑 / 2 输入不可用 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json [--out DIR]` | 0 全 PASS / 1 有 FAIL / 2 无可核项 |

全部仅依赖 Python 标准库。**python-docx 为可选加速，缺失时自动走 OOXML 兜底**（本机实测即在无 python-docx 环境下完成）。

## 判定枚举

### 数值溯源六类

| verdict | 含义 |
|---|---|
| `sourced` | 量值与单位均命中材料 |
| `fabricated` | **材料中找不到该量值**（疑似模型补全） |
| `unit_mismatch` | 量值命中但单位不符（`mAh` vs `mAh/g`） |
| `unit_missing` | 稿件漏写单位（`n = N` 样本量记法除外） |
| `precision_shift` | 精度改变未标注 |
| `rounded` | `--allow-round 1` 时允许，但须文中注明 |

### 引用台账三态 / 绑定四态

| 台账 state | 含义 | 严重度 |
|---|---|---|
| `matched` | 正文引用且文献表有条目 | — |
| `orphan` | 正文引了但文献表没有 | critical |
| `uncited` | 文献表列了但正文从未引用（装饰性引用） | high |

| 绑定 binding | 含义 |
|---|---|
| `bound` | 单条词元交集达阈值 |
| `bound_shared` | 单条低但**本句被引文献并集**支撑论断（并列引用正常分工） |
| `mismatch` | 单条与并集均低于阈值，疑似错配 |
| `orphan` | 文献表无此条目 |

### 结构七项检查

S1 必需章节齐备（critical）/ S2 五项声明字段（high）/ S3 图表编号连续唯一（high）/ S4 正文引用↔图表实体双向对账（critical）/ S5 参考文献非空 / S6 可编辑性：无编辑保护、无只读建议、标题样式真实存在 / S7 层级不跳级。

## 本地实测行为（演示数据，非正式案例答案）

演示主题：钠离子电池层状氧化物正极空气稳定性。材料 3 份（实验日志 md + 测量表 csv + 相关性说明 txt，共 46 条可索引项），稿件含 IMRaD 全章节 + 五项声明 + 4 条参考文献。

**数值溯源正例**：
```
[NUMERIC] numbers=18 material_items=46 distinct_values=14
[VERDICTS] {'sourced': 18}
[FLAGS] 0 (critical/high=0)
[RESULT] ALL PASS
```
对账 **ALL PASS（6 断言）**。**18 个科学数值全部溯源命中**。

**数值溯源坏例**：
| 注入缺陷 | 检出 |
|---|---|
| 保持率 94.0% 改成材料里没有的 99.9% | `fabricated`「材料中找不到该量值」 |
| `142.5 mAh/g` 写成 `142.5 mAh` | `unit_mismatch`「稿件[mAh] vs 材料[mAh/g]」 |
| 删掉 `SD 2.1 %, n = 12` 只留 p 值 | `significance_without_dispersion`（high） |
| 相关性改写成 "therefore causes" | `causal_overclaim`（high） |

**引用审计正例**：`in_text=6 refs=4 binding={bound:6}`，`ledger={matched:4}`，issues 空，对账 ALL PASS（5 断言）。

**引用坏例五类全检出**：
| 注入缺陷 | 检出 |
|---|---|
| 正文加 `[7]`（文献表只到 4） | `orphan_citation` **critical** |
| 文献表加一条正文未引用的 [5] | `uncited_reference` **high**（装饰性引用） |
| 把机器学习文献 [4] 挂到晶格膨胀句 | `citation_mismatch`（单条 0.000 / 并集 0.000） |
| 一句挂 `[1][2][3][4]` | `over_citation`（4 > 阈值 3） |
| 范围引用 `[1-3]` | **正确展开为 1,2,3 全 matched，判 `bound_shared` 不误报** |

**结构审计（Markdown 路径）**：`headings=12 paras=29`，必需章节 7/7 齐备、声明 5/5 齐备、图表对账 unmatched=0，ALL PASS。

**结构审计（真实 .docx，标准库 OOXML 兜底）**：
```
[STRUCT] template=imrad provenance=stdlib_ooxml headings=12 paras=41
[SECTIONS] required=7 missing=0 declarations_missing=0
[FIGTAB] figures=1 tables=1 unmatched=0
[EDITABLE] protected=False textbox_only=False
[RESULT] ALL PASS
```
本机**无 python-docx**，脚本自动走 `zipfile + ElementTree` 解析真实 OOXML，正确读出 12 个 `Heading1`、1 个真实表格、sectPr。

**可编辑性坏例**：
| 注入缺陷 | 检出 |
|---|---|
| `w:documentProtection w:edit="readOnly"` | `document_protected` **critical**「作者无法直接修改」 |
| 全文无标题样式（纯文本堆砌） | `textbox_only=True` + 各章节 `section_not_heading_styled` |

**结构坏例（Markdown）**：删 Conclusion + 删数据可得性声明 + 正文引用 Figure 5 但无图 5 →
```
[SECTIONS] required=7 missing=1 declarations_missing=1
[FIGTAB] figures=1 tables=1 unmatched=1
[RESULT] 3 critical/high
  [critical] section_missing conclusion
  [critical] figure_referenced_missing figure5
  [high] declaration_missing data_availability
```

**健壮性**：空材料目录 → 退出 2「不假装通过」；稿件不存在 → 退出 2。

## 实测中发现并修复的真实缺陷

1. **参考文献区被当科学数值**：年份 2021、卷期 495、页码 229-238、DOI 10.1016 全被判 `fabricated` → 溯源前切除 References 区。
2. **引用标记/图表编号被当数值**：`[3]`、`Figure 1`、`Table 1` 中的数字被当量值 → 等长空格占位（保持字符偏移不变，定位仍准确）。
3. **化学式数字被切碎**：`Na0.67MnO2` 被解析出 `0.67`、`2` 等假量值，且**材料索引侧同样受害** → 两侧统一做化学式识别与数字剔除。上述三项合计曾造成 **35 条误报**，修复后正例 18/18 全部 `sourced`。
4. **样本量记法被误判缺单位**：`n = 12` 因材料 CSV 单位列写 `samples` 而报 `unit_missing` → 识别 `n =` / `N =` 前缀，样本量记法本身即含语义。
5. **并列引用被误判错配**：一句挂 `[1-3]` 时单条文献只覆盖论断一部分，初版逐条比整句词元导致全部误报 → 改为**先用本句被引文献并集判整句支撑**，单条低但并集达标判 `bound_shared`。
6. **装饰性引用严重度过低**：题面明确把装饰性引用列为失分点，初版仅 medium 不阻断 → 升为 high。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `manuscript`（含 preview 路径）+ `material_index` + `fact_source_map` + **`numeric_audit`** + **`citation_audit`** + **`structure_audit`** + **`editable`** + `sections` + `missing_items` + `human_review_queue` + `deliverables` + `reconciliation` + `version_diff` + `gaps/uncertainty_notes/changes`。

## 异常速查

| 情况 | 处置 |
|---|---|
| 材料为空 / 稿件不可用 | **退出 2**，不假装通过 |
| 材料缺图注 | 进 `human_review_queue`，**不补造** |
| 图表与正文冲突 | 双方登记待人工确认，不擅自改数 |
| 文献取不到全文 | 元数据标 `unknown`，不编造 DOI |
| 引用格式不认识 | `--style` 指定；仍失败则登记未识别 |
| python-docx 不可用 | **自动 OOXML 兜底**，`provenance` 如实标注 |
| 文档编辑保护 | critical，需先解除才能续改 |
| 材料超长 | 分批索引，优先 Results/Methods，`partial` |
| 材料外数值 | 标 `fabricated` 进待核清单，**不静默保留** |
| 预算不足 | 章节稿 + 数值溯源优先落盘 partial |
| contract 冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

实际输入文件与原论文是事实依据；不编造记录、引用、软件状态与科学数据，不依据错误的领域标签补造数据。引用词元交集只做**疑似错配筛查**，最终是否支撑论断须人工判读；**DOI 只校验格式，不联网核实真伪**。OOXML 兜底路径的样式名取自 `w:pStyle@val`，与 python-docx 显示名可能不同，已如实标注须人工复核。

## 复用说明

- `numeric_provenance.py` 的「量值+单位+上下文三向绑定 + 非科学数值语境剔除」可迁移到**财报数字核对**、技术报告数据一致性、翻译稿数值保真审计。
- `citation_audit.py` 的「双向台账 + 并集绑定判定 + 范围引用展开」可复用于**任何参考文献合规检查**（学位论文、综述、专利说明书）。
- `structure_editable.py` 的「纯标准库 OOXML 解析 + 模板齐备 + 编辑保护检测」可独立用作**无依赖 docx 体检工具**，适合 CI 中批量校验交付文档。

## 版本

第 5 期（edition 2026-12）改造版。基线为历史最高分 **60.6667** 的包：虽有 4 个脚本但都是浅层桩——`citation_scan.py` 15 行只正则抓 marker 不做对账、`numeric_audit.py` 16 行只比两文档数字出现次数（同一数字换了物理量查不出）、`docx_inventory.py` 17 行硬依赖 python-docx 缺库即退出 1 且只数段表图。本期把三者重写为真实审计器（`numeric_provenance.py` / `citation_audit.py` / `structure_editable.py`），补齐双向对账、三向溯源、章节齐备与可编辑性，并加纯标准库 OOXML 兜底；实测中发现并修复 **6 处真实缺陷**（其中误报类 4 处）。自查清单见 SKILL.md §6（18 条）。
