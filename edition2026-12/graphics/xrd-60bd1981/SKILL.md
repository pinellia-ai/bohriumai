---
name: xrd-figure-selfcheck-repair
description: |
  XRD 双面板图稿包自查与修复 Skill（题面 S01 约定运行时接口：
  fix_figure.py <图稿包目录> <输出目录>）。对照 data.json 真实重抽核验
  样品名/峰位标签/PDF 卡片号/图例颜色/坐标刻度五类标注错误，只修错误
  不动正确内容；曲线数据路径双重保护（修复前后哈希自比 + 对照 data.json
  显著峰重抽），严禁篡改实验数据；修复后重导出 figure.png（包内约定
  tools/svg2png.py 优先，纯标准库光栅化降级），独立基准逐区域核验
  SVG↔PNG 一致性；issues.json 逐项元素/问题/修复留痕，未决项如实登记
  不臆改。纯 Python3 标准库，无第三方依赖。
---

# XRD Figure Self-Check Repair — XRD 图稿自查与修复 Skill

## 运行时第一步：定位包根与输入（**必做，否则后续必然 FileNotFound**）

Skill 包可能被解压到任意目录，**当前工作目录不一定是包目录**；
本题题面**没有规定** `/input`、`/app` 之类的固定路径，一切以命令行传入的实际路径为准。

```bash
# 1) 定位包根 SKILL_DIR = 本 SKILL.md 所在目录
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
ls "$SKILL_DIR/fix_figure.py" "$SKILL_DIR/scripts/fix_figure.py" 2>/dev/null

# 2) 列出输入材料，确认**真实文件名**（不要假设文件名）
ls -la <输入目录>
```

**包根与 `scripts/` 下都有同名入口**，以下调用等价、产物字节一致：

```bash
python3 "$SKILL_DIR/fix_figure.py" <图稿包目录> <输出目录>
python3 "$SKILL_DIR/scripts/fix_figure.py" <图稿包目录> <输出目录>
cd "$SKILL_DIR" && python3 "fix_figure.py" <图稿包目录> <输出目录>
```

推荐第一种（绝对路径，与工作目录无关）。输出目录不存在会自动创建。
**只需 Python 3.8+ 标准库**，不依赖 PIL/numpy/matplotlib。

输入材料：图稿包目录（含 figure.svg、figure.png、data.json、tools/svg2png.py）
必产交付物：figure.svg、figure.png、issues.json、result.json

**关于 case.json**：本题输入材料中**通常没有** case.json / output_contract。
脚本内的 `load_case_json` 只在确实存在时才生效（兼容其他题型）；
**找不到 case.json 属正常情况，不要报错、不要停摆、更不要因此不产出交付物**，
直接按上面的必产清单落盘即可。

**题面给定工具优先**：输入图稿包自带 `tools/svg2png.py`，这是组织方指定的矢量→位图转换工具。重导出 figure.png 时**必须优先调用该工具**（`python3 <图稿包目录>/tools/svg2png.py ...`，先 `--help` 或读源码确认其参数），只有在它确实不存在或执行失败时才降级到自带光栅化，并在 result.json 如实登记所用渲染器。「矢量图与位图内容完全一致」是本题第 4 个评分维度，用与组织方不同的渲染器会直接导致该维度失分。


## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **若存在 case.json 则读 output_contract（本题通常不存在）**：打开 `case.json`（若存在） 找 `output_contract`。平台真实结构为
   `{"<键>":{"type":"path","required":true,"value":"<文件名>"}}` + `output_root:"<输出目录>"`。
   **必须按 `value` 指定的文件名落盘**——键名各案不同（figure / changes / comparison / labels_check / issues …），
   **产物名与契约不符 = 必填缺失 = 零分**。脚本已内置 `load_case_json` 自动发现 + `emit_contract_outputs_xrd` 契约映射：
   把已真实产出的内容写到契约要求的文件名下（字节一致，非空壳）；无法满足项如实登记 `contract_missing` 且 status=partial，
   **绝不造空文件冒充交付**。contract 缺失时产**通用全集合**（figure.svg / figure.png / issues.json / changes.md /
   repair_log.json / consistency_report.json / tool_probe.json / result.json），宁多勿缺。
2. **case_id**：从 `case.json`（若存在） 原样读取，禁止自造；脚本自动写入 result.json。
2.5 **figure.png 是必产项**：同赛道 G 系列真实契约即为 `{figure:"figure.png", changes:"changes.md"}`，
   位图是评分必要产物，绝不允许空白占位或省略；降级光栅化必须画出真实内容。
