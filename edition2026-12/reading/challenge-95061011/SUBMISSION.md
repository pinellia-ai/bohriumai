# SUBMISSION — Multi-doc Comparison Gate Attribution Audit（多论文比较与整合）

赛题：`challenge-95061011`（reading 赛道：Comparing and Synthesizing Multiple
Research Papers）

## 好任务

**面向的任务**：把「多篇论文比较与整合」做成**可复核的四问链**——比什么
（工单驱动的统一字段表先于抽取）、怎么比（每格逐字引文+真实取值+exact
段落定位回链）、哪些能比（六维条件可比性闸门：任务/指标/单位/材料/污染物/
预算）、怎么整合（量化综合仅准入 comparable 子集、综合值脚本复算；冲突逐对
归因到条件差异并引两边真实定位）。

**为什么值得做**：多文档比较的高频失败是「矩阵格凭印象填」（定位不命中、
引文改写、值不在段）、「不可比被静默剔除后硬合并」（不同数据集/染料凑 pooled
均值）、「综合值无复算依据」、「冲突只说结论不给归因」。本题把四问全部做成
**可执行判据**（M1–M8 / C1–C8 / A1–A8），三个独立审计器硬核验，Agent 只做
字段定义推导与冲突裁决。

**明确不处理**：不裁决论文科学结论本身的正确性；单位不自动换算（保守判不可
比）；单篇摘要不满足比较硬约束（≥2 篇）；不预制正式答案（公开示例保持合成）。

## 好作品

**分工**：程序做确定性核验（定位命中/引文逐字/值在段/六维重抽/准入复算/归因
定位回链），Agent 只做字段表定义与冲突语义裁决。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约（包定位 + output_contract Step 0）+ 三器判据表 + 兜底输出契约 + 自查清单 |
| `scripts/matrix_provenance_audit.py` | M1–M8：矩阵逐格回链（source/paragraph 真实命中、quote 逐字、值在段、未报告显式登记、≥2 篇硬约束） |
| `scripts/comparability_gate_audit.py` | C1–C8：六维可比性**脚本重抽复算**（自报≠重抽即阻断）、不可比全保留、量化综合准入闸门、不同数据集/染料合并拦截、综合值复算+gate_basis |
| `scripts/conflict_attribution_audit.py` | A1–A8：冲突四类归因（sample/method/condition/metric）、两边真实定位+差异点值在源、报告结论回链矩阵格 |

**v3 对账三件套（已下沉脚本，agent 无需手填）**：三审计器 summary 自动含
`artifacts`（同目录产物绝对路径映射，排除 summary 自身）+ `sources`（全部
输入与 artifacts 的 SHA256）+ `evidence`（cells/pairs matched、verdict 分布、
准入与归因计数等同源统计）；空输入分支同样落含三件套的最小产物（blocked，
不虚报）。组装 result.json 时合并进顶层即可。

## 好效果

**实际做过的验证**（纯标准库三审计器；合成演示 4 论文/28 格，明示非正式案例
答案，非官方基准分数）：

- **正例三器全 PASS**（6 个对账产物）：矩阵回链 `cells=28 matched=27
  unreported=1 docs=4/4 fields=7 blocking=0`；闸门 `pairs=6 matched=6
  comparable=1 retained=5/5 syntheses=2 blocking=0`（pooled_mean=90.3 从准入
  子集复算，dC 仅定性）；归因 `pairs=6 matched=6 findings=3 noncomparable=5
  unreported=1 blocking=0`（差异点值 92.5/88.1 在源）。
- **坏例全检出退 1**：矩阵侧 blocking=4（幻影段落/引文非逐字/工单论文未进矩
  阵）；闸门侧 blocking=12（不可比未保留×4、自报 comparable≠重抽、准入违规、
  合并不同染料、综合值 99.9≠93.9、gate_basis 缺）；归因侧 blocking=4（冲突无
  归因、幻影定位、结论无回链、不可比计数 0≠4）。
- **单篇硬约束**：仅 dA 格 → single_document_not_comparison 检出退 1。
- **空输入退 1 并落含三件套的最小产物**（blocked+EMPTY_INPUT+输入哈希，不虚
  报）；NaN JSON 退 2；缺失文件退 2。
- **跨哈希种子 PYTHONHASHSEED=1 vs 999 + 包根/scripts 双入口**：产物字节一致。
- **实测驱动修复 2 处**：演示段落补「单位 %」使六维条件值真实在段（修数据不
  放宽判据）；M 坏例隔离为 matrix_bad.json（原删格写回会掩盖闸门埋点）。

## v4 增补（2026-12-20）：make_demo 收编进包（SELFTEST_OUT 纪律）

演示生成器从包外收编为 `scripts/make_demo.py`（产物走 SELFTEST_OUT/临时
目录，包内零二进制），收编版复测：good 三器 rc=0（M 器 28 格 matched=27
unreported=1 blocking=0；C 器 pairs=6 comparable=1 retained=5/5
syntheses=2 blocking=0；A 器 findings=3 blocking=0）；bad 三器 rc=1 全检出
（漏文档×2 等阻断）。最小调用示例：make_demo → 三器依次 --out 同目录。
