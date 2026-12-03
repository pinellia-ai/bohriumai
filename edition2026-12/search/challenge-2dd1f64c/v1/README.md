# screening-relevance-dedup-ranking-audit — 文献筛选与智能排序（第5期改造版）

> 波尔产品周赛第 5 期（edition 2026-12）· search 赛道 · challenge-2dd1f64c · Skill 交付包使用与方法说明

## 1. 这是什么

围绕「文献筛选与智能排序」的可调用 Skill：对固定研究问题 + 9 篇真实署名文献快照做**全记录筛选**，
交付可复核的相关性判断、重复/版本归并、冲突夹具处理与可重算排序。平台安装后由官方 DeepSeek Harness
在 3 个固定案例运行（64 请求/900 秒/16384 token），与不加载 Skill 的基础 Agent 对照评分。

**组织方修订口径（本题权威）**：fixed research questions, nine real attributed papers, actual query
inputs and all-record screening. Finite snapshot only; no live database, global recall or fabricated
human review is claimed. **Synthetic duplicate exports/conflicting opinions in search09 are explicitly
labelled input fixtures, not expected answers.**

## 2. 基线诊断与本期差异（为什么重做而不是套用）

| 项 | 历史最高分包（66.33，attempt 92432） | 本期改造版 v1 |
|---|---|---|
| 脚本 | **零脚本**（仅 SKILL.md 5307B + README 2478B） | 3 个本题专属审计器（纯标准库） |
| 筛选核验 | "count 对账"是文字要求，无真实核验 | C3 漏筛/幻影/重复行逐条检出 |
| 依据核验 | "basis 引摘要原文"无判据 | C4 标题依据/摘要词面交集≥80% 真实核验 |
| 归并核验 | 按 DOI 归并是描述 | D2 同一性依据（DOI/标题指纹）+ D5 漏归并检出 |
| 冲突处理 | "不擅自择一"是文字 | D7 picked≠null 即阻断 + 夹具标注核验 |
| 排序重算 | "得分可重算"无复算器 | R3 逐项 Σweight×breakdown 复算（1e-6） |
| 关键文献前置 | 无判据 | R7 全判据≥0.8 者须进前 k，沉底检出 |
| 平局处理 | 未声明 | tie_break=record_id_asc + R6 字典序核验 |
| 换批候选稳定性 | 无产物 | R8 等权重重排演示 CSV |

本题落点是**筛选判据一致性 + 排序可重算 + 夹具边界**，与已完成的 research 赛道题
（073af7d3 语料年份/主题演化、f8fb8bda 拆解 DAG/工具留痕）完全不同，未套用其脚本。

## 3. 快速调用

- 触发："请按本 Skill 对候选文献全量筛选并给出可解释排序"
- 输入：`/input/case.json`（case_id、research_question、records 全量、conflict_fixtures、output_contract）
- 输出：`/app/output/result.json`（字段以 case.json output_contract 为最高优先）+ `/app/work/` 对账产物

## 4. 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 字节 | 判据 | 用法 |
|---|---|---|---|
| scripts/criteria_screening_audit.py | 8991 | C1-C8 | `--case case.json --screening screening.json --out work/` |
| scripts/dedup_conflict_audit.py | 9337 | D1-D7 | 同上 |
| scripts/ranking_recompute_audit.py | 9132 | R1-R8 | 同上 + `--top-k 5` |

退出码分层：0=全部通过；1=有阻断/空输入/证据不足；2=输入不可用（坏 JSON/NaN/缺失文件）；3=能力不可用。
产物：screening_audit.csv / screening_summary.json / screening_recovery.json / dedup_audit.csv /
dedup_summary.json / ranking_audit.csv / ranking_summary.json / rerank_equal_weight.csv（共 8 个）。

## 5. 契约速览

- case_id 原样；status ∈ success|partial|failed；三器 blocking=0 才声称 success。
- screening 覆盖全部 records（count 对账）；basis 引摘要原文短句；排除决定也须依据。
- 同 DOI 归并 + version_chain 标注；被归并记录标 merged_into 且不进 ranked_list。
- 夹具（fixture 标志记录）：fixture_note 显式标注；冲突 values 并列≥2、picked=null。
- score=Σweight×breakdown 可复算；tie_break=record_id_asc；one_line_reason≤200 字符。
- gaps/uncertainty_notes 诚实登记；不声称实时检索/全球召回/编造人工复核。

## 6. 创新判据（相对基础 Agent 的边界与价值）

