# artwork-export-preflight

按技术要求把已有 matplotlib 作图脚本导出为 TIFF / PDF / EPS 科研图稿，
并对**真实落盘文件**逐项实测预检。

## 何时触发

- 「按规范导出图稿」「期刊投稿格式检查」「preflight」
- 「TIFF 300dpi LZW」「PDF 字体嵌入」「EPS 矢量保留」
- 「导出后文字被裁」「特殊符号缺失」「文件打不开」

## 快速调用

```bash
# 导出 + 预检（题面接口）
python3 export_artwork.py requirements.json make_figure.py out/

# 独立审计预检报告是否真实（不读导出参数，只重测真实文件）
python3 audit_preflight.py out/ --json out/audit.json

# 一条命令跑完四步实测（26 场景 + 不变量 + 跨种子 + 审计器）
python3 selftest/selftest.py            # 产物落包外临时目录，不污染提交包
python3 selftest/selftest.py --work /tmp/s06   # 保留产物便于查看
```

包根与 `scripts/` 都有同名入口，产物字节全等。

## 输入

1. **技术要求 JSON**：`file_name` / `format` / 物理尺寸（inch 或 mm/cm）/
   `dpi` / `color_mode` / `compression` / `font` / `font_embed` /
   `transparent` / `min_linewidth` / `max_size_mb` / `bit_depth` / `vector`。
   支持嵌套分组（`output` / `size` / `raster`）与 20 组键别名，缺项走默认并登记。
2. **作图脚本**：提供 `make_figure()` 返回 matplotlib `Figure`。

## 输出

| 文件 | 说明 |
|---|---|
| `<file_name>` | 目标图文件 |
| `preflight.json` | 逐项 `required`/`measured`/`pass` + `all_pass` + `honesty` |
| `result.json` | 平台统一约定 + `case.json` 契约映射 |
| `changes.md` | 过程与版面调整记录 |
| `issues.json` | 问题清单 |
| `audit.json` | 独立审计结果（可选） |

退出码：`0` 全通过 / `1` partial / `2` blocked（blocked 也落诚实报告）。

## 文件分工

| 文件 | 行数 | 职责 |
|---|---|---|
| `scripts/export_artwork.py` | 1220 | 主流程：读要求→改图元→导出→重开实测→写报告 |
| `scripts/file_probe.py` | 396 | 只读标签探针（TIFF IFD / PDF 对象 / EPS DSC / PNG chunk），按真实文件头分派 |
| `scripts/audit_preflight.py` | 260 | 独立审计器，14 类审计码，第三方重测对账 |
| `scripts/tiff_io.py` | 622 | TIFF 标签读写底座 |
| `export_artwork.py` / `audit_preflight.py` | 各 20 | 包根转发壳 |
| `selftest/selftest.py` | 78 | 统一自测入口，四步一条命令；产物落包外 |
| `selftest/{make_demo,run_all,invariance_test,audit_test}.py` | 900 | 场景生成与四步实测脚本 |

## 依赖

- **必需**：Python 3 标准库 + matplotlib（输入作图脚本本身依赖）
- **可选增强**（探测到才用，失败即降级）：PIL（TIFF 标签与渲染）、
  pypdfium2（PDF 像素渲染）、Ghostscript / mutool / magick（EPS 像素渲染）

`requirements.txt` 列出可选增强项；全部缺失时仍能纯标准库跑通并如实标注未验证项。

## 实测结论

26 场景 26 PASS / 0 FAIL；物理尺寸不变量 13/13；跨种子 15/15；
审计器正例零误报 + 13 项篡改全检出 + 边界 2/2。详见 SKILL.md 实测证据表。

## 已知限制

- 未在 Illustrator / Photoshop / CorelDRAW 中实际打开测试，**不声称已验证外部软件兼容**。
- 无 Ghostscript 时 EPS 只做 PostScript 算子实测（`rendered='operators_only'`），
  **不冒充像素级渲染**。
- 矢量格式的栅格 dpi、逐图元色彩空间标 `pass=null`（不适用），不写成通过。
- EPS 格式本身不支持真透明；要求真透明时如实判不通过。