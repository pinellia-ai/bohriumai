---
name: literature-kg-evidence-bound
description: |
  文献知识图谱构建（证据绑定版）。实体必须是论文真实出现的对象，节点与边逐条绑定
  独立论文 source_id + 组织方 JATS paragraph_id + 原文短引；关系类型/方向/适用条件与原文
  一致，共现与转述不当直接证据；跨篇对齐必须给同一性证据，通用术语重合不得合并，
  同名不同对象登记 keep_separate；至少 3 个查询在真实邻接表上执行并附证据定位。
  全部判定由捆绑脚本真实产出 CSV/JSON 对账产物，材料不足诚实降级，绝不虚构。
---

# 文献知识图谱构建 — 证据绑定版 Skill

## 0. 运行契约（最高优先，先做再想）

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`。result.json 字段名与嵌套
   结构**逐字段原样落实**，一个不缺；`case_id` **原样读取**，禁止自造。
2. 过程写 `/app/work/`；最终产物写 `/app/output/`（result.json + 全部对账产物）。
3. **先 `ls -la /input/` 再读真实内容**，不依据文件名/领域标签猜材料。
4. 预算 **64 请求 / 900 秒 / 单响应 16384 token**：
   **先落盘最小可用 result.json（status=partial），再逐步增强**。
5. 不虚构数据、文献、软件状态。材料外内容标 `unverifiable` / `gap`。

## 1. 本题输入口径（组织方修订段，权威，逐条遵守）

本期实际输入是**两篇独立、真实、许可可再分发的论文文本**，不是同篇 JSON+Markdown：

| 文件 | 内容 |
|---|---|
| `corpus-manifest.json` | 各篇 DOI / 作者 / 来源哈希 / 许可证 |
| `material.json` | 两篇正文段落的汇总索引 |
| `primary-material.json` | 第一篇原文 |
| `secondary-material.json` | 第二篇原文（新增论文） |
| `secondary-publisher.xml` | 原 JATS，留供核对 |

**五条硬约束（违反即失分，脚本已做成硬阻断）**：

1. **位置是组织方 JATS 段落 ID，不是实际 PDF 页码**。本包无 PDF 页码，
   **不得把自建页面 1 称原 PDF 页**。→ 任何 `page/pdf_page/pages` 字段一律阻断。
2. **根 DOI / title / authors 属于第一篇**，不得套到第二篇。
3. 每个实质节点/边使用**独立论文 source_id + paragraph_id + 原文短引**。
4. 正文行内公式/上下标已**线性化**；不提供图像像素、补充附件、底层临床或实验数据，
   **不推断其中数值**。
5. **只存在同篇多种文件格式不算跨篇证据**（按 DOI 判跨篇，不是按 source_id 个数）。

## 2. 四问对策（题面重点关注，逐问有可执行验收）

| 四问 | 本 Skill 的机制 | 验收脚本 |
|---|---|---|
| **抽得准** | 实体名必须在本篇真实词面出现（容忍大小写/线性化/括号缩写）；finding 类论断按支撑短引成分覆盖 ≥0.60 判定 | `entity_evidence_audit.py` |
| **连得对** | 关系类型白名单 + 方向 + 适用条件；`causes` 需原文明确因果词，`improves/compared_with` 需比较词；共现线索词不构成因果；transcribed/inferred 分级并须给来源/依据 | `relation_query_audit.py` |
| **对得齐** | 跨篇合并必须给同一性证据（明确定义/同一标识符/同一数据集登录号）+ 可回查短引；通用术语重合不得合并；同名不同对象登记 keep_separate；同篇重复节点必须合并或登记冲突 | `cross_paper_align.py` |
| **查得到、回得去** | ≥3 个查询在**真实邻接表**上执行（邻居/类型过滤/条件筛选/BFS 路径/证据回查），每条结果附 `source_id#paragraph_id`；零结果如实登记 | `relation_query_audit.py` |

## 3. 执行流水线（六步，每步真实执行并留痕）

每步把 **命令 / 输入 / 输出摘要 / 计数 / 退出码** 追加到 `/app/work/run_log.md`。

