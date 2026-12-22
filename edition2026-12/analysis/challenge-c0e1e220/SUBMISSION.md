# 统计分析与结果解读 — 出处与复算审计版 Skill

## 好任务

统计结论进不了科研报告，问题不在算数字，而在数字之外：缺失值被当 0
参与计算或整行删除不说一声；异常值不识别直接进均值；三组数据塞进
两样本 t 检验；正态性与方差齐性从未检验；报告只有 p 值，没有效应量
没有置信区间，p=0.04 被写成「证明有效」；数据库导出字段单位是 μg
还是 mg 全程没人交代。本题（本期修订口径）给出带完整出处的 UCI
Concrete(1030)/Iris(150, bezdek 变体)/Wine(178) 快照 + 真实 SQLite
数据库，要求每个统计量可复算、每个结论有计算依据、假设先于检验。

## 好作品

`stats-provenance-recompute-audit` Skill（包根 SKILL.md + README +
scripts/ 三器，纯 Python3 标准库，零第三方依赖）：

- **Step 0 读 output_contract**（最高优先段）：result.json 字段逐字段
  落实，case_id 原样。
- **三器流水线（全部脚本真实执行）**：
  1. `dataset_provenance_audit.py` — 数据集身份与 SQLite 字段口径
     审计：行数必须等于声明口径（Concrete 1030 / Iris 150 / Wine 178），
     不符 ⇒ identity_mismatch；旧案例重贴标签冒充新数据集即拦截；
     未经证实的批准声明（"Lin approved"）正则拦截；
  2. `stats_method_audit.py` — 统计假设先于检验：方法-设计匹配
     （三组≠两样本 t）、正态性/方差齐性检查在检验之前、效应量与 CI
     必报、多重比较校正、解读边界（「证明有效」类措辞拦截）、
     缺失当 0 参与计算拦截；
  3. `recompute_verify.py` — 独立复算对账：描述统计/Welch t/ANOVA F/
     Cohen's d 从真实数据重算，与自报数字逐项对照，偏差即 blocking
     （自报≠重算不给过）。
- **产物**：复算对账 JSON + result.json（status 与 evidence 强一致，
  blocked 也落最小产物，缺失标 gaps，无法判断标 uncertainty）。
- **调用**：三条命令即完整链路，异常退出码分层。

## 好效果

- 判据双向实测：正例（口径相符+假设先检+效应量CI齐+复算一致）三器
  ALL PASS；坏例（重贴标签、三组塞两样本t、无效应量、复算偏差、
  「证明有效」措辞）逐项拦截。
- 「自报≠重算」硬对账：任何统计量与脚本重算不符即 blocking——
  基础 Agent 的数字不可信问题被结构性解决。
- 修订口径全覆盖：显式 bezdek 变体识别、SQLite 字段口径、不声称
  未经证实的批准，三项都是本期新增拦截判据。
- 适用边界如实：只覆盖描述/推断统计与解读审计，不做图表美化与
  数据库运维（题面排除项，SKILL §1 明示）。
- GitHub 公开作品：见包根 GITHUB_URL.txt（SKILL.md + 三器脚本 +
  README 全公开，可独立复跑）。
