#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""challenge-cf1995b5（实验方案生成与优化）演示材料生成器。

自造合同单价表 + 三版方案（P1 合规 / P2 超域+缺价 / P3 无依赖环），
非官方基准材料，用于好效果块的实测数字复现。
产物：contract.json / plan_P1.json / plan_P2.json / plan_P3.json。
"""
import json
import os

HERE = os.getcwd()  # 产物生成到当前工作目录（评测可 --work 隔离），不写包内

CONTRACT = {
    'currency': 'CNY',
    'prices': {
        'LB-medium':   {'unit_price': 45.0,  'unit': 'L',    'source_ref': 'contract.json#prices/LB-medium'},
        'antibiotic':  {'unit_price': 220.0, 'unit': 'vial', 'source_ref': 'contract.json#prices/antibiotic'},
        'plate':       {'unit_price': 3.5,   'unit': 'pc',   'source_ref': 'contract.json#prices/plate'},
        'enzyme':      {'unit_price': 860.0, 'unit': 'kit',  'source_ref': 'contract.json#prices/enzyme'},
        'sequencing':  {'unit_price': 55.0,  'unit': 'rxn',  'source_ref': 'contract.json#prices/sequencing'},
    },
    'domains': {
        'temperature': {'type': 'range', 'min': 4, 'max': 42, 'unit': 'C'},
        'incubation_h': {'type': 'range', 'min': 0.5, 'max': 72, 'unit': 'h'},
        'volume_ml': {'type': 'range', 'min': 0.1, 'max': 500, 'unit': 'mL'},
        'operator': {'type': 'enum', 'values': ['A', 'B']},
    },
}


def step(n, action, hours, depends=(), params=(), reagents=()):
    return {'n': n, 'action': action, 'hours': hours, 'depends': list(depends),
            'params': list(params), 'reagents': list(reagents)}


def param(name, value, domain_ref):
    return {'name': name, 'value': value, 'domain_ref': domain_ref}


def reagent(name, ref, amount, unit):
    return {'name': name, 'unit_price_ref': ref, 'amount': amount, 'unit': unit}


P1 = {
    'version': 'P1', 'scenario_type': 'prospective_planning',
    'objective': '大肠杆菌表达菌株构建与诱导表达验证',
    'steps': [
        step(1, '配制 LB 培养基并分装', 1.0,
             params=[param('volume_ml', 250, 'volume_ml'), param('operator', 'A', 'operator')],
             reagents=[reagent('LB 培养基', 'LB-medium', 2.0, 'L')]),
        step(2, '转化与涂板', 2.5, depends=[1],
             params=[param('temperature', 37, 'temperature'), param('operator', 'B', 'operator')],
             reagents=[reagent('抗生素', 'antibiotic', 1.0, 'vial'), reagent('平板', 'plate', 12.0, 'pc')]),
        step(3, '菌落 PCR 鉴定', 3.0, depends=[2],
             reagents=[reagent('酶 kit', 'enzyme', 1.0, 'kit')]),
        step(4, '测序验证', 4.0, depends=[3],
             reagents=[reagent('测序', 'sequencing', 8.0, 'rxn')]),
        step(5, '小量诱导表达', 6.0, depends=[4],
             params=[param('temperature', 16, 'temperature'), param('incubation_h', 16, 'incubation_h')]),
    ],
}

# P2：温度超域（65C > 42C 上限）+ 培养时长超域（96h > 72h）+ 引用合同里没有的试剂
P2 = {
    'version': 'P2', 'scenario_type': 'prospective_planning',
    'objective': '高温诱导加速表达（激进版）',
    'steps': [
        step(1, '配制 LB 培养基并分装', 1.0,
             params=[param('volume_ml', 250, 'volume_ml')],
             reagents=[reagent('LB 培养基', 'LB-medium', 2.0, 'L')]),
        step(2, '转化与涂板', 2.5, depends=[1],
             params=[param('temperature', 65, 'temperature'), param('operator', 'C', 'operator')],
             reagents=[reagent('抗生素', 'antibiotic', 1.0, 'vial')]),
        step(3, '小量诱导表达', 6.0, depends=[2],
             params=[param('temperature', 37, 'temperature'), param('incubation_h', 96, 'incubation_h')],
             reagents=[reagent('专用诱导剂', 'inducer-x', 2.0, 'vial')]),
    ],
}

# P3：带未知依赖（unknown_dep）——排期会登记错误但不崩
P3 = {
    'version': 'P3', 'scenario_type': 'prospective_planning',
    'objective': '复用既有菌种直接表达（依赖缺失版）',
    'steps': [
        step(1, '小量诱导表达', 6.0, depends=[99],
             params=[param('temperature', 16, 'temperature')]),
    ],
}


def main():
    for name, obj in [('contract.json', CONTRACT), ('plan_P1.json', P1),
                      ('plan_P2.json', P2), ('plan_P3.json', P3)]:
        p = os.path.join(HERE, name)
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
        print('wrote', p)


if __name__ == '__main__':
    main()
