#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""screening_audit.py — 前瞻性筛选协议 + 精确来源证据回链审计。

本题（科研选题与创新性评估）专属。解决题面点名的两个失败模式：
  ① 把"检索不到"直接说成"尚无人研究"；
  ② 结论无法回到具体文献的哪一段（证据不可复核）。

用法:
  python3 screening_audit.py records.csv --corpus corpus/ \
      [--protocol protocol.json] [--out .] [--min-quote 12]

输入:
  records.csv  必需列: record_id,source_id,title,year,decision,reason,quote,locator
               decision ∈ include | exclude | duplicate | pending
               quote   = 支撑该判断的**原文逐字短句**（不是转述）
               locator = 定位（文件名#段落/页/行，或 record_id#field）
  corpus/      原始来源文本目录（.txt/.md/.csv/.json 均可读）；用于独立回核 quote
  protocol.json 可选，前瞻性筛选协议（必须在筛选前冻结）:
               {"frozen_at":"...","research_question":"...",
                "databases":[...],"query_strings":[...],
                "time_window":{"from":"2018","to":"2025"},
                "inclusion":[...],"exclusion":[...]}

产出:
  screening.csv        每条记录的纳排判定 + 回链核验结果
  evidence_verify.csv  每条 quote 的独立回核明细（七类判定）
  coverage.csv         检索覆盖与"未检索到"的诚实登记
  protocol_status.json 协议是否前瞻冻结、是否被事后修改
  counts.json          对账断言（供 reconcile.py）

退出码: 0 全通过 / 1 存在 FAIL / 2 输入不可用（缺列、语料为空）
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter

REQUIRED = ['record_id', 'source_id', 'title', 'year', 'decision', 'reason', 'quote', 'locator']
DECISIONS = {'include', 'exclude', 'duplicate', 'pending'}

# 题面点名禁止的越界表述：把检索空白说成学界空白
OVERCLAIM = [
    (r'尚无人研究|无人研究|无人涉及|填补空白|首次提出|国际领先|国内首创|尚未有人',
     'global_novelty_claim'),
    (r'完全没有人|没有任何研究|研究空白(?!（限本次检索范围）)', 'absence_as_fact'),
]


