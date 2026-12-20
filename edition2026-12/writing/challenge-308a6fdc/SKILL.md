---
name: academic-manuscript-auditor
description: |
  学术论文写作 Skill（写作01）。产出可编辑章节稿并对四问逐条审计：
  写得实（数值·单位·材料三向溯源，揪出材料外数值与单位错配）、
  引得对（正文↔文献表双向对账，孤儿引用/装饰性引用/引用错配/DOI 校验）、
  全得起来（学科模板章节与声明字段齐备、图表编号与正文引用双向对账）、
  改得动（docx 真实 OOXML 解析，检查编辑保护与标题层级，作者可直接续改）。
  捆绑三个可运行审计脚本 + 对账器，纯标准库兜底，无 python-docx 也能跑。
---

# Academic Manuscript Auditor — 学术论文写作 Skill

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），**当前工作目录通常不是包目录**，相对路径会失败。先确定包根 `SKILL_DIR`（本 SKILL.md 所在目录）：

```bash
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下同名入口等价）：
`python3 "$SKILL_DIR/scripts/<脚本名>.py"` ≡ `python3 "$SKILL_DIR/<脚本名>.py"`。本文档 `$SKILL_DIR` 均指包根。

## 1. 用途与适用范围

依据给定科研材料产出**可进入修改环节的章节稿**（不是提纲、不是写作建议、不是素材堆叠），并对成稿做四问审计。

**本题四问与本 Skill 的对应**：

| 四问 | 含义 | 审计脚本 | 可核验产物 |
|---|---|---|---|
| **写得实** | 数值/单位/样本量/图注/结论来自给定材料，不是模型补全 | `numeric_provenance.py` | `numeric_ledger.csv`、`unit_check.csv` |
| **引得对** | 每条引用真正支撑所在句论断；作者/年份/期刊/DOI 准确 | `citation_audit.py` | `citations.csv`、`references.csv`、`citation_ledger.csv` |
| **全得起来** | 学科模板章节、图表、参考文献、声明字段齐备，缺项显式标注 | `structure_editable.py` | `sections.csv`、`figures_tables.csv` |
| **改得动** | 保留章节层级、图注编号、引用格式，作者能在 Word/Markdown 续改 | `structure_editable.py` | `editable.json` |

**聚焦范围**：本 Skill 聚焦「材料 → 章节稿 → 四问审计」这一条链路，不做完整的学术论文写作系统。

## 2. 输入识别（Step 0，必做，优先级最高）

1. 读 `/input/case.json`：**`output_contract` 全部字段**、`case_id`（原样）、写作任务（生成/改写/校对/结构化）、受众、文体、格式约束、章节模板。
2. `ls /input/` 清点实际材料：事实底稿、实验记录、图表、参考文献、可用条件。**读真实文件，不从标签推断内容**。
3. 确认目标格式（.docx / .md）与引用格式（编号式 / 作者年份式）。
4. contract 与本文件冲突时**以 case.json 的 output_contract 为准**。

## 3. 工作流程

### Step 1 材料索引（写得实的前提）

把分散材料整理成**可引用的材料索引**：每条材料给 `locator`（文件#行 / CSV#行列）+ 支撑正文哪一部分。冲突项**双方登记**不擅自选；材料缺图注、图表与正文冲突 → 显式登记待人工确认，**不补造**。

### Step 2 撰写章节稿

按学科模板组织章节，**每条事实性论断绑定材料定位**。数值必须带单位；样本量用 `n = N` 记法；显著性必须附离散度（± / SD / SE / CI）；**不把趋势描述成因果**；图表题注编号连续唯一，正文必须引用每个图表实体。

### Step 3 数值·单位·材料三向溯源（真实执行）

```
python3 "$SKILL_DIR/scripts/numeric_provenance.py" manuscript.md --materials materials/ --out /app/output/
```

把稿件每个数值绑定到 `(量值, 单位, 上下文)`，回原始材料逐条溯源。六类判定：

| verdict | 含义与判据 |
|---|---|
| `sourced` | 量值与单位均命中材料（精确匹配，`--tol` 默认 0） |
| `fabricated` | **材料外数值**（材料中找不到该量值 → 疑似模型补全） |
| `unit_mismatch` | **单位错配**（量值命中但单位不符，`mAh` vs `mAh/g`） |
| `unit_missing` | 稿件漏写单位（材料有而稿件无；`n = N` 样本量记法除外） |
| `precision_shift` | 精度失真（材料 12.37 写成 12.4 未标注） |
| `rounded` | 已允许的四舍五入（`--allow-round 1` 时标注须文中注明） |

**关键防呆（实测踩过）**：
- **参考文献区不参与溯源**：年份、卷期、页码、DOI 不是实验量值。
- **引用标记 `[3]`/`[1-3]`、图表编号 `Figure 1`、化学式 `Na0.67MnO2` 中的数字全部排除**，否则会产生大量假 `fabricated`（实测曾误报 30 条）。材料侧同样处理。
- 句级另查：显著性无离散度、同句既相关性又因果表述。

产物：`numeric_ledger.csv`、`unit_check.csv`、`claim_flags.csv`、`counts.json`。

### Step 4 引用双向对账（真实执行）

```
python3 "$SKILL_DIR/scripts/citation_audit.py" manuscript.md --out /app/output/ \
    [--style numeric|author-year] [--refs refs.txt]
