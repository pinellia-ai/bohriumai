#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""challenge-2e2c5820（实验方案可行性评估）演示材料生成器。

自造三版可行性评审 CSV（P1 ready / P2 含硬阻断 / P3 conditional），
非官方基准材料，用于好效果块的实测数字复现。
domain/cost/schedule 复用 demo_cf1995b5 的同名输出（同一方案族的评估视图）。
"""
import csv
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（评测可 --work 隔离），不写包内
CF = os.path.join(os.path.dirname(HERE), 'demo_cf1995b5')

ROWS = {
    'feasibility_P1.csv': [
        # req_id,category,item,status,hard_block,doc_loc
        ['EQ-01', 'equipment', '恒温摇床 2 台可用（设备清单 R3）', 'satisfied', 'false', 'equipment.xlsx#B4'],
        ['EQ-02', 'equipment', 'PCR 仪排期锁定 12-27..12-29', 'satisfied', 'false', 'equipment.xlsx#B7'],
        ['MA-01', 'material', 'LB 培养基库存 8L ≥ 需求 2L', 'satisfied', 'false', 'inventory.csv#r12'],
        ['MA-02', 'material', '限制性内切酶 kit 库存 1 ≥ 需求 1', 'satisfied', 'false', 'inventory.csv#r31'],
        ['SA-01', 'sample', '感受态细胞够 3 版并行', 'satisfied', 'false', 'inventory.csv#r44'],
        ['MH-01', 'manhour', '两人时 16.5h ≤ 周预算 20h', 'satisfied', 'false', 'sop staffing#p3'],
        ['PT-01', 'param_tolerance', '全部参数在域内（domain_check P1=0 FAIL）', 'satisfied', 'false', 'domain_check.csv#P1'],
        ['EX-01', 'exception', 'T065 保留项按用户自备处理', 'satisfied', 'false', 'manifest#exception'],
        ['ES-01', 'ethics_safety', 'BSL-1 实验常规备案已过', 'satisfied', 'false', 'approval.xlsx#r2'],
    ],
    'feasibility_P2.csv': [
        ['EQ-01', 'equipment', '恒温摇床需要 3 台只有 2 台', 'gap', 'false', 'equipment.xlsx#B4'],
        ['EQ-02', 'equipment', 'PCR 仪排期冲突 12-28', 'gap', 'false', 'equipment.xlsx#B7'],
        ['MA-01', 'material', 'LB 够用', 'satisfied', 'false', 'inventory.csv#r12'],
        ['MA-02', 'material', '专用诱导剂无合同价（MISSING_PRICE）', 'unknown', 'false', 'cost_sheet.csv#P2'],
        ['SA-01', 'sample', '菌种需复苏 48h，排期顺延', 'gap', 'false', 'inventory.csv#r44'],
        ['MH-01', 'manhour', '高温诱导需专人值守 8h 未批', 'gap', 'false', 'sop staffing#p5'],
        ['PT-01', 'param_tolerance', '温度 65C 超域（domain_check P2=2 FAIL）', 'gap', 'false', 'domain_check.csv#P2'],
        ['EX-01', 'exception', '未声明例外', 'unknown', 'false', 'manifest'],
        ['ES-01', 'ethics_safety', '65C 高温操作无 SOP 覆盖 → 安全审批缺', 'gap', 'true', 'approval.xlsx#r7'],
    ],
    'feasibility_P3.csv': [
        ['EQ-01', 'equipment', '摇床可用', 'satisfied', 'false', 'equipment.xlsx#B4'],
        ['EQ-02', 'equipment', 'PCR 仪可用', 'satisfied', 'false', 'equipment.xlsx#B7'],
        ['MA-01', 'material', 'LB 够用', 'satisfied', 'false', 'inventory.csv#r12'],
        ['MA-02', 'material', '依赖既有菌种但来源记录缺失', 'unknown', 'false', 'inventory.csv'],
        ['SA-01', 'sample', '菌种来源待确认（unknown_dep_99）', 'unknown', 'false', 'schedule.csv#P3'],
        ['MH-01', 'manhour', '6h 在预算内', 'satisfied', 'false', 'sop staffing#p3'],
        ['PT-01', 'param_tolerance', '参数在域内（P3=0 FAIL）', 'satisfied', 'false', 'domain_check.csv#P3'],
        ['EX-01', 'exception', '未声明例外', 'unknown', 'false', 'manifest'],
        ['ES-01', 'ethics_safety', 'BSL-1 常规备案已过', 'satisfied', 'false', 'approval.xlsx#r2'],
    ],
}


def main():
    for name, rows in ROWS.items():
        p = os.path.join(HERE, name)
        with open(p, 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(['req_id', 'category', 'item', 'status', 'hard_block', 'doc_loc'])
            w.writerows(rows)
        print('wrote', p)
    # 复制 domain/cost/schedule 三份交叉证据（来自同一方案族）
    for f in ('domain_check.csv', 'cost_sheet.csv', 'schedule.csv'):
        src = os.path.join(CF, 'out', f)
        if os.path.isfile(src):
            import shutil
            shutil.copy(src, os.path.join(HERE, f))
            print('copied', f)


if __name__ == '__main__':
    main()
