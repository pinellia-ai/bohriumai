---
name: coverage-gap-analyzer
description: |
  检索覆盖率与遗漏分析 Skill。拒绝四种失效：以结果定义分母、把没找到当不相关、归因
  泛泛、补检空转。用独立于检索结果的参照集做分母，遗漏显式列出并归因到具体查询式/字段/
  时间窗，补检必须报告新增命中。离线语料+组织方快照口径，覆盖率按有限快照表述。
---

# Coverage & Gap Analyzer — 检索覆盖率与遗漏分析 Skill

## 1. 用途与适用范围

对一次检索做诚实的覆盖率审计。四条铁律：
1. **分母独立**：应检文献集合来自参照标准（组织方提供的语料全集/已知相关集），不是检索结果自身反推；
2. **遗漏显式**：参照集中未命中的逐条列出，绝不从清单划掉了事；
3. **归因具体**：漏检原因落到"哪个查询式、哪个字段、哪个时间窗"，不写"数据库覆盖不足"；
4. **补检有效**：补充检索报告新增命中数，无新增=空转，如实报告遗漏未降。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、原检索过程记录（查询式+命中）、参照集（语料全集或已知相关文献清单）。
2. 盘点：参照集大小、原检索命中、字段可用性。参照集缺失→无法算覆盖率，如实报告并退化为定性分析。

## 3. 工作流程

### Step 1 分母确定（独立于结果）
- 参照集 = 组织方提供的文献全集/标注相关集。明确记录分母定义与大小。
- 禁止用检索命中反推应检集合。

### Step 2 命中对账（脚本执行，三级判定）
运行 `python3 scripts/coverage_audit.py reference.csv retrieved.csv` → `coverage.csv` + `coverage_summary.json` + `counts.json`。
- **三级命中判定**，每条记录判定级别，不含糊：
  - `L1_identifier`：DOI/PMID/arXiv 归一化（去 `https://doi.org/` 前缀、大小写）后精确匹配。
  - `L2_fuzzy`：标题归一化相似度 ≥ 0.88 且年份差 ≤ 1，记录实际相似度供复核。
  - `L3_manual`：以上都不成立 → **判未命中并进人工裁决队列，绝不自动判命中**。
- 覆盖率 = 命中数 / 参照集数，按快照口径表述（不宣称全局覆盖率）；计数由脚本产出，`reconcile.py` 断言 `总数 = 命中 + 遗漏`。

### Step 3 遗漏归因（脚本给可操作类别 + 判定证据）
`coverage.csv` 的 `miss_reason` 五类枚举，每条附 `evidence` 具体证据：

| 类别 | 判定依据 | 可操作修复 |
|---|---|---|
| `synonym_gap` | 标题实词与已检索标题词无交集 | 扩同义词/缩写/旧称，OR 组配 |
| `field_narrow` | 参照集 source 不在检索库集合内 | 新增未覆盖来源库 |
| `window_cut` | 参照集年份超出检索年份范围（附实际范围） | 放宽时间窗 |
| `identifier_broken` | DOI 缺失或非 `10.xxxx/` 标准格式 | 标题+作者+年份人工核对 |
| `unknown` | 以上均不成立 | 人工裁决后再定方向 |

**禁止**写"数据库覆盖不足"这类无动作归因。每条遗漏还可补 `missed_by_query`（逐查询式回放）与 `fixable_field`。

### Step 4 补检设计与验证
- `supplementary_queries.csv` 按漏因给出补检方向、渠道与**预期新增条数**（= 该类遗漏数）。
- 执行补检后**重跑 coverage_audit.py**，对比前后 `coverage_summary.json`：报告**实际新增命中**。
- 新增=0 的补检如实标注"空转，遗漏未下降"，删除该策略并说明。**边际收益 = 实际新增 / 预期新增**，写进结果。

### Step 5 汇总输出

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "coverage_gap_analysis",
  "status": "success | partial | failed",
  "denominator": {"definition":"组织方参照集","size":24,"independent_of_results":true},
  "coverage": {"retrieved_and_relevant":17,"missed":7,"rate_snapshot":0.71,"note":"有限快照口径"},
  "hit_levels": {"L1_identifier":12,"L2_fuzzy":5,"L3_manual":7},
  "miss_reasons": {"synonym_gap":3,"window_cut":2,"field_narrow":1,"identifier_broken":1,"unknown":0},
  "coverage_summary_file": "coverage_summary.json",
  "reconciliation": {"checks":0,"all_pass":true,"reference_total":24,"hit_plus_missed":24},
  "missed_list": [
    {"record_id":"r9","missed_by_queries":["q1","q3"],"fixable_field":"abstract",
     "root_cause":"q1 未含术语 'pyroptosis'，q3 时间窗截止2021（该文2022年）"}
  ],
  "supplementary_searches": [
    {"query":"...","new_hits":3,"effective":true},
    {"query":"...","new_hits":0,"effective":false,"note":"空转，已弃用"}
  ],
  "after_fix_coverage": {"rate_snapshot":0.83,"missed_remaining":4},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：denominator.independent_of_results=true 且属实；missed_list 完整（与 coverage 数字对账）；归因落到查询式/字段/窗口粒度；补检逐条报新增。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 参照集缺失 | 不算覆盖率，定性归因 + 明确声明 |
| 原检索记录缺失 | 无法归因到查询式 → 登记并要求补数据 |
| 预算不足 | 对账与遗漏清单优先，补检 partial |

## 6. 自查清单

1. [ ] 分母独立于检索结果？
2. [ ] 遗漏逐条列出并与覆盖率数字对账（reconcile PASS）？
3. [ ] 归因具体到查询式/字段/时间窗，五类枚举带 evidence？
4. [ ] 补检有效性（实际新增 vs 预期新增）如实报告？空转已标注？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] 三级命中判定级别逐条记录？L3 未被自动判成命中？
7. [ ] coverage.csv / coverage_summary.json / supplementary_queries.csv 真实生成？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**覆盖率统计、模糊匹配、漏因分类一律脚本执行**（`scripts/` 已捆绑），不逐条消耗模型请求；模型请求只用于人工裁决队列与补检查询式设计。补检后重跑脚本对比前后 summary，不手工重算。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `coverage_audit.py` | `python3 scripts/coverage_audit.py reference.csv retrieved.csv [--title-sim 0.88] [--fuzzy-year 1]` | `coverage.csv`、`coverage_summary.json`、`supplementary_queries.csv`、`counts.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv`（断言 总数=命中+遗漏） |

参照集需列 `ref_id,doi,title,authors,year,source,include_reason`；检索结果需列 `doi,title,authors,year,db`。列名不同时先做字段映射再跑，映射表随产物交付。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **离线语料约束**：检索/筛选/覆盖率判定仅依据组织方提供的语料快照与导入状态——**不声称实时联网检索、全球覆盖或最新性；不编造文献记录、引用关系、全文内容、法律状态**。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：每条结果/判定保留来源定位（语料文件/记录ID/字段/原文短句）。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
