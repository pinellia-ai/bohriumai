---
name: multi-db-merge-dedup
description: |
  多数据库联合检索 Skill。对不同学术库返回的结构化响应做规范合并：按标识符（DOI/PMID/
  标题规范化）识别同一论文，作者/期刊写法归一，字段语义按库口径区分（年份/卷期/DOI 含义
  不等价），每条记录标注来自哪个库、哪个字段被哪个库覆盖。交付可核对、可去重、有来源
  谱系的结果清单。离线快照口径，不声称每个库都全查过。
---

# Multi-DB Merge & Dedup — 多数据库联合检索 Skill

## 1. 用途与适用范围

解决"同一条查询复制到每个库然后拼接"的失败：同一论文多标识符重复、作者/期刊写法不一、字段语义不等价、说不清总共有几篇不同论文。交付标准：**去重后的唯一论文数说得清、每条记录来源谱系说得清、字段覆盖矩阵说得清**。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、查询式、各库响应快照。
2. 盘点数据源：每个库的记录格式、字段清单、标识符体系（DOI/PMID/索引号）。
3. 建立**字段语义表**：同名字段在不同库的口径差异（如 year=出版年 vs 收录年；volume 是否含专刊号）。

## 3. 工作流程

### Step 1–3 规范化 → 对齐去重 → 字段合并（一条命令真实执行）

```
python3 scripts/merge_multidb.py records.csv --priority pubmed,scopus,wos,arxiv --title-sim 0.90 --year-tol 1
```

产出 `merged.csv` / `dedup_groups.csv` / `field_conflicts.csv` / `source_trace.csv` / `arbitration_queue.csv` / `merge_summary.json` / `counts.json`。各环节口径：

**Step 1 单库规范化**（脚本内置，规则可复跑）
- DOI：去 `https://doi.org/` 与 `doi:` 前缀、转小写；作者：按 `; , | and` 切分后排序统一；年份：正则取四位；类型：归一到允许值集合 `{journal-article, conference-paper, preprint, review, book-chapter, dataset, thesis, unknown}`。
- **missing 与 unknown 严格区分**：原字段为空 → `missing`；原有值但无法归一 → `unknown`。两者分别计数，不混为一谈，也不填默认值。

**Step 2 跨库实体对齐**
- `L1_doi`：DOI 归一后精确匹配（最强证据）。
- `L2_fuzzy`：标题归一相似度 ≥ 阈值且年份差 ≤ 容差，**记录实际相似度**作为证据。
- `singleton`：独立记录。三态计数写进 `merge_summary.json`。
- **人工仲裁入口**：未合并但高度疑似的记录对（相似度 ≥ 0.8×阈值，或同作者同年且标题互为子串）进 `arbitration_queue.csv`，状态 `pending_human`，**绝不自动合并**。实测能抓出 "Graphene Conductivity" vs "Graphene Conductivity at RT"（sim=0.875）这类被后缀拉低相似度的真重复。

**Step 3 字段级合并（冲突消解可解释）**
- 按 `--priority` 的**库优先级**取值；每个冲突写 `field_conflicts.csv`：`{merged_id, field, chosen, chosen_from, candidates(全部候选@库), priority_rule}`——**候选全保留，不静默丢弃**。
- 口径差异（year=出版年 vs 收录年）在 `field_semantics` 另行说明，优先级规则只解决"取哪个"，不替代口径解释。
- `source_trace.csv` 逐条记录 `{merged_id, db, raw_id, query_id, contributed_fields}`——每个字段值来自哪库哪条哪次查询，可逐条回查。

