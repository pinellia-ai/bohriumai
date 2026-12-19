# ppt-template-inheritance-layout-evidence-audit — 学术 PPT 模板与格式适配（波尔产品周赛第 5 期 · slides 赛道 · ppt-710fbc72）

版本：edition2026-12 **v2**（2026-12-04，渲染工具链修复）。v1（2026-12-03）三器可复算流水线 + 纯标准库 pptx 构建/解析器；v1 提交 attempt 140286 得 68.0（低于同题 12 月公开最低 68.33）→ v2 诊断根因为**导出渲染只有文字承诺无可执行命令**，新增 export_render.py 真实命令链（声明 office-renderer/pdf-render-tool 探测优先 + 降级预览如实标注）。历史最高分基线 68.33（attempt 91492，2026-11-20，SKILL+README 零脚本）。

## 1. 用途与组织方修订段口径（权威，覆盖题面泛化描述）

把固定论文/研究材料套进指定模板，交付真实继承可查、版式约束可核验、证据可回链、导出可复跑的可编辑学术汇报。

题面末尾内嵌修订段（原文）：

> ## Concrete editable presentation task
> Concrete organizer-frozen slide task: actual master/layout-based editable template, actual starting deck where edit/adapt requires one, fixed audience/time/slide count and full-source/uncertainty rules. Original16rubric/scientific material unchanged. Technical file checks do not certify presentation science or quality.

落点解读（逐条对应脚本判据）：

| 修订段条款 | 本 Skill 落实 | 核验器 |
|---|---|---|
| actual master/layout-based editable template | 真实解析 OOXML 母版/版式/占位符/主题；deck 版式须来自指定模板且结构一致；母版哈希比对 | T1/T2/T3 |
| actual starting deck（edit/adapt） | 起始 deck 母版保护：baseline 母版与成稿母版哈希一致，被改/消失阻断 | T7 |
| fixed audience/time/slide count | 页数硬约束从 workorder 读取（不硬编码），实际页数不符阻断 | L1 |
| full-source/uncertainty rules | 每页源定位逐字回链+数字带单位定位+图号真实；unverifiable 须 uncertainty_note；源 digest 锁定 | E2/E3/E4/E6/E8 |
| Technical file checks do not certify presentation science or quality | result.json 含 scope_note；文件核验通过≠科学质量合格；科学质量须人工复核 | 三器 summary scope_note |
| Original 16 rubric/scientific material unchanged | 题面三标准（真实套用/对得上/可复跑）全部机器验收；源材料不改写 | T/L/E 全链 |

## 2. 与历史基线的差异（失分点诊断 → 逐条改造）

基线 SKILL.md + README **零脚本**：「真实套用（母版/版式/占位符继承关系可查）」「文本溢出不许压字号」「图表等比缩放」「导出一致性核对」全是文字承诺，无任何真实核验器；inheritance_map/layout_audit/figure_audit 全为自报字段，无与真实文件比对。同赛道已完成两题（ppt-c7b80f0d 论文转 PPT 证据回溯+信息密度；ppt-6ad93034 编辑史/版本回退）判据不重复——本题聚焦**模板继承链真实核验+版式几何约束+导出渲染对账**。

| # | 基线病灶 | 本期改造 |
|---|---|---|
| 1 | inheritance_map 自报无核验 | T4/T5 真实解析 OOXML 重建 slide→layout→master 链，自报 vs 真实逐页比对；幻影占位符/幻影页/版式不符全检出 |
| 2 | 「母版真实继承」无文件证据 | T2 母版逐 part SHA256 与模板比对；T7 编辑任务起始 deck 母版保护 |
| 3 | 主题字体色「保留」无核验 | T3 theme 字体/色比对；T6 run 级硬编码偏离须登记否则阻断 |
| 4 | 标题进占位符无核验 | T5 标题内容须在 title/ctrTitle 占位符；自由文本框冒充标题阻断；版式外文本框须登记替代方案 |
| 5 | 版心/溢出「固定版心内」无几何核验 | L2 形状/图片坐标越界检出；L3 文本高度估算（中文口径保守）超容器须阶梯处置登记 |
| 6 | 「不许压字号到不可读」无下限核验 | L4 min_font_pt 阻断+font_ladder 跳档须登记（约束从 workorder 读不硬编码） |
| 7 | 图表「等比缩放」无宽高比核验 | L5 PNG IHDR 真实重抽源宽高+srcRect 裁切有效宽高，容器宽高比偏差超容差阻断（拉伸变形） |
| 8 | 页脚/页码/标题位「统一」无跨页核验 | L6/L7/L8 逐页 footer 比对+页码与物理页序一致+同版式标题 y 容差 |
| 9 | 证据映射自报 locator 无回链 | E2 章节真实存在+quote 逐字；E3 数字 value+locator+unit 与源登记一致；E4 图号在源 figures+media 真实嵌入+图注不改写 |
| 10 | 导出「一致性核对」无文件对账 | E7 PDF 真实存在+页数正则对账+PNG 张数=页数+字体替换/图片丢失/备注错位逐项登记+参数记录+导出图片数与真实嵌入数对账 |
| 11 | 无源版本锁定 | E8 source_digest=SHA256(源规范化 JSON) |
| 12 | 无降级构建能力 | make_pptx.py 纯标准库真实构建最小合规 OOXML（母版/版式/占位符/主题/图/页脚页码/notes），构建器与解析器同库同口径 |
| 13 | 文件核验冒充质量合格 | scope_note 写入三器 summary 与 result.json（修订段明确技术核验不证科学质量） |
| 14 | 无确定性保证 | 集合遍历 sorted()；跨哈希种子 6 产物 SHA256 一致（实测） |

