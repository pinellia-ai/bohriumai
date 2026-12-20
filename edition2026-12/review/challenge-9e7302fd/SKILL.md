---
name: methods-stats-reviewer
description: |
  研究方法与统计审查 Skill。审查单式产出：研究设计、变量定义、统计方法、样本量、结果
  报告五维逐条审查——问题出在哪一段、哪类缺陷、严重程度、依据、怎么改。统计判断谨慎：
  只报可从稿件确认的问题，推断性结论标 needs_review。
---

# Methods & Stats Reviewer — 研究方法与统计审查 Skill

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

五维审查单：研究设计（设计能否回答研究问题）、变量定义（操作性定义明确）、统计方法（检验选择与假设匹配）、样本量（依据/功效）、结果报告（量齐备：效应量/CI/精确 p）。

## 2. 输入识别（Step 0，必做）

1. 读 `/input/case.json`：output_contract 全部字段、case_id、稿件（方法/结果段）、统计审查重点。
2. 判定边界：只对**稿件内可确认**的问题下结论；需要原始数据才能确认的 → needs_review。

## 3. 工作流程（五维逐条）

### D1 研究设计
- 设计类型 vs 研究问题匹配（相关设计回答不了因果问题）；对照设置；混杂控制声明。

### D2 变量定义
- 关键变量操作性定义（怎么测的）；自变量/因变量明确；缺失变量定义逐条列出。

### D3 统计方法
- 检验与数据类型/分布假设匹配（如连续非正态用非参）；多重比较校正；方法描述可复算（检验名+自由度/参数）。

### D4 样本量
- 报告了 n 吗？有依据（功效分析）吗？亚组样本量够吗？——只报稿件层面可确认项。

### D5 结果报告
- 效应量+CI+精确 p（不止"显著"）；检验与描述一致；表格数值与正文一致。

### D6 真实验算（本题核心增量，脚本执行，不靠目测）

把稿件报告的统计量落成 `reports.csv`（`item_id,locator,test,n1,n2,mean1,mean2,sd1,sd2,stat,df,p_reported,ci_low,ci_high,effect_reported,effect_type,comparisons,alpha`）与设计信息 `design.json`，运行：

```
python3 "$SKILL_DIR/scripts/stats_recheck.py" reports.csv --design design.json
```

→ `recheck.csv` / `design_audit.csv` / `stats_summary.json` / `counts.json`。

| 验算 | 做什么 | 判级 |
|---|---|---|
| V1 | 由 mean/sd/n **重算 t 统计量**（自动识别 Welch / 合并方差口径），与报告值比对 | 超容差 FAIL |
| V2 | 重算自由度（Welch–Satterthwaite 或 n1+n2−2） | 不符 FAIL |
| V3 | 由 t 与 df **精确计算双侧 p 值**，核对报告的精确 p | 量级失真 >5 倍 FAIL；方向一致但超容差 WARN；方向相反 FAIL |
| V4 | 核对 CI **中点是否等于效应差值**、**半宽是否等于 t_crit×SE** | 任一不符 FAIL |
| V5 | 重算 Cohen's d = (m1−m2)/pooled_sd | 不符 FAIL |
| V6 | 多重比较 k>1 且未声明校正 → FAIL，并给出 Bonferroni 阈值 α/k | FAIL |
| V7 | 计划样本量 vs 实际入组、失访率与处理声明、功效依据（效应量/α/power） | 缺依据 FAIL |
| V8 | 方法-数据匹配：配对数据用独立检验、重复测量未用相应模型、二分类/计数/有序数据用 t 检验 | FAIL |

**数值实现**：双侧 t 分布 p 值用**不完全 Beta 连分数**（纯标准库 `math`），实测与 scipy 对照误差 ~1e-16；临界 t 用二分求解（df=10 → 2.2281，df=4 → 2.7764，与教科书值一致）。**不依赖第三方库，也不口算**。

**关键防呆**：报告 p=0.0001 而复算 p=0.008（差 80 倍），虽然"都显著"，仍判 **FAIL 量级失真**——只看显著性方向会放过精确 p 值造假。CI 中点/半宽错位、多重比较未校正同样逐条抓出。

无法计算的项标 `SKIPPED` 并写明缺什么（如配对设计需原始配对差值），**不编造复算值**。

### 输出分级
每条：`{loc, 维度, 缺陷类型(设计缺陷 | 报告缺失 | 方法不当 | 表述含糊 | 数值不自洽), severity: critical | major | minor, 依据(引用稿件原句 + 复算数字), 修改建议}`。
**数值不自洽类必须同时给"报告值 / 复算值 / 相对误差"三个数**，让作者能自行复核。

## 4. 输出契约

