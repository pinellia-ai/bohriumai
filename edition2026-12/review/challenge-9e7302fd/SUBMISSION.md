# SUBMISSION｜研究方法与统计审查 Skill（9e7302fd）

## 好任务

**面向的任务**：稿件进入发表流程前的**研究方法与统计审查**——产出一份能交给作者逐条回复的
审查单：问题出在哪一段、属于哪类缺陷、严重到什么程度、依据是什么、应该怎么改。
适用对象是统计审稿人、方法学编辑与投稿前自查的作者。

**典型输入**：`case.json`（output_contract + case_id + 稿件方法/结果段 + 统计审查重点）、
从稿件抽出的统计量 `reports.csv`（item_id/locator/test/n/mean/sd/stat/df/p/CI/effect）
与设计信息 `design.json`。

**期望产出**：`recheck.csv`（逐统计量报告值 vs 复算值 vs 相对误差 vs 判级）、`design_audit.csv`
（入组/失访/功效/数据结构-方法匹配）、`stats_summary.json`、`counts.json` + 审查单
（findings 每条含维度/缺陷类型/severity/稿件原句/复算数字/具体建议）。

**明确不处理**：不文献检索、不翻译、不润色、不代写审稿结论、不投稿决策；
统计判断谨慎——需要原始数据才能确认的一律 needs_review，不硬下结论。

**为什么值得做**：现有 AI 审稿的两类典型事故：①"统计方法不当""建议补充样本量"这类
指不出第几节哪张表的空话；②**只看显著性方向，放过精确 p 值造假**——报告 p=0.004 而
复算 p=0.055（差 13.7 倍）时，"都显著"的印象会让量级失真溜过去。本 Skill 把统计复算
从目测变成**脚本真算**（纯标准库不完全 Beta 连分数，与 scipy 误差 ~1e-16）。

## 好作品

**入口与分工**：`SKILL.md` 为唯一入口（166 行）：五维审查单（设计/变量/方法/样本量/结果报告）
逐条走查 + **D6 真实验算**（V1-V8，脚本执行不靠目测）。

| 文件 | 职责 |
|---|---|
| `scripts/stats_recheck.py` | V1-V8：t 统计量重算（自动识别 Welch/pooled 口径）、自由度、精确 p（不完全 Beta 连分数）、CI 中点/半宽、Cohen's d、多重比较校正、样本量-功效、方法-数据匹配 |
| `scripts/reconcile.py` | 检查数对账（PASS+WARN+FAIL+SKIPPED=总数）与 counts 一致性 |
| `scripts/make_demo.py` | 演示生成器：正例 m1（全套报告值=真算值）+ 坏例 m2（真实可复算的错位统计量） |

**核心判定规则（决定本题成败）**：
1. **口径自识别**：V1 用报告 stat 与 Welch t、pooled t 两个复算值的最近距离确定口径，
   V2 自由度按同口径期望值核对——防"报告 pooled 口径却按 Welch 核 df"的错判。
2. **精确 p 值量级守卫**：V3 由 t 与 df 精确算双侧 p，与报告值比：**量级失真 >5 倍 FAIL
   （即使方向一致）**，方向相反 FAIL——"都显著"不是挡箭牌。
3. **CI 双判据**：中点=效应差值 且 半宽=t_crit×SE，任一不符 FAIL。
4. **不编造复算值**：配对设计无原始差值等无法计算项标 SKIPPED 并写明缺什么。

## 好效果

全部结论来自**本机真跑**，两条命令复现：

```bash
python3 "$SKILL_DIR/scripts/make_demo.py"
python3 "$SKILL_DIR/scripts/stats_recheck.py" reports.csv --design design.json
python3 "$SKILL_DIR/scripts/reconcile.py" counts.json
```

**实测（演示：两组比较 t 检验 n=30/28，mean 45.2/41.8，sd 6.3/6.9）**：

| 项 | 结果 |
|---|---|
| 正例 m1（报告值=真算值，Welch 口径） | V1-V6 **6/6 PASS** + design_audit 3/3 PASS |
| 坏例 m2（t 报 2.94 真值 1.96；p 报 0.004 真值 0.0548） | **V1/V3/V4/V6 四项 FAIL 全检出**（rc=1） |
| p 量级失真 | 复算 p=0.0548 vs 报告 0.004 → **13.7 倍失真 FAIL**（方向一致也抓） |
| CI 半宽错位 | 中点对齐=True 半宽对齐=False → FAIL |
| 多重比较 | k=3 未声明校正 → FAIL + 给出 Bonferroni 阈值 α/3=0.0167 |
| 对账 | reconcile ALL PASS；无法计算项标 SKIPPED 不编造 |

**数值实现可核验**：双侧 t 分布 p 值用不完全 Beta 连分数（纯标准库 `math`），
与 scipy 对照误差 ~1e-16；临界 t 二分求解（df=10→2.2281，df=4→2.7764，教科书值一致）。

**诚实性声明**：演示统计量是真实可复算的（给定 mean/sd/n 真算 t/p/CI/d），
坏例的"错"是报告值与真值的错位，不是编造数字；模型请求只用于从稿件抽取统计量、
判定设计类型与撰写建议，所有显著性判断由脚本产出，不口算。

### 本轮踩到的坑（已修复并写入实现，归入「好效果」块）

1. **口径一致性**：正例构造时 t 用 Welch 公式、df 却报 pooled 的 56 → V2 FAIL。
   复算演示数字必须与脚本口径选择逻辑（最近距离）一致——round-trip 验证抓出。
2. **design.json 字段名**：V7 要 `power_basis`（不是 power_analysis_reported）、
   失访处理要 `dropout_handling`——契约字段以脚本验收口径为准。
3. **同文件正反例**：reports.csv 同放 m1/m2 时整体 rc=1（坏例存在），
   叙述里必须分开报"m1 6/6 PASS / m2 4 FAIL"，不能只写总 rc。