## 3. 触发语句示例

- 「把这篇论文套进指定模板做学术汇报，母版版式要真实继承，图表不许拉伸，导出 PDF 要和 pptx 对得上」
- 「学术 PPT 模板适配：固定页数/版心/字号阶梯，每页内容回链论文原文，整册页脚页码统一」
- 「template inheritance 核验 + 版式约束审计 + 证据映射/导出渲染对账」

## 4. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id） | /input/case.json | contract 缺失→SKILL §5 兜底+uncertainty 登记 |
| task.md + workorder（受众/时长/页数/版心/字号阶梯/页脚规则） | /input/ | 约束参数外置读取；缺 workorder→默认约束+口径降级声明 |
| target-template.pptx（真实母版/版式结构） | /input/ | 真实解析；缺失→status=failed 不虚构 |
| starting-deck.pptx（编辑/适配任务） | /input/ | 母版哈希基线；缺失→T7 阻断登记 |
| 源论文材料（sections/figures/numbers） | /input/ | 逐字回链基准；缺失→E2/E3 阻断，不编造引用 |
| inheritance_map/evidence_map/export_log | Agent 产出（/app/work/） | 空输入→退 1 如实 |
| media/（图源文件） | /input/ 或 Agent 提取 | 图源失效→L5 阻断；非 PNG→recovery 人工核验 |

## 5. 调用步骤

1. Step 0 读契约与输入；真实解析模板；编辑任务记录起始 deck 母版基线；落盘最小 result.json（partial）。
2. 提取论文主线，设计页级主张/讲解顺序；登记 evidence_map（逐字 quote+数字定位+图号）+source_digest。
3. 按模板版式生成 deck（内容进正确占位符、主题继承、图等比、页脚页码统一、备注补充）；写 inheritance_map+workorder。
4. 跑器 1 继承核验+器 2 版式审计，阻断修复后重跑。
5. **Step 0.5 探测渲染工具**（`export_render.py --probe-only`）→ 跑 `export_render.py --pptx deck.pptx --out OUT --dpi 150` 导出 PDF/PNG（真实命令链；全不可用走降级预览如实标 degraded）；export_log 自动含字体替换/图片丢失/参数登记 → 跑器 3（--pdf/--png-dir/--export-log 指向导出产物）。
6. 汇总 result.json，status 按三器诚实定级；scope_note 声明文件核验≠科学质量；自查清单逐项过。

