# citation-fact-numeric-finding-audit — 引用与事实核验（第5期改造版）

> 波尔产品周赛第 5 期（edition 2026-12）· review 赛道 · challenge-cbe96f01 · Skill 交付包使用与方法说明

## 1. 这是什么

围绕「引用与事实核验」的可调用 Skill：对**完整科学文本**真实执行三器核验——引用支持四级判定、
数值与统计一致性对账、typed findings 六类分型与四件套交付。平台安装后由官方 DeepSeek Harness
在 3 个固定案例运行（64 请求/900 秒/16384 token），与不加载 Skill 的基础 Agent 对照评分。

**组织方修订口径（Concrete source-bound audit，本题权威）**：Actual full scientific text replaces
the legacy short audit excerpt. Each task has its own concrete review facets, typed findings and
evidence/revision requirements; **no forced or planted defect verdicts**. Scientific source and
original 16 rubric unchanged; new cases require a matching comparison.

## 2. 基线诊断与本期差异（为什么重做而不是套用）

| 项 | 历史最高分包（66.67，attempt 101280） | 本期改造版 v1 |
|---|---|---|
| 脚本 | **零脚本**（SKILL.md 6534B + README 2255B，v4 补强段仍是文字要求） | 3 个本题专属审计器（纯标准库） |
| 引用对账 | "清单行数=标记总数"是文字验收 | S1 脚本重抽标记数对账（reported≠recount 检出） |
| 四级判定 | "逐字证据"无核验器 | S5 quote 逐字命中被引内容；S6 因果/全称过度推断检出 |
| 数值对账 | "脚本比对数字集合"无脚本 | N1-N5 指标锚+量纲分桶+样本量+显著性真实核验 |
| findings 分型 | 无六类分型/严重度受控 | F1 category/severity/kind/status 四枚举+匹配核验 |
| 证据定位 | "指到具体原文位置"是文字 | F2 逐字命中原文且落到定位段；claim 词面锚定 |
| 四件套 | "存在性校验"是文字 | F7 --deliverables-dir 真实文件存在性核验 |
| 评分表 | "逐条核过"无核验 | F8 三列∈[0,1]+checked_by 签注 |
| 不硬凑缺陷 | 无判据 | confirmed 须证据；needs_review 须 reason；空清单合法 |

本题落点是**引用支持语义一致性 + 数值锚对账 + typed findings 分级**，与已完成的
library/research 赛道题（80dd5ddc 知识库问答引用回链、f8fb8bda 证据三层）不同：
本题核验对象是**稿件论断 vs 被引内容**的支持关系与稿件内部数值自洽，不是知识库检索回链。

## 3. 快速调用

- 触发："请按本 Skill 对这篇论文做引用与事实核验，交付四件套"
- 输入：`/input/case.json`（case_id、paragraphs、tables、references、cited_texts、output_contract）
- 输出：`/app/output/result.json` + 四件套（findings.json/citations.csv/refs.csv/numeric_audit.csv/run_log.md/scoring_sheet.csv）

## 4. 捆绑脚本用法（全部已本地实测跑通）

| 脚本 | 字节 | 判据 | 用法 |
|---|---|---|---|
| scripts/citation_support_audit.py | 9368 | S1-S8 | `--case case.json --review review.json --out work/` |
| scripts/numeric_consistency_audit.py | 10778 | N1-N6 | 同上 |
| scripts/finding_severity_audit.py | 8828 | F1-F8 | 同上 + `--deliverables-dir output/` |

退出码分层：0=全部通过；1=有阻断/空输入/证据不足；2=输入不可用（坏 JSON/NaN/缺失文件）；3=能力不可用。
产物：support_audit.csv / support_summary.json / numeric_audit.csv / numeric_summary.json /
finding_audit.csv / finding_summary.json（共 6 个）。

## 5. 契约速览

- case_id 原样；status ∈ success|partial|failed；三器 blocking=0 才声称 success。
- citation_inventory：in_text_total/matched/orphans/unreferenced 与脚本重抽对账。
- verifications：四级判定+逐字 evidence_quote+comparison+suggestion；unverifiable 须 missing_reason。
- numeric_audit：loc_pair 双方+detail 数值双方+severity；同指标同量纲冲突须登记。
- findings：六类 category+四分 kind+严重度 severity+status（confirmed/needs_review/unverifiable）；
  confirmed 须证据逐字命中定位段；advisory 不得 critical/major；factual_error 不得降 suggestion。
- 四件套真实存在；评分表三列∈[0,1]+checked_by 签注。
- **no forced or planted defect verdicts**：无问题输出空清单，不植入假缺陷。

## 6. 创新判据（相对基础 Agent 的边界与价值）

1. **引用计数脚本重抽对账**（S1/S2）：标记总数/孤儿/未引用全部脚本重算，自报计数不符即检出。
2. **过度推断检出**（S6）：因果论断但引文无因果表述⇒causal_overclaim；全称论断超引文范围⇒
   scope_overclaim——主题相关≠完整支持。
