---
name: curve-digitize-redraw
description: 从二维折线图/竖棒图的 PNG/JPG 图片恢复曲线数据并真矢量重绘。按 meta.json 的坐标刻度做像素→数值标定（线性轴/对数轴/坐标框高度比例），按颜色分离多系列，产出 data.csv(series,x,y) + 文字与数据对象均可编辑的 figure.svg + result.json。当任务要求"图表数字化""从图片提取曲线数据""位图转矢量图""恢复图中数据并重绘"时使用。
---

# 曲线图片的数据恢复与可编辑重绘

## 0. 本题到底在做什么（先划清边界）

**做的是**：把图片里**视觉上能辨认**的曲线，按给定坐标刻度反解成数值表，再用真矢量重画一遍。

**不是做的**（题面明文边界，必须写进交付说明）：
- 恢复的是图片中视觉上能够辨认的曲线数据，**不等于找回实验当年已经丢失的原始测量记录**。逐列采样得到的是"曲线的视觉轨迹"，采样密度由像素分辨率决定，不是原始实验的采样点。
- **严禁把原 PNG/JPG 位图整体嵌入 SVG 冒充矢量重绘**。产物里不允许出现 `<image>`、`data:image`、`base64`、`<foreignObject>`。
- 不扩展为任意自然照片、概念插画、复杂工程图纸的矢量化重建。只处理二维折线图与竖棒图。

## 1. 运行时接口与执行步骤（题面原文，权威）

题面规定的调用方式：

```
digitize.py <图片> <meta.json> <输出目录>
```

### Step 0：先定位 Skill 包与输入（**不做这步后面必然 FileNotFound**）

Skill 包可能被解压到任意目录，当前工作目录**不一定**是包目录；
本题题面**没有规定** `/input`、`/app` 之类固定路径，一切以命令行传入的实际路径为准。
先确定包根 `SKILL_DIR`（含本 SKILL.md 的目录），再确认输入文件真实存在：

```bash
# 1) 定位包根 SKILL_DIR = 本 SKILL.md 所在目录
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
ls "$SKILL_DIR/digitize.py" "$SKILL_DIR/scripts/digitize.py" 2>/dev/null

# 2) 列出输入材料，确认图片与 meta.json 的真实文件名（不要假设文件名）
ls -la <输入目录>
```

**包根与 `scripts/` 下都有同名入口**，以下三种调用等价、产物字节一致：

```bash
python3 "$SKILL_DIR/digitize.py" <图片> <meta.json> <输出目录>
python3 "$SKILL_DIR/scripts/digitize.py" <图片> <meta.json> <输出目录>
cd "$SKILL_DIR" && python3 digitize.py <图片> <meta.json> <输出目录>
```

推荐第一种（绝对路径，与工作目录无关）。输出目录不存在会自动创建。

### Step 0.5：环境探测（不假设第三方库存在）

本题 resources 只声明 harness + dataset，**不保证 PIL/numpy/matplotlib 可用**。
本 Skill 的 PNG/JPEG 解码是纯标准库实现，无需任何第三方库即可运行：

```bash
python3 -c "import sys; print(sys.version)"      # 只需 Python 3.8+
```

### 必产交付物（题面「平台怎样测试这个 Skill」明列）

| 文件 | 内容 | 硬约束 |
|---|---|---|
| `data.csv` | 恢复的曲线数据表 | **表头固定 `series,x,y`**，一点一行 |
| `figure.svg` | 可编辑重绘矢量图 | 文字为 `<text>`；折线 `<polyline>`、竖棒 `<rect>`；**禁位图嵌入** |
| `result.json` | 符合平台统一约定的结果 | `status` / `points_by_series` / `frame_source` / `y_axis_type` + **统一约定四件**：`sources`（输入文件+sha256+产物清单）/ `uncertainty`（issues 真实导出）/ `changes`（指向 changes.md+sha256）/ `case_id`（存在时原样） |

附带产出（增强可核验性，非题面必需但一并落盘）：
`metrics.json`（标定与几何）、`changes.md`（口径与降级说明）、`issues.json`（问题清单）。

