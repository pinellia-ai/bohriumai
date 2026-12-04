# battery-cycle-plot — 电池充放电与循环性能作图（波尔产品周赛第 5 期 · graphics 赛道 · challenge-c855eb23）

版本：edition2026-12 **v2**（2026-12-04）。本题为第 5 期新题（无历史提交基线，`scoring.strategy=human_review_only`），按题面 S02 约定运行时接口 `plot_cycles.py <数据.csv> <要求.json> <输出目录>` 定制开发，纯 Python3 标准库四脚本流水线，本地正反例 + 篡改 + 坏图三重实测。

## 1. 用途与题面口径（权威）

把电池测试仪导出的充放电 CSV，按给定配置作循环性能图：左面板容量/比容量–循环曲线（可叠加充电），右面板库仑效率与容量保持率。全过程真实计算、真实矢量输出、图文独立几何对账。

题面四评分维度 → 脚本判据对应：

| 评分维度 | 落实 | 可核验产物 |
|---|---|---|
| 工步/阶段识别是否正确 | 列名变体归一 + 工步类型列/电流符号双口径；有循环列按列分组、无列按工步序列切分 | step_log.json 逐行 basis |
| 单位与比容量换算是否正确 | mAh/Ah/mAh·g⁻¹/Ah·g⁻¹/C 五档换算；配置声明优先、列名内嵌单位兜底、**无据不臆算** | metrics.basis.chain + unit_resolution |
| 指标是否服从配置口径 | capacity_type / coulombic_efficiency / retention_basis / cycle_numbering 一律以配置为准 | config_echo + 篡改实验 5/5 检出 |
| 缺失处理与标注一致 | 缺失 null + gaps 登记（不插值不补造）；SVG 几何反解逐点数值对账 | gaps.json + consistency_report A1–A8 |

能力边界（题面明文）：**遇到数据缺失时不得凭空补造测量结果；不得擅自改换配置指定的指标计算口径。**

## 2. 触发语句示例

- 「电池循环数据作图：按配置口径算比容量/库仑效率/保持率，产 figure.svg」
- 「plot_cycles.py 数据.csv 要求.json 输出目录：工步识别 + 单位换算 + 缺失登记」
- 「测试仪 CSV 列名不统一（Cycle_Index/Discharge capacity (Ah)），要按活性物质量换算比容量作循环图」
- 「核验这张循环性能图：图上曲线点是否与算出来的数值一致（几何反解对账）」

## 3. 输入清单与缺失处置

| 输入 | 来源 | 缺失处置 |
|---|---|---|
| case.json（output_contract/case_id） | /input/case.json | contract 缺失→SKILL §5 兜底 + uncertainty 登记 |
| 数据 CSV | /input/ | 缺文件→退 2；无数据行/0 字节→退 1 EMPTY_INPUT；无容量列→退 2 |
| 要求 JSON（配置） | /input/ | 缺文件/坏 JSON/NaN→退 2 |
| active_mass_g / active_mass_mg | 配置 | 缺失→降级绝对容量口径 + gaps + 图标 mass=unavailable；≤0 或非数→退 2 |
| capacity_unit | 配置 | 未声明→列名内嵌单位推断；无据→退 1 BLOCK（**绝不默认 mAh**）；多列冲突→须裁定 |

配置约定字段：`active_mass_g|active_mass_mg|active_mass_unit`、`capacity_unit`、`capacity_type`、`coulombic_efficiency`、`cycle_numbering`、`retention_basis`、`target_cycles?`、`figure_width_mm?`、`show_charge?`、`title?`、`cycle_boundary?`。未声明字段不假设。

## 4. 调用步骤

