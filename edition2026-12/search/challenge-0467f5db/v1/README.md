# coverage-gap-analyzer — 检索覆盖率与遗漏分析 Skill

## 用途

对一次检索做**诚实的覆盖率审计**：分母来自独立于检索结果的参照集，遗漏逐条列出并归因到具体查询式/字段/时间窗，补检必须报告实际新增命中。

四条铁律，对应本题最容易失分的四种失效：

| 失效 | 本 Skill 的对策 |
|---|---|
| 用检索结果反推分母（覆盖率永远 100%） | `denominator.independent_of_results=true`，参照集来自组织方语料 |
| 把"没找到"当"不相关"，从清单划掉了事 | 参照集 − 命中 = 遗漏清单，逐条带 ID 落盘 |
| 归因写"数据库覆盖不足"这类无动作结论 | 五类可操作枚举 `miss_reason` + 每条 `evidence` |
| 补检空转，声称已改进 | 前后 `coverage_summary.json` 对比，报**实际新增**；新增=0 标"空转已弃用" |

## 触发语句示例

- "按本 Skill 审计这次检索的覆盖率，把漏掉的文献逐条列出来并说明为什么漏。"
- "参照集有 24 篇，我只检到 17 篇，帮我定位剩下 7 篇分别被哪个查询式/时间窗漏掉。"
- "我加了两个同义词补检，帮我看有没有真的多检出来，没有的话就别留着这条策略。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、任务与约束 | 必需 |
| 参照集 `reference.csv` | 列 `ref_id,doi,title,authors,year,source,include_reason` | **不算覆盖率**，退化为定性归因并声明 |
| 检索结果 `retrieved.csv` | 列 `doi,title,authors,year,db` | status=failed |
| 原检索过程记录 | 查询式 + 各自命中，用于逐查询式回放归因 | 无法归因到查询式，登记并要求补数据 |

列名不同时先做字段映射再跑，**映射表随产物交付**。

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`。
2. 确定分母（参照集大小与定义），落盘 `denominator`。
3. 真实运行 `coverage_audit.py` → 三级命中判定 + 遗漏归因 + 补检建议。
4. 人工裁决队列（`L3_manual`）由模型逐条判，**不自动判命中**。
5. 执行补检后**重跑脚本**，对比前后 summary 得实际新增，算边际收益。
6. `reconcile.py` 对账；按 SKILL.md §4 汇总 `result.json`。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `coverage_audit.py` | `python3 scripts/coverage_audit.py reference.csv retrieved.csv [--title-sim 0.88] [--fuzzy-year 1]` | `coverage.csv`、`coverage_summary.json`、`supplementary_queries.csv`、`counts.json` | 有未处置项 → 1 |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv`（断言 参照总数 = 命中 + 遗漏） | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。

### 三级命中判定（逐条记级别，不含糊）

| 级别 | 判据 |
|---|---|
| `L1_identifier` | DOI/PMID/arXiv 归一化（剥 `https://doi.org/` 前缀、大小写）后精确匹配 |
| `L2_fuzzy` | 标题归一相似度 ≥ 0.88 且年份差 ≤ 1，**记录实际相似度**供复核 |
| `L3_manual` | 以上都不成立 → **判未命中并进人工裁决队列，绝不自动判命中** |

### 遗漏归因五类（每类附具体证据与可操作修复）

| `miss_reason` | 判定依据 | 修复动作 |
|---|---|---|
| `synonym_gap` | 标题实词与已检索标题词无交集 | 扩同义词/缩写/旧称，OR 组配 |
| `field_narrow` | 参照集 source 不在检索库集合内 | 新增未覆盖来源库 |
| `window_cut` | 参照集年份超出检索年份范围（附实际范围） | 放宽时间窗 |
| `identifier_broken` | DOI 缺失或非 `10.xxxx/` 标准格式 | 标题+作者+年份人工核对 |
| `unknown` | 以上均不成立 | 人工裁决后再定方向 |

## 本地实测行为（演示数据，非正式案例答案）

用自造 6 条参照集 + 检索结果端到端跑通，脚本实际输出：

- `6 refs → 2 hits`，`coverage = 0.3333`，`reconcile` 断言 `6 = 2 + 4` **ALL PASS**。
- DOI 大小写与 `https://doi.org/` 前缀差异被归一化命中，判 **L1_identifier**。
- 标题 `"2D materials"` vs `"2-D materials"` 归一后 `sim = 1.000`，判 **L2_fuzzy** 并记录相似度。
- 4 条遗漏全部带 `miss_reason` 与 `evidence`，`supplementary_queries.csv` 按漏因给出补检方向、渠道与**预期新增条数**。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `denominator`（含 `independent_of_results`）+ `coverage`（`rate_snapshot` 有限快照口径）+ `hit_levels`（三级计数）+ `miss_reasons`（五类计数）+ `missed_list`（逐条 `missed_by_queries`/`fixable_field`/`root_cause`）+ `supplementary_searches`（逐条 `new_hits`/`effective`）+ `after_fix_coverage` + `coverage_summary_file` + `reconciliation` + `gaps/uncertainty_notes/changes`。

硬性要求：分母独立属实；`missed_list` 与 coverage 数字对账；归因落到查询式/字段/窗口粒度；补检逐条报新增。

## 异常速查

| 情况 | 处置 |
|---|---|
| 参照集缺失 | 不算覆盖率，定性归因 + 明确声明 |
| 原检索记录缺失 | 无法归因到查询式 → 登记并要求补数据 |
| 语料损坏 / 零命中 | status=failed / 如实登记 + 已试策略列表 |
| 预算不足 | 对账与遗漏清单优先落盘，补检 partial |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

仅依据组织方提供的语料快照与导入状态，**不声称实时联网检索、全球覆盖或最新性**；不编造文献记录、引用关系、全文内容。覆盖率一律按"有限快照口径"表述。

## 复用说明

`reference.csv` / `retrieved.csv` 换成自己的参照集与检索导出即可复用（列名不同先做映射）。三级命中判定与五类漏因框架可迁移到任何召回率审计场景（推荐系统召回评测、数据补全对账）；`coverage_audit.py` 可独立用作两份清单的对账工具。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `coverage_audit.py`**（三级命中 + 五类漏因 + 补检预期新增），把原先描述性的覆盖率计算改为脚本真实产出可逐行核对的对账表。自查清单见 SKILL.md §6。