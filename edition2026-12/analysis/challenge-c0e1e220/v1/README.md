# stats-provenance-recompute-audit — 统计分析与结果解读（出处与复算审计版）

波尔产品周赛第 5 期 `challenge-c0e1e220`（analysis 赛道）参赛作品。
基线为第 4 期 63.33 分版（SKILL.md、零专属脚本）；本版按本期组织方修订口径逐题重做。

## 用途

从脏表到"能写进报告"的统计结论：数据身份核验 → 清洗对账 → 假设先于检验 → 设计匹配 →
效应量+CI → 多重比较校正 → 克制解读 → **独立复算**。
核心立场：题面点名的统计误用（缺失当 0、三组塞两样本 t、非正态小样本套参数、只有 p 没有效应量、
p=0.04 写成"证明有效"、多重比较未校正、相关写因果）全部做成**可执行拦截项**。

## 本期输入口径（组织方修订，硬约束）

- **完整带出处的 UCI 快照**：Concrete(1030) / Iris(150，**显式 bezdek 来源变体**) / Wine(178) + **真实 SQLite 数据库**。
- 旧"重复三行占位"群体已被取代；原论文案例与旧基线**不得重贴标签冒充本新数据集版本**。
- **不声称 Lin 批准了新案例**（脚本正则拦截 "Lin approved/批准/认可"）。
- 原任务与 16 项评分口径不变。先读数据字典/字段语义/单位约束，口径不明主动登记不硬算。

## 触发语句

「统计分析/描述统计/推断统计/效应量/置信区间」「两组差异有没有/有多大/多确定」
「数据清洗缺失异常重复」「检验方法选择/正态性方差齐性」「SQLite 数据查询分析」等。

## 文件清单

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 运行契约 + 输入口径 + 七类情形对策表 + 7 步流水线 + 8 条数字门槛 + 15 行异常表 + 10 项自查 |
| `scripts/dataset_provenance_audit.py` | 行数身份/出处 attribution/Iris bezdek 变体/Lin approved 拦截/SQLite PRAGMA schema/字段单位口径/清洗对账（缺失当 0 拦截），4 断言 |
| `scripts/stats_method_audit.py` | 假设先于检验/设计方法匹配（三组/配对/非正态小样本）/效应量 CI 必报/CI 与检验一致/多重比较校正/解读 overclaim 与因果拦截/复跑要素，7 断言 |
| `scripts/recompute_verify.py` | 纯标准库独立重算：描述统计 n/mean/std/median/min/max、Welch t（Welch–Satterthwaite df）、ANOVA F、Cohen's d，对照自报偏差>1e-6 FAIL，3 断言 |

纯 Python3 标准库（statistics/sqlite3/csv/math），无 scipy/numpy 依赖，无网络调用。

## 契约速览（result.json 追加字段）

```json
{
  "case_id": "<原样>", "status": "success|partial|failed",
  "datasets": [{"dataset_id": "iris", "rows": 150, "source": "UCI Iris (bezdek)", "format": "sqlite"}],
  "tests": [{"test_id": "t1", "test": "one-way ANOVA", "stat": {"F": 8801.39},
             "effect": {"type": "eta_squared", "value": 0.92, "ci": [0.85,0.95]},
             "recomputed": {"F": 8801.39, "match": true}}],
  "reconciliation": {"checks": 14, "all_pass": true},
  "reproducibility": {"random_seed": 42, "env_versions": "python3 stdlib", "code_path": "analysis.py"},
  "gaps": [], "uncertainty_notes": []
}
```

正式字段以 `/input/case.json` 的 `output_contract` 为准，逐字段原样落实。

## 关键判据（创新点）

1. **行数身份核验**：SQLite `SELECT COUNT(*)` 真实计数 == 声明口径（1030/150/178）；
   旧三行占位冒充 ⇒ row_count_mismatch FAIL。
2. **出处与变体**：Iris 须显式 bezdek；"Lin approved" 正则拦截（修订段明令不得声称）。
3. **缺失当 0 拦截**：cleaning.missing.action=fill_zero ⇒ FAIL；删除数量必报（raw-removed=clean 对账）。
4. **设计方法匹配**：groups>=3 用 two-sample t ⇒ FAIL；配对用独立检验 ⇒ FAIL；
   非正态小样本(n<30)用参数 ⇒ FAIL（大样本非正态 ⇒ recovery 注明 CLT 可辩护）。
