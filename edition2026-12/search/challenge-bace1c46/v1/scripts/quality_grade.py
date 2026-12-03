#!/usr/bin/env python3
"""研究质量条目评价与可解释分级（本题「证据定位 + 偏倚四态 + 分级阈值」的量化证据）。

用法:
    python3 quality_grade.py items.csv [--rubric rubric.json] [--review review.csv]

items.csv 列:
    item_id,domain,question,judgment,evidence_quote,locator,weight
    judgment 四态（严格区分，不合并）:
        present      明确存在该偏倚/缺陷
        possible     可能存在（有迹象但不确证）
        not_seen     未见迹象（有足够证据表明不存在）
        insufficient 证据不足（材料未报告，无法判断）—— 与 not_seen 严格区分！
    evidence_quote: 原文逐字短句（insufficient 可为空但须说明查过哪里）
    locator: 页/段/句/表号（句子级或表格级，不能只到章节）

rubric.json（可选，默认内置）:
    {"domains":{"design":{"weight":3},"sampling":{"weight":2},...},
     "thresholds":{"high":0.5,"some":0.2},
     "insufficient_cap":"some",   # 证据不足占比过高时等级封顶
     "insufficient_ratio_cap":0.4}

分级算法（可解释，不是孤立标签）:
    risk_score = Σ(weight × factor) / Σ(weight)
        present=1.0  possible=0.5  not_seen=0.0  insufficient=0.5（保守计入，单列统计）
    grade = high (score >= high阈值) | some (>= some阈值) | low
    若 insufficient 加权占比 > cap -> 等级封顶为 insufficient_cap 并标 evidence_limited
    每条 grade 附「由哪些域贡献了多少分」的分解表，可复算。

review.csv（可选，人工复核）列: item_id,reviewer_judgment,reason
    与初判不一致的记 disagreement，按 reviewer 优先裁决并留痕，沉淀为 rubric 改进建议。

产物:
    quality_matrix.csv  item_id,domain,judgment,weight,factor,contribution,locator,evidence_quote
    domain_scores.csv   domain,n_items,present,possible,not_seen,insufficient,weighted_score
    grade_breakdown.csv 分级推导每一步（总分/阈值/封顶规则/最终等级）
    disagreements.csv   人工复核分歧与裁决
    quality_summary.json 各态计数、证据定位覆盖率、分级与依据、复核分歧数
    counts.json         供 reconcile.py 断言 条目数 = 四态计数之和
存在句子级定位缺失时告警；insufficient 被误标 not_seen 的风险由四态强制区分防住。
"""
import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict

