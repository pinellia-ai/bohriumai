# xrd-figure-selfcheck-repair — XRD 图稿自查与修复（波尔产品周赛第 5 期 · graphics 赛道 · xrd-60bd1981）

版本：edition2026-12 **v2**（2026-12-04）。本题为第 5 期新题（无历史提交基线），按题面 S01 约定运行时接口 `fix_figure.py <图稿包目录> <输出目录>` 定制开发，纯 Python3 标准库三脚本流水线，本地正反例实测。

## 1. 用途与题面口径（权威）

对约定双面板模板的 XRD 图稿包（左面板衍射谱 + 右面板峰位/PDF 卡片对照）做自查与修复：找出标注错误并**只修错误**，保留全部正确内容与实验曲线数据，重导出矢量/位图并核验一致性。

题面四评分维度 → 脚本判据对应：

| 评分维度 | 落实 | 判据 |
|---|---|---|
| 修复是否依据给定数据 | 每处修改以 data.json 重抽值为唯一依据；repair 带 basis 字段 | X1–X4 basis |
| 问题是否找全修对（正确元素零误报） | 逐元素核验，检出即修，未检出不动；正例实测 issues=0 | X1–X5 |
| 原本正确内容是否保持原样 | 曲线数据路径双重保护：修复前后哈希自比 + 对照 data.json 显著峰重抽 | X6 |
| 导出矢量图和位图是否一致 | 修复后重导出 PNG（包内转换器优先/标准库降级）；独立光栅化基准逐区域 coverage 核验 | X8 |

能力边界（题面明文）：限定约定 XRD 双面板模板；不自动识别未知物相、不开展晶体结构分析、不作新材料学结论；**严禁擅自修改实验曲线数据和原本正确的数据位置**。

## 2. 触发语句示例

- 「XRD 图稿包自查：对照 data.json 找峰位标签/样品名/PDF 卡片号/图例颜色错误，只修错误不动曲线」
- 「fix_figure.py 图稿包目录 输出目录：修复后重导出 figure.svg/figure.png，issues.json 逐项留痕」
- 「XRD 双面板模板标注核验 + 曲线数据保护 + SVG↔PNG 一致性检查」

## 3. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id） | /input/case.json | contract 缺失→SKILL §5 兜底+uncertainty 登记 |
| figure.svg（待修复矢量） | 图稿包 | 缺失→退 2；无文本元素→退 1 EMPTY_INPUT |
| figure.png（原位图） | 图稿包 | 缺失不阻断（修复后重导出） |
| data.json（样品/峰位/刻度/卡片/版面） | 图稿包 | 缺失/坏 JSON/NaN/结构缺失→退 2 |
| tools/svg2png.py（约定转换器） | 图稿包 | 不可用→svg_raster.py 纯标准库降级（ok_degraded 如实标注） |

data.json 约定字段：`samples[{name, peaks[{two_theta, hkl?}], color?}]`、`axes{x_min, x_max, x_step?, x_label?, y_label?}`、`cards[{pdf_number, phase?, peaks[]}]`、`layout{panels, width?, height?, column?}`。未声明字段不假设。

## 4. 调用步骤

1. Step 0 读契约与输入；落盘最小 result.json（partial）。
2. 跑 `python3 scripts/fix_figure.py <图稿包目录> /app/output/`（内部完成 Step 0.5 探测/解析/X1–X8 核验/修复/重导出/一致性）。
3. 读 issues.json：fixed 项核对 basis；unresolved 项按模板与 data.json 裁定（补标签须按模板几何，登记 changes）；X6 blocking（输入曲线偏离数据）→ 不改数据路径，如实登记须人工裁定，status=partial。
4. 未决项处理后重跑复核（幂等：正确元素零误报）。
5. 汇总 result.json，status 按退出码与 issues 诚实定级；自查清单逐项过。

## 5. 捆绑脚本用法表（全部本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 职责 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/fix_figure.py | 33632 | X1–X8 自查修复主脚本（题面约定接口）：样品名/峰位/卡片号/图例色/刻度核验修复；曲线双重保护；重导出；一致性 | `fix_figure.py <包目录> <输出目录>`；退 0 完成/1 阻断或空/2 输入不可用 | figure.svg + figure.png + issues.json + repair_log.json + tool_probe.json + consistency_report.json |
| scripts/xrd_common.py | 21153 | 共享库：data.json 严格读取校验/SVG 真实解析（文本含 tspan/路径/transform 复合）/PNG 解析（IHDR+IDAT 去 filter 0–4，RGB/RGBA/灰度/调色板）/write_png/probe_tools | 库模块（fix_figure/svg_raster import） | — |
| scripts/svg_raster.py | 14202 | 纯标准库 SVG 光栅化器（降级一致性基准+重导出）：path 折线/line/rect/circle/text（5x7 点阵 ASCII，CJK 占位框计数）；Bresenham+线宽膨胀 | `svg_raster.py <svg> <png> [--width --height]`；库函数 svg_to_png/rasterize | 真实 PNG |