### Step 1 建段落索引与语料清点
```bash
ls -la /input/ && cat /input/case.json && cat /input/corpus-manifest.json
```
脚本从 `material.json` / `primary-material.json` / `secondary-material.json` 建
`{source_id: {paragraph_id: text}}`，**只读真实段落文本**。索引为空即退出 2，不猜内容。

### Step 2 实体抽取与证据绑定（抽得准）
逐段阅读两篇正文，登记实体：
```json
{"entity_id":"e1","name":"<原文原词>","type":"researcher|material|method|task|metric|finding",
 "locator":{"source_id":"primary","paragraph_id":"p1-sec2-p2"},
 "quote":"<原文逐字短引>","certainty":"direct|transcribed|inferred"}
```
```bash
python3 scripts/entity_evidence_audit.py --entities /app/work/entities.json \
        --corpus /input --out /app/work
```
九级引文判定：`exact / whitespace / linearized / truncated / wrong_paragraph /
paraphrase / mismatch / missing / too_short / no_paragraph_text`。
- **逐字命中后仍查右边界**：片段未以句末标点收尾且原文有续文 → `truncated` 阻断。
- 原文在本篇别段 → `wrong_paragraph` 阻断（定位错位）。
- 词覆盖 ≥0.80 但非逐字 → `paraphrase` 阻断（转述冒充原文）。
- `linearized` 命中如实标注字面差异，不冒充 exact。

### Step 3 关系抽取（连得对）
```json
{"edge_id":"r1","head":"e1","tail":"e4","relation":"measures",
 "condition":"25 C / 60 percent RH / 72 hours",
 "certainty":"direct",
 "evidence":[{"source_id":"primary","paragraph_id":"p1-sec3-p1","quote":"<逐字>"}]}
```
关系白名单：`uses / measures / improves / causes / compared_with / part_of /
reports / supports / contradicts / same_as`。
- **跨篇边必须给 condition**：不同论文的条件、样本、数值结果**不得合成一个结论**。
- `transcribed` 须标 `transcribed_from`；`inferred` 须标 `inference_basis`。

### Step 4 跨篇对齐（对得齐）
```bash
python3 scripts/cross_paper_align.py --entities /app/work/entities.json \
        --merges /app/work/merges.json --corpus /input \
        --conflicts /app/work/conflicts.json --out /app/work
```
- 合并依据类型：`explicit_definition / same_identifier / same_dataset_accession /
  surface_variant`。**`surface_variant` 只适用于同篇**；跨篇必须给同一性证据。
- 通用术语表（XRD/DFT/Adam/baseline/dataset/capacity/model…）命中且跨篇 → 阻断。
  **词组按中心词判定**：`pristine baseline` 与 `descriptor baseline` 中心词都是 baseline，
  物理量与单位不同，不得合并。
- 声称 `same_identifier/same_dataset_accession` 时，依据引文里必须有**可核对标识**
  （DOI / GSE / PRJNA / PDB / accession / 登录号），否则判无同一性证据。
- **不强迫每个别名都合并**：同名不同对象写 `conflicts.json`，
  `decision=keep_separate` + 理由 + 双方逐字证据。
- 同篇同词面重复节点：必须合并或登记冲突，否则报重复节点未处置。
- 跨篇同词面概念：必须给合并依据或登记不得合并冲突，二者缺一不可。

### Step 5 真实查询与导出（查得到、回得去）
```bash
python3 scripts/relation_query_audit.py --entities /app/work/entities.json \
        --edges /app/work/edges.json --queries /app/work/queries.json \
        --corpus /input --out /app/work [--min-queries 3]
```
查询类型（**全部在真实邻接表上执行**，不是写示例）：
`neighbors`（邻接遍历）/ `type_filter`（关系类型过滤）/ `condition_filter`（条件筛选）/
`path`（BFS 最短路径）/ `evidence_lookup`（节点证据定位回查）。
- **至少 3 个**，每条结果附 `edge_id:source_id#paragraph_id` 证据定位。
- 查询在**有效边子图**上执行（被阻断的边不参与），如实反映可用图谱。
- `expect_min=0` 是**预期无结果**的合法查询（如验证跨篇不连通），
  判 `expected_no_relation` 而非召回失败——这正是题面要的"无法确定的关系"展示。
