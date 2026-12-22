---
name: stats-provenance-recompute-audit
description: |
  统计分析与结果解读（本期修订口径：完整带出处的 UCI Concrete(1030)/Iris(150,显式 bezdek 变体)/
  Wine(178) 快照 + 真实 SQLite 数据库；旧三行占位已被取代，不得重贴标签冒充，不声称 Lin 批准）。
  捆绑三个可运行审计脚本：数据集身份与 SQLite 字段口径/清洗对账（缺失当 0 拦截）、
  统计假设先于检验/设计方法匹配/效应量 CI 必报/多重比较校正/解读边界（证明有效拦截）、
  纯标准库独立复算（描述统计/Welch t/ANOVA F/Cohen's d 从真实数据重算对照自报）。
  七类情形（缺失/异常/重复/假设/图表/代码/数据库字段）全覆盖，数字可复跑，绝不虚构。
---

# 统计分析与结果解读 — 出处与复算审计版 Skill（p5 v1）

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

1. **Step 0 必做**：读 `/input/case.json` 的 `output_contract`——result.json 字段名与嵌套结构**逐字段原样落实**；`case_id` 原样读取，禁止自造。
2. 过程文件写 `/app/work/`；最终产物写 `/app/output/`（含 result.json 与全部对账产物）。
3. 只依据 `/input/` 实际文件执行；先 `ls /input/` 再读真实数据，**不按旧学科标签补造数据**。
4. 预算 64 请求 / 900 秒 / 单响应 16384 token：**先落盘最小可用 result.json（status=partial），再逐步增强**。
5. 不虚构数据、统计量、p 值、实验状态；缺失标 gaps，无法判断标 uncertainty。

## 1. 输入口径（本期组织方修订，硬约束）

1. **完整带出处的 UCI 快照**：Concrete(1030 行) / Iris(150 行，**显式 bezdek 来源变体**) / Wine(178 行) + **真实 SQLite 数据库**。旧"重复三行占位"群体已被取代。
2. **不得重贴标签**：原论文案例与旧基线**不得冒充本新数据集版本**；行数必须等于声明口径，不符 ⇒ identity_mismatch。
3. **不声称未经证实的批准**：不得写 "Lin approved/批准/认可" 新案例（脚本正则拦截）。
4. 原任务与 16 项评分口径不变。
5. 先读数据字典、字段语义与约束（单位 μg vs mg、字符串 vs 数值），口径不明主动登记不硬算。

## 2. 七类情形 → 可执行判据（本题核心）

题面要求至少覆盖七类具体情形，本 Skill 逐一绑定审计：

| 情形 | 审计器 | 拦截的题面点名误用 |
|---|---|---|
| 缺失值 | dataset_provenance_audit | 缺失当 0 参与计算 / 整行删除不说删了多少 |
| 异常值 | dataset_provenance_audit | 未识别直接进均值（须 rule+count 留痕） |
| 重复记录 | dataset_provenance_audit | 不去重样本量凭空变大 |
| 统计假设 | stats_method_audit | 正态性方差齐性从未检验 / 非正态小样本套参数 |
| 图表选择 | stats_method_audit（evidence_ref） | 误差线含义不明（SD/SEM/CI 须注明） |
| 代码运行 | stats_method_audit（reproducibility） | 换机器包版本不同报错（seed/env/code 登记） |
| 数据库字段 | dataset_provenance_audit（SQLite PRAGMA） | 单位/类型全程没人交代 |

## 3. 执行流水线（真实执行，逐步留痕）

### Step 1 数据身份与字段口径（dataset_identity.csv / schema_check.csv / cleaning_reconciliation.csv）
```
python3 "$SKILL_DIR/scripts/dataset_provenance_audit.py" --manifest manifest.json --db-dir /input --out /app/work
```
- 行数身份：actual == expected（1030/150/178）；SQLite 用 `sqlite3` 只读连接 `SELECT COUNT(*)` 真实计数。
- 出处 attribution：source 必填；Iris 须显式 bezdek 变体；正则拦截 "Lin approved"。
- SQLite schema：`PRAGMA table_info` 核对字段名/类型；数据字典声明字段必须存在；numeric 声明但 TEXT 实际须核验可转数值；单位不明 ⇒ unit_unclear 登记不硬算。
- 清洗对账：raw - removed = clean；missing/outliers/duplicates 各须 count+action/rule；**缺失当 0（fill_zero）⇒ FAIL**。