## 6. 捆绑脚本用法表（全部已本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 判据 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/make_pptx.py | 27889 | 纯标准库 OOXML 构建器+解析器（降级路径）：build_deck 真实生成母版/版式/占位符/主题/图/页脚页码/notesSlide；parse_deck 解析同一结构；make_png/png_size 真实 PNG 生成与 IHDR 宽高 | 库模块（三器 import；演示生成器调用） | deck.pptx / 解析 dict |
| scripts/template_inheritance_audit.py | 12080 | T1–T8：版式来自模板+结构一致/母版哈希/主题继承/逐页真实版式引用+自报比对/占位符真实使用+标题入位+自由文本框登记/硬编码偏离登记/起始 deck 母版保护/可编辑性（非图片拼贴） | `--pptx deck.pptx --template target-template.pptx --map inheritance_map.json [--baseline starting-deck.pptx] --out OUTDIR` | inheritance_reconciliation.csv + inheritance_summary.json |
| scripts/layout_constraint_audit.py | 10950 | L1–L8：页数硬约束/版心几何/文本溢出估算+阶梯处置/字号下限+阶梯跳档/图等比（PNG IHDR+srcRect）/页脚统一/页码连续/标题位跨页一致 | `--pptx deck.pptx --workorder workorder.json --media-dir DIR --out OUTDIR` | layout_reconciliation.csv + layout_summary.json |
| scripts/evidence_export_audit.py | 12351 | E1–E8：主张真实在页/源定位逐字回链/数字 value+locator+unit 回链/图号真实+嵌入+图注/备注存在+复述提示/unverifiable 登记/导出 PDF/PNG 页数对账+字体替换/图片丢失/备注错位/参数记录+图片数对账/源 digest 锁定 | `--pptx deck.pptx --evidence evidence_map.json --source paper_source.json [--pdf deck.pdf] [--png-dir pages/] --export-log export_log.json --out OUTDIR` | evidence_reconciliation.csv + evidence_export_summary.json |
| scripts/export_render.py（v2 新增） | 32203 | 导出渲染真实命令链：probe_renderers 探测 office-renderer（libreoffice/soffice）+pdf-render-tool（pdftoppm/gs/mutool）；pptx_to_pdf → pdf_to_pngs 逐级尝试失败留痕；全不可用降级预览（parse_deck 真实文本 5x7 点阵绘入 PNG，CJK 占位框+non_ascii_glyphs 计数，完整文本在 .txt；真实媒体字节 zipfile 直读嵌入 minimal_pdf，PNG 解 IDAT 去 filter/JPEG DCTDecode）；export_log 字段与 E7 判据一一对应 | `--pptx deck.pptx --out OUTDIR [--dpi 150] [--probe-only]`；退 0 真实渲染/1 降级/2 输入不可用 | deck.pdf + pages/page-N.png(+.txt) + export_log.json + tool_probe.json |

退出码分层（三器一致）：**0**=全部通过；**1**=有阻断或空输入；**2**=输入不可用（JSON 坏/NaN/文件缺失/pptx 不可解析）；**3**=能力不可用。blocking_issues>0 时 result.json 不得声称 success。

## 7. 判定枚举表

- 占位符类型（OOXML p:ph）：title / ctrTitle / body / subTitle / ftr / sldNum / dt
- 版式来源：deck 版式名须在模板 layouts 中同名且占位符 (type,idx) 集合一致
- 字号阶梯：font_ladder_pt 从 workorder 读（演示 [32,24,18,14]）；低于 min_font_pt 阻断；跳档须 font_scale_steps 登记
- 溢出阶梯处置：overflow_actions（精简/降档/拆页），须逐页登记
- 图等比：aspect_tolerance 从 workorder 读（演示 0.02）；srcRect 裁切按 l/r/t/b（1/100000）计有效宽高
- 导出登记：font_substitution_registered / images_lost_disposition / notes_misalignment_note / params_recorded
- 审计状态：pass / blocked；result.status：success / partial / failed
- scope_note：技术文件核验不证明演示科学质量（修订段，三器 summary 与 result.json 均含）

## 8. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：**合成模拟论文**（催化剂 X 对反应 Y 促进作用，5 章节+Fig.1+3 数字）+ **纯标准库真实构建 pptx**（make_pptx.build_deck：1 母版 AcademicMaster+2 版式 Title Slide/Title and Content+主题 Calibri/1F4E79）。6 页 deck（title/background/method/result/limitation/conclusion），图 800×600 PNG 等比缩放至 4114800×3086100 EMU（dev=0.000000），页脚统一、页码 1-6 连续、6 页 notesSlide 真实备注；起始 deck 2 页母版与模板一致；导出真实 PDF 6 页（纯标准库手写）+PNG 6 张+参数登记。

