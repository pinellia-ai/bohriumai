#!/usr/bin/env python3
"""topic_evolution_audit.py — 主题演化 + 代表性工作审计（研究前沿与趋势分析专用）

题面四问之二「演化是否说清什么时候、因为什么变化」与之三「代表作覆盖各阶段且口径可说明」。
拦截题面点名的两种误判：
  (a) 把术语换了说法当"新兴主题" -> appear 事件必须排除同义归并后的旧主题延续（术语漂移）
  (b) 把引用数最高的一批当"代表作" -> 每阶段必须覆盖，纯被引排序直接 FAIL；
      长尾方法首创工作须有专门通道（first_method 标记 + 原文逐字证据）

主题事件类型（有序元组）: appear / merge / split / decline / drift
  - merge/split 必须给出 before/after 主题集合与变化年份、原因引文
  - drift（术语漂移）必须给出新旧词面 + 同一实体的原文证据，不得计为 appear
  - 同名异义（homonym）必须显式拆分登记，不得静默合并

用法:
  python3 topic_evolution_audit.py --corpus corpus.json --topics topics.json \
      --reps representatives.json [--sources DIR] [--out OUTDIR]

topics.json: {"canonical":[{"topic_id","label","aliases":[...]}...],
              "homonyms":[{"surface","senses":[{"topic_id","meaning"}]}...],
              "events":[{"event_id","type","year","topics_before":[...],"topics_after":[...],
                         "reason","evidence":[{"record_id","quote"}]}...]}
representatives.json: {"stages":[{"stage_id","window":[y1,y2],"label"}...],
              "picks":[{"record_id","stage_id","criterion":"first_method|milestone|synthesis|other",
                        "citation_count":n|null,"reason","evidence":[{"record_id","quote"}]}...]}

产物: topic_yearly.csv / evolution_audit.csv / rep_coverage.csv / rep_audit.csv /
      topic_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
确定性: 集合遍历一律 sorted()。
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict

EVENT_TYPES = ('appear', 'merge', 'split', 'decline', 'drift')  # 有序元组
CRITERIA = ('first_method', 'milestone', 'synthesis', 'other')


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
    ap.add_argument('--topics', required=True)
    ap.add_argument('--reps', required=True)
    ap.add_argument('--sources', default='')
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    corpus = load_json(a.corpus).get('records', [])
    tdata = load_json(a.topics)
    rdata = load_json(a.reps)
    canonical = tdata.get('canonical', [])
    homonyms = tdata.get('homonyms', [])
    events = tdata.get('events', [])
    stages = rdata.get('stages', [])
    picks = rdata.get('picks', [])

    blocking, recovery = [], []
    empty_input = (len(corpus) == 0)
    if empty_input:
        recovery.append('empty_corpus: 无记录，演化与代表作结论一律不成立')

    rec_by_id = {r.get('record_id', ''): r for r in corpus}
    rec_year = {}
    for r in corpus:
        try:
            rec_year[r.get('record_id', '')] = int(r.get('year'))
        except (TypeError, ValueError):
            pass

    # 来源文本（真实文件优先）
    src_texts = defaultdict(list)
    if a.sources and os.path.isdir(a.sources):
        for fn in sorted(os.listdir(a.sources)):
            p = os.path.join(a.sources, fn)
            if os.path.isfile(p):
                try:
                    with open(p, encoding='utf-8', errors='replace') as f:
                        src_texts[os.path.splitext(fn)[0]].append(f.read())
                except OSError:
                    continue
    for r in corpus:
        if r.get('text'):
            src_texts[r.get('source_id', '')].append(r['text'])
    src_join = {k: '\n'.join(v) for k, v in sorted(src_texts.items())}

    def hay_for(rid):
        r = rec_by_id.get(rid, {})
        return r.get('text', '') + '\n' + src_join.get(r.get('source_id', ''), '')

    # ---------- 1. 规范主题表与别名归并 ----------
    tid_set = sorted({t.get('topic_id', '') for t in canonical if t.get('topic_id')})
    alias_of = {}   # alias(小写) -> topic_id
    label_of = {}
    for t in sorted(canonical, key=lambda x: x.get('topic_id', '')):
        tid = t.get('topic_id', '')
        if not tid:
            blocking.append(('canonical_missing_topic_id', t.get('label', '')))
            continue
        label_of[tid] = t.get('label', '')
        for w in [t.get('label', '')] + list(t.get('aliases', [])):
            k = norm_ws(w).lower()
            if not k:
                continue
            if k in alias_of and alias_of[k] != tid:
                blocking.append(('alias_collision', f'{w} -> {alias_of[k]} & {tid}'))
            alias_of[k] = tid

    # 同名异义登记核验：surface 不得同时是单一 canonical 的别名
    for h in sorted(homonyms, key=lambda x: x.get('surface', '')):
        surf = norm_ws(h.get('surface', '')).lower()
        senses = h.get('senses', [])
        if len(senses) < 2:
            blocking.append(('homonym_needs_2_senses', h.get('surface', '')))
        if surf in alias_of:
            blocking.append(('homonym_surface_also_single_alias', h.get('surface', '')))
        for s in sorted(senses, key=lambda x: x.get('topic_id', '')):
            if s.get('topic_id') not in tid_set:
                blocking.append(('homonym_sense_unknown_topic', str(s.get('topic_id'))))

    # ---------- 2. 记录主题归属（经别名归一） ----------
    topic_yearly = defaultdict(lambda: defaultdict(int))
    unmapped = []
    assigned_total = 0
    for r in sorted(corpus, key=lambda x: x.get('record_id', '')):
        rid = r.get('record_id', '')
        y = rec_year.get(rid)
        for w in sorted(r.get('topics', [])):
            k = norm_ws(w).lower()
            tid = alias_of.get(k)
            if tid is None:
                unmapped.append(f'{rid}:{w}')
                continue
            assigned_total += 1
            if y is not None:
                topic_yearly[tid][y] += 1
    if unmapped:
        blocking.append(('topic_unmapped', ','.join(sorted(unmapped))))

    all_years = sorted({y for d in topic_yearly.values() for y in d})
    ty_rows = [[tid, label_of.get(tid, '')] + [topic_yearly[tid].get(y, 0) for y in all_years]
               + [sum(topic_yearly[tid].values())] for tid in tid_set]

    # ---------- 3. 演化事件审计 ----------
    ev_rows = []
    appear_as_drift = []
    for e in sorted(events, key=lambda x: x.get('event_id', '')):
        eid = e.get('event_id', '')
        et = e.get('type', '')
        issues = []
        if et not in EVENT_TYPES:
            issues.append(f'type_invalid:{et}')
        y = e.get('year')
        try:
            y = int(y)
        except (TypeError, ValueError):
            issues.append('year_invalid')
            y = None
        before = sorted(e.get('topics_before', []))
        after = sorted(e.get('topics_after', []))
        for tid in before + after:
            if tid not in tid_set:
                issues.append(f'unknown_topic:{tid}')
        if not e.get('reason'):
            issues.append('reason_missing')
        ev = e.get('evidence', [])
        ok_ev = 0
        for q in sorted(ev, key=lambda x: x.get('record_id', '')):
            rid = q.get('record_id', '')
            if rid not in rec_by_id:
                issues.append(f'evidence_record_unknown:{rid}')
            elif quote_ok(q.get('quote', ''), hay_for(rid)):
                ok_ev += 1
            else:
                issues.append(f'quote_not_verbatim:{rid}')
            # 证据年份不得晚于事件年份（"因为什么变化"须有当时或更早的依据）
            ry = rec_year.get(rid)
            if y is not None and ry is not None and ry > y:
                issues.append(f'evidence_after_event:{rid}:{ry}>{y}')
        if not ev:
            issues.append('no_evidence')
        if et == 'merge' and not (len(before) >= 2 and len(after) >= 1):
            issues.append('merge_needs_2plus_before')
        if et == 'split' and not (len(before) >= 1 and len(after) >= 2):
            issues.append('split_needs_2plus_after')
        if et == 'drift' and not (before and after):
            issues.append('drift_needs_before_after')
        # appear 反漂移检查：新主题词面若是既有主题别名 => 术语漂移不是新兴
        if et == 'appear':
            for tid in after:
                lab = norm_ws(label_of.get(tid, '')).lower()
                # 该 topic 在事件年之前已有产出 => 不是 appear
                prior = sum(c for yy, c in sorted(topic_yearly[tid].items())
                            if y is not None and yy < y)
                if prior > 0:
                    issues.append(f'appear_but_prior_output:{tid}:{prior}')
                    appear_as_drift.append(f'{eid}:{tid}')
                # 词面与另一 canonical 的别名相同 => 同名冲突
                for other in tid_set:
                    if other != tid and lab and alias_of.get(lab) == other:
                        issues.append(f'appear_surface_is_alias_of:{other}')
        if et == 'decline':
            for tid in sorted(set(after + before)):
                if tid in topic_yearly and y is not None:
                    tail = sum(c for yy, c in sorted(topic_yearly[tid].items()) if yy >= y)
                    head = sum(c for yy, c in sorted(topic_yearly[tid].items()) if yy < y)
                    if head == 0:
                        issues.append(f'decline_without_prior_output:{tid}')
                    elif tail >= head:
                        issues.append(f'decline_not_supported:{tid}:tail={tail},head={head}')
                elif tid in tid_set and y is not None:
                    issues.append(f'decline_topic_never_appears:{tid}')
        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'event:{eid}', ';'.join(issues)))
        ev_rows.append([eid, et, y if y is not None else '', ','.join(before),
                        ','.join(after), len(ev), ok_ev, verdict, ';'.join(issues)])

    # ---------- 4. 代表作审计 ----------
    stage_ids = sorted({s.get('stage_id', '') for s in stages if s.get('stage_id')})
    stage_win = {s.get('stage_id', ''): s.get('window', [None, None]) for s in stages}
    covered = defaultdict(list)
    rep_rows = []
    pure_citation = []
    for p in sorted(picks, key=lambda x: (x.get('stage_id', ''), x.get('record_id', ''))):
        rid = p.get('record_id', '')
        sid = p.get('stage_id', '')
        crit = p.get('criterion', '')
        issues = []
        if rid not in rec_by_id:
            issues.append(f'record_unknown:{rid}')
        if sid not in stage_ids:
            issues.append(f'stage_unknown:{sid}')
        if crit not in CRITERIA:
            issues.append(f'criterion_invalid:{crit}')
        if crit == 'other' and not p.get('reason'):
            issues.append('other_criterion_needs_reason')
        if not p.get('reason'):
            issues.append('reason_missing')
        # 年份须落在阶段窗口内
        ry = rec_year.get(rid)
        win = stage_win.get(sid, [None, None])
        if ry is not None and isinstance(win, list) and len(win) == 2:
            try:
                lo, hi = int(win[0]), int(win[1])
                if not (lo <= ry <= hi):
                    issues.append(f'year_outside_stage:{ry}!in[{lo},{hi}]')
            except (TypeError, ValueError):
                issues.append('stage_window_invalid')
        # 纯被引排序拦截：criterion=other 且理由只提引用数
        reason = norm_ws(p.get('reason', ''))
        if re.search(r'(被引|引用数|citation|cited)', reason, re.I) and \
           not re.search(r'(首创|首次|first|方法|milestone|里程碑|综合|synthesis|覆盖|代表)', reason, re.I):
            issues.append('pure_citation_ranking')
            pure_citation.append(f'{sid}:{rid}')
        ev = p.get('evidence', [])
        ok_ev = 0
        for q in sorted(ev, key=lambda x: x.get('record_id', '')):
            qrid = q.get('record_id', '')
            if qrid not in rec_by_id:
                issues.append(f'evidence_record_unknown:{qrid}')
            elif quote_ok(q.get('quote', ''), hay_for(qrid)):
                ok_ev += 1
            else:
                issues.append(f'quote_not_verbatim:{qrid}')
        if not ev:
            issues.append('no_evidence')
        # first_method 主张必须有"首次/首创/first"类逐字证据
        if crit == 'first_method':
            joined = ' '.join(q.get('quote', '') for q in ev)
            if not re.search(r'(首次|首创|第一次|first|novel|for the first time|we propose|we introduce)',
                             joined, re.I):
                issues.append('first_method_without_first_claim_evidence')
        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'rep:{sid}:{rid}', ';'.join(issues)))
        covered[sid].append(rid)
        rep_rows.append([sid, rid, crit, p.get('citation_count', ''),
                         len(ev), ok_ev, verdict, ';'.join(issues)])

    cov_rows = []
    for sid in stage_ids:
        n = len(covered.get(sid, []))
        has_first = any(p.get('criterion') == 'first_method'
                        for p in picks if p.get('stage_id') == sid)
        ok = n >= 1
        if not ok:
            blocking.append((f'stage_uncovered:{sid}', '0 picks'))
        cov_rows.append([sid, n, 'yes' if has_first else 'no',
                         'PASS' if ok else 'FAIL'])
    # 长尾通道：全语料若存在 first_method 标记记录却一个都没入选 => 登记
    first_in_corpus = sorted(r.get('record_id', '') for r in corpus if r.get('first_method'))
    first_picked = sorted({p.get('record_id', '') for p in picks if p.get('criterion') == 'first_method'})
    missed_first = sorted(set(first_in_corpus) - set(first_picked))
    if missed_first:
        recovery.append('first_method_longtail_not_picked: ' + ','.join(missed_first)
                        + '（语料标记了方法首创但未入选代表作，需说明排除理由）')

    # ---------- 5. 对账 ----------
    checks = [
        ('canonical_topics_eq_rows', len(tid_set), len(ty_rows)),
        ('topic_assignments_eq_yearly_sum', assigned_total,
         sum(sum(d.values()) for d in topic_yearly.values())),
        ('events_pass_eq_total', len(events), sum(1 for r in ev_rows if r[7] == 'PASS')),
        ('picks_pass_eq_total', len(picks), sum(1 for r in rep_rows if r[6] == 'PASS')),
        ('stages_covered', len(stage_ids), sum(1 for r in cov_rows if r[3] == 'PASS')),
        ('no_pure_citation_picks', 0, len(pure_citation)),
        ('no_appear_as_drift', 0, len(appear_as_drift)),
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

    wcsv('topic_yearly.csv', ['topic_id', 'label'] + [str(y) for y in all_years] + ['total'], ty_rows)
    wcsv('evolution_audit.csv',
         ['event_id', 'type', 'year', 'before', 'after', 'evidence_n', 'evidence_ok', 'verdict', 'issues'],
         ev_rows)
    wcsv('rep_coverage.csv', ['stage_id', 'picks_n', 'has_first_method', 'verdict'], cov_rows)
    wcsv('rep_audit.csv',
         ['stage_id', 'record_id', 'criterion', 'citation_count', 'evidence_n', 'evidence_ok', 'verdict', 'issues'],
         rep_rows)
    wcsv('topic_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'evolution_summary.json'), 'w', encoding='utf-8') as f:
        json.dump({'topics': len(tid_set), 'events': len(events), 'stages': len(stage_ids),
                   'picks': len(picks), 'recovery': recovery,
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'topic_evolution_audit: topics={len(tid_set)} events={len(events)} '
          f'stages={len(stage_ids)} picks={len(picks)}; '
          f'checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT: 无记录', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
