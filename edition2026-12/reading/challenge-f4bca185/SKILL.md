---
name: literature-data-cleaner
description: |
  文献抽取数据清洗与标准化。规则库驱动（有编号、有优先级、可增删）：字段映射、
  单位与格式换算（保留原值+公式+精度，复合单位/数量级前缀/区间值）、按可解释判定键
  去重（区分重复记录与重复实验，不同条件/来源上下文禁止错并）、行级变更日志与
  异常报告。字面换算不能替代科学冲突裁决——同键不同值进人工裁决而非静默择一。
  触发：文献数据清洗、单位标准化、字段映射、抽取结果去重、数据可追溯导出。
---

# Literature Data Cleaner — 文献数据清洗与标准化

## 运行时第一步：定位 Skill 包（**必做，否则脚本调用必然 FileNotFound**）

Skill 包被安装到独立目录（例如 `/skills/weekly-skill`），
**当前工作目录通常不是包目录**，因此直接写 scripts/xxx.py 这样的相对路径会失败。

先确定包根 `SKILL_DIR` = 本 SKILL.md 所在目录：

```bash
# 按序查找包根（含本 SKILL.md 与 scripts/ 的目录）
for d in . ./skill ./skills/* /skills/weekly-skill ..; do
  [ -f "$d/SKILL.md" ] && SKILL_DIR="$(cd "$d" && pwd)" && break
done
echo "$SKILL_DIR"
```

之后**所有脚本一律用绝对路径调用**（包根与 scripts/ 下都有同名入口，二者等价）：

```bash
python3 "$SKILL_DIR/scripts/<脚本名>.py" <参数...>
python3 "$SKILL_DIR/<脚本名>.py" <参数...>      # 等价
```

本文档后续示例中的 `$SKILL_DIR` 均指上面确定的包根。

## 0. 运行契约（最高优先）

1. **Step 0**：`ls -R /input/` → 读 `/input/case.json`。`output_contract` **逐字段原样落实，一个不缺**；`case_id` 原样复制，禁止自造。
2. 过程写 `/app/work/`，最终产物写 `/app/output/`。
3. **原始数据只读**：先做 `/app/work/raw_snapshot.*` 快照，一切清洗在副本上做，快照哈希记入 result.json。
4. 预算 64 请求 / 900 秒 / 16384 token。**先落盘 status=partial 的最小可用 result.json**（字段映射 + 单位标准化优先），再增量增强。
5. 缺失处保持空缺，**绝不填 0、不插值、不编造**；不敢确认的值单独列清单。

## 1. 本题任务边界（对应组织方本期修订）

本期组织方明确：材料是**实际原论文的抽取记录**，附带单位/数字区域规则与**行身份**；组织方人为加入的格式差异、重复抽取、缺值、未知单位**都有明确身份**，不是原作者原始实验数据。

由此产生四条本题专属硬规则：

| 修订要点 | 落实动作 | 反例（禁止） |
|---|---|---|
| **行身份（row identity）** | 每条输入行有稳定 `row_id`；所有输出、日志、异常都带 `row_id`，可一路回查输入行与原始文献 `source_ref` | 输出成品表却不带行号 |
| **不同条件/来源上下文不可错并** | 判定键必须含 `物质 + 指标 + 条件上下文 + 来源`；上下文任一不同 → **不合并**，标 `distinct_context` | 只按物质名+指标名去重 |
| **字面换算 ≠ 科学冲突裁决** | 单位换算后若同键仍数值不一致，进 `scientific_conflicts` 交人工裁决，两条都保留 | 换算完就取均值/取较新一条 |
| **未知单位有身份** | 无法识别的单位标 `unknown_unit` 并进待确认，**不默认单位、不猜量纲** | 见到裸数字默认 SI |

**本题四问验收口径**：
- **规得齐** = 同一指标统一到同一字段名/数据类型/允许值集合，靠规则表不靠记忆；未映射列显式列出。
- **换得准** = 原值保留、公式与精度写明；复合单位逐分量、前缀严格 10^k、区间值保区间。
- **合得对** = 判定键可解释；重复记录 vs 重复实验分开；上下文不同禁止错并。
- **追得回** = 任一改动值沿 `rule_id` → 输入行 → 原始文献；不敢确认的值单独成表。