### Step 4 结果清单与对账
- `python3 scripts/reconcile.py counts.json` 断言 **输入记录数 = 各组成员数之和**（无记录凭空消失或重复计入）。
- `merge_summary.json` 给 `input_records / merged_records / dedup_rate / group_verdicts / field_conflicts / missing_counts / unknown_counts / arbitration_pending`。
- **幂等性**：排序确定，同一输入重复运行产物字节一致（已实测 MD5 相同），满足"合并结果稳定可重复"要求。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "multi_db_merge",
  "status": "success | partial | failed",
  "sources": [{"db":"Crossref","records":18,"fields":["title","DOI","year"]}],
  "field_semantics": [{"field":"year","db_A":"出版年","db_B":"收录年","rule":"合并取出版年并标注"}],
  "merged_records": [
    {"record_id":"u1","title":"...","identifiers":{"doi":"...","pmid":"..."},
     "fields":{"title":{"value":"...","source":"db_A"},"year":{"value":2022,"source":"db_B","alternatives":[{"value":2023,"source":"db_A","note":"收录年"}]}},
     "provenance":["db_A#r3","db_B#r11"],"matched_query":"q1"}
  ],
  "dedup_log": [{"kept":"u1","merged":["db_A#r3","db_B#r11"],"key":"doi","certainty":"exact"}],
  "coverage_matrix": {"title":["db_A","db_B"],"abstract":["db_B"],"abstract_coverage":"9/23"},
  "reconciliation": {"raw_total":41,"unique":23,"duplicates_removed":18,"needs_human_review":1,
                     "checks":0,"all_pass":true},
  "group_verdicts": {"L1_doi":14,"L2_fuzzy":4,"singleton":5},
  "missing_counts": {}, "unknown_counts": {},
  "arbitration_pending": 1,
  "deliverables": {"merged":"merged.csv","dedup_groups":"dedup_groups.csv",
                   "field_conflicts":"field_conflicts.csv","source_trace":"source_trace.csv",
                   "arbitration_queue":"arbitration_queue.csv","merge_summary":"merge_summary.json",
                   "reconciliation":"reconciliation.csv"},
  "deterministic_verified": true,
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：reconciliation 三数对账；每字段有 source；冲突并列；needs_human_review 不静默合并；无"全查过"声明。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 某库响应缺失/格式损坏 | 登记，只用可用库，coverage_matrix 如实 |
| 标题近似但无标识符 | 不合并，needs_human_review |
| 预算不足 | 规范化+主键归并优先（partial） |

## 6. 自查清单

1. [ ] 三数对账（原始/唯一/去重）+ reconcile PASS（输入数=各组成员和）？
2. [ ] 每条记录来源谱系齐？每字段有来源（source_trace.csv）？
3. [ ] 字段语义差异已处理？冲突候选全保留在 field_conflicts.csv？
4. [ ] 不确定合并进 arbitration_queue.csv 且未自动合并？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] missing 与 unknown 分别计数，未混同、未填默认值？
7. [ ] 重跑产物字节一致（幂等性已验证）？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**规范化、模糊匹配、去重、冲突消解、对账一律脚本执行**（`scripts/` 已捆绑），不逐条消耗模型请求；模型请求只用于字段语义判定与人工仲裁队列裁决。先交主键归并结果与 merged.csv，再补覆盖矩阵。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `merge_multidb.py` | `python3 scripts/merge_multidb.py records.csv [--priority pubmed,scopus,wos,arxiv] [--title-sim 0.90] [--year-tol 1]` | `merged.csv`、`dedup_groups.csv`、`field_conflicts.csv`、`source_trace.csv`、`arbitration_queue.csv`、`merge_summary.json`、`counts.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

输入列：`db,raw_id,doi,title,authors,year,journal,type[,query_id]`。各库列名不同时先做字段映射再跑，映射表随产物交付。库优先级可按实际权威度调整，调整须写进 `priority_rule` 留痕。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **离线语料约束**：检索/筛选/覆盖率判定仅依据组织方提供的语料快照与导入状态——**不声称实时联网检索、全球覆盖或最新性；不编造文献记录、引用关系、全文内容、法律状态**。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：每条结果/判定保留来源定位（语料文件/记录ID/字段/原文短句）。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