def norm(s):
    """归一：压空白 + 统一连字符/引号，用于逐字回核前的宽松对齐。"""
    s = (s or '').replace('\u2019', "'").replace('\u2018', "'")
    s = s.replace('\u201c', '"').replace('\u201d', '"')
    s = s.replace('\u2013', '-').replace('\u2014', '-').replace('\u00a0', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def load_corpus(path):
    """读原始语料。返回 {relpath: text}。空目录 -> 退出 2（不允许假装回核过）。"""
    corpus = {}
    if not path or not os.path.isdir(path):
        return corpus
    for dirpath, _d, files in os.walk(path):
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() not in ('.txt', '.md', '.csv', '.json', '.tex'):
                continue
            p = os.path.join(dirpath, f)
            try:
                with open(p, encoding='utf-8', errors='replace') as fh:
                    corpus[os.path.relpath(p, path)] = fh.read()
            except OSError:
                continue
    return corpus


def verify_quote(quote, corpus, min_quote):
    """独立回核：quote 必须在原始语料中逐字存在。

    七类判定（与本题证据口径一致）:
      exact            原文逐字命中（归一后）
      whitespace       仅空白差异
      truncated        quote 是原文前缀但原文其后仍有同句续文 -> 断章取义风险
      paraphrase       找不到逐字命中但词覆盖率高 -> 转述冒充原文
      mismatch         找不到且词覆盖率低
      missing          quote 为空
      too_short        quote 短于 min_quote，不足以支撑判断
    """
    q = norm(quote)
    if not q:
        return 'missing', 0.0, '', ''
    if len(q) < min_quote:
        return 'too_short', 0.0, '', f'quote 长度 {len(q)} < {min_quote}'
    best = ('mismatch', 0.0, '', '')
    qwords = set(re.findall(r'[a-z0-9\u4e00-\u9fff]+', q.lower()))
    for rel, text in corpus.items():
        t = norm(text)
        pos = t.find(q)
        if pos >= 0:
            rest = t[pos + len(q):pos + len(q) + 40]
            # 原文其后紧接小写字母/数字/连接词 -> quote 截断了同一句
            continues = bool(re.match(r'^[a-z0-9,;)\-]', rest)) or bool(
                re.match(r'^\s+(?:and|or|of|the|in|to|with|for|is|are|was|were|by|at|on)\b', rest))
            if continues:
                return 'truncated', 1.0, rel, f'原文续文[{rest.strip()}]'
            return 'exact', 1.0, rel, ''
        # 未逐字命中：算词覆盖率，区分转述与实质不符
        twords = set(re.findall(r'[a-z0-9\u4e00-\u9fff]+', t.lower()))
        cov = len(qwords & twords) / max(1, len(qwords))
        if cov > best[1]:
            note = f'词覆盖率 {cov:.3f}，未逐字命中'
            best = ('paraphrase' if cov >= 0.80 else 'mismatch', cov, rel, note)
    return best


def check_overclaim(text):
    hits = []
    for pat, tag in OVERCLAIM:
        if re.search(pat, text or ''):
            hits.append(tag)
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('records')
    ap.add_argument('--corpus', default='corpus')
    ap.add_argument('--protocol', default='')
    ap.add_argument('--out', default='.')
    ap.add_argument('--min-quote', type=int, default=12)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    with open(a.records, encoding='utf-8-sig', newline='') as fh:
        rdr = csv.DictReader(fh)
        cols = rdr.fieldnames or []
        missing = [c for c in REQUIRED if c not in cols]
        if missing:
            print(f'[FATAL] records.csv 缺必需列: {missing}', file=sys.stderr)
            sys.exit(2)
        rows = list(rdr)
    if not rows:
        print('[FATAL] records.csv 无数据行', file=sys.stderr)
        sys.exit(2)

    corpus = load_corpus(a.corpus)
    if not corpus:
        print(f'[FATAL] 语料目录 {a.corpus} 为空或不存在，无法做证据回核（不假装通过）',
              file=sys.stderr)
        sys.exit(2)

    # ---- 协议前瞻性检查 ----
    proto = {}
    proto_status = {'provided': False, 'frozen': False, 'issues': []}
    if a.protocol and os.path.isfile(a.protocol):
        proto = json.load(open(a.protocol, encoding='utf-8'))
        proto_status['provided'] = True
        need = ['research_question', 'databases', 'query_strings', 'time_window',
                'inclusion', 'exclusion']
        lack = [k for k in need if not proto.get(k)]
        if lack:
            proto_status['issues'].append(f'协议缺要素: {lack}')
        if not proto.get('frozen_at'):
            proto_status['issues'].append('无 frozen_at：无法证明筛选前已冻结（事后协议）')
        else:
            proto_status['frozen'] = True
        # 时间窗与记录年份一致性：窗外记录被 include 是协议违背
        tw = proto.get('time_window') or {}
        lo, hi = str(tw.get('from', '')), str(tw.get('to', ''))
        if lo and hi:
            for r in rows:
                y = (r.get('year') or '').strip()
                if y.isdigit() and r['decision'] == 'include' and not (lo <= y <= hi):
                    proto_status['issues'].append(
                        f'{r["record_id"]} 年份 {y} 超出协议时间窗 [{lo},{hi}] 却被纳入')
    else:
        proto_status['issues'].append('未提供筛选协议：无法复核检索范围与纳排规则')
    json.dump(proto_status, open(os.path.join(a.out, 'protocol_status.json'), 'w',
                                 encoding='utf-8'), ensure_ascii=False, indent=2)

    # ---- 逐条判定 + 回链 ----
    seen_title = {}
    screen_rows, ev_rows = [], []
    verdicts = Counter()
    decisions = Counter()
    overclaim_records = []
    dup_undeclared = []
    for r in rows:
        rid = r['record_id'].strip()
        dec = r['decision'].strip().lower()
        problems = []
        if dec not in DECISIONS:
            problems.append(f'decision 非法值[{dec}]')
            dec = 'pending'
        decisions[dec] += 1

        # 重复登记必须指向首条，否则是假去重
        dup_of = ''
        key = norm(r['title']).lower()
        if dec == 'duplicate':
            dup_of = seen_title.get(key, '')
            if not dup_of:
                problems.append('标 duplicate 但找不到同题首条记录')
        else:
            prev = seen_title.get(key, '')
            # 只有"纳入"才涉及虚增证据条数；同题被多次排除是正常检索命中，不算缺陷
            if prev and dec == 'include':
                problems.append(f'疑似重复未登记：与 {prev} 同题却判 include，虚增证据条数')
                dup_of = prev
                dup_undeclared.append({'record_id': rid, 'same_as': prev, 'decision': dec})
            seen_title.setdefault(key, rid)

        # 纳入/排除都必须给理由；纳入还必须有可回核证据
        if not (r.get('reason') or '').strip():
            problems.append('无纳排理由')
        v, sim, hit_file, note = verify_quote(r.get('quote', ''), corpus, a.min_quote)
        if dec == 'include' and v not in ('exact', 'whitespace'):
            problems.append(f'纳入但证据未逐字命中({v})')
        verdicts[v] += 1

        oc = check_overclaim(r.get('reason', '')) + check_overclaim(r.get('title', ''))
        if oc:
            overclaim_records.append({'record_id': rid, 'tags': oc})
            problems.append('越界表述:' + ','.join(oc))

        if not (r.get('locator') or '').strip():
            problems.append('无定位 locator')

        screen_rows.append([rid, r['source_id'], r['title'], r['year'], dec, dup_of,
                            r.get('reason', ''), r.get('locator', ''), v,
                            'PASS' if not problems else 'FAIL', '; '.join(problems)])
        ev_rows.append([rid, dec, v, f'{sim:.3f}', hit_file, note,
                        (r.get('quote') or '')[:120]])

    with open(os.path.join(a.out, 'screening.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['record_id', 'source_id', 'title', 'year', 'decision', 'duplicate_of',
                    'reason', 'locator', 'evidence_verdict', 'result', 'problems'])
        w.writerows(screen_rows)
    with open(os.path.join(a.out, 'evidence_verify.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['record_id', 'decision', 'verdict', 'similarity', 'hit_file', 'note', 'quote_head'])
        w.writerows(ev_rows)

    # ---- 覆盖与"未检索到"的诚实登记 ----
    n_sources = len({r['source_id'].strip() for r in rows if r['source_id'].strip()})
    inc = decisions['include']
    cov_rows = [
        ['records_total', len(rows), '本题修订口径为 10 条记录'],
        ['sources_distinct', n_sources, '本题修订口径为 9 个真实来源'],
        ['included', inc, '纳入数'],
        ['excluded', decisions['exclude'], '排除数'],
        ['duplicate', decisions['duplicate'], '重复登记数'],
        ['pending', decisions['pending'], '待裁决数（不得静默丢弃）'],
        ['corpus_files', len(corpus), '可回核语料文件数'],
        ['search_empty', 1 if inc == 0 else 0,
         '检索为空时只能登记"本次检索范围内未检出"，禁止推断学界无人研究'],
    ]
    with open(os.path.join(a.out, 'coverage.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['metric', 'value', 'note'])
        w.writerows(cov_rows)

    fails = [r for r in screen_rows if r[9] == 'FAIL']
    assertions = [
        {'name': 'records_total = include + exclude + duplicate + pending',
         'lhs': len(rows), 'rhs': sum(decisions.values())},
        {'name': 'evidence_checked = records_total', 'lhs': len(ev_rows), 'rhs': len(rows)},
        {'name': 'verdict_sum = records_total', 'lhs': sum(verdicts.values()), 'rhs': len(rows)},
        {'name': 'overclaim_records = 0', 'lhs': len(overclaim_records), 'rhs': 0},
        {'name': 'undeclared_duplicates = 0', 'lhs': len(dup_undeclared), 'rhs': 0},
        {'name': 'screening_fail = 0', 'lhs': len(fails), 'rhs': 0},
        {'name': 'protocol_frozen', 'lhs': 1 if proto_status['frozen'] else 0, 'rhs': 1},
    ]
    counts = {
        'assertions': assertions,
        'records_total': len(rows), 'sources_distinct': n_sources,
        'decisions': dict(decisions), 'evidence_verdicts': dict(verdicts),
        'overclaim_records': overclaim_records,
        'undeclared_duplicates': dup_undeclared,
        'protocol_issues': proto_status['issues'],
        'screening_fail': len(fails),
        'search_scope_note': '所有"未检出"结论仅限本次检索范围与时间窗，不声称全局完备性',
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    # 检索为空不是运行失败：诚实降级，只登记"本次检索范围内未检出"
    search_empty = (inc == 0)
    if search_empty:
        counts['status_hint'] = 'partial'
        counts['search_scope_note'] = (
            '本次检索范围与时间窗内未检出符合条件的记录。这只说明检索空白，'
            '不得推断学界无人研究；结论须降级为"证据不足，无法评估"。')
        json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=2)

    # 协议问题必须影响结论：未冻结/缺要素时不得声称筛选可复核
    proto_blocking = bool(proto_status['issues'])
    print(f'[SCREEN] records={len(rows)} sources={n_sources} decisions={dict(decisions)}')
    print(f'[EVIDENCE] verdicts={dict(verdicts)}')
    print(f'[PROTOCOL] frozen={proto_status["frozen"]} issues={len(proto_status["issues"])}')
    for m in proto_status['issues'][:5]:
        print(f'  [PROTOCOL] {m}')
    print(f'[OVERCLAIM] {len(overclaim_records)} 条越界表述')
    if search_empty:
        print('[SCOPE] 检索为空 -> status=partial，仅登记检索范围内未检出，禁止推断学界空白')
    bad = bool(fails or overclaim_records or proto_blocking)
    print(f'[RESULT] {"ALL PASS" if not bad else f"{len(fails)} FAIL"}'
          f'{" (protocol blocking)" if proto_blocking else ""}')
    for r in fails[:8]:
        print(f'  [FAIL] {r[0]} {r[10]}')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
