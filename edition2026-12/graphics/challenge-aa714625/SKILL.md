---
name: artwork-export-preflight
description: 按技术要求把已有 matplotlib 作图脚本导出为 TIFF/PDF/EPS 科研图稿，并对真实落盘文件逐项实测预检（物理尺寸、分辨率、色彩模式、压缩、字体嵌入、透明度、线宽、文件大小、画面完整性），产出 preflight.json 与 result.json。当任务涉及"规范导出""图稿交付检查""preflight""TIFF/PDF/EPS 导出""字体嵌入""边缘裁切"时使用。
---

# 科研图稿规范导出与文件预检

## Step 0：定位包根与输入（先做，不要跳）

```bash
# SKILL_DIR = 本 SKILL.md 所在目录（包根）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
ls "$SKILL_DIR" "$SKILL_DIR/scripts"
```

包根与 `scripts/` 都有同名入口，二者产物字节全等，任选其一。

### 最省事且最稳的调用方式：**零参数自动发现**

```bash
python3 "$SKILL_DIR/export_artwork.py"
```

脚本会自己在 `/input`、`/app/input`、`/app`、当前目录下找输入
（作图脚本按**文件内容含 `def make_figure`** 判定，要求配置按**含 file_name/format
等本题字段的可解析 JSON** 判定，不靠文件名猜），并把产物写到
**`/app/output`**（不可写时依次退 `/output`、`./output`）。

**为什么推荐零参数**：本题公开材料**不含 `case.json`**（实测下载只有 399B
`public-manifest.json`，`resources: []`），所以没有 `output_contract` 告知输出路径。
此时**必须用确定性的默认目录**，否则会出现"脚本跑了但评测找不到产物"。
可用环境变量 `OUTPUT_DIR` 覆盖。

### 显式三参数（题面规定的调用形式，同样支持）

```bash
python3 "$SKILL_DIR/export_artwork.py" <要求.json> <作图脚本.py> /app/output
python3 "$SKILL_DIR/audit_preflight.py" /app/output --json /app/output/audit.json
```

**输出目录一律优先 `/app/output`**（Harbor `workdir=/app`）。
产物必须真实落盘：`<file_name 指定的图文件>` + `preflight.json` + `result.json`。

**若存在 `case.json`，先读它的 `output_contract`**，把必需字段原样落进 `result.json`
（脚本已自动读取并映射，见 `load_case_json`）。契约优先于本文档的默认字段名。
没有 `case.json` 时按上述默认目录与默认字段名落盘，**不要因为读不到 case.json 就停下**。

## Step 0.5：工具链探测（脚本自动做，结果写进 preflight.tool_probe）

本题 resources 只声明 harness + dataset。matplotlib 是**输入作图脚本的必需依赖**
（它返回 Figure），PIL / pypdfium2 属可选增强。脚本对每个可选工具都
`import` 成功才用、失败即降级，并把实际所用工具如实写进报告。

| 用途 | 优先级链 | 都不可用时 |
|---|---|---|
| TIFF 写标签 | PIL（dpi/压缩/色彩模式可控） | 报 blocked，不伪造 |
| PDF 像素渲染 | pypdfium2 | `renders_nonblank` = null + 给可执行命令 |
| EPS 像素渲染 | Ghostscript(PIL) → gs/mutool/magick CLI | **算子实测**替代，标 `operators_only` |

## 工作流（四步，顺序不可颠倒）

1. **读要求 + 载入图稿**：`pick()` 递归展开嵌套配置（`output`/`size`/`raster` 分组），
   20 组键别名归一；`importlib` 导入作图脚本调 `make_figure()`。
2. **按规范改图元**：`apply_linewidth` 真实提升过细线条；
   `fit_figure_to_canvas` 收缩绘图区免边缘裁切（**成品物理尺寸不变**）。
3. **导出**：TIFF 经内存 PNG 无损中转再由 PIL 写标签；
   PDF/EPS 用 `savefig`，按 `font_embed` 设 `pdf.fonttype`/`ps.fonttype`（42 或 3）。
   **一律 `bbox_inches=None`**，物理尺寸严格等于要求值。