**注意**：本题输入材料只有「PNG/JPG 图片 + meta.json」，**没有 case.json、
没有 output_contract、没有固定的 /input 或 /app 路径**。一切以命令行传入的
实际路径为准。脚本内保留的 `load_case_json` 仅在**确实存在** case.json 时才生效
（兼容其他题型），本题正常流程不会触发，不要因为找不到 case.json 而报错或停摆。

## 2. 输入规格

- 图片：PNG（8bit，color type 0/2/3/4/6，非隔行）或 JPG（**基线 SOF0**）。
  渐进式 JPEG（SOF2）如实报错 `image_unreadable`，不假装解出来。
- `meta.json` 必需字段：
  - `x_axis`: `label` / `type`(必须 linear) / `min` / `max` / `ticks`
  - `y_axis`: `label` / `type`(`linear`|`log10`|`fraction`) / `min` / `max` / `ticks`
  - `series[]`: `name` / `color`(hex 或 rgb()) / `type`(`line`|`bar`)
- 可选：`title`、`plot_frame`(`x0,y0,x1,y1` 像素坐标框)。
  不声明时自动检测轴线；检测不到且无声明 → `frame_not_found` 阻断。

**横轴恒为线性轴**（题面变化范围）。meta 若声明 x 为 log → 报 `x_axis_not_linear` 阻断。

## 3. 工作流

### Step 1 解码（纯标准库，不赌第三方库）
本题 resources 只声明 harness + dataset，**不保证 PIL/numpy 可用**。
故 `image_io.py` 自带：
- PNG：zlib 解压 + filter 0–4 全部重建（Sub/Up/Average/Paeth）。
- JPEG：marker 解析 → Huffman → DC 差分 + AC 游程 → zigzag 反排 → 反量化
  → 可分离 8×8 IDCT → 色度 fancy 三角上采样 → YCbCr→RGB。
  含 FF00 字节填充与 RST marker 处理。

### Step 2 坐标框定位
优先级：`meta.plot_frame` 显式声明 > 自动检测（逐行/逐列找长度 >30% 画布的连续深色段，
底轴取 y 最大、顶边 y 最小、左轴 x 最小、右边 x 最大）> **轴线自身端点**补缺失边
> 系列像素极值兜底（登记 `frame_edge_from_data_pixels`）。
**开放边框（seaborn 风格无上/右边框）必须用左轴 y 跨度 / 底轴 x 跨度补边**——
用数据像素极值会在数据没顶到轴顶时整体错位（实测 median_rel_err 0.1086→0.0031）。
`result.json.frame_source` 记录来源（`meta_declared`/`detected`/`detected_open_frame`）。

### Step 2.5 图例色块剔除（真实科研图必做）
`strip_legend_swatch` 自动剔除图例短线，三条同时满足才判（避免误删真实水平段）：
① 同一 x 窗口内 y 恒定（跨度≤3px）；② 窗口宽 8..80px 且每列有像素；③ 与主曲线分离
（窗口外邻列同 y 附近无像素）。仅对 line 系列生效。不剔时图例被当数据，
实测最大相对误差 1.21（对数图 4.73）→ 剔除后 ≤0.034。

### Step 3 像素→数值标定
```
px2x(px) = xmin + (px - x0)/(x1 - x0) * (xmax - xmin)      # 横轴恒线性
f        = (y1 - py)/(y1 - y0)                              # 0=底 1=顶
linear   : y = ymin + f*(ymax - ymin)
log10    : y = 10 ** (log10(ymin) + f*(log10(ymax)-log10(ymin)))
fraction : y = f                                            # 坐标框高度比例
```
对数轴 `y_min <= 0` 直接阻断（`log_axis_nonpositive_min`）。

