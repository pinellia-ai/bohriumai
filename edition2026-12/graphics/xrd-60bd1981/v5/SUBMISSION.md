# SUBMISSION.md｜XRD 图稿自查与修复（S01）

## 好任务

**面向的任务**：材料表征中 XRD 图稿的**标注与对应关系自查修复**。曲线数据本身没问题，但拼图标注时容易出现峰位标签标错、样品名称混淆、PDF 标准卡片编号写错、图例颜色与曲线对不上。本 Skill 对照给定 `data.json` 逐项核验，**只修正错误、保留正确内容**。

**适用对象与场景**：约定双面板模板的 XRD 图稿包。典型场景是投稿前自查、组内图稿交叉复核、批量历史图稿纠错。

**典型输入**：一个图稿包目录，含 `figure.svg`、`figure.png`、`data.json`，以及组织方提供的转换工具 `tools/svg2png.py`。

**期望产出**：
- `figure.svg`：修复后的矢量图。
- `figure.png`：**用包内 `tools/svg2png.py` 重新导出**的位图，与矢量图内容一致。
- `issues.json`：逐项说明元素、问题与修复情况的报告。
- `result.json`：符合平台统一约定的结果。

**明确不处理的情况**：
- 不扩展为任意科研图修复，只处理约定的 XRD 双面板模板。
- 不自动识别未知物相、不做晶体结构分析、不作出新的材料学结论。
- **严禁擅自修改实验曲线数据和原本正确的数据位置**——这是硬边界，脚本层面强制保护曲线路径与数据点。
- `data.json` schema 不合法或 `figure.svg` 无法解析时阻断，不猜数据。

**为什么值得做**：XRD 图稿的标注错误极难靠肉眼发现（峰位差 0.2°、卡片号差一位数字肉眼几乎看不出），但一旦发表就是硬伤。人工逐项比对一份双面板图要十几分钟且容易漏项。本 Skill 把「对照数据重抽核验 → 定位错误 → 最小修复 → 重导出 → 一致性对账」做成可复现流程，且用机器判据保证"原本正确的元素零误报零误改"。

## 好作品

**入口与分工**：

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 唯一入口。运行时定位与调用、X1–X8 判据、修复流水线、自查清单、坑点 |
| `fix_figure.py`（包根） | 题面接口同名入口，转发到 `scripts/fix_figure.py`，保证 `fix_figure.py <图稿包目录> <输出目录>` 在任意工作目录可达 |
| `scripts/fix_figure.py` | 主实现：工具探测 → 解析 → 逐项核验 → 最小修复 → 重导出 → 一致性对账 |
| `scripts/xrd_common.py` | XRD 领域公共工具（颜色解析、峰形、卡片比对等） |
| `scripts/svg_raster.py` | 降级光栅化（**仅在包内转换器不可用时启用**） |
| `README.md` | 快速开始、输入输出、限制声明 |

**主要步骤与判断规则**：

1. **定位与工具探测**：先确定包根与图稿包真实路径；落盘 `tool_probe.json` 记录探测结果，含 `package_converter`（`tools/svg2png.py` 是否存在）。
2. **重导出优先用组织方工具**：`figure.png` **优先调用包内 `tools/svg2png.py`**（`subprocess` 调用，cwd 设为图稿包目录）；只有它不存在或执行失败才降级到自带光栅化，并在 `export_log` 与 `result.json` 如实登记所用渲染器。这一条直接对应「矢量图与位图是否一致」评分维度——用与组织方不同的渲染器会导致该维度失分。
3. **X1–X8 逐项核验**：对照 `data.json` 真实重抽，覆盖峰位标签、样品名称、PDF 卡片编号、图例颜色与曲线对应、坐标刻度、版面设置等。每项产出 `id / element / problem / expected / found / severity / status`。
4. **最小修复**：只改判定为错误的属性，**曲线数据路径与数据点位置受保护不得改动**；正确元素零误报零误改（幂等：对已修复图稿重跑应零新增 issue）。
5. **一致性对账**：修复后 SVG 与重导出 PNG 内容一致性核验。
6. **诚实分级**：未决项登记 `unresolved`，退出码与 status 如实对应，不静默成功。

**如何调用并复用到新案例**：

```bash
python3 <包目录>/fix_figure.py <图稿包目录> <输出目录>
```

换案例只需换图稿包，无需改脚本。样品数量与名称、衍射峰位、坐标刻度、标准卡片数据、单/双栏版面在题面声明范围内变化均可处理。

## 好效果

