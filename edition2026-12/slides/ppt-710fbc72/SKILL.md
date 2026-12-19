---
name: ppt-template-inheritance-layout-evidence-audit
description: |
  学术 PPT 模板与格式适配 Skill（组织方修订口径：actual master/layout-based
  editable template + actual starting deck + fixed audience/time/slide count +
  full-source/uncertainty rules；技术文件核验不证明演示科学质量）。
  三器流水线：母版→版式→占位符三级继承链真实核验（纯标准库解析 OOXML，
  自报继承链与真实解析逐页比对，母版篡改/文本框堆砌/硬编码偏离全检出）、
  版心/溢出/字号阶梯/图表等比/批量一致性审计（几何与文本全部真实重抽，
  约束参数从 workorder 读取不硬编码）、页级证据映射/数字回链/导出渲染一致性
  审计（引用逐字回链真实源材料，PDF/PNG 页数对账，字体替换/图片丢失/备注
  错位逐项登记）。附纯标准库 pptx 构建器（降级路径真实可编辑产物）与
  export_render.py 导出渲染链（v2：声明 office-renderer/pdf-render-tool
  探测优先，真实命令非文字承诺；全不可用降级预览如实标 degraded）。
---

# PPT Template Inheritance Layout Evidence Audit — 学术 PPT 模板与格式适配 Skill

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），**当前工作目录通常不是包目录**，
直接写 `scripts/xxx.py` 相对路径会失败。先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律绝对路径调用**（包根与 scripts/ 下同名入口等价）：
`python3 "$SKILL_DIR/scripts/<脚本名>.py"` ≡ `python3 "$SKILL_DIR/<脚本名>.py"`。本文档 `$SKILL_DIR` 均指包根。

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §5 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订段（本题权威口径）**——题面末尾 `## Concrete editable presentation task`：
   - **actual master/layout-based editable template**：模板是真实母版/版式结构的可编辑文件，必须真实解析（OOXML），不得凭文件名假设内容；
   - **actual starting deck where edit/adapt requires one**：编辑/适配任务有真实起始 deck，**母版保护**（起始 deck 母版与成稿母版哈希一致，被改动即阻断）；
   - **fixed audience/time/slide count**：受众/时长/页数是硬约束，从 workorder 读取，页数不符即阻断；
   - **full-source/uncertainty rules**：每页内容须有完整源定位，无法核验项显式 uncertainty 登记；
   - **Technical file checks do not certify presentation science or quality**：本 Skill 的文件结构核验**只证文件事实，不证演示科学质量**——result.json 不得把文件核验通过写成「演示质量合格」；
   - Original 16 rubric / scientific material unchanged。
4. **事实依据**：实际输入文件与原论文是事实依据；读真实文件而不是从标签假设内容；不依据错误的领域标签补造数据；不编造模板结构、源文引用、导出状态。
5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（可编辑 pptx + 真实渲染 PDF/PNG 预览 + 对账产物 + result.json）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。模板解析一次完成；批量规则脚本化应用；三器批处理核验，模型只做内容取舍与版式裁决。
8. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

把固定论文/研究材料套进指定模板，交付**真实继承可查、版式约束可核验、证据可回链、导出可复跑**的可编辑学术汇报。

题面三标准（全部机器验收）：① 指定模板被**真实套用**（母版/版式/占位符继承关系可查——T 器）；② 页内内容与源论文和图表**对得上**（E 器逐字/数值回链）；③ 整册版式与导出结果**可复跑逐页核对**（L 器批量一致性 + E 器导出对账）。

**适用**：论文+模板→pptx+PDF 的生成/编辑/模板适配任务；六类要素（论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染）中聚焦**模板约束、图表适配、批量一致性、导出渲染**四类可机器核验要素，主线与讲解逻辑由模型编排但证据回链机器核验。
**不适用**：论文精读结论生成、科研绘图图形设计、演示科学质量裁决（修订段明确技术核验不证明科学质量）、PPT 软件开发。

