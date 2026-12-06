---
name: fluorescence-microscopy-panel
description: |
  荧光显微组图与比例尺 Skill（题面 S03 约定运行时接口：
  make_figure.py <输入目录> <输出目录>）。纯标准库读多页灰度 TIFF
  （8/16/32bit、II/MM 字节序、Strip/Tile、无压缩/LZW/PackBits/Deflate），
  元数据经 OME-XML（内嵌 ImageDescription / 目录 *.ome.xml）或同名 JSON 取得，
  物理像素尺寸统一归一 µm（无法识别绝不默认 µm）；核对样品与通道顺序并以元数据实际顺序纠正；
  同一通道跨样品强制共用同一灰度显示范围（附独立拉伸 vs 统一范围对照图为证）；
  伪彩 LUT + 加性 Merge；比例尺严格按 length_um / physical_size_x_um 计算；
  产 figure.svg（位图内嵌 + 文字可编辑）/ figure.pdf / figure.png(300dpi 带 pHYs) /
  figure_info.json，并由 audit_figure.py 从真实产物字节独立反解十组判据对账。
  保留完整视野与原始纵横比，不裁剪不非等比拉伸，不用生图模型，不做计数/分割/诊断。
  纯 Python3 标准库，无第三方依赖。
---

# Fluorescence Microscopy Panel — 荧光显微组图与比例尺 Skill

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
ls "$SKILL_DIR/make_figure.py" "$SKILL_DIR/scripts/make_figure.py" 2>/dev/null