### Step 4 系列分离（三级判定，逐级只在上级未命中时启用）
1. **严格欧氏聚类** tol=60（吸收 JPEG 振铃）→ 直接归属。
2. **色相兜底**（仅明显非灰像素）：归一化色度向量余弦 ≥0.985
   **且**逐通道差 ≤90，登记 `color_relaxed_match`。
   两个条件缺一不可——只靠余弦会把红 (214,39,40) 误判成洋红 (255,0,255)。
3. **白底 alpha 混合反解**（抗锯齿淡边的物理模型，不是放宽容差）：
   绘图库按覆盖率 a 把线色混白，观测色 = `255 - a*(255-c)`。
   最小二乘反解 `a = Σ(255-p)(255-c) / Σ(255-c)²`，要求 a∈[0.15,1]
   **且**逐通道残差 ≤12 才归属，登记 `antialias_edge_recovered`（info）。
   残差门限 12 远严于第 1 级的欧氏 60；灰阶像素（r=g=b）反解后残差必然超限，
   轴线与文字不会被误收。**缺这一级时真实 matplotlib 图会整列丢淡边 → 误判 partial。**

### Step 5 数据提取
- **折线**：逐列取该系列像素 y 的中位数（抗锯齿/压缩噪声）。
  内部缺列（竖棒遮挡、压缩丢列）按左右最近已知列**线性插值**补齐；
  两端**不外推**（无依据）。补洞占比 ≥5% 或 ≥8 列 → `line_gaps_interpolated`
  并判 `partial`；零星缺列记 `line_gaps_minor`，不影响 status。
- **竖棒**：连续列段（允许 2px 间隙）→ 每段顶边取各列最小 y 的中位数，
  中心 x 取段中点，左右边界另存 `metrics.bars`（data.csv 仍只有 series,x,y）。

### Step 6 裁剪与钳制
线宽/抗锯齿会让笔画溢出坐标框 1–2px。先 `clip_pixels` 裁到框内，
再 `clamp_data` 把反解值钳到声明轴范围，越界量登记 `values_clamped_to_axis`。
**不钳制会输出 x=-0.033 / 10.033 这类越界点**（实测）。

### Step 7 真矢量重绘
900×620 画布。文字全部 `<text>` 且显式 `font-family`；
折线 `<polyline class="data-line" data-series="...">`；
竖棒 `<rect class="data-bar" data-series="...">`；
刻度 `ticklabel-x/y`、轴名 `label-x/y`、图例 `legend-swatch` + `legend-label`。
语义 class/id 让下游能定位每个对象编辑。

### Step 8 自查与落盘
先写最小可用 `data.csv` + `figure.svg` + `result.json`，再补 metrics/changes/issues。
预算内中断也有可评分产物。

**落盘后必跑独立审计**（把可核验记录写进 result.json）：

```bash
python3 "$SKILL_DIR/scripts/audit_digitize.py" <输出目录> --meta <meta.json>
```

审计器落盘 `audit_report.json` 并把 `verification`（passed/total/failed/all_pass）
写进 result.json。**verification.all_pass=true 才可声称全部判据通过**；
有 FAIL 项如实保留 partial，不删判据不放宽容差。
无 --meta 时审计器自动回退读 metrics.json 的 calibration（轴范围未知会把
A3 相对误差放大 100 倍误判，已修）。

## 4. 独立审计（audit_digitize.py）

```
audit_digitize.py <输出目录> [--meta meta.json] [--truth truth.json]
```
**不复用 digitize.py 的任何计算**，从产物反向核验四评分维度：

| 判据 | 对应题面维度 | 做法 |
|---|---|---|
| A1 | ④ SVG 真正可编辑 | 无 `<image>`/base64/foreignObject；文字为 `<text>` 且有 font-family；数据对象为 polyline/rect |
| A2 | ① 坐标标定 | 从 SVG 刻度标签**最小二乘回归**像素↔数值，残差 <0.6px；轴端点与回归一致 <1.5px；刻度值集合与 meta 逐项相等 |
| A3 | ②③ 数据与图一致 | 由回归**反解** SVG 几何得数据点，与 data.csv 逐点比对（相对容差 2e-3） |
| A4 | ③ 样式对应 | 轴名/图例名/系列颜色与 meta 一致（色差 ≤2） |
| A5 | ① 系列区分 | 系列集合一致、各系列非空、polyline 点数=csv 行数、折线 x 单调 |
| A6 | ③④ 竖棒真矢量 | rect 数=csv 棒记录数，宽高有效 |
| A7 | 输出契约 | 表头恰为 `series,x,y`；数值有限；x/y 在轴范围内；对数轴 y>0 |
| A0 | ② 恢复合理性 | 有已知真值时逐点复核（相对容差 2%，绝对兜底 0.5） |

