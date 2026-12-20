# Reproduction Checklist & Report — 论文复现与方法验证（SUBMISSION）

## 好任务
论文复现评测里最常见的失败不是「跑不通」，而是「跑通了但说不清」：参数随手用仓库
默认值、容差看到结果后再定、差异归因一句「可能是随机性」。本 Skill 把复现做成
可核验流程：找得齐（清单定位到版本）、跑得对（参数三类依据）、对得上（事前容差）、
讲得清（归因带真实验证数字）。

## 好作品
SKILL.md 主线：复现清单 → 参数复原表（paper_stated/code_inferred/self_set）→
事前容差落盘（SHA256 封存）→ 真实运行包内两份候选方法（run_candidates.py 逐次
捕获 stdout/stderr/退出码/耗时）→ 三方对比（compare_metrics.py comparison.csv）
→ 差异归因（引真实运行数字）→ 分级结论（synthetic_level + 边界声明）。
脚本纯 Python3 标准库；环境快照 env_snapshot.py 真实执行不手填。

## 好效果
本地合成演示（make_demo.py，两份真实可运行方法：闭式解 vs 梯度下降）：
run_candidates 4 executions 全 ok，metrics 真实提取（rmse=0.039671/r2=0.998938，
两法收敛一致）；compare_metrics 出 comparison.csv（paper 偏差 dev=0.0093/0.0179
双双 within tolerance），synthetic_level=both_within_tolerance。运行失败路径
实测：缺入口文件 → run_failed + 完整 stderr + 指标 null，不编造数值。
非官方基准分数；真实论文与目标值仅评测期提供。
