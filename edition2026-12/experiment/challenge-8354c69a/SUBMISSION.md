# SUBMISSION — Experiment Result Trend-Anomaly-Attribution Audit（实验结果解释与异常分析）

赛题：`challenge-8354c69a`（experiment 赛道：实验结果解释与异常分析）

## 好任务

**面向的任务**：把一轮实验跑完手上的读数、曲线、设备日志解释成**五段可检查结
论**——结果趋势、异常点、可能原因、复核步骤、后续实验建议——每段都能回指到
具体数据文件、字段、阈值与版本，他人可复算。这正对应题面第 1 节的四个核心问
题：数据说明什么趋势、哪个点确实异常、异常可能由什么导致且凭什么判断、下一
步复核什么补做什么。

**为什么值得做**：解释类任务的高频失败是「读起来通顺但不可复算」：趋势被写成
读数复述（无方向/幅度/对照三要素）、正常波动被当真异常、异常定位不到原始行、
原因只给一个机理猜测没有排除过程、复核步骤写成「检查数据质量」这类空话。本
题把五段解释全部做成**可执行判据**（T1–T6 / A1–A6 / E1–E8 / X1–X8），三
个独立审计器硬核验，Agent 只做判读与裁决。

**明确不处理**：不做湿实验操作；不编造测量值/原因/重复数；无基线时降级为描
述性判读并声明，不静默自造阈值；归因给候选清单+证据强度，不做最终因果裁决
（confirmed_cause 须排除过程，最终确认须专家复核）。

## 好作品

**分工**：程序做确定性核验（数值复算/定位回链/证据对账/空话拦截），Agent 只
做判读与裁决。三器流水线全部捆绑脚本真实执行，纯 Python3 标准库。

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 运行契约（包定位 Step 0 + output_contract Step 0）+ 三器流水线判据表 + 输出契约 + 自查清单 |
| `scripts/trend_anomaly_recompute_audit.py` | T/A 判据：趋势三要素与幅度复算、异常定位回链原始行、σ 偏离/全量扫描漏报核验、正常波动不当异常 |
| `scripts/attribution_evidence_audit.py` | E 判据：归因候选≥2、三态各有证据、排除式过程、证据回链真实行/日志、不编造测量/重复数、相关≠因果拦截 |
| `scripts/input_normalize.py` | **真实输入解析层（v5）**：CSV/文本表格/xlsx zip+xml 直读/MATLAB 文本/traces 自动探测 → readings/device_logs；多源同 key 值冲突自动登记 `source_ambiguities[kind=value_conflict]`；case.json 歧义合并去重——组织方修订声明「197 traces + workbook/MATLAB + 12-sheet workbook」等异构输入不再依赖 agent 手转 JSON |
| `scripts根目录转发壳 ×3` | 双入口等价（`python3 <包>/xxx.py` 与 `scripts/` 调用等价） |

**主要判断规则**

- **趋势**：方向/幅度/对照三要素齐；幅度按声明序列复算（多时间点混排时按
  data_loc 声明顺序取首末，不赌排序）；定位回链不到原始读数行即阻断。
- **异常**：报告值==原始值；σ 偏离与超限幅度脚本复算；全量扫描漏报=0（极端值
  在全群 σ 口径下自掩蔽，漏报判据用低方差群+中度偏离触发）；真异常须确认依据。
- **归因**：候选≥2；excluded/possible/needs_review 三态各有对应证据类型；排
  除须排除证据；confirmed_cause 须排除过程+机理；相关≠因果（时序共现不构成
  因果）；重复数与原始行数对账。
- **复核步骤**：无空话（VAGUE_PATTERNS 拦截「检查数据质量」）；具体对象+第二
  人可执行步骤+分辨力回链假设矩阵；开放假设全覆盖；后续实验针对证据缺口、调
  参有范围依据、existing_n 与原始行数对账；源歧义保留登记不静默假定。

**v3 对账三件套（已下沉脚本，agent 无需手填）**：三审计器 summary 自动含
`artifacts`（同目录产物绝对路径映射，排除 summary 自身）+ `sources`（输入
case/interpretation|attribution|steps 与 artifacts 的 SHA256）+ `evidence`
（读数/趋势/异常计数与方法、假设三态与强度分布、步骤 kind 分布、开放假设覆
盖、blocking/recovery 计数等同源统计）。组装 result.json 时合并进顶层即可。

## 好效果

**实际做过的验证**（纯标准库三审计器；合成演示材料由 `p5/data/demo_8354c69a/
make_demo.py` 生成——模拟 96 孔板 OD600 生长曲线 24 读数/6 样品/2 批次，非
真实湿实验测量，非官方基准分数）：

- **正例三器全 PASS**（合计 9 个对账产物）：趋势异常 `readings=24 trends=1
  anomalies=2 method=sigma missed_scan=0 blocking=0`；归因 `hypotheses=3
  excluded=1 evidence=6 blocking=0`；步骤 `steps=3 followups=2 open_h=2
  covered=2 ambiguities=2/2 blocking=0`。
- **input_normalize 解析层（v5 本轮实测）**：24 读数/6 样品/2 批次经
  case.json 直读与 normalize 链路双路径进入三器，三器 0 blocking（解析层
  未引入回归）；CSV/文本表格/xlsx zip+xml/MATLAB 文本自动探测按内容判定；
  多源同 key 值冲突登记 `source_ambiguities[value_conflict]`，不静默择一。
- **坏例全检出退 1**：趋势侧 blocking=6（幅度 99≠复算 0.0、幻影行 S99/B9、
  报告值 1.90≠原始 1.85、正常波动 0.299σ 判真异常、真异常无确认依据、全量扫
  描漏报 S06/B1/t24 3.175σ 未登记）；归因侧 blocking=9（编造测量 2.5≠1.85、
  幻影读数行/日志 LOG99、排除无证据、可能无支持、因果过度声称+机理缺失、重复
  数 5≠实际行数、归因对象无证据）；步骤侧 blocking=16（空话「检查数据质量」、
  无对象、幻影样品/日志、分辨力回链幻影 H99、步骤缺失、开放假设 H3/H4 无动
  作、后续无缺口、调参无范围依据、existing_n 9≠4、歧义静默假定+漏登记）。
- **空输入×3 退 1 并落最小产物**（status=blocked + EMPTY_INPUT + 输入哈希 +
  零值 evidence，不虚报成功）；NaN JSON 退 2；缺失文件退 2。
- **跨哈希种子 PYTHONHASHSEED=1 vs 999：9 产物 SHA256 一致**；根目录转发壳
  与 scripts/ 双入口字节一致。
- **v3 三件套断言**：artifacts 全绝对路径且真实存在、summary 自身不入映射、
  sources.artifacts 键数与 artifacts 一致；空输入分支同样落盘可复核凭证。
- **实测驱动修复 3 处**（详见 SKILL.md §8）：趋势幅度复算口径、σ peer 群口
  径对齐、坏例埋点隔离与自掩蔽规避。
