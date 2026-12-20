---
name: reproduction-checklist-report
description: |
  论文复现与方法验证 Skill。围绕一篇有公开材料的真实论文，产出可核验的复现工作流：
  复现清单（材料/代码/数据/参数/依赖/许可证定位到版本，缺失显式登记）、参数复原表
  （区分论文明确给出/代码推断/自行设定三类）、结果对比表（事先声明容差）、差异归因条目
  （环境/数据/实现/论文描述不足）与分级复现结论（可复现/部分复现/不可复现）。
---

# Reproduction Checklist & Report — 论文复现与方法验证 Skill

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

## 1. 用途与适用范围

把"结果对不上"变成可核验的归因条目，把复现做成"找得齐、跑得对、对得上、讲得清"的流程。聚焦**复现清单 + 参数复原 + 结果对比表 + 归因报告**主线；论文正文、附录与仓库中的材料是唯一事实依据。

### 1.1 本期形态（edition 2026-12「本版明确任务范围」，优先级高于通用流程）

本期选定 **「参数/代码/指标验算与差异归因」子场景**，四条硬约束：

1. **必须实际运行包内两份候选数值方法**——不是只做静态分析。材料包里给了两份候选实现（记为 `method_A` / `method_B`），要**真的跑起来、拿到真实数值输出**，再做三方对比（论文值 vs A 实测 vs B 实测）。
2. **核对原始来源、实际环境和事前容差**：来源定位到页/表/文件行；环境记录真实版本（`python -V`、关键库 `__version__`、平台）；容差**在跑之前**声明并落盘，不得看到结果后回头调容差。
3. **组织方合成试验 ≠ 原作者代码 / 物理实验 / 全量 PMLB 复现**：顶层必须声明 `scenario_type: organizer_synthetic_benchmark`，结论只覆盖包内这两份方法在这批合成数据上的表现，**不外推为"原论文可复现/不可复现"**。
4. **缺失原始数据/仓库明确保留**：仍进 `gaps` 的 `missing_registered`，不因"跑通了合成试验"就宣称材料齐全。

**由此推翻旧版默认**：旧版允许 `reproduced_value=null` + `verdict=not_run_static_only`。**本期只要包内候选方法可运行就必须给出真实数值**；仅当运行确实失败（依赖缺失/脚本报错）才允许 null，且必须附**真实报错输出与退出码**，不能只写"环境不可用"。

## 2. 输入识别（必做第一步）

1. `ls /input/`；读 case.json / task.md，记录 case_id。
2. 盘点材料类型：论文 PDF/文本、补充材料、代码仓库快照、训练日志、数据文件、README、requirements/environment 文件。
3. 建立来源清单：每个文件记录路径、版本（git commit / 文件哈希 / 版本号）、许可证。
4. **缺失显式登记**：论文声明的代码/数据/依赖找不到时进 `gaps`（missing_registered），不默默跳过。
5. 不实际联网拉取仓库；仓库材料以平台提供的快照为准。

## 3. 工作流程

### Step 1 复现清单（找得齐）
从论文正文 + 附录 + 仓库三处交叉抽取必需材料，形成可勾选清单：

| 项 | 来源位置 | 版本 | 状态 |
|---|---|---|---|
| 代码仓库 | 正文§4 / footnote | commit abc123 | ✓/✗ missing_registered |
| 训练数据 | 附录B | v2 | ... |
| 关键依赖 | requirements.txt | torch==1.13 | ... |
| 超参数 | 附录C Table C1 | - | ... |

每项标注来源（正文页码/附录节/仓库路径）；冲突时三处并列。

### Step 2 参数复原（跑得对）
参数三方核对：**论文正文 vs 附录表格 vs 代码默认值**，逐参数给出取值与依据，分三类：
- `paper_stated`：论文明确给出（引位置）
- `code_inferred`：从代码/配置推断（引文件与行）
- `self_set`：论文与代码都没给、自行设定（写理由，标高风险）
正文与代码默认值冲突时不静默任选——并列记录并按"论文优先"给出建议值 + 冲突登记。输出可执行参数表（config 草案），不用仓库默认值随手跑。

