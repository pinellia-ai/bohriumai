#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""演示材料生成器（自造样例，非官方基准答案）。

生成 stats_recheck 的 reports.csv（正例 m1 / 坏例 m2）+ design.json，
产物落**当前工作目录**（评测可 --work 隔离），不写包内目录。
坏例 m2 的统计量是真实可复算的（t/p/CI/d 均按给定 mean/sd/n 真算），
只是与"报告值"故意错位——模拟稿件数字不一致/失真的真实缺陷。
用法：
    python3 make_demo.py
    python3 "$SKILL_DIR/scripts/stats_recheck.py" reports.csv --design design.json
"""
import csv
import json
import math
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（不写包内，防提交包污染）

# 正例 m1：报告值 = 由 mean/sd/n 真算的 t（Welch 口径）/精确 p/CI/d
# 全套数值取自 stats_recheck 复算输出（口径一致性由脚本按最近距离自动选定）
n1, n2 = 30, 28
v1, v2 = 6.3**2 / n1, 6.9**2 / n2
t_true = (45.2 - 41.8) / math.sqrt(v1 + v2)          # Welch t = 1.95539
d_true = (45.2 - 41.8) / math.sqrt(((n1-1)*6.3**2 + (n2-1)*6.9**2) / (n1+n2-2))
CI_LOW, CI_HIGH = -0.0852, 6.8852                    # Welch 口径 CI（复算输出）
P_EXACT = 0.05566329                                 # Welch 双侧 p（不完全 Beta 连分数）

FIELDS = ["item_id", "locator", "test", "n1", "n2", "mean1", "mean2", "sd1", "sd2",
          "stat", "df", "p_reported", "ci_low", "ci_high", "effect_reported",
          "effect_type", "comparisons", "alpha"]

ROWS = [
    # 正例：报告值与复算值全对齐
    {"item_id": "m1", "locator": "Results para2", "test": "t", "n1": n1, "n2": n2,
     "mean1": 45.2, "mean2": 41.8, "sd1": 6.3, "sd2": 6.9,
     "stat": round(t_true, 5), "df": 54.6, "p_reported": P_EXACT,
     "ci_low": CI_LOW, "ci_high": CI_HIGH,
     "effect_reported": round(d_true, 6), "effect_type": "d",
     "comparisons": 1, "alpha": 0.05},
    # 坏例：t 报 2.94（真值 1.96）、p 报 0.004（真值 0.0548，量级失真 13.7 倍）、CI 半宽错位
    {"item_id": "m2", "locator": "Results para5", "test": "t", "n1": n1, "n2": n2,
     "mean1": 45.2, "mean2": 41.8, "sd1": 6.3, "sd2": 6.9,
     "stat": 2.94, "df": 56, "p_reported": 0.004,
     "ci_low": 0.9, "ci_high": 5.9,
     "effect_reported": 0.52, "effect_type": "d",
     "comparisons": 3, "alpha": 0.05},
]

DESIGN = {
    "design_type": "two_group", "paired": False,
    "multiple_comparisons_declared": True,
    "planned_n": "58", "actual_n": "58", "dropout": 0,
    "dropout_handling": "无失访（dropout=0）",
    "power_basis": "effect size d=0.5 from pilot; alpha=0.05; power=0.8",
    "data_structure": "continuous", "repeated_measures": False,
}


def main():
    with open(os.path.join(HERE, "reports.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(ROWS)
    with open(os.path.join(HERE, "design.json"), "w", encoding="utf-8") as fh:
        json.dump(DESIGN, fh, ensure_ascii=False, indent=1)
    print("wrote", os.path.join(HERE, "reports.csv"))
    print("wrote", os.path.join(HERE, "design.json"))
    print()
    print("复现（SKILL.md §实测 数字来源）：")
    print('  python3 "$SKILL_DIR/scripts/stats_recheck.py" reports.csv --design design.json')
    print("  正例 m1 → 6/6 PASS；坏例 m2 → V1/V3/V4/V6 FAIL（t 重算 1.96 vs 报 2.94；")
    print("  p 量级失真 13.7 倍；CI 半宽错位；多重比较 k=3 未声明校正）")


if __name__ == "__main__":
    main()