### Step 2 统计假设先于检验（assumption_audit.csv）
- 正态性（Shapiro-Wilk）/方差齐性（Levene）/独立性检查结果留档（evidence_ref 指向图/文件）。
- 每个 test 必须 assumption_refs 引用假设检查；缺引用 ⇒ FAIL。

### Step 3 检验选择与设计匹配（test_selection.csv）
```
python3 "$SKILL_DIR/scripts/stats_method_audit.py" --analysis analysis.json --out /app/work
```
- **groups>=3 用 two-sample t ⇒ FAIL**（须 ANOVA/Kruskal）；配对数据用独立样本检验 ⇒ FAIL；分类结果用连续检验 ⇒ FAIL。
- **小样本(n<30)非正态用参数检验 ⇒ FAIL**（须非参数替代）；大样本非正态用参数 ⇒ recovery 注明中心极限定理可辩护。
- 检验名+统计量+自由度+精确 p 报告。

### Step 4 效应量 + CI + 多重比较（effect_ci.csv）
- 每个 test 须 effect{type,value,ci}；**只有 p ⇒ FAIL**。
- CI 与检验结论一致：显著时 CI 不含 null（差值 0/比值 1），不显著时含 null；不一致 ⇒ FAIL。
- tests>=2 须 multiple_correction（方法+校正后 p）；未校正 ⇒ FAIL。

### Step 5 克制解读（interpretation_audit.csv）
- 三层齐：magnitude（有多大）/certainty（多确定）/boundary（边界）。
- **overclaim 拦截**："证明有效/证实因果/prove effective" ⇒ FAIL（p 显著≠证明）。
- 相关设计写因果（导致/引起/causes）⇒ FAIL；边界 p(0.04~0.06)写明确结论 ⇒ FAIL；探索性亚组须标 exploratory。

### Step 6 独立复算（descriptive_recompute.csv / test_recompute.csv）
```
python3 "$SKILL_DIR/scripts/recompute_verify.py" --db data.db --table T --group-col species \
    --value-col petal_length --reported reported.json --out /app/work
```
- **reported.json schema（字段名错=全 FAIL，实测踩过的坑）**：
  `descriptive` 是**以组名为键的对象**（非数组）：
  `{"descriptive": {"<组名>": {"n":..,"mean":..,"std":..,"median":..,"min":..,"max":..}},
    "tests": [{"test_id":..,"kind":"welch_t|anova_f","groups":[..],"reported_stat":..,"reported_effect":..}]}`
  缺任一统计量（如只报 mean 不报 std/median/min/max）⇒ `descriptive_not_reported` FAIL——
  效应量与不确定度必报判据在复算层的落点。
- **纯标准库 statistics + sqlite3 + csv 独立重算**（无需 scipy）：n/mean/std/median/min/max；
  Welch t（含 Welch–Satterthwaite df）；单因素 ANOVA F（组间/组内均方）；Cohen's d（合并标准差）。
- 重算值与自报偏差 >1e-6 相对 ⇒ FAIL；缺失值不当 0（跳过 NA/空）。
- 复跑要素：random_seed/env_versions/code_path 必须登记。

### Step 7 汇总交付
全部 CSV/JSON 移入 `/app/output/`，写 result.json（§4），run_log.md 记录每步真实命令/输入/输出摘要/计数。

## 4. 输出契约

result.json 顶层含 output_contract **全部字段**（原样字段名），并追加：