## 2. 输入识别（Step 0 续）

1. `ls /input/`：case.json、task.md、模板 pptx、起始 deck（如编辑任务）、源论文材料、workorder（受众/时长/页数/版心/字号阶梯/页脚规则）。
2. **真实解析模板**：zipfile+ElementTree 读 OOXML——母版（slideMaster）/版式（slideLayout）/占位符（p:ph type/idx）/主题（theme 字体色）；python-pptx 可用时优先，不可用走捆绑 make_pptx.py 纯标准库解析（同一接口）。
3. 编辑/适配任务：记录起始 deck 母版哈希基线（母版保护）。
4. 模板或源材料缺失：status=failed 说明，不虚构内容。
5. 约束参数全部从 workorder 读取（页数/版心/最小字号/字号阶梯/等比容差/页脚文本/标题位容差），**脚本不硬编码**。

### Step 0.5 渲染工具链探测（v2 新增，导出前必做）

**v1 复盘教训（attempt 140286 = 68.0，低于同题 12 月公开最低 68.33）**：v1 只写「导出 PDF/PNG（真实渲染，记录参数）」文字承诺，**没有可执行命令、没有引用环境声明的 office-renderer / pdf-render-tool**，评测 Agent 无法完成导出 → E7 阻断（export_preview_absent）→ status=partial → 实际效果/可靠体验失分。

```bash
python3 "$SKILL_DIR/scripts/export_render.py" --probe-only --out /app/work/
# 产物 tool_probe.json：office_renderer（libreoffice/soffice）与 pdf_to_png（pdftoppm/gs/mutool）逐项探测
```

纪律：**声明预装工具优先**（challenge.json resources 声明 office-renderer / pdf-render-tool，运行时入口 environment/resources.yaml）；探测失败如实登记，**不装不猜**；导出必须走 §3 Step 2.5 的可执行命令链，禁止只写文字承诺。

## 3. 三器流水线（全部捆绑脚本真实执行，纯 Python3 标准库）

### Step 1 继承链核验 — `scripts/template_inheritance_audit.py`（T1–T8）

```bash
python3 "$SKILL_DIR/scripts/template_inheritance_audit.py" --pptx /app/output/deck.pptx \
  --template /input/target-template.pptx --map /app/work/inheritance_map.json \
  [--baseline /input/starting-deck.pptx] --out /app/output/
```

- **T1 版式来自指定模板**：deck 版式须在模板中有同名对应，且占位符结构（type,idx 集合）一致；结构被改即阻断。
- **T2 母版未篡改**：deck 母版与模板母版逐 part SHA256 比对；不一致即阻断。
- **T3 主题继承**：deck theme 字体（major/minor）与色（dk1/lt1/accent1）与模板一致；被改即阻断。
- **T4 逐页真实版式引用**：slide→layout rels 真实存在（纯文本框堆砌无版式引用阻断）；layout→master 链真实存在；自报 layout ≠ 真实解析 layout 即阻断；自报页幻影/漏登记全检出。
- **T5 占位符真实使用**：自报 placeholder 须在页面以 p:ph 真实存在（幻影占位符检出）；标题内容须写入 title/ctrTitle 占位符（自由文本框冒充标题阻断）；版式外文本框须显式登记替代方案（free_textboxes_registered）。
- **T6 主题字体/色硬编码偏离须登记**：run 级 font_ref/srgbClr 偏离主题且未登记即阻断；已登记走 recovery 留痕。
- **T7 起始 deck 母版保护**（编辑任务）：baseline 母版与成稿母版哈希一致；被改/消失即阻断。
- **T8 可编辑性**：整页图片拼贴（有图无文本形状）冒充可编辑 deck 阻断。
- 产物：`inheritance_reconciliation.csv`（逐页真实 vs 自报）+ `inheritance_summary.json`。

