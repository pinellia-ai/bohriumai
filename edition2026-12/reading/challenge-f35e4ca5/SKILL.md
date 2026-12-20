---
name: figure-table-reading-recompute-gap-audit
description: |
  科研图表解析 Skill（组织方修订 v2 口径：必做对象=每例 1 张原图片+全部原表；
  未给像素的其他图注明确列缺口，不能构造）。读得准：轴类型/刻度/单位量级核验，
  对数轴按 log 映射；提得全：reading_path 像素映射逐条复算、系列-CSV 双向覆盖、
  非数据元素拦截；讲得清：direct/inference/undetermined 三级结论证据强制；
  交得出：原表行列与单元格值从真实源文件独立重抽对账，带单位精度与读取路径。
---

# Figure & Table Reading Audit — 科研图表解析 Skill

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），**当前工作目录通常不是包目录**，因此直接写 scripts/xxx.py 这样的相对路径会失败。先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下都有同名入口，二者等价）：

```bash
python3 "$SKILL_DIR/scripts/<脚本名>.py" <参数...>
python3 "$SKILL_DIR/<脚本名>.py" <参数...>      # 等价
```

本文档后续示例中的 `$SKILL_DIR` 均指上面确定的包根。

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §5 结构输出并在 uncertainty_notes 登记。2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。3. **组织方修订段（本题权威口径）**——题面末尾「组织方输入修订v2」：**按实际材料更正三例领域/图型标签**（材料是什么就是什么，不依据可能错误的标签臆测图型；更正须登记 caption.json `label_corrected`）；**必做对象 = 每例给出的 1 张原图片 + 全部原表**（图片必须真实可读，原表逐张提取且行列/单元格值与真实源文件对账，漏任何一张原表即阻断）；**未给像素的其他图注明确列缺口，不能构造，也不是要求补齐的隐藏任务**（图注引用但无像素的图逐条进 gaps，reason=pixels_not_provided + note，禁止构造数据、禁止把缺口图混入数据系列）；公开评分维度不变。4. **事实依据**：实际输入文件与原论文是事实依据；读真实文件而不是从标签假设内容；不依据错误的领域标签补造数据；不编造像素读数、表格单元格、缺口图数据。5. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`（+ data.csv + 对账产物）。6. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。7. **预算**：64 模型请求 / 900 秒 / 16384 token。图像探测/映射复算/表格重抽/对账一律脚本执行；模型请求只用于像素判读（看图读数）、趋势解释与不规则图裁决。8. **交付物自检**：SKILL.md 与 README.md 一致，不一致以本节契约为准。

## 1. 用途与适用范围

从真实论文图片与原表中「读得准、提得全、讲得清、交得出」。适用：曲线图数据提取、光谱峰识别、统计图表（柱/箱线/误差线）、显微图像比例尺换算、多子图综合理解。

**不适用**：无图像输入的纯文本任务；与图表无关的请求（说明并拒答）；仅凭图像确定物质组成（题面明确不要求）。

**能力边界（诚实声明）**：本 Skill 的脚本核验「读数可复算、表值在源、缺口不构造」等**文件与算术事实**；像素→数据的初始判读由模型看图完成，脚本负责把判读结果变成可复算可复核的结构。脚本不替代科学解释的正确性裁决。

## 2. Step 0.5 工具链探测（必做，先于一切解析）

```bash
python3 "$SKILL_DIR/scripts/image_meta.py" --probe-only --out /app/work/
# 若运行时提供 environment/resources.yaml：
python3 "$SKILL_DIR/scripts/image_meta.py" --probe-only --resources-yaml environment/resources.yaml --out /app/work/
```

产出 `tool_probe.json`：逐工具登记可用性。本题环境声明的预装工具（resources）：`scientific-python / pdf-text-tool / pdf-render-tool / ocr-tool / latex-compiler / office-renderer / browser-automation / font-discovery`。

**工具链纪律（出分复盘硬经验）**：**声明预装的工具优先用**（探测命令候选：ocr-tool→tesseract/ocrmypdf/paddleocr，pdf-text-tool→pdftotext/mutool，pdf-render-tool→pdftoppm/mutool/gs，office-renderer→libreoffice/soffice）；**未声明的库（pypdf/PIL 等）只作可选增强，不作主路径依赖**，探测不到不装不猜、如实登记 available=false；图片尺寸探测定死用本包 `image_meta.py`（纯标准库 PNG/JPEG/GIF/BMP/TIFF），不赌第三方库；扫描件/无文字层图注需要 OCR 时用探测到的声明 ocr-tool 真实执行并逐页标置信度，OCR 不可用 → gaps 登记，不编造文字。

## 3. 输入识别（Step 0 之后）

1. `ls /input/`；读 case.json / task.md：case_id、图号与图注文本、领域/图型标签、原表清单。
2. 确认必做对象：**1 张原图片 + 全部原表**（修订 v2）。图片缺失/损坏 → status=failed 写明原因，不编造数值。
3. 写 `caption.json`：`caption_text`（图注原文）、`domain_label`/`figure_type_label`（材料给的标签）、`material_domain`/`material_figure_type`（按实际材料判定的真实领域/图型）、`label_corrected`（标签被更正时 true）。
4. 写 `workorder.json`：`required_image`、`required_tables`（逐张 table_id+file）、`caption_figure_refs`（图注引用的全部图号）、`provided_figure_refs`（已给像素的图号）、`provided_images`（文件名）。

## 4. 工作流程（四步，每步真实执行并留痕）

### Step 1 图片探测与坐标轴识别（读得准）

```bash
python3 "$SKILL_DIR/scripts/image_meta.py" --image /input/fig1.png --out /app/work/
```

- 产出 `image_meta.json`：真实 format/width/height/bytes/sha256。**读数像素坐标不得超出真实图片尺寸**（R5 核验）。
- 模型看图逐轴记录：轴名、类型（linear/log/双轴）、刻度起点/间隔/刻度值序列、单位及量级前缀、**两端锚点（像素↔数据值）**。
- 对数轴显式 `type=log`，刻度值等比（R2 核验）；**不把对数轴当线性轴**。
- 单位核对：mV/V、ms/s、nm/µm 量级逐一确认；**单位词面必须真实出现在图注**（R3 逐字回链，防 mV 当 V）。双轴时每个系列明确挂哪根轴。

### Step 2 数据提取与读取路径（提得全 + 交得出）

- 模型按像素判读数据点，写 `reading.json`：axes（含 anchors/ticks）、series（x_axis/y_axis/points_extracted/source_region）、reading_path（逐点 item/series/point_index/pixel/result/how/region）。
- 写 `data.csv`：`series,x,y[,y_err]`，**系列内索引与 reading_path.point_index 同口径**。
- 误差线区分 ±SD/±SEM/CI（依图注）；显著性标记 */**/***/ns 逐个登记；比例尺换算系数写入输出；峰位/峰强带单位。
- **非数据元素（网格线/图例框/水印/坐标轴线）不得混入数据**（R7 拦截 region/source_region）。

```bash
python3 "$SKILL_DIR/scripts/figure_reading_audit.py" --reading /app/work/reading.json \
  --csv /app/work/data.csv --image-meta /app/work/image_meta.json \
  --caption /app/work/caption.json --out /app/output/
