# Literature Data Cleaner — 文献数据清洗与标准化（SUBMISSION）

## 好任务
文献抽取数据的「清洗」最怕两件事：换算悄悄改值（追不回）、把不同实验错并
（合不对）。本题把四问做成机器验收：规得齐（规则库有编号有优先级）、换得准
（原值+公式+精度+反算核验）、合得对（判定键含上下文，四态判定）、追得回
（row_id 沿 rule_id 回到原始文献行）。

## 好作品
五件脚本全链路：csv_profile（前后 profile 对比）→ 规则库 rules.csv
（R-F/R-U/R-V/R-S/R-D 五段，冲突登记 rule_conflicts）→ change_log.csv
行级留痕 → dedup_context.py 四态判定（duplicate_record /
replicate_experiment / distinct_context / scientific_conflict，只建议不删
数据）→ roundtrip_check.py 反算核验 + **量纲一致性校验**（x*100 反算能
对上但面积漏平方 → DIMENSION_MISMATCH，防「公式自洽但物理错」假 PASS）
→ reconcile.py 计数对账 → numeric_audit.py 两文档数字集合比对。
未知单位/词典外写法/科学冲突一律进 needs_human_review，工具不静默改数据。

## 好效果
本地合成演示（make_demo.py，真实脏数据：同义列名/单位混杂 GPa↔MPa/
科学计数/区间值/删失值/未知单位/缺值/无来源）：8 行 8 组判定，
distinct_context 交叉禁止合并全部登记；roundtrip 4 条 x*1000/x*1 反算
全 PASS；reconcile sum(parts)=8=total PASS；numeric_audit 3 处单侧数字
如实登记。换算反算 + 量纲双判据实测可达。非官方基准分数。