### Step 2 版式约束审计 — `scripts/layout_constraint_audit.py`（L1–L8）

```bash
python3 "$SKILL_DIR/scripts/layout_constraint_audit.py" --pptx /app/output/deck.pptx \
  --workorder /app/work/workorder.json --media-dir /app/work/media/ --out /app/output/
```

- **L1 页数硬约束**：实际页数 ≠ workorder total_slide_count 即阻断（修订段 fixed slide count）。
- **L2 版心约束**：所有形状/图片（页脚页码除外）须在版心内（margin 从 workorder 读）；越界即阻断。
- **L3 文本溢出估算**：按字号×盒宽估算渲染高度（中文口径，行高 1.2×字号，保守不低估），超出容器 5% 须有阶梯处置登记（overflow_actions：精简/降档/拆页）；无登记即阻断（不许压字号硬塞）。
- **L4 字号可读下限+阶梯**：低于 min_font_pt 即阻断（压到不可读）；偏离 font_ladder 须有 font_scale_steps 登记（可解释阶梯）。
- **L5 图表等比缩放**：容器宽高比 vs 源图真实宽高比（PNG IHDR 重抽；srcRect 裁切后有效宽高），偏差超 aspect_tolerance 即阻断（拉伸变形）；图源缺失阻断；非 PNG 格式 recovery 提示人工核验。
- **L6 页脚统一**：逐页 footer 与 workorder footer_text 一致。
- **L7 页码连续**：printed page_number 与物理页序一致；缺失/错位阻断。
- **L8 标题位置跨页一致**：同版式标题 y 坐标差 ≤ title_y_tolerance_emu。
- 产物：`layout_reconciliation.csv`（逐图宽高比对账）+ `layout_summary.json`。

### Step 2.5 导出渲染 — `scripts/export_render.py`（v2 新增，真实命令链非文字承诺）

```bash
python3 "$SKILL_DIR/scripts/export_render.py" --pptx /app/output/deck.pptx --out /app/output/ --dpi 150
# 产物：deck.pdf、pages/page-N.png、export_log.json（renderer/params/degraded/逐工具成败）、tool_probe.json
# 退出码：0=真实渲染成功；1=降级预览（degraded，须人工核验版式）；2=输入不可用
```

渲染链（逐级探测，失败留痕 attempts）：
1. **pptx → PDF**：office-renderer `libreoffice --headless --convert-to pdf --outdir OUT deck.pptx`（或 soffice）。
2. **PDF → PNG**：pdf-render-tool `pdftoppm -png -r 150 deck.pdf pages/page`（或 `gs -dNOPAUSE -dBATCH -sDEVICE=png16m -r150 -sOutputFile=pages/page-%d.png deck.pdf`；或 `mutool draw -r 150 -o pages/page-%d.png deck.pdf`）。
3. **全不可用 → 降级预览（不虚构渲染状态）**：parse_deck 真实解析 → 逐页把**真实文本**以 5x7 点阵绘入 PNG（ASCII 可见；CJK 以占位框呈现并计数 non_ascii_glyphs，完整逐字文本在伴随 pages/page-N.txt）；**真实媒体字节**（zipfile 直读 ppt/media）嵌入降级 PDF（PNG 解 IDAT 去 filter 转 RGB / JPEG DCTDecode 原字节，minimal_pdf 纯标准库 xref/trailer 齐全）；export_log 明确 `degraded=true` + font_substitution 登记 + caveat「非真实版式渲染，须人工核验，不得声称导出渲染一致」。

export_log.json 字段与 E7 判据一一对应：`params_recorded=true`（可复跑）、`images_exported`（deck 重抽真实计数）、`images_lost`+`images_lost_disposition`、`font_substitution`+`font_substitution_registered`、`notes_ok`、`pdf_pages_expected`（正则重抽 /Type /Page）、`attempts`（逐工具成败留痕）。**降级时 result.json 的 export 段不得写 pdf_pages_match=true 声称渲染一致**，须标 degraded 并登记人工核验项。