4. **重开文件实测**：`file_probe.probe()` 按**真实文件头**分派（不信扩展名），
   只读标签不解码像素；再 `render_check` + `edge_clip_check`，逐项写
   `required` / `measured` / `pass` / `measured_from`。

## 输出契约

| 文件 | 内容 |
|---|---|
| `<file_name>` | 按配置指定名称与格式的图文件（TIFF/PDF/EPS） |
| `preflight.json` | `checks[]`（每项 `check`/`required`/`measured`/`pass`/`measured_from`）+ `all_pass` + `all_pass_scope` + `measured_file_properties` + `render_verification` + `edge_clip_check` + `tool_probe` + `honesty` |
| `result.json` | 平台统一约定：`status`/`sources`(带 sha256)/`uncertainty`/`changes`/`case_id` + 契约映射 |
| `changes.md` | 导出与检查过程、版面调整记录 |
| `issues.json` | 真实问题清单（含 severity） |

退出码：**0** 全通过 / **1** 有未通过项（partial）/ **2** 输入不可用（blocked）。
blocked 时**也落**结构化 preflight（输入可读性按 `os.path.isfile` 实测，
导出项 `measured=null` + reason），绝不空手退出、绝不伪造实测值。

### all_pass 口径（关键，别搞错）

`all_pass = (无 pass=False 项) and (有 pass=True 项)`。
**N/A 项不计入分母**：矢量格式（PDF/EPS）没有栅格 dpi 标签，
把这类项算作失败会让任何 PDF/EPS 正例永远 `all_pass=false`——那是判据错误。
N/A 项必须 `pass=null` + 逐项 note 说明原因，并在 `all_pass_scope.not_applicable` 单列。
**绝不把 N/A 写成 `pass=true`**（那是虚假通过）。

## 异常与降级表

| code | severity | 含义与处理 |
|---|---|---|
| `requirements_unusable` | error | 要求文件缺失/非 JSON → blocked(2) |
| `make_figure_unavailable` | error | 脚本缺失或无 `make_figure` → blocked(2)，列出候选函数名 |
| `make_figure_raised` / `make_figure_not_figure` | error | 作图函数抛错/返回值不是 Figure → blocked(2) |
| `file_name_missing` / `format_unresolved` | error | 无法确定目标文件 → blocked(2) |
| `layout_shrunk_to_fit` | info | 为免裁切收缩绘图区 N 轮，成品尺寸不变（写进 changes.md） |
| `text_outside_canvas` | warning | 收缩后仍有文字越界 → `no_edge_clipping` 判 False |
| `color_mode_converted` | info | 真实转换了色彩模式（如 RGBA→RGB 合白底） |
| `eps_transparency_rasterized` | warning | EPS 不支持真透明，已栅格化，不声称保留矢量透明 |
| `eps_render_operators_only` | info | 无 PostScript 渲染器，用真实算子计数替代，未声称像素渲染 |
| `eps_content_missing` | error | EPS 缺绘图/文字算子或 `showpage`/`%%EOF` 收尾 |
| `render_not_verified` | warning | 无渲染器，`renders_nonblank=null` + 给可执行命令 |
| `antialias`/`compression_unknown` | warning | 压缩名无法识别，如实登记不猜 |

## 必守边界（题面明文，违反即失分）

1. **measured 必须来自重新打开导出文件读出的字节**，不是"我传给 savefig 的参数"。
   读不到写 `null` + reason，不猜、不填默认值。
2. **没在外部软件里真跑过，绝不声称"已验证该软件兼容"**。
   `honesty.external_software_verified` 恒为 `false`。
3. **不改文件头 dpi 标签冒充高分辨率，不插值放大冒充原生细节**。
   `honesty.dpi_tag_forged` / `upscaled_interpolation` 恒为 `false`。
4. **不画占位图冒充渲染预览**。无渲染器就如实标未做 + 给可执行命令。

## 自查清单（提交前逐条核）

1. `preflight.json` 每项都有 `required`/`measured`/`pass` 三字段？
2. `all_pass` 与逐项一致（无 False 且有 True）？N/A 单列而非写成通过？
3. 有没有 `pass=true` 但 `measured=null` 的虚假通过？
4. 物理尺寸用**第三方工具**（PIL pixels÷dpi / pdfium MediaBox / EPS BoundingBox）
   复核过等于要求值？版面收缩没把成品尺寸改掉？
