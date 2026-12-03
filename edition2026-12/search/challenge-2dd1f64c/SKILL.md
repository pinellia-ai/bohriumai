---
name: screening-relevance-dedup-ranking-audit
description: |
  文献筛选与智能排序 Skill（第5期改造版）。围绕固定研究问题与 9 篇真实署名文献快照，
  全记录筛选一条不漏：判据从研究问题推导（非标题词面），依据引摘要原文；综述/原创、
  预印本/正式版分离，同 DOI 重复与版本链归并；合成重复导出/冲突意见按输入夹具标注
  不擅自择一；排序得分逐项可重算、平局按 record_id 字典序、关键文献前置核验。
  三器审计产出可复核 CSV/JSON 对账产物。有限快照口径，不声称实时检索或全球召回。
---

# Screening & Smart Ranking Audit — 文献筛选与智能排序（第5期改造版）

## 0. 运行时硬性契约（评分相关，优先级最高，逐条执行）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。
   它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；
   contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **组织方修订口径（本题权威，逐条遵守）**：
   - 固定研究问题 + **9 篇真实署名论文** + 实际查询输入 + **全记录筛选**（all-record screening）。
   - **有限快照**：不声称实时数据库、全球召回或编造的人工复核。
   - **search09 的合成重复导出/冲突意见是显式标注的输入夹具（input fixtures），不是预期答案**：
     按夹具处理并标注 fixture_note，冲突并列保留双方，不擅自择一、不当金标准。
   - 读实际文件，不从标签假设来源内容；不依据错误领域标签补造数据。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`（含 output_contract 全部字段 + case_id）。
5. **尽早落盘**：先写最小可用 result.json（status=partial）再增强；中断时已落盘内容诚实合法。
6. **可追溯**：每条筛选/排序决定保留来源定位（record_id + 摘要原文短句）；得分构成可重算。
7. **预算**：64 模型请求 / 900 秒 / 16384 token。判据先行、筛选批处理、排序与核验全部脚本化。

## 1. 用途与本题四问对策

解决"标题有词就排前面"的排序失效与"看起来合理的顺序"的不可解释筛选。
判断做对与否看三件事：**相关性判断与可复核标注标准一致；关键文献放到用户真正会看的位置；
每条保留/待定/排除决定能被他人复核**。

| 题面要求 | 本 Skill 对策 | 可复核产物 |
|---|---|---|
| 相关性判断与标注标准一致 | 判据表从研究问题推导（c1 对象/c2 设计/c3 证据/c4 类型），逐条 verdict + 摘要原文依据 | screening_audit.csv（C1-C8） |
| 关键文献前置 | 得分=判据加权逐项复算；全判据≥0.8 的 relevant 者须进前 k（默认5） | ranking_audit.csv + key_paper_buried 判据 |
| 每条决定可复核 | basis 引摘要原文（禁只引标题）；排除也须给依据；breakdown 逐项可见 | screening_summary.json |
| 重复/版本/冲突处理 | 同 DOI 归并 + 版本链标注；夹具显式 fixture_note；冲突并列不择一 | dedup_audit.csv（D1-D7） |
| 换一批候选排序仍成立 | 判据与得分分离存储；等权重重排演示；平局 record_id 字典序 | rerank_equal_weight.csv |

## 2. 输入识别（Step 0 续）

1. 读 `/input/case.json`：output_contract、case_id、research_question、records 全量清单、
   conflict_fixtures（若有）、query_inputs。
2. 语料盘点：记录数、字段（title/abstract/year/type/doi/version/fixture 标志）。
3. **从研究问题推导判据**：对象（人群/疾病）、设计（RCT/汇总分析）、证据要求（结局指标）、
   类型（原创/综述）、时间范围。每条判据写成"什么样的记录满足"，可第三方复核。

## 3. 工作流程（三器流水线，全部脚本真实执行）

### Step 1 判据建立 + 全量筛选
- 判据表 `{criterion_id, dimension∈subject/design/population/type/timerange/evidence, rule, weight∈(0,1]}`。
- 对**全部记录**逐条判定 `relevant | partially_relevant | not_relevant`；
  basis 引摘要原文短句（脚本从 abstract 真实截取，不手数）；type/version 与源记录一致；
  摘要/年份缺失登记 uncertainty，不臆测。
- 跑 `scripts/criteria_screening_audit.py --case case.json --screening screening.json --out work/`：
  C1 判据齐备维度受控；C2 判据与研究问题词面交集（无交集升级人工确认）；
  C3 全记录覆盖 count 对账（漏筛/幻影/重复行全检出）；C4 依据引摘要非标题；
  C5 类型/版本分离；C6 breakdown 判据真实存在；C7 摘要缺失须 uncertainty；C8 年份缺失须登记。

### Step 2 重复归并 + 冲突夹具处理
- 同 DOI 多条 ⇒ 归并（kept + merged + key=doi）；preprint/published 同标识符 ⇒ version_chain 标注；
  同标题不同 DOI（同研究多篇报道嫌疑）⇒ 归并或升级人工复核，不得静默。
- 输入 fixture 标志的记录：归并/冲突处理必须带 fixture_note；冲突 values 并列≥2 个互斥值、
  picked=null、note 说明夹具属性。
- 跑 `scripts/dedup_conflict_audit.py`：D1 两端真实；D2 归并须同一性依据（DOI/标题指纹）；
  D3 版本链标注；D4 夹具标注；D5 真实重复组漏归并检出；D6 归并记录 screening 标 merged_into；
  D6b 同研究多篇报道未处理检出；D7 冲突不择一/夹具标注/输入冲突全登记。

### Step 3 可解释排序 + 重算核验
- score = Σ weight[c] × breakdown[c]（逐项可见）；ranked_list 按 (-score, record_id) 排序；
  tie_break 显式声明 record_id_asc；被归并记录不得独立占位。
- 每条 one_line_reason ≤200 字符一句话可读；关键文献（relevant 且全判据≥0.8）须进前 k。
- 跑 `scripts/ranking_recompute_audit.py --top-k 5`：R1 rank 连续无重复；R2 归并记录占位检出；
  R3 得分逐项复算（容差1e-6）；R4 理由非空一句话；R5 排序分与筛选分一致；
  R6 单调不增+平局字典序；R7 关键文献前置（key_paper_buried/unranked）；
  R8 判据得分分离可重排（产出等权重重排演示 CSV）。

### Step 4 汇总输出
- 三器 summary 全 blocking=0 才声称 success；有阻断如实 partial 并登记 gaps。
- 空相关集如实输出（不硬凑）；预算不足先落盘判据+已完成筛选。

## 4. 输出契约（contract 缺失时的兜底结构）

```json
{
  "case_id": "<原样>",
  "task": "screening_ranking",
  "status": "success | partial | failed",
  "criteria": [{"criterion_id":"c1","dimension":"subject","rule":"...","weight":0.4}],
  "screening": [{"record_id":"r01","verdict":"relevant","type":"original_research","version":"published",
    "basis":"摘要句：<abstract 原文短句>","score":1.0,"score_breakdown":{"c1":1.0,"c2":1.0,"c3":1.0,"c4":1.0},
    "fixture_note":null,"uncertainty":"","merged_into":null}],
  "ranked_list": [{"rank":1,"record_id":"r01","score":1.0,"one_line_reason":"四判据全命中，直接心血管结局 RCT"}],
  "tie_break": "record_id_asc",
  "dedup_log": [{"kept":"r01","merged":["r09"],"key":"doi","fixture_note":"synthetic duplicate export (input fixture)"},
                {"kept":"r06","merged":["r05"],"key":"version_chain","version_chain":true}],
  "conflicts": [{"record_id":"r07","fields":["year"],"values":[1998,2000],"picked":null,
                 "note":"input fixture: conflicting opinions kept side by side"}],
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：screening 覆盖全部记录（count 对账）；basis 引摘要原文；得分构成可重算；
夹具标 fixture_note；被归并记录标 merged_into 且不进 ranked_list。

## 5. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| 候选集/判据/筛选全空 | EMPTY_INPUT 如实登记，不硬凑 | 1 |
| case.json 损坏/NaN/缺失文件 | INPUT_UNUSABLE，status=failed | 2 |
| 记录字段不足以判定 | 现有字段+uncertainty，不臆测 | — |
| 摘要缺失 | 允许依据标题但必须登记 uncertainty | — |
| 全部不相关 | 如实输出空相关集 | — |
| 同标题不同 DOI | 归并或升级人工复核，不静默 | — |
| 大量同分 | tie_break=record_id_asc 确定性处理 | — |
| 预算不足 | 判据+已完成筛选 partial 先落盘 | — |
| 判据与研究问题无词面交集 | recovery 升级人工确认推导链 | — |

## 6. 自查清单

1. [ ] output_contract 全字段覆盖、case_id 原样？
2. [ ] 判据从研究问题推导而非标题词面？维度受控、权重(0,1]？
3. [ ] 全记录覆盖 count 对账？漏筛/幻影/重复行为零？
4. [ ] basis 引摘要原文（非标题）？排除决定也有依据？
5. [ ] 综述/原创、预印本/正式版分离？同 DOI 归并+版本链标注？
6. [ ] 夹具 fixture_note 标注？冲突并列不择一？输入冲突全登记？
7. [ ] 得分逐项复算一致（1e-6）？平局字典序？关键文献进前 k？
8. [ ] 被归并记录不独立占位？等权重重排演示产出？
9. [ ] 三器 blocking=0 才 success？gaps/uncertainty 诚实？
10. [ ] 不声称实时检索/全球召回/编造人工复核？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。判据先行（1 次推导）；筛选批处理（9 条记录一轮）；
排序与核验全部脚本化（三器合计 <2 秒）；模型只负责判据推导与 basis 选句，
计数/复算/对账一律脚本产出，不耗模型 token 做算术。

## 8. 本地实测记录（自造演示数据，非正式案例答案）

演示：SGLT2 抑制剂心血管结局研究问题 + 9 篇署名文献（r05 预印本/r06 正式版同 DOI 版本链；
r09 为 r01 合成重复导出 fixture；r07 年份冲突 fixture）。

- 正例三器全 PASS：筛选 records=9 criteria=4 screening=9 pass=9 blocking=0 recovery=1（c4 类型判据词面交集升级人工确认，非阻断）；
  归并 dedup=2 merged=2 conflicts=1 blocking=0；排序 ranked=7 recomputed=7 key=3 top_k=5 blocking=0。合计 **8 个对账产物**。
- 坏例全检出退 1：筛选 blocking=5（漏筛 r08/依据只引标题/breakdown 引用 c99/综述错标原创/年份缺失不登记）；
  归并 blocking=6（无同一性硬归并/版本链未标/真实重复组漏归并/冲突单值/择一/夹具未标）；
  排序 blocking=10（r05+r09 归并占位/得分不可复算 0.99≠0.96/理由空/理由220字符/平局未声明/单调性×3/**key_paper_buried:r06:pos=8>k=5**）。
- 空输入×3 退 1；NaN JSON 退 2；缺失文件退 2。
- 跨哈希种子 PYTHONHASHSEED=1 vs 999：**8 产物 SHA256 完全一致**。
- 实测驱动修复 1 处：R7 关键文献前置原判据 `pos>max(k,10)` 在 9 条候选集上永不触发（沉底到第 8 位仍放行）；
  改为 `eff_k=min(k,n_ranked)`，pos>eff_k 即检出，正例 3 关键文献全进前 5 无误报。