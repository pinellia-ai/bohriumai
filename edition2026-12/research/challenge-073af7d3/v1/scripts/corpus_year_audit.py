#!/usr/bin/env python3
"""corpus_year_audit.py — 语料身份 + 年份口径 + 时间趋势审计（研究前沿与趋势分析专用）

题面四问之一「趋势是否由可核对的年度分布支撑」的可执行判据。
拦截题面点名的两种误判：
  (a) 把检索结果前若干条当"前沿"  -> 每条趋势主张必须绑定年度统计表数字
  (b) 把关键词热度当"趋势"        -> 热度词必须有逐年分布，且区分波动与拐点

本期修订口径：9 个真实来源 / 10 条记录（以实际文件为准，不符时登记差异不硬套）。
年份口径三分：online(在线发表) / print(见刊) / preprint(预印本)，
同一记录多口径时逐年敏感性分析：剔除 preprint 后结论方向翻转 => basis_sensitive。

用法:
  python3 corpus_year_audit.py --corpus corpus.json --claims trend_claims.json \
      [--sources SOURCES_DIR] [--expect-sources 9] [--expect-records 10] [--out OUTDIR]

corpus.json: {"records":[{record_id, source_id, title, year, year_basis,
               topics:[...], text:"记录可得原文片段", locator:"来源内定位"}...]}
trend_claims.json: {"claims":[{claim_id, statement, direction:"rising|falling|flat|emerging",
               window:[y1,y2], basis:"all|no_preprint", evidence:[{record_id, quote}...],
               numbers:{"start_count":n,"end_count":n,...}}...]}

产物: corpus.csv / yearly.csv / yearly_by_basis.csv / trend_audit.csv /
      year_reconciliation.csv / identity.json
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
确定性: 所有集合遍历 sorted()，schema 槽位有序元组；PYTHONHASHSEED 无关。
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict

YEAR_BASIS = ('online', 'print', 'preprint')  # 有序元组，禁止 set
DIRECTIONS = ('rising', 'falling', 'flat', 'emerging')


def norm_ws(s):
    return re.sub(r'\s+', ' ', (s or '')).strip()


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def build_source_text(records, sources_dir):
    """{source_id: 拼接文本}。优先真实来源文件；无文件时用记录自带 text。"""
    texts = defaultdict(list)
    file_hits = {}
    if sources_dir and os.path.isdir(sources_dir):
        for fn in sorted(os.listdir(sources_dir)):
            p = os.path.join(sources_dir, fn)
            if not os.path.isfile(p):
                continue
            stem = os.path.splitext(fn)[0]
            try:
                with open(p, encoding='utf-8', errors='replace') as f:
                    texts[stem].append(f.read())
                file_hits[stem] = fn
            except OSError:
                continue
    for r in records:
        sid = r.get('source_id', '')
        if r.get('text'):
            texts[sid].append(r['text'])
    return {k: '\n'.join(v) for k, v in sorted(texts.items())}, file_hits


def quote_ok(quote, haystack):
    q = norm_ws(quote)
    if not q:
        return False
    return q in norm_ws(haystack)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--claims', default='')
    ap.add_argument('--sources', default='')
    ap.add_argument('--expect-sources', type=int, default=9)
    ap.add_argument('--expect-records', type=int, default=10)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    data = load_json(a.corpus)
    records = data.get('records', [])
    if not isinstance(records, list):
        print('INPUT_UNUSABLE records 不是列表', file=sys.stderr)
        sys.exit(2)

    blocking = []   # (check, detail)
    recovery = []   # 可预期异常，登记不阻断
    empty_input = (len(records) == 0)
    if empty_input:
        recovery.append('empty_corpus: 0 条记录，不得宣称任何趋势结论')

    # ---------- 1. 语料身份 ----------
    ids = [r.get('record_id', '') for r in records]
    dup_ids = sorted({i for i in ids if i and ids.count(i) > 1})
    if dup_ids:
        blocking.append(('duplicate_record_id', ','.join(dup_ids)))
    missing_id = sorted(i for i, r in enumerate(records) if not r.get('record_id'))
    if missing_id:
        blocking.append(('missing_record_id', str(missing_id)))
    sids = sorted({r.get('source_id', '') for r in records if r.get('source_id')})
    no_source = sorted(r.get('record_id', f'#{i}') for i, r in enumerate(records)
                       if not r.get('source_id'))
    if no_source:
        blocking.append(('missing_source_id', ','.join(no_source)))
    n_rec, n_src = len(records), len(sids)
    identity = {
        'records_actual': n_rec, 'sources_actual': n_src,
        'records_expected_revision': a.expect_records,
        'sources_expected_revision': a.expect_sources,
        'matches_revision': (n_rec == a.expect_records and n_src == a.expect_sources),
        'source_ids': sids,
    }
    if not identity['matches_revision'] and not empty_input:
        recovery.append(
            f"identity_mismatch: 实际 {n_src} 来源/{n_rec} 记录 != 修订口径 "
            f"{a.expect_sources}/{a.expect_records}；以实际文件为准，差异已登记")

    # ---------- 2. 年份口径 ----------
    year_rows = []
    unknown_year = []
    bad_basis = []
    by_year = defaultdict(int)
    by_year_basis = defaultdict(lambda: defaultdict(int))
    per_record_year = {}
    for r in sorted(records, key=lambda x: x.get('record_id', '')):
        rid = r.get('record_id', '')
        y = r.get('year')
        basis = r.get('year_basis', '')
        if y is None or y == '':
            unknown_year.append(rid)
            year_rows.append([rid, r.get('source_id', ''), '', basis, 'year_unknown'])
            continue
        try:
            yi = int(y)
        except (TypeError, ValueError):
            blocking.append(('year_not_integer', f'{rid}:{y}'))
            continue
        if not (1500 <= yi <= 2100):
            blocking.append(('year_out_of_range', f'{rid}:{yi}'))
            continue
        if basis not in YEAR_BASIS:
            bad_basis.append(f'{rid}:{basis or "MISSING"}')
        per_record_year[rid] = yi
        by_year[yi] += 1
        by_year_basis[yi][basis if basis in YEAR_BASIS else 'unspecified'] += 1
        year_rows.append([rid, r.get('source_id', ''), yi, basis, 'ok'])
    if bad_basis:
        blocking.append(('year_basis_invalid', ','.join(sorted(bad_basis))))
    if unknown_year:
        recovery.append('year_unknown_records: ' + ','.join(sorted(unknown_year))
                        + '（不参与趋势统计，已在 corpus.csv 标注）')

    years = sorted(by_year)
    yearly_rows = []
    prev = None
    for y in years:
        c = by_year[y]
        if prev is None:
            growth, delta = 'baseline_year', ''
        else:
            delta = c - prev
            growth = f'{delta / prev:+.3f}' if prev > 0 else 'from_zero'
        yearly_rows.append([y, c, delta, growth])
        prev = c

    # 拐点 vs 波动：方向连续 >=2 年且幅度 >= max(2, 0.5*前值) 才算拐点候选
    inflections = []
    for i in range(1, len(years)):
        y0, y1 = years[i - 1], years[i]
        if y1 - y0 != 1:
            continue  # 年份不连续，不判拐点
        c0, c1 = by_year[y0], by_year[y1]
        d1 = c1 - c0
        if abs(d1) < max(2, 0.5 * c0):
            continue
        sustained = False
        if i + 1 < len(years) and years[i + 1] - y1 == 1:
            d2 = by_year[years[i + 1]] - c1
            sustained = (d2 != 0 and (d2 > 0) == (d1 > 0))
        kind = 'inflection_candidate' if sustained else 'single_year_fluctuation'
        inflections.append([y1, d1, kind,
                            'sustained_next_year' if sustained else 'not_sustained_or_no_next_year'])

    # ---------- 3. 趋势主张审计 ----------
    claims = []
    if a.claims:
        cd = load_json(a.claims)
        claims = cd.get('claims', [])
    src_texts, file_hits = build_source_text(records, a.sources)
    rec_text = {r.get('record_id', ''): r.get('text', '') for r in records}
    claim_rows = []
    for c in sorted(claims, key=lambda x: x.get('claim_id', '')):
        cid = c.get('claim_id', '')
        issues = []
        direction = c.get('direction', '')
        if direction not in DIRECTIONS:
            issues.append(f'direction_invalid:{direction}')
        win = c.get('window', [])
        if not (isinstance(win, list) and len(win) == 2):
            issues.append('window_missing')
            win = [None, None]
        y1, y2 = win
        basis_mode = c.get('basis', 'all')
        if basis_mode not in ('all', 'no_preprint'):
            issues.append(f'basis_invalid:{basis_mode}')
        # 主张引用的数字必须能在 yearly 表复算
        nums = c.get('numbers', {})
        for key, yy in (('start_count', y1), ('end_count', y2)):
            if key in nums:
                if yy is None or yy not in by_year:
                    issues.append(f'{key}_year_not_in_table:{yy}')
                else:
                    expect = by_year[yy]
                    if basis_mode == 'no_preprint':
                        expect = sum(v for b, v in sorted(by_year_basis[yy].items())
                                     if b != 'preprint')
                    if nums[key] != expect:
                        issues.append(f'{key}_mismatch:claimed={nums[key]},table={expect}')
            else:
                issues.append(f'{key}_missing')
        # 方向必须由窗口两端计数推出（emerging 允许起点为 0）
        if y1 in by_year and y2 in by_year and 'start_count' in nums and 'end_count' in nums:
            s, e = nums['start_count'], nums['end_count']
            derived = 'rising' if e > s else ('falling' if e < s else 'flat')
            if direction == 'emerging':
                if s != 0:
                    issues.append(f'emerging_but_start_nonzero:{s}')
            elif direction in ('rising', 'falling', 'flat') and derived != direction:
                issues.append(f'direction_not_supported:claimed={direction},derived={derived}')
        # 逐字证据回链：每条主张 >=1 条证据，quote 必须命中该记录文本或来源文件
        ev = c.get('evidence', [])
        if not ev:
            issues.append('no_evidence')
        ok_ev = 0
        for e in sorted(ev, key=lambda x: x.get('record_id', '')):
            rid = e.get('record_id', '')
            q = e.get('quote', '')
            hay = rec_text.get(rid, '') + '\n' + src_texts.get(
                next((r.get('source_id', '') for r in records
                      if r.get('record_id') == rid), ''), '')
            if rid not in per_record_year and rid not in {r.get('record_id') for r in records}:
                issues.append(f'evidence_record_unknown:{rid}')
            elif quote_ok(q, hay):
                ok_ev += 1
            else:
                issues.append(f'quote_not_verbatim:{rid}')
        if ev and ok_ev == 0:
            issues.append('all_evidence_failed')
        # 口径敏感性：no_preprint 主张须注明 all 口径下是否同向
        if basis_mode == 'no_preprint' and y1 in by_year and y2 in by_year:
            s_all, e_all = by_year[y1], by_year[y2]
            s_np = sum(v for b, v in sorted(by_year_basis[y1].items()) if b != 'preprint')
            e_np = sum(v for b, v in sorted(by_year_basis[y2].items()) if b != 'preprint')
            dir_all = 'rising' if e_all > s_all else ('falling' if e_all < s_all else 'flat')
            dir_np = 'rising' if e_np > s_np else ('falling' if e_np < s_np else 'flat')
            if dir_all != dir_np:
                recovery.append(f'basis_sensitive:{cid} all={dir_all} no_preprint={dir_np}')
                if not c.get('basis_sensitivity_noted'):
                    issues.append('basis_sensitive_not_noted')
        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'claim:{cid}', ';'.join(issues)))
        claim_rows.append([cid, direction, f'{y1}-{y2}', basis_mode,
                           len(ev), ok_ev, verdict, ';'.join(issues)])

    # ---------- 4. 对账断言 ----------
    counted = sum(by_year.values())
    checks = [
        ('records_eq_rows', n_rec, len(year_rows)),
        ('yearly_sum_plus_unknown_eq_records', counted + len(unknown_year), n_rec),
        ('by_basis_sum_eq_yearly', sum(sum(v.values()) for v in by_year_basis.values()), counted),
        ('source_ids_unique', n_src, len(set(sids))),
        ('claims_all_have_evidence', len(claims),
         sum(1 for c in claims if c.get('evidence'))),
        ('claims_pass_eq_total', len(claims),
         sum(1 for r in claim_rows if r[6] == 'PASS')),
        ('no_duplicate_record_id', 0, len(dup_ids)),
    ]
    rec_rows = []
    all_pass = True
    for name, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([name, exp, act, 'PASS' if ok else 'FAIL'])
    for name, detail in blocking:
        all_pass = False
        rec_rows.append([name, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    wcsv('corpus.csv', ['record_id', 'source_id', 'year', 'year_basis', 'year_status'], year_rows)
    wcsv('yearly.csv', ['year', 'count', 'delta', 'growth_rate'], yearly_rows)
    wcsv('yearly_by_basis.csv',
         ['year'] + list(YEAR_BASIS) + ['unspecified', 'total'],
         [[y] + [by_year_basis[y].get(b, 0) for b in YEAR_BASIS]
          + [by_year_basis[y].get('unspecified', 0), by_year[y]] for y in years])
    wcsv('inflections.csv', ['year', 'delta', 'kind', 'sustain_evidence'], inflections)
    wcsv('trend_audit.csv',
         ['claim_id', 'direction', 'window', 'basis', 'evidence_n', 'evidence_ok', 'verdict', 'issues'],
         claim_rows)
    wcsv('year_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    identity.update({'unknown_year_records': sorted(unknown_year),
                     'inflection_candidates': [r[0] for r in inflections if r[2] == 'inflection_candidate'],
                     'recovery': recovery,
                     'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')})
    with open(os.path.join(a.out, 'identity.json'), 'w', encoding='utf-8') as f:
        json.dump(identity, f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'corpus_year_audit: {n_src} sources / {n_rec} records; '
          f'years={years}; claims={len(claims)}; '
          f'checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT: 无记录，趋势结论一律不成立', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
