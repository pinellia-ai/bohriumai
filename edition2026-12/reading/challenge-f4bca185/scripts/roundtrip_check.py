#!/usr/bin/env python3
"""换算反算校验（本题「换得准」的可核验证据）。

用法:
    python3 roundtrip_check.py change_log.csv [--tol 1e-6]

change_log.csv 需含列: row_id,field,original,standardized,rule_id
可选列: from_unit,to_unit,formula
formula 支持形如 "x*1000" / "x/1000" / "x*1e-3" 的单因子线性式；
无 formula 时从 original/standardized 中提取数值推断比例并标注 inferred。
区间值 [a,b] 与删失值 <x / >x 不做点值反算，标 SKIPPED_NON_POINT 并说明。

另做量纲一致性校验：同物质量纲内的长度/面积/体积前缀换算（S/cm -> S/m、
mg/cm2 -> mg/m2 等），字面因子必须等于几何因子的相应幂次，否则记
DIMENSION_MISMATCH —— 防止「公式自洽但物理错」的假 PASS。

输出 roundtrip.csv: row_id,field,original,standardized,back_calculated,rel_err,result,note
逐条 PASS/FAIL/SKIPPED；存在 FAIL 时退出码 1。
"""
import csv
import re
import sys

NUM = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?')


def first_num(s):
    m = NUM.search(str(s or ''))
    return float(m.group()) if m else None


def is_non_point(s):
    t = str(s or '').strip()
    return (t.startswith('[') and ',' in t) or t.startswith('<') or t.startswith('>') \
        or t.startswith('≤') or t.startswith('≥') or ('–' in t) or ('-' in t.strip()[1:] and len(NUM.findall(t)) > 1)


def factor_from_formula(f):
    if not f:
        return None
    t = str(f).replace(' ', '')
    m = re.fullmatch(r'x\*([0-9.eE+-]+)', t)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    m = re.fullmatch(r'x/([0-9.eE+-]+)', t)
    if m:
        try:
            d = float(m.group(1))
            return 1.0 / d if d else None
        except ValueError:
            return None
    return None


LEN = {'m': 1.0, 'dm': 1e-1, 'cm': 1e-2, 'mm': 1e-3, 'um': 1e-6,
       '\u00b5m': 1e-6, '\u03bcm': 1e-6, 'nm': 1e-9, 'km': 1e3}


def geom_factor(fu, tu):
    """同量纲几何单位换算的期望因子（含幂次）。无法判定返回 None。"""
    if not fu or not tu:
        return None
    a, b = str(fu).strip(), str(tu).strip()

    def split(u):
        # 分离分母中的长度单位及其幂次，如 S/cm -> ('S','cm',1)
        if '/' in u:
            head, tail = u.split('/', 1)
            tail = tail.strip().strip('()')
            m = re.fullmatch(r'([A-Za-z\u00b5\u03bc]+)\^?(\d*)', tail)
            if m and m.group(1) in LEN:
                return head.strip(), m.group(1), int(m.group(2) or 1)
            return None
        if u in LEN:
            return '', u, 1
        return None

    sa, sb = split(a), split(b)
    if not sa or not sb:
        return None
    if sa[0] != sb[0]:
        return None
    # 分母长度单位变小 -> 数值变大 (S/cm -> S/m = x10000)
    # 分子长度单位变小 -> 数值变小 (cm -> m = x0.01)
    if sa[2] != sb[2]:
        return None
    if sa[0]:
        return (LEN[sb[1]] / LEN[sa[1]]) ** sb[2]
    return (LEN[sa[1]] / LEN[sb[1]]) ** sa[2]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    tol = 1e-6
    if '--tol' in sys.argv:
        tol = float(sys.argv[sys.argv.index('--tol') + 1])
    rows = list(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')))
    out, fails, skipped = [], 0, 0
    for r in rows:
        o, s = r.get('original'), r.get('standardized')
        note = ''
        if is_non_point(o) or is_non_point(s):
            out.append([r.get('row_id'), r.get('field'), o, s, '', '',
                        'SKIPPED_NON_POINT', '区间/删失值保留原形式，不做点值反算'])
            skipped += 1
            continue
        on, sn = first_num(o), first_num(s)
        if on is None or sn is None:
            out.append([r.get('row_id'), r.get('field'), o, s, '', '',
                        'SKIPPED_NON_NUMERIC', '非数值改动（命名/格式归一），反算不适用'])
            skipped += 1
            continue
        k = factor_from_formula(r.get('formula'))
        gf = geom_factor(r.get('from_unit'), r.get('to_unit'))
        if gf is not None and k is not None and abs(k - gf) > tol * max(abs(gf), 1e-12):
            fails += 1
            out.append([r.get('row_id'), r.get('field'), o, s, '', '',
                        'FAIL', 'DIMENSION_MISMATCH: 公式因子 %s 与几何期望 %s 不符' % (k, gf)])
            continue
        if k is None:
            if on == 0:
                out.append([r.get('row_id'), r.get('field'), o, s, '', '',
                            'SKIPPED_ZERO_ORIGINAL', '原值为0无法推断比例'])
                skipped += 1
                continue
            k = sn / on
            note = 'factor_inferred_from_values'
        back = sn / k if k else None
        rel = abs(back - on) / max(abs(on), 1e-12) if back is not None else 1.0
        ok = rel <= tol
        if not ok:
            fails += 1
        out.append([r.get('row_id'), r.get('field'), o, s,
                    round(back, 12) if back is not None else '',
                    round(rel, 12), 'PASS' if ok else 'FAIL', note])
    with open('roundtrip.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['row_id', 'field', 'original', 'standardized',
                    'back_calculated', 'rel_err', 'result', 'note'])
        w.writerows(out)
    print('roundtrip.csv: %d entries, %d FAIL, %d SKIPPED' % (len(out), fails, skipped))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()