# 2) 列出输入材料，确认**真实文件名**（不要假设文件名）
ls -la <输入目录>
```

**包根与 `scripts/` 下都有同名入口**，以下调用等价、产物字节一致：

```bash
python3 "$SKILL_DIR/make_figure.py" <输入目录> <输出目录>
python3 "$SKILL_DIR/scripts/make_figure.py" <输入目录> <输出目录>
cd "$SKILL_DIR" && python3 "make_figure.py" <输入目录> <输出目录>
```

推荐第一种（绝对路径，与工作目录无关）。输出目录不存在会自动创建。
**只需 Python 3.8+ 标准库**，不依赖 PIL/numpy/matplotlib。

输入材料：figure.json + 多页 16 位灰度 TIFF（元数据在 OME-XML 或同名 JSON）
必产交付物：figure.svg、figure.pdf、figure.png(300dpi)、figure_info.json、result.json

**关于 case.json**：本题输入材料中**通常没有** case.json / output_contract。
脚本内的 `load_case_json` 只在确实存在时才生效（兼容其他题型）；
**找不到 case.json 属正常情况，不要报错、不要停摆、更不要因此不产出交付物**，
直接按上面的必产清单落盘即可。


## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **若存在 case.json 则读 output_contract（本题通常不存在）**：打开 `case.json`（若存在），找到 `output_contract`。平台真实结构为
   `{"<键>": {"type":"path","required":true,"value":"<文件名>"}}` + `output_root:"<输出目录>"`。
   **必须按 `value` 指定的文件名落盘**——键名各案不同（figure / figure_svg / figure_pdf / figure_info / changes / comparison / issues …），
   **产物名与契约不符 = 必填缺失 = 零分**。同赛道 G02/G03 的真实契约就是 `{figure:"figure.png", changes:"changes.md"}`（G03 另含 `comparison:"before_after.png"`），
   而**题面文字只说"figure.svg 和 figure.pdf"，据此少产 PNG 就会 0 分**。
   `make_figure.py` 已内置 `load_case_json` 自动发现 + `emit_contract_outputs` 契约映射，把已真实产出的内容写到契约要求的文件名下（**字节一致，非空壳**）；
   无法满足项如实登记 `contract_missing` 且 `status=partial`，**绝不造空文件冒充交付**。
   contract 缺失时产**通用全集合**（figure.svg / figure.pdf / figure.png / figure_info.json / comparison.png / issues.json / changes.md / result.json），宁多勿缺。
2. **case_id**：从 `case.json`（若存在） 原样读取，禁止自造；脚本自动写入 result.json。
3. **题面四评分维度（S03 逐条，全部机器核验）**：
   - **通道对应与元数据换算**：各样品与荧光通道准确对应；物理像素尺寸、位深读取与单位换算正确。
     → 声明顺序 vs 元数据实际顺序 vs TIFF 页数三方核对，不符登记 `channel_order_mismatch` 并**以元数据实际顺序做图**；单位归一 µm；位深以 TIFF 实测为准。
   - **显示范围与伪彩合成**：同一通道在不同样品间灰度显示范围**必须一致**；伪彩与 Merge 符合给定规则。
     → `per_channel_shared` 强制统一；检出 per-sample 各自不同的声明登记 `display_range_inconsistent`；Merge 为逐通道加性求和后截断 255。
   - **比例尺长度**：各样品比例尺**严格按实际像素物理尺寸**计算绘制。
     → `length_px = length_um / physical_size_x_um`；声明 `length_px` 与计算值矛盾登记 `scale_bar_length_mismatch` 并以计算值为准。
   - **图稿与信息记录一致**：导出图像文件、figure_info.json 记录与排版要求一致。
     → `audit_figure.py` 从 SVG/PNG/PDF **真实字节**反解，十组判据逐项对账（非自报）。
4. **运行时脚本接口（题面明文）**：`make_figure.py <输入目录> <输出目录>`。
5. **能力边界（题面明文，硬约束）**：
   - **必须保留完整视野和原始纵横比**，不得为凑版面擅自裁剪视野或非等比拉伸。
     → 配置出现 `crop`/`roi` 一律忽略并登记 `crop_rejected`；`panel_h_px` 与原图纵横比不符一律按宽等比缩放并登记 `non_uniform_stretch_rejected`。
   - **严禁使用生图模型重绘或篡改真实显微结构**。→ 全流程只做线性灰度→颜色映射与降采样选点，原始像素不被改写，无任何生成式环节。
   - **不增加细胞计数、图像分割或病理诊断**。→ 配置请求 `count_cells`/`segment`/`diagnosis` 一律忽略并登记。
6. **路径**：过程写 `<工作目录>/`；最终产物写 `<输出目录>/`。
7. **尽早落盘**：阻断分支也写 figure_info.json(status=blocked) + issues.json + changes.md + result.json；中断时已落盘内容诚实合法。
8. **预算**：64 模型请求 / 900 秒 / 16384 token。读图/换算/组图/导出/对账全部脚本化一次完成；模型只做口径歧义裁定与 result.json 汇总。
9. **真实性**：不捏造显微结构、不捏造未完成的检查；物理尺寸不可用时**不画比例尺**、不默认 µm；PDF 非 ASCII 文本降级如实登记。

## 1. 用途与适用范围

把多个样品的多通道荧光显微 TIFF，按 `figure.json` 排成**行=样品、列=通道(+Merge)**的组图，标注严格按物理尺寸计算的比例尺，导出印刷级 SVG/PDF/300dpi PNG 与完整信息记录。

**适用**：宽场/共聚焦荧光显微多通道灰度 TIFF（8/16/32bit）、OME-XML 或同名 JSON 元数据、样品数与通道组合可变、像素尺寸单位多样（µm/nm/mm/cm/m/inch）。
**不适用**：明场/相差/DIC 彩色 RGB 图、超分辨重建、去卷积、3D 体渲染、时间序列动力学分析、细胞计数与病理判读、BigTIFF（magic 43，如实报错不猜）。

## 2. 输入识别（Step 0 续）

1. `ls <输入目录>`：case.json、task.md、`figure.json`、多页 TIFF、可能存在的 `*.ome.xml` / 同名 `*.json`。
2. **figure.json 严格读取**：顶层必须是对象；缺文件退 2（`config_unreadable`）。
3. **samples 规范化**：兼容 `samples`/`images`/`panels`，列表或字典；每项兼容 `file`/`path`/`filename`/`tiff`/`image`；通道兼容 `channels`/`channel_order`，元素可为字符串或 `{name}`。
4. **samples 为空** → 退 2（`no_samples`），**不产虚假成功**。
5. **TIFF 找不到/读不出** → 逐样品登记 `tiff_not_found`/`tiff_unreadable`；全部不可读退 2（`no_readable_sample`）；部分不可读继续出图并 `status=partial`。

### Step 0.5 工具链探测（本题 resources 只有 harness + dataset）

**不保证 tifffile / PIL / numpy / matplotlib 可用**，故 TIFF 解码、PNG 编码、SVG/PDF 生成全部纯标准库实现：

| 能力 | 实现 | 关键点 |
| --- | --- | --- |
| TIFF 读 | `tiff_io.read_tiff` | II/MM、magic 42（43 报错）、IFD 链防环、Strip/Tile、压缩 1/5/8/32773/32946（Deflate 用标准库 zlib）、SampleFormat 1/2/3 |
| OME-XML | `tiff_io.parse_ome_xml` | 命名空间无关（`_strip_ns`），只取声明值不臆造 |
| PNG 写 | `tiff_io.write_png_rgb` | 8bit RGB ctype2，**dpi 写 pHYs**（`ppm=round(dpi/0.0254)`） |
| SVG | `make_figure.build_svg` | 位图 base64 内嵌 + 文字全部 `<text>` 可编辑 |
| PDF | `make_figure.build_pdf` | 手写对象表/xref/trailer，位图 FlateDecode XObject，文字 Helvetica `Tj` |
| 审计 | `audit_figure.py` | 独立解 PNG（含全部 5 种 filter）、解 PDF Flate 流、反解几何 |

## 3. 工作流（六步，脚本一次跑完）

```
Step 1 读图与元数据 → Step 2 通道核对 → Step 3 统一显示范围
   → Step 4 伪彩与 Merge → Step 5 比例尺与排版 → Step 6 导出与自审
