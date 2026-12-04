# bio-replicate-errorbar-plot

生物实验样本计数与误差线作图 Skill（波尔产品周赛第 5 期 S04 · challenge-c4f793cd）。

## 用途

同一个生物样本重复检测三次 ≠ 三个独立样本。本 Skill 把实验设计纪律落成一条命令：
技术重复先聚合到独立个体 → 配对缺任一条件整体剔除 → 按声明口径算中心与误差线 →
矢量图 + 600dpi 位图 + 英文图注 + 结构化结果，四产物同源保证图文一致。

## 触发语句示例

- "按这份 design.json 把 raw.csv 画成带误差线的统计图"
- "技术重复先聚合，n 按独立个体算，配对缺失整体剔除"
- "对数口径几何均值 + 95%CI，出 600dpi 图和英文 caption"

## 快速开始

```bash
python3 scripts/make_plot.py raw.csv design.json out/
python3 scripts/audit_plot.py out/ raw.csv design.json   # 可选：十组判据独立对账
```

退出码：0=ok；1=partial（登记 issue）；2=blocked（输入不可用，落盘诊断 result.json）。

## 输入

`raw.csv`：group / individual / replicate / value 列（列名以 design.columns 为准，别名兼容）。

`design.json` 最小示例：

```json
{
 "columns": {"group":"group","individual":"individual","replicate":"replicate","value":"value"},
 "groups": ["Ctrl","Treat"],
 "paired": false,
 "error_bar": {"type":"sem","ddof":1},
 "scale": "linear",
 "technical_replicate_aggregation": "mean",
 "unit": "U/mL", "measurement": "enzyme activity"
}
```

支持变化：组数任意、重复次数任意（含 1=无技术重复）、paired true/false、
error_bar sd/sem/ci95、scale linear/log10、聚合 mean/median/geometric_mean。

## 输出契约速览

| 文件 | 内容 |
|---|---|
| figure.svg | 矢量图，图元带语义 id（pt-*/center-*/err-*/errcap-*/pair-*/nlabel-*） |
| figure.png | 4800×3300（8×5.5in @600dpi），pHYs=23622px/m |
| caption.txt | 英文图注：逐组 n 与中心、聚合规则、尺度、误差线定义、配对剔除、无 p 值声明 |
| result.json | status + 契约四字段 + 逐组 n/中心 + 口径回显 |
| metrics.json | 逐个体逐组全量数值（审计基准） |
| changes.md / issues.json | 作业说明 / 全部登记项 |

存在 `/input/case.json` 时按其 `output_contract` 复制真实字节到契约文件名（SHA256 一致）；
无法满足的必填项如实登记 missing 并置 partial，不造空壳。

## 统计口径（题面规则，不自选方法）

- 技术重复先按 design 聚合到个体，再计 n 与统计。
- 配对设计缺任一条件数据的个体整体剔除（名单在 metrics.excluded_paired）。
- 线性：算术均值。对数：log10 尺度完成聚合与全部统计，10^x 换回显示
  （中心=几何均值；误差线换回后不对称是正确行为）。
- SD（ddof 按声明）/ SEM=SD/√n / 95%CI=mean±t(0.975,n-1)×SEM。
- 不做显著性检验、p 值、新科学结论。

## 异常表

| 情形 | 行为 |
|---|---|
| 空表/值全空 | blocked empty_input（退出码 2） |
| 关键口径缺失/列对不上 | blocked design_incomplete / csv_unusable |
| 对数口径值≤0 | 行级登记剔除；全剔则 blocked |
| n=1 要 SD/SEM/CI | 中心照画、误差线不画，partial |
| 配对仅 1 组 | partial + paired_needs_two_groups |
| 专业渲染器缺失/失败 | 纯标准库降级光栅化，renderer 字段如实登记 |

## 包结构

```
SKILL.md            入口（工作流/判据/坑点/自查清单）
README.md           本文件
scripts/make_plot.py    主脚本（统计+作图+caption+契约，纯标准库）
scripts/audit_plot.py   产物级审计器（A0 独立重算 + A1–A9 几何反解）
scripts/svg_raster.py   纯标准库 SVG→PNG 降级光栅化器
scripts/xrd_common.py   SVG 解析/PNG 编解码基础件
```

## 复用与迁移

- 换题只需改 design 解析别名与统计规则；作图/审计/契约层与本题解耦。
- 审计器的「刻度回归反解」手法可迁移到任何 SVG 统计图对账：
  注意 text y 是基线（回归用 y-0.35×fs）、循环变量不得遮蔽回归系数。
- 实测：18/18 场景、9/9 篡改检出、7/7 契约、28/28 跨种子字节一致。

## 限制

- 降级光栅化器字体为 5x7 点阵 ASCII（几何/颜色保真，非专业字体渲染）；
  环境有 rsvg-convert/inkscape 时自动优先。
- CI 的 t 临界值表覆盖 df=1..30，df>30 用 Cornish-Fisher 近似并登记。
- 不支持隔行 PNG、16bit PNG 输入（本题产物均为自产 8bit RGB，不受影响）。