1. Step 0 读 `/input/case.json` 契约与输入清单；落盘最小 result.json（status=partial）。
2. 跑 `python3 scripts/plot_cycles.py <数据.csv> <要求.json> /app/output/`（内部完成列名归一/工步识别/循环切分/单位换算/指标计算/整齐刻度作图/缺失登记）。
3. 跑 `python3 scripts/audit_figure.py /app/output/` 做图文独立对账，读 consistency_report.json。
4. blocking 项处置：A3 数值不符→查单位/口径；A4 补造→删除补造点；A5 图文不符→修标注；A8 溢出→修轴范围。**不得通过放宽判据来"通过"。**
5. 读 gaps.json：缺失项如实写进 uncertainty_notes；单位无据/冲突项须人工裁定后再跑。
6. 汇总 result.json，status 按退出码与 blocking 诚实定级；自查清单 13 项逐项过。

## 5. 捆绑脚本用法表（全部本地实测跑通，纯 Python3 标准库）

| 脚本 | 字节 | 职责 | 用法 | 产物 |
|---|---|---|---|---|
| scripts/plot_cycles.py | 34167 | 主脚本（题面约定接口）：列名变体归一/工步识别/循环切分/五档单位换算/四类配置口径指标/整齐刻度双面板 SVG/缺失登记 | `plot_cycles.py <数据.csv> <要求.json> <输出目录>`；退 0 完成/1 无有效循环或空/2 输入不可用 | figure.svg + figure.png(可选) + metrics.json + step_log.json + gaps.json |
| scripts/audit_figure.py | 14979 | 图文独立对账器：A1 点数 / A2 刻度回归 / A3 逐点几何反解 / A4 缺失不上图 / A5 口径精确匹配 / A6 右面板点数 / A7 PNG 非空白 / A8 画布内 | `audit_figure.py <输出目录>`；退 0 全通过/1 blocking/2 输入不可用 | consistency_report.json |
| scripts/svg_raster.py | 14202 | 纯标准库 SVG 光栅化器（PNG 预览）：path 折线/line/rect/circle/text（5x7 点阵 ASCII，CJK 占位框计数）；Bresenham + 线宽膨胀 | `svg_raster.py <svg> <png> [--width --height]`；库函数 svg_to_png | 真实 PNG |
| scripts/xrd_common.py | 21153 | 共享库：SVG 真实解析（文本含 tspan/路径/transform 复合）/PNG 解析（IHDR + IDAT 去 filter 0–4，color_type 0/2/3/4/6）/write_png/probe_tools | 库模块（audit_figure/svg_raster import） | — |

退出码分层：**0**=作图完成；**1**=无有效循环/空输入/单位无据（阻断，落盘诊断产物）；**2**=输入不可用（缺文件/坏 JSON/NaN/质量无效/无容量列）。

## 6. 单位换算表（第 ② 维度）

| 单位 | → mAh 因子 | chain 留痕 |
|---|---|---|
| mAh | 1 | `mAh` |
| Ah | 1000 | `Ah→mAh×1000` |
| mAh/g（mAh·g⁻¹） | mass(g) | `mAh/g×mass(g)→mAh` |
| Ah/g | mass(g)×1000 | `Ah/g×mass(g)×1000→mAh` |
| C（库仑） | 1/3.6 | `C÷3.6→mAh` |

比容量 = 容量(mAh) / 活性物质量(g)。质量声明 mg 时 ÷1000 归一。**单位来源优先级：配置声明 > 列名内嵌推断 > 无据即阻断**（绝不默认 mAh）。

## 7. 配置口径枚举表（第 ③ 维度）

| 键 | 取值 | 默认 | 语义 |
|---|---|---|---|
| capacity_type | discharge / charge | discharge | 主曲线容量口径；y 轴标签与图例明示 |
| coulombic_efficiency | discharge/charge / charge/discharge | discharge/charge | CE 分子分母；图例括注定义 |
| cycle_numbering | from_1 / from_0 / csv_column | from_1 | 横轴编号；csv_column 保留非连续原号 |
| retention_basis | first / max / cycle_N / {"cycle":N} | first | 保持率分母；图例标 base= |
| target_cycles | 循环号列表 | 全部 | 只输出指定循环（基准按全量算） |
| figure_width_mm | 数值 | 180 | mm→px @96dpi，夹 640–1600 |
| show_charge | bool | false | 叠加充电虚线（y 轴范围自动涵盖） |