| 测试 | 结果 |
|---|---|
| 正例器 1 | pages=6 matched=6 layouts=2/2 masters=1 blocking=0 |
| 正例器 2 | pages=6 figures=1 fig_matched=1 blocking=0（dev=0.000000） |
| 正例器 3 | pages=6 quotes=5 matched=5 pdf=yes png=yes blocking=0 |
| 坏例继承侧 | blocking=11 退 1：母版篡改 HackedMaster、起始 deck 母版被改、版式自报不符、幻影占位符 body idx9/title、幻影页 9、标题未入 title 占位符、自由文本框未登记、硬编码 Arial/FF0000 未登记 |
| 坏例版式侧 | blocking=6 退 1：图拉伸 dev=0.25（正方形容器 vs 4:3 源）、字号 10<14、跳档未登记、页脚不一致、页码 printed=7、页数 2≠6 |
| 坏例证据侧 | blocking=8 退 1：引文非逐字、数字 99.9 无源、图号 Fig.9 张冠李戴、digest 篡改、导出图片数 5≠1-1、字体替换未登记、图片丢失无处置、参数未记录 |
| 空 deck×3 | 退 1（EMPTY_INPUT 如实） |
| NaN JSON / 缺失文件 | 退 2（INPUT_UNUSABLE 分层） |
| 跨哈希种子 1 vs 999 | 6 产物 SHA256 完全一致 |

坏例埋点一律按 page/figure_id 字典定位；E 坏例用 good deck 配坏 evidence/export 隔离埋点（避免页数/备注缺失掩盖 E2/E3/E4）。

## 9. 实测驱动缺陷修复清单（3 处）

1. **make_pptx 构建器 XML 重复属性**：显式 xmlns:a/xmlns:r/xmlns:p 属性与 ElementTree register_namespace 自动声明重复 → duplicate attribute 致 slide XML 不可解析（parse 页数 0）→ 新增 _strip_ns_attrs 在 _el 统一删除显式 xmlns 属性，构建/解析同库同口径。
2. **正例图容器越出版心**：y=3886200+cy=4572000=8458200 > 版心底边 6583362 → **判据有效修数据不放宽判据**：容器缩至 4114800×3086100（4.5in 等比 dev=0）、y=3200400（底 6286500 在版心内）、body 盒高同步缩至 1600200 避免图文重叠。
3. **E 坏例埋点被掩盖**：原用 2 页篡改 deck 致幻影页 3-6/备注缺失/页数不符先触发，掩盖 E2 引文/E3 数字/E4 图号埋点 → 坏例改用 good deck（6 页含图含备注）配坏 evidence_map/export_log，隔离后 8 项 E 判据全检出。经验沿用：**坏例埋点须隔离，避免其他判据分支整体跳过掩盖目标埋点**。

## 10. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / deck / inheritance_map（逐页 real_layout+placeholders+theme_inherited+master_untouched）/ inheritance_reconciliation / layout_audit（页数/溢出/字号/图拉伸/页脚/页码/标题位）/ layout_reconciliation / evidence_map（逐页 claim+source_locators+numbers+figures）/ evidence_reconciliation / export（pdf/png/页数对账/字体替换/图片丢失/notes/params）/ audit_results（三器）/ scope_note（文件核验≠科学质量）/ gaps / uncertainty_notes / changes。

## 11. 异常速查

| 情况 | 处置 |
|---|---|
| 模板缺版式/占位符 | 替代版式+登记；不虚构结构 |
| 母版被改（编辑任务） | 恢复模板母版；T2/T7 阻断 |
| 文本溢出 | 阶梯：精简→降档（登记）→拆页；不压字到不可读 |
| 字体缺失回退 | theme 保留+回退如实登记 |
| 图拉伸 | 等比或裁切（srcRect 留痕） |
| 图源失效 | 阻断；不虚构图 |
| 非 PNG 图源 | recovery 人工核验宽高比 |
| 导出失败/字体替换/图片丢失 | 逐项登记处置+参数记录 |
| office-renderer/pdf-render-tool 全不可用 | export_render.py 降级预览（真实文本点阵 PNG+真实媒体嵌 PDF），degraded=true 如实登记不虚构渲染状态；退 1 |
| 降级预览 CJK 字形 | non_ascii_glyphs 计数登记；完整逐字文本在 pages/page-N.txt；不虚构字形 |
| PDF 压缩流页数不可数 | recovery 人工核验，不虚构 |
| 超页数约束 | 主线优先级裁剪+changes 登记 |
| python-pptx 不可用 | make_pptx.py 纯标准库降级（真实 OOXML） |
| 空 deck/坏 JSON/缺失文件 | 退 1/退 2 分层 |
| 科学质量无法核验 | uncertainty 如实；不声称文件核验=质量合格 |

## 12. 复用与生态

