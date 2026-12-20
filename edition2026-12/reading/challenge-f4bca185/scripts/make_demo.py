#!/usr/bin/env python3
"""构造 literature-data-cleaner 演示输入（示意数据，非任何正式案例答案）。

真实风格的「脏」抽取记录 CSV（列名不齐/单位混杂/重复录入/未知单位/区间值/
删失值/同键不同值科学冲突/上下文不同的重复实验），配套五件脚本全链路：
  csv_profile（前后 profile）→（字段映射/单位换算演示数据）→
  dedup_context（判定键四态）→ roundtrip_check（反算+量纲）→
  reconcile（计数对账）→ numeric_audit（两文档数字集合比对）

产物全部写 SELFTEST_OUT/临时目录，包内零二进制。
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# 列名风格不一（同义字段）、单位混杂、含脏数据身份
CSV_ROWS = [
    # row_id,material, tensile strength [MPa], hardness HV, temp C, source_ref, batch
    ['r01', 'Ti-6Al-4V', '950', '340', '25', 'Demo2023 p.4 Table 1', 'A'],
    ['r02', 'Ti-6Al-4V', '0.95 GPa', '3.4e2', '25', 'Demo2024 p.7 Table 2', 'A'],   # 与 r01 同上下文同值 → duplicate_record（换算后 950）
    ['r03', 'Ti-6Al-4V', '948', '338', '25', 'Demo2025 p.2 Table 1', 'A'],          # 同键不同值 → scientific_conflict
    ['r04', 'Ti-6Al-4V', '890', '320', '300', 'Demo2023 p.5 Table 3', 'B'],         # 温度不同 → replicate/distinct_context
    ['r05', 'Ti-64', '0.89 GPa', '3.2e2', '300', 'Demo2024 p.9 Table 1', 'B'],      # 同义物质名 Ti-64
    ['r06', 'Ti-6Al-4V', '15-20 MPa', 'unknown units', '25', 'Demo2025 p.11 Fig 3', 'C'],  # 区间值 + 未知单位
    ['r07', 'Ti-6Al-4V', '<50', '290', '25', 'Demo2023 p.12 Table 5', 'C'],         # 删失值
    ['r08', 'Ti-6Al-4V', '', '335', '25', '', 'A'],                                 # 缺失值 + 无来源
]
HEADER = ['row_id', 'material', 'tensile strength [MPa]', 'hardness HV',
          'temp C', 'source_ref', 'batch']

CHANGE_LOG = [  # 换算留痕（original→standardized，formula 单因子线性）
    {'row_id': 'r02', 'field': 'tensile strength [MPa]', 'original': '0.95 GPa',
     'standardized': '950', 'rule_id': 'R-U01', 'from_unit': 'GPa',
     'to_unit': 'MPa', 'formula': 'x*1000'},
    {'row_id': 'r05', 'field': 'tensile strength [MPa]', 'original': '0.89 GPa',
     'standardized': '890', 'rule_id': 'R-U01', 'from_unit': 'GPa',
     'to_unit': 'MPa', 'formula': 'x*1000'},
    {'row_id': 'r02', 'field': 'hardness HV', 'original': '3.4e2',
     'standardized': '340', 'rule_id': 'R-V01', 'from_unit': 'HV',
     'to_unit': 'HV', 'formula': 'x*1'},
    {'row_id': 'r05', 'field': 'hardness HV', 'original': '3.2e2',
     'standardized': '320', 'rule_id': 'R-V01', 'from_unit': 'HV',
     'to_unit': 'HV', 'formula': 'x*1'},
]

# parts 为互斥分类（每行恰好归一类），sum(parts)==total 才能过 reconcile
COUNTS = {'total': 8, 'parts': {'kept_clean': 2,      # r01 r03
                                'duplicate_suggested': 1,  # r02（与 r01 同上下文同值）
                                'replicate_experiment': 2,  # r04 r05（温度 300 条件组）
                                'special_value': 2,   # r06 区间+未知单位 / r07 删失
                                'missing_value': 1}}  # r08（值空且无来源）


def main():
    outd = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_f4bc_demo_')
    os.makedirs(outd, exist_ok=True)
    import csv
    src = os.path.join(outd, 'extraction_raw.csv')
    with open(src, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(CSV_ROWS)
    # change_log（roundtrip 输入，含 from/to/formula 列）
    cl = os.path.join(outd, 'change_log.csv')
    with open(cl, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['row_id', 'field', 'original',
                                           'standardized', 'rule_id',
                                           'from_unit', 'to_unit', 'formula'])
        w.writeheader()
        w.writerows(CHANGE_LOG)
    json.dump(COUNTS, open(os.path.join(outd, 'counts.json'), 'w',
                           encoding='utf-8'), indent=1)
    # numeric_audit 演示：同一抽取记录的两版本文档（数字集合应一致）
    txt_a = os.path.join(outd, 'extract_v1.txt')
    txt_b = os.path.join(outd, 'extract_v2.txt')
    open(txt_a, 'w', encoding='utf-8').write(
        'Ti-6Al-4V tensile 950 MPa hardness 340 HV at 25 C (Demo2023 Table 1).\n'
        'Elevated temperature 300 C: tensile 890 MPa hardness 320 HV.\n')
    open(txt_b, 'w', encoding='utf-8').write(
        'Ti-6Al-4V tensile 950 MPa hardness 340 HV at 25 C (Demo2023 Table 1).\n'
        'Elevated temperature 300 C: tensile 890 MPa hardness 320 HV.\n'
        'Note: raw values 0.95 GPa and 0.89 GPa appear in v2 appendix.\n')

    SK = os.path.dirname(HERE)
    print('demo input ready: %s' % outd)
    print()
    print('# 全链路冒烟（与 SKILL §2/§4 一致）：')
    print('cd %s' % outd)
    print('python3 "%s/scripts/csv_profile.py" extraction_raw.csv row_id'
          % SK)
    print('python3 "%s/scripts/dedup_context.py" extraction_raw.csv '
          '--key material --context "temp C" --source source_ref '
          '--value "tensile strength [MPa]"' % SK)
    print('python3 "%s/scripts/roundtrip_check.py" change_log.csv --tol 1e-6'
          % SK)
    print('python3 "%s/scripts/reconcile.py" counts.json' % SK)
    print('python3 "%s/scripts/numeric_audit.py" extract_v1.txt extract_v2.txt'
          % SK)
    print()
    print('# 预期（真实脏数据，判据应真实触发）：')
    print('  profile：8 行 7 列空值统计真实；reconcile：sum(parts)=8=total')
    print('  scientific_conflict / replicate（温度不同）各态可达；roundtrip：')
    print('  x*1000 反算 PASS、x*1 PASS；reconcile 计数对账；numeric_audit')
    print('  两文档共有数字集合一致（appendix 数字仅单侧登记 ONE_SIDE）。')
    print('  （示意数据，非任何正式案例答案）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