```json
{
  "case_id": "<原样>", "status": "success | partial | failed",
  "datasets": [{"dataset_id": "iris", "rows": 150, "source": "UCI Iris (bezdek)", "format": "sqlite"}],
  "assumption_checks": [{"check_id": "ac1", "kind": "normality", "passed": true, "evidence_ref": "qq.png"}],
  "tests": [{"test_id": "t1", "test": "one-way ANOVA", "stat": {"F": 8801.39, "df": [2,147]},
             "p": 1e-60, "effect": {"type": "eta_squared", "value": 0.92, "ci": [0.85,0.95]},
             "multiple_correction": {"method": "Holm", "p_adjusted": 3e-60},
             "recomputed": {"F": 8801.39, "match": true}}],
  "interpretation": [{"question": "...", "answer": "...", "magnitude": "...",
                      "certainty": "...", "boundary": "观察性，不推因果"}],
  "deliverables": {"dataset_identity": "dataset_identity.csv", "schema_check": "schema_check.csv",
                   "cleaning_reconciliation": "cleaning_reconciliation.csv",
                   "assumption_audit": "assumption_audit.csv", "test_selection": "test_selection.csv",
                   "effect_ci": "effect_ci.csv", "interpretation_audit": "interpretation_audit.csv",
                   "descriptive_recompute": "descriptive_recompute.csv",
                   "test_recompute": "test_recompute.csv",
                   "reconciliation": ["provenance_reconciliation.csv", "stats_reconciliation.csv",
                                      "recompute_reconciliation.csv"],
                   "run_log": "run_log.md"},
  "reconciliation": {"checks": 14, "all_pass": true},
  "reproducibility": {"random_seed": 42, "env_versions": "python3 stdlib", "code_path": "analysis.py"},
  "gaps": [], "uncertainty_notes": []
}
```

（示意结构；正式字段以 output_contract 为准。）

## 5. 数字门槛（交付前必须全部通过）

1. 每数据集行数 == 声明口径（1030/150/178）；出处齐全；Iris 显式 bezdek；无 "Lin approved"。
2. SQLite schema 与数据字典一致；单位不明全部登记；清洗 raw-removed=clean；缺失当 0 = 0 个。
3. 每个 test 有 assumption_refs；假设检查有 evidence_ref。
4. 设计方法匹配：三组不用两样本 t；配对不用独立检验；非正态小样本不用参数。
5. 每个 test 有效应量+CI；CI 与检验结论一致；多重比较校正率 100%。
6. 解读三层齐；overclaim 0；相关写因果 0；边界 p 明确结论 0。
7. 复算：描述统计/Welch t/ANOVA F/Cohen's d 与自报偏差 ≤1e-6；复跑要素齐全。
8. 三组对账全 PASS（或 FAIL 显式登记 + partial）。

任一门槛未过：能修则修；不能修则 gaps/uncertainty 登记 + status=partial，**不得带病宣称 success**。

## 6. 异常处理

| 情况 | 处置 |
|---|---|
| 空 manifest/空 tests | empty_input 退出 1；不得宣称分析完成 |
| 行数不符口径 | identity_mismatch FAIL；以实际文件为准登记，不拿旧占位冒充 |
| SQLite 表不存在/损坏 | sqlite_error 登记，退出 2；不虚构查询结果 |
| 字段单位不明（μg/mg） | unit_unclear 登记，主动追问口径，不硬算 |
| numeric 字段实为 TEXT | 核验可转数值；含非数值 ⇒ FAIL，不静默转换 |
| 缺失值 | 处置 action 留痕（删/插/标记）；**禁止 fill_zero**；删除数量必报 |
| 异常值 | 识别 rule+count 留痕；未识别直接进均值 ⇒ 清洗对账拦截 |
| 重复记录 | 去重 rule+count；raw-correct=clean 对账 |
| 非正态小样本 | 选非参数替代（Mann-Whitney/Kruskal）并说明；硬套参数 ⇒ FAIL |
| 方差不齐 | Welch 替代 Student；Levene 结果留档 |
| 多重比较 | Holm/Bonferroni 校正后 p 同报；未校正 ⇒ FAIL |
| 边界 p（0.04~0.06） | 不写明确结论，标 uncertainty；overclaim 拦截 |
| 相关设计 | 不写因果；boundary 声明观察性 |
| 包版本/换机器 | random_seed+env_versions+code_path 登记；纯标准库复算无版本依赖 |
| 预算不足 | 先落盘身份+描述统计（最小可用），再补推断与解读；partial |