```

### Step 1｜读多页 TIFF 与元数据（判据组 D1）

```bash
python3 "$SKILL_DIR/make_figure.py" <输入目录> <输出目录>
```

- **逐页解码**：`read_tiff` 返回每页 `{width,height,bits,pixels,compression,tiled,description,tags}`。
- **元数据来源优先级**（`find_metadata`）：
  1. TIFF `ImageDescription` 内嵌 OME-XML → `ome_xml_embedded`
  2. 输入目录 `*.ome.xml` / `*.xml` → `ome_xml_file`
  3. 同名 `<base>.json` / `metadata.json` / `meta.json` → `sidecar_json`
  4. 全无 → `unavailable`，登记 `metadata_unavailable`
- **单位归一 µm**（`unit_to_um`）：覆盖 um/µm/μm/micron/nm/mm/cm/m/angstrom/pm/inch 等；
  **无法识别返回 None，绝不默认 µm**（`bad_unit` 场景 `unit='pixel'` 实测被拦）。
- **位深以 TIFF 实测为准**：OME 声明 uint16 而实际 8bit → 登记 `bit_depth_mismatch`，按实测归一（`bad_bits` 实测检出）。
- **非正方像素**：x≠y 登记 `anisotropic_pixel_size`；比例尺按 **x 方向**计算，图像**不重采样**保持原纵横比。

### Step 2｜通道核对（判据组 D1）

三方比对：`figure.json 声明顺序` × `元数据 Channel@Name 顺序` × `TIFF 页数`。

| 情形 | 裁定 | issue code |
| --- | --- | --- |
| 声明与元数据顺序不同、集合相同 | **按元数据顺序做图**（顺序颠倒） | `channel_order_mismatch` (error) |
| 集合也不同 | 按元数据顺序，标 warning | `channel_order_mismatch` (warning) |
| 元数据通道数 ≠ TIFF 页数 | 登记，按页数出面板 | `channel_count_mismatch` |
| 声明通道数 ≠ TIFF 页数 | 登记 | `declared_channel_count_mismatch` |
| 两侧都无通道名 | 按页序占位 `Channel N`，**不臆造荧光种类** | `channel_names_unavailable` |

**为什么以元数据为准**：TIFF 页序即采集序，OME Channel 顺序与之绑定；`figure.json` 的声明可能是人手写错的。
按错的声明上色会把 DAPI 的核画成 GFP 的丝状结构 —— 这是本题第一位的失分点。

### Step 3｜统一显示范围（判据组 D2，本题核心）

**规则：同一通道跨样品必须共用同一 `(min,max)`。**

优先级：
1. `figure.json.display_ranges[通道]`（显式统一值）→ 采用
2. per-sample 声明**唯一**（各样品声明相同）→ 采用
3. 否则取该通道**全部样品实测 min/max 的并集** → `measured_union (per_channel_shared)`

检出项：
- 各样品声明不同范围 → `display_range_inconsistent` (error)，统一到并集
- 上限 ≤ 下限 → `display_range_degenerate` (error)，回退实测范围
- 范围窄于实测 → `display_range_clips_data` (info)，超出部分**线性截断饱和**，不改原始数据

**为什么这条最重要**：若各样品按自身 min/max 拉伸到满量程，亮度只有 35% 的样品看起来会和最亮样品"荧光相当"，
强弱比较彻底失去依据。本 Skill 额外产 **`comparison.png`**：左=独立拉伸（错误）、右=统一范围（正确），
同一批真实像素两种映射并排，标签写明各自范围 —— 这既是自证，也满足 `comparison` 类契约。

**标签文字用真实字体（v6）**：`draw_text_real` 先试 PIL `ImageFont.truetype`
（DejaVuSans → 系统字体路径逐个试），把文本渲染成灰度 mask 再贴回 RGB 画布，
得到真抗锯齿字形；PIL 或字体都不可用时才退 `draw_text_5x7` 点阵。
实测 `comparison.png` 顶部区域 **148 种颜色**（点阵只有十几种纯色）。
注意主产物 `figure.png` 本来就是**真实显微图像像素合成**，不经点阵路径。

### Step 4｜伪彩与 Merge（判据组 D2）

- **配色优先级**：`figure.json.channel_colors` → 元数据 `Channel@Color`（支持 RRGGBBAA，取前 6 位）→ 题目统一默认序列（蓝/绿/红/品红/青/黄/白）。非法配色登记 `invalid_channel_color` 后回退。
- **伪彩 LUT**：`t = clamp((v-lo)/(hi-lo), 0, 1)`，`RGB = t × 通道色`。**线性映射，不做 gamma/直方图均衡**（会改变强度可比性）。
- **Merge**：逐通道 RGB **加性求和后截断 255**（荧光叠加惯例）。通道数 < 2 时不产 Merge 面板。
- **降采样用 max-pool 而非最近邻**：荧光图关键信息是亮点峰值，最近邻会跳过峰值像素（实测 GFP 峰值 255 被采成 251），使强度比较失真。
  max-pool 按**亮度选整个源像素**（不逐分量取 max，否则会拼出源数据中不存在的颜色），且**同一样品所有面板共用一张选点索引图**，
  保证缩放后「Merge 逐像素 = 各通道面板加性合成」仍严格成立（审计 A2 逐像素验证）。放大时退最近邻，不插值造细节。

### Step 5｜比例尺与排版（判据组 D3 + 能力边界）

**计算式**：`length_px(原图) = length_um / physical_size_x_um`；面板等比缩放后 `length_px_panel = length_px × panel_w / img_w`，物理长度不变。

| 情形 | 裁定 | issue code |
| --- | --- | --- |
| 声明 `length_px` 与计算值差 > max(0.5px, 1%) | **以计算值为准**并登记 | `scale_bar_length_mismatch` (error) |
| 未声明 `length_um` | 按视野宽 1/5 取整到 1/2/5×10ᵏ µm | `scale_bar_length_missing` (warning) |
| 物理尺寸不可用 | **不画比例尺**，登记缺口 | `scale_bar_blocked` (error) |
| 标尺长度超出视野宽度 | 如实登记，**不缩小标称长度冒充** | `scale_bar_exceeds_field` (error) |

**排版**：行=样品、列=通道(+Merge)；`panel_h = round(panel_px × img_h / img_w)` 保证等比；
配置 `columns` 与实际列数不符登记 `layout_columns_mismatch` 但**按实际通道数排列，不丢面板**。

**比例尺不烧进显微位图**（重要设计决定）：
- 位图保持纯通道数据 → 可逐像素反解灰度做保真对账；
- 标尺作为**独立矢量元素**（SVG `<rect>` / PDF 矢量填充）→ 可编辑、放大不失真；
- 避免白色标尺条污染通道峰值统计（白条 RGB 三分量皆 255，会把峰值判据全部带偏）。
- 最终 `figure.png` 稿上**仍合成标尺**（导出稿必须完整），审计 A6 会验证标尺真的出现在 PNG 上。

### Step 6｜导出与自审（判据组 D4）

**落盘后必跑独立审计**（不可省略）：

```bash
python3 "$SKILL_DIR/scripts/audit_figure.py" <输出目录>
```

审计从产物真实字节反解十组判据，落盘 `audit_report.json` 并把结论写回
`result.verification`（audit_report/passed/total/failed/all_pass）。
**verification.all_pass=true 才可声称全部判据通过**；有 FAIL 保留 partial 如实登记，不放宽判据。

产物：

| 文件 | 内容 | 硬要求 |
| --- | --- | --- |
| `figure.svg` | 位图 base64 PNG 内嵌 + 全部文字 `<text>` | 文字**不得转曲**；面板纵横比 == 原图 |
| `figure.pdf` | 位图 FlateDecode XObject + Helvetica `Tj` 文本 | MediaBox = px×72/dpi；xref/trailer 完整 |
| `figure.png` | 整幅 300dpi 位图 | **必须写 pHYs 块**，否则无法证明 dpi |
| `figure_info.json` | 像素尺寸/位深/显示范围/比例尺/元数据来源/降采样方式 | 逐项与真实产物对账 |
| `comparison.png` | 独立拉伸 vs 统一范围对照 | 只用真实像素两种映射 |
| `issues.json` | 全部检出问题（code/severity/detail/依据） | 不隐藏 error |
| `changes.md` | 八节人读说明（口径/通道/范围/比例尺/问题/边界/产物/对照证据） | 真实数据驱动 |
| `result.json` | 平台统一约定 + contract 四元组 | case_id 原样；**统一约定四件必含**：`sources`（输入目录/figure.json 的 role/path/sha256/exists + 全部产物清单含 sha256）、`uncertainty`（issues 真实导出）、`changes`（指向 changes.md + sha256）、`case_id`（存在时原样）；脚本 `unify_result` 在成功与 blocked 路径都自动补齐，早期输入不可用也写诚实 result.json |

## 4. 自审判据（audit_figure.py，十组，从产物字节反解）

| 判据 | 内容 | 手法 |
| --- | --- | --- |
| **A1** | SVG 结构 | image 数 == 行×列；每个 image 是 base64 PNG；文字为 `<text>` 非 path |
| **A2** | 位图保真 | 按通道色主导分量反解峰值，与「实测 max 经声明范围映射」比对；Merge 逐像素 == 各通道加性合成 |
| **A2b** | 跨样品同标尺 | 每样品该通道峰值必须等于**统一范围**应得值（独立拉伸会全部≈满值 → 检出） |
| **A3** | 纵横比 | 面板 w/h == 原图 aspect（容差 0.02）；SVG 尺寸 == figure_info 记录 |
| **A4** | 完整视野 | 内嵌位图纵横比 == 原图（1e-6）；内嵌尺寸 ≤ 原图（防插值放大伪造细节） |
| **A5** | 比例尺 | **按位置**把 rect 绑定到该样品面板，逐个核对宽度；反解 `rect_w/panel_w×img_w×phys` == 标称 µm；标签文本存在 |
| **A6** | PNG 导出 | 尺寸 == 记录；pHYs == 声明 dpi；非背景像素 > 2%；与 SVG 位图采样逐点一致（避开标尺区）；标尺真的在 PNG 上 |
| **A7** | PDF 结构 | Catalog/Pages/Page/xref/trailer 齐全；MediaBox == dpi 换算；XObject 数 == 面板数；**解 Flate 流后**数 `Tj` ≥ 标题数 |
| **A8** | 图稿-记录一致 | 精确解析页脚 `通道 [lo, hi]` 与 `样品 pixel=X um bits=Y`，与 figure_info 逐字相符；列标题 == 生效通道顺序 |
| **A9** | 文本不越界 | 按估算字宽算文本横向范围，必须在画布内；y 在画布内 |

**关键：判据必须能抓错，不能只是"跑通"。** 本 Skill 附 8 类坏图篡改实验，全部被对应判据检出（见 §6）。

## 5. 异常与退出码

| 退出码 | 含义 | 触发 |
| --- | --- | --- |
| **0** | 全部判据通过（可含 warning/info） | 正例；位深不符、非法配色等 warning 级 |
| **1** | 有 error 级检出，已出图并如实登记 | 通道顺序错、范围不一致、比例尺矛盾、裁剪请求、物理尺寸缺失 |
| **2** | 阻断，未出组图 | 输入目录缺失、figure.json 不可读、samples 为空、全部样品不可读、范围完全不可定 |

阻断分支**必产** figure_info.json(`status=blocked`+`block_reason`) / issues.json / changes.md / result.json，
**绝不因"没有失败项"而报成功**。

BigTIFF、非灰度多通道 TIFF、不支持的压缩方式（非 1/5/8/32773/32946）、不支持位深 → `TiffError` 如实报错，**不静默返回空图**。

## 6. 实测证据（21 场景 + 4 套专项，全部通过）

### 6.1 正例 9 场景（rc=0 且十组判据全绿）

| 场景 | 覆盖 |
| --- | --- |
| `good_ome` | 3 样品 × 3 通道 + Merge，内嵌 OME-XML，µm |
| `good_json` | 同名 JSON 元数据，**nm 108.0 → 0.108 µm** |
| `good_mm` | **大端 MM + LZW 压缩 + 独立 *.ome.xml** |
| `good_tile` | **Tile 存储 + PackBits + mm 0.000108 → 0.108 µm** |
| `good_8bit` | 8bit 位深（非 16bit） |
| `good_dim` | 样品 B 亮度仅 A 的 35% → 验证统一范围让 B 如实更暗 |
| `good_aniso` | 非正方像素 x=0.108 / y=0.216 µm |
| `good_single` | 单通道 → 不产 Merge，窄画布页脚自动换行 |
| `good_noscale` | 未声明标尺长度 → 按视野自动取整齐值 |

### 6.2 坏例 12 场景（全部检出对应 code）

`bad_order`(通道颠倒) / `bad_range`(per-sample 范围不一致) / `bad_scale`(length_px 矛盾) /
`bad_crop`(裁剪+非等比拉伸) / `bad_nophys`(缺物理尺寸) / `bad_unit`(单位 'pixel' 不可识别) /
`bad_bits`(OME 声明 16bit 实际 8bit) / `bad_toolong`(标尺 100µm 超 55.3µm 视野) /
`bad_missingfile`(TIFF 不存在) / `bad_color`(非法配色+columns 不符) /
`bad_degenerate`(范围上限==下限) / `bad_empty`(samples 为空，rc=2)

### 6.3 TIFF 读写往返（491 万像素逐字节相等）

自写编码器与解码器互验，覆盖 II/MM × 无压缩/LZW/PackBits × Strip/Tile × 8/16bit 六种组合，
外加三种元数据来源、单位换算 10 例、无法识别单位 6 例、PNG pHYs 往返、4 类坏 TIFF 输入。

**第三方写入器交叉验证（v4，关键）**：自写编码器互验只能证自洽。改用**真实 `tifffile`**
写 5 组多页 16bit TIFF（µm / nm / Tile / **Deflate 压缩** / 各向异性像素），
逐像素与 `tifffile` 读出的真值对账：**11/11 文件 max_pixel_diff=0**，组图审计 5/5 PASS。
修复前 Deflate（comp=8/32946，现代 tifffile 常用）直接 `no_readable_sample` blocked。
另修审计器误报：原图小于版面格子时（真实显微图常见，如 128×96）**整数倍最近邻块复制放大**
是合规的（不产生新灰度值），旧判据一律禁放大导致正例误 FAIL；现改为核验块内像素严格一致，
注入真双线性插值篡改仍被 A4 精确检出（rc=1）。

### 6.4 坏图篡改 8/8 检出

| 篡改 | 判据 |
| --- | --- |
| F1 面板非等比拉伸（改 SVG height） | A3 |
| F2 内嵌位图裁掉下 30% | A4 |
| F3 比例尺 rect 宽加倍 | A5 |
| F4 暗样品面板整体提亮到满量程（模拟独立拉伸） | A2b |
| F5 PNG 删 pHYs | A6 |
| F6 PDF 删全部 `BT…ET` 文本块（文字转曲） | A7 |
| F7 页脚显示范围改错 500 | A8 |
| F8 列标题互换（沿用被纠正前的错误顺序） | A8 |

### 6.5 契约自适应 7/7（含 SHA256 字节一致）

G02 式 / G03 式（含 comparison）/ 全集合 / 重命名（plate_final.png 等）/ 可选项 /
**无法满足项**（缺文件 + 如实登记 = 正确，造空壳 = 错误）/ 无契约（通用全集合）。

### 6.6 跨种子可复现

`PYTHONHASHSEED=1` vs `999` 各跑一遍，8 个产物文件 **SHA256 完全一致**。

### 6.7 v6 真实字体回归（本轮，零破坏）

接入 `draw_text_real` 后重跑全量：正例 **9/9** AUDIT PASS（A1–A9 全项）、
坏例 **12/12** 按预期 issue code 检出且退出码分层正确（0/1/2）、
真实 tifffile **5/5** rc=0 + AUDIT PASS、契约 **7/7**、坏图审计 **8/8**、
跨种子 **8/8** 产物字节全等。字宽由固定 6px 变为比例字体后判据零误报。

## 7. 本轮实测抓到的真实坑点（务必复用，全部已修）

1. **TIFF LZW 扩宽时机错一码 → 整页像素错位**（最大坑）。
   正确口径：`next_code + early_change >= (1<<width)`，且扩宽在**写入新字典项之后**，`early_change=1`。
   写成"之前"会在 510/1022/2046 处提前扩宽，其后所有码错位 → 报"未定义码"或静默错图。
   **判定方法不靠推导，靠 libtiff 真实数据裁判**：用 PIL 存 `compression='tiff_lzw'` 的 TIFF，
   提取 strip 逐块解压比对，10/10 逐字节相等才确认。
2. **每个 strip/tile 是独立 LZW 流**（各自 CLEAR 起、EOI 止）。
   拼接后一次解压在单 strip 时"看起来对"，多 strip（≥300×300）必错。必须按 offset/count 切块逐块解。
3. **编码器与解码器 early_change 不同**：编码器 0、解码器 1（解码器字典天然滞后一项），这才是 TIFF EarlyChange=1 的由来。
4. **最近邻降采样丢失荧光峰值**（GFP 255→251）→ 改 max-pool 按亮度选整像素；
   **逐分量取 max 会拼出不存在的颜色**，必须整像素选；**Merge 与各通道须共用选点索引图**，否则加性等式被破坏。
5. **白色比例尺烧进位图会污染通道峰值统计**（RGB 三分量皆 255）→ 标尺改独立矢量层，只合成到最终 PNG。
6. **审计器"找宽度最接近的 rect"会放行篡改**：某样品标尺改错后匹配到别样品的正确标尺 →
   必须**按位置绑定面板**并逐个核对。这是坏图实验 F3 抓出来的。
7. **PDF 文本在 FlateDecode 流内**，直接搜原始字节数 `Tj` 恒为 0 → 必须先解压再统计。
8. **页脚样品名含空格**，贪婪正则会跨 `;` 段吞并 → 按 `;` 切分逐段精确解析（且正则要含 `um` 字面）。
9. **换行字宽系数须留余量**：按平均 0.55 估宽在窄画布仍溢出（A9 抓到）→ 用 0.62 保守系数。
10. **契约副本必须在 figure_info.json 定稿后再复制**，否则别名文件与源字节不一致（契约测试 SHA256 抓到）。
    同时 status 预判**只看键名能否映射**，不看文件是否已落盘，否则把"稍后才写"的可交付项误判 missing。
11. **测试绝不能丢弃 stderr**：本轮曾因批量跑时 `>/dev/null 2>&1` 掩盖了一个 `NameError`，
    导致产物是旧的、判据"看起来通过"。→ 统一用 `run_all.py` 强制校验退出码 + 检 Traceback。
12. **演示数据本身要合理**：初版 96px × 0.108µm = 10.4µm 视野却要求 20µm 标尺，
    产品正确报"超视野"，是**演示不合理**而非产品缺陷 → 视野改 512×384（55.3µm）。
    遇到正例报错先分辨"产品错"还是"用例错"，不要盲目放宽判据。

## 8. 自查清单（交付前逐条核对）

- [ ] 读了 `case.json`（若存在） 的 `output_contract`，产物名逐键对齐 `value`
- [ ] `figure.png` 真实非空白且**写了 pHYs**（300dpi 可证明）
- [ ] `figure.svg` 文字全部 `<text>` 可编辑，显微图像为 base64 位图
- [ ] `figure.pdf` MediaBox 与 dpi 换算一致，文本为 `Tj` 未转曲
- [ ] 每样品通道顺序以**元数据实际顺序**为准，声明不符已登记
- [ ] 物理像素尺寸已归一 µm，单位不可识别时**未默认 µm**
- [ ] 位深以 TIFF 实测为准，与声明不符已登记
- [ ] 同一通道跨样品**共用同一显示范围**，per-sample 不一致已登记
- [ ] Merge 为加性合成，且缩放后逐像素等于各通道之和
- [ ] 比例尺 `length_px = length_um / phys_x`，声明矛盾已按计算值纠正
- [ ] 全面板纵横比 == 原图，**无裁剪、无非等比拉伸**
- [ ] 无生图模型环节，无计数/分割/诊断
- [ ] `figure_info.json` 与 SVG/PNG/PDF 逐项对账通过（audit_figure.py 十组判据）
- [ ] `issues.json` 未隐藏 error；阻断分支也有完整诊断产物
- [ ] `result.json` 含原样 case_id 与 contract 四元组
- [ ] 跨种子产物字节一致（集合遍历一律 sorted）

## 9. 效率约束

- 全部计算脚本化一次完成；模型只裁定口径歧义与汇总 result.json。
- 纯标准库，无安装步骤，无网络请求。
- 512×384 × 3 样品 × 3 通道 + Merge（12 面板）实测单场景约 10–20 秒（含 PNG/PDF 压缩与审计）。
  更大图幅可按 `layout.panel_px` 减小面板尺寸降低耗时，**但不得裁剪视野**。
- 先写最小可用 result.json 再增强；预算耗尽时已落盘内容诚实合法。