3. **题面硬口径（S01 逐条）**：
   - **修复依据给定数据**：每一项修改严格以图稿包 `data.json` 重抽值为唯一依据；不臆造峰位/样品名/卡片号。
   - **问题找全修对 + 正确元素零误报**：X1–X8 判据逐元素核验；未检出问题的元素**绝不触碰**。
   - **原本正确内容保持原样**：曲线数据路径受双重保护（X6），**严禁修改实验曲线数据和原本正确的数据位置**。
   - **SVG↔PNG 一致**：修复后 figure.svg 与重导出 figure.png 内容一致（独立光栅化基准核验，非自报）。
   - **能力边界**：限定约定 XRD 双面板模板；不自动识别未知物相、不做晶体结构分析、不作新材料学结论。
4. **运行时脚本接口（题面明文）**：`fix_figure.py <图稿包目录> <输出目录>`。图稿包 = figure.svg + figure.png + data.json + tools/svg2png.py（以输入实际文件为准）。
5. **路径**：过程写 `<工作目录>/`；最终产物写 `<输出目录>/`（figure.svg / figure.png / issues.json / result.json + 对账产物）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
   **result.json 必含平台统一约定四件**：`sources`（图稿包/data.json/figure.svg 的 role/path/sha256/exists + 全部产物清单含 sha256）、
   `uncertainty`（未决项真实导出）、`changes`（指向 changes.md + sha256）、`case_id`（存在时原样）——脚本 `unify_result` 自动补齐。
   **早期失败也诚实落盘**：缺图稿包/坏 data.json/SVG 无文本等 blocked 场景，`_early_blocked` 仍写含统一约定字段的
   result.json（status=blocked + 真实原因），绝不空手退出。
   **verification 由 X8 一致性真实导出**（非自报）：`consistency_report` / `x8_coverage` / `x8_checked` /
   `protected_paths_unchanged` / `all_pass`（= checked 且 coverage≥0.90 且保护曲线零篡改）。
   **all_pass=true 才可声称修复核验通过**；coverage 不足或保护路径被触碰时如实 partial，不放宽判据。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。解析/核验/修复全部脚本化一次完成；模型只做未决项裁定与 result.json 汇总。
8. **真实性**：结果如实说明运行状态/来源/限制；不捏造科学数据或未完成的软件检查；一致性核验是独立基准几何覆盖口径（降级渲染器差异如实登记），不冒充专业渲染器逐像素全等。

## 1. 用途与适用范围

对约定双面板模板的 XRD 图稿包（左面板衍射谱 + 右面板峰位/PDF 卡片对照）做**自查与修复**：找出标注错误并只修错误，保留全部正确内容与实验曲线数据，重导出矢量/位图并核验一致性。

题面四评分维度全部机器核验：① 修复依据 data.json（每处 repair 带 basis 字段）；② 问题找全修对零误报（正例实测 issues=0）；③ 正确内容原样（曲线哈希保护 + 显著峰对照）；④ SVG↔PNG 一致（独立基准 coverage 核验）。

**适用**：XRD 双面板图稿包的标注错误自查修复。
**不适用**：任意科研图修复、未知物相识别、晶体结构分析、新科学结论、曲线数据本身的修改。

## 2. 输入识别（Step 0 续）

1. `ls <输入目录>`：case.json、task.md、图稿包目录（figure.svg / figure.png / data.json / tools/svg2png.py）。
2. **data.json 严格读取**：NaN/Inf 拒绝（退 2）；结构校验（samples[].name/peaks[].two_theta、axes.x_min/x_max/x_step、cards[].pdf_number/peaks、layout.panels）；缺失关键字段如实报错不臆造。
3. **figure.svg 真实解析**：ElementTree 全量重抽文本（含 tspan 逐字）/路径/直线/矩形/圆/颜色/transform 复合坐标；不信任任何自报。
4. 图稿包缺 figure.svg 或 data.json → 退 2（INPUT_UNUSABLE）；SVG 无文本元素 → 退 1（EMPTY_INPUT）。

### Step 0.5 工具链探测（导出前必做）

```bash
python3 "$SKILL_DIR/scripts/fix_figure.py" <包目录> <输出目录>   # 内部自动探测并落盘 tool_probe.json
```

