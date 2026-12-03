#!/usr/bin/env python3
"""gap_protocol_audit.py — 研究空白判定 + 前瞻性检索协议 + 有界提案审计

题面四问之四「空白是否有排除证据而不是检索遗漏」的可执行判据，
并落实本期修订段的 prospective screening/search protocols 与 bounded proposal/constraint。

拦截题面点名的误判：把"没检索到"当"研究空白"。
空白三型（有序元组）:
  repeated_open   被反复提出但未解决：>=2 条不同记录原文提出该问题，且无后续解决证据
  method_failure  方法在特定对象/尺度失效：失效主张有逐字证据 + 对象/尺度限定
  conflict_open   证据冲突未决：双方逐字证据都在，且登记为未裁决
每个空白必须附**排除证据链**：检索范围（来源集合+时间窗+检索词）+ 排除条件 +
在范围内逐条排除记录（excluded_records 给出 record_id 与排除理由），
证明"范围内确实没有解决证据"，而不是"我没搜到"。

前瞻性协议（prospective）：在执行检索**之前**冻结的纳排规则。
  协议必须含 research_question / sources_scope / time_window / query_terms /
  inclusion / exclusion / frozen_before_run=true；
  事后修改协议须登记 amendments（含修改时间与理由），否则 FAIL。

有界提案（bounded proposal）：每条提案必须声明 claims（主张范围）与
  constraints（不主张什么：全局完备性/新颖性/已完成实验一律不得主张——修订段明令）。

用法:
  python3 gap_protocol_audit.py --corpus corpus.json --gaps gaps.json \
      --protocol protocol.json [--proposals proposals.json] [--out OUTDIR]

gaps.json: {"gaps":[{gap_id, type, statement, scope:{sources:[...],time_window:[y1,y2],
             query_terms:[...]}, exclusion_criteria:[...],
             excluded_records:[{record_id, reason}...],
             support:[{record_id, quote}...],
             conflict_sides:{pro:[{record_id,quote}], con:[...]}  # conflict_open 必填
            }...]}
protocol.json: {research_question, sources_scope, time_window, query_terms,
             inclusion:[...], exclusion:[...], frozen_before_run, amendments:[...],
             screening_log:[{record_id, decision:"include|exclude", rule_id, reason}...]}
proposals.json: {"proposals":[{proposal_id, statement, claims:[...], constraints:[...],
             evidence:[{record_id, quote}...]}...]}

产物: gap_audit.csv / gap_exclusions.csv / protocol_audit.csv / screening_log.csv /
      proposal_audit.csv / gap_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
"""
import argparse
import csv
import json
import os
import re
import sys

GAP_TYPES = ('repeated_open', 'method_failure', 'conflict_open')  # 有序元组
FORBIDDEN_CLAIMS = re.compile(
    r'(global(?:ly)? complete|comprehensive coverage|全领域完备|全局完备|'
    r'首次发现|世界首次|global novelty|已完成实验|completed experiment|'
    r'experimentally (?:verified|validated)|实验已验证)', re.I)