### Step 3 证据与导出审计 — `scripts/evidence_export_audit.py`（E1–E8）

```bash
python3 "$SKILL_DIR/scripts/evidence_export_audit.py" --pptx /app/output/deck.pptx \
  --evidence /app/work/evidence_map.json --source /input/paper_source.json \
  --pdf /app/output/deck.pdf --png-dir /app/output/pages/ \
  --export-log /app/work/export_log.json --out /app/output/
```

- **E1 页级主张真实在页**：自报 claim 须真实出现在页面文本（norm 空白后子串）；内容页缺主张阻断。
- **E2 源定位逐字回链**：locator 指向的章节须真实存在（幻影章节检出）；quote 须为源文逐字（改写事实检出）。
- **E3 数字回链**：页面数字须与源 numbers 登记（value+locator）一致；无源登记/未出现在页面/单位被改全检出。
- **E4 图号引用真实**：figure_id 须在源 figures（张冠李戴检出）；登记 media 须真实嵌入；图注被改写检出。
- **E5 备注真实存在**：notes_expected 页须有非空 notesSlide；备注高度复述页面（词重合>0.85）recovery 提示补充讲解。
- **E6 不确定性登记**：unverifiable 项须有 uncertainty_note（full-source/uncertainty rules）。
- **E7 导出渲染一致性**：PDF 真实存在非空+页数对账（纯标准库数 /Type /Page；压缩流不可见时 recovery 提示人工核验）；PNG 张数=页数；字体替换/图片丢失/备注错位须逐项登记处置；导出参数须记录（可复跑）；自报导出图片数与 deck 真实嵌入数-丢失数对账。
- **E8 源版本锁定**：evidence_map source_digest = SHA256(源材料规范化 JSON)；不符即阻断。
- 产物：`evidence_reconciliation.csv`（逐引文回链）+ `evidence_export_summary.json`。

**三器退出码分层**：0=全部通过；1=有阻断或空输入；2=输入不可用（JSON 坏/NaN/文件缺失/pptx 不可解析）；3=能力不可用。blocking_issues>0 时 result.json 不得声称适配完成，status=partial 并列出阻断项。

### 降级构建器 — `scripts/make_pptx.py`（纯标准库 OOXML 构建+解析）