## 2. 输入识别

1. 盘点每张表：行数、列名、编码、分隔符；`scripts/csv_profile.py` 真实产出 `profile.json`（空值/重复键/数值列统计）。
2. 读来源元数据与字段说明；记录**行身份字段**（`row_id` 或可构造的稳定键）与 `source_ref`（文献+页/表/行）。
3. 读组织方给的**单位规则与数字区域规则**（若有）——它们是规则库的初始条目，优先级高于本 Skill 内置默认。
4. 建原始只读快照并算 SHA256。
5. 空表/结构不明 → `status=failed` 并说明，**不凭空设计字段**。

## 3. 规则库（可维护、有编号、有优先级）

规则统一结构 `{rule_id, priority, scope, condition, action, formula, basis, failure_mode}`，落 `rules.csv`。优先级数字越小越先执行；**同 scope 冲突时高优先级胜出，并在 `rule_conflicts` 登记被抑制的规则**。

| 段 | 编号 | 职责 | 冲突处置 |
|---|---|---|---|
| 字段映射 | `R-F01…` | 列名 → 标准字段；同义/拆分/缺省/版本差异 | 一列命中多规则 → 取 priority 最小，其余记 `rule_conflicts` |
| 单位换算 | `R-U01…` | 原单位 → 目标单位，写公式与精度 | 未知单位 → 不换算，标 `unknown_unit` |
| 值域/类型 | `R-V01…` | 数据类型、允许值集合、物理合理区间 | 越界 → `out_of_range`，不裁剪不修正 |
| 同义归一 | `R-S01…` | 物质/指标名归一，显式词典 | 词典外新写法 → `needs_human_review`，不自造词条 |
| 去重判定 | `R-D01…` | 判定键构造与合并建议 | 同键不同值 → `scientific_conflicts`，两条都留 |

**「规则可改」与「须人工确认」的分界**（本题创新点，必须显式写明）：
- 规则可自动执行：确定性映射、显式公式换算、词典内归一、完全相同行的重复录入。
- **必须人工确认**：未知单位、词典外写法、同键科学冲突、上下文疑似不同、区间被截断、越界值。**工具只出建议，不静默改数据。**

## 4. 执行流水线（真实执行，逐步留痕）

### Step 1 字段映射（规得齐）→ `field_mapping.csv`
`{raw_column, standard_field, dtype, allowed_values, basis, rule_id, mapped(YES/NO)}`。
处理同义字段（tensile strength / σ_max）、拆分字段（value+unit 合一）、缺省（NULL 不填 0）、schema 版本差异。
**未映射列单独成表 `unmapped_columns.csv`，原样保留，不强行归并。**

### Step 2 单位与格式标准化（换得准）→ `unit_conversions.csv`
每条 `{rule_id, from_unit, to_unit, formula, precision_rule, applied_rows}`。
- 复合单位（`MPa·m^1/2`、`mg/(cm²·h)`）**逐分量**换算，指数分别处理。
- 数量级前缀 m/µ/n/k/M/G 严格 10^k，`µ` 与 `u` 与 `μ` 三种写法都要识别。
- 区间值 `15–20` → `[low, high]` 保区间，**不取均值冒充点值**；`<0.05` / `>100` 保留不等号语义标 `censored`。
- 精度跟随原值有效数字，**不增位数**。
- 输出表每行同时带 `original_value` / `original_unit` / `standardized_value` / `standardized_unit`。

### Step 3 行级变更日志（追得回）→ `change_log.csv`
每条改动一行：`{row_id, field, original, standardized, rule_id, source_ref, timestamp}`。
**门槛：change_log 行数 == 实际被改值数**，由 `scripts/reconcile.py` 断言；未改的行不进日志。

### Step 4 去重与同义归一（合得对）→ `dedup_suggestions.csv`
运行 `scripts/dedup_context.py`：判定键 = `规范化物质 | 标准指标 | 条件上下文(温度/压力/pH 等，带容差) | source_ref`。
输出 `{group_key, row_ids, verdict, action, reason}`，`verdict` 四值枚举：
- `duplicate_record`：同上下文同来源、值一致 → 建议合并（给保留行依据），**只出建议不删数据**。
- `replicate_experiment`：同物质同指标但实验/条件不同 → **保留全部**，标 replicate 序号。
- `distinct_context`：上下文字段不同 → **禁止合并**，写明差异字段。
- `scientific_conflict`：键相同但换算后数值仍不一致 → **两条都保留**，进人工裁决清单，写明差值与相对偏差。