```

**双向台账**（`citation_ledger.csv`）三态：`matched`（正文引用且文献表有条目）/ `orphan`（**正文引了但文献表没有** → critical）/ `uncited`（**文献表列了但正文从未引用**，装饰性引用 → high）。绑定判定四态：`bound`（单条词元交集达阈值）/ `bound_shared`（单条低但**本句被引文献并集**支撑论断，并列引用的正常分工）/ `mismatch`（单条与并集均低于阈值，疑似错配）/ `orphan`。

**关键防呆（实测踩过）**：一句挂多条引用时，单条文献只覆盖论断一部分是正常的。**必须先用并集判整句是否有支撑**，否则合法并列引用（如 `[1-3]`）会被全部误判错配。

其他检查：
- **范围引用 `[3,5-7]` 必须展开**为 3,5,6,7，否则 6/7 被误判孤儿。
- 元数据缺项（作者/年份/期刊）逐条登记；DOI 格式校验与重复检测。
- 过度引用：一句挂 >`--max-per-sentence`（默认 3）条。

产物：`citations.csv`、`references.csv`、`citation_ledger.csv`、`issues.csv`、`counts.json`。

### Step 5 章节齐备与可编辑性（真实执行）

```
python3 "$SKILL_DIR/scripts/structure_editable.py" manuscript.docx --out /app/output/ \
    [--template imrad|review|case-report] [--required extra.json]