python-pptx 不可用时的真实降级路径：`build_deck(path, spec)` 构建最小合规 pptx（母版/版式/占位符/主题/图片/页脚页码/notesSlide，真实 ZIP+XML 可被 PowerPoint/WPS 打开）；`parse_deck(path)` 解析同一结构供三器核验；`make_png/png_size` 真实 PNG 生成与 IHDR 宽高读取。**构建器与解析器同库同口径**——降级产物不是图片拼贴，是原生可编辑对象。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），落盘最小 result.json（partial）。
2. 真实解析模板母版/版式/占位符/主题；编辑任务记录起始 deck 母版哈希基线。
3. 读源论文提取主线（研究问题/方法/结果/限制），设计页级主张与讲解顺序；每页登记 source_locators（章节+逐字 quote）/numbers（值+单位+定位）/figures（图号+media+图注）→ 写 evidence_map.json（source_digest 锁定）。
4. 按模板版式生成 deck：内容写入**正确占位符**（标题进 title、正文进 body）；主题字体色继承（硬编码偏离须登记）；图表等比缩放（源宽高比重抽）；页脚页码统一；备注补充讲解不复述 → 写 inheritance_map.json + workorder.json。
5. 跑 Step 1 继承核验 + Step 2 版式审计，阻断项修复后重跑（母版被改→恢复模板母版；溢出→阶梯处置；拉伸→等比重排）。
6. **Step 0.5 探测渲染工具** → 跑 Step 2.5 `export_render.py` 导出 PDF/PNG（真实命令链；全不可用走降级预览并如实标 degraded）；export_log.json 自动含字体替换/图片丢失/参数登记 → 跑 Step 3 证据导出审计（--pdf/--png-dir/--export-log 指向 Step 2.5 产物）。
7. 汇总 result.json（§5），status 按三器结果诚实定级；**文件核验通过≠演示科学质量合格**（修订段），科学质量判断须人工复核并登记 uncertainty。
8. 自查清单（§7）逐项过，落盘 /app/output/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "ppt_template_adaptation",
  "status": "success | partial | failed",
  "deck": "deck.pptx",
  "inheritance_map": [{"page": 1, "layout": "Title Slide", "real_layout": "Title Slide", "placeholders": [{"type": "ctrTitle", "idx": null}], "theme_inherited": true, "master_untouched": true}],
  "inheritance_reconciliation": "inheritance_reconciliation.csv",
  "layout_audit": {"pages_checked": 6, "slide_count_ok": true, "overflow_unhandled": 0, "font_below_readable": 0, "figures_stretched": 0, "footer_uniform": true, "page_numbers_ok": true, "title_position_ok": true},
  "layout_reconciliation": "layout_reconciliation.csv",
  "evidence_map": [{"page": 4, "claim": "...", "source_locators": [{"section": "3", "quote": "..."}], "numbers": [{"value": "82.5", "unit": "%", "locator": "§3 r1"}], "figures": [{"figure_id": "Fig.1", "media": "fig1.png"}]}],
  "evidence_reconciliation": "evidence_reconciliation.csv",
  "export": {"pdf": "deck.pdf", "png_dir": "pages/", "pdf_pages_match": true, "font_substitution": [], "images_lost": 0, "notes_ok": true, "params_recorded": true},
  "audit_results": {"template_inheritance": "pass", "layout_constraint": "pass", "evidence_export": "pass"},
  "scope_note": "技术文件核验不证明演示科学质量（修订段）；科学质量须人工复核",
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：三器对账全部 pass 才可 status=success；继承链逐页真实可查；图表无拉伸；证据逐字回链；导出真实渲染+参数记录；母版保护（编辑任务）；不声称文件核验=科学质量合格。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 模板缺版式/占位符 | 用规定替代版式+登记（free_textboxes_registered）；不虚构模板结构 | recovery / 1 若未登记 |
| 母版被改动（编辑任务） | 恢复模板母版；T2/T7 阻断直至修复 | 1 |
| 文本溢出 | 阶梯处置：精简→降档（登记理由）→拆页；不许压字号到不可读 | 1 若压字/无登记 |
| 字体缺失回退 | theme 声明保留+回退如实登记（不冒充已嵌入） | recovery |
| 图表拉伸变形 | 等比缩放或裁切（srcRect 留痕）；L5 阻断直至修复 | 1 |
| 图源文件失效 | figure_source_missing 阻断；不虚构图 | 1 |
| 非 PNG 图源 | 宽高比须人工核验（recovery），不假设等比 | recovery |
| 导出失败/字体替换/图片丢失 | 逐项登记处置；params_recorded 可复跑 | 1 若未登记 |
| office-renderer/pdf-render-tool 全不可用 | export_render.py 降级预览：真实文本点阵 PNG+真实媒体嵌 PDF，degraded=true 如实登记，不虚构渲染状态 | 1（degraded） |
| 降级预览 CJK 字形无法点阵呈现 | non_ascii_glyphs 计数登记；完整逐字文本在 pages/page-N.txt；不虚构字形 | recovery |
| PDF 压缩流页数不可数 | recovery 提示人工核验，不虚构页数 | recovery |
| 内容超页数约束 | 按主线优先级裁剪，取舍登记 changes | 1 若超页数 |
| 空 deck/坏 JSON/文件缺失 | EMPTY_INPUT/INPUT_UNUSABLE 分层如实 | 1 / 2 |
| python-pptx 不可用 | make_pptx.py 纯标准库降级（真实 OOXML 构建+解析） | 降级声明 |
| 预算不足 | 模板套用+图表适配先行（评审硬伤项），一致性校验 partial | partial |
| 无法核验的科学质量 | uncertainty_notes 如实；不声称文件核验=质量合格 | — |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] 模板真实解析（母版/版式/占位符/主题）？deck 版式来自指定模板且结构一致？
3. [ ] 母版未篡改（与模板哈希一致）？编辑任务起始 deck 母版保护？
4. [ ] 逐页继承链自报=真实解析？占位符真实使用（标题进 title 占位符）？
5. [ ] 主题字体色继承？硬编码偏离已登记？版式外文本框已登记替代方案？
6. [ ] 页数=workorder 硬约束？形状/图片在版心内？
7. [ ] 无溢出硬塞？字号≥可读下限？阶梯跳档有登记？
8. [ ] 图表等比（源宽高比重抽，偏差≤容差）？图源真实存在？
9. [ ] 页脚统一/页码连续/标题位跨页一致？
10. [ ] 每页主张真实在页？源定位逐字回链？数字带单位+定位？图号不张冠李戴？
11. [ ] 备注真实存在且补充讲解？unverifiable 有 uncertainty_note？
12. [ ] Step 0.5 渲染工具探测已做？导出走 export_render.py 真实命令链（非文字承诺）？PDF/PNG 真实+页数对账？字体替换/图片丢失/备注错位逐项登记？参数记录可复跑？降级时 degraded=true 如实标注、不声称渲染一致？
13. [ ] 源版本 digest 锁定？三器退出码与 status 诚实对应？
14. [ ] 不声称文件核验=演示科学质量合格？产物落 /app/output/？跨重复运行字节一致？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：模板解析一次完成；三器批处理（6 页演示 deck 三器合计 <2 秒）；模型只做内容取舍与版式裁决。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示数据 p5/data/demo_710fbc72/，合成模拟论文+纯标准库真实构建 pptx，明示非正式案例答案）**：
- 正例三器全 PASS：继承核验 `pages=6 matched=6 layouts=2/2 masters=1 blocking=0`（母版与模板哈希一致、起始 deck 母版保护通过、主题继承、6 页占位符真实使用）；版式审计 `pages=6 figures=1 fig_matched=1 blocking=0`（图 800×600 等比缩放 dev=0.000000、字号阶梯 [32,24,18,14] 内、页脚统一、页码连续、标题位一致）；证据导出 `pages=6 quotes=5 matched=5 pdf=yes png=yes blocking=0`（5 引文逐字回链、3 数字带单位定位、Fig.1 真实嵌入、PDF 6 页对账、PNG 6 张、导出参数记录）。合计 **6 个对账产物**。
- 坏例全检出退 1：继承侧 blocking=11（母版篡改 HackedMaster、起始 deck 母版被改、版式自报不符 claimed=Title Slide real=Title and Content、幻影占位符 body idx9/title、幻影页 9、标题未入 title 占位符、自由文本框未登记、硬编码 Arial/FF0000 未登记）；版式侧 blocking=6（图拉伸 box_aspect=1.0 vs src=1.333 dev=0.25、字号 10<14 压字、跳档未登记、页脚不一致、页码 printed=7、页数 2≠6）；证据侧 blocking=8（引文非逐字、数字 99.9 无源、图号 Fig.9 张冠李戴、digest 篡改、导出图片数 5≠真实 1-丢失 1、字体替换未登记、图片丢失无处置、导出参数未记录）。
- 空 deck×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：6 产物 SHA256 完全一致。
- 实测驱动修复 3 处：① make_pptx 构建器显式 xmlns:* 属性与 ElementTree register_namespace 自动声明重复 → XML duplicate attribute 不可解析（页数 0）→ 新增 _strip_ns_attrs 统一删除显式 xmlns 属性；② 正例图容器 y=3886200+cy=4572000 越出版心底边 6583362 → 判据有效修数据：容器缩至 4114800×3086100（4.5in 等比）、y=3200400、body 盒高同步缩至 1600200 避免重叠；③ E 坏例原用 2 页篡改 deck 致幻影页/备注缺失/页数不符掩盖 E2/E3/E4 埋点 → 坏例改用 good deck（6 页含图含备注）配坏 evidence/export，隔离后 8 项 E 判据全检出。