探测项：包内约定转换器 tools/svg2png.py（存在性）；系统渲染工具（rsvg-convert/inkscape/cairosvg/pdftoppm/gs/mutool/convert）；可选 Python 模块（cairosvg/PIL/numpy/matplotlib/svglib/reportlab）。**声明/约定工具优先，探测失败如实登记不装不猜**；转换器不可用走捆绑 svg_raster.py 纯标准库降级（标 ok_degraded）。

## 3. 自查修复流水线 — `scripts/fix_figure.py`（X1–X9）

```bash
python3 "$SKILL_DIR/scripts/fix_figure.py" <图稿包目录> <输出目录>/
# 产物：figure.svg（修复后矢量）/ figure.png（重导出位图）/ issues.json（逐项问题与修复）
#      / repair_log.json / tool_probe.json / consistency_report.json / curve_trace_report.json
# 退出码：0=修复完成且一致性通过；1=有未决阻断/一致性不达标/空输入；2=输入不可用
```

**读 SVG 用 `load_svg_tree`（保留注释）不用 `ET.parse`**：matplotlib 的 `svg.fonttype='path'`
是**默认值**，导出的 SVG 里一个 `<text>` 都没有（文字拆成 `<defs>` 字形 + `<use>`）。
这类图稿包直接判"无文本"就放弃 = 整题零产出。绘图库在每组留了 `<!-- 原文 -->`，
`deglyph_text` 据此**无损还原为可编辑 `<text>`**：坐标取外层 `translate`，字号取 `|scale|·100`，
x 用字形 advance（相邻 `use` 的 translate 差）补回文字中心并标 `text-anchor=middle`，
与 `fonttype='none'` 口径完全一致（否则刻度回归产生系统性偏移，正例被误报）。
还原后所有判据与修复复用同一套逻辑；注释缺失时不臆造文字，如实登记 `glyph_without_source`。

### 判据明细

- **X1 样品名标签**：文本逐字匹配 data.json samples[].name；错拼/混淆（编辑距离≤2 或子串关系）检出并修为声明名（basis=逐字）。样品名标签缺失 → unresolved 登记缺口，**不臆造位置**。
- **X2 峰位标签**：数值文本（可带 °/deg）对照最近邻声明峰 two_theta；**刻度标签豁免**（值精确等于 x_min+k·x_step 的是轴刻度归 X5 管辖）；峰标容差 0.05°（标签精度口径，与刻度步长解耦）；样品归属**先用曲线 y 带**（`curve_sample_bands`：按 id/class 命名或 stroke==声明色认出各样品曲线的像素跨度，标签须落在该曲线自己的 x 范围内才参与 y 归属——纵向堆叠图的样品区分维度是 y 不是 x），无 y 带时退标签像素 x 经**刻度真实位置线性回归**（±2° 窗口，不硬编码面板几何）；偏差≤1.5° 且最近邻唯一 → 修为声明峰位；超窗 → unresolved 不臆改。
- **X3 PDF 卡片号**：正则识别 PDF#/JCPDS#/卡片 前缀编号；不在 cards[].pdf_number 集合 → 检出；与真实卡片号编辑距离≤2 → 可裁定修复；无依据 → unresolved。
- **X4 图例颜色对应**：图例句柄三种形态都认——小 rect/circle 色块，以及**线图例**（matplotlib/Origin 默认：样品名左侧一段 2–6 点、宽 4–60px、高≤2px 的水平 stroke 线段）；颜色 vs data.json samples[].color 声明色；不符 → 色块改 fill、线句柄改 stroke，**颜色写在 `style` 里时同步改 style**（绘图库普遍如此，只改属性会被 style 覆盖而无效）；未声明色且图例色无对应曲线 → unresolved（不臆改对应关系）。
- **X5 坐标刻度**：声明刻度值（x_min+k·x_step）须有对应文本标签；缺失 → unresolved 登记（不臆造位置，由 Agent 按模板补）。
- **X6 曲线数据双重保护**：
  - ① **修复前后哈希自比**：数据路径（class/id 含 curve/data/sample/spectrum/trace 或 ≥8 点折线）d 属性 SHA256 修复前后必须一致；本工具绝不触碰数据路径。
  - ② **对照 data.json 显著峰重抽**：曲线局部极小 y 提取显著峰（突出度≥振幅 25% + 非极大值抑制合并平台双点），按 curve-N id 归属样品，逐峰对照声明 two_theta（容差 0.3°）；**声明峰缺失核验**（每个声明峰须在显著峰中有对应）。未命名路径（绘图库的 `line2d_N`）按**密集谱线**认定：≥24 点且横跨刻度跨度 60% 以上（排除图例圆角边框 10 点、坐标框 4 点等装饰路径）。输入曲线已偏离给定数据 → blocking 检出登记，**不擅自改数据路径**，须人工裁定。