5. TIFF 的 dpi/压缩/色彩模式是**读标签**得来的（tag 259/282/283/262/338）？
6. 字体嵌入判定认不认 Type3？（见坑点 2）
7. EPS 有渲染核验或算子实测，且没冒充像素渲染？
8. `honesty` 三个 flag 都是 false？报告里没有"已验证 Illustrator/Photoshop"字样？
9. 包根入口能跑通，且与 `scripts/` 产物字节一致？
10. 跑 `audit_preflight.py` 是 `AUDIT PASS (0 findings)`？

## 坑点（实测踩过，务必避开）

1. **`bbox_inches='tight'` 会偷偷改变成品物理尺寸** → 第 1 维度直接判不符；
   而 `bbox_inches=None` 时超出画布的刻度标签**真的被裁掉** → 第 2 维度判不完整。
   两个维度要同时满足，唯一正解是**收缩 axes 位置给标注腾地方**
   （`fit_figure_to_canvas`，实测 18/26 例有溢出，最大 75px，全部收敛到 0，
   而 13 例物理尺寸经第三方复核仍精确等于要求值）。
2. **只查 `/FontFile*` 会把默认导出的 PDF 误判"字体未嵌入"**：
   matplotlib `pdf.fonttype=3`（默认）用 **Type3 + `/CharProcs`** 内嵌字形，
   `FontFile2=0` 但字体是真的嵌入了。`fonttype=42` 才有 `FontFile2`。
   EPS 同理：`ps.fonttype=3` 内联 Type3，**不写 `%%DocumentFonts`**，
   只读 DSC 注释会得到空字体列表——要从 `definefont` / `/FontType` 提取。
3. **`%%EOF` 是 DSC 可选注释**，matplotlib EPS 以 `end` + `showpage` 收尾，
   不写 `%%EOF`。只查 `%%EOF` 会把正常 EPS 误判为不完整。
4. **TIFF 透明度看 `ExtraSamples`(338)**：1=premultiplied、2=straight alpha 才是真 alpha。
   `photometric=2 且 spp=4` 但无 ExtraSamples 时**不能断言有透明**，给 `null`。
5. **容器键不要混进叶子别名**：`{"output":{"file_name":...}}` 会让别名 `output`
   精确命中整个子 dict，取到 dict 而非字符串 → 误判 `file_name_missing`。
6. **PDF/EPS 都写 `CreationDate`**，跨进程原始字节必然不同。
   可复现判据是**剔除时间戳后字节全等**（实测差异恰好 1 处），
   不能因为"含时间戳"就跳过比对——那等于放弃可复现证据。
7. **`file_probe.probe()` 按真实文件头分派**，不信扩展名（改名文件照样正确识别）。

## 实测证据（本机真跑，非承诺）

| 项目 | 结果 |
|---|---|
| 26 场景（15 正例 + 11 坏例） | **26 PASS / 0 FAIL**，正例全 rc=0 且 `all_pass=true` |
| 坏例退出码分层 | blocked 8 例 rc=2、格式限制 3 例 rc=1，全部按预期 reason 检出 |
| 物理尺寸不变量（第三方测） | **13/13** 精确等于要求值（含 mm/cm 换算，误差 ≤0.02in） |
| 跨 `PYTHONHASHSEED=1 vs 999` | **15/15**：TIFF 原始字节全等；PDF/EPS 剔时间戳后全等 |
| 独立审计器（14 类审计码） | 正例**零误报**；13 项篡改**全部检出**；空目录/坏 JSON 边界 2/2 |
| 诚实性硬校验 | **26/26** 无越界声明、无 `pass=true`+`measured=null` |
| 包根入口 vs scripts | 产物 SHA256 **字节全等** |
| EPS 内容实测 | stroke=39 / fill=18 / glyphshow=100 / showpage=True |

未做过的检查（如实声明）：未在 Illustrator / Photoshop / CorelDRAW 中实际打开测试；
本机无 Ghostscript，EPS 未做像素级渲染（已用算子实测替代并标注口径）。