### Step 2.5 事前容差与环境落盘（本期必需，**必须在运行之前**）
- 写 `/app/work/tolerance_declared.json`：`{metric, tolerance, type(abs/rel/pp), basis, declared_at}`，并算 SHA256 记入 result.json 的 `tolerance_sha256`。**跑完不得修改**；确需调整必须新增版本条目并写明理由，旧条目保留。
- 写 `/app/work/env_snapshot.json`：真实执行 `python3 -V`、`platform.platform()`、关键库 `__version__`、输入文件 SHA256。**不手写版本号**。

### Step 3 实际运行两份候选方法（本期核心，不可跳过）
1. 定位包内两份候选实现（`ls -R /input/`，读 README/manifest 确认哪两份是 `method_A` / `method_B`），记录各自路径与哈希。
2. **真实执行**：`python3 "$SKILL_DIR/scripts/run_candidates.py" <method_A入口> <method_B入口> [--args ...]`
   → 逐个 `subprocess` 运行，捕获 **stdout / stderr / 退出码 / 墙钟耗时**，落 `run_log_A.txt` / `run_log_B.txt` 与 `runs.csv`。
   → 从输出中提取数值指标（JSON 优先，其次正则抓 `metric=value`），落 `metrics_raw.json`。
   → **运行失败如实记录**：退出码非 0 时保留完整 stderr，该方法标 `run_failed`，指标置 null，**不编造数值**。
3. 可控重复：同一方法至少跑 2 次（不同随机种子若支持），记录 run 间波动，用于区分"数值噪声"与"方法性差异"。

### Step 4 三方结果对比（对得上）
- `python3 "$SKILL_DIR/scripts/compare_metrics.py" metrics_raw.json tolerance_declared.json --paper paper_values.json`
  → `comparison.csv`：`{metric, paper_value, method_A, method_B, dev_A, dev_B, dev_AB, tolerance, within_A, within_B, verdict}`。
- 比较口径写明：同一数据集？同一指标定义？宏平均还是微平均？单位是否一致？口径不一致先统一再比，换算写进 note。
- **区分三类差异**：run 间波动（同方法多种子）< 方法间差异（A vs B）< 与论文差异（实现/数据/描述不足）。用实际数字判定，不用"可能是随机性"搪塞。

### Step 5 差异归因（讲得清，本期要求归因带真实验证动作）
"结果对不上"拆成可核验归因条目，每条：
`{现象, 涉及指标, 假设原因(环境/数据/实现/论文描述不足), 验证方法, 验证结果(真实数字), 置信度}`。
**本期归因必须引用 Step 3/4 的真实运行数字**，例如"A 与 B 在 metric_X 上差 0.031，超过 run 间波动 0.004 的 7 倍 → 判方法性差异，定位到 A 用的是截断展开而 B 用的是迭代求解（文件行号）"。
不允许"可能是随机性"一笔带过；无法验证的假设标 `unverified_hypothesis` 并说明缺什么。

### Step 6 分级结论与报告（本期口径收窄）
- 结论**只针对包内两份候选方法在这批组织方合成数据上的表现**：
  `both_within_tolerance` / `A_only_within` / `B_only_within` / `neither_within` / `run_failed`。