FACTOR = {'present': 1.0, 'possible': 0.5, 'not_seen': 0.0, 'insufficient': 0.5}
DEFAULT_RUBRIC = {
    'domains': {'design': {'weight': 3}, 'sampling': {'weight': 2},
                'measurement': {'weight': 2}, 'analysis': {'weight': 2},
                'reporting': {'weight': 1}},
    'thresholds': {'high': 0.5, 'some': 0.2},
    'insufficient_cap': 'some',
    'insufficient_ratio_cap': 0.4,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('items')
    ap.add_argument('--rubric')
    ap.add_argument('--review')
    a = ap.parse_args()
    R = DEFAULT_RUBRIC
    if a.rubric and os.path.exists(a.rubric):
        R = json.load(open(a.rubric, encoding='utf-8'))
    items = list(csv.DictReader(open(a.items, encoding='utf-8-sig')))

    rev = {}
    if a.review and os.path.exists(a.review):
        for r in csv.DictReader(open(a.review, encoding='utf-8-sig')):
            rev[r['item_id']] = r

    matrix, dis = [], []
    jc = Counter()
    dom = defaultdict(lambda: {'n': 0, 'w': 0.0, 'ws': 0.0, 'ins_w': 0.0,
                               'present': 0, 'possible': 0, 'not_seen': 0, 'insufficient': 0})
    unlocatable = []
    total_w = total_ws = ins_w = 0.0
    for it in items:
        iid = it.get('item_id')
        d = (it.get('domain') or 'other').strip()
        j = (it.get('judgment') or '').strip().lower()
        if j not in FACTOR:
            j = 'insufficient'
        if iid in rev:
            rj = (rev[iid].get('reviewer_judgment') or '').strip().lower()
            if rj in FACTOR and rj != j:
                dis.append([iid, j, rj, rev[iid].get('reason', ''),
                            'reviewer_priority', 'rubric_refinement_candidate'])
                j = rj
        w = float(it.get('weight') or R.get('domains', {}).get(d, {}).get('weight', 1))
        fac = FACTOR[j]
        contrib = w * fac
        jc[j] += 1
        D = dom[d]
        D['n'] += 1
        D[j] += 1
        D['w'] += w
        D['ws'] += contrib
        if j == 'insufficient':
            D['ins_w'] += w
            ins_w += w
        total_w += w
        total_ws += contrib
        loc = (it.get('locator') or '').strip()
        q = (it.get('evidence_quote') or '').strip()
        if j != 'insufficient' and (not loc or not q):
            unlocatable.append(iid)
        matrix.append([iid, d, j, w, fac, round(contrib, 4), loc, q])

    score = total_ws / total_w if total_w else 0.0
    th = R.get('thresholds', {})
    grade = 'high' if score >= th.get('high', 0.5) else (
        'some' if score >= th.get('some', 0.2) else 'low')
    ins_ratio = ins_w / total_w if total_w else 0.0
    cap = R.get('insufficient_ratio_cap', 0.4)
    capped = ins_ratio > cap
    final = R.get('insufficient_cap', 'some') if capped else grade

    def dump(path, head, data):
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(data)

    dump('quality_matrix.csv',
         ['item_id', 'domain', 'judgment', 'weight', 'factor', 'contribution',
          'locator', 'evidence_quote'], matrix)
    dump('domain_scores.csv',
         ['domain', 'n_items', 'present', 'possible', 'not_seen', 'insufficient',
          'weight_sum', 'weighted_score'],
         [[d, v['n'], v['present'], v['possible'], v['not_seen'], v['insufficient'],
           round(v['w'], 4), round(v['ws'] / v['w'], 6) if v['w'] else 0]
          for d, v in sorted(dom.items())])
    breakdown = [
        ['weighted_sum', round(total_ws, 6), 'Σ(weight×factor)'],
        ['weight_total', round(total_w, 6), 'Σ(weight)'],
        ['risk_score', round(score, 6), 'weighted_sum / weight_total'],
        ['threshold_high', th.get('high', 0.5), 'score >= this -> high'],
        ['threshold_some', th.get('some', 0.2), 'score >= this -> some'],
        ['raw_grade', grade, 'by thresholds'],
        ['insufficient_weight_ratio', round(ins_ratio, 6), 'insufficient 加权占比'],
        ['insufficient_cap_threshold', cap, 'ratio > this -> 等级封顶'],
        ['capped', str(capped), 'evidence_limited' if capped else 'no'],
        ['final_grade', final, '封顶后等级' if capped else '同 raw_grade'],
    ]
    dump('grade_breakdown.csv', ['step', 'value', 'rule'], breakdown)
    dump('disagreements.csv',
         ['item_id', 'initial', 'reviewer', 'reason', 'resolution', 'follow_up'], dis)

    located = sum(1 for r in matrix if r[6] and (r[7] or r[2] == 'insufficient'))
    summary = {'items': len(items), 'judgment_counts': dict(jc),
               'risk_score': round(score, 6), 'raw_grade': grade, 'final_grade': final,
               'evidence_limited': capped,
               'insufficient_weight_ratio': round(ins_ratio, 6),
               'locator_coverage': round(located / len(items), 6) if items else None,
               'unlocatable_items': unlocatable,
               'review_disagreements': len(dis),
               'domains': {d: round(v['ws'] / v['w'], 6) if v['w'] else 0
                           for d, v in dom.items()}}
    json.dump(summary, open('quality_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump({'total': len(items), 'parts': dict(jc)},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('quality_matrix.csv: %d items, judgments=%s' % (len(items), dict(jc)))
    print('  risk_score=%.4f grade=%s%s (insufficient_ratio=%.3f)'
          % (score, final, ' [evidence_limited]' if capped else '', ins_ratio))
    if unlocatable:
        print('  WARN unlocatable items (缺句子级定位或原文引用): %s' % unlocatable)
    if dis:
        print('  disagreements.csv: %d 条人工复核分歧已裁决并留痕' % len(dis))
    sys.exit(0)


if __name__ == '__main__':
    main()