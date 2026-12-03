# 文献知识图谱构建 — 证据绑定版 Skill

## 用途

把两篇独立论文转成**带证据、可查询、可复核**的知识图谱。题面四问逐问有可执行验收，
不是文字承诺：

| 四问 | 拦截机制 | 脚本 |
|---|---|---|
| **抽得准** | 实体名必须在本篇真实词面出现；finding 类论断按支撑短引成分覆盖 ≥0.60 判定；拦常识补全 | `entity_evidence_audit.py` |
| **连得对** | 关系白名单 + 方向 + 适用条件；causes 需原文因果词、improves/compared_with 需比较词；共现≠因果；transcribed/inferred 分级须给来源与依据 | `relation_query_audit.py` |
| **对得齐** | 跨篇合并须同一性证据 + 可核对标识；通用术语（含词组中心词）重合不得合并；同名不同对象登记 keep_separate；重复节点必须处置 | `cross_paper_align.py` |
| **查得到、回得去** | ≥3 个查询在真实邻接表执行（邻居/类型/条件/BFS 路径/证据回查），每条结果附 `source_id#paragraph_id` | `relation_query_audit.py` |

## 本题输入口径（组织方修订段，务必遵守）

本期是**两篇独立真实论文**，不是同篇 JSON+Markdown：

```
/input/
  case.json                # 含 output_contract —— Step 0 必读
  task.md
  corpus-manifest.json     # 各篇 DOI / 作者 / 来源哈希 / 许可证
  material.json            # 两篇正文段落汇总索引
  primary-material.json    # 第一篇原文
  secondary-material.json  # 第二篇原文
  secondary-publisher.xml  # 原 JATS，留供核对
```

**五条硬约束（脚本已做成硬阻断）**：

1. **位置是组织方 JATS 段落 ID，不是 PDF 页码**。本包无 PDF 页码，
   不得把自建页面 1 称原 PDF 页 → 任何 `page/pdf_page/pages` 字段一律阻断。
2. **根 DOI/title/authors 属于第一篇**，不得套到第二篇。
3. 每个实质节点/边用**独立 source_id + paragraph_id + 原文短引**。
4. 行内公式/上下标已**线性化**；不提供图像像素/补充附件/底层实验数据，**不推断其中数值**。
5. **同篇多种文件格式不算跨篇证据**（按 DOI 判跨篇，不是按 source_id 个数）。

## 触发语句示例

- "把 /input/ 的两篇论文建成带证据的知识图谱，节点和边都要能回到原文段落。"
- "两篇里有同名概念，帮我判断哪些能合并、哪些必须分开，给出依据。"
- "给图谱跑几个真实查询，每个结果都要附原文证据定位。"
- "新论文加入后核对既有节点编号有没有变，输出增量日志。"

## 调用步骤

```bash
# Step 0 读契约与真实材料
cat /input/case.json && cat /input/corpus-manifest.json && ls -la /input/

# Step 2 实体真实性 + JATS 定位 + 引文核验
python3 scripts/entity_evidence_audit.py --entities /app/work/entities.json \
        --corpus /input --out /app/work

# Step 4 跨篇对齐（合并依据 / 冲突登记 / 假跨篇）
python3 scripts/cross_paper_align.py --entities /app/work/entities.json \
        --merges /app/work/merges.json --corpus /input \
        --conflicts /app/work/conflicts.json --out /app/work

# Step 3+5 关系审计 + 真实查询 + 导出（可选增量核验）
python3 scripts/relation_query_audit.py --entities /app/work/entities.json \
        --edges /app/work/edges.json --queries /app/work/queries.json \
        --corpus /input --out /app/work --min-queries 3 \
        [--baseline-entities /app/work/old_entities.json]
```

## 输入 JSON schema

```jsonc
// entities.json
[{"entity_id":"e1","name":"<原文原词>",
  "type":"researcher|material|method|task|metric|finding",
  "locator":{"source_id":"primary","paragraph_id":"p1-sec2-p2"},
  "quote":"<原文逐字短引>","certainty":"direct|transcribed|inferred"}]

// edges.json
[{"edge_id":"r1","head":"e1","tail":"e4","relation":"measures",
  "condition":"25 C / 60 percent RH / 72 hours","certainty":"direct",
  "evidence":[{"source_id":"primary","paragraph_id":"p1-sec3-p1","quote":"<逐字>"}]}]

// merges.json
[{"canonical":"e1","members":["e1","e20"],
  "basis_kind":"explicit_definition|same_identifier|same_dataset_accession|surface_variant",
  "basis":"论文内明确定义 X 即 Y","scope":"within_paper|cross_paper",
  "evidence":[{"source_id":"...","paragraph_id":"...","quote":"..."}]}]

// conflicts.json
[{"entity_ids":["e7","e17"],"decision":"keep_separate",
  "reason":"通用方法术语重合但计算体系与用途不同，非同一实例",
  "evidence":[{...},{...}]}]

// queries.json（≥3 个）
[{"qid":"q1","kind":"neighbors|type_filter|condition_filter|path|evidence_lookup",
  "question":"真实问句","params":{"entity_id":"e1"},"expect_min":1}]
```

## 输出 schema 速览

| 文件 | 关键列 |
|---|---|
| `entities_audit.csv` | entity_id, name, type, source_id, paragraph_id, quote_grade, surface_present, certainty, blocking, issues |
| `evidence_index.csv` | entity_id, source_id, paragraph_id, quote_excerpt, grade, corpus_provenance |
| `alignment_audit.csv` | canonical, members, basis_kind, scope, doi_count, evidence_verified, generic_terms, blocking |
| `conflict_registry.csv` | entity_ids, decision, reason, evidence_verified, blocking |
| `edges_audit.csv` | edge_id, head, tail, relation, scope, condition, certainty, evidence_grades, blocking |
| `query_results.csv` | qid, kind, hit_count, hits, edges_used, evidence_refs, state, execution_note |
| `incremental_log.csv` | entity_id, change(kept/renamed/added/removed), blocking |
| `nodes.csv` / `edges.csv` / `graph.json` | 可复用图谱导出，graph.json 含 location_scheme 溯源声明 |

