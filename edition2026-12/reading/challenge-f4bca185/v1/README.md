# Literature Data Cleaner — 文献数据清洗与标准化 Skill

## 用途

把一批真实文献抽取记录清洗成「**规得齐、换得准、合得对、追得回**」的标准化数据表。规则库驱动（有编号、有优先级、可增删），原始数据只读，每个改动值沿 `rule_id` → `row_id` → 原始文献可回溯。

本期组织方修订的四条硬约束已逐条落实：**行身份**贯穿全部产物；**不同条件/来源上下文禁止错并**；**字面换算不能替代科学冲突裁决**（同键不同值进人工裁决）；**未知单位有身份**（标 `unknown_unit` 不猜量纲）。

## 触发语句示例

- "这批文献抽取的 CSV 列名和单位乱七八糟，帮我清洗成能直接统计的表，要能查到每个值改了哪条规则。"
- "把这几篇文献的电导率数据统一到 S/m，重复的去掉，但不同温度条件的别合并。"
- "检查一下我的单位换算有没有错，特别是复合单位和面积单位。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract` | 必需 |
| 抽取结果表 CSV/JSON | 待清洗数据，含行身份 | 空表 → `status=failed` |
| 来源元数据 | 文献 + 页/表/行定位 | 无来源行进 `no_source` 异常 |
| 单位/数字区域规则 | 组织方给定，优先级高于内置默认 | 用内置规则并登记 |

## 调用步骤

1. **Step 0**：`ls -R /input/` → 读 `output_contract`（逐字段原样落实）与 `case_id`；建原始只读快照并算 SHA256。
2. 按 SKILL.md §4 六步执行：字段映射 → 单位标准化 → 行级变更日志 → 上下文去重 → 异常报告 → 复检导出。
3. 真实运行脚本（见下表），产物落 `/app/output/`。
4. G1–G8 门槛未过按 §7 处置，status 诚实降 partial。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `csv_profile.py` | `python3 scripts/csv_profile.py data.csv [key_column]` | `profile.json` |
| `dedup_context.py` | `python3 scripts/dedup_context.py cleaned.csv --key substance,metric --context temperature,pressure --source source_ref --value value_std` | `dedup_suggestions.csv`、`dedup_counts.json` |
| `roundtrip_check.py` | `python3 scripts/roundtrip_check.py change_log.csv` | `roundtrip.csv` |
| `numeric_audit.py` | `python3 scripts/numeric_audit.py docA.txt docB.txt` | `numeric_diff.csv` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

全部 UTF-8 Python3 标准库，无第三方依赖。

### 去重判定的四值枚举（本题核心）

| verdict | 含义 | 动作 |
|---|---|---|
| `duplicate_record` | 同键同上下文同来源且值一致 | 建议合并，**只出建议不删行** |
| `replicate_experiment` | 同物质同指标不同实验 | 保留全部，标 replicate |
| `distinct_context` | 温度/压力/来源等上下文不同 | **禁止合并**，写明差异字段 |
| `scientific_conflict` | 键相同但换算后值仍不一致 | 两条都留，**人工裁决** |

### 量纲一致性防呆（实测有效）

`3 mg/cm² → 300 mg/m²` 用公式 `x*100` 反算能对上，但物理错误（面积漏平方，应 `x*10000`）。`roundtrip_check.py` 对同量纲长度/面积/体积单位独立计算**几何期望因子**，与公式因子不符即判 `DIMENSION_MISMATCH` FAIL——堵住「公式自洽但物理错」的假 PASS。

## 输出契约速览

`result.json` = `output_contract` 全部字段（原样）+ `case_id`（原样）+ `raw_snapshot_sha256` + `field_mapping` / `unmapped_columns` / `unit_conversions` / `dedup_suggestions` / `scientific_conflicts` / `anomalies`（五类）/ `needs_human_review` / `rule_conflicts` + `deliverables` / `reconciliation` / `gaps` / `uncertainty_notes`。

随附 `cleaned_data.csv` + 9 张对账表 + `run_log.md` + `scoring_sheet.csv`。

## 数字门槛（G1–G8）

快照哈希未变 / change_log 行数=被改值数 / 输出行数=输入行数 / 目标字段单位集合唯一 / 反算全 PASS / 每改动有 rule_id+source_ref / 异常五类键齐全 / `distinct_context` 与 `scientific_conflict` 未被错并。

## 「规则可改」与「须人工确认」的分界

- **可自动执行**：确定性映射、显式公式换算、词典内归一、完全相同行的重复录入。
- **必须人工确认**：未知单位、词典外写法、同键科学冲突、上下文疑似不同、区间被截断、越界值。工具只出建议，不静默改数据。

## 异常与限制

缺失处保持空缺，**不填 0、不插值、不编造**；未知单位不默认 SI；区间/删失值保原形式不均值化；同键不同值不静默择一；词典外新写法不自造词条。

## 复用说明

`rules.csv` 换成自己领域的规则库、同义词典换成自己的物质表即可复用；`dedup_context.py` 的 `--key/--context/--source` 参数化设计可直接迁移到任何"不能错并"的科研数据合并场景。

## 版本

第 5 期（edition 2026-12）定制版：按本期组织方修订重写工作流，新增 `dedup_context.py`（上下文感知去重）与 `roundtrip_check.py`（反算+量纲防呆）两个本题专用脚本。