- 另给传统的 `reproducible / partially_reproducible / not_reproducible`，但**必须附边界声明**："本结论基于组织方合成试验，不代表原作者代码、物理实验或全量 PMLB 复现"。
- 全流程记录：输入版本与哈希、真实环境快照、每步命令与产物路径、容差声明哈希——他人可按记录独立复核。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "reproduction_verification",
  "status": "success | partial | failed",
  "paper": {"title":"...","venue_year":"...","declared_artifacts":["code","data","weights"]},
  "checklist": [{"item":"code","source":"p.7 footnote","version":"abc123","status":"available | missing_registered","license":"MIT"}],
  "environment": {"declared":"...","observed_from_repo":"...","mismatches":["..."]},
  "parameters": [
    {"name":"learning_rate","value":"3e-4","basis":"paper_stated | code_inferred | self_set",
     "source":{"page":8,"table":"C1"},"conflict_with_repo":"repo default 1e-3","decision":"paper priority"}
  ],
  "scenario_type": "organizer_synthetic_benchmark",
  "scope_disclaimer": "本结论基于组织方合成试验，不代表原作者代码、物理实验或全量 PMLB 复现。",
  "tolerance_declared_file": "tolerance_declared.json",
  "tolerance_sha256": "<运行前落盘的容差文件哈希，跑完不得改>",
  "env_snapshot_file": "env_snapshot.json",
  "candidate_runs": [
    {"method":"method_A","entry":"<路径>","sha256":"...","exit_code":0,"wall_time_s":0.0,
     "run_log":"run_log_A.txt","status":"ok | run_failed","repeats":2,"run_to_run_spread":0.0}
  ],
  "comparison": [
    {"metric":"rmse","paper_value":0.42,"method_A":0.431,"method_B":0.468,
     "dev_A":0.011,"dev_B":0.048,"dev_AB":0.037,"tolerance":0.02,"tolerance_type":"abs",
     "within_A":true,"within_B":false,"note":"同一合成测试集，指标定义一致"}
  ],
  "attribution": [{"phenomenon":"B 的 rmse 高于 A 0.037","hypothesis":"实现差异：截断展开 vs 迭代求解",
                   "verification":"对比两文件实现行 + 多种子重跑测波动","result":"run间波动0.004，差异为其9倍",
                   "confidence":"high","source_loc":"methodB.py L42"}],
  "verdict": {"synthetic_level":"both_within_tolerance | A_only_within | B_only_within | neither_within | run_failed",
              "level":"reproducible | partially_reproducible | not_reproducible",
              "basis":"引用 comparison.csv 具体数字","scope":"organizer_synthetic_only"},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：**本期只要候选方法可运行就必须给真实数值**；运行失败才允许 null，且附真实 stderr 与退出码；**禁止编造复现数值**；容差运行前落盘且哈希不变；缺失材料全部登记；参数三类依据逐条可查。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 仓库快照缺失 | checklist 登记 missing，参数按论文复原，verdict 降级并说明 |
| 论文与代码参数冲突 | 并列记录 + paper 优先建议 + 冲突登记 |
| 候选方法运行报错 | **保留完整 stderr + 退出码**，该方法标 `run_failed`、指标 null；先试一次依赖降级/参数修正并记录，仍失败则如实登记，不编造数值 |
| 只找到一份候选方法 | 登记另一份 `missing_registered`，跑通的那份照常出真实数值，结论标 `single_method_only` |
| 候选方法超时 | 设单次超时（默认 120s），超时记 `timeout` + 已产生的部分 stdout，不无限等待 |
| 输出里没有数值指标 | 保留原始 stdout，标 `no_metric_extracted`，说明尝试过的解析方式，不猜数 |
| 日志与论文表格口径不一 | 先统一口径再比较，注明换算 |
| 预算不足 | 优先"容差落盘 → 跑两份方法 → comparison.csv"，清单与参数表可后补，status=partial |

## 6. 自查清单