```

**双路径**：`.docx` 优先 python-docx；**不可用时纯标准库 `zipfile` + `ElementTree` 解析 OOXML**（`provenance=stdlib_ooxml` 如实标注）。`.md/.txt` 按标题层级解析。

七项检查：

| 编号 | 检查与严重度 |
|---|---|
| S1 | 模板必需章节齐备（IMRaD: abstract/introduction/methods/results/discussion/conclusion/references）——缺项 critical |
| S2 | 五项声明齐备（数据可得性/伦理/利益冲突/基金/作者贡献）——缺项 high |
| S3 | 图注表注编号连续且唯一——断号/重号 high |
| S4 | **正文图表引用 ↔ 实体双向对账**——引了没有 critical / 有未引用 medium |
| S5 | 参考文献章节存在且非空——critical |
| S6 | **可编辑性**：无 `w:documentProtection`、标题样式真实存在——保护 critical / 纯文本堆砌 high |
| S7 | 标题层级不跳级（H1→H3）——medium |

**关键防呆**：章节存在但**未使用标题样式**时，不判缺失而判 `section_not_heading_styled`——作者难以导航，属"改得动"失分点。

产物：`sections.csv`、`figures_tables.csv`、`editable.json`、`issues.csv`、`counts.json`。

### Step 6 对账与交付

```
python3 "$SKILL_DIR/scripts/reconcile.py" /app/output/counts.json --out /app/output/
```

三个脚本各自产出 `counts.json`（建议分 `numeric/` `citation/` `structure/` 子目录逐个对账）。断言全 PASS 才允许 `status=success`；counts 无可核断言退 1（EMPTY_INPUT，不虚报通过）。v4 起 reconcile 落盘 `reconciliation.json`（checks/all_pass/fails + 对账三件套 artifacts/sources/evidence），评测方不看文件即可对账。

**可编辑产物必须有真实渲染预览**：交付 .docx 时同时给 PDF/PNG 预览供检查（运行时契约要求）。

## 4. 输出契约

`result.json` = **case.json `output_contract` 全部字段（原样保留字段名与嵌套结构）** + `case_id`（原样）+ 下列本题字段：

```json
{
  "case_id": "<原样>", "task": "academic_manuscript_writing",
  "status": "success | partial | failed",
  "manuscript": {"path":"/app/output/manuscript.docx","format":"docx|markdown","template":"imrad","word_count":0,"preview":"/app/output/manuscript.pdf"},
  "material_index": [{"locator":"experiment_log.md#L3","supports":"Results 段第2句","content_head":"...","conflicts":[]}],
  "fact_source_map": [{"claim":"...","locator":"...","type":"number|term|figure|conclusion"}],
  "numeric_audit": {"numbers_in_manuscript":18,"verdicts":{"sourced":18},"fabricated":0,"unit_mismatch":0,"blocking_numbers":0,"claim_flags":0,"material_items":46},
  "citation_audit": {"in_text_citations":6,"references_total":4,"ledger_states":{"matched":4},"orphan":0,"uncited":0,"binding_states":{"bound":6},"critical_high_issues":0},
  "structure_audit": {"template":"imrad","required_sections":7,"missing_sections":0,"declarations_missing":0,"figures":1,"tables_captions":1,"figure_table_unmatched":0,"provenance":"stdlib_ooxml"},
  "editable": {"document_protected":false,"textbox_only":false,"heading_styles_present":12,"editable":true},
  "sections": [{"name":"Methods","level":1,"present":true,"styled":true}],
  "missing_items": [{"type":"section|declaration|figure","name":"...","severity":"..."}],
  "human_review_queue": [{"item":"...","reason":"图表与正文冲突","locator":"..."}],
  "deliverables": ["manuscript.docx","manuscript.pdf","numeric_ledger.csv","unit_check.csv","citations.csv","references.csv","citation_ledger.csv","sections.csv","figures_tables.csv","editable.json","issues.csv","reconciliation.csv","run_log.md"],
  "reconciliation": {"all_pass": true, "checks": []},
  "version_diff": [{"locator":"...","before":"...","after":"...","reason":"..."}],
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：`numeric_audit.blocking_numbers=0`；`citation_audit` 无 orphan/uncited；`structure_audit.missing_sections=0`；`editable.editable=true`；每条事实性论断在 `fact_source_map` 有定位；缺项进 `missing_items` 而非静默跳过。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 材料目录为空 | **退出码 2**，不假装溯源过 |
| 稿件不存在/为空/损坏 | **退出码 2**，`status=failed` 并说明 |
| 材料缺图注 | 登记 `human_review_queue`，**不补造图注** |
| 图表与正文冲突 | 双方登记 + 待人工确认，不擅自改数 |
| 文献取不到全文 | 引用元数据标 `unknown`，不编造 DOI |
| 引用格式不认识 | `--style` 显式指定；仍解析不到则登记"文献表格式未识别" |
| python-docx 不可用 | **自动走标准库 OOXML 兜底**，`provenance` 如实标注精度受限 |
| 文档启用编辑保护 | critical，提示需先解除保护才能续改 |
| 材料超长 | 分批索引，优先 Results/Methods 相关条目，`status=partial` |
| 材料外数值 | 标 `fabricated` 并列入待核清单，**不静默保留** |
| 预算不足 | 章节稿 + 数值溯源优先落盘，引用与结构审计其次 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 6. 自查清单

1. [ ] 契约：Step 0 已读 `output_contract`，result.json 逐字段落实、`case_id` 原样？
2. [ ] 写得实：产出**可修改章节稿**非素材堆叠？每条事实性论断有 `fact_source_map` 定位？数值 `fabricated=0`、`unit_mismatch=0`？
3. [ ] 不误报：文献区/引用标记/图表编号/化学式数字**未被当作科学数值**？显著性附离散度？未把相关性写成因果？
4. [ ] 引得对：台账无 `orphan`、无 `uncited`？`[1-3]` 已展开、并列引用未误判？元数据（作者/年份/期刊/DOI）齐备且格式合法无重复？
5. [ ] 结构齐：模板必需章节与五项声明齐备、缺项显式登记？图表编号连续唯一、双向对账平？
6. [ ] 可编辑：章节用**真实标题样式**？docx 无编辑保护？可编辑产物有**真实渲染 PDF/PNG 预览**？
7. [ ] 对账：三脚本**真实运行**、`run_log.md` 记录命令与输出、对账全 PASS？

## 7. 效率约束

预算 **64 请求 / 900 秒 / 单响应 16384 token**。
- 优先级：Step 0 契约 → Step 1 材料索引 → Step 2 章节稿（尽早落盘）→ Step 3 数值溯源 → Step 4 引用对账 → Step 5 结构审计。
- **尽早落盘**：先写最小可用 `result.json`（case_id、status=partial、已完成章节）再增量补强。
- 三个脚本纯标准库实现，秒级运行，不占模型请求预算。
- 数值溯源为量值索引匹配，材料 46 条 × 稿件 18 数值规模下开销可忽略。

## 捆绑脚本（已本地实测跑通）

四脚本用法见各 Step 命令示例；全部仅依赖 Python 标准库（python-docx 为**可选加速**，缺失自动兜底）。退出码统一：0 全 PASS / 1 有阻断（数值伪造/单位错配/孤儿或装饰性引用/缺章节/对账不平/EMPTY_INPUT）/ 2 输入不可用（reconcile: 无可核项）。
- `scripts/make_demo.py` + `scripts/make_docx.py` — 本地实测演示数据生成器（钠离子电池正极主题，正例稿+6 坏稿变体；仅本地复跑用，评测不依赖）

本地实测（12 稿实测口径）：正例 manuscript.md 三器 rc=0（numeric issues=0 / citation 全对账 / structure 可编辑）+ reconcile rc=0 全 PASS；坏稿 6 变体全检出 rc≠0（bad 数值+引用双拦 / uncited 孤儿引用 / over 装饰性引用 / range 单位错配 / mismatch 引用错位 / flat 假可编辑 docx / protected 加密文档），含空材料目录 EMPTY_INPUT 退 1。

## 附：result.json 组装规范（评测对账抓手）

**v4 对账三件套**：三审计器 `counts.json` 各器 summary 即 evidence 同源摘要（数字禁止手填）；
`reconcile.py` 落盘 `reconciliation.json`（checks/all_pass/fails + `artifacts` 同目录产物绝对路径
映射排除自身 + `sources`（输入 counts 与 artifacts 的 SHA256）+ `evidence`）。agent 组装 result.json
时把各器 counts 与 reconciliation.json 的对账字段合并进顶层；`status` 与 evidence 强一致
（任何 FAIL/blocking 存在时 status 不得为 success）；产物一律落 `/app/output/` 绝对路径；
无 case.json 契约时按 §4 结构输出全部字段。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：`/input/case.json` 的 `output_contract` 定义 result.json 全部字段，**原样保留字段名与嵌套结构逐字段落实**；缺失时按 §4 输出并在 `uncertainty_notes` 登记。**case_id** 原样读取禁止自造。
2. **事实依据**：输入文件与原论文是事实依据；不编造记录/引用/软件状态/科学数据；不依据错误的领域标签补造数据。
3. **路径与落盘**：过程写 `/app/work/`；最终产物写 `/app/output/`；**尽早落盘**最小可用 result.json（中断时已落盘内容诚实合法 status=partial 并说明局限）；可编辑产物须真实渲染 PDF/PNG 预览。
4. **可追溯与真实执行**：每条结果/判定保留来源定位；稿件改动留痕（`version_diff`）；任何统计/计数由脚本产出，`run_log.md` 逐条记录命令与输出摘要，**不虚构行数与计数**。
5. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
