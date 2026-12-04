# figure-table-reading-recompute-gap-audit

科研图表解析 Skill（波尔产品周赛第 5 期 edition 2026-12 · reading 赛道 · challenge-f35e4ca5「阅读02｜科研图表解析」改造版 v1）。

## 用途

从真实论文图片与原表中「读得准、提得全、讲得清、交得出」：坐标轴/刻度/单位量级核验、reading_path 像素映射逐条复算、原表行列与单元格值独立重抽对账、未给像素图注缺口登记不构造。

**触发语句示例**：
- 「解析这张论文图，提取曲线数据点，输出带单位的 CSV」
- 「读 Figure 1 的坐标轴和数据，保留读取路径」
- 「把这篇论文的全部原表提取成结构化数据并核对」
- 「图注里提到的其他图没给像素，登记缺口不要编数据」

## 组织方修订 v2 条款 ↔ 判据对照

| 修订条款 | 落实判据 | 脚本 |
|---|---|---|
| 按实际材料更正领域/图型标签 | R3 label_corrected 登记，claimed≠material 未更正即阻断 | figure_reading_audit |
| 必做对象=1 张原图片 | R1 真实可读+宽高一致；image_meta 纯标准库探测 | image_meta + figure_reading_audit |
| 必做对象=全部原表 | T1 漏表/增补全检出；T2 行列独立重抽；T3 单元格值在源 | table_gap_audit |
| 未给像素图注列缺口 | G1 逐条登记+G3 reason 受控+note 非空 | table_gap_audit |
| 缺口不能构造 | G2 constructed=true 阻断+附数据阻断；G4 缺口混入系列阻断 | table_gap_audit |
| 公开评分维度不变 | 四问逐问可执行验收（见 SKILL §4） | 两器 |

## 基线差异（vs 历史最高分 69.33，attempt 92441）

| 项 | 基线 | 本版 |
|---|---|---|
| 脚本 | **零脚本**，四问全文字承诺 | 3 个本题专属脚本（8741/14788/11662 字节） |
| 读数核验 | reading_path 自报像素映射，无复算 | R5 逐条按锚点映射重算（linear/log），与自报+CSV 三方对账 |
| 轴核验 | 「对数轴显式标注」文字要求 | R2 刻度等间隔/等比重抽核验；R4 log 映射复算 |
| 单位核验 | 「量级逐一确认」文字要求 | R3 单位词面逐字回链图注（mV≠V 自动检出） |
| 原表核验 | tables 自报 rows_extracted | T2/T3 从真实源文件独立重抽行列与单元格值（自报对自报无效） |
| 缺口核验 | gaps 文字登记 | G1–G4 受控枚举+构造拦截+系列混入拦截 |
| 工具链 | 未提及 | Step 0.5 探测声明预装工具（ocr-tool 等），未声明库不赌 |
| 图片真实性 | 「用图像工具查看」 | image_meta 纯标准库 PNG/JPEG/GIF/BMP/TIFF 真实尺寸+sha256 |
| 结论分级 | 三级标注文字要求 | R8 证据强制（direct 证据/inference 链/undetermined 原因） |
| 可复现 | 无 | 跨哈希种子字节一致；退出码分层 0/1/2 |

## 输入清单与缺失处置

| 输入 | 必需 | 缺失处置 |
|---|---|---|
| /input/case.json（output_contract/case_id） | 是 | contract 缺失按 SKILL §5 兜底结构+登记 |
| 原图片（1 张/例） | 是 | image_meta 探测不可读→status=failed，不编造 |
| 全部原表（CSV/TSV/MD） | 是 | 漏表阻断；不支持格式 recovery 不虚构行数 |
| 图注文本 | 是 | 单位回链无基准→登记 uncertainty |
| environment/resources.yaml | 否 | 探测候选命令/模块，如实登记可用性 |

## 调用步骤

```bash
# Step 0.5 工具链探测
python3 scripts/image_meta.py --probe-only --out /app/work/
# Step 1 图片探测
python3 scripts/image_meta.py --image /input/fig1.png --out /app/work/
# Step 2 读数审计（reading.json/data.csv/caption.json 由模型看图判读后写）
python3 scripts/figure_reading_audit.py --reading /app/work/reading.json \
  --csv /app/work/data.csv --image-meta /app/work/image_meta.json \
  --caption /app/work/caption.json --out /app/output/
# Step 3 原表缺口审计
python3 scripts/table_gap_audit.py --workorder /app/work/workorder.json \
  --tables-dir /input/tables/ --extracted /app/work/extracted.json \
  --image-meta /app/work/image_meta.json --out /app/output/
```

