# SUBMISSION

## 好任务

**面向的任务**：科研图稿的「规范导出 + 交付前文件检查」。适用对象是需要把图交给期刊、
出版社或合作方的科研人员与绘图编辑；典型场景是图在作图软件里预览正常，
导出后却出现边缘文字被裁、字体没嵌入、分辨率或色彩模式不符要求。

**典型输入**：① 技术要求 JSON（目标文件名与格式、物理尺寸、dpi、色彩模式、压缩方式、
字体与嵌入要求、透明度、最小线宽、文件大小上限）；② 提供 `make_figure()`
返回 matplotlib `Figure` 的作图脚本。

**期望产出**：按 `file_name` 指定的 TIFF / PDF / EPS 图文件，
一份逐项 `required` / `measured` / `pass` 并以 `all_pass` 汇总的 `preflight.json`，
以及符合平台统一约定的 `result.json`。

**明确不处理**：不做新的科学数据分析、不重新设计科研内容、不改图稿的科学结论；
不声称已在 Illustrator / Photoshop / CorelDRAW 等外部软件中验证兼容性；
不通过改文件头 dpi 标签或插值放大来冒充高分辨率。

**为什么值得做**：格式返工是科研发表里高频且纯消耗性的成本——问题往往在投稿系统
或印厂那边才暴露，一轮返工就是几天。而这类问题几乎全部是**可机器判定**的：
尺寸、dpi、压缩标签、字体是否嵌入、文字是否越界，都能从真实文件字节里读出来。
把它做成可复用 Skill，等于把「导出后靠肉眼看」换成「导出后逐项实测」，
且报告本身可被第三方复核。

## 好作品

**入口与分工**：`SKILL.md` 是唯一入口，给出 Step 0 包根定位、工具链探测、
四步工作流、输出契约、异常降级表、必守边界、自查清单与 7 条实测坑点。
确定性逻辑全部下沉到脚本，文档只负责让 AI 知道调什么、判据是什么：

| 文件 | 职责 |
|---|---|
| `scripts/export_artwork.py`（1220 行） | 主流程：读要求 → 改图元 → 导出 → **重开文件实测** → 写报告 |
| `scripts/file_probe.py`（396 行） | 只读标签探针，按**真实文件头**分派（不信扩展名），不解码像素 |
| `scripts/audit_preflight.py`（260 行） | **独立审计器**，14 类审计码，用第三方工具重测对账 |
| `scripts/tiff_io.py`（622 行） | TIFF 标签读写底座 |
| 包根 `export_artwork.py` / `audit_preflight.py` | 转发壳（评测机可能从包根调用），产物字节全等 |

**主要步骤与判断规则**：

1. **读要求**：`pick()` 递归展开嵌套分组（`output`/`size`/`raster`），20 组键别名归一。
   容器键不混进叶子别名——否则 `{"output":{"file_name":...}}` 会取到整块 dict。
2. **改图元**：按最小线宽真实提升过细线条；`fit_figure_to_canvas` 收缩绘图区免裁切。
   这是本 Skill 最核心的判断：**`bbox_inches='tight'` 会改变成品物理尺寸（第 1 维度失分），
   `bbox_inches=None` 又会真裁掉越界文字（第 2 维度失分）**。
   正解是收缩 axes 位置给标注腾地方，两个维度同时满足。
3. **导出**：TIFF 经内存 PNG 无损中转再由 PIL 写 dpi / 压缩 / 色彩模式标签；
   PDF/EPS 按 `font_embed` 设 `fonttype` 42 或 3。
4. **重开实测**：`measured` 全部来自重新打开文件读出的字节，附 `measured_from` 标注来源。
   `all_pass` 只对本格式下真实可核验的项求与；不适用项 `pass=null` 单列，
   **绝不写成 `pass=true`**。

**如何复用到新案例**：换要求 JSON 与作图脚本即可，无需改代码。
若案例带 `case.json`，脚本自动读 `output_contract` 并把必需字段映射进 `result.json`。
想独立核验报告真实性，直接跑 `audit_preflight.py <输出目录>`。

## 好效果

以下全部是本机自备样例真跑的结果，未编造任何基准分数。

**样例规模**：26 个场景（15 正例 + 11 坏例），6 类作图脚本
（基础三角函数含 µV 特殊符号与图例网格、极细线 0.2pt、超长标题、
半透明填充、无 `make_figure`、抛异常、返回非 Figure）。

