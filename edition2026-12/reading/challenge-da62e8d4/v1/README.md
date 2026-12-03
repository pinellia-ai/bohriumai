# Reproduction Checklist & Report — 论文复现与方法验证 Skill

> 波尔产品周赛第 5 期（edition 2026-12）· review 赛道 · 本期定制版

## 1. 这是什么

把"结果对不上"变成可核验的归因条目：**找得齐**（复现清单）→ **跑得对**（参数复原 + 真实运行）→ **对得上**（事前容差三方对比）→ **讲得清**（带真实数字的差异归因）。

**本期形态**：选定「参数/代码/指标验算与差异归因」子场景，**必须实际运行包内两份候选数值方法**（`method_A` / `method_B`），拿到真实数值后做三方对比（论文值 vs A 实测 vs B 实测）。

**这推翻了旧版默认**：旧版允许 `reproduced_value=null` + `not_run_static_only`。本期只要方法可运行就必须给真实数值；只有运行确实失败才允许 null，且必须附**真实 stderr 与退出码**。

## 2. 快速调用

- 触发："包里这两份数值方法哪份能复现论文指标？先声明容差再跑，把差异归因讲清楚。"
- 输入：`/input/case.json`（`case_id`、`output_contract`）+ 论文材料 + 两份候选实现 + 合成数据。
- 输出：`/app/output/result.json`（字段以 `output_contract` 为最高优先）+ `runs.csv` + `comparison.csv` + 真实运行日志 + 环境快照。

评测：安装后由官方 DeepSeek Harness 在 3 个固定案例运行（64 请求 / 900 秒 / 16384 token），与基础 Agent 对照。本包不含预制答案。

## 3. 工作流

1. **复现清单**：论文正文 + 附录 + 仓库三处交叉抽取，定位到版本与许可证；缺失进 `missing_registered`。
2. **参数复原**：`paper_stated` / `code_inferred` / `self_set` 三类依据；冲突并列记录 + 论文优先建议，不静默任选。
3. **事前容差与环境落盘**（必须在运行之前）：`tolerance_declared.json` 算 SHA256 记入结果，**跑完不得改**；`env_snapshot.json` 真实采集版本。
4. **真实运行两份候选方法**：subprocess 执行，捕获 stdout/stderr/退出码/墙钟耗时，至少重复 2 次测 run 间波动。
5. **三方对比**：逐指标给 `dev_A` / `dev_B` / `dev_AB_max` 与容差判定。
6. **差异归因**：必须引用真实运行数字，区分 run 间波动 / 方法间差异 / 与论文差异。
7. **分级结论**：`both_within_tolerance` / `A_only_within` / `B_only_within` / `neither_within` / `run_failed`。

## 4. 捆绑脚本（已端到端实测跑通）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `env_snapshot.py` | `python3 scripts/env_snapshot.py /input` | `env_snapshot.json`（真实 Python/平台/库版本 + 文件 SHA256） |
| `run_candidates.py` | `python3 scripts/run_candidates.py A.py B.py [--repeat 2] [--timeout 120]` | `runs.csv`、`run_log_method_A.txt`、`run_log_method_B.txt`、`metrics_raw.json` |
| `compare_metrics.py` | `python3 scripts/compare_metrics.py metrics_raw.json tolerance_declared.json [--paper paper_values.json]` | `comparison.csv`、`comparison_summary.json` |
| `reconcile.py` | `python3 scripts/reconcile.py counts.json` | `reconciliation.csv` |

全部 UTF-8 Python3 标准库。指标提取优先解析 stdout 中的 JSON 数值键，其次正则抓 `metric=value`。

### 实测行为（本地演示，非正式案例结果）

- 两份方法（迭代求解 vs 截断连分数）各跑 2 次 → 抓到 B 的 `abs_error=2.12e-6` 超事前容差 `1e-6`，判 `method_A_only_within`；A 全部在容差内。
- 故意让一份方法抛异常 → `status=run_failed`，**完整 traceback 保留在 run_log**，指标为空，**未编造任何数值**。
- 方法间差异 > 3× run 间波动时自动标 `methodological_difference`；波动为 0 时提示需重复运行确认，不冒充已验证。

## 5. 契约速览

`result.json` = `output_contract` 全部字段（原样）+ `case_id`（原样）+ `scenario_type: organizer_synthetic_benchmark` + `scope_disclaimer` + `checklist` / `parameters` / `tolerance_sha256` / `env_snapshot_file` / `candidate_runs` / `comparison` / `attribution` / `verdict`（含 `synthetic_level` 与 `scope`）/ `gaps` / `uncertainty_notes`。

`status ∈ success|partial|failed`；partial 时已完成部分完整可交；**不编造**。

## 6. 异常速查

| 情况 | 处置 |
|---|---|
| 候选方法运行报错 | 保留完整 stderr + 退出码，标 `run_failed`、指标 null；试一次依赖降级并记录，仍失败如实登记 |
| 只找到一份候选方法 | 另一份 `missing_registered`，跑通的照常出真实数值，结论标 `single_method_only` |
| 候选方法超时 | 默认 120s 超时，记 `timeout` + 部分 stdout，不无限等待 |
| 输出无数值指标 | 保留原始 stdout，标 `no_metric_extracted`，说明尝试过的解析方式 |
| 仓库快照缺失 | checklist 登记 missing，参数按论文复原，结论降级 |
| 论文与代码参数冲突 | 并列记录 + 论文优先建议 + 冲突登记 |
| 口径不一致 | 先统一再比较，换算写进 note |
| 预算不足 | 优先「容差落盘 → 跑两份方法 → comparison.csv」，清单可后补 |
| contract 与本文件冲突 | 以 `case.json` 的 `output_contract` 为准 |

## 7. 边界与声明

**本结论基于组织方合成试验，不代表原作者代码、物理实验或全量 PMLB 复现。** 不联网拉取仓库，仓库材料以平台快照为准；缺失原始数据/仓库明确保留在 `gaps`，不因跑通合成试验就宣称材料齐全。

## 8. 复用与版本

`run_candidates.py` + `compare_metrics.py` 可迁移到任何"多实现对比 + 事前容差判定"场景（算法选型、数值库比选、回归验证）。`env_snapshot.py` 可独立用于任何需要可复现环境记录的任务。

第 5 期定制：新增 §1.1 本期形态（实际运行两份候选方法）、Step 2.5 事前容差与环境落盘、Step 3 真实运行、Step 4 三方对比，捆绑 4 个脚本（其中 3 个为本题专属新写）。自查清单见 SKILL.md §6（9 条）。