## 捆绑脚本用法表（已本地实测跑通）

| 脚本 | 字节 | 用法 | 产物 | 退出码 |
|---|---|---|---|---|
| image_meta.py | 8741 | `--image fig.png [--probe-only] [--resources-yaml path] --out DIR` | image_meta.json、tool_probe.json | 0 可读 / 1 损坏 / 2 参数不可用 |
| figure_reading_audit.py | 14788 | `--reading R.json --csv data.csv --image-meta M.json --caption C.json --out DIR` | reading_reconciliation.csv、reading_summary.json | 0 PASS / 1 阻断或空输入 / 2 输入不可用 |
| table_gap_audit.py | 11662 | `--workorder W.json --tables-dir DIR --extracted E.json --image-meta M.json --out DIR` | table_reconciliation.csv、table_gap_summary.json | 0 PASS / 1 阻断或空输入 / 2 输入不可用 |

纯标准库：json/csv/re/os/math/struct/zlib/hashlib/shutil/subprocess/sys/argparse。无第三方依赖。

## 判定枚举表

- 轴类型：linear / log（双轴=多轴各自声明）
- 结论分级：direct / inference / undetermined
- 缺口 reason：pixels_not_provided / not_in_scope / unreadable / missing_file
- 非数据 region 黑名单：grid / gridline / legend / legend_box / watermark / frame / axis_line / background
- 读数 verdict：matched（复算一致）；阻断项见 reading_summary.json issues

## 正反例实测行为（合成演示，非正式案例答案）

| 场景 | 结果 |
|---|---|
| 正例（10 读取路径+2 原表 32 格+2 缺口） | 两器 blocking=0，6 产物 |
| R 坏例（对数当线性/单位 ms/映射错/像素越界/无证据） | 8 项全检出退 1 |
| T/G 坏例（漏表/行数错/格值改/缺口构造+混入系列） | 6 项全检出退 1 |
| 空输入 | 退 1（status_hint=empty_input，不虚报 PASS） |
| NaN/坏 JSON | 退 2 |
| 缺失文件 | 退 2 |
| 损坏图片 | image_meta 退 1 |
| PYTHONHASHSEED=1 vs 999 | 6 产物字节一致 |

实测暴露并修复 2 处缺陷：① CSV 索引须系列内索引（与 reading_path.point_index 同口径，原用全局行号致 spectrum 系列误报缺行）；② provided 集合须按图号口径（workorder 声明 provided_figure_refs 图号↔像素映射，原用文件名致 Fig. 1 误判缺口）。**判据有效修代码不放宽判据。**

## 输出契约速览

result.json 必含：case_id（原样）、status、figure（axes 含 anchors/ticks、series）、tables、trend_conclusions（三级+证据）、reading_path、reading_audit、table_audit、gaps（constructed=false）、tool_probe、deliverables、uncertainty_notes、changes。详见 SKILL §5。

## 异常速查

见 SKILL §6 异常表（9 行）。核心：图片损坏→failed 不编造；对数轴无法标定→undetermined；二进制表→recovery 不虚构；缺口→登记不构造；blocking>0→partial。

## 边界声明

- 脚本核验文件与算术事实（读数可复算/表值在源/缺口不构造），**不替代科学解释正确性裁决**。
- 像素→数据初始判读由模型看图完成；精度受图像分辨率限制，precision_note 如实登记。
- 仅凭图像不确定物质组成（题面明确不要求）。
- 未给像素的图注缺口**不是要求补齐的隐藏任务**（修订 v2 原文）。

## 复用与生态

- image_meta.py 可复用于任何需要真实图片尺寸/格式探测的题（纯标准库五格式）。
- figure_reading_audit 的锚点映射复算框架（linear/log）可迁移到曲线提取/光谱/显微比例尺题。
- table_gap_audit 的独立重抽对账框架可迁移到任何「自报提取 vs 真实源文件」核验场景。
- 工具链探测（Step 0.5）模式可复用于全部 Skill 创作题：声明预装工具优先，未声明库不赌。

## 版本

v1（2026-12-04）：基线零脚本→三器流水线；修订 v2 五项硬口径逐条落判据；四步实测法全走通。