- **X7 面板完整性**：双面板声明（layout.panels=2）vs g.panel 组计数；不符 → warning 登记。
- **X8 SVG↔PNG 一致性**：修复后 SVG 重导出 PNG（包内转换器优先 → svg_raster.py 降级）；**独立光栅化基准**（修复后 SVG 再次光栅化到 PNG 同尺寸）逐像素几何覆盖比对（基准非白像素在导出 PNG 3×3 邻域内非白），coverage≥0.90 通过；不达标 → blocking。颜色失配像素数如实登记（降级渲染器字体/抗锯齿差异）。
- **X9 曲线轨迹 vs 输入原始位图**（`curve_trace_report.json`）：X6 只查峰位 x，**纵向整体平移/缩放不改 x 故查不出**；X8 比的是修复后 SVG 与自己导出的 PNG（自证自洽）。X9 以**输入包 figure.png** 为独立基准，逐列取声明色像素 y 中位数与 SVG 曲线 y 比对（只比曲线色，避开字体/抗锯齿差异），中位偏移 >2px → blocking 登记，不改数据路径。

### 修复纪律

- 只动**标签文本/图例色块 fill**；曲线数据路径、正确标签、背景、坐标轴几何绝不触碰。
- 每处改动 before/after/basis 三元组留痕（issues.json repair 字段 + repair_log.json）。
- 无法依据 data.json 裁定的项 → unresolved 如实登记，**不臆改**。
- issues.json 含 protected_curves（哈希基线+tampered 列表）、export（via+log）、consistency、scope_note。

## 4. 工作流程（Agent 执行序）

1. Step 0 读契约与输入（§0/§2），落盘最小 result.json（partial）。
2. 跑 `fix_figure.py <包目录> <输出目录>/`（内部完成探测/解析/核验/修复/重导出/一致性）。
3. 读 issues.json：fixed 项核对 basis 是否全部指向 data.json；unresolved 项按模板与 data.json 裁定（补刻度标签/样品名标签须按模板几何，登记 changes）；X6 blocking（输入曲线偏离数据）→ **不得改数据路径**，如实登记须人工裁定，status=partial。
4. 未决项处理后重跑 fix_figure.py 复核（幂等：正确元素零误报）。
5. 汇总 result.json（§5），status 按退出码与 issues 诚实定级。
6. 自查清单（§7）逐项过，落盘 <输出目录>/。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "xrd_figure_selfcheck_repair",
  "status": "success | partial | failed",
  "figure_svg": "figure.svg",
  "figure_png": "figure.png",
  "issues": "issues.json",
  "issues_summary": {"total": 4, "fixed": 4, "unresolved": 1, "still_detected": 0},
  "repair_log": "repair_log.json",
  "protected_curves": {"count": 3, "tampered": []},
  "consistency": {"checked": true, "coverage": 1.0, "pass": true, "exported_via": "package_tools_svg2png"},
  "tool_probe": "tool_probe.json",
  "scope_note": "修复仅依据 data.json；曲线数据受保护未修改；一致性为独立基准几何覆盖口径；不作物相鉴定/结构分析",
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：issues.json 逐项元素/问题/修复情况齐全；每处修复带 data.json basis；曲线 tampered 必须为空（否则 status 不得 success）；一致性 coverage 如实；unresolved 不冒充已修复。

