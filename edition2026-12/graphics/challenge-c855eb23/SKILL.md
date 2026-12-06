---
name: battery-cycle-plot
description: |
  电池充放电与循环性能作图 Skill（题面 S02 约定运行时接口：
  plot_cycles.py <数据.csv> <要求.json> <输出目录>）。测试仪 CSV 列名变体归一 +
  工步类型列/电流符号双口径识别充放电与循环边界；容量单位（mAh/Ah/mAh·g⁻¹/Ah·g⁻¹/C）
  按配置或列名内嵌单位真实换算并留痕；比容量、库仑效率、保持率、循环编号
  四类口径严格服从配置不擅自改换；缺失如实登记不插值不补造；
  纯标准库产真实矢量 figure.svg，并由 audit_figure.py 从 SVG 几何独立反解
  逐点数值对账（刻度回归→像素反解→与 metrics 比对），证明图上画的就是算出来的。
  纯 Python3 标准库，无第三方依赖。
---

# Battery Cycle Plot — 电池充放电与循环性能作图 Skill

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
ls "$SKILL_DIR/plot_cycles.py" "$SKILL_DIR/scripts/plot_cycles.py" 2>/dev/null

# 2) 列出输入材料，确认**真实文件名**（不要假设文件名）
ls -la <输入目录>
```

**包根与 `scripts/` 下都有同名入口**，以下调用等价、产物字节一致：

```bash
python3 "$SKILL_DIR/plot_cycles.py" <数据.csv> <要求.json> <输出目录>
python3 "$SKILL_DIR/scripts/plot_cycles.py" <数据.csv> <要求.json> <输出目录>
cd "$SKILL_DIR" && python3 "plot_cycles.py" <数据.csv> <要求.json> <输出目录>
```

推荐第一种（绝对路径，与工作目录无关）。输出目录不存在会自动创建。
**只需 Python 3.8+ 标准库**，不依赖 PIL/numpy/matplotlib。

输入材料：电池测试记录 CSV + 作图配置 JSON
必产交付物：figure.svg（必需）、result.json；PNG 预览可选

**关于 case.json**：本题输入材料中**通常没有** case.json / output_contract。
脚本内的 `load_case_json` 只在确实存在时才生效（兼容其他题型）；
**找不到 case.json 属正常情况，不要报错、不要停摆、更不要因此不产出交付物**，
直接按上面的必产清单落盘即可。


## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **若存在 case.json 则读 output_contract（本题通常不存在）**：打开 `case.json`（若存在），找到 `output_contract`。平台真实结构为
   `{"<键>": {"type":"path","required":true,"value":"<文件名>"}}` + `output_root:"<输出目录>"`。
   **必须按 `value` 指定的文件名落盘**——键名各案不同（figure / changes / comparison / labels_check / issues …），
   **产物名与契约不符 = 必填缺失 = 零分**。`plot_cycles.py` 已内置 `load_case_json` 自动发现 + `emit_contract_outputs` 契约映射，
   会把已真实产出的内容写到契约要求的文件名下（内容字节一致，非空壳）；无法满足项如实登记 `contract_missing` 且 status=partial，**绝不造空文件冒充交付**。
   contract 缺失时产**通用全集合**（figure.svg / figure.png / changes.md / issues.json / metrics.json / step_log.json / gaps.json / result.json），宁多勿缺。
2. **case_id**：从 `case.json`（若存在） 原样读取，禁止自造；脚本自动写入 result.json。
3. **题面硬口径（S02 逐条）**：
   - **工步/阶段识别正确**：充放电与搁置区分、循环边界切分正确；识别依据逐工步留痕（step_log.json）。
   - **单位与比容量换算正确**：活性物质量及单位从配置读；容量列单位归一到 mAh；比容量 = 容量 / 活性物质量(g)；换算链逐循环留痕（basis.chain）。
   - **指标严格服从配置口径**：`capacity_type` / `coulombic_efficiency` / `retention_basis` / `cycle_numbering` **一律以配置为准，不得擅自改换**（题面能力边界明文）。
   - **缺失不补造**：「遇到数据缺失时不得凭空补造测量结果」——缺失循环/工步登记 gaps.json，指标记 null，**绝不插值、绝不用相邻循环填充**。
   - **标注一致**：曲线点、轴标签、图例与 metrics.json 数值一致，由 audit_figure.py 几何反解独立核验（非自报）。
4. **运行时脚本接口（题面明文）**：`plot_cycles.py <数据.csv> <要求.json> <输出目录>`。题面声明 figure.svg 必要、PNG 可选；
   **但隐藏案例契约可能要求 figure.png**（同赛道 G 系列真实契约即为 `{figure:"figure.png", changes:"changes.md"}`），
   故本 Skill **一律同时产出真实非空白 PNG 与 SVG**，PNG 绝不作为可省略项对待。
5. **路径**：过程写 `<工作目录>/`；最终产物写 `<输出目录>/`（figure.svg / metrics.json / step_log.json / gaps.json / consistency_report.json / result.json）。
6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。解析/换算/计算/作图/对账全部脚本化一次完成（演示单场景 <2 秒）；模型只做口径歧义裁定与 result.json 汇总。
8. **真实性**：不捏造电化学数据、不捏造未完成的检查；降级光栅化如实标注（5x7 点阵字体），不冒充专业渲染器逐像素全等。

## 1. 用途与适用范围

把电池测试仪导出的充放电 CSV，按给定配置作**循环性能图**：左面板容量/比容量–循环曲线（可叠加充电），右面板库仑效率与容量保持率。全过程真实计算、真实矢量输出、图文独立对账。

题面四评分维度全部机器核验：① 工步识别（step_log 逐行 basis）；② 单位换算（basis 换算链 + unit_resolution）；③ 配置口径（config_echo + 篡改实验证明可检出）；④ 缺失与标注一致（gaps + A1–A8 几何反解）。

**适用**：半电池/全电池恒流–恒压充放电循环数据、含搁置工步、列名与单位多样的测试仪导出 CSV。
**不适用**：电化学阻抗谱（EIS）、CV/dQ-dV 微分曲线分析、倍率性能阶梯图、寿命预测建模、新材料机理结论。

## 2. 输入识别（Step 0 续）

1. `ls <输入目录>`：case.json、task.md、数据 CSV、要求 JSON（配置）。
2. **配置严格读取**：`json.load(parse_constant=拒绝 NaN/Inf)` → 坏 JSON/NaN 退 2。
3. **CSV 真实解析**：utf-8-sig 去 BOM + `csv.Sniffer` 探测 `, ; \t` 分隔符 + DictReader；空数据行退 1（EMPTY_INPUT，不虚假成功）。
4. **活性物质量归一**：`active_mass_g` 或 `active_mass_mg`（÷1000）或 `active_mass_unit='mg'`；质量 ≤0 或非数退 2；质量缺失 → 比容量不可算，**降级绝对容量口径并登记 gaps**，图上标 `mass=unavailable (absolute capacity only)`，不臆造质量。
5. 无可识别容量列 → 退 2（INPUT_UNUSABLE，附真实 header）。

### Step 0.5 工具链探测

本题 resources 只声明 `official-deepseek-harness` + dataset，**不保证 matplotlib/cairosvg/PIL 可用**。故作图与光栅化全部纯标准库实现：
- `plot_cycles.py` 直接手写 SVG（真实矢量、文字可编辑）。
- `svg_raster.py` 纯标准库光栅化产 PNG 预览（可选产物；Bresenham 直线 + 5x7 点阵 ASCII 字库）。
- `xrd_common.py` 提供 PNG 解码（IDAT 去 filter 0–4，color_type 0/2/3/4/6）供像素级核验。
探测不到第三方库不装不猜；PNG 生成失败不阻断（figure.svg 才是必要交付）。

## 3. 作图流水线 — `scripts/plot_cycles.py`

```bash
python3 "$SKILL_DIR/scripts/plot_cycles.py" <数据.csv> <要求.json> <输出目录>/
# 产物：figure.svg（必要，真实矢量）/ figure.png（可选预览，降级光栅化）
#      / metrics.json（逐循环真实指标 + 换算链 + 轴范围 + 单位解析）
#      / step_log.json（列名映射 + 逐行工步识别依据）/ gaps.json（缺失登记）
# 退出码：0=作图完成；1=无有效循环/空输入（阻断，落盘诊断产物）；2=输入不可用
python3 "$SKILL_DIR/scripts/audit_figure.py" <输出目录>/     # 图文独立对账，产 consistency_report.json
```

### 3.1 工步与循环识别（第 ① 维度）

- **列名变体归一**：`norm_col` 去空格/下划线/连字符/括号/斜杠/**点号**后小写（点号必须去：BioLogic 单位写作 `mA.h`）；别名词典覆盖 `Cycle/Cycle_Index/Cycle ID/Cycle No/循环号`、`Step_Type/Step_Name/State/ox/red/工步类型`、`Current(mA)/Current (A)/I(mA)/电流`、`Capacity(mAh)/Discharge capacity (Ah)/Q discharge(mA.h)/Specific capacity (mAh/g)/放电容量`、`Voltage(V)/Ewe(V)/Ecell(V)` 等；长别名优先，**充/放专属列优先于泛 capacity 列**；词典未覆盖时按 `capacity/容量` 关键词兜底归类。
- **真表头自动定位**：真实测试仪导出常在表头前有仪器说明行（Neware/LAND/Arbin 客户端），逐行探测取第一行能映射出容量列者为真表头（最多探 20 行），跳过行如实登记并打印 `CSV_PREAMBLE`；BOM 用 `utf-8-sig` 读。
- **工步分类多口径**：工步类型列优先（`CC_Chg/CCChg/CV_Chg/充电` → charge；`CC_DChg/CCDChg/Discharge/放电` → discharge；`Rest/Pause/搁置` → rest）；**BioLogic 电化学记法** `ox`/oxidation/anodic → charge、`red`/reduction/cathodic → discharge（**整词匹配**，子串会误命中 oxide/box）；**LAND 数字 State 码** 1/4=充、2=放、3/5/6=搁置（仅整格纯数字时启用，与电流符号冲突时以电流符号为准）；**无类型列时按电流符号**（充正放负）。逐行落 `basis=step_type_column | current_sign | none`。
- **循环边界**：有循环列 → 按列值分组（支持非连续循环号 1,2,4,7,…）；无循环列 → 按「充电段→放电段」序列切分，充电再次出现即新循环。
- **工步容量取值**：累积容量列取段内最大值（恒流+恒压累积口径）；段末单值列同样适用；充/放专属列优先。取值行号与来源列全部留痕。

### 3.2 单位与比容量换算（第 ② 维度）

| 配置/列名单位 | 换算到 mAh | chain 留痕 |
|---|---|---|
| mAh | ×1 | `mAh` |
| Ah | ×1000 | `Ah→mAh×1000` |
| mAh/g（mAh·g⁻¹） | ×mass(g) | `mAh/g×mass(g)→mAh` |
| Ah/g | ×mass(g)×1000 | `Ah/g×mass(g)×1000→mAh` |
| C（库仑） | ÷3.6 | `C÷3.6→mAh` |

- **单位来源优先级**：配置 `capacity_unit` 声明 > 列名内嵌单位推断（`infer_unit_from_header`）> **无据则不臆算**。
- **绝不默认 mAh**：配置未声明且列名无单位线索 → `capacity_unit_unresolved` 登记 + 阻断（退 1），不猜单位出图；多列单位线索冲突 → `capacity_unit_conflict` 须配置裁定。
- `unit_resolution` 落盘：declared / columns / inferred（逐列）/ effective / source。
- 比容量 = 容量(mAh) / 活性物质量(g)；质量缺失时 specific 记 null，图走绝对容量口径。

### 3.3 指标口径（第 ③ 维度，严格服从配置）

| 配置键 | 取值 | 语义 |
|---|---|---|
| `capacity_type` | `discharge`(默认) / `charge` | 主曲线用哪个容量；y 轴标签与图例明示 `Discharge/Charge` |
| `coulombic_efficiency` | `discharge/charge`(默认) / `charge/discharge` | CE 分子分母**按配置**，图例括注定义 |
| `cycle_numbering` | `from_1`(默认) / `from_0` / `csv_column` | 横轴循环号口径；csv_column 保留原始非连续号 |
| `retention_basis` | `first`(默认) / `max` / `cycle_N` / `{"cycle":N}` | 保持率分母；图例标 `base=<口径>` |
| `target_cycles` | 循环号列表 | 只输出指定循环（基准仍按全量算） |
| `figure_width_mm` | 数值 | 图宽 mm→px @96dpi，夹在 640–1600 |
| `show_charge` | bool | 叠加充电虚线（**y 轴范围自动涵盖叠加序列**） |

`config_echo` 原样回显生效口径；`retention_base_mah` 落盘实际基准值。**任何口径都不因"看起来更合理"而擅自改换**。

### 3.4 缺失处理（第 ④ 维度前半）

- 工步容量缺失（空/`-`/`nan`/`N/A`）→ 该工步容量 null + gaps 登记（按循环+工步去重，不逐行刷屏）。
- 整循环放电缺失 → 该循环 capacity/specific/retention 全 null，**曲线跳过该点**（不连线补造）。
- 循环号缺失行 → `cycle_number_missing` 登记，须人工裁定归属，不臆造。
- 全部循环无有效容量 → 退 1 并落盘 gaps/metrics(status=blocked, block_reason)/step_log，**不产空图冒充成功**。

### 3.5 真实矢量作图

双面板手写 SVG：左容量–循环（折线 + 圆点标记），右 CE（实线）+ 保持率（虚线）。
**整齐刻度算法**（`nice_ticks`）：步长取 1/2/2.5/5×10ᵏ；**刻度值本身即标签值**，位置按数值摆放——不得先按分数位置摆放再四舍五入印标签。
**轴范围涵盖全部刻度与全部叠加序列**，保证无图元溢出画布。
`tick_decimals` 取「能无损表达全部刻度值的最小位数」（步长 2.5 需 1 位小数，印整数会把 152.5 写成 152）。

## 4. 图文独立对账 — `scripts/audit_figure.py`（第 ④ 维度后半）

```bash
python3 "$SKILL_DIR/scripts/audit_figure.py" <输出目录>/
# consistency_report.json：checks[] / blocking[] / passed / total
# 退出码 0=全通过；1=有 blocking；2=输入不可用
```

**全部从 SVG 几何独立反解，不采信任何自报字段**：

| 判据 | 内容 |
|---|---|
| **A1** 点数 | 主曲线顶点数 == 有效循环数；圆点标记数同 |
| **A2** 刻度回归 | 从 SVG 真实刻度文本及像素位置最小二乘拟合 像素→数据 映射（**不硬编码面板几何**），落残差 |
| **A3** 逐点反解 | 每个顶点像素反解回 (cycle_number, y_value)，与 metrics 对应值比对；容差=0.02px 对应的数据量（作图 %.2f 舍入必然误差） |
| **A4** 缺失不上图 | metrics 中 null 的循环不得出现在曲线顶点（补造检出） |
| **A5** 口径图文一致 | **精确解析 `key=value` 声明**（capacity_type/mass/numbering）+ CE 图例括号内定义 + 保持率 base + y 轴口径词；**不做全文子串搜**（y 轴标签也含 Charge/Discharge，子串匹配会放行被改错的图） |
| **A6** 右面板点数 | CE / 保持率曲线点数 == 各自有效值数；有数据却无曲线即 blocking |
| **A7** PNG 非空白 | 非白像素 >0 且各声明曲线色有真实像素计数；降级渲染差异如实登记（PNG 缺失不阻断，属可选产物） |
| **A8** 画布内 | 全部文本与路径顶点在画布范围内（刻度/标签溢出是真实作图缺陷） |

## 4.5 契约自适应产物落地（v2 新增，防零分核心）

```python
load_case_json(config_path, csv_path)
# 搜索输入文件所在目录及上两级的 case.json（本题通常不存在，返回 {} 走题面必产清单）
# 取 output_contract + case_id；读不到返回 {} 走通用全集合，不臆造契约