5. **效应量+CI 必报**：只有 p ⇒ FAIL；CI 与检验结论一致（显著不含 null，不显著含 null）。
6. **多重比较**：tests>=2 未校正 ⇒ FAIL。
7. **解读 overclaim 拦截**："证明有效/证实因果/prove effective" ⇒ FAIL；相关写因果 ⇒ FAIL；
   边界 p 写明确结论 ⇒ FAIL；三层（magnitude/certainty/boundary）缺一 ⇒ FAIL。
8. **独立复算**：纯标准库从真实数据重算 Welch t/ANOVA F/Cohen's d，不信自报；
   偏差>1e-6 ⇒ FAIL。换机器无包版本依赖（stdlib）。

## 异常与退出码

| 退出码 | 含义 |
|---|---|
| 0 | 全部断言通过 |
| 1 | 有阻断项 / 空输入（empty_input 不得报 ALL PASS） |
| 2 | 输入不可用（文件缺失/JSON 损坏/SQLite 表不存在） |
| 3 | 能力不可用（依赖缺失，降级登记） |

行数不符/单位不明/numeric 实为 TEXT/缺失/异常/重复/非正态/方差不齐/多重比较/边界 p/
相关设计/包版本/预算不足等 15 类处置见 SKILL.md §6。

## 实测记录（演示数据，示意非正式案例答案）

演示：真实 SQLite iris_demo.db（150 行 3 品种各 50，bezdek 变体口径，random.seed(42) 固定）
+ Concrete 1030 行 CSV + Wine 178 行 CSV（行数符合口径，测量值为示意）。

| 测试 | 结果 |
|---|---|
| 出处审计正例 | datasets=3，4 断言全 PASS（行数 150/1030/178 真实计数一致，Iris bezdek，无 Lin approved） |
| 方法审计正例 | tests=2 assumptions=3 interps=1，7 断言全 PASS（ANOVA+Welch，效应量 CI，Holm 校正，三层解读） |
| 复算正例 | groups=3 tests=2，3 断言全 PASS；**ANOVA F=8801.3879、Welch t=-95.1104 df=95.49 d=-19.0221 真实重算与自报一致** |
| 坏例出处 | 旧三行占位冒充（expected_rows=3!=150 + row_count_mismatch）、Iris 无 bezdek、Lin approved、缺失 fill_zero ⇒ 全检出退出 1 |
| 坏例方法 | 三组塞 two-sample t、非正态 n=12 套参数、只有 p 无效应量、未校正、CI 排除 null 但不显著、"证明有效"+相关写因果、三层缺失、复跑要素全缺 ⇒ 全检出 |
| 坏例复算 | 自报 mean=9.99 vs 实际 1.45012、自报 t=99.0 vs 实际 -95.1104 ⇒ mismatch 检出 |
| 空输入 | manifest_empty/analysis_empty 退出 1 不报 ALL PASS |
| 坏输入 | 缺失 reported.json 退出 2 |
| 可复现 | PYTHONHASHSEED=1 vs 999（每轮重新生成演示，seed=42 固定）：14 产物 SHA256 完全一致 |

## 开发中修出的缺陷（真实记录）

1. **跨种子验证 cwd 陷阱**：make_demo.py 用 shutil.rmtree 重建 demo/，若从 demo/ 内跑验证脚本，
   abspath 依赖的 cwd 被删 ⇒ FileNotFoundError；改从稳定父目录跑（cwd=BASE）。
   这是验证驱动器的路径缺陷，非审计器缺陷，但同样破坏可复现证据链。
2. 演示数据金标准取自真实 SQLite 重算（非手填），确保 reported 正例与复算器同源一致；
   坏例故意改 mean/t 触发 mismatch，验证复算器真实独立计算而非抄自报。

## 复用方式

1. 换数据：准备真实 SQLite/CSV + manifest.json（dataset_id/name/expected_rows/source/variant/
   file/format/table/data_dictionary/cleaning）。
2. analysis.json（assumption_checks/tests/interpretation/reproducibility）按契约填写。
3. reported.json（descriptive/tests）供复算对照；复算器从真实数据独立重算。
4. 三器命令行见各脚本 docstring；`--out` 指定产物目录；CSV 可进 Excel/pandas 复核。

## 边界与不适用

- 不负责实验方案设计、样本量估算、论文写作（题面明确排除，不重复计入）。
- 不联网；数据以平台真实文件为准，不按旧学科标签补造。
- 复算覆盖描述统计/Welch/ANOVA/Cohen's d；其他检验（混合模型/生存分析等）不在本包复算范围，
  须登记为需人工核验，不虚构复算结果。
- 演示数据测量值为示意（random.seed 固定），行数/出处/变体口径按修订段登记；
  正式案例以平台提供的真实 UCI 快照与 SQLite 为准。
