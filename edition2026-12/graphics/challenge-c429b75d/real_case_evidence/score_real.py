#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实风格图恢复精度对账：data.csv vs truth.json。

对每个系列：按 x 匹配最近真值点，算 y 的相对误差（相对该系列 y 跨度）。
这是 grader 的 result_fidelity 口径近似 —— 跑通不等于数据对。
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_csv(p):
    out = {}
    with open(p, newline='', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            out.setdefault(r['series'], []).append(
                (float(r['x']), float(r['y'])))
    for k in out:
        out[k].sort()
    return out


def score(case, outdir):
    truth = json.load(open(os.path.join(HERE, case, 'truth.json')))
    got = load_csv(os.path.join(outdir, 'data.csv'))
    rows = []
    for name, pts in truth.items():
        gp = got.get(name, [])
        if not gp:
            rows.append((name, len(pts), 0, None, None, 'MISSING_SERIES'))
            continue
        ys = [p[1] for p in pts]
        span = max(ys) - min(ys) or 1.0
        errs = []
        for tx, ty in pts:
            # 最近 x 的恢复点
            best = min(gp, key=lambda g: abs(g[0] - tx))
            if abs(best[0] - tx) > (pts[-1][0] - pts[0][0]) / len(pts) * 1.5:
                continue
            errs.append(abs(best[1] - ty) / span)
        if not errs:
            rows.append((name, len(pts), len(gp), None, None, 'NO_X_MATCH'))
            continue
        errs.sort()
        med = errs[len(errs) // 2]
        mx = errs[-1]
        verdict = 'PASS' if med < 0.02 else ('WEAK' if med < 0.08 else 'FAIL')
        rows.append((name, len(pts), len(gp), med, mx, verdict))
    return rows


def main():
    cases = sys.argv[1:] or ['real_linear_grid', 'real_log_grid',
                             'real_bars_grid', 'real_fraction',
                             'real_open_spines', 'real_jpg']
    allpass = True
    for c in cases:
        outdir = f'/tmp/out_{c}'
        if not os.path.isfile(os.path.join(outdir, 'data.csv')):
            print(f'{c:20s} NO data.csv')
            allpass = False
            continue
        rows = score(c, outdir)
        print(f'--- {c}')
        for name, nt, ng, med, mx, v in rows:
            if med is None:
                print(f'    {name:6s} truth={nt:3d} got={ng:4d}  {v}')
                allpass = False
            else:
                print(f'    {name:6s} truth={nt:3d} got={ng:4d} '
                      f'median_rel_err={med:.4f} max={mx:.4f}  {v}')
                if v == 'FAIL':
                    allpass = False
    print('\nOVERALL:', 'ALL PASS' if allpass else 'HAS FAIL')
    return 0 if allpass else 1


if __name__ == '__main__':
    sys.exit(main())