def norm_ws(s):
    return re.sub(r'\s+', ' ', (s or '')).strip()


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def quote_ok(q, hay):
    q = norm_ws(q)
    return bool(q) and q in norm_ws(hay)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--gaps', required=True)
    ap.add_argument('--protocol', required=True)
    ap.add_argument('--proposals', default='')
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    corpus = load_json(a.corpus).get('records', [])
    gaps = load_json(a.gaps).get('gaps', [])
    proto = load_json(a.protocol)
    proposals = load_json(a.proposals).get('proposals', []) if a.proposals else []

    blocking, recovery = [], []
    empty_input = (len(corpus) == 0)
    if empty_input:
        recovery.append('empty_corpus: 无记录，空白与提案结论一律不成立')

    rec_by_id = {r.get('record_id', ''): r for r in corpus}
    rec_src = {r.get('record_id', ''): r.get('source_id', '') for r in corpus}
    rec_year = {}
    for r in corpus:
        try:
            rec_year[r.get('record_id', '')] = int(r.get('year'))
        except (TypeError, ValueError):
            pass

    def hay_for(rid):
        return rec_by_id.get(rid, {}).get('text', '')

    # ---------- 1. 前瞻性协议审计 ----------
    proto_issues = []
    required = ('research_question', 'sources_scope', 'time_window',
                'query_terms', 'inclusion', 'exclusion')
    for k in required:
        v = proto.get(k)
        if not v:
            proto_issues.append(f'missing:{k}')
    if not proto.get('frozen_before_run'):
        proto_issues.append('not_frozen_before_run（事后协议不算前瞻）')
    amendments = proto.get('amendments', [])
    for am in sorted(amendments, key=lambda x: str(x.get('at', ''))):
        if not am.get('at') or not am.get('reason'):
            proto_issues.append('amendment_without_at_or_reason')
    slog = proto.get('screening_log', [])
    log_ids = [s.get('record_id', '') for s in slog]
    dup_log = sorted({i for i in log_ids if log_ids.count(i) > 1})
    if dup_log:
        proto_issues.append('screening_log_duplicate:' + ','.join(dup_log))
    corpus_ids = sorted(rec_by_id)
    logged = sorted(set(log_ids))
    unlogged = sorted(set(corpus_ids) - set(logged))
    phantom = sorted(set(logged) - set(corpus_ids))
    if unlogged:
        proto_issues.append('records_not_screened:' + ','.join(unlogged))
    if phantom:
        proto_issues.append('screened_phantom_records:' + ','.join(phantom))
    inc_rules = {norm_ws(x) for x in proto.get('inclusion', []) if isinstance(x, str)}
    exc_rules = {norm_ws(x) for x in proto.get('exclusion', []) if isinstance(x, str)}
    all_rules = inc_rules | exc_rules
    screen_rows = []
    for s in sorted(slog, key=lambda x: x.get('record_id', '')):
        rid = s.get('record_id', '')
        dec = s.get('decision', '')
        rule = norm_ws(s.get('rule_id', ''))
        issues = []
        if dec not in ('include', 'exclude'):
            issues.append(f'decision_invalid:{dec}')
        if not rule:
            issues.append('rule_id_missing')
        elif all_rules and rule not in all_rules:
            issues.append(f'rule_not_in_protocol:{rule}')
        if not s.get('reason'):
            issues.append('reason_missing')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'screen:{rid}', ';'.join(issues)))
        screen_rows.append([rid, dec, rule, v, ';'.join(issues)])
    proto_verdict = 'PASS' if not proto_issues else 'FAIL'
    if proto_issues:
        blocking.append(('protocol', ';'.join(proto_issues)))

    # ---------- 2. 空白审计 ----------
    gap_rows, excl_rows = [], []
    for g in sorted(gaps, key=lambda x: x.get('gap_id', '')):
        gid = g.get('gap_id', '')
        gt = g.get('type', '')
        issues = []
        if gt not in GAP_TYPES:
            issues.append(f'type_invalid:{gt}')
        if not g.get('statement'):
            issues.append('statement_missing')
        scope = g.get('scope', {})
        sc_sources = sorted(scope.get('sources', []))
        tw = scope.get('time_window', [])
        qt = sorted(scope.get('query_terms', []))
        if not sc_sources:
            issues.append('scope_sources_missing（无检索范围=无法排除遗漏）')
        if not qt:
            issues.append('scope_query_terms_missing')
        if not (isinstance(tw, list) and len(tw) == 2):
            issues.append('scope_time_window_missing')
            tw = [None, None]
        if not g.get('exclusion_criteria'):
            issues.append('exclusion_criteria_missing')
        # 排除证据链：范围内记录须逐条处置（支持/排除），不能只写"没检索到"
        excluded = g.get('excluded_records', [])
        support = g.get('support', [])
        sup_ids = sorted({s.get('record_id', '') for s in support})
        exc_ids = sorted({e.get('record_id', '') for e in excluded})
        # 范围内的语料记录（来源在 scope 且年份在窗口内）
        in_scope = []
        for rid in corpus_ids:
            if rec_src.get(rid) not in sc_sources:
                continue
            ry = rec_year.get(rid)
            try:
                lo, hi = int(tw[0]), int(tw[1])
            except (TypeError, ValueError, IndexError):
                lo, hi = None, None
            if ry is not None and lo is not None and not (lo <= ry <= hi):
                continue
            in_scope.append(rid)
        handled = set(sup_ids) | set(exc_ids)
        if gt == 'conflict_open':
            sides = g.get('conflict_sides', {})
            handled |= {x.get('record_id', '') for x in sides.get('pro', [])}
            handled |= {x.get('record_id', '') for x in sides.get('con', [])}
        unhandled = sorted(set(in_scope) - handled)
        if unhandled:
            issues.append('in_scope_records_unhandled:' + ','.join(unhandled))
        for e in sorted(excluded, key=lambda x: x.get('record_id', '')):
            rid = e.get('record_id', '')
            if rid not in rec_by_id:
                issues.append(f'excluded_record_unknown:{rid}')
            if not e.get('reason'):
                issues.append(f'excluded_without_reason:{rid}')
            excl_rows.append([gid, rid, e.get('reason', ''),
                              'ok' if rid in rec_by_id and e.get('reason') else 'BAD'])
        # 支持证据逐字回链
        ok_sup = 0
        for s in sorted(support, key=lambda x: x.get('record_id', '')):
            rid = s.get('record_id', '')
            if rid not in rec_by_id:
                issues.append(f'support_record_unknown:{rid}')
            elif quote_ok(s.get('quote', ''), hay_for(rid)):
                ok_sup += 1
            else:
                issues.append(f'support_quote_not_verbatim:{rid}')
        if gt == 'repeated_open':
            distinct = sorted({s.get('record_id', '') for s in support
                               if quote_ok(s.get('quote', ''), hay_for(s.get('record_id', '')))})
            if len(distinct) < 2:
                issues.append(f'repeated_open_needs_2plus_sources:{len(distinct)}')
        if gt == 'method_failure':
            if not g.get('object_or_scale'):
                issues.append('method_failure_needs_object_or_scale')
            if ok_sup < 1:
                issues.append('method_failure_no_verbatim_support')
        if gt == 'conflict_open':
            sides = g.get('conflict_sides', {})
            pro, con = sides.get('pro', []), sides.get('con', [])
            if not pro or not con:
                issues.append('conflict_needs_both_sides')
            for side_name, side in (('pro', pro), ('con', con)):
                ok_side = 0
                for s in sorted(side, key=lambda x: x.get('record_id', '')):
                    rid = s.get('record_id', '')
                    if rid in rec_by_id and quote_ok(s.get('quote', ''), hay_for(rid)):
                        ok_side += 1
                    else:
                        issues.append(f'conflict_{side_name}_quote_bad:{rid}')
                if side and ok_side == 0:
                    issues.append(f'conflict_{side_name}_all_failed')
            if g.get('resolved'):
                issues.append('conflict_marked_resolved_not_open')
        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'gap:{gid}', ';'.join(issues)))
        gap_rows.append([gid, gt, len(in_scope), len(exc_ids), len(support), ok_sup,
                         verdict, ';'.join(issues)])

    # ---------- 3. 有界提案审计 ----------
    prop_rows = []
    for p in sorted(proposals, key=lambda x: x.get('proposal_id', '')):
        pid = p.get('proposal_id', '')
        issues = []
        stmt = p.get('statement', '')
        if not stmt:
            issues.append('statement_missing')
        claims = p.get('claims', [])
        constraints = p.get('constraints', [])
        if not claims:
            issues.append('claims_missing（主张范围必须显式）')
        if not constraints:
            issues.append('constraints_missing（不主张什么必须显式）')
        joined = ' '.join([stmt] + list(claims))
        m = FORBIDDEN_CLAIMS.search(joined)
        if m:
            issues.append(f'forbidden_claim:{m.group(0)}')
        ev = p.get('evidence', [])
        ok_ev = 0
        for q in sorted(ev, key=lambda x: x.get('record_id', '')):
            rid = q.get('record_id', '')
            if rid in rec_by_id and quote_ok(q.get('quote', ''), hay_for(rid)):
                ok_ev += 1
            else:
                issues.append(f'evidence_bad:{rid}')
        if not ev:
            issues.append('no_evidence')
        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'proposal:{pid}', ';'.join(issues)))
        prop_rows.append([pid, len(claims), len(constraints), len(ev), ok_ev,
                          verdict, ';'.join(issues)])

    # ---------- 4. 对账 ----------
    n_inc = sum(1 for s in slog if s.get('decision') == 'include')
    n_exc = sum(1 for s in slog if s.get('decision') == 'exclude')
    checks = [
        ('screening_log_covers_corpus', len(corpus_ids), len(logged)),
        ('include_plus_exclude_eq_log', n_inc + n_exc, len(slog)),
        ('gaps_pass_eq_total', len(gaps), sum(1 for r in gap_rows if r[6] == 'PASS')),
        ('proposals_pass_eq_total', len(proposals), sum(1 for r in prop_rows if r[5] == 'PASS')),
        ('protocol_pass', 'PASS', proto_verdict),
        ('no_phantom_screened', 0, len(phantom)),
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

    wcsv('gap_audit.csv',
         ['gap_id', 'type', 'in_scope_n', 'excluded_n', 'support_n', 'support_ok', 'verdict', 'issues'],
         gap_rows)
    wcsv('gap_exclusions.csv', ['gap_id', 'record_id', 'exclusion_reason', 'status'], excl_rows)
    wcsv('protocol_audit.csv', ['item', 'verdict', 'issues'],
         [['protocol', proto_verdict, ';'.join(proto_issues)],
          ['amendments_n', len(amendments), ''],
          ['screening_include', n_inc, ''], ['screening_exclude', n_exc, '']])
    wcsv('screening_log.csv', ['record_id', 'decision', 'rule_id', 'verdict', 'issues'], screen_rows)
    wcsv('proposal_audit.csv',
         ['proposal_id', 'claims_n', 'constraints_n', 'evidence_n', 'evidence_ok', 'verdict', 'issues'],
         prop_rows)
    wcsv('gap_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'gap_summary.json'), 'w', encoding='utf-8') as f:
        json.dump({'gaps': len(gaps), 'proposals': len(proposals),
                   'screening': {'include': n_inc, 'exclude': n_exc},
                   'recovery': recovery,
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'gap_protocol_audit: gaps={len(gaps)} proposals={len(proposals)} '
          f'screening={len(slog)}(inc={n_inc},exc={n_exc}); '
          f'checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT: 无记录', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