## 8. 判据枚举表（audit_figure A1–A8）

- **A1** 主曲线顶点数 == 有效循环数；圆点标记数同
- **A2** 从 SVG 真实刻度文本 + 像素位置最小二乘拟合像素→数据映射（不硬编码面板几何），落残差
- **A3** 每顶点像素反解回 (cycle_number, y_value) 与 metrics 比对；容差 = 0.02px 折算数据量（作图 %.2f 舍入必然误差）
- **A4** metrics 中 null 的循环不得出现在曲线顶点（补造检出）
- **A5** 精确解析 `key=value` 声明 + CE 图例括号内定义 + 保持率 base + y 轴口径词；**不做全文子串搜**
- **A6** CE / 保持率曲线点数 == 各自有效值数；有数据却无曲线即 blocking
- **A7** PNG 非白像素 >0 且各曲线色有真实像素计数（PNG 缺失不阻断，属可选产物）
- **A8** 全部文本与路径顶点在画布范围内

## 9. 输出契约

必要产物 `figure.svg`（真实矢量、文字可编辑）；可选 `figure.png`（降级光栅化预览）。
辅助产物 `metrics.json`（逐循环 capacity_mah / specific_capacity_mah_g / charge_mah / discharge_mah / coulombic_efficiency_pct / retention_pct + basis 换算链 + config_echo + unit_resolution + axis_range）、`step_log.json`、`gaps.json`、`consistency_report.json`。
`result.json` 必含 case.json `output_contract` 全部字段（原样字段名与嵌套）+ case_id 原样；contract 缺失走 SKILL §5 兜底结构。

## 10. 效率与可复现

全流程脚本化（单场景作图 + 对账 <2 秒），预算 64 请求 / 900 秒 / 16384 token 内充裕；模型只做口径歧义裁定与汇总。集合遍历一律 `sorted()`，JSON `sort_keys=True`。
**跨哈希种子实测：PYTHONHASHSEED=1 vs 999，8 场景 × 6 产物 = 48 文件 SHA256 全一致。**

## 11. 异常处置速览

| 情况 | 处置 | 退出码 |
|---|---|---|
| 缺 CSV / 缺配置 / 坏 JSON / NaN | INPUT_UNUSABLE + 具体错误 | 2 |
| 质量 ≤0 或非数 | INPUT_UNUSABLE（附原始 g/mg 与归一值） | 2 |
| 无容量列 | INPUT_UNUSABLE + 真实 header | 2 |
| 空 CSV / 0 字节 | EMPTY_INPUT（不虚假成功） | 1 |
| 全容量缺失 / 全搁置 | BLOCK + 落盘 gaps/metrics(blocked)/step_log | 1 |
| 单位无据 / 多列冲突 | BLOCK capacity_unit_unresolved / conflict | 1 |
| 质量缺失 | 降级绝对容量 + gaps + 图标 mass=unavailable | 0 |
| 个别工步/整循环缺失 | null + gaps，曲线跳过该点（不插值） | 0 |
| A3/A4/A5/A8 blocking | 修代码或重作图，**不放宽判据** | 1 |
| PNG 光栅化失败 | 登记不阻断（SVG 为必要交付） | 0 |

## 12. 本地实测记录（自造演示，明示非正式案例答案）

演示目录 `p5/data/demo_c855eb23/`：`make_demo.py` 合成 14 场景（20 循环 LiFePO4 半电池，真实衰减 + 首圈活化形态）、`verify_demo.py` 独立真值对账（容差 1e-6 相对）、`tamper_test.py` 口径篡改实验、`audit_badfigure_test.py` 坏图实验。