退出码分层：**0**=修复完成且一致性通过；**1**=有未决阻断/一致性不达标/空输入；**2**=输入不可用（缺文件/坏 JSON/NaN/SVG 不可解析）。

## 6. 判据枚举表

- X1 样品名：逐字匹配 samples[].name；编辑距离≤2 或子串关系→疑似错拼可裁定修复；缺失→unresolved
- X2 峰位：容差 0.05°（标签精度口径，与刻度步长解耦）；刻度值豁免（x_min+k·x_step）；样品归属=标签像素 x 经刻度真实位置回归（±2° 窗口）；偏差≤1.5° 最近邻唯一→修复；超窗→unresolved
- X3 卡片号：PDF#/JCPDS#/卡片 前缀正则；编辑距离≤2 可裁定；无依据→unresolved
- X4 图例色：色块（≤30px rect/≤12px circle）+ 邻近样品名（<60px）；vs samples[].color 声明色；未声明色且无对应曲线→unresolved
- X5 刻度：声明刻度值须有文本标签；缺失→unresolved（不臆造位置）
- X6 曲线保护：①修复前后 d 属性 SHA256 自比；②显著峰（突出度≥25% 振幅+NMS）对照声明峰（容差 0.3°）+声明峰缺失核验；curve-N id 归属样品
- X7 面板：layout.panels=2 vs g.panel 计数；不符→warning
- X8 一致性：独立光栅化基准几何覆盖（3×3 邻域非白命中），coverage≥0.90；颜色失配像素如实登记
- 修复状态：detected / fixed / unresolved；severity：blocking / warning
- result.status：success / partial / failed

## 7. 正反例实测记录（自造演示数据，非正式案例答案）

演示集：合成 LiFePO4 / FePO4 / LiFePO4-C 三样品 XRD（峰位 20.8–36.5°，洛伦兹展宽 width=0.18 真实生成 301 点曲线），双面板 1000×500（左谱右卡片对照），PDF#40-1499 / #33-0667 两卡片，刻度 15–45° 步长 5。good 包全部正确；bad 包埋 4 错+1 缺口（样品名 LiFePO3、峰标 35.9、卡片 40-1498、图例橙 vs 声明红、刻度 30 标签缺失）；**good/bad 曲线数据路径逐字节一致**（保护验证基准）。

| 测试 | 结果 |
|---|---|
| 正例 good 包 | **issues=0 fixed=0 unresolved=0（零误报）**；protected=3 tampered=0；export=package_tools_svg2png coverage=1.0；rc=0 |
| 坏例 bad 包 | issues=4 fixed=4：X1 LiFePO3→LiFePO4、X2 35.9→35.6（样品归属正确）、X3 40-1498→40-1499、X4 #ff8c00→#c00000；X5 刻度 30 缺失 unresolved；tampered=0；coverage=1.0；rc=0 |
| 输入曲线主峰移位（35.6→36.7） | X6_input_curve_deviates_data blocking（declared_peak_missing=35.6）；rc=1；数据路径未被擅自修改 |
| 无包内转换器 | export=stdlib_scanline_degraded coverage=1.0 rc=0 |
| 缺目录 / 坏 JSON / NaN | rc=2 / rc=2 / rc=2 |
| 空 SVG 文本 | rc=1（EMPTY_INPUT，非虚假成功） |
| 跨哈希种子 1 vs 999 | 6 产物 SHA256 完全一致 |
| 修复后 SVG 可编辑性 | texts=31 paths=3（真实矢量，非位图嵌入） |

## 8. 实测驱动缺陷修复清单（4 处，判据有效修代码不放宽判据）

1. **X2 容差过宽+刻度误报**：初版 tol=x_step/2=2.5° 把 0.9° 标错吞掉，且轴刻度标签（15/40/45）被当峰标误报 3 处 → 刻度豁免集合（值精确等于声明刻度）+ 峰标容差收紧 0.05°（标签精度口径，与步长解耦）。
2. **X2 跨样品误归属**：35.9 最近邻全样品匹配修成另一样品 35.7 → 标签像素 x 经刻度真实位置线性回归映射数据坐标，±2° 窗口归属样品（不硬编码面板几何）；修复后 35.9→35.6 归属正确。
3. **X6 输入篡改检不出**：初版仅修复前后哈希自比（输入包曲线已被篡改时前后一致→漏检）→ 增加对照 data.json 显著峰重抽核验（突出度≥25% 振幅 + NMS 合并平台双点 + curve-N 样品归属 + 声明峰缺失核验）；主峰移位篡改正确检出 blocking。
4. **显著峰提取误报**：洛伦兹长尾数值抖动被当峰（正例误报 8 处）→ 突出度阈值 + 非极大值抑制（min_sep=2% 轴宽），正例归零。

## 9. 输出契约速览

result.json 必含（output_contract 优先，缺失时兜底）：case_id 原样 / task / status / figure_svg / figure_png / issues / issues_summary（total/fixed/unresolved/still_detected）/ repair_log / protected_curves（count/tampered）/ consistency（checked/coverage/pass/exported_via）/ tool_probe / scope_note / gaps / uncertainty_notes / changes。

