#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_real_csv.py — 真实电池测试仪导出风格的循环数据（交叉验证用）。

为什么需要它：原 demo 的 CSV 全部是自造的规整列名 + `CC_Chg/CC_DChg` 工步名。
真实测试仪导出的列名与工步编码各家不同，且常带 BOM / 单位后缀 / 前置说明行。
本脚本按各厂商真实导出习惯造 6 组，检验列名归一与工步识别是否真的够用：

  real_neware     Neware BTS：`Cycle ID / Step ID / Step Type / Current(mA) /
                  Capacity(mAh) / Voltage(V)`，工步名 `CCChg` / `CCDChg` / `Rest`
  real_biologic   BioLogic EC-Lab：`cycle number / ox/red / control(V) /
                  I(mA) / Q discharge(mA.h) / Ewe(V)`，工步是 `ox` / `red` 电化学记法
  real_land       LAND CT2001：`Cycle / Step / State / Current(mA) /
                  Capacity(mAh) / Voltage(V)`，State 是数字码 1=充 2=放 3=搁置
  real_arbin      Arbin：`Cycle_Index / Step_Index / Charge_Capacity(Ah) /
                  Discharge_Capacity(Ah) / Current(A) / Voltage(V)`（无工步名列）
  real_bom_head   带 UTF-8 BOM + 前置仪器说明行（真实导出常见，须跳过非表头行）
  real_mahg_mg    比容量 mAh/g + 活性质量以 mg 给出（单位链 mg→g→mAh）

