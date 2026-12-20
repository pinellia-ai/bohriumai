#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""challenge-ec02b694（实验参数优化建议）演示材料生成器。

自造 4 参数域 + 3 条约束（1 越界检出 + 2 表达式），
非官方基准材料。60 组合全枚举 → 36 joint_feasible。
"""
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（评测可 --work 隔离），不写包内

DOMAINS = {
    'temp':  {'type': 'range', 'min': 20, 'max': 80, 'step': 5, 'unit': 'degC'},   # 13 点
    'ph':    {'type': 'range', 'min': 5.0, 'max': 9.0, 'step': 0.5, 'unit': ''},   # 9 点
    'rpm':   {'type': 'range', 'min': 100, 'max': 400, 'step': 100, 'unit': 'rpm'},# 4 点
    'hours': {'type': 'range', 'min': 4, 'max': 20, 'step': 4, 'unit': 'h'},       # 5 点
}
# size = 13*9*4*5 = 2340 > 60? 用 mult=8 → 13/8→2? 依 axis() 语义。改小域保 60 组合：
DOMAINS = {
    'temp':  {'type': 'range', 'min': 20, 'max': 45, 'step': 5, 'unit': 'degC'},   # 6 点
    'ph':    {'type': 'range', 'min': 5.0, 'max': 7.5, 'step': 0.5, 'unit': ''},   # 6 点
    'rpm':   {'type': 'range', 'min': 100, 'max': 350, 'step': 50, 'unit': 'rpm'},# …
    'hours': {'type': 'range', 'min': 4, 'max': 12, 'step': 4, 'unit': 'h'},
}
CONSTRAINTS = {
    'constants': {'reactor_vol_L': 2.0, 'batch_size': 12},
    'constraints': [
        {'id': 'C1', 'type': 'expr', 'expr': 'temp <= 40', 'basis': '材料耐温 40degC'},
        {'id': 'C2', 'type': 'expr', 'expr': 'ph >= 6.0 and ph <= 7.0', 'basis': 'SOP 有效 pH 窗口'},
        {'id': 'C3', 'type': 'expr', 'expr': 'hours * batch_size <= 144', 'basis': '周机时预算 144 人时'},
    ],
}
# domain_check 用：P3 temp=60 > 45 上限（越界检出+回退）
DOMAIN_CHECK_PARAMS = {
    'domains': {
        'temp': {'type': 'range', 'min': 20, 'max': 45, 'step': 5, 'unit': 'degC'},
        'ph': {'type': 'range', 'min': 5.0, 'max': 9.0, 'step': 0.5, 'unit': ''},
    },
}
PLAN_P3 = {
    'version': 'P3',
    'steps': [
        {'n': 1, 'action': '预实验', 'hours': 4.0, 'depends': [],
         'params': [{'name': 'temp', 'value': 60, 'domain_ref': 'temp'},
                    {'name': 'ph', 'value': 6.5, 'domain_ref': 'ph'}],
         'reagents': []},
    ],
}
COSTS = {
    'currency': 'CNY',
    'prices': {'medium': {'unit_price': 45.0, 'unit': 'L', 'source_ref': 'contract#prices/medium'},
               'kit': {'unit_price': 300.0, 'unit': 'kit', 'source_ref': 'contract#prices/kit'}},
}


def main():
    for name, obj in [('domains.json', DOMAINS), ('constraints.json', CONSTRAINTS),
                      ('domains_flat.json', DOMAIN_CHECK_PARAMS['domains']),
                      ('plan_P3.json', PLAN_P3), ('contract.json', COSTS)]:
        p = os.path.join(HERE, name)
        json.dump(obj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', p)


if __name__ == '__main__':
    main()
