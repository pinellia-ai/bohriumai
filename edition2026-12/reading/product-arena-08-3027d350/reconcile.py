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
    # v3：对账结论写回 result.verification（若 result.json 已存在；合并保留 verbatim 键）
    rp = os.path.join(a.out, 'result.json')
    try:
        with open(rp, encoding='utf-8') as fh:
            res = json.load(fh)
    except (OSError, ValueError, UnicodeDecodeError):
        res = None
    if isinstance(res, dict):
        ver = res.get('verification')
        ver = dict(ver) if isinstance(ver, dict) else {}
        ver['reconciliation'] = {'report': 'reconciliation.csv',
                                 'checks': len(real), 'all_pass': bool(ok_all),
                                 'fails': [r[0] for r in real if r[3] == 'FAIL']}
        vb = ver.get('verbatim')
        vb_pass = isinstance(vb, dict) and vb.get('all_pass')
        # all_pass 须两项核验都真实通过；verbatim 未跑（pending）时不得声称全过
        ver['all_pass'] = bool(ok_all) and bool(vb_pass)
        res['verification'] = ver
        res['reconciliation'] = {'checks': len(real), 'all_pass': bool(ok_all)}
        # evidence 同步刷新（对账后 evidence 才真实；v4 对账三件套）
        ev = res.get('evidence')
        ev = dict(ev) if isinstance(ev, dict) else {}
        ev['reconciliation_checks'] = len(real)
        ev['reconciliation_all_pass'] = bool(ok_all)
        ev['verification_all_pass'] = ver.get('all_pass') if isinstance(ver.get('all_pass'), bool) else None
        res['evidence'] = ev
        if not ok_all:
            res['status'] = 'partial'
        with open(rp, 'w', encoding='utf-8') as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)

    print('reconciliation: %s (%d checks)'
          % ('ALL PASS' if ok_all else 'HAS FAILURES', len(real)))
    for r in real:
        print('  [%s] %s expected=%s actual=%s' % (r[3], r[0], r[1], r[2]))
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())