```json
{
  "case_id": "<原样>",
  "task": "methods_stats_review",
  "status": "success | partial | failed",
  "findings": [
    {"issue_id":"m1","dimension":"stats_method","loc":{"section":"Methods para3"},
     "defect":"method_misuse | reporting_missing | design_flaw | vague",
     "severity":"major","quote":"稿件原句","basis":"连续变量未检验正态性即用t检验（稿件未声明检验）",
     "suggestion":"补充正态性检验或改用非参检验"}
  ],
  "per_dimension": {"design":{"checked":true,"issues":["m3"]},"variables":{},"stats":{},"sample_size":{},"reporting":{}},
  "needs_review": [{"item":"功效分析是否充分","reason":"需原始数据与效应量假设"}],
  "stats": {"critical":0,"major":3,"minor":5},
  "gaps": [], "uncertainty_notes": [], "changes": []
}
```

硬性要求：findings 每条有维度+缺陷类型+severity+稿件原句依据+具体建议；统计推断谨慎（needs_review 不硬下结论）；五维全覆盖。

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 统计细节稿件未报告 | 报告缺失类缺陷（不是推断错误） |
| 需原始数据判断 | needs_review |
| 预算不足 | D1/D3（设计+统计方法）优先 |

## 6. 自查清单

1. [ ] 五维全覆盖？
2. [ ] 每条有原句依据+具体建议？
3. [ ] 统计判断谨慎（needs_review 分离）？
4. [ ] 可交办（位置/严重度齐）？
5. [ ] result.json 含 output_contract 全部字段、case_id 原样？
6. [ ] **V1–V8 真实验算跑过**？recheck.csv 每项给报告值/复算值/相对误差？
7. [ ] p 值量级失真（>5倍）未被"都显著"放过？CI 中点与半宽都核过？
8. [ ] 无法计算项标 SKIPPED 并说明缺什么，未编造复算值？
9. [ ] 检查数对账 PASS（PASS+WARN+FAIL+SKIPPED = 总检查数）？

## 7. 效率约束

预算 64 请求 / 900 秒 / 16384 token。**所有统计复算由脚本执行**（`scripts/` 已捆绑，纯标准库精确 t 分布），绝不手算或凭印象判断显著性；模型请求只用于从稿件抽取统计量、判定设计类型与撰写修改建议。输出按 severity 排序，数值不自洽类优先落盘。

## 8. 本地实测记录（自造演示数据，非正式案例答案）

演示：两组比较 t 检验（n=30/28，mean 45.2/41.8，sd 6.3/6.9），`scripts/make_demo.py` 生成
reports.csv（正例 m1 + 坏例 m2）与 design.json，产物落当前目录。

- **正例 m1**（报告值=真算值，Welch 口径 t=1.95539/df=54.6/p=0.05566329/CI[-0.0852,6.8852]）：
  V1-V6 **6/6 PASS** + design_audit 3/3 PASS。
- **坏例 m2**（t 报 2.94 vs 真值 1.96；p 报 0.004 vs 复算 0.0548）：V1/V3/V4/V6 **四项 FAIL 全检出**
  ——p 量级失真 13.7 倍（方向一致也 FAIL）、CI 半宽错位、多重比较 k=3 未声明校正（给 Bonferroni α/3=0.0167）。
- **实测驱动修正**：正例构造时 t 用 Welch 而 df 报 pooled 的 56 → V2 FAIL；
  round-trip 复算必须与脚本口径选择（最近距离自动识别）一致。
- 检查数对账：PASS+WARN+FAIL+SKIPPED=总检查数（reconcile.py 断言）。

## 附：捆绑脚本（scripts/，UTF-8 Python3 标准库，真实可运行）

| 脚本 | 用法 | 产物 |
|---|---|---|
| `stats_recheck.py` | `python3 "$SKILL_DIR/scripts/stats_recheck.py" reports.csv [--design design.json]` | `recheck.csv`、`design_audit.csv`、`stats_summary.json`、`counts.json` |
| `reconcile.py` | `python3 "$SKILL_DIR/scripts/reconcile.py" counts.json` | `reconciliation.csv` |

`design.json` 字段：`planned_n / actual_n / dropout / dropout_handling / power_basis / data_structure / paired / repeated_measures / repeated_method / test_used / multiple_comparison_correction`。存在 FAIL 时退出码 1。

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

1. **Step 0 必做——读 output_contract**：打开 `/input/case.json`，找到 `output_contract` 字段。它定义 result.json 必须包含的全部字段。**原样保留字段名与嵌套结构，逐字段落实**；contract 缺失时按本文件 §4 结构输出并在 uncertainty_notes 登记。
2. **case_id**：从 `/input/case.json` 原样读取，禁止自造。
3. **事实依据**：输入文件与材料是事实依据；不编造记录/引用/软件状态/数据。
4. **路径**：过程写 `/app/work/`；最终产物写 `/app/output/result.json`。
5. **尽早落盘**：先写最小可用 result.json 再增强；中断时已落盘内容诚实合法（status=partial）。
6. **可追溯**：每条结果/判定保留来源定位（文件/记录/原文短句）。
7. **交付物自检**：SKILL.md + README.md 一致，不一致以本节契约为准。