3. **指标锚净化**（N1）：编号锚（Table 1/[3]）排除、功能词回溯跳过、单位/倍率后置锚（1 C→unit:c）、
   量纲分桶（% 只与 % 比）——防跨句错挂误报。
4. **显著性同向核验**（N5）：p<0.05 但表述不显著（或反之）⇒significance_contradiction。
5. **typed findings四枚举受控**（F1）：六类分型+四分类型+严重度+状态，越界即检出。
6. **严重度-类型匹配**（F5）：advisory+critical 错配、factual_error+suggestion 降级检出。
7. **证据逐字定位**（F2）：confirmed 须 quote 命中原文且落到定位段——换人复核可得同一结论。
8. **四件套存在性+评分签注**（F7/F8）：交付物不是文字承诺而是真实文件；评分逐条核过签注。

## 7. 实测记录（自造演示数据，非正式案例答案）

演示：钠离子电池层状氧化物正极论文 6 段+2 表格+4 参考文献+被引内容；
真实冲突：92% vs 88%（retention）、n=120 vs n=150、因果论断引文仅相关、全称超范围、
孤儿 [9]、未引用 [4]。生成器 `p5/data/demo_cbe96f01/make_demo.py`。

| 条件 | 结果 | 退出码 |
|---|---|---|
| 正例引用 | marks=5 refs=4 verifications=5 pass=5 blocking=0 | 0 |
| 正例数值 | metrics=9 conflicts=1 entries=2 blocking=0（冲突已登记） | 0 |
| 正例发现 | findings=6 pass=6 needs_review=1 blocking=0（四件套核验通过） | 0 |
| 坏例引用 | blocking=5：计数7≠5/因果判fully/证据非逐字/定位错段/unverifiable无reason | 1 |
| 坏例数值 | blocking=5：retention冲突漏登/loc_pair单端/detail单值/severity空/样本量不一致 | 1 |
| 坏例发现 | blocking=9：grammar越界/advisory+critical/证据不在原文/major无建议/待复核无reason/四件套缺失×2/评分未签注/1.5超范围 | 1 |
| 空输入×3 | EMPTY_INPUT | 1 |
| NaN JSON / 缺失文件 | INPUT_UNUSABLE | 2 |
| 跨种子 1 vs 999 | 6 产物 SHA256 完全一致 | — |

**实测驱动修复 3 处（数值锚提取）**：
①编号锚 Table 1/Fig. 2 被当测量指标→METRIC_STOP 排除；
②功能词 was/reached/after 错挂指标锚→回溯跳过功能词找真实名词+量纲分桶；
③倍率 1 C 的锚错挂前句 cycles 致 1 vs 150 误报→单位/倍率后置锚（unit:c）；引用编号 [3]/[9] 内数字整体跳过。
经验：**数值对账的指标锚须排除编号/功能词/单位倍率，且同量纲分桶比较，否则跨句错挂必然误报**。

## 8. 异常速查

| 情况 | 处置 |
|---|---|
| 原文/核验记录全空 | EMPTY_INPUT 退 1 |
| case.json 损坏/NaN/缺失 | INPUT_UNUSABLE 退 2，status=failed |
| 被引内容不在材料内 | unverifiable+missing_reason，不猜 |
| 无文本层 | OCR+置信度标注 |
| 无法确认的条目 | needs_review+review_reason |
| 无问题 | 空 findings，不硬凑（no planted verdicts） |
| 预算不足 | 引用清单与匹配优先落盘 partial |
| contract 与本文件冲突 | 以 case.json output_contract 为准 |

## 9. 复用与生态

- 三器与演示生成器可直接复用于其他论文审查任务：换 paragraphs/references/cited_texts 即可。
- 六类分型/四分类型/严重度/状态四枚举、四级支持判定、指标锚净化规则（编号/功能词/单位倍率/量纲分桶）
  均在脚本头部常量，可作审查标注指南复用。
- 演示 6 findings 覆盖六类分型各一+needs_review 边界，每条含证据定位/依据/建议，可作审查教学样例。
- 纯 Python3 标准库（json/csv/re/os），无第三方依赖，无版本漂移。

## 10. 边界声明

- 词面锚定与数字池对照，**不是深层语义 entailment 判定**；四级判定的语义比对由模型完成，
  脚本核验证据逐字性/定位/过度推断标记/计数对账。
- 有限快照口径：被引内容不在材料内⇒unverifiable，不声称实时检索外部文献。
- no forced or planted defect verdicts：不植入假缺陷，无问题如实输出空清单。
- 演示数据为自造文本，非正式案例答案；正式案例由平台提供。

## 11. 版本

- v1（第 5 期改造版，2026-12）：三器流水线 + 6 对账产物 + 跨种子确定性验证 + 3 处数值锚修复。
- 历史基线：第 4 期 citation-fact-verify-run（66.67，零脚本描述性框架+v4 文字补强段）。