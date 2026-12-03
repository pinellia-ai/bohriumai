#!/usr/bin/env python3
"""ranking_recompute_audit.py — 排序可重算与可解释性审计（R1-R8）。

本题专属：得分构成可重算（判据权重×命中分逐项复算）、平局处理显式且确定性、
关键文献前置（高匹配不被标题词面噪声压到 40 位后）、被归并记录不得独立占位、
每条排序理由一句话可读、k 值口径明确、换权重可重排（判据与得分分离）。
纯 Python3 标准库，确定性输出（同分按 record_id 字典序）。

用法:
  python3 ranking_recompute_audit.py --case case.json --screening screening.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import sys

TOL = 1e-6


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--screening', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--top-k', type=int, default=5, help='关键文献前置核验的 k 值')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        scr = strict_load(args.screening)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    records = case.get('records') or case.get('candidates') or []
    criteria = scr.get('criteria') or []
    screening = scr.get('screening') or []
    ranked = scr.get('ranked_list') or []
    dedup = scr.get('dedup_log') or []
    if not ranked and not screening:
        print('EMPTY_INPUT: 无筛选/排序产物，无法审计')
        write_csv(os.path.join(args.out, 'ranking_audit.csv'),
                  ['rank', 'record_id', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    weights = {str(c.get('criterion_id', '')): c.get('weight') for c in criteria}
    s_by_rid = {str(s.get('record_id', '')): s for s in screening}
    merged_ids = {str(m) for d in dedup for m in (d.get('merged') or [])}
    by_rid = {str(r.get('record_id', '')): r for r in records}

    # R1 rank 连续从 1 起、无重复
    ranks = [r.get('rank') for r in ranked]
    if ranks != list(range(1, len(ranked) + 1)):
        issues.append(f'rank_sequence_bad:{ranks[:10]}')
    rids = [str(r.get('record_id', '')) for r in ranked]
    if len(rids) != len(set(rids)):
        issues.append('ranked_duplicate_record')

    # R2 被归并记录不得独立占位
    for rid in sorted(set(rids) & merged_ids):
        issues.append(f'merged_record_ranked:{rid}（归并后不得独立占位）')
        rows.append(['', rid, 'FAIL', 'merged_record_ranked'])

    # R3 得分逐项复算：score == sum(weight[c] * breakdown[c])
    recomputed = {}
    for r in sorted(ranked, key=lambda x: x.get('rank', 0)):
        rid = str(r.get('record_id', ''))
        rissues = []
        s = s_by_rid.get(rid)
        if s is None:
            rissues.append('ranked_without_screening（排序须建立在筛选之上）')
            rows.append([r.get('rank'), rid, 'FAIL', ';'.join(rissues)])
            issues.extend(f'{rid}: {i}' for i in rissues)
            continue
        breakdown = s.get('score_breakdown') or {}
        score = s.get('score')
        calc = 0.0
        calc_ok = True
        for c in sorted(breakdown):
            w = weights.get(c)
            v = breakdown[c]
            if not isinstance(w, (int, float)) or not isinstance(v, (int, float)):
                rissues.append(f'breakdown_non_numeric:{c}')
                calc_ok = False
                continue
            if not (0 <= v <= 1):
                rissues.append(f'breakdown_out_of_range:{c}={v}')
            calc += w * v
        if calc_ok and isinstance(score, (int, float)):
            if abs(calc - score) > TOL:
                rissues.append(f'score_not_recomputable:reported={score:.6f},calc={calc:.6f}')
            recomputed[rid] = calc
        elif not isinstance(score, (int, float)):
            rissues.append('score_missing_or_non_numeric')
        # R4 排序理由一句话可读且非空
        reason = str(r.get('one_line_reason', '')).strip()
        if not reason:
            rissues.append('reason_empty（每条排序须可解释）')
        elif len(reason) > 200:
            rissues.append(f'reason_not_one_line:len={len(reason)}')
        # R5 排序分与筛选分一致
        rs = r.get('score')
        if isinstance(rs, (int, float)) and isinstance(score, (int, float)) and abs(rs - score) > TOL:
            rissues.append('rank_score_mismatch_screening')
        ok = not rissues
        rows.append([r.get('rank'), rid, 'PASS' if ok else 'FAIL', ';'.join(rissues)])
        issues.extend(f'{rid}: {i}' for i in rissues)

    # R6 单调不增 + 平局处理确定性（同分按 record_id 字典序）
    tie_rule = str(scr.get('tie_break', '')).strip()
    if not tie_rule:
        issues.append('tie_break_unspecified（平局处理须显式声明）')
    prev = None
    for r in sorted(ranked, key=lambda x: x.get('rank', 0)):
        rid = str(r.get('record_id', ''))
        sc = recomputed.get(rid, r.get('score'))
        if not isinstance(sc, (int, float)):
            continue
        if prev is not None:
            pr, psc, pid = prev
            if sc > psc + TOL:
                issues.append(f'rank_not_monotonic:rank{pr}({psc:.4f})<rank{r.get("rank")}({sc:.4f})')
            elif abs(sc - psc) <= TOL and tie_rule in ('record_id', 'record_id_asc', 'id'):
                if rid < pid:
                    issues.append(f'tie_break_violated:{pid}>{rid}（同分须按 record_id 字典序）')
        prev = (r.get('rank'), sc, rid)

    # R7 关键文献前置：relevant 且全判据高匹配者不得沉底
    k = args.top_k
    key_candidates = []
    for rid in sorted(s_by_rid):
        s = s_by_rid[rid]
        if rid in merged_ids:
            continue
        bd = s.get('score_breakdown') or {}
        if s.get('verdict') == 'relevant' and bd and all(
                isinstance(v, (int, float)) and v >= 0.8 for v in bd.values()):
            key_candidates.append(rid)
    topk = set(rids[:k])
    n_ranked = len(ranked)
    for rid in key_candidates:
        pos = rids.index(rid) + 1 if rid in rids else None
        if pos is None:
            issues.append(f'key_paper_unranked:{rid}（高匹配关键文献须进排序）')
            rows.append(['', rid, 'FAIL', 'key_paper_unranked'])
            continue
        # 关键文献应进前 k；候选集本身不足 k 条时按全部条目数放宽
        eff_k = min(k, n_ranked)
        if rid not in topk and pos > eff_k:
            issues.append(f'key_paper_buried:{rid}:pos={pos}>k={eff_k}（关键文献不得沉底）')
            rows.append(['', rid, 'FAIL', f'key_paper_buried:pos={pos}'])

    # R8 换权重可重排：判据与得分分离存储（criteria 独立 + breakdown 独立即满足）
    if criteria and not any(s.get('score_breakdown') for s in screening):
        issues.append('score_not_separable（无 breakdown，换权重无法重排）')

    # 重排演示产物：用等权重替代原权重，验证可重算性（确定性）
    if criteria:
        eq_w = 1.0 / len(criteria)
        rerank = []
        for rid in sorted(s_by_rid):
            if rid in merged_ids:
                continue
            bd = s_by_rid[rid].get('score_breakdown') or {}
            sc = sum(eq_w * v for v in bd.values() if isinstance(v, (int, float)))
            rerank.append((-round(sc, 9), rid))
        rerank.sort()
        write_csv(os.path.join(args.out, 'rerank_equal_weight.csv'),
                  ['rank', 'record_id', 'equal_weight_score'],
                  [[i + 1, rid, -ns] for i, (ns, rid) in enumerate(rerank)])

    write_csv(os.path.join(args.out, 'ranking_audit.csv'),
              ['rank', 'record_id', 'verdict', 'issues'], rows)
    summary = {
        'ranked': len(ranked), 'recomputed': len(recomputed), 'top_k': k,
        'key_candidates': sorted(key_candidates), 'tie_break': tie_rule,
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'ranking_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'ranking_recompute_audit: ranked={len(ranked)} recomputed={len(recomputed)} '
          f'key={len(key_candidates)} top_k={k} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())