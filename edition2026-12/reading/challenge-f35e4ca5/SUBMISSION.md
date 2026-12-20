# SUBMISSION — Figure & Table Reading Audit（科研图表解析）

赛题：`challenge-f35e4ca5`（Research Reading 02: Interpreting Scientific Figures）

## 好任务

**面向的任务**：从真实论文图片与原表中「读得准、提得全、讲得清、交得出」——
坐标轴类型/刻度/单位量级核验（不把 mV 当 V、不把对数轴当线性轴）、曲线数据点/
误差线/峰位/显著性标记完整还原（不把非数据元素当数据）、趋势结论三级分档
（direct/inference/undetermined）、带单位精度与读取路径的结构化交付。
组织方修订 v2 权威口径：**必做对象 = 每例 1 张原图片 + 全部原表**；
未给像素的其他图注明确列缺口，不能构造。

**为什么值得做**：图表解析 Agent 的高频失败是「读数像对的但不可复算」：
对数轴当线性轴、单位量级互换、reading_path 与 CSV 对不上、表格单元格凭印象填、
图注引用的缺失图被悄悄构造出来。人眼逐点复核极慢——本题把四问全部做成
**可执行判据**：R1–R8（读数）、T1–T4+G1–G4（表格与缺口）两个独立审计器
硬核验，Agent 只做像素判读与语义裁决。

**明确不处理**：仅凭图像确定物质组成（题面明确不要求）；无图像输入的纯文本
任务；构造未给像素的缺口图数据；OCR 不可用时编造扫描件文字。

## 好作品

**分工**：程序做尺寸探测/刻度一致性/映射复算/表格重抽/缺口登记的确定性核验，
Agent 只做看图判读像素、趋势解释与不规则图裁决。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约 + 修订 v2 口径 + 工具链探测 + 四步流程 + R/T/G 判据表 + 输出契约 |
| `scripts/image_meta.py` | 纯标准库图片探测（PNG/JPEG/GIF/BMP/TIFF 真实宽高/sha256）+ 工具链 probe |
| `scripts/figure_reading_audit.py` | R1–R8：轴刻度一致性（线性等间隔/对数等比）/ 单位逐字回链图注 / **reading_path 逐条复算** / 系列-CSV 双向覆盖 / 非数据元素拦截 / 三级结论证据强制 |
| `scripts/table_gap_audit.py` | T1–T4+G1–G4：必做对象全覆盖 / 行列数从真实源文件**独立重抽** / 单元格按 (r,c) 与源比对 / 缺口登记（禁止构造、禁止混入系列） |

**主要判断规则**

- **读得准**：对数轴显式 type=log 且刻度等比（线性等间隔核验拦截"对数轴当
  线性轴"）；单位词面逐字回链图注（mV/V、ms/s 量级前缀不得互换）；锚点 ≥2
  否则读数不可复算。
- **提得全**：reading_path 逐点像素→数据值按锚点映射**重算**，与自报 result
  比对（容差 1e-3）；像素不得越出真实图片尺寸；系列-CSV 双向覆盖（声明无
  数据/数据未声明全检出）；网格线/图例框/水印不混入数据 region。
- **讲得清**：direct 须 evidence、inference 须 evidence+inference_chain、
  undetermined 须 reason——三级证据缺一即阻断。
- **交得出**：单元格值从真实源文件截取，审计器**独立重抽**行列数与单元格
  比对（自报≠重抽即阻断）；图注引用但未给像素的图逐条进 gaps
  （constructed=true 或附数据即阻断，混入数据系列即阻断）。

## 好效果

**实际做过的验证**（纯标准库，两审计器 + image_meta；合成演示材料由
`make_demo.py` 生成——手写真实 PNG 640×480（左线性轴 6 点 + 右对数轴 4 点）
+ 真实 CSV/Markdown 原表 + 图注引用未给像素的 Fig. 2b/3；全部来自自造样例
实测，非官方基准分数）：

- **正例两器全 PASS**：读数审计 `reading_paths=10 matched=10 axes=4 series=2
  csv_rows=10 conclusions=3 blocking=0`；原表缺口审计 `tables=2/2 cells=32
  matched=32 gaps=2/2 image_ok=True blocking=0`。
- **坏例全检出（退 1）**：R 器 8 项——对数轴当线性（刻度 [1,10,100,1000]
  非等间隔）、单位 ms≠图注 s、映射复算不符（自报 99.9 vs 重算 4.545）、像素
  越界（900>640）、direct 结论无证据；T/G 器 6 项——漏 Table 2、行数自报
  9≠重抽 5、单元格 999.9 不在源、缺口图构造+附数据+混入系列。
- **对账三件套**：两审计器把自身产物的 **artifacts 绝对路径映射**、**sources
  哈希表（排除 result.json 自身）**、**evidence 同源统计**（match_ratio/
  grade_distribution/cell_match_ratio/gap_reason_distribution）写进各自
  summary JSON，Agent 组装 result.json 时直接合并，评审不看文件也能对账。
- **边界**：空输入退 1（empty_input，不虚报 PASS）；NaN 退 2；缺文件退 2；
  损坏图 image_meta 退 1。
- **可复现**：`PYTHONHASHSEED=1` vs `999` 产物归一路径后逐字节一致
  （集合遍历全 sorted）。
- **工具链纪律实测**：image_meta probe 在本机真实执行，声明工具与未声明库
  分层登记（available=false 不猜测不安装）。

**限制**：像素→数据的初始判读由模型看图完成，脚本核验的是「读数可复算、
表值在源、缺口不构造」等文件与算术事实，不替代科学解释正确性裁决；xlsx 等
二进制原表如实 recovery 不虚构行数；读取精度受图像分辨率限制，数值保留合理
有效数字并在 uncertainty_notes 声明。

## v4 增补（2026-12-20）：make_demo 收编进包（SELFTEST_OUT 纪律）

**变更**：演示生成器从包外 `p5/data/demo_f35e4ca5/` 收编为
`scripts/make_demo.py`（满足题面「最小调用示例」随包交付）；产物路径改为
`SELFTEST_OUT` 环境变量优先、临时目录兜底——演示 PNG/CSV 绝不落包内
（提交包只收文本文件），并修复收编后的包内 scripts 路径引用。

**复测（收编版）**：good 两器 rc=0——R 器 reading_paths=10 matched=10
blocking=0；T 器 tables=2/2 cells=32 matched=32 gaps=2/2 blocking=0。
bad 两器 rc=1——R 器 8 阻断（映射不符/单位错/像素越界/对数轴当线性/
direct 无证据等），T 器 6 阻断（漏表/行数自报≠重抽/单元格不在源/
缺口构造/附数据/混入系列）。包内 0 二进制复核通过。