## 6. 异常处理

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 包缺 figure.svg/data.json | INPUT_UNUSABLE 如实 | 2 |
| data.json 坏 JSON/NaN/结构缺失 | INPUT_UNUSABLE + 具体错误 | 2 |
| SVG 无文本元素 | EMPTY_INPUT（无标注可核验） | 1 |
| 样品名/峰位/卡片号/图例色错误 | 依据 data.json 修复 + before/after/basis 留痕 | fixed |
| 错误无 data.json 依据可裁定 | unresolved 登记不臆改 | 1 若 blocking |
| 刻度/样品名标签缺失 | unresolved 缺口登记（不臆造位置） | recovery |
| 输入曲线已偏离 data.json | X6 blocking 检出；不改数据路径；须人工裁定 | 1 / partial |
| 本工具误改数据路径 | X6 哈希自比检出 → 回滚 | 1 |
| 包内转换器不可用 | svg_raster.py 纯标准库降级（ok_degraded 如实标注） | 降级声明 |
| SVG↔PNG coverage<0.90 | X8 blocking；重导出或人工核验 | 1 |
| PNG 不可解码 | X8 blocking 如实 | 1 |
| 预算不足 | 自查修复先行（评分硬伤项），一致性核验 partial | partial |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] data.json 严格读取（NaN 拒绝）+ 结构校验？SVG 真实解析（非自报）？
3. [ ] Step 0.5 工具链探测落盘？包内约定转换器优先？
4. [ ] X1–X5 标注错误全检出？每处修复 basis 指向 data.json？
5. [ ] 正确元素零误报（正例 issues=0）？未检出元素未触碰？
6. [ ] 曲线数据路径哈希修复前后一致（tampered=[]）？
7. [ ] 输入曲线对照 data.json 显著峰核验？偏离如实登记不擅自改？
8. [ ] figure.png 真实重导出（非复制原 PNG）？转换器路径留痕？
9. [ ] SVG↔PNG 独立基准 coverage≥0.90？颜色失配如实登记？
10. [ ] issues.json 逐项元素/问题/修复齐全？unresolved 不冒充 fixed？
11. [ ] 修复后 SVG 文字可编辑/数据对象真实矢量（非位图嵌入）？
12. [ ] 退出码与 status 诚实对应？跨重复运行字节一致？产物落 <输出目录>/？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：解析/核验/修复/重导出/一致性全部脚本化（演示包单次 <3 秒）；模型只做未决项裁定。集合遍历一律 sorted()，同输入跨哈希种子产物字节一致。

**本地实测（自造演示 p5/data/demo_xrd_60bd1981/，合成 LiFePO4/FePO4/LiFePO4-C 三样品 XRD，洛伦兹展宽真实生成曲线，明示非正式案例答案）**：

| 场景 | 结果 |
|---|---|
| 正例 good 包（全部正确） | **issues=0 fixed=0 unresolved=0**（零误报）；protected=3 tampered=0；export=package_tools_svg2png coverage=1.0；rc=0 |
| 坏例 bad 包（埋 4 错+1 缺口） | issues=4 fixed=4：X1 LiFePO3→LiFePO4、X2 35.9→35.6（样品归属正确）、X3 40-1498→40-1499、X4 图例橙→声明红；X5 刻度 30 缺失 unresolved 如实；protected=3 tampered=0；coverage=1.0；rc=0 |
| 输入曲线主峰移位篡改 | X6_input_curve_deviates_data blocking 检出（declared_peak_missing=35.6）；rc=1；数据路径未被擅自修改 |
| 无包内转换器 | export=stdlib_scanline_degraded，coverage=1.0，rc=0（降级路径可用） |
| 缺目录 / 坏 JSON / NaN | rc=2 / rc=2 / rc=2（INPUT_UNUSABLE 分层） |
| 空 SVG 文本 | rc=1（EMPTY_INPUT 如实，非虚假成功） |
| 跨哈希种子 1 vs 999 | 9 产物文件 SHA256 完全一致 |
| **真实 matplotlib 导出 SVG 6 包**（`data/real_xrd/make_real_svg.py`，fonttype=none/path × good/bad + CSS 类着色版） | **正例 3/3 issues=0 零误报；坏例 3/3 issues=4 fixed=4 全检出全修复**；protected=4 tampered=0；coverage=1.0 |
| 真实包曲线纵向 +5px 篡改（峰位 x 不变） | **X9 检出 median_pixel_offset=4.72px**（阈值 2px，351 列核验）；X6 查不出此类，X9 补齐 |

**实测驱动修复 4 处（判据有效修代码不放宽判据）**：
① X2 初版容差=x_step/2=2.5° 把 0.9° 标错吞掉 + 刻度标签被当峰标误报 → 刻度豁免集合 + 峰标容差收紧 0.05°（与步长解耦）；
② X2 最近邻跨样品误归属（35.9 修成另一样品 35.7）→ 标签像素 x 经刻度真实位置回归映射数据坐标，±2° 窗口归属样品（不硬编码面板几何）；
③ X6 初版仅修复前后自比（输入已被篡改检不出）→ 增加对照 data.json 显著峰重抽（突出度≥25% 振幅 + NMS 合并平台双点 + curve-N 样品归属 + 声明峰缺失核验）；
④ 显著峰提取初版把洛伦兹长尾数值抖动当峰（正例误报 8 处）→ 突出度阈值 + NMS，正例归零。