| 验证项 | 结果 |
|---|---|
| 26 场景批量跑 | **26 PASS / 0 FAIL**；正例全部 rc=0 且 `all_pass=true` |
| 坏例退出码分层 | blocked 8 例 rc=2、格式限制 3 例 rc=1，全部按预期 reason 检出 |
| **物理尺寸不变量** | **13/13** 用第三方工具（PIL pixels÷dpi、pdfium MediaBox、EPS BoundingBox）复核精确等于要求值，含 mm/cm 换算 |
| 版面收缩有效性 | 18/26 例检出真实溢出（最大 75px），全部收敛到 0，且成品尺寸不变 |
| **跨进程可复现** | `PYTHONHASHSEED=1 vs 999` **15/15**：TIFF 原始字节全等；PDF/EPS 差异恰好 1 处 `CreationDate`，剔除后字节全等 |
| **独立审计器** | 正例**零误报**；13 项篡改（谎报 all_pass / 改 bytes / 改 dpi / 改压缩 / 改像素 / `pass=true`+`measured=null` / 删文件 / 谎报格式 / 改 PDF 尺寸 / 改 EPS bbox / 冒充渲染 / 声称验证外部软件 / 声称改 dpi 标签）**全部检出**；空目录与坏 JSON 边界 2/2 |
| 诚实性硬校验 | **26/26** 无越界声明、无虚假通过 |
| 包根入口可达性 | 与 `scripts/` 产物 SHA256 **字节全等** |
| EPS 内容实测 | stroke=39 / fill=18 / glyphshow=100 / `showpage`=True |
| **零参数自动发现**（v3 新增） | **10 PASS / 0 FAIL**：平铺/嵌套/文件名无线索三种输入布局均能靠**文件内容**找到输入；TIFF/PDF/EPS 三格式均 rc=0；`result.json` 四个路径键全为**绝对路径**且导出文件真实存在；显式三参数仍可用；空输入 rc=2 且 `status=blocked`；缺作图脚本 rc=2 |

**v3 关键修复：产物落盘路径确定性**（这是本题此前 0 分的直接原因）

本题公开材料**不含 `case.json`**——实测 `playground task download` 只拿到 399B
`public-manifest.json`（`resources: []`），因此没有 `output_contract` 告知输出目录。
上一版 SKILL.md 只写占位符 `<输出目录>`，运行时 AI 无从得知该往哪写，
结果就是「脚本跑了但评测找不到产物」。平台判词原文：

> The grader did not find a complete, genuinely-derived solution

对照同赛道 G02（有 `case.json` 给出 `/app/output`）得 89 分，
且两者 `harbor_replay_executed` 都为 1（评测机都真实重跑了）、
`harbor_errors` 都为 0 —— 差别只在**产物能否被定位**，`outcome` 字段
分别是 `partial` 与 `failed`。

修复三条（全部有实测支撑，不是文档承诺）：
1. **零参数自动发现**：`export_artwork.py` 不带参数即可运行。
   作图脚本按**内容含 `def make_figure`** 判定，要求配置按**含 file_name/format
   等本题字段的可解析 JSON** 判定，**不靠文件名猜**；搜索 `/input`、`/app/input`、
   `/app`、当前目录（限深 3 层，跳过 `__pycache__`）。
2. **确定性默认输出目录**：`/app/output` → `/output` → `./output`，
   可用 `OUTPUT_DIR` 环境变量覆盖；有 `case.json` 时其 `output_root` 优先。
3. **`result.json` 给出绝对路径**：新增 `output_dir` / `exported_path` /
   `preflight_path` / `result_path`，blocked 分支同样给出，
   使评测方在成功与失败两种情形下都能定位报告。

**修过的真实缺陷**（都是先实测暴露、再改代码，没有放宽判据）：
① 越界刻度标签被真实裁切 → 加版面收缩；
② 只查 `/FontFile*` 把 Type3 内嵌误判为未嵌入 → 认 `/CharProcs`；
③ EPS 只读 DSC 注释得到空字体列表 → 从 `definefont`/`/FontType` 提取；
④ TIFF `ExtraSamples=[2]` 真 alpha 未映射 → 补透明度判定；
⑤ 嵌套配置 `output.file_name` 取到 dict → 修别名优先级；
⑥ 矢量格式 dpi 标 N/A 却计入 `all_pass` 分母致正例永假 → 修汇总口径；
⑦ 只查 `%%EOF` 把正常 EPS 误判不完整 → 改判 `showpage`。

**仍会失败或有限制的情况**（如实列出）：
- **未在 Illustrator / Photoshop / CorelDRAW 中实际打开测试**，不声称已验证其兼容性。
- 本机无 Ghostscript / mutool / magick，**EPS 未做像素级渲染**，
  改用真实 PostScript 算子实测并标 `rendered='operators_only'`，报告里给出可执行命令。
- 无 PIL 时 TIFF 无法写 dpi / 压缩标签 → 如实报 blocked，不伪造导出。
- 矢量格式的栅格 dpi 与逐图元色彩空间未做逐对象核验，标 `pass=null` 而非通过。
- EPS 本身不支持真透明；要求真透明时如实判不通过（格式限制，不是可修的缺陷）。
- 图稿本身的内容缺陷（如图元互相遮挡、科学结论有误）不在处理范围，本 Skill 不擅自改科学内容。
- 配置要求的物理尺寸若小于容纳全部标注所需的最小版面，收缩会触及上下限，
  此时 `no_edge_clipping` 如实判不通过，不隐瞒。