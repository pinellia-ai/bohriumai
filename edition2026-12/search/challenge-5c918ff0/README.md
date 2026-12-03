# multi-db-merge-dedup — 多数据库联合检索 Skill

## 用途

解决"同一条查询复制到每个库然后拼接"的失败。交付三条说得清：**去重后唯一论文数说得清、每条记录来源谱系说得清、字段覆盖与冲突裁决说得清**。

| 常见失效 | 本 Skill 的对策 |
|---|---|
| 同一论文多标识符重复计入 | DOI 归一 → 标题模糊 → singleton 三态判定，各组留成员清单 |
| 作者/期刊写法不一被当成不同文献 | 作者切分排序归一、期刊对照语料、类型归一到允许值集合 |
| 同名字段口径不等价（出版年 vs 收录年） | `field_semantics` 单独说明，优先级规则只解决"取哪个"不替代口径解释 |
| 冲突值静默择一 | `field_conflicts.csv` **全部候选保留 @来源库** + `priority_rule` |
| 疑似重复被自动合并 | 进 `arbitration_queue.csv` 标 `pending_human`，**绝不自动合并** |
| 空值一律填默认 | **`missing`（原本为空）与 `unknown`（有值但无法归一）严格分开计数** |

## 触发语句示例

- "把 PubMed / Scopus / WoS / arXiv 四个库的检索导出合并去重，告诉我到底有多少篇不同的论文。"
- "这几个库的年份和期刊写法不一致，帮我按库权威度裁决并保留全部候选值。"
- "合并结果要能复跑，同一份输入两次运行必须一模一样。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、查询式、各库响应快照 | 必需 |
| `records.csv` | 列 `db,raw_id,doi,title,authors,year,journal,type[,query_id]` | status=failed |
| 各库字段语义说明 | 同名字段口径差异（year=出版年 vs 收录年等） | 登记 uncertainty，不臆断口径 |

各库列名不同时**先做字段映射再跑，映射表随产物交付**。库优先级可按实际权威度调整，**调整须写进 `priority_rule` 留痕**。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；盘点各库字段与标识符体系，建立字段语义表。
2. 一条命令跑完规范化 → 跨库对齐 → 字段级合并（见下表）。
3. 处理 `arbitration_queue.csv` 的疑似对（模型逐条判，给合并/不合并理由）。
4. `reconcile.py` 断言 **输入记录数 = 各组成员数之和**。
5. **幂等复跑**：同一输入再跑一次，产物 MD5 必须一致。
6. 按 SKILL.md §4 汇总 `result.json`。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `merge_multidb.py` | `python3 scripts/merge_multidb.py records.csv [--priority pubmed,scopus,wos,arxiv] [--title-sim 0.90] [--year-tol 1]` | `merged.csv`、`dedup_groups.csv`、`field_conflicts.csv`、`source_trace.csv`、`arbitration_queue.csv`、`merge_summary.json`、`counts.json` | 有未处置项 → 1 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。

### 跨库对齐三态

| 判定 | 依据 |
|---|---|
| `L1_doi` | DOI 归一后精确匹配（最强证据） |
| `L2_fuzzy` | 标题归一相似度 ≥ 阈值且年份差 ≤ 容差，**记录实际相似度**作为证据 |
| `singleton` | 独立记录 |

**人工仲裁入口**：未合并但高度疑似的记录对（相似度 ≥ 0.8×阈值，或同作者同年且标题互为子串）进仲裁队列，状态 `pending_human`。

### 四张可回查表

- `dedup_groups.csv`：每组成员与判定依据 → 唯一论文数可复算。
- `field_conflicts.csv`：`{merged_id, field, chosen, chosen_from, candidates(全部候选@库), priority_rule}`。
- `source_trace.csv`：`{merged_id, db, raw_id, query_id, contributed_fields}` → **每个字段值来自哪库哪条哪次查询**。
- `arbitration_queue.csv`：疑似对 + 相似度 + 待人工裁决状态。

## 本地实测行为（演示数据，非正式案例答案）

用自造 6 条多库记录端到端跑通，脚本实际输出：

- `6 → 5 merged`，`reconcile` 断言输入数 = 各组成员和 **ALL PASS**。
- 期刊字段两库冲突 → 按 `--priority` 裁决，`field_conflicts.csv` 保留全部候选与 `priority_rule`。
- **抓出 `sim = 0.875` 的疑似对**："Graphene Conductivity" vs "Graphene Conductivity at RT"（同作者同年、标题互为子串，被后缀拉低相似度）→ 进人工仲裁队列，**未被自动合并**。
- **幂等性实测**：同一输入重复运行，产物 **MD5 相同**。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `sources`（逐库记录数与字段）+ `field_semantics`（口径差异与合并规则）+ `unique_papers` / `dedup_rate` + `group_verdicts`（三态计数）+ `field_conflicts` / `missing_counts` / `unknown_counts` + `arbitration_pending` + `source_trace_file` + `idempotent` + `reconciliation` + `gaps/uncertainty_notes/changes`。

## 异常速查

| 情况 | 处置 |
|---|---|
| 某库快照缺失/损坏 | 该库标 unavailable，其余照常合并，status=partial |
| 标识符全缺、标题近似 | 进仲裁队列 `pending_human`，不静默合并 |
| 字段口径无法确认 | `field_semantics` 标 unknown + uncertainty_notes |
| 预算不足 | merged.csv + 对账优先落盘，仲裁 partial |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

离线快照口径：仅依据组织方提供的各库响应，**不声称实时检索、每个库都全查过或全球覆盖**；不编造文献记录与引用关系。

## 复用说明

`--priority` 换成自己的库权威度排序即可复用；字段映射表 + 四张回查表的结构可迁移到任何多源实体合并场景（客户主数据合并、多平台商品对齐）。`merge_multidb.py` 可独立用作带来源谱系的去重工具。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `merge_multidb.py`**（三态对齐 + 冲突全候选保留 + 来源谱系 + 人工仲裁队列 + 幂等），把原先描述性的合并规则改为脚本真实产出的可逐行核对表。自查清单见 SKILL.md §6。