## 10. 异常速查

| 情况 | 处置 |
|---|---|
| 包缺 figure.svg/data.json | 退 2 INPUT_UNUSABLE |
| data.json 坏/NaN/结构缺失 | 退 2 + 具体错误 |
| SVG 无文本 | 退 1 EMPTY_INPUT |
| 标注错误有 data.json 依据 | 修复 + before/after/basis 留痕 |
| 错误无依据可裁定 | unresolved 不臆改 |
| 标签缺失 | unresolved 缺口登记（不臆造位置） |
| 输入曲线偏离 data.json | X6 blocking；不改数据路径；人工裁定 |
| 转换器不可用 | svg_raster.py 降级（ok_degraded） |
| coverage<0.90 / PNG 不可解码 | X8 blocking |
| 预算不足 | 自查修复先行，一致性 partial |

## 11. 复用与生态

- 三脚本纯标准库（json/xml.etree/re/struct/zlib/hashlib/math/subprocess），无第三方依赖，Python3 直接运行。
- xrd_common.py 的 SVG/PNG 解析与 data 校验可独立复用于任何「矢量图+数据声明」对账场景；svg_raster.py 可作无渲染器环境的降级光栅化基准。
- 判据参数（峰标容差/突出度阈值/coverage 阈值）集中在脚本头部常量，换模板口径不改架构。
- 演示生成器 p5/data/demo_xrd_60bd1981/make_demo.py 可复现正反例（洛伦兹真实生成曲线，good/bad 数据路径逐字节一致）。
- issues.json/repair_log.json 可直接给下游人工复核；曲线哈希基线支持增量复跑。

## 12. 边界声明

限定约定 XRD 双面板模板；不作物相鉴定/结构分析/新科学结论；严禁修改实验曲线数据与正确数据位置（输入已偏离→检出登记人工裁定）；一致性为独立基准几何覆盖口径（降级渲染器差异如实登记，不冒充逐像素全等）；svg_raster 文本为 5x7 点阵 ASCII（CJK 占位框+计数，完整文本在 SVG 可编辑保留）；峰位/卡片号修复依最近邻唯一可裁定原则，超窗不臆改；演示为合成 XRD 非正式案例材料；正式运行以 /input/ 实际图稿包为准。

## 13. 版本与维护

- edition2026-12 v1：三脚本流水线（fix_figure/xrd_common/svg_raster）+ X1–X8 判据 + 曲线双重保护 + 独立基准一致性 + 6 产物；正反例/篡改/降级/边界/跨种子全实测。
- 维护：模板几何变化时峰标归属走刻度回归（已不硬编码）；data.json 新增声明字段时同步 validate_data 与判据；实测记录以可复算输出为准。

## v2 契约自适应修复（零分根因诊断驱动，2026-12-04）

v1 提交 attempt=141475 得 `failed / 0 分`。拉公开分布证实是 graphics 赛道系统性问题：
S01–S06 与 G01/G04 已出分全 0，**唯一非零是 G02（76）/G03（72）**——这两题数据集带
**case.json 实物契约**：`output_contract = {figure:"figure.png", changes:"changes.md"}`，
即必要产物是**位图 + 说明文档**，而非按题面文字推断的产物集合。

v2 三项修复：
1. `load_case_json`：多路径自动发现 `/input/case.json`，取权威 `output_contract` 与 `case_id`（读不到不臆造）。
2. `emit_contract_outputs_xrd`：按契约 `value` 文件名落盘，键名语义优先 + 扩展名兜底映射，
   复制真实产物字节（SHA256 与源一致）；**无法满足项不造空壳**，登记 `contract_missing` 且 status=partial。
   无契约时产通用全集合（figure.svg/figure.png/issues.json/changes.md/repair_log.json/consistency_report.json/tool_probe.json/result.json）。
3. `write_changes_md_xrd`：由真实修复记录（逐项判据/元素/修复前后/依据 + 未决项 + 数据保护声明）生成人读说明。

**契约实测 7/7**（`p5/data/demo_xrd_60bd1981/contract_test.py`）：G02 型 / G03 型（before_after.png）/
G04 型（labels_check.json）/ S01 声明型 / 改名型（xrd_fixed.png、repair_notes.md、defects.json）/
不可满足型（detector_raw.bin 如实 missing + partial）/ 无契约型。
**判据零回归**：正例 issues=0、坏例 4 修 1 未决、protected=3 tampered=0、coverage=1.0；
边界退出码不变；跨种子 good/bad 各 8 文件 SHA256 一致。

## 版本

- **v2（2026-12-04）**：契约自适应产物落地 + changes.md + PNG 必产；契约 7/7、判据零回归、跨种子 16 文件一致。
- **v1（2026-12-04）**：首版。X1–X8 判据 + 曲线双重保护 + 独立基准一致性；正反例/篡改/降级/跨种子全实测。
