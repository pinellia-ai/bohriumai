# methods-stats-reviewer — 研究方法与统计审查 Skill

## 用途

五维审查单（研究设计 / 变量定义 / 统计方法 / 样本量 / 结果报告）+ **真实数值验算**。问题出在哪一段、哪类缺陷、严重程度、依据、怎么改，逐条可交办。

本题的核心增量是 **V1–V8 真实复算，不靠目测显著性**。关键防呆：报告 `p=0.0001` 而复算 `p=0.008`（差 80 倍），虽然"都显著"，仍判 **FAIL 量级失真**——只看显著性方向会放过精确 p 值造假。

判定边界：只对**稿件内可确认**的问题下结论；需原始数据才能确认的 → `needs_review`，不硬判。

## 触发语句示例

- "出一份方法与统计审查单，把能复算的统计量都重算一遍，报告值和复算值并列给我。"
- "这篇做了 6 次比较没说校正，帮我算 Bonferroni 阈值并判严重度。"
- "CI 和效应量对不上，帮我核对中点和半宽是不是算错了。"

## 输入清单

| 输入 | 说明 | 缺失时 |
|---|---|---|
| `/input/case.json` | `case_id`、`output_contract`、稿件（方法/结果段）、审查重点 | 必需 |
| `reports.csv` | 列 `item_id,locator,test,n1,n2,mean1,mean2,sd1,sd2,stat,df,p_reported,ci_low,ci_high,effect_reported,effect_type,comparisons,alpha` | 相应验算标 SKIPPED 并说明缺什么 |
| `design.json`（可选） | `planned_n / actual_n / dropout / dropout_handling / power_basis / data_structure / paired / repeated_measures / repeated_method / test_used / multiple_comparison_correction` | V7/V8 受限，登记 |

## 调用步骤

1. **Step 0**：`ls /input/` → 读 `case.json` 的 `output_contract`（逐字段原样落实）与 `case_id`；判定哪些项稿件内可确认。
2. 五维逐条审查（D1 设计 / D2 变量 / D3 统计方法 / D4 样本量 / D5 结果报告）。
3. 把稿件报告的统计量落成 `reports.csv` + `design.json`，真实运行 `stats_recheck.py`。
4. `reconcile.py` 断言 **PASS + WARN + FAIL + SKIPPED = 总检查数**。
5. 按 SKILL.md §4 汇总 `result.json`，**数值不自洽类必须同时给"报告值 / 复算值 / 相对误差"三个数**。

## 捆绑脚本（已本地实测跑通）

| 脚本 | 用法 | 产物 | 退出码 |
|---|---|---|---|
| `stats_recheck.py` | `python3 scripts/stats_recheck.py reports.csv [--design design.json]` | `recheck.csv`、`design_audit.csv`、`stats_summary.json`、`counts.json` | **存在 FAIL → 1** |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` | 有 FAIL → 1 |

全部 UTF-8 Python3 标准库，无第三方依赖。

### V1–V8 验算清单

| 验算 | 做什么 | 判级 |
|---|---|---|
| V1 | 由 mean/sd/n **重算 t 统计量**（自动识别 Welch / 合并方差口径），与报告值比对 | 超容差 FAIL |
| V2 | 重算自由度（Welch–Satterthwaite 或 n1+n2−2） | 不符 FAIL |
| V3 | 由 t 与 df **精确计算双侧 p**，核对报告的精确 p | **量级失真 >5 倍 FAIL**；方向一致但超容差 WARN；方向相反 FAIL |
| V4 | 核对 CI **中点是否等于效应差值**、**半宽是否等于 t_crit×SE** | 任一不符 FAIL |
| V5 | 重算 Cohen's d = (m1−m2)/pooled_sd | 不符 FAIL |
| V6 | 多重比较 k>1 且未声明校正 → FAIL，并给出 **Bonferroni 阈值 α/k** | FAIL |
| V7 | 计划样本量 vs 实际入组、失访率与处理声明、功效依据（效应量/α/power） | 缺依据 FAIL |
| V8 | 方法-数据匹配：配对数据用独立检验、重复测量未用相应模型、二分类/计数/有序数据用 t 检验 | FAIL |

无法计算的项标 `SKIPPED` 并写明缺什么（如配对设计需原始配对差值），**不编造复算值**。

### 数值实现（纯标准库，不依赖第三方也不口算）

双侧 t 分布 p 值用**不完全 Beta 连分数**（`math` 标准库）：

```python
def t_two_sided_p(t, df):
    return betainc(df / 2.0, 0.5, df / (df + t * t))
```

临界 t 用二分求解（200 次迭代）。

## 本地实测行为（演示数据，非正式案例答案）

- **精度校验**：自实现 t 分布 p 值与 scipy 对照，误差 **~1e-16**。
- **临界值校验**：`t_crit(df=10) = 2.2281`、`t_crit(df=4) = 2.7764`，与教科书值一致。
- **缺陷检出**：CI 中点错位、多重比较未校正（给出 α/k）、**p 值量级失真 80 倍**（报告 0.0001 vs 复算 0.008）全部判 FAIL，未因"都显著"被放过。
- 检查数对账 **ALL PASS**。

## 输出契约速览

`result.json` = case.json `output_contract` 全部字段（原样）+ `case_id`（原样）+ `findings`（逐条 `{issue_id, dimension, loc, defect, severity, quote, basis, suggestion}`）+ `per_dimension`（五维覆盖状态）+ `recheck`（逐项 报告值/复算值/相对误差）+ `needs_review` + `stats`（critical/major/minor 计数）+ `reconciliation` + `gaps/uncertainty_notes/changes`。

`defect` 枚举：`design_flaw` / `reporting_missing` / `method_misuse` / `vague` / `numeric_inconsistent`。

## 异常速查

| 情况 | 处置 |
|---|---|
| 统计细节稿件未报告 | 判**报告缺失**类缺陷（不是推断错误） |
| 需原始数据判断 | `needs_review`，不硬下结论 |
| 某项无法复算 | 标 `SKIPPED` + 写明缺什么，不编造复算值 |
| 存在 FAIL | 退出码 1，数值不自洽类优先落盘 |
| 预算不足 | D1/D3（设计 + 统计方法）优先 |
| contract 与本文件冲突 | **以 case.json `output_contract` 为准** |

## 边界声明

以稿件与材料为事实依据，**不编造数据、统计量与软件状态**；复算值全部由脚本产出，不手算、不凭印象判显著性。

## 复用说明

`reports.csv` 换成自己稿件的统计量即可复用。纯标准库 t 分布实现（不完全 Beta 连分数 + 二分临界值）可独立用于无 scipy 环境的统计校验；V1–V8 框架可扩展到方差分析、回归系数等其他检验的复算。

## 版本

第 5 期（edition 2026-12）精修版：在 v4 定制工作流基础上**新增本题专属 `stats_recheck.py`**（V1–V8 真实验算 + 纯标准库精确 t 分布 + p 值量级失真防呆），把原先描述性的"统计审查"改为脚本真实复算、报告值与复算值并列的可核对表。自查清单见 SKILL.md §6（9 条）。