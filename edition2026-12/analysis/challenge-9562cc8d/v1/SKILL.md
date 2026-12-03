---
name: publication-figure-builder
description: |
  科研数据可视化 Skill。从数据表到可投稿图件的链条：数据口径确认（缺失/异常/重复处理
  先声明）→ 统计假设 → 图表类型与编码（位置/长度/颜色/形状/分面，不扭曲比例）→ 标注
  （轴/单位/图例/误差线含义/显著性/样本量）→ 按目标要求导出。图与源数据对应关系保留
  （可复现），代码交付。
---

# Publication Figure Builder — 科研数据可视化 Skill

## 1. 用途与适用范围

链条五环：口径确认 → 假设检查 → 类型与编码 → 标注齐全 → 合规导出。铁律：图不错误改变结论（截断轴/双轴混淆/色阶非线性都算）。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、数据表、目标期刊/报告要求（尺寸/格式/配色）。
2. 数据口径声明：缺失/异常/重复如何处理（继承清洗结论或本步声明）——画图前定稿。

## 3. 工作流程

### Step 1 假设与类型选择
- 统计假设是否成立（比较类需检验类型匹配）。
- 图表类型按数据关系选：`{比较→柱/箱线, 关系→散点, 趋势→折线, 构成→堆叠（慎用饼图）, 分布→直方/小提琴}`，选择理由登记。

### Step 2 编码正确性
- 位置/长度编码不截断（截断轴必须显式标注）；色阶线性一致；颜色数=分类数；色觉安全（冗余编码：形状/纹理/标签）。
- 误差线含义注明（SD/SEM/CI 按数据）；样本量标注。

### Step 3 标注齐全
- 轴标签+单位+量级、图例、显著性标记（与检验对应）、面板编号（a,b,c）、图注覆盖读图所需全部信息。

### Step 4 导出与复现
- 按目标要求导出（分辨率/矢量/字体嵌入）；绘图代码交付（数据→图可一键重绘）；图-数据对应关系登记（哪列→哪个编码）。

### Step 5 规格合规审计（脚本执行，发表级门槛，不可跳过）
把每张图的选型/编码/标注/样式/导出写成 `spec.json`，运行：

```
python3 scripts/figure_spec_check.py spec.json --images fig1.png fig2.pdf ...
```

→ `figure_audit.csv`（逐规则 PASS/WARN/FAIL + 依据）、`figure_summary.json`、`counts.json`。**存在 FAIL 即不得宣称发表级**（脚本退出码 1）。

| 规则 | 检查点 | 判级 |
|---|---|---|
| R1 图型适配 | pie/radar 用于 comparison/trend（角度面积夸大差异） | FAIL |
| R2 零基线 | 柱状图 y 轴非零起点（长度编码夸大） | FAIL |
| R3 面积编码 | 用面积表达数值大小 | WARN |
| R4 双轴 | 未说明两轴口径 | WARN |
| R5 类别数 | > 8 类靠颜色区分 | WARN |
| R6 标注完整 | 轴标目/单位/图例/误差线定义/n/统计方法/独立图注 缺项 | FAIL |
| R7 可读性 | 最小字号 < 7pt、非色盲友好、灰度不可辨 | FAIL |
| R8 导出规格 | 位图 dpi < 300；矢量未声明字体嵌入 | FAIL |
| R9 画布宽度 | 单栏 > 90mm / 双栏 > 190mm | WARN |
| **R10 实测 DPI** | **读真实 PNG 的 IHDR 像素与 pHYs 元数据** | FAIL/WARN |
| **R11 有效 DPI** | **按实际输出栏宽反算 `像素宽 / (mm/25.4)`** | FAIL |

**R10/R11 是本题关键防呆**：只看声明值会漏掉"声称 300dpi 但图只有 300px"的情况。实测样例中一张声明 150dpi 的图，按 120mm 单栏输出**有效 dpi 仅 63.5**，被精准判 FAIL——这是纯声明式检查抓不到的。PNG 解析用标准库 `struct`+`zlib`，无第三方依赖。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "data_visualization",
  "status": "success | partial | failed",
  "data_scope": {"missing_policy":"NA不进图","outlier_policy":"保留并标注","source":"cleaned.csv"},
  "figure": {"file":"fig1.png/pdf","type":"grouped bar","type_reason":"组间比较",
             "encoding":{"x":"组别","y":"均值(mg/L)","color":"处理(2类)","error_bar":"95%CI"},
             "axes":{"y_start":0,"truncated":false},"colorblind_safe":true},
  "annotations": {"axis_units":"mg/L","legend":"完整","significance":"*p<0.05 (t检验)","n_labels":true,"caption":"图注草稿"},
  "data_link": [{"encoding":"y","column":"conc_mean"},{"encoding":"error_bar","column":"ci95"}],
  "export_check": {"dpi":300,"fonts_embedded":[],"size_compliant":true},
  "figure_audit_file": "figure_audit.csv",
  "audit_counts": {"PASS":0,"WARN":0,"FAIL":0},
  "publication_ready": true,
  "measured_image_dpi": [{"file":"fig1.png","width_px":1004,"dpi_meta":300.0,
                          "effective_dpi_at_85mm":300.0}],
  "blocking_failures": [],
  "code": "plot.py",
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：data_scope 先声明；编码不扭曲（截断/双轴显式处理）；标注五要素齐；data_link 使图可复现；代码交付。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 数据口径未声明 | 先声明再画（不画口径不明的图） |
| 目标要求冲突（如黑白印刷） | 灰度/纹理适配 + 登记 |
| 预算不足 | 核心图先行（partial） |

## 6. 自查清单

1. [ ] 口径先声明？假设检查？
2. [ ] 编码无扭曲？色觉安全？
3. [ ] 标注五要素（轴/图例/误差/显著性/样本量）齐？
4. [ ] 图可由代码+数据复现？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] figure_audit.csv 真实生成？R1–R9 逐条判级带依据？
7. [ ] **实测图像 DPI 与按栏宽反算的有效 DPI 都核过**（R10/R11）？
8. [ ] 0 个 FAIL 才宣称 publication_ready？WARN 已登记处置？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**规格审计、DPI 计算、像素核验一律脚本执行**（`scripts/` 已捆绑），不靠目测；模型请求用于图型选择理由与图注撰写。绘图代码一次成型，导出检查合并执行。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `figure_spec_check.py` | `python3 scripts/figure_spec_check.py spec.json [--images fig1.png …]` | `figure_audit.csv`、`figure_summary.json`、`counts.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv`（断言 检查数=PASS+WARN+FAIL） |

`spec.json` 结构见脚本头部 docstring（figures[] 含 data_type/purpose/chart/encoding/labels/style/export）。有 FAIL 时退出码 1，修完重跑再交付。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：数据/配置/日志/文献是事实依据；不编造数据、运行结果、软件状态。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/`（数据/图/代码文件 + result.json）。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：保留原始值、规则、结果、图表/代码和质量检查；每条结论带来源定位。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