### Step 5 异常报告（五类齐全）→ `anomalies.csv`
`missing` / `out_of_range` / `conflicts` / `conversion_failed` / `no_source`，每条带 `row_id`、`field`、`value`、`reason`。
另出 `needs_human_review.csv`：工具不敢确认的值单独列，含 `concern` 与建议核对位置。

### Step 6 一致性复检与导出
重跑 `csv_profile.py` 得 `profile_after.json`：目标字段的单位集合唯一、命名变体清零（或显式豁免登记）。
**抽样反算 + 量纲一致性校验**：`scripts/roundtrip_check.py` 从 `standardized_value` 按公式反算回 `original_value`，逐条 PASS/FAIL 写 `roundtrip.csv`。
**关键防呆**：光"公式自洽"不够——`3 mg/cm² → 300 mg/m²` 用 `x*100` 反算能对上，但物理是错的（面积漏平方，应 `x*10000`）。脚本对同量纲长度/面积/体积分母单位独立算出**几何期望因子**，与公式因子不符即判 `DIMENSION_MISMATCH` FAIL。区间值与删失值标 `SKIPPED_NON_POINT` 不做点值反算，命名归一标 `SKIPPED_NON_NUMERIC`。
导出 `cleaned_data.csv`（可直接统计）+ 全部对账表 + `run_log.md` + `scoring_sheet.csv`。

每步把「命令 / 输入 / 输出摘要 / 计数」追加进 `/app/work/run_log.md`。

## 5. 输出契约

result.json 顶层含 case.json `output_contract` **全部字段（原样字段名与嵌套）**，并追加：