```

**R1–R8 判据**（产物 reading_reconciliation.csv + reading_summary.json）：
| 判据 | 内容 |
|---|---|
| R1 | 必做图片真实可读；自报宽高与真实尺寸一致 |
| R2 | 轴类型受控（linear/log）；线性刻度等间隔、对数刻度等比；start/step 与刻度值序列一致；锚点≥2 否则读数不可复算 |
| R3 | 单位词面逐字回链图注（量级前缀不得互换）；领域/图型标签按实际材料更正并登记 |
| R4 | 对数轴按 log10 值域插值复算（锚点值非正/重合 → 阻断） |
| R5 | **reading_path 逐条复算**：像素→数据值按锚点映射重算，与自报 result 比对（相对容差 1e-3）；像素不得越出真实图片；复算值与 CSV 对应行一致 |
| R6 | 系列-CSV 双向覆盖（声明无数据/数据未声明全检出）；points_extracted 与 CSV 真实行数一致 |
| R7 | 非数据元素 region 黑名单拦截 |
| R8 | 三级结论证据强制：direct 须 evidence；inference 须 evidence+inference_chain；undetermined 须 reason |

### Step 3 原表提取与缺口登记（提得全 + 修订 v2 硬口径）

- 逐张原表提取，写 `extracted.json`：tables（table_id/file/rows_extracted/cols_extracted/cells[{r,c,value}]，1-based）、image_series（系列↔图号）、gaps（figure_ref/reason/constructed/note）。
- **单元格值从真实源文件截取**，不得凭印象填；审计器会独立重抽比对。
- 图注引用但未给像素的图：逐条进 gaps（reason=pixels_not_provided，constructed=false，note 写明「未提供像素，无法解析，非本任务隐藏要求，不构造数据」）。

```bash
python3 "$SKILL_DIR/scripts/table_gap_audit.py" --workorder /app/work/workorder.json \
  --tables-dir /input/tables/ --extracted /app/work/extracted.json \
  --image-meta /app/work/image_meta.json --out /app/output/