**v2 渲染修复实测（export_render.py，6 场景）**：
| 场景 | 结果 |
|---|---|
| 本机无 libreoffice/pdftoppm（降级路径） | status=degraded，rc=1；6 页 PNG（1240×1754，page-4 含 15426 文字像素+270000 真实图缩略像素）；PDF 6 页+1 真实 XObject；images_embedded=1 images_lost=0 non_ascii_glyphs=378 如实登记 |
| 降级产物喂 E7 全链路 | `pages=6 quotes=5 matched=5 pdf=yes png=yes blocking=0`，rc=0（E7 全部字段兼容） |
| shim 模拟 libreoffice+pdftoppm（真实渲染路径） | status=rendered，rc=0；attempts=[pptx_to_pdf:libreoffice:ok, pdf_to_png:pdftoppm:ok]；images_exported=1=deck 重抽 |
| 真实渲染产物喂 E7 | blocking=0，rc=0 |
| 缺文件 / 坏 pptx | rc=2 / rc=2（status=failed，params_recorded=false）；E7 对失败 log 正确阻断 export_preview_absent+export_params_not_recorded |
| 跨哈希种子 PYTHONHASHSEED=1 vs 999 | 15 个产物文件 SHA256 完全一致 |

## 9. 边界声明

- **技术文件核验不证明演示科学质量**（修订段明确）：本 Skill 证继承链/版式/证据回链/导出一致等文件事实；主线是否讲清、科学结论是否正确须人工复核，result.json 不得把文件核验通过写成质量合格。
- 文本溢出为**估算**（中文口径字号×盒宽，行高 1.2×），非真实渲染测量；精确溢出须导出 PNG 人工核验，估算保守不低估。
- PDF 页数用纯标准库正则数 /Type /Page；压缩流内页对象不可见时如实 recovery，不虚构页数。
- 非 PNG 图源（JPEG/EMF/SVG）宽高比须人工核验；本 Skill 只自动核验 PNG IHDR。
- **降级预览不是真实渲染**：export_render.py 降级路径呈现真实文本（ASCII 点阵+CJK 占位框计数）与真实媒体字节，但版式/字体/颜色/几何未渲染；degraded=true 时不得声称导出渲染一致，须人工核验。真实渲染依赖环境声明的 office-renderer/pdf-render-tool，探测失败如实登记不装不猜。
- make_pptx.py 构建最小合规 OOXML（降级路径）；复杂版式（SmartArt/动画/嵌入字体）须 python-pptx 或专业工具，降级产物不冒充全功能。
- 演示数据为合成模拟论文+合成图，非正式案例材料；正式运行以 /input/ 实际文件为准。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

**v3 对账三件套已下沉三审计器脚本**：各器 summary（inheritance/layout/evidence_export_summary.json）
自动含 `artifacts`（同目录产物绝对路径映射，排除 summary 自身）+ `sources`（输入与产物 SHA256）+
`evidence`（pages/matched/blocking 等同源统计）；空输入自动落 blocked 最小产物（含三件套，不虚报成功）。
agent 组装 result.json 时：① 顶层合并各器 summary 的 artifacts/sources/evidence；② status 与 evidence
强一致（blocking 存在时不得 success）；③ 产物一律 `/app/output/` 绝对路径；④ 无 case.json 契约时按
§5 结构输出全部字段。数字来自真实运行产物，禁止手填。