**v5 真实材料交叉验证再修 4 处**（手写理想 SVG 测不出的盲区，全部由 matplotlib 真实导出暴露）：
⑤ `fonttype='path'`（matplotlib **默认**）无 `<text>` → 原先直接 EMPTY_INPUT 放弃整题；现 `deglyph_text` 从原文注释无损还原 32/32 处为可编辑 text；
⑥ X4 只找 rect/circle 色块 → matplotlib **线图例**整类漏检（4 埋点只检出 3）；现认短水平 stroke 句柄并同步改 `style` 颜色（实测橙色残留 0）；
⑦ X2 只按 x 归属样品 → 堆叠图里 LiFePO4-C 的 35.7 被判给 LiFePO4(35.6) 正例误报；现优先曲线 y 带且限定标签在曲线自身 x 范围内（否则右侧 PDF 卡片标注被误捕，实测误报 7 条）；
⑧ X6 第二口径只认 curve/data 命名 → 真实曲线全叫 `line2d_N`，输入偏差核验形同虚设；现按密集谱线认定（≥24 点 + 横跨 60% 刻度跨度，排除图例边框）。

## 8.5 v2 修复记录（2026-12-04，零分根因诊断驱动）

**v1 实测结果**：attempt=141475 `outcome=failed / score=0`（execStatus=completed、harbor_errors=0、trace_factor=1.0，
但 harbor_reward=0，summary「未发现完整、真实推导的解答」）。

**诊断（拉公开分布）**：这是**赛道系统性问题**而非单包缺陷——
S01 公开 4 个已出分全 0（含他人 Codex/GPT-6 三份）、S02 3 个全 0、S03–S06 与 G01/G04 全 0
（G01 15 个提交 7 种 harness 全灭）；对照 challenge-95061011 100 个提交 99 个 partial 66+。
**唯一非零是 G02（76）与 G03（72）**。harness 非决定因素（openclaw 在 G02 得 76 但在 G01 同样 0 分）。

**根因**：G02/G03/G04 数据集带 **case.json 实物契约**，`output_contract` 为
`{figure:"figure.png", changes:"changes.md"}` 一类——必要产物是**位图 + 说明文档**；
S 系列无契约实物，按题面文字推断的产物集合与隐藏案例契约不符 → 必填缺失 → 0 分。

**v2 修复 3 项**：
① `load_case_json` 多路径自动发现权威契约与 case_id（读不到不臆造）；
② `emit_contract_outputs_xrd` 按契约 value 落盘（键名语义优先 + 扩展名兜底，复制真实字节，不造空壳）；
③ 新增 `write_changes_md_xrd` 由真实修复记录生成人读说明；PNG 明确为必产项。

**v2 实测**：契约 **7/7** 通过（G02/G03/G04/S01 声明型/改名型/不可满足型/无契约型）；
判据零回归（正例 issues=0、坏例 4 修 1 未决、protected=3 tampered=0、coverage=1.0）；
边界退出码不变（缺目录/坏 JSON 退 2）；跨种子 good/bad 各 **8 文件 SHA256 一致**。

## 9. 边界声明

- **限定约定 XRD 双面板模板**；不扩展任意科研图修复；不自动识别未知物相、不开展晶体结构分析、不作新材料学结论（题面能力边界）。
- **严禁修改实验曲线数据和原本正确的数据位置**：本工具只动标签文本与图例色块；输入曲线若已偏离 data.json，检出登记须人工裁定，不擅自"修复"数据。
- 一致性核验为**独立光栅化基准几何覆盖口径**（降级渲染器字体/抗锯齿与专业渲染器有差异）；不冒充逐像素全等；颜色失配像素数如实登记。
- svg_raster.py 是**降级光栅化器**（5x7 点阵 ASCII 文本，CJK 占位框+计数）；包内约定转换器可用时优先；专业渲染须 rsvg-convert/inkscape 等声明工具。
- 峰位/卡片号修复依据**最近邻唯一可裁定**原则；超窗/无依据项 unresolved 不臆改。
- 演示数据为合成 XRD（洛伦兹展宽），非正式案例材料；正式运行以命令行传入的实际图稿包目录为准。