**审计器自身的三条纪律**（S04 血泪沿用）：
1. SVG `<text>` 的 `y` 是**基线不是视觉中心**，刻度回归必须用 `y - 0.35*font_size`。
2. 像素扫描的循环变量**不得遮蔽回归系数**（用 `pr/pg/pb`，不用 `a/b`）。
3. 判据不适用时**跳过而非 FAIL**（纯竖棒图没有折线，A3 应记 `A3_polyline_na`）。

## 5. 退出码与 status

| 退出码 | 含义 |
|---|---|
| 0 | `status=ok`，全部判据通过 |
| 1 | `status=partial`，有实质降级（系列无像素、折线点过少、竖棒未找到、实质遮挡补洞、契约不满足） |
| 2 | `status=blocked`，输入不可用（图片缺失/损坏、meta 不可读/非对象/缺轴范围、y 类型未知、颜色非法、对数轴非正 min、横轴非线性、色不符无像素、坐标框找不到） |

阻断时**仍写 result.json**（含 `blocked_reason`），不空手退出。

## 6. 异常处理表

| code | 触发 | 处理 |
|---|---|---|
| `image_unreadable` | 魔数不符 / 渐进式 JPEG / zlib 错 | 阻断，如实报错不猜 |
| `meta_incomplete` | 缺轴范围、类型未知、颜色非法 | 阻断，列出全部 error |
| `x_axis_not_linear` | meta 声明横轴非线性 | 阻断（超出题面范围） |
| `log_axis_nonpositive_min` | 对数轴 min≤0 | 阻断 |
| `frame_not_found` | 无轴线且无声明框 | 阻断 |
| `no_series_pixels` | 声明色在图中找不到 | 阻断（色不符）|
| `series_no_pixels_in_frame` | 系列像素全在框外 | partial |
| `color_relaxed_match` | 走了色相兜底 | 登记像素数 |
| `antialias_edge_recovered` | 走了白底 alpha 反解 | 登记像素数（info，不降级）|
| `line_gaps_interpolated` | 实质遮挡补洞 | partial + 说明插值口径 |
| `line_gaps_minor` | 零星缺列 | 登记，不降级 |
| `values_clamped_to_axis` | 反解越界被钳 | 登记数量 |

## 7. 实测证据（提交前必跑）

- **22/22 场景**：13 正例（linear/log10/fraction × 折线/竖棒/混合 × 1/2/3 系列 ×
  PNG/JPG q60·q85·q95 × 4:2:0·4:2:2·4:4:4 × 显式框/自动检测）+ 9 坏例全部按预期阻断。
- **11/11 篡改检出**：位图嵌入、文字转 path、折线平移、csv 篡改、刻度篡改、
  颜色篡改、图例篡改、轴名删除、表头改错、竖棒转 path、越界点。
- **13/13 跨种子字节一致**：`PYTHONHASHSEED=1/999/random` 各跑一遍，
  6 个产物文件 SHA256 全等（78 个哈希）。凡进产物的集合遍历一律 `sorted()`。
- **JPEG 解码第三方裁判**：用 PIL 生成真实 JPEG，**基准取 PIL 解码后的图**
  （不是编码前的原图），四种 quality×subsampling 组合逐像素 MAE <0.36、max ≤3。