1. **判据推导链核验**（C2）：判据规则与研究问题词面交集，无交集升级人工确认——防凭空判据。
2. **依据来源核验**（C4）：basis 必须引摘要原文，标题依据/词面交集<80% 检出——防"标题有词就算相关"。
3. **同一性归并**（D2）：DOI/标题指纹双通道，无同一性不得归并——防把不同研究硬合并。
4. **版本链保留**（D3）：preprint+published 归并须标 version_chain——防预印本与正式版算两篇或丢版本。
5. **夹具边界**（D4/D7）：合成重复/冲突显式 fixture_note，冲突不择一——夹具是输入不是预期答案。
6. **得分逐项复算**（R3）：Σweight×breakdown 容差 1e-6——排序分不是自报数字。
7. **关键文献前置**（R7）：全判据≥0.8 的 relevant 者须进前 k=min(5,n)——防关键文献沉底到 40 位后。
8. **换权重重排**（R8）：判据与得分分离，等权重重排演示 CSV——顺序换一批候选仍成立。

## 7. 实测记录（自造演示数据，非正式案例答案）

演示：SGLT2 抑制剂心血管结局研究问题 + 9 篇署名文献（r05/r06 同 DOI 版本链；r09 合成重复导出
fixture；r07 年份冲突 fixture）。生成器 `p5/data/demo_2dd1f64c/make_demo.py`（basis 引文由脚本从
abstract 真实截取并 assert 命中，得分由权重真实计算）。

| 条件 | 结果 | 退出码 |
|---|---|---|
| 正例筛选 | records=9 criteria=4 screening=9 pass=9 blocking=0 recovery=1 | 0 |
| 正例归并 | dedup=2 merged=2 conflicts=1 blocking=0 | 0 |
| 正例排序 | ranked=7 recomputed=7 key=3 top_k=5 blocking=0 | 0 |
| 坏例筛选 | blocking=5：漏筛r08/标题依据/c99幻影判据/综述错标/年份不登记 | 1 |
| 坏例归并 | blocking=6：无同一性硬归并/版本链未标/漏归并r09/冲突单值/择一/夹具未标 | 1 |
| 坏例排序 | blocking=10：r05+r09占位/0.99≠0.96/理由空/220字符/平局未声明/单调×3/r06沉底pos=8 | 1 |
| 空输入×3 | EMPTY_INPUT | 1 |
| NaN JSON / 缺失文件 | INPUT_UNUSABLE | 2 |
| 跨种子 1 vs 999 | 8 产物 SHA256 完全一致 | — |

**实测驱动修复 1 处**：R7 原判据 `pos>max(k,10)` 在 9 条候选集上永不触发（沉底第 8 位仍放行）；
改 `eff_k=min(k,n_ranked)`，pos>eff_k 即检出 key_paper_buried，正例 3 关键文献全进前 5 无误报。
经验：**阈值判据须随候选集规模自适应，固定大阈值在小集上等于没有判据**。

## 8. 异常速查

| 情况 | 处置 |
|---|---|
| 候选集/判据/筛选全空 | EMPTY_INPUT 退 1，不硬凑 |
| case.json 损坏/NaN/缺失 | INPUT_UNUSABLE 退 2，status=failed |
| 摘要缺失 | 允许标题依据但必须 uncertainty |
| 年份缺失/冲突 | 并列保留+uncertainty，不臆测 |
| 同标题不同 DOI | 归并或升级人工复核（D6b），不静默 |
| 大量同分 | tie_break=record_id_asc 确定性 |
| 预算不足 | 判据+已完成筛选 partial 先落盘 |
| contract 与本文件冲突 | 以 case.json output_contract 为准 |

## 9. 复用与生态

- 三器与演示生成器可直接复用于其他筛选排序任务：换 research_question/records/criteria 即可。
- 判据维度受控词表（subject/design/population/type/timerange/evidence）、verdict 三档、
  type/version 枚举、tie_break 约定均在脚本头部常量，可作标注指南复用。
- 演示 9 记录含 6 正例 + 3 夹具/边界（版本链/重复导出/年份冲突），每条标 expected 行为，
  可作筛选标注教学样例。
- 纯 Python3 标准库（json/csv/re/os），无第三方依赖，无版本漂移。

## 10. 边界声明

- 词面匹配与加权复算，**不是语义向量相关性**；判据推导链须人工确认（C2 recovery）。
- 有限快照口径：不声称实时数据库检索、全球召回、最新性或编造的人工复核。
- 合成重复导出/冲突意见是输入夹具，处理结果不是预期答案金标准。
- 演示数据为自造署名文本，非正式案例答案；正式案例由平台提供。

## 11. 版本

- v1（第 5 期改造版，2026-12）：三器流水线 + 8 对账产物 + 跨种子确定性验证。
- 历史基线：第 4 期 screening-smart-ranking（66.33，零脚本描述性框架）。