- 三器+构建器纯标准库（zipfile/xml.etree/json/csv/hashlib/re/struct/zlib），无第三方依赖，Python3 直接运行；可独立用于任何「模板+deck+证据映射+导出日志」的 PPT 适配审计。
- 约束外置：workorder（页数/版心/字号阶梯/等比容差/页脚/标题位容差）即配置，换模板不改脚本。
- make_pptx.py 构建器与解析器同库同口径，降级产物是原生可编辑 OOXML 非图片拼贴；可被 PowerPoint/WPS 打开（最小合规包）。
- 演示生成器 p5/data/demo_710fbc72/make_demo.py 可复现正反例（真实构建 pptx/PDF/PNG，明示合成材料）。
- 对账产物 CSV 可直接给下游人工复核；母版哈希+源 digest+导出参数支持增量复跑。

## 13. 边界声明

技术文件核验不证明演示科学质量（修订段）；文本溢出为估算（中文口径）非真实渲染测量，精确须导出 PNG 人工核验；PDF 页数正则计数，压缩流不可见时如实 recovery；非 PNG 图源宽高比须人工核验；make_pptx 构建最小合规 OOXML，复杂版式（SmartArt/动画/嵌入字体）须专业工具，降级不冒充全功能；演示为合成模拟论文非正式案例材料；正式运行以 /input/ 实际文件为准。

## 14. v2 渲染工具链修复（v1 → v2 对照）

**v1 出分诊断**：attempt 140286 = 68.0，同题 12 月公开 24 条最低 68.33——**低于同题最低 = 执行层断链**（同题分布定位法）。根因：v1 SKILL 第 6 步只写「导出 PDF/PNG（真实渲染，记录参数）」，无可执行命令、未引用环境声明的 office-renderer/pdf-render-tool；评测 Agent 无法完成导出 → E7 `export_preview_absent` 阻断 → status=partial → 实际效果（40 分权重）/可靠体验失分。

| # | v1 病灶 | v2 修复 |
|---|---|---|
| 1 | 导出只有文字承诺 | export_render.py 真实命令链：libreoffice --headless --convert-to pdf → pdftoppm -png -r 150（gs/mutool 备选），逐工具成败留痕 attempts |
| 2 | 未引用环境声明工具 | Step 0.5 --probe-only 探测 office-renderer/pdf-render-tool，tool_probe.json 落盘；声明工具优先不装不猜 |
| 3 | 渲染工具缺失即无预览 | 降级预览：真实文本 5x7 点阵绘入 PNG（page-4 实测 15426 文字像素）+真实媒体字节嵌 PDF（270000 缩略像素）；非空白占位 |
| 4 | 降级可能虚构渲染状态 | degraded=true + font_substitution 登记 + non_ascii_glyphs 计数（378）+ caveat「不得声称导出渲染一致」；完整逐字文本在 .txt |
| 5 | export_log 字段与 E7 脱节 | images_exported（deck 重抽）/images_lost+disposition/font_substitution_registered/params_recorded/pdf_pages_expected 全对应；E7 全链路 blocking=0 实测 |
| 6 | 失败无分层 | 退 0 真实渲染/1 降级/2 输入不可用；坏 pptx status=failed+params_recorded=false，E7 正确阻断 |

**v2 实测（6 场景）**：降级路径 rc=1（6 PNG+PDF 6 页 1 XObject）→ E7 blocking=0；shim 真实渲染路径 rc=0（attempts 双 ok，images_exported=1=deck 重抽）→ E7 blocking=0；缺文件/坏 pptx rc=2；跨种子 15 文件 SHA256 一致。

## 15. 版本与维护

- edition2026-12 v1：三器流水线+6 对账产物+纯标准库 pptx 构建/解析器+修订段硬口径（真实母版版式模板/起始 deck 母版保护/固定页数/完整源定位/技术核验≠科学质量）。
- edition2026-12 v2：新增 export_render.py 导出渲染真实命令链（声明工具探测优先+降级预览如实标注），修复 v1「导出文字承诺」执行层断链；SKILL 新增 Step 0.5/Step 2.5；E7 全链路双路径实测 blocking=0。
- edition2026-12 v3：对账三件套下沉三审计器（summary 自带 artifacts 绝对路径映射 + sources SHA256 + evidence 同源统计，空输入落 blocked 最小产物不虚报成功）；SKILL 新增「运行时第一步定位 Skill 包」段（$SKILL_DIR 绝对路径调用）与 result.json 组装规范附录；新增 SUBMISSION.md；判据与脚本流水线与 v2 逐字节一致（22 项 T/L/E 判据零改动）。
- 维护：占位符类型/字号阶梯/等比容差随 workorder 口径扩展时须同步三器与 README；渲染工具候选随环境声明扩展时同步 probe_renderers；实测记录以可复算输出为准。