每组配 config.json；真值 expected_real.json 记录每循环充/放容量（mAh）供对账。
"""
import csv
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))

N_CYC = 6
PTS = 12          # 每工步采样点
MASS_MG = 2.5


def gen_truth():
    """真实衰减：首循环放电比容量 155 mAh/g，每循环衰减 1.8%，库伦效率 99.2%。"""
    out = []
    for c in range(1, N_CYC + 1):
        dch_spec = 155.0 * (0.982 ** (c - 1))
        dch_mah = dch_spec * MASS_MG / 1000.0
        chg_mah = dch_mah / 0.992
        out.append({'cycle': c, 'charge_mah': chg_mah, 'discharge_mah': dch_mah})
    return out


TRUTH = gen_truth()


def ramp(total, n=PTS):
    """工步内累积容量单调爬升到 total（末值 = 该工步容量）。"""
    return [total * (i + 1) / n for i in range(n)]


def volt_chg(i, n=PTS):
    return 3.10 + 0.55 * (i + 1) / n


def volt_dch(i, n=PTS):
    return 3.45 - 0.45 * (i + 1) / n


def write_case(name, header, rows, config, encoding='utf-8', preamble=None):
    root = os.path.join(HERE, name)
    os.makedirs(root, exist_ok=True)
    p = os.path.join(root, 'data.csv')
    with open(p, 'w', encoding=encoding, newline='') as fh:
        if preamble:
            for line in preamble:
                fh.write(line + '\n')
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    with open(os.path.join(root, 'config.json'), 'w', encoding='utf-8') as fh:
        json.dump(config, fh, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(root, 'expected_real.json'), 'w', encoding='utf-8') as fh:
        json.dump({'cycles': TRUTH, 'mass_mg': MASS_MG}, fh, ensure_ascii=False, indent=1)
    print('%-16s rows=%3d cols=%s' % (name, len(rows), header))
    return root


BASE_CFG = {'active_mass_mg': MASS_MG, 'capacity_type': 'discharge',
            'capacity_unit': 'mAh', 'coulombic_efficiency': 'discharge/charge',
            'cycle_numbering': 'from_1', 'figure_width_mm': 180,
            'retention_basis': 'first', 'title': 'LiFePO4 half-cell cycling (0.5 C)'}


def case_neware():
    rows = []
    for t in TRUTH:
        c = t['cycle']
        for i, cap in enumerate(ramp(t['charge_mah'])):
            rows.append([c, 1, 'CCChg', 0.5, '%.8f' % cap, '%.4f' % volt_chg(i)])
        rows.append([c, 2, 'Rest', 0.0, '0', '3.4200'])
        for i, cap in enumerate(ramp(t['discharge_mah'])):
            rows.append([c, 3, 'CCDChg', -0.5, '%.8f' % cap, '%.4f' % volt_dch(i)])
    return write_case('real_neware',
                      ['Cycle ID', 'Step ID', 'Step Type', 'Current(mA)',
                       'Capacity(mAh)', 'Voltage(V)'], rows, dict(BASE_CFG))


def case_biologic():
    """EC-Lab：ox=氧化(充电) / red=还原(放电)，容量列只给放电累积。"""
    rows = []
    for t in TRUTH:
        c = t['cycle']
        for i, cap in enumerate(ramp(t['charge_mah'])):
            rows.append([c, 'ox', '%.4f' % volt_chg(i), 0.5, '0', '%.4f' % volt_chg(i)])
        for i, cap in enumerate(ramp(t['discharge_mah'])):
            rows.append([c, 'red', '%.4f' % volt_dch(i), -0.5,
                         '%.8f' % cap, '%.4f' % volt_dch(i)])
    cfg = dict(BASE_CFG)
    return write_case('real_biologic',
                      ['cycle number', 'ox/red', 'control(V)', 'I(mA)',
                       'Q discharge(mA.h)', 'Ewe(V)'], rows, cfg)


def case_land():
    """LAND：State 数字码 1=恒流充电 2=恒流放电 3=搁置。"""
    rows = []
    for t in TRUTH:
        c = t['cycle']
        for i, cap in enumerate(ramp(t['charge_mah'])):
            rows.append([c, 1, 1, 0.5, '%.8f' % cap, '%.4f' % volt_chg(i)])
        rows.append([c, 2, 3, 0.0, '0', '3.4200'])
        for i, cap in enumerate(ramp(t['discharge_mah'])):
            rows.append([c, 3, 2, -0.5, '%.8f' % cap, '%.4f' % volt_dch(i)])
    return write_case('real_land',
                      ['Cycle', 'Step', 'State', 'Current(mA)',
                       'Capacity(mAh)', 'Voltage(V)'], rows, dict(BASE_CFG))


def case_arbin():
    """Arbin：无工步名列，充/放容量分列（Ah），电流单位 A。"""
    rows = []
    for t in TRUTH:
        c = t['cycle']
        for i, cap in enumerate(ramp(t['charge_mah'])):
            rows.append([c, 1, '%.10f' % (cap / 1000.0), '', 0.0005, '%.4f' % volt_chg(i)])
        for i, cap in enumerate(ramp(t['discharge_mah'])):
            rows.append([c, 2, '', '%.10f' % (cap / 1000.0), -0.0005, '%.4f' % volt_dch(i)])
    cfg = dict(BASE_CFG, capacity_unit='Ah')
    return write_case('real_arbin',
                      ['Cycle_Index', 'Step_Index', 'Charge_Capacity(Ah)',
                       'Discharge_Capacity(Ah)', 'Current(A)', 'Voltage(V)'], rows, cfg)


def case_bom_head():
    rows = []
    for t in TRUTH:
        c = t['cycle']
        for i, cap in enumerate(ramp(t['charge_mah'])):
            rows.append([c, 'CC_Chg', 0.5, '%.8f' % cap, '%.4f' % volt_chg(i)])
        for i, cap in enumerate(ramp(t['discharge_mah'])):
            rows.append([c, 'CC_DChg', -0.5, '%.8f' % cap, '%.4f' % volt_dch(i)])
    pre = ['Neware BTS Client v7.5.6 export',
           'Device: BTS-5V10mA  Channel: 1-1  Start: 2026-11-02 09:14:22',
           'Note: capacity is step-accumulated']
    return write_case('real_bom_head',
                      ['Cycle', 'Step_Type', 'Current(mA)', 'Capacity(mAh)', 'Voltage(V)'],
                      rows, dict(BASE_CFG), encoding='utf-8-sig', preamble=pre)


def case_mahg_mg():
    """比容量 mAh/g 列 + 质量 mg（单位链 mg→g）。"""
    rows = []
    for t in TRUTH:
        c = t['cycle']
        cs = t['charge_mah'] / MASS_MG * 1000.0
        ds = t['discharge_mah'] / MASS_MG * 1000.0
        for i, cap in enumerate(ramp(cs)):
            rows.append([c, 'CC_Chg', 0.5, '%.6f' % cap, '%.4f' % volt_chg(i)])
        for i, cap in enumerate(ramp(ds)):
            rows.append([c, 'CC_DChg', -0.5, '%.6f' % cap, '%.4f' % volt_dch(i)])
    cfg = dict(BASE_CFG, capacity_unit='mAh/g')
    return write_case('real_mahg_mg',
                      ['Cycle', 'Step_Type', 'Current(mA)',
                       'Specific capacity (mAh/g)', 'Voltage(V)'], rows, cfg)


def main():
    for fn in (case_neware, case_biologic, case_land, case_arbin,
               case_bom_head, case_mahg_mg):
        fn()
    print('真值首循环 discharge=%.6f mAh, 末循环=%.6f mAh' %
          (TRUTH[0]['discharge_mah'], TRUTH[-1]['discharge_mah']))


if __name__ == '__main__':
    main()