- 导出 `nodes.csv` / `edges.csv` / `graph.json`（含 `location_scheme` 溯源声明）。

### Step 6 增量更新（可选，有基线时）
```bash
python3 scripts/relation_query_audit.py ... --baseline-entities /app/work/old_entities.json
```
既有 `entity_id` **必须保持不变**，消失即阻断；新增节点带独立来源；
改名但编号保持属合法修订。产出 `incremental_log.csv`（kept/renamed/added/removed）。

## 4. 输出契约

result.json 顶层必须含 case.json `output_contract` **全部字段**（原样字段名）+ `case_id` 原样，
并追加：
```json
{
  "case_id": "<原样读取>",
  "status": "success | partial | failed",
  "deliverables": {
    "entities_audit": "entities_audit.csv", "evidence_index": "evidence_index.csv",
    "alignment_audit": "alignment_audit.csv", "conflict_registry": "conflict_registry.csv",
    "edges_audit": "edges_audit.csv", "query_results": "query_results.csv",
    "query_subgraph": "query_subgraph.json", "incremental_log": "incremental_log.csv",
    "nodes": "nodes.csv", "edges": "edges.csv", "graph": "graph.json",
    "run_log": "run_log.md"
  },
  "reconciliation": {"checks": 0, "all_pass": true},
  "gaps": [], "needs_review": [], "uncertainty_notes": []
}
```
（示意结构；正式字段以 case.json 的 output_contract 为准。）

## 5. 数字门槛（交付前必须全过，脚本退出码为准）

| # | 门槛 | 脚本 |
|---|---|---|
| 1 | 实体 blocking = 0；entity_id 唯一 | entity_evidence_audit |
| 2 | **PDF 页码字段数 = 0** | entity_evidence_audit |
| 3 | 常识补全实体数 = 0 | entity_evidence_audit |
| 4 | 每个实体都有 paragraph_id | entity_evidence_audit |
| 5 | 合并 blocking = 0 | cross_paper_align |
| 6 | **跨篇通用术语错并数 = 0** | cross_paper_align |
| 7 | **假跨篇（同 DOI 多格式）数 = 0** | cross_paper_align |
| 8 | 同篇重复节点未处置 = 0；跨篇同词面未处置 = 0 | cross_paper_align |
| 9 | 冲突登记 blocking = 0 且存在登记 | cross_paper_align |
| 10 | 边 blocking = 0；共现当因果 = 0 | relation_query_audit |
| 11 | **跨篇边缺 condition = 0** | relation_query_audit |
| 12 | **实际执行查询数 ≥ 3** | relation_query_audit |
| 13 | 意外零召回 = 0；低于期望 = 0 | relation_query_audit |
| 14 | 增量既有编号违规 = 0 | relation_query_audit |

任一未过：能修则修；不能修则在 `gaps`/`needs_review` **显式登记**并降 `status=partial`，
**不得带病宣称 success**。FAIL 行保留在 CSV 里不掩盖。
**空输入**（实体/边/合并全空）→ 退出 1 且 `status_hint=empty_input`，不报虚假 ALL PASS。

## 6. 异常处理

| 情况 | 处置 | 退出码 |
|---|---|---|
| corpus 目录不存在 / JSON 不可解析 | 报错登记，不产假结果 | 2 |
| 段落索引为空（材料形态不符） | 报错并提示检查三个材料文件 | 2 |
| source_id / paragraph_id 不存在 | 逐条登记，不猜内容 | 1 |
| 出现 PDF 页码字段 | **硬阻断**，改回 JATS paragraph_id | 1 |
| 实体名未在原文出现 | 判常识补全阻断；finding 类走支撑短引成分覆盖 | 1 |
| 引文转述/截断/段落错位 | 分级登记并阻断 | 1 |
| 跨篇仅通用术语重合 | 阻断合并，改为登记 keep_separate | 1 |
| 同名不同对象 | 登记冲突 + 理由 + 双方证据，不强行合并 | 0 |
| 跨篇边无条件 | 阻断，补 condition 或拆成两条同篇边 | 1 |
| 查询零结果（意外） | 如实登记 recall_gap，不臆造节点边 | 1 |
| 查询预期无结果 | 判 expected_no_relation，诚实展示不连通 | 0 |
| 材料未报告 / 源内冲突 | 明确保留，标 needs_review，不取舍 | 0 |
| 预算不足 | 优先落盘实体+证据+核心边，查询 partial 并列明未完成 | — |