```

**T1–T6 + G1–G4 判据**（产物 table_reconciliation.csv + table_gap_summary.json）：
| 判据 | 内容 |
|---|---|
| T1 | 必做对象全覆盖：1 图真实可读 + 全部原表逐张提取；漏表/增补非必做表全检出 |
| T2 | **行数/列数从真实源文件独立重抽**（CSV/TSV/Markdown 管道表），自报≠重抽即阻断；不支持格式如实 recovery 不虚构行数 |
| T3 | 单元格值按 (r,c) 定位与源格比对（数值容差 1e-6，文本精确）；越界坐标检出 |
| T4 | 提取行覆盖不得少于真实行数（漏行逐行登记） |
| G1 | 图注引用且未给像素的图必须逐条登记缺口（provided_figure_refs 声明图号↔像素映射） |
| G2 | **缺口图禁止构造**（constructed=true 即阻断；附 data_csv/points 即阻断） |
| G3 | 缺口 reason 受控（pixels_not_provided/not_in_scope/unreadable/missing_file）+ note 非空 |
| G4 | 缺口图不得混入数据系列（image_series 引用缺口图号即阻断） |

### Step 4 趋势结论与汇总（讲得清）

- 每条趋势结论标 `direct`（图中直接可读+证据区域）/ `inference`（推断链+证据）/ `undetermined`（原因）。
- 统计结论指向具体显著性标记与比较对；不跨子图错配编号（先建 子图编号↔图注↔正文 对应表）。
- 汇总 result.json（§5）：status 按两器结果诚实定级——**任一器 blocking_issues>0 不得声称解析完成**，status=partial 并列出阻断项。

**两器退出码分层**：0=全部通过；1=有阻断或空输入（status_hint=empty_input，不因无失败项虚报 PASS）；2=输入不可用（JSON 坏/NaN/文件缺失/图片损坏）。

## 5. 输出契约（output_contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "figure_data_extraction",
  "status": "success | partial | failed",
  "figure": {
    "file": "fig1.png", "width": 640, "height": 480,
    "axes": [{"axis":"x","name":"Time","type":"linear","unit":"s",
              "ticks":{"start":0,"step":10,"values":[0,10,20,30,40,50]},
              "anchors":[{"pixel":80,"value":0},{"pixel":300,"value":50}]}],
    "series": [{"name":"kinetics","x_axis":"x","y_axis":"y","points_extracted":6,
                "csv_ref":"data.csv","source_region":"data",
                "precision_note":"像素分辨率约0.23 s"}],
    "annotations": {"error_bars":"±SD per caption","significance":"* = p<0.05","scale_bar":null}
  },
  "tables": [{"table_id":"Table 1","file":"table1.csv","rows_extracted":5,"cols_extracted":4}],
  "trend_conclusions": [{"text":"...","grade":"direct","evidence":"图中哪个区域/标记"}],
  "reading_path": [{"item":"kinetics#0","series":"kinetics","point_index":0,
                    "pixel":{"x":100,"y":370},"result":{"x":4.545455,"y":10.0},
                    "how":"两端刻度锚点标定后线性映射","region":"data"}],
  "reading_audit": {"reading_paths_checked":10,"matched":10,"blocking_issues":0},
  "table_audit": {"required_tables":2,"cells_checked":32,"cells_matched":32,
                  "gaps_registered":2,"blocking_issues":0},
  "gaps": [{"figure_ref":"Fig. 2b","reason":"pixels_not_provided","constructed":false,
            "note":"未提供像素，无法解析，非本任务隐藏要求，不构造数据"}],
  "tool_probe": "tool_probe.json",
  "deliverables": ["data.csv","reading_reconciliation.csv","reading_summary.json",
                   "table_reconciliation.csv","table_gap_summary.json","image_meta.json"],
  "uncertainty_notes": ["读取精度受图像分辨率限制，数值保留合理有效数字"],
  "changes": []
}
```

硬性要求：case_id 原样；数值带单位与精度说明；三级标注不可缺；CSV 与 result.json 与 reading_path 三者数值一致（脚本对账）；**两器 blocking=0 才可 status=success**；缺口不构造；标签更正有登记。

## 6. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| 图片缺失/损坏/占位图 | status=failed 写明；不编造数值 | image_meta 1 |
| 对数轴刻度被裁剪无法标定 | 标 undetermined+reason，不强行线性读数 | R 器 1 |
| 单位词面不在图注 | 阻断，回图核对量级前缀 | R 器 1 |
| 原表为 xlsx 等二进制 / 图号↔像素映射未声明 | recovery 登记须人工或声明工具核验，不虚构行数、不臆断 | T 器 0+recovery |
| 扫描件图注需 OCR | 声明 ocr-tool 真实执行+置信度；不可用→gaps | — |
| 预算不足 | 必做图片+原表对账优先（partial），趋势解释降级 | — |
| 空输入 / JSON 坏 NaN / 文件缺失 | empty_input 不判 PASS / 输入不可用退 2 | 1 / 2 |

