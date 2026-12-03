#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reconcile.py — 计数对账器（兼容三种 counts.json 形态）。

用法: python3 reconcile.py counts.json [--out .]

支持:
  1) {"assertions": [{"name": "...", "lhs": N, "rhs": M}, ...]}   ← edit_track_audit.py 产出
  2) {"total": N, "parts": {"a": n1, "b": n2, ...}}
  3) {"left": N, "right": M, "label": "..."}

输出 reconciliation.csv（check / expected / actual / result）。
全部通过退出码 0；任一 FAIL 退出码 1；无可核项退出码 2（不假装通过）。
"""
import argparse
import csv
import json
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('counts', nargs='?', default='counts.json')
    ap.add_argument('--out', default='.')
    a = ap.parse_args()

    if not os.path.isfile(a.counts):
        print('[FATAL] counts 文件不存在: %s' % a.counts)
        return 2
    with open(a.counts, encoding='utf-8') as fh:
        data = json.load(fh)

    rows = []
    ok_all = True

    for asrt in data.get('assertions', []):
        lhs, rhs = asrt.get('lhs'), asrt.get('rhs')
        ok = (lhs == rhs)
        ok_all &= ok
        rows.append([asrt.get('name', 'assertion'), rhs, lhs, 'PASS' if ok else 'FAIL'])

    if 'parts' in data:
        s = sum(data['parts'].values())
        ok = (s == data.get('total'))
        ok_all &= ok
        rows.append(['total_vs_sum_parts', data.get('total'), s, 'PASS' if ok else 'FAIL'])
        for k, v in data['parts'].items():
            rows.append(['part:%s' % k, '', v, 'info'])

    if 'left' in data and 'right' in data:
        ok = (data['left'] == data['right'])
        ok_all &= ok
        rows.append([data.get('label', 'left_vs_right'), data['right'], data['left'],
                     'PASS' if ok else 'FAIL'])

    if not rows:
        print('[FATAL] counts.json 无可核项（缺 assertions/parts/left-right），不视为通过')
        return 2

    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, 'reconciliation.csv')
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['check', 'expected', 'actual', 'result'])
        w.writerows(rows)

    real = [r for r in rows if r[3] != 'info']
    print('reconciliation: %s (%d checks)'
          % ('ALL PASS' if ok_all else 'HAS FAILURES', len(real)))
    for r in real:
        print('  [%s] %s expected=%s actual=%s' % (r[3], r[0], r[1], r[2]))
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())