- **正例 9 场景**：数值对账 errors=0 + 几何对账 **9/9 blocking=[]**（good_main / good_alias / good_nocyc / good_gap / good_charge / good_maxret / good_ahg / good_coul / bad_mass）。
- **边界 8 项**：退出码分层全部符合（2/2/2/2/2/1/1/1）。
- **口径篡改 5/5 全检出**：capacity_type 改换 40 项、Ah 漏乘 1000 项、CE 反置 20 项、保持率基准改换 21 项、缺失插值补造 8 项 + FABRICATED 标记。
- **坏图 6/6 全检出**：曲线点挪动 A3、缺失补造 A1、刻度标签改值 A3、口径标注改值 A5、挪出画布 A8、删 CE 曲线 A6。
- **PNG 像素级**：good_main 680×285 非白 8204 px（放电色 774 / CE 401 / 保持率 425）；good_gap 放电 758 px（少 1 点与缺失一致）；good_charge 充电虚线 444 px。

**实测驱动修复 6 处 + 2 处附带**（详见 SKILL §8）：列名词典漏 mAh/g 与 C 列、单位无据静默计算、刻度标签舍入错配、刻度溢出画布、tick_decimals 位数判据、A5 全文子串搜放行坏图；另修 show_charge 未纳入 y 轴范围、无质量时印 mass=None。

## 13. 复用与迁移

- 换电池体系/换测试仪：只需 CSV 列名落在别名词典或含 `capacity/容量` 关键词；新列名可加进 `COL_ALIASES`。
- 换单位：加进 `capacity_unit_factor` 与 `_UNIT_PATTERNS` 两处即可，换算链自动留痕。
- 换指标口径：全部由配置驱动，无需改代码；新增口径需同时更新 `compute_metrics` 与 audit A5 的精确匹配规则。
- `audit_figure.py` 的「刻度回归 → 像素反解 → 数值对账」方法可迁移到任何折线/散点科研图的图文一致性核验。

## 14. v2 契约自适应修复（零分根因诊断驱动）

同赛道 S01 首版 `failed / 0 分`。公开分布证实赛道系统性问题：S01–S06 与 G01/G04 已出分全 0，
**唯一非零是 G02（76）/G03（72）**——这两题的数据集带 **case.json 实物契约**，
`output_contract = {figure:"figure.png", changes:"changes.md"}`，
即**必要产物是位图 + 说明文档**，而非按题面文字推断的「SVG 为主、PNG 可选」。

v2 三项修复：
1. `load_case_json`：多路径自动发现 `/input/case.json`，取权威 `output_contract` 与 `case_id`（读不到不臆造）。
2. `emit_contract_outputs`：按契约 `value` 文件名落盘，键名语义优先 + 扩展名兜底映射，
   复制真实产物字节（SHA256 与源一致）；**无法满足项不造空壳**，登记 `contract_missing` 且 status=partial。
   无契约时产**通用全集合**（figure.svg/figure.png/changes.md/issues.json/metrics.json/step_log.json/gaps.json/result.json）。
3. **PNG 升级为必产项**，与 SVG 同等对待，且必须真实非空白（像素级验证）。

新增 `write_changes_md`：由真实指标/口径/缺口数据生成人读说明，非模板空话。

**契约实测 7/7**（`contract_test.py`）：G02 型 / G03 型（before_after.png）/ G04 型（labels_check.json）/
S01 型（svg+png+issues）/ 改名型（battery_cycle.png、summary.md、cycle_metrics.json）/
不可满足型（如实 missing + partial）/ 无契约型（通用 7 产物）。
v2 回归：正例 9 场景 errors=0 且审计 9/9、坏图 6/6、篡改 5/5、跨种子 **72 文件**字节一致。

## 15. 版本

- **v2（2026-12-04）**：契约自适应产物落地（load_case_json + emit_contract_outputs + changes.md），PNG 升为必产项；契约 7/7、跨种子 72 文件一致。
- **v1（2026-12-04）**：首版。题面 S02 约定接口 + 五档单位换算 + 四类配置口径 + 缺失不补造 + A1–A8 几何反解对账；三重实测（正例 9 / 篡改 5 / 坏图 6）全绿，跨种子 48 文件字节一致。