每脚本另出 `*_stats.json`：计数、逐项断言、`all_pass`、`problems`、`limits`。

## 退出码

**0** 通过 / **1** 有阻断 / **2** 输入不可用。空输入退出 1 并标 `status_hint=empty_input`。

## 异常与限制

- 段落索引为空（材料形态不符）→ 退出 2 并提示检查三个材料文件，不猜内容。
- `linearized` 命中表示上下标/公式压平差异，**字面非完全一致**，需人工确认。
- 实体真实性按**词面出现**判定，不做语义推断；同义改写不识别。
- 因果/比较判定依据**原文线索词**，非语义模型；隐式因果表述可能漏判。
- 通用术语表是可扩充词表，未覆盖的领域术语需按领域补充。
- 查询在**有效边子图**上执行，被阻断的边不参与（如实反映可用图谱）。
- 不推断线性化公式数值，不合成跨篇数值结论。

完整异常表见 `SKILL.md` §6，自查清单见 §7（16 项）。

## 实测记录（本机真实执行，非自述）

演示语料为**自建示意数据**（两篇独立论文：钠电层状氧化物空气稳定性 / GNN 分子性质预测基准，
不同 DOI、作者、许可证），**不是任何真实案例答案**。
16 个 JATS 段落、21 实体、13 边、2 合并组、2 冲突登记、6 查询。

| 验证项 | 结果 |
|---|---|
| 正例实体审计 | 21/21 全 PASS，零误报；8 项断言全过；两篇 16 段落真实索引 |
| 坏例实体审计 | 6 类全检出：**PDF 页码违规**、常识补全、引文 mismatch、缺 certainty、段落错位、段落不存在 |
| 正例跨篇对齐 | 8 项断言全 PASS；2 组同篇定义合并 + 2 组跨篇 keep_separate |
| 坏例跨篇对齐 | 3 类错并全检出：DFT 仅字面变体跨篇合并、baseline 声称同一标识但无可核对标识、无依据合并 |
| 假跨篇识别 | 同 DOI 两 source_id → 3 个 fake_cross 全检出 |
| 正例关系与查询 | 10 项断言全 PASS；13 边全有效；**6 个查询真实执行**（含 BFS 路径、条件筛选 4 命中） |
| 预期无结果查询 | 跨篇 DFT→QM9不连通，判 `expected_no_relation` 诚实展示，非召回失败 |
| 坏例关系 | 共现当因果、跨篇缺 condition、证据 mismatch、inferred 无依据、**证据含 PDF 页码**全检出 |
| 查询数不足 | 只给 2 个查询 → `queries_executed_ge_min` FAIL |
| 增量更新 | 21 既有编号 kept；注入 e90 消失 → 阻断 |
| **跨哈希种子可复现** | `PYTHONHASHSEED=1` vs `999` 两次运行，**14 个产物文件字节完全一致** |
| 健壮性 | 坏 JSON / 缺目录 → 退出 2；空实体 → 退出 1 不报虚假成功 |

**合计 26 项断言全 PASS，14 个对账产物。**

实测中发现并修复的真实缺陷：
1. **`outperform` 正则不匹配 `outperformed`**，`improve` 根本不在比较词表 → 补词形变化
   （`outperform\w*` / `improv\w*` / `enhanc\w*` / `relative to` 等）。
2. **`expect_min=0` 的合法"预期无结果"查询被误判召回失败** → 新增 `expected_no_relation` 状态，
   这是题面要求的"无法确定的关系"诚实展示。
3. **通用术语只匹配整词，漏掉词组**：`pristine baseline` / `descriptor baseline` 中心词都是
   baseline 却未被识别，最典型的跨篇错并被放行 → 改按词组中心词与实义词判定。
4. **同篇合法定义合并被误标 generic_terms**（GNN）→ generic 字段只在跨篇语境下计算。
5. **finding 类实体要求整句逐字出现过苛**（论断是句子级判断不是词面术语）→
   改判支撑短引成分覆盖 ≥0.60，且前置条件是短引本身必须逐字命中。
6. 演示数据自身不合规（`Al2O3 coating` 等组合名原文没有）→ 改用真实词面，
   这也反证了脚本的常识补全拦截真实有效。

## 复用说明

- 三个脚本**纯 Python 3 标准库，无第三方依赖，无网络**，可独立复用于任何
  "多文档实体图谱 / 证据绑定核验 / 跨文档对齐审计"任务。
- 只需按上述 JSON schema 准备输入；材料形态支持 `material.json` 的
  papers / keyed / flat / list 四种写法与 primary/secondary 分篇文件。
- 可调阈值：`--min-quote`（短引下限）、`--min-queries`（查询数下限）。
- 可扩充词表：`GENERIC_TERMS`（通用术语）、`REL_TYPES`（关系类型）、
  `CAUSAL_CUE` / `COMPARE_CUE`（因果与比较线索词）、`FINDING_STOP`。

## 维护信息

- 脚本版本 `1.0.0`（`SCRIPT_VERSION` 常量，写入 stats.json 供复现核对）。
- 包内不含 `__pycache__` / `.pyc`；语法校验缓存写包外临时目录。
- 资源：3 脚本 + SKILL.md + README.md + GITHUB_URL.txt，均 UTF-8 文本，远低于 50 文件 / 2MB。