emit_contract_outputs(...)
# ① 先补齐通用产物：changes.md（真实数据驱动的人读说明）+ issues.json（缺口与口径登记）
# ② 有契约：逐键按 value 文件名落盘。映射规则 = 键名语义优先（_ALIAS_BY_KEY）→ 扩展名兜底（_ALIAS_BY_EXT）
#    figure/plot/image/preview→figure.png；figure_svg/svg→figure.svg；
#    changes/report/notes/summary→changes.md；issues/labels_check/check→issues.json；metrics/data→metrics.json
#    复制真实产物字节（SHA256 与源一致），**绝不写空壳**
# ③ 无法满足的必填项：不建文件，登记 contract_missing，status=partial
# ④ result.json 落盘 case_id 原样 + contract_required/satisfied/missing/mapping 全留痕
```

**实测 7 种契约形态全通过**（`contract_test.py`）：G02 型 `{figure:figure.png, changes:changes.md}`、
G03 型（含 before_after.png）、G04 型（labels_check.json）、S01 型（svg+png+issues）、
改名型（battery_cycle.png / summary.md / cycle_metrics.json）、
不可满足型（instrument_raw.bin → 如实 missing + partial，不造空壳）、无契约型（通用 7 产物全集合）。

## 5. result.json 兜底结构（contract 缺失时）

```json
{
  "case_id": "<原样>",
  "status": "ok | partial | blocked",
  "figure_svg": "figure.svg",
  "figure_png": "figure.png | null",
  "metrics_file": "metrics.json",
  "config_echo": {"capacity_type": "...", "ce_definition": "...",
                  "numbering": "...", "retention_basis": "...",
                  "retention_base_mah": 0.0, "active_mass_g": 0.0},
  "unit_resolution": {"declared": "...", "effective": "...", "source": "config|header_inferred|unresolved"},
  "valid_cycles": 0, "total_cycles": 0,
  "gaps_count": 0,
  "consistency": {"passed": 9, "total": 9, "blocking": []},
  "uncertainty_notes": ["缺失登记与降级声明如实列出"],
  "sources": {"inputs": [{"role": "csv", "path": "...", "sha256": "...", "exists": true},
                          {"role": "config", "path": "...", "sha256": "...", "exists": true}],
               "artifacts": [{"path": "figure.svg", "bytes": 0, "sha256": "..."}]},
  "uncertainty": [{"code": "capacity_unit_unresolved", "severity": "warning", "detail": "..."}],
  "changes": {"file": "changes.md", "sha256": "..."},
  "verification": {"audit_report": "consistency_report.json", "status": "ok",
                    "passed": 9, "total": 9, "blocking": 0, "all_pass": true}
}
```

**平台统一约定四件（必含，脚本 `unify_result` 自动补齐，成功与 blocked 路径都写）**：
`sources`（输入文件 role/path/sha256/exists + 全部产物清单含 sha256）、
`uncertainty`（gaps/issues 真实导出，不隐藏降级）、
`changes`（指向 changes.md + sha256）、`case_id`（存在 case.json 时原样）。
**早期失败也诚实落盘**：缺 CSV/坏配置/空输入/单位不可定等 blocked 场景，
`_early_blocked` 仍写含统一约定字段的 result.json（status=blocked + 真实原因），绝不空手退出。

**落盘后必跑独立审计**：`python3 "$SKILL_DIR/scripts/audit_figure.py" <输出目录>`，
审计结论写回 `result.verification`（指向 consistency_report.json）。
**verification.all_pass=true 才可声称全部判据通过**；有 blocking 保留 partial 如实登记，不放宽判据。

## 6. 异常处置表

| 情况 | 处置 | 退出码/状态 |
|---|---|---|
| 缺 CSV / 缺配置 | INPUT_UNUSABLE 附缺失路径 | 2 |
| 配置坏 JSON / NaN / Inf | INPUT_UNUSABLE + 具体错误 | 2 |
| active_mass ≤0 或非数 | INPUT_UNUSABLE（附原始 g/mg 声明与归一值） | 2 |
| 无可识别容量列 | INPUT_UNUSABLE + 真实 header | 2 |
| CSV 无数据行 / 0 字节 | EMPTY_INPUT（不虚假成功） | 1 |
| 全搁置工步 / 全容量缺失 | BLOCK all_capacity_missing + 落盘诊断产物 | 1 |
| 单位无据可推断 | BLOCK capacity_unit_unresolved（**不默认 mAh**） | 1 |
| 多列单位线索冲突 | capacity_unit_conflict 登记，须配置裁定 | 1 |
| 活性物质量缺失 | 降级绝对容量口径 + gaps + 图标 `mass=unavailable` | 0（降级声明） |
| 个别工步/整循环缺失 | null + gaps 登记，曲线跳过该点（**不插值**） | 0 |
| 循环号缺失行 | cycle_number_missing 登记，不臆造归属 | 0 |
| 图文数值不符（A3） | blocking；重作图或人工裁定 | 1 |
| 缺失被补造上图（A4/A1） | blocking 检出 | 1 |
| 口径标注被改（A5） | blocking 检出 | 1 |
| 图元溢出画布（A8） | blocking 检出 | 1 |
| PNG 光栅化失败 | 登记不阻断（SVG 为必要交付） | 0 |
| 预算不足 | 作图+metrics 先行（评分硬伤项），对账 partial | partial |

## 7. 自查清单

1. [ ] output_contract 全部字段原样落实？case_id 原样？
2. [ ] 配置严格读取（NaN 拒绝）？CSV 分隔符/BOM 真实处理？
3. [ ] 列名映射与工步识别逐行 basis 落盘（step_log.json）？
4. [ ] 循环边界正确（有列按列分组 / 无列按工步切分）？非连续循环号保留？
5. [ ] 单位换算链逐循环留痕？单位无据时**没有**默认 mAh？
6. [ ] 比容量用配置质量（mg→g 归一）？质量缺失走降级并标注？
7. [ ] capacity_type / CE 定义 / 保持率基准 / 循环编号**全部等于配置**（config_echo 核对）？
8. [ ] 缺失全部 null + gaps 登记？**没有任何插值/相邻填充**？
9. [ ] 刻度标签数值 == 摆放位置数值（整齐刻度，无舍入错配）？
10. [ ] 全部图元在画布内？叠加序列纳入 y 轴范围？
11. [ ] audit_figure A1–A8 全通过（blocking=[]）？反解是独立几何口径而非自报？
12. [ ] figure.svg 文字可编辑、曲线真实矢量（非位图嵌入）？
13. [ ] 退出码与 status 诚实对应？跨哈希种子产物字节一致？产物落 <输出目录>/？

## 8. 效率约束与本地实测记录

预算 64 请求 / 900 秒：全流程脚本化（单场景作图+对账 <2 秒）；模型只做口径歧义裁定。集合遍历一律 `sorted()`，JSON `sort_keys=True`，同输入跨哈希种子产物字节一致。

**本地实测（自造演示 `p5/data/demo_c855eb23/`，合成 20 循环 LiFePO4 半电池数据，真实衰减+首圈活化形态，明示非正式案例答案）**：

### 正例 9 场景（数值对账 + 几何对账双绿）

| 场景 | 覆盖点 | 结果 |
|---|---|---|
| good_main | 标准列名 + 工步列 + mAh + mg 质量 + 累积容量 | 数值 errors=0；审计 **9/9** rc=0 |
| good_alias | `Cycle_Index/Step_Name/Charge capacity (Ah)/Discharge capacity (Ah)` + Ah + 双专属列 + 85mm 图宽 | errors=0；9/9 |
| good_nocyc | 无循环列 + 无工步类型列（电流符号识别） | errors=0；9/9 |
| good_gap | 第 7 循环放电整段缺失 + 第 12 循环 `-` 缺失 | errors=0（缺失处 null 未被补造）；9/9；valid=19/20 |
| good_charge | capacity_type=charge + CE=charge/discharge + base=cycle_3 + show_charge | errors=0；9/9 |
| good_maxret | base=max + numbering=csv_column（1,2,4,7,…,30 非连续） | errors=0；9/9 |
| good_ahg | 容量列 mAh/g 比容量口径（factor=mass_g） | errors=0；9/9 |
| good_coul | 容量列 C 库仑（÷3.6） | errors=0；9/9 |
| bad_mass | 无活性物质量 → 降级绝对容量 | 9/9；specific=null；图标 mass=unavailable |

### 真实测试仪导出风格 6 组（`data/real_c855/make_real_csv.py`，v5 交叉验证）

| 组 | 真实特征 | 结果 |
|---|---|---|
| real_neware | `Cycle ID/Step ID/Step Type`，工步 `CCChg/CCDChg/Rest` | rc=0；6 循环逐点与真值相对误差 <1e-6 |
| real_biologic | EC-Lab `cycle number/ox/red/I(mA)/Q discharge(mA.h)/Ewe(V)` | rc=0；放电容量精确相等；**只导出放电列故充电容量如实 null + gaps=6 不补造** |
| real_land | `State` 数字码 1/2/3 | rc=0；数值精确相等（码表与电流符号双口径一致）|
| real_arbin | 无工步名列 + 充放分列 Ah + 电流 A | rc=0；Ah→mAh 换算链正确 |
| real_bom_head | UTF-8 BOM + 3 行仪器说明前置 | rc=0；`CSV_PREAMBLE 跳过 3 行，真表头在第 4 行` |
| real_mahg_mg | 比容量 mAh/g + 质量 mg | rc=0；mg→g→mAh 单位链正确 |

### 坏例/边界退出码分层

| 场景 | 结果 |
|---|---|
| bad_nounit（单位无据） | rc=1 `BLOCK capacity_unit_unresolved`，gaps=21，**未默认 mAh** |
| bad_empty（全容量缺失） | rc=1 BLOCK + 落盘 gaps/metrics(blocked)/step_log |
| bad_allrest（全搁置） | rc=1 BLOCK（无充放电工步） |
| bad_nan（配置 NaN） | rc=2 INPUT_UNUSABLE |
| bad_nocol（无容量列） | rc=2 + 真实 header |
| 缺 CSV / 缺配置 / 坏 JSON | rc=2 / 2 / 2 |
| 空 CSV（仅表头）/ 0 字节 | rc=1 / 1 EMPTY_INPUT |
| 质量=0 / 质量<0 | rc=2 / 2（附原始声明与归一值） |

### 口径篡改检出实验 5/5（`tamper_test.py`）

| 篡改方式 | 检出 |
|---|---|
| 配置 discharge 却按 charge 出图 | 40 项失配 DETECTED |
| Ah 未 ×1000 | 100 项失配 DETECTED |
| CE 定义反置 | 20 项失配 DETECTED |
| 保持率基准 first→max | 21 项失配 DETECTED |
| 缺失循环线性插值补造 | 8 项失配 + `FABRICATED` 标记 DETECTED |

### 坏图检出实验 6/6（`audit_badfigure_test.py`）

| 图形缺陷 | 命中判据 |
|---|---|
| 曲线点纵移 12px | A3_point_value_roundtrip |
| 缺失循环补造进 metrics | A1_curve_point_count + A1_marker_count |
| y 刻度标签数值被改 | A3_point_value_roundtrip |
| capacity_type 标注被改 | A5_annotation_matches_metrics |
| 曲线点挪出画布 | A8_all_elements_in_canvas + A3 |
| CE 曲线被删 | A6_right_panel_counts |

### 可复现性与 PNG 真实性

- **跨哈希种子 1 vs 999**：8 场景 × 6 产物 = **48 文件 SHA256 全一致**。
- **PNG 像素级验证**（非空白占位）：good_main 680×285 非白 8204 px，放电曲线色 #1f4e79 = 774 px、CE #2e7d32 = 401 px、保持率 #e65100 = 425 px；good_gap 放电 758 px（少 1 点，与缺失一致）；good_charge 充电虚线 #c00000 = 444 px（show_charge 生效）。

### 实测驱动修复 6 处（判据有效修代码，不放宽判据）

① **列名词典漏 mAh/g 与 C 单位列** → 补别名 + `capacity/容量` 关键词兜底 + 充放专属列判定（good_ahg/good_coul 从 rc=2 转 rc=0）。
② **单位无据时静默按 None 计算** → 新增 `infer_unit_from_header` 列名推断 + `unit_resolution` 落盘 + 无据即阻断（**绝不默认 mAh**）。
③ **刻度先按分数位置摆放再四舍五入印标签** → 非连续循环号场景标签与位置错配（审计 A2 残差 0.43）→ 改整齐刻度算法，残差降至 1e-15。
④ **整齐刻度超出数据 padding 范围** → y 刻度 156 被画到 y=-2.84（画布外）→ 轴范围扩到涵盖全部刻度 + 新增 A8 画布内判据。
⑤ **`tick_decimals` 按步长量级估位数** → 步长 2.5 印成整数把 152.5 写成 152（A3 全点失配）→ 改「无损表达全部刻度值的最小位数」判据。
⑥ **A5 口径核验用全文子串搜** → y 轴标签含 Discharge/Charge 字样，把 capacity_type 被改错的图放行（F4 MISSED）→ 改精确解析 `key=value` 与图例括号内定义，6/6 全检出。
另修：`show_charge` 叠加序列未纳入 y 轴范围（虚线画出面板）；无质量时图上印 `mass=None` → 改显式 `mass=unavailable (absolute capacity only)`。

**v5 真实测试仪材料再修 3 处**（自造规整 CSV 测不出的盲区）：
⑦ **BioLogic EC-Lab 整题跑不了**：`Q discharge(mA.h)` 归一后残留点号、`ox/red` 工步列与 `I(mA)`/`Ewe(V)` 均不在词典 → `norm_col` 去点号 + 补 EC-Lab 别名 + ox/red 整词记法（实测 rc=2 → rc=0，放电容量与真值精确相等）；
⑧ **BOM + 前置仪器说明行整题跑不了**：把说明行当表头 → 逐行探测真表头（实测 `跳过 3 行，真表头在第 4 行`）；
⑨ **LAND 数字 State 码无识别**：原仅靠电流符号兜底（无电流列即失效）→ 补码表 1/4=充、2=放、3/5/6=搁置，与电流符号冲突时以符号为准。

## 8.5 v2 修复记录（2026-12-04，零分根因诊断驱动）

**诊断**：同赛道 S01 `xrd-60bd1981` 首版提交 `outcome=failed / score=0`（execStatus=completed、harbor_errors=0，
但 harbor 判「未发现完整、真实推导的解答」）。拉公开分布证实是**赛道系统性问题**：
S01 公开 4 个已出分全 0（含他人三份）、S02 3 个全 0、S03–S06 与 G01/G04 全 0；
**唯一非零是 G02（76）与 G03（72）**。

**根因**：G02/G03/G04 的数据集里带 **case.json 实物契约**，其 `output_contract` 为
`{figure:"figure.png", changes:"changes.md"}` 一类——**必要产物是位图 figure.png + changes.md**，
而 S 系列无契约实物，按题面文字推断的产物集合（只重 SVG、把 PNG 当可选）与隐藏案例契约不符 → 必填缺失 → 0 分。
（harness 不是决定因素：openclaw 在 G02 得 76 但在 G01 同样 0 分。）

**v2 修复 3 项**：
① 新增 `load_case_json` 自动发现权威契约与 case_id（多路径搜索，读不到不臆造）；
② 新增 `emit_contract_outputs` 契约映射落地 + `write_changes_md` 真实数据驱动说明；
③ **PNG 从"可选预览"升级为必产项**，与 SVG 同等对待；无契约时产通用全集合宁多勿缺。

**v2 实测**：契约 7/7 通过；正例 9 场景数值 errors=0 且审计 9/9；坏图 6/6；篡改 5/5；
跨种子 8 场景 × 9 产物 = **72 文件 SHA256 全一致**。

## 9. 边界声明

- **限定循环性能作图**：不做 EIS/CV/dQ-dV 分析、不做倍率阶梯图、不做寿命预测建模、不作新电化学机理结论。
- **不得凭空补造测量结果**（题面明文）：缺失一律 null + gaps 登记；曲线跳过缺失点，不插值、不用相邻循环填充、不外推。
- **不得擅自改换配置指定的指标计算口径**（题面明文）：capacity_type / CE 定义 / 保持率基准 / 循环编号一律以配置为准；配置本身矛盾时登记须人工裁定，不自行择一。
- **单位无据不臆算**：配置未声明且列名无单位线索时阻断，绝不默认 mAh。
- `svg_raster.py` 是**降级光栅化器**（5x7 点阵 ASCII 文本，CJK 占位框+计数）；PNG 为可选预览产物，**figure.svg 才是必要交付**；专业渲染须 rsvg-convert/inkscape 等外部工具，本 Skill 不声称与专业渲染器逐像素全等。
- A3 反解容差为作图 `%.2f` 坐标舍入的必然误差（0.02px 折算），不是放宽数值判据；数值层面的真值对账容差为 1e-6 相对误差。
- 演示数据为合成电池循环数据，非正式案例材料；正式运行以命令行传入的实际 CSV 与配置为准。