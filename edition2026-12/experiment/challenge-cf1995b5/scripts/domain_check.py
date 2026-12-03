#!/usr/bin/env python3
"""参数域校验（本题必需校验项）。

用法:
    python3 domain_check.py domains.json plan_P1.json [plan_P2.json ...]

domains.json 形如:
    {"temp": {"type":"range","min":4,"max":60,"step":1,"unit":"degC"},
     "ph":   {"type":"enum","values":[6.8,7.0,7.4]},
     "rpm":  {"type":"range","min":100,"max":12000}}

plan_*.json 形如 SKILL.md §3 Step3 结构（steps[].params[] 带 name / value / domain_ref）。
domain_ref 支持 "domain#temp" 或直接 "temp"。

输出 domain_check.csv:
    version,step,param,value,domain,in_domain,fallback,note
每个越界值给出域内最近合法回退值（enum 取最近，range 取端点并对齐 step）。
存在未处置 FAIL 时退出码 1（调用方须回退或标 invalid）。
"""
import csv
import json
import sys


def resolve(domains, ref):
    if ref is None:
        return None, None
    key = str(ref).split('#')[-1]
    return key, domains.get(key)


def check_one(value, dom):
    """返回 (ok, fallback, note)"""
    if dom is None:
        return True, None, 'domain_unbounded'
    t = dom.get('type', 'range')
    try:
        v = float(value)
    except (TypeError, ValueError):
        if t == 'enum':
            ok = value in dom.get('values', [])
            return ok, (dom.get('values') or [None])[0] if not ok else None, 'non_numeric'
        return False, None, 'non_numeric_value'
    if t == 'enum':
        vals = [float(x) for x in dom.get('values', [])]
        if not vals:
            return True, None, 'empty_enum'
        if v in vals:
            return True, None, ''
        near = min(vals, key=lambda x: abs(x - v))
        return False, near, 'not_in_enum'
    lo, hi = dom.get('min'), dom.get('max')
    step = dom.get('step')
    if lo is not None and v < lo:
        fb, note = float(lo), 'below_min'
    elif hi is not None and v > hi:
        fb, note = float(hi), 'above_max'
    else:
        fb, note = v, ''
    if step and lo is not None and note == '':
        k = round((v - float(lo)) / float(step))
        aligned = float(lo) + k * float(step)
        if hi is not None:
            aligned = min(aligned, float(hi))
        if abs(aligned - v) > 1e-9:
            return False, aligned, 'off_step'
    if note:
        return False, fb, note
    return True, None, ''


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    domains = json.load(open(sys.argv[1], encoding='utf-8'))
    rows, fails = [], 0
    for path in sys.argv[2:]:
        plan = json.load(open(path, encoding='utf-8'))
        ver = plan.get('version') or path
        for st in plan.get('steps', []):
            for p in st.get('params', []):
                key, dom = resolve(domains, p.get('domain_ref') or p.get('name'))
                ok, fb, note = check_one(p.get('value'), dom)
                if not ok:
                    fails += 1
                rows.append([ver, st.get('n'), p.get('name'), p.get('value'),
                             key or '', 'PASS' if ok else 'FAIL',
                             '' if fb is None else fb, note])
    with open('domain_check.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['version', 'step', 'param', 'value', 'domain',
                    'in_domain', 'fallback', 'note'])
        w.writerows(rows)
    print('domain_check.csv: %d params checked, %d FAIL' % (len(rows), fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()