## 7. 自查清单

1. [ ] Step 0 读了 output_contract？case_id 原样？
2. [ ] Step 0.5 工具链探测跑了？声明工具优先、未声明库不赌？
3. [ ] 必做图片真实可读（image_meta 探测）？宽高与自报一致？
4. [ ] 全部原表逐张提取？行列数与单元格值经独立重抽对账？
5. [ ] 轴类型/刻度一致性核验？对数轴按 log 复算？单位逐字回链图注？
6. [ ] reading_path 逐条复算 matched？像素未越界？CSV 三者一致？
7. [ ] 非数据元素未混入？系列-CSV 双向覆盖？
8. [ ] 三级结论证据齐（direct 证据/inference 链/undetermined 原因）？
9. [ ] 未给像素的图注全列缺口？constructed=false？缺口未混入系列？
10. [ ] 领域/图型标签按实际材料更正并登记？
11. [ ] 两器 blocking=0 才 success？阻断项如实进 partial？
12. [ ] result.json 含 output_contract 全部字段？

## 8. 本地实测记录（合成演示，非正式案例答案）

演示生成器 `p5/data/demo_f35e4ca5/make_demo.py`：纯标准库手写真实 PNG（640×480，左线性轴动力学曲线 6 点+右对数轴光谱 4 点）+ 真实 CSV 原表（5 行 4 列）+ Markdown 管道表（4 行 3 列）；图注引用 Fig. 2b/Fig. 3 未给像素；读数映射由脚本真实计算并 assert 自检。

- **正例两器全 PASS**：读数审计 `reading_paths=10 matched=10 axes=4 series=2 csv_rows=10 conclusions=3 blocking=0`；原表缺口审计 `tables=2/2 cells=32 matched=32 gaps=2/2 image_ok=True blocking=0`。合计 **6 个对账产物**（含 image_meta.json/tool_probe.json）。
- **坏例全检出退 1**：R 器 8 项（对数轴当线性→刻度非等间隔、单位 ms≠图注 s、映射复算不符 99.9≠4.545、像素越界 900>640、direct 无证据等）；T/G 器 6 项（漏 Table 2、行数自报 9≠重抽 5、单元格 999.9 不在源、缺口构造+附数据+混入系列）。
- **边界**：空输入退 1（empty_input）；NaN 退 2；缺文件退 2；损坏图 image_meta 退 1。
- **可复现**：PYTHONHASHSEED=1 vs 999 六产物归一路径后字节一致（集合遍历全 sorted）。
- **对账三件套（本轮 v3）**：两审计器把自身产物的 **artifacts 绝对路径映射**、**sources 哈希表（排除 result.json 自身）**、**evidence 同源统计**（match_ratio/grade_distribution/cell_match_ratio/gap_reason_distribution）写进各自 summary JSON，Agent 组装 result.json 时直接合并——评审不看文件也能对账。
- 实测暴露并修复 2 处：CSV 索引须系列内索引（与 point_index 同口径）；provided 集合须按图号口径（provided_figure_refs 声明映射，不臆断文件名↔图号）。

## 9. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**图片探测、映射复算、表格重抽、对账一律脚本执行**（scripts/ 已捆绑，纯标准库），不逐点消耗模型请求；模型请求只用于看图判读像素、趋势解释、不规则图裁决与缺口处置说明。先落最小可用 result.json 再增强。

## 附：result.json 组装规范（评测对账抓手）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射。逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（两审计器 summary 的 match_ratio / grade_distribution / cell_match_ratio / gap_reason_distribution / blocking 计数），数字来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 blocking/未通过核对项存在时，status 不得为 success/ok；**两器 blocking=0 才可 success**。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染（两审计器已把自身产物的 artifacts/sources 写进 summary JSON，Agent 组装时直接合并）。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；无契约时按 §5 结构输出全部字段。

## 附：v4 make_demo 收编实测（2026-12-20，合成演示非正式案例答案）

演示生成器收编为 `scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，
包内零二进制），收编版复测：good 两器 rc=0（R 器 10/10 matched；T 器
2/2 表 32/32 cells）；bad 两器 rc=1 全检出（R 器 8 阻断、T 器 6 阻断）。
最小调用示例三步：make_demo → figure_reading_audit --reading …/good/reading.json …
→ table_gap_audit --extracted …/good/extracted.json …。
