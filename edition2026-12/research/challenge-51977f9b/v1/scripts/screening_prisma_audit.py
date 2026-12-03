#!/usr/bin/env python3
"""screening_prisma_audit.py — 两轮筛选记录与 PRISMA 计数对账审计（R1-R8）。

本题专属（筛选记录环节）：题录轮+全文轮逐条结论/排除理由/判定人、
PRISMA 计数流首尾对账（识别→去重→题录筛后→全文筛后→纳入）、
排除理由须引标准号+原文依据、纳入集可追溯可重算、
去重组真实同一性、全文缺失降级声明。
纯 Python3 标准库，确定性输出。

用法:
  python3 screening_prisma_audit.py --case case.json --review review.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

ROUNDS = ('title', 'fulltext')
DECISIONS = ('included', 'excluded')


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def norm_title(s):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', str(s).lower())


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--review', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        rv = strict_load(args.review)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    records = case.get('records') or []
    screening = rv.get('screening_log') or []
    prisma = rv.get('prisma_counts') or {}
    dedup = rv.get('dedup_log') or []
    if not records and not screening:
        print('EMPTY_INPUT: 语料/筛选记录全空，无法审计')
        write_csv(os.path.join(args.out, 'screening_audit.csv'),
                  ['paper', 'round', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    by_rid = {str(r.get('record_id', '')): r for r in records}
    protocol = rv.get('protocol') or {}
    crit_ids = {str(c.get('id', '')) for c in (protocol.get('criteria') or [])}

    # R1 PRISMA 计数流首尾对账（脚本重算）
    n_identified = len(records)
    merged_ids = {str(m) for d in dedup for m in (d.get('merged') or [])}
    n_deduped = n_identified - len(merged_ids)
    title_in = {str(s.get('paper')) for s in screening
                if s.get('round') == 'title' and s.get('decision') == 'included'}
    ft_in = {str(s.get('paper')) for s in screening
             if s.get('round') == 'fulltext' and s.get('decision') == 'included'}
    ft_ex = {str(s.get('paper')) for s in screening
             if s.get('round') == 'fulltext' and s.get('decision') == 'excluded'}
    recount = {'identified': n_identified, 'deduped': n_deduped,
               'title_screened_in': len(title_in), 'fulltext_in': len(ft_in),
               'included': len(ft_in)}
    for k in sorted(recount):
        if prisma.get(k) != recount[k]:
            issues.append(f'prisma_count_mismatch:{k}:reported={prisma.get(k)},recount={recount[k]}')
    if not prisma.get('reconciled'):
        issues.append('prisma_reconciled_not_true（计数对账须显式声明）')
    # 全文轮纳入+排除=题录轮纳入（守恒）
    if ft_in | ft_ex != title_in:
        diff = sorted((ft_in | ft_ex) ^ title_in)
        issues.append(f'fulltext_round_not_conserved:{diff}（全文轮须覆盖题录轮纳入集）')

    # R2 去重同一性：merged 与 kept 须同 DOI 或同标题指纹
    for d in dedup:
        kept = str(d.get('kept', ''))
        for m in (d.get('merged') or []):
            m = str(m)
            if kept not in by_rid or m not in by_rid:
                issues.append(f'dedup_record_unknown:{kept}/{m}')
                continue
            kd = str(by_rid[kept].get('doi', '')).lower()
            md = str(by_rid[m].get('doi', '')).lower()
            kt = norm_title(by_rid[kept].get('title', ''))
            mt = norm_title(by_rid[m].get('title', ''))
            if not ((kd and md and kd == md) or (kt and mt and kt == mt)):
                issues.append(f'dedup_without_identity:{kept}/{m}')
            rows.append([f'{kept}+{m}', 'dedup', 'PASS', ''])

    # R3 逐条筛选记录核验
    n_ok = 0
    seen = set()
    for s in sorted(screening, key=lambda x: (str(x.get('paper')), str(x.get('round')))):
        paper = str(s.get('paper', ''))
        rnd = str(s.get('round', ''))
        sissues = []
        key = (paper, rnd)
        if key in seen:
            sissues.append(f'duplicate_screening_row:{paper}/{rnd}')
        seen.add(key)
        if paper not in by_rid:
            sissues.append(f'screening_record_unknown:{paper}')
        if rnd not in ROUNDS:
            sissues.append(f'round_unknown:{rnd}')
        dec = str(s.get('decision', ''))
        if dec not in DECISIONS:
            sissues.append(f'decision_unknown:{dec}')
        # R4 排除须标准号+理由（逐条可查）
        if dec == 'excluded':
            crit = str(s.get('criteria', ''))
            if not crit:
                sissues.append('exclusion_without_criteria（排除须引标准号）')
            elif crit_ids and crit not in crit_ids:
                sissues.append(f'exclusion_criteria_unknown:{crit}')
            if not str(s.get('reason', '')).strip():
                sissues.append('exclusion_without_reason')
        # R5 判定人留痕
        if not str(s.get('judged_by', '')).strip():
            sissues.append('judged_by_missing（判定人须留痕）')
        # R6 全文轮须有全文依据；全文缺失须降级声明
        if rnd == 'fulltext':
            rec = by_rid.get(paper, {})
            if not rec.get('fulltext_available', True):
                if not str(s.get('degraded_reason', '')).strip():
                    sissues.append('fulltext_missing_without_degradation（全文缺失须降级声明）')
            elif dec == 'included' and not str(s.get('basis_loc', '')).strip():
                sissues.append('fulltext_basis_loc_missing（全文纳入须锚定原文位置）')
        # R7 题录轮纳入者须进全文轮（漏轮检出）
        ok = not sissues
        if ok:
            n_ok += 1
        rows.append([paper, rnd, 'PASS' if ok else 'FAIL', ';'.join(sissues)])
        issues.extend(f'{paper}/{rnd}: {x}' for x in sissues)

    # R7 题录轮纳入但无全文轮记录
    ft_seen = {str(s.get('paper')) for s in screening if s.get('round') == 'fulltext'}
    missing_ft = sorted(title_in - ft_seen)
    if missing_ft:
        issues.append(f'title_in_without_fulltext_round:{missing_ft}')

    # R8 纳入集可重算：included 集合 == 全文轮 included（重算一致性）
    declared_included = {str(x) for x in (rv.get('included_set') or [])}
    if declared_included and declared_included != ft_in:
        issues.append(f'included_set_mismatch:{sorted(declared_included ^ ft_in)}')

    write_csv(os.path.join(args.out, 'screening_audit.csv'),
              ['paper', 'round', 'verdict', 'issues'], rows)
    summary = {
        'records': n_identified, 'deduped': n_deduped, 'title_in': len(title_in),
        'fulltext_in': len(ft_in), 'screening_rows': len(screening), 'pass': n_ok,
        'recount': recount, 'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'screening_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'screening_prisma_audit: identified={n_identified} deduped={n_deduped} '
          f'title_in={len(title_in)} fulltext_in={len(ft_in)} rows={len(screening)} '
          f'pass={n_ok} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())