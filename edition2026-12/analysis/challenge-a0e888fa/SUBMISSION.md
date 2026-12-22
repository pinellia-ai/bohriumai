# 科研数据清洗与处理 — 聚合表转录清洗与故障对账 Skill

## 好任务

科研数据进分析前的「脏路」是真问题：已发表聚合表的转录件里，缺失哨兵、
mojibake 编码损坏、千分位毛刺、单位混写、重复导出五类存储/编码故障混在
一起；更难的是数据质量报告最后一页的数字常常和清洗后的表对不上——
自报不可信，必须逐字段复算。本题（组织方修订2口径）给出带数据字典、
逐指标单位/QC 规则与显式清洗工单的固定案例，要求每条处置有规则回链、
报告数字与清洗表逐项一致、全程可复跑可核对。

## 好作品

`aggregate-table-cleaning-fault-audit` Skill（包根 SKILL.md + README +
scripts/ 三器，纯 Python3 标准库，无第三方依赖）：

- **Step 0 读 output_contract**（最高优先段）：result.json 字段逐字段
  落实，case_id 原样；契约缺失按 §5 结构输出并登记 uncertainty。
- **三器流水线（全部脚本真实执行）**：
  1. `fault_inventory_audit.py` — 故障清点（F1–F8）：工单覆盖审计
     （故障类超出工单声明即阻断）、逐单元格重抽对账、清洗工单逐条
     编号覆盖检查；
  2. `cleaning_transform_audit.py` — 清洗动作合规与转换无损：禁止
     填补/禁止推断总体统计（修订2 硬边界）、单位换算 round-trip
     可逆、QC 越界只标不删（keep_flag/quarantine/escalate 三通道）；
  3. `quality_report_reconcile_audit.py` — 质量报告逐项对账：报告
     每个数字由脚本从清洗表**独立复算**，自报≠重算即阻断。
- **产物**：清洗表 CSV（原始值全程保留）、故障/变换/对账三类 JSON
  日志、result.json（status 与 evidence 强一致，blocked 也落最小产物）。
- **调用**：三条命令即完整链路（`python3 "$SKILL_DIR/scripts/<器>.py"
  --case /input/case.json ...`），异常退出码分层（0/1/2）。

## 好效果

- 判据双向实测：正例（合规工单+可逆转换+报告自洽）三器 ALL PASS；
  坏例（超工单故障类、不可逆转换、报告数字与表不一致）逐项拦截，
  退出码 1。
- 「自报≠重算」对账抓过真实不一致：质量报告的清洗后行数与表实差
  一行即 blocking（实测构造验证）。
- 与基础 Agent 对照的关键差异：基础 Agent 典型行为是均值一填了事、
  把「未检测」当 0、报告靠自然语言描述——本 Skill 用脚本硬边界
  把这三类全部变为可拦截判据。
- 适用边界如实：只覆盖聚合表转录清洗（修订2 口径），不适用统计
  建模、出版排版、数据库运维（题面排除项，SKILL §1 明示）。
- GitHub 公开作品：见包根 GITHUB_URL.txt（SKILL.md + 三器脚本 +
  README 全公开，可独立复跑）。