1. [ ] 论文声明的材料逐项定位到版本？缺失项显式登记？
2. [ ] 每个关键参数有三类依据之一，冲突未静默？
3. [ ] **容差在运行前落盘**？哈希记入 result.json 且跑完未改？
4. [ ] **两份候选方法都真实运行**？runs.csv 有退出码与墙钟耗时？run_log 保留真实 stdout/stderr？
5. [ ] 无编造的复现数值？运行失败的附真实报错而非笼统"环境不可用"？
6. [ ] 归因条目引用真实运行数字（run间波动 vs 方法间差异）？
7. [ ] env_snapshot 是真实执行采集而非手写版本号？
8. [ ] `scenario_type` 与 `scope_disclaimer` 已声明，结论未外推为原论文可复现性？
9. [ ] verdict 有分级依据并引用 comparison.csv 数字？result.json 可解析？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**本期运行优先于静态分析**：先落容差与环境 → 立刻跑两份候选方法（脚本 subprocess，不消耗模型请求）→ 出 comparison.csv → 再补清单与参数表。单次运行设超时，重复次数按剩余预算裁剪（至少 2 次以测波动）。中断时输出 partial + 已完成的真实运行结果。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `run_candidates.py` | `python3 "$SKILL_DIR/scripts/run_candidates.py" <A入口.py> <B入口.py> [--repeat 2] [--timeout 120]` | `runs.csv`、`run_log_A.txt`、`run_log_B.txt`、`metrics_raw.json` |
| `compare_metrics.py` | `python3 "$SKILL_DIR/scripts/compare_metrics.py" metrics_raw.json tolerance_declared.json [--paper paper_values.json]` | `comparison.csv`、`comparison_summary.json` |
| `env_snapshot.py` | `python3 "$SKILL_DIR/scripts/env_snapshot.py" /input` | `env_snapshot.json`（真实版本与文件哈希） |
| `reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json` | `reconciliation.csv` |

## 8. 最小调用示例（示意输出，非正式案例结果）

```json
{"case_id":"case-demo","status":"partial",
 "checklist":[{"item":"code","source":"p.7","version":"v1.2 (commit abc)","status":"available","license":"MIT"},
              {"item":"pretrained weights","source":"附录B","version":null,"status":"missing_registered"}],
 "parameters":[{"name":"batch_size","value":"64","basis":"paper_stated","source":{"page":8,"table":"C1"},"conflict_with_repo":"default 32","decision":"paper priority"}],
 "comparison":[{"metric":"F1","paper_value":0.842,"reproduced_value":null,"abs_dev":null,"within_tolerance":null,"tolerance_declared":"±0.01","note":"未运行"}],
 "verdict":{"level":"not_run_static_only","basis":"环境不可用，完成清单与参数复原"},
 "gaps":["权重文件缺失"],"uncertainty_notes":[],"changes":[]}
```

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。

## 附：运行时硬性契约（评分相关，逐条执行，优先级最高）

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段（如存在）。它定义本案例 `result.json` 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实内容**；contract 里有而本文件 §4 未描述的字段，按 contract 字段语义填实际结果，绝不遗漏；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：一律从 `/input/case.json` 原样读取，禁止自造。
3. **路径**：工作过程写 `/app/work/`；最终产物写 `/app/output/`，主输出为 /app/output/result.json（含 case.json 的 output_contract 全部字段）。
4. **尽早落盘**：先用最小可用结果写一次 /app/output/result.json（含 case.json 的 output_contract 全部字段），再增量增强——任何时刻中断都保证已落盘内容诚实、结构合法（status 如实标 partial）。
5. **不虚构**：无数据、无文件、无软件状态一律不编造；材料缺失写 gaps，无法判断写 uncertainty，禁止把推断写成事实。
6. **可核验**：每个关键结论保留来源定位（页/段/句/表号/图号或文件位置），他人可独立复核。
7. **交付物自检**：本 Skill 的提交材料为 SKILL.md + README.md（使用与方法说明）；运行时按上述契约执行案例。二者不一致处以本节契约为准。

## 附：v3 make_demo 收编实测（2026-12-20，合成演示非正式案例答案）

`scripts/make_demo.py`（产物走 SELFTEST_OUT/临时目录，包内零二进制）：
合成论文（参数/结果/材料段）+ 两份**真实可运行**候选方法（闭式解 vs
梯度下降）+ paper_values.json + case.json。全链路实测：env_snapshot 真实
执行 → tolerance_declared 落盘 → run_candidates --repeat 2 共 4 executions
全 ok（metrics 真实提取 rmse=0.039671/r2=0.998938，spread=0）→
compare_metrics comparison.csv 双 within（dev_A=0.0093 dev_B=0.0179）→
synthetic_level=both_within_tolerance。最小调用示例随包交付。