## 7. 自查清单

1. [ ] output_contract 全部字段逐字段落实？case_id 原样？
2. [ ] 行数身份 1030/150/178？出处齐全？Iris bezdek？无 Lin approved？
3. [ ] SQLite 真实读取？schema 与字典一致？单位口径登记？
4. [ ] 清洗对账 raw-removed=clean？缺失不当 0？异常/重复留痕？
5. [ ] 假设先于检验？每 test 有 assumption_refs+evidence_ref？
6. [ ] 设计方法匹配（三组/配对/非正态小样本）？
7. [ ] 效应量+CI 必报？CI 与检验一致？多重比较校正？
8. [ ] 解读三层齐？无 overclaim？相关不写因果？边界 p 不写明确结论？
9. [ ] 独立复算描述统计/Welch/ANOVA/d 与自报一致？复跑要素齐全？
10. [ ] 三组对账全 PASS（或显式登记）？run_log 真实？status 诚实？

## 8. 效率约束

- 身份核验/清洗对账/复算一律脚本执行（纯 Python3 标准库 statistics+sqlite3+csv，无 scipy 依赖）。
- SQLite 只读连接（mode=ro），不改动原始数据库。
- 模型请求优先用于检验选择理由与解读写作，机械计算交给脚本。
- 150 行 Iris + 1030 行 Concrete 规模三器全跑 <10 秒。

## 9. 最小调用示例（示意，非正式结果）

输入：`/input/case.json`（含 output_contract）+ 真实 SQLite/CSV（UCI 口径行数）。
调用：§3 Step 1→7 → `/app/output/result.json` + 14 类对账产物 + run_log.md。
示意输出片段：`{"case_id":"demo","status":"partial","datasets":[{"dataset_id":"iris","rows":150}],"reconciliation":{"checks":14,"all_pass":true},"gaps":["示例缺口"]}`（仅示意接口）。

## 附：捆绑脚本（scripts/，真实可运行，纯标准库）

- `scripts/dataset_provenance_audit.py` — 身份/出处/SQLite schema/清洗对账（4 断言）
- `scripts/stats_method_audit.py` — 假设/设计匹配/效应量 CI/多重比较/解读边界/复跑要素（7 断言）
- `scripts/recompute_verify.py` — 描述统计/Welch t/ANOVA F/Cohen's d 独立重算（3 断言）

退出码统一：0 全过 / 1 有阻断或空输入 / 2 输入不可用 / 3 能力不可用。
确定性：集合遍历一律 sorted()；演示 random.seed(42) 固定；PYTHONHASHSEED 1 vs 999 实测 14 产物字节一致。
用法与输出以脚本头部 docstring 为准；产物写 --out 目录后移入 /app/output/。

## 附：result.json 组装规范（评测对账抓手，agent 组装时逐条执行）

1. **artifacts（顶层必含）**：文件名 → 产物**绝对路径**的映射（如 `{"figure_audit.csv": "/app/output/figure_audit.csv"}`）。
   逐个 `os.path.isfile` 自查后写入，缺的文件不进映射（诚实登记，不写假路径）。
2. **evidence（顶层必含）**：与产物同源的关键统计摘要（各审计器的 summary 数字、counts、判级分布），
   让评测方不看文件也能对账；数字必须来自真实运行产物，禁止手填。
3. **status 与 evidence 强一致**：任何 FAIL/blocking/未通过核对项存在时，status 不得为 success/ok。
4. **sources.artifacts 排除 result.json 自身**：防上一轮残留哈希自回收污染。
5. **路径纪律**：产物落 `/app/output/`（或契约 output_root），result.json 中一律给绝对路径；
   无 case.json 契约时按本文件 §输出契约 的结构输出全部字段。
