#!/usr/bin/env python3
"""三版本可行性评审横向裁决表（本题「versioned_feasibility_review」的核心证据）。

用法:
    python3 version_review_diff.py feasibility_P1.csv feasibility_P2.csv feasibility_P3.csv \
        [--domain domain_check.csv] [--cost cost_sheet.csv] [--schedule schedule.csv]

feasibility_*.csv 需含列: req_id,category,item,status,hard_block,doc_loc
    status 三态: satisfied | gap | unknown
    hard_block: true/false（伦理/安全审批缺失等）
    category 七类: equipment|material|sample|manhour|param_tolerance|exception|ethics_safety

输出 verdict_matrix.csv: version,七类各自三态计数,hard_blocks,gaps,unknown,domain_violations,total_cost,duration_h,level
并打印推荐版本与依据（硬阻断最少 -> 域违规最少 -> 缺口最少 -> 成本最低）。
三版判定完全雷同时告警并以退出码 1 提示复查是否真的逐版核对。
"""
import argparse
import csv
import os
from collections import defaultdict

CATS = ['equipment', 'material', 'sample', 'manhour',
        'param_tolerance', 'exception', 'ethics_safety']
STATES = ['satisfied', 'gap', 'unknown']


def truthy(v):
    return str(v).strip().lower() in ('true', '1', 'yes', 'y')


def load_review(path):
    rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
    cnt = defaultdict(int)
    hard = 0
    for r in rows:
        c = (r.get('category') or '').strip()
        s = (r.get('status') or '').strip()
        cnt[(c, s)] += 1
        if truthy(r.get('hard_block')):
            hard += 1
    return rows, cnt, hard


def load_domain(path):
    d = defaultdict(int)
    if not path or not os.path.exists(path):
        return d
    for r in csv.DictReader(open(path, encoding='utf-8-sig')):
        if (r.get('in_domain') or '').strip().upper() == 'FAIL':
            d[r.get('version')] += 1
    return d


def load_totals(path, marker, col):
    d = {}
    if not path or not os.path.exists(path):
        return d
    for r in csv.DictReader(open(path, encoding='utf-8-sig')):
        if (r.get('item') or r.get('action') or '') == marker:
            try:
                d[r.get('version')] = float(r.get(col) or 0)
            except ValueError:
                pass
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('reviews', nargs='+')
    ap.add_argument('--domain')
    ap.add_argument('--cost')
    ap.add_argument('--schedule')
    a = ap.parse_args()
    dom = load_domain(a.domain)
    costs = load_totals(a.cost, 'SUBTOTAL', 'line_cost')
    durs = load_totals(a.schedule, 'TOTAL_DURATION_H', 'end_h')

    out, sigs, summary = [], [], []
    for path in a.reviews:
        ver = os.path.basename(path).replace('feasibility_', '').replace('.csv', '')
        rows, cnt, hard = load_review(path)
        gaps = sum(cnt[(c, 'gap')] for c in CATS)
        unk = sum(cnt[(c, 'unknown')] for c in CATS)
        dv = dom.get(ver, 0)
        level = 'hold' if (hard or dv) else ('conditional' if (gaps or unk) else 'ready')
        row = [ver]
        for c in CATS:
            row.append('/'.join(str(cnt[(c, s)]) for s in STATES))
        row += [hard, gaps, unk, dv, costs.get(ver, ''), durs.get(ver, ''), level]
        out.append(row)
        sigs.append((level, hard, gaps, unk, dv))
        summary.append({'version': ver, 'level': level, 'hard_blocks': hard,
                        'gaps': gaps, 'unknown': unk, 'domain_violations': dv,
                        'total_cost': costs.get(ver), 'duration_h': durs.get(ver),
                        'requirements_checked': len(rows)})

    with open('verdict_matrix.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['version'] + ['%s(sat/gap/unk)' % c for c in CATS] +
                   ['hard_blocks', 'gaps', 'unknown', 'domain_violations',
                    'total_cost', 'duration_h', 'level'])
        w.writerows(out)

    def rank(s):
        return (s['hard_blocks'], s['domain_violations'], s['gaps'] + s['unknown'],
                s['total_cost'] if s['total_cost'] is not None else float('inf'))

    best = sorted(summary, key=rank)[0] if summary else None
    print('verdict_matrix.csv: %d versions' % len(out))
    for s in summary:
        print('  %s level=%s hard=%d gaps=%d unk=%d domain_fail=%d cost=%s dur=%s'
              % (s['version'], s['level'], s['hard_blocks'], s['gaps'],
                 s['unknown'], s['domain_violations'], s['total_cost'], s['duration_h']))
    identical = len(set(sigs)) == 1 and len(sigs) > 1
    if identical:
        print('WARN all versions have identical verdicts - verify each version was reviewed independently')
    if best:
        print('recommended_version=%s basis=(hard_blocks=%d, domain_violations=%d, gaps+unknown=%d, cost=%s)'
              % (best['version'], best['hard_blocks'], best['domain_violations'],
                 best['gaps'] + best['unknown'], best['total_cost']))
    import json
    json.dump({'versions': summary, 'recommended_version': best['version'] if best else None,
               'identical_verdicts': identical},
              open('verdict_matrix.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    raise SystemExit(1 if identical else 0)


if __name__ == '__main__':
    main()