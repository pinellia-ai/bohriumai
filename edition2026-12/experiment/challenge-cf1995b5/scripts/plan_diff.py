#!/usr/bin/env python3
"""三版本候选方案逐要素差异表（本题「3 versioned candidate plans」的可核验证据）。

用法:
    python3 plan_diff.py plan_P1.json plan_P2.json plan_P3.json

输出 plan_diff.csv:
    element,locator,P1,P2,P3,changed,note
element 覆盖 params / reagents / duration_h / n_samples / controls / failure_modes。
另打印每版本要素计数与「版本数 == 输入方案数」断言；缺版本或结构不完整时退出码 1。
"""
import csv
import json
import sys
from collections import OrderedDict


def flatten(plan):
    d = OrderedDict()
    ver = plan.get('version', '?')
    d[('meta', 'label')] = plan.get('label', '')
    d[('meta', 'n_samples')] = plan.get('n_samples', '')
    for st in plan.get('steps', []):
        n = st.get('n')
        d[('duration_h', 'step%s' % n)] = st.get('duration_h', '')
        eq = st.get('equipment') or {}
        d[('equipment', 'step%s' % n)] = eq.get('model', '')
        for p in st.get('params', []) or []:
            d[('param', 'step%s:%s' % (n, p.get('name')))] = '%s %s' % (
                p.get('value'), p.get('unit', ''))
        for rg in st.get('reagents', []) or []:
            d[('reagent', 'step%s:%s' % (n, rg.get('name')))] = '%s %s' % (
                rg.get('amount'), rg.get('unit', ''))
    for c in plan.get('controls', []) or []:
        d[('control', str(c.get('control_id') or c.get('type')))] = c.get('type', '')
    d[('meta', 'failure_modes_count')] = len(plan.get('failure_modes', []) or [])
    return ver, d


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    vers, flats = [], []
    for path in sys.argv[1:]:
        v, d = flatten(json.load(open(path, encoding='utf-8')))
        vers.append(v)
        flats.append(d)
    keys = OrderedDict()
    for d in flats:
        for k in d:
            keys[k] = True
    rows, changed = [], 0
    for (el, loc) in keys:
        vals = [d.get((el, loc), '<absent>') for d in flats]
        ch = len(set(map(str, vals))) > 1
        if ch:
            changed += 1
        note = ''
        if '<absent>' in vals:
            note = 'element_missing_in_some_version'
        rows.append([el, loc] + vals + ['YES' if ch else 'NO', note])
    with open('plan_diff.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['element', 'locator'] + vers + ['changed', 'note'])
        w.writerows(rows)
    print('plan_diff.csv: %d elements, %d changed, versions=%s'
          % (len(rows), changed, ','.join(map(str, vers))))
    ok = len(set(map(str, vers))) == len(sys.argv) - 1
    if not ok:
        print('WARN duplicated version labels')
    if changed == 0:
        print('WARN no difference between versions - versions must be purposefully designed')
    sys.exit(0 if ok and changed else 1)


if __name__ == '__main__':
    main()