```json
{
  "case_id": "<原样读取>",
  "status": "success | partial | failed",
  "raw_snapshot_sha256": "<原始快照哈希，证明未改原始数据>",
  "field_mapping": [{"raw":"...","standard":"...","dtype":"float","basis":"...","rule_id":"R-F01"}],
  "unmapped_columns": [],
  "unit_conversions": [{"rule_id":"R-U01","from":"GPa","to":"MPa","formula":"x*1000","applied_rows":0}],
  "standardized_table": "cleaned_data.csv",
  "dedup_suggestions": [{"group_key":"...","row_ids":[],"verdict":"duplicate_record|replicate_experiment|distinct_context|scientific_conflict","action":"...","reason":"..."}],
  "scientific_conflicts": [{"group_key":"...","row_ids":[],"values":[],"rel_diff":0,"adjudication":"pending_human"}],
  "anomalies": {"missing":[],"out_of_range":[],"conflicts":[],"conversion_failed":[],"no_source":[]},
  "needs_human_review": [{"row_id":0,"field":"...","value":"...","concern":"..."}],
  "change_log_file": "change_log.csv",
  "rule_conflicts": [],
  "deliverables": {"rules":"rules.csv","field_mapping":"field_mapping.csv","change_log":"change_log.csv",
                   "dedup":"dedup_suggestions.csv","anomalies":"anomalies.csv","roundtrip":"roundtrip.csv",
                   "reconciliation":"reconciliation.csv","run_log":"run_log.md"},
  "reconciliation": {"checks":0,"all_pass":true,"change_log_rows":0,"changed_values":0},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

（示意结构，非任何真实案例答案；正式字段以 output_contract 为准。）

## 6. 数字门槛（全部 PASS 才允许 success）

| # | 门槛 | 校验 |
|---|---|---|
| G1 | 原始快照 SHA256 未变 | 运行前后各算一次比对 |
| G2 | change_log 行数 == 被改值数 | `reconcile.py` |
| G3 | 输出行数 == 输入行数（只建议合并，不物理删行） | `reconcile.py` |
| G4 | 目标字段单位集合唯一（或豁免已登记） | `profile_after.json` |
| G5 | 抽样反算全 PASS | `roundtrip.csv` |
| G6 | 每条改动有 rule_id + source_ref | 空值扫描 |
| G7 | 异常五类字段齐全（可为空数组但键必须在） | 结构校验 |
| G8 | `distinct_context` / `scientific_conflict` 组未被合并 | `dedup_suggestions.csv` 交叉检查 |

未过：能修则修；不能修则 `gaps`/`needs_human_review` 显式登记 + status 降 partial。`reconciliation.csv` 保留 FAIL 行。

## 7. 异常处理

| 情况 | 处置 |
|---|---|
| 列名无法映射 | 进 `unmapped_columns`，原样保留该列，不猜 |
| 单位缺失/无法识别 | 标 `unknown_unit` 进待确认，**不默认单位** |
| 区间/删失值 | 保原形式（`[low,high]` / `censored`），不均值化 |
| 同键不同值 | `scientific_conflicts`，两条都留，人工裁决 |
| 上下文疑似不同 | 宁可判 `distinct_context` 不合并，写明存疑字段 |
| 编码错乱/BOM/分隔符异常 | 探测编码后重读，记入 run_log；仍失败标 partial |
| 空表 | `status=failed` + 原因，不造字段 |
| 词典外新写法 | 进待确认，**不自造同义词条** |
| 预算不足 | 优先字段映射 + 单位标准化（影响面最大），其余标未完成 partial |

## 8. 自查清单

1. [ ] output_contract 全字段落实？case_id 原样？快照哈希未变？
2. [ ] 每个改动有 rule_id + row_id + source_ref，可回查原始文献？
3. [ ] 复合单位/前缀/区间/删失值处理正确？原值保留？精度未增位？
4. [ ] 判定键含上下文与来源？`distinct_context` 与 `scientific_conflict` 未被错并？
5. [ ] 重复记录 vs 重复实验区分？合并只出建议未删数据？
6. [ ] 异常五类齐全？不敢确认的值单独成表？
7. [ ] change_log 与 CSV 计数对账 PASS？反算全 PASS？
8. [ ] status 诚实（partial 不冒充 success）？

## 9. 效率约束

- 清洗、计数、反算、去重一律脚本批处理（规则写进脚本可复跑），**不逐行消耗模型请求**。
- 模型请求只用于：词典判断、上下文语义判定、科学冲突初判、抽样验证。
- 先出字段映射 + 单位标准化（最小可用），再补去重与异常报告。
- 同一文件重复读取用缓存摘要。

## 10. 最小调用示例（示意，非正式结果）

输入：`/input/case.json` + 抽取结果 CSV + 来源元数据 + 单位/区域规则。
调用：按 §4 六步执行 → `/app/output/result.json` + `cleaned_data.csv` + 9 张对账表 + run_log.md。
示意片段：`{"case_id":"demo","status":"partial","reconciliation":{"change_log_rows":3,"changed_values":3,"all_pass":true},"dedup_suggestions":[{"verdict":"distinct_context","reason":"温度 300K vs 350K，禁止合并"}]}`

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `csv_profile.py` | `python3 "$SKILL_DIR/scripts/csv_profile.py" data.csv [key_column]` | `profile.json` |
| `dedup_context.py` | `python3 "$SKILL_DIR/scripts/dedup_context.py" cleaned.csv --key substance,metric --context temperature,pressure --source source_ref --value value_std` | `dedup_suggestions.csv` |
| `roundtrip_check.py` | `python3 "$SKILL_DIR/scripts/roundtrip_check.py" change_log.csv` | `roundtrip.csv` |
| `numeric_audit.py` | `python3 "$SKILL_DIR/scripts/numeric_audit.py" docA.txt docB.txt` | `numeric_diff.csv` |
| `reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json` | `reconciliation.csv` |

产物写当前工作目录后移入 `/app/output/`。用法以脚本头部 docstring 为准。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：v2 make_demo 收编实测（2026-12-20，合成演示非正式案例答案）

`scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，包内零二进制）：
真实脏数据 8 行（同义列名/GPa↔MPa/科学计数/区间/删失/未知单位/缺值/
无来源）+ change_log + counts。实测：csv_profile 8 行 7 列；dedup 8 组 +
CROSS 全登记 distinct_context；roundtrip 4 条全 PASS（x*1000 反算闭合）；
reconcile sum(parts)=total PASS（counts 为互斥分类，实测修正过一次假
FAIL）；numeric_audit 3 处单侧如实。最小调用示例随包交付。
