#!/usr/bin/env python3
"""三方指标对比：论文值 vs 候选方法A实测 vs 候选方法B实测（事前容差判定）。

用法:
    python3 compare_metrics.py metrics_raw.json tolerance_declared.json [--paper paper_values.json]

metrics_raw.json  由 run_candidates.py 产出。
tolerance_declared.json（必须在运行前落盘）:
    {"declared_at":"...","tolerances":[{"metric":"rmse","tolerance":0.02,"type":"abs",
                                       "basis":"论文报告精度两位小数"}]}
paper_values.json（可选）: {"rmse":0.42,"r2":0.91}

输出 comparison.csv:
    metric,paper_value,<各method实测均值>,dev_<m>,dev_AB_max,tolerance,type,within_<m>,note
另出 comparison_summary.json: 每方法 within 计数、synthetic_level、run间波动 vs 方法间差异比。
synthetic_level: both_within_tolerance | <label>_only_within | neither_within | run_failed
方法间差异显著大于 run 间波动（>3倍）时在 note 标 methodological_difference。
"""
import argparse
import csv
import json
import sys


def dev(a, b, typ):
    if a is None or b is None:
        return None
    if typ == 'rel':
        return abs(a - b) / max(abs(b), 1e-12)
    if typ == 'pp':
        return abs(a - b) * 100.0
    return abs(a - b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('metrics')
    ap.add_argument('tolerance')
    ap.add_argument('--paper')
    a = ap.parse_args()
    raw = json.load(open(a.metrics, encoding='utf-8'))
    tj = json.load(open(a.tolerance, encoding='utf-8'))
    paper = json.load(open(a.paper, encoding='utf-8')) if a.paper else {}
    tols = {t['metric']: t for t in tj.get('tolerances', [])}

    labels = list(raw)
    means, spreads, statuses = {}, {}, {}
    for lb, d in raw.items():
        statuses[lb] = d.get('status')
        spreads[lb] = d.get('spread', {}) or {}
        runs = d.get('runs', []) or []
        means[lb] = {}
        if runs:
            for k in runs[0]:
                vals = [r[k] for r in runs if k in r]
                means[lb][k] = round(sum(vals) / len(vals), 12)

    metrics = sorted(set(list(paper) + [k for m in means.values() for k in m] + list(tols)))
    rows, within_cnt = [], {lb: 0 for lb in labels}
    checked = {lb: 0 for lb in labels}
    for m in metrics:
        t = tols.get(m, {})
        tol, typ = t.get('tolerance'), t.get('type', 'abs')
        pv = paper.get(m)
        row = [m, pv]
        devs = {}
        for lb in labels:
            v = means[lb].get(m)
            row.append(v)
            d = dev(v, pv, typ) if pv is not None else None
            devs[lb] = d
            row.append(round(d, 12) if d is not None else '')
        vals = [means[lb].get(m) for lb in labels if means[lb].get(m) is not None]
        dab = round(max(vals) - min(vals), 12) if len(vals) > 1 else ''
        row += [dab, tol, typ]
        notes = []
        for lb in labels:
            d = devs[lb]
            if pv is None:
                row.append('')
            elif d is None:
                row.append('NO_VALUE')
            elif tol is None:
                row.append('NO_TOLERANCE')
                notes.append('%s: 该指标未事前声明容差' % lb)
            else:
                ok = d <= tol
                row.append('YES' if ok else 'NO')
                checked[lb] += 1
                if ok:
                    within_cnt[lb] += 1
        if isinstance(dab, float) and dab > 0:
            mx = max([spreads[lb].get(m, 0) for lb in labels] or [0])
            if mx > 0 and dab > 3 * mx:
                notes.append('methodological_difference: 方法间差异 %.6g 为 run间波动 %.6g 的 %.1f 倍'
                             % (dab, mx, dab / mx))
            elif mx == 0:
                notes.append('run间波动为0或未测，方法间差异 %.6g 需重复运行确认' % dab)
        for lb in labels:
            if statuses[lb] != 'ok':
                notes.append('%s status=%s' % (lb, statuses[lb]))
        row.append('; '.join(notes))
        rows.append(row)

    with open('comparison.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        head = ['metric', 'paper_value']
        for lb in labels:
            head += [lb, 'dev_%s' % lb]
        head += ['dev_AB_max', 'tolerance', 'type'] + ['within_%s' % lb for lb in labels] + ['note']
        w.writerow(head)
        w.writerows(rows)

    ok_labels = [lb for lb in labels if checked[lb] > 0 and within_cnt[lb] == checked[lb]]
    if not any(statuses[lb] == 'ok' for lb in labels):
        level = 'run_failed'
    elif len(ok_labels) == len(labels) and labels:
        level = 'both_within_tolerance' if len(labels) == 2 else 'all_within_tolerance'
    elif len(ok_labels) == 1:
        level = '%s_only_within' % ok_labels[0]
    elif not ok_labels:
        level = 'neither_within'
    else:
        level = 'partial_within'
    summary = {'synthetic_level': level, 'within_counts': within_cnt,
               'checked_counts': checked, 'statuses': statuses,
               'scope': 'organizer_synthetic_only'}
    json.dump(summary, open('comparison_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('comparison.csv: %d metrics; synthetic_level=%s' % (len(rows), level))
    for lb in labels:
        print('  %s within=%d/%d status=%s' % (lb, within_cnt[lb], checked[lb], statuses[lb]))
    sys.exit(0)


if __name__ == '__main__':
    main()