## 7. 自查清单

1. [ ] output_contract 全字段逐字段落实？case_id 原样？
2. [ ] 先 `ls /input/` 读真实材料，没按标签猜内容？
3. [ ] **所有定位都是 JATS paragraph_id，零 PDF 页码字段**？
4. [ ] 第二篇没套第一篇的 DOI/title/authors？
5. [ ] 每个实体名在本篇真实出现？finding 有支撑短引？
6. [ ] 每条引文逐字命中声明段落且边界完整？
7. [ ] causes 有原文因果词？improves/compared_with 有比较词？共现未当因果？
8. [ ] transcribed 标了来源？inferred 标了依据？
9. [ ] 跨篇合并有同一性证据 + 可核对标识？通用术语未被错并？
10. [ ] 同名不同对象登记了 keep_separate + 理由 + 双方证据？
11. [ ] 跨篇边都有 condition？没把两篇数值合成一个结论？
12. [ ] **≥3 个查询真实执行**且每条结果有证据定位？
13. [ ] 不推断线性化公式数值？未报告项明确保留？
14. [ ] 增量既有编号保持？集合遍历都 sorted（可复现）？
15. [ ] 资源 ≤50 UTF-8 文本文件 / 单文件 500KB / 总 2MB？无符号链接？无 `__pycache__`？
16. [ ] GITHUB_URL.txt 第一行是可匿名打开的作品直链？

## 8. 效率约束

- 索引/比对/统计/查询**一律脚本执行**，不手算大表。
- 段落索引一次建好复用；同一材料不重复解析。
- 模型请求优先用于**判定与写作**（实体类型判定、关系方向与条件、合并依据、冲突理由）。
- 先跑 Step 2 拿全局计数，再决定后续深度，避免预算耗尽在中途。
- **确定性纪律**：所有进产物的集合遍历必须 `sorted()`，避免 Python 哈希随机化
  导致跨进程产物不一致（可用 `PYTHONHASHSEED=1` vs `999` 各跑一遍比产物哈希自证）。

## 9. 最小调用示例（示意，非正式案例结果）

```bash
python3 scripts/entity_evidence_audit.py --entities /app/work/entities.json \
        --corpus /input --out /app/work
python3 scripts/cross_paper_align.py --entities /app/work/entities.json \
        --merges /app/work/merges.json --corpus /input \
        --conflicts /app/work/conflicts.json --out /app/work
python3 scripts/relation_query_audit.py --entities /app/work/entities.json \
        --edges /app/work/edges.json --queries /app/work/queries.json \
        --corpus /input --out /app/work
```
示意输出片段（**仅示意接口，不是任何真实案例答案**）：
```json
{"case_id":"demo","status":"partial",
 "reconciliation":{"checks":26,"all_pass":false},
 "gaps":["示例：某跨篇候选概念证据不足，已登记 keep_separate"]}
```

## 附：捆绑脚本（scripts/，纯标准库，真实可运行）

| 脚本 | 作用 | 关键产物 |
|---|---|---|
| `entity_evidence_audit.py` | 实体真实性 / JATS 定位合规 / 九级引文判定 / 证据强度 | entities_audit.csv, evidence_index.csv, entity_stats.json |
| `cross_paper_align.py` | 合并依据核验 / 通用术语错并拦截 / 假跨篇识别 / 冲突登记 / 重复节点 | alignment_audit.csv, conflict_registry.csv, align_stats.json |
| `relation_query_audit.py` | 关系证据审计 / 真实图查询 / 增量编号核验 / 图谱导出 | edges_audit.csv, query_results.csv, query_subgraph.json, incremental_log.csv, nodes.csv, edges.csv, graph.json, relation_stats.json |

依赖：**Python 3 标准库，无第三方依赖，无网络**。
退出码统一：**0 通过 / 1 有阻断 / 2 输入不可用**。
所有产物写 `--out` 目录，最终移入 `/app/output/`。