- **6/6 真实风格图（matplotlib 渲染，抗锯齿+网格+图例，无 plot_frame）**：
  linear/log10/fraction/分组竖棒/开放边框/JPEG q90，逐点真值对账
  **中位相对误差 ≤0.0115、最大 ≤0.031 全 PASS**，且 **6/6 `rc=0` / `status=ok`**。
  修复前开放边框 0.1086 FAIL、图例污染最大 1.21（对数 4.73）。
  **自造理想图像素图测不出这两处，必须用真实绘图库出图。**
- **v6 抗锯齿淡边归属修复（本轮）**：对数图此前缺 12 列（2.44%）触发实质降级
  → `status=partial` / `rc=1`，**尽管 data.csv 精度已 PASS**。补第 3 级白底
  alpha 混合反解后缺列归零，`rc=0`，且对数 S1 中位误差 0.0096→**0.0072**（更准）。
  22/22 场景、11/11 篡改、6/6 产物跨种子 SHA256 全等，零回归。

## 8. 坑点清单（14 条，实测沉淀）

1. **反量化索引错位**：量化表若已按自然序重排（`q[_ZIGZAG[k]]=vals[k]`），
   取值必须用 `qt[_ZIGZAG[k]]` 而非 `qt[k]`。错位后 DC 全对、AC 系数看似匹配，
   但 IDCT 输出错，表现为"硬边缘处 MAE 6+、平滑图却 0.007"。
2. **JPEG 校验基准**：必须拿 PIL **解码后**的图做基准，拿编码前原图比会把
   编码器本身的有损量化算成解码 bug。
3. **色度上采样**：最近邻在硬边缘处与 libjpeg 差可达 200+，须用三角 fancy
   （输出像素中心映射 `(x+0.5)/hs-0.5` + 双线性 + 边界 clamp）。
4. **线宽溢出**：3px 笔画在端点向外溢 1px，不裁剪会反解出越界 x。
5. **遮挡空洞**：混合图竖棒盖住折线，被覆盖列无该系列像素 → 必须内部插值补洞，
   且**两端不外推**。
6. **补洞要分级**：正弦陡坡缺 1 列是正常采样，判 partial 会误伤正例；
   按占比 ≥5% 或 ≥8 列区分实质遮挡。
7. **色相兜底不能只看余弦**：红与洋红的归一化色度向量夹角小，
   必须叠加逐通道差约束，否则"颜色不符"坏例检不出。
8. **SVG text 的 y 是基线**：刻度回归用 `y-0.35*fs`，否则截距系统性偏移。
9. **审计器循环变量遮蔽**：像素扫描用 `a,b` 会覆盖回归 slope/intercept，
   反解出 1e+253 垃圾。
10. **判据不适用 ≠ FAIL**：纯竖棒图 checked=0 应跳过 A3 折线项。
11. **渐进式 JPEG 如实报错**：SOF2 不支持就说不支持，不输出半张图。
12. **fraction 口径的 y 不受 y_min/y_max 显示范围约束**，钳制时要排除。
13. **set 遍历不可复现**：凡进产物的集合一律 `sorted()`，
    用 `PYTHONHASHSEED` 对照验证是最硬的可复现证据。
14. **"数据对"不等于"状态对"**：抗锯齿淡边（红 `#d62728` 混白得 `(236,158,159)`，
    覆盖率 a≈0.47）被欧氏 tol=60 与色相余弦两级同时拒绝 → 整列丢失 → 插值补洞
    占比超阈值 → 全题 `status=partial`。**正确修法不是放宽阈值，而是补物理模型**：
    观测色 = `255 - a*(255-c)`，反解 a∈[0.15,1] 后逐通道残差 ≤12 才认
    （灰阶像素残差必然超限，不会误收轴线/文字）。

## 9. 复用与效率

- `image_io.py` 可独立用于任何需要纯标准库读 PNG/JPG 的题。
- `audit_digitize.py` 的刻度回归 + 几何反解框架可迁移到其他"图文对账"题。
- 效率约束：480×360 图全流程 <2s；大图逐像素聚类为 O(w·h·系列数)，
  系列数多时先按色相分桶。预算内先落盘最小可用产物再增强。