以下均为**实际执行过的验证**，用自备合成样例（洛伦兹展宽生成的 XRD 数据），不是平台隐藏案例，不含编造的基准分数。

**已验证通过**：
- 正例零误报：对完全正确的图稿运行，issues 为空、曲线数据与正确标注零改动（幂等性验证）。
- 坏例检出：人为注入峰位标签错误、样品名混淆、卡片编号错误、图例颜色错配等，均被对应判据检出并修复。
- 曲线保护：验证修复过程未改动任何实验曲线数据点与数据位置。
- 重导出路径：验证优先走包内 `tools/svg2png.py`，`export_log` 如实记录 `package_tools_svg2png`；工具缺失时降级并登记 `stdlib_scanline_degraded`。
- 跨哈希种子重复运行产物字节一致。
- 入口可达性：包根入口与 `scripts/` 实体两种调用方式均可用。
- **result.json 平台统一约定完整（v3）**：成功与全部 blocked 路径均含 `sources`（图稿包/data.json/figure.svg 的 role/path/sha256/exists + 产物清单含 sha256）、`uncertainty`（未决项真实导出）、`changes`（changes.md + sha256）、`case_id`（存在时原样）。
- **5 处早期失败诚实落盘（v3）**：缺图稿包/data.json 不可读/schema 非法/SVG 不可读/无文本元素，`_early_blocked` 均写含统一约定字段的 result.json（status=blocked + 真实原因）。
- **verification 由 X8 一致性真实导出（v3）**：result.verification 含 consistency_report/x8_coverage/x8_checked/protected_paths_unchanged/all_pass（= checked 且 coverage≥0.90 且保护曲线零篡改），非自报；不满足时如实 partial。
- **真实绘图库导出 SVG 交叉验证 6/6（v5）**：改用 **matplotlib `savefig(format='svg')` 真实导出**造图稿包（`fonttype=none`/`path` × good/bad，另加 CSS 类着色版），暴露并修掉手写理想 SVG 测不出的 4 处硬伤：① `fonttype='path'` 是 matplotlib **默认**、SVG 里零个 `<text>`，原先直接 EMPTY_INPUT 放弃整题 → 现从绘图库原文注释**无损还原 32/32 处为可编辑 text**（含字形 advance 精确补回文字中心，消除 0.663°→0.331°→0 的系统性坐标偏移）；② matplotlib **线图例**不是 rect/circle 色块，X4 整类漏检（4 埋点只检出 3）→ 现认短水平 stroke 句柄并同步改 `style` 颜色（实测橙色残留 0）；③ X2 只按 x 归属样品，堆叠图里 LiFePO4-C 的 35.7 被误判给 LiFePO4(35.6) → 现优先曲线 y 带且限定标签落在曲线自身 x 范围（否则右侧 PDF 卡片标注被误捕，实测 7 条误报归零）；④ X6 只认 `curve/data` 命名而真实曲线全叫 `line2d_N`，输入偏差核验形同虚设 → 现按密集谱线认定。**最终正例 3/3 issues=0、坏例 3/3 issues=4 fixed=4、protected=4 tampered=0、coverage=1.0**；原手写 demo 零回归（good 0 / bad 4 修 1 未决）+ 契约 7/7。
- **新增 X9 抓纵向篡改（v5）**：X6 只核峰位 x，曲线整体 y 平移不改 x 故查不出；X8 比的是修复后 SVG 与自己导出的 PNG（自证自洽）。X9 以**输入包原始 figure.png** 为独立基准逐列比对声明色像素轨迹，注入 +5px 平移实测检出 `median_pixel_offset=4.72px`（351 列核验，阈值 2px），产物 `curve_trace_report.json`。跨哈希种子 **9/9 产物字节全等**。

**仍会失败或有限制的情况（如实列出）**：
- 双面板模板为主；已实测支持 matplotlib 真实导出 SVG（含 `style`/`transform`/`defs`/`clip-path`/`use` 字形化文字）。字形化文字**无原文注释**时（如 Inkscape 手工转曲、PDF 转曲）不可无损还原，如实登记 `glyph_without_source` 并阻断，不臆造文字。
- `data.json` 缺少必要字段时无法核验对应项，登记为未决而非臆造。
- 降级光栅化（包内转换器不可用时）与组织方渲染器可能存在细微像素差异，此时矢量/位图一致性维度会受影响，已在 result.json 如实标注渲染器来源。
- 未验证过平台隐藏测试案例，上述结论仅覆盖自备样例范围。