# curve-digitize-redraw

把二维折线图/竖棒图的 **PNG/JPG 图片**恢复成数据表，并用**真矢量**重绘。
纯标准库实现，不依赖 PIL / numpy / matplotlib。

## 快速开始

```bash
python3 scripts/digitize.py chart.png meta.json out/
python3 scripts/audit_digitize.py out/ --meta meta.json --truth truth.json
```

产出 `out/data.csv`（表头固定 `series,x,y`）、`out/figure.svg`（文字与数据对象均可编辑）、
`out/result.json`、`out/metrics.json`、`out/changes.md`、`out/issues.json`。

## 什么时候用

- "把这张曲线图的数据提取出来"
- "图表数字化 / digitize plot"
- "位图转矢量图，文字要能改"
- "恢复图中数据并重新画一遍"

**不适用**：自然照片、概念插画、复杂工程图纸的矢量化；三维图、饼图、散点图。

## meta.json 最小样例

```json
{
  "title": "Growth curves",
  "x_axis": {"label": "Time (h)", "type": "linear", "min": 0, "max": 10,
             "ticks": [0, 2, 4, 6, 8, 10]},
  "y_axis": {"label": "OD600", "type": "log10", "min": 1, "max": 10000,
             "ticks": [1, 10, 100, 1000, 10000]},
  "series": [
    {"name": "WT",  "color": "#D62728", "type": "line"},
    {"name": "Mut", "color": "#1F77B4", "type": "line"}
  ],
  "plot_frame": {"x0": 70, "y0": 40, "x1": 420, "y1": 300}
}
```

`plot_frame` 可省略（自动检测轴线）。`y_axis.type` 支持
`linear` / `log10` / `fraction`（坐标框高度比例）。横轴恒为线性。

## 输出契约速览

| 文件 | 关键约束 |
|---|---|
| `data.csv` | 表头**必须**是 `series,x,y` |
| `figure.svg` | 文字 `<text>`；折线 `<polyline>`；竖棒 `<rect>`；**禁 `<image>`/base64** |
| `result.json` | `status` ∈ ok/partial/blocked；`points_by_series`；`frame_source` |

若输入目录有 `case.json`，其 `output_contract` 优先，自动做文件名别名映射。

## 退出码

- `0` ok：全部判据通过
- `1` partial：有实质降级（遮挡补洞、系列无像素、契约不满足）
- `2` blocked：输入不可用（图片损坏、meta 缺字段、色不符、坐标框找不到）

阻断时仍写 `result.json`（含 `blocked_reason`），不空手退出。

## 异常表（常见）

| code | 含义 |
|---|---|
| `image_unreadable` | 图片损坏或渐进式 JPEG（如实报错，不猜） |
| `meta_incomplete` | 缺轴范围 / y 类型未知 / 颜色非法 |
| `log_axis_nonpositive_min` | 对数轴 min ≤ 0 |
| `frame_not_found` | 无轴线且未声明坐标框 |
| `no_series_pixels` | 声明颜色在图中找不到 |
| `line_gaps_interpolated` | 遮挡导致的内部缺列已线性插值（判 partial） |
| `values_clamped_to_axis` | 反解值越界已钳到轴范围 |

## 能力边界（务必写进交付说明）

恢复的是**图片中视觉上能辨认的曲线**，不等于找回实验当年丢失的原始测量记录。
采样密度由像素分辨率决定。**严禁把原位图嵌入 SVG 冒充矢量重绘**。

## 文件清单

```
SKILL.md                    工作流、判据、坑点（13 条）
README.md                   本文件
scripts/digitize.py         主脚本（题面接口）
scripts/audit_digitize.py   独立审计器（A0–A7，不复用主脚本计算）
scripts/image_io.py         纯标准库 PNG/JPEG 解码
scripts/xrd_common.py       颜色解析等公共工具
scripts/svg_raster.py       SVG 光栅化（预览用，可选）
```

## 实测证据

- 22/22 场景通过（13 正例 + 9 坏例），覆盖三种 y 轴 × 折线/竖棒/混合 ×
  1–3 系列 × PNG/JPG（q60/q85/q95，4:2:0/4:2:2/4:4:4）× 显式框/自动检测。
- 11/11 篡改全部检出（位图嵌入、文字转 path、几何平移、数值篡改、
  刻度篡改、颜色/图例/轴名篡改、表头改错、竖棒转 path、越界点）。
- 13/13 案例跨 `PYTHONHASHSEED=1/999/random` 产物 SHA256 全等（78 个哈希）。
- JPEG 解码以 PIL 解码结果为裁判，四种组合逐像素 MAE < 0.36、最大差 ≤ 3。

## 复用

`image_io.py` 可独立用于任何需要纯标准库读图的场景；
`audit_digitize.py` 的「刻度回归 → 几何反解 → 与数据表对账」框架
可迁移到其他图文一致性核验任务。