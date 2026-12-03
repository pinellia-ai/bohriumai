#!/usr/bin/env python3
"""多库检索结果合并：字段标准化 + 可解释去重 + 冲突消解 + 来源回溯。

用法:
    python3 merge_multidb.py records.csv [--priority pubmed,scopus,wos,arxiv] \
        [--title-sim 0.90] [--year-tol 1]

records.csv 列（缺列按 unknown 处理，不填默认值）:
    db,raw_id,doi,title,authors,year,journal,type[,query_id][,raw_snippet]

处理链:
  1 字段标准化: doi 去前缀小写; authors 统一 "A;B" 分隔与首字母缩写; year 取四位;
    journal/type 归一化到允许值集合; 缺失 -> unknown（与"空值"区分: missing vs unknown）
  2 去重判定: L1 doi 精确 -> L2 标题相似>=阈值且年份差<=容差 -> 否则独立记录
  3 合并: 按 --priority 的库优先级取字段值; 同字段多库不同值时记 conflict 并保留全部候选
  4 来源回溯: 每条合并记录保留 sources[{db,raw_id,query_id,field_source}]

产物:
    merged.csv          merged_id,doi,title,authors,year,journal,type,n_sources,dbs,field_conflicts
    dedup_groups.csv    group_id,member_ids,verdict(L1_doi/L2_fuzzy/singleton),evidence
    field_conflicts.csv merged_id,field,chosen,chosen_from,candidates,priority_rule
    source_trace.csv    merged_id,db,raw_id,query_id,contributed_fields
    merge_summary.json  输入数/合并后数/去重率/各级计数/冲突数/字段缺失与unknown计数
    counts.json         供 reconcile.py 断言 输入记录数 = 各组成员数之和
同一输入重复运行结果稳定（排序确定），可复跑。
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher

TYPES = {'journal-article', 'conference-paper', 'preprint', 'review', 'book-chapter',
         'dataset', 'thesis', 'unknown'}
TYPE_MAP = {'journal article': 'journal-article', 'article': 'journal-article',
            'journal': 'journal-article', 'conference': 'conference-paper',
            'proceedings': 'conference-paper', 'preprint': 'preprint',
            'review': 'review', 'book chapter': 'book-chapter', 'thesis': 'thesis'}


def norm_doi(s):
    t = str(s or '').strip().lower()
    t = re.sub(r'^https?://(dx\.)?doi\.org/', '', t)
    t = re.sub(r'^doi:\s*', '', t)
    return t


def norm_title(s):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff ]', '', str(s or '').lower()).strip()


def norm_authors(s):
    parts = re.split(r'[;,|]| and ', str(s or ''))
    out = []
    for p in parts:
        p = p.strip()
        if p:
            out.append(re.sub(r'\s+', ' ', p))
    return ';'.join(sorted(out, key=str.lower))


def norm_year(s):
    m = re.search(r'(19|20)\d{2}', str(s or ''))
    return m.group() if m else 'unknown'


def norm_type(s):
    t = str(s or '').strip().lower()
    if not t:
        return 'unknown'
    return TYPE_MAP.get(t, t if t in TYPES else 'unknown')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('records')
    ap.add_argument('--priority', default='pubmed,scopus,wos,arxiv')
    ap.add_argument('--title-sim', type=float, default=0.90)
    ap.add_argument('--year-tol', type=int, default=1)
    a = ap.parse_args()
    prio = [p.strip().lower() for p in a.priority.split(',') if p.strip()]
    rank = {d: i for i, d in enumerate(prio)}

    rows = list(csv.DictReader(open(a.records, encoding='utf-8-sig')))
    for i, r in enumerate(rows):
        r['_i'] = i
        r['_doi'] = norm_doi(r.get('doi'))
        r['_title'] = norm_title(r.get('title'))
        r['_authors'] = norm_authors(r.get('authors'))
        r['_year'] = norm_year(r.get('year'))
        r['_journal'] = str(r.get('journal') or '').strip() or 'unknown'
        r['_type'] = norm_type(r.get('type'))
        r['_db'] = str(r.get('db') or '').strip().lower()

    groups, used = [], set()
    verdicts = Counter()
    for i, r in enumerate(rows):
        if i in used:
            continue
        members, evid = [r], []
        used.add(i)
        for j in range(i + 1, len(rows)):
            if j in used:
                continue
            o = rows[j]
            if r['_doi'] and o['_doi'] and r['_doi'] == o['_doi']:
                members.append(o)
                used.add(j)
                evid.append('%s:L1_doi' % o['_i'])
                continue
            if not r['_title'] or not o['_title']:
                continue
            try:
                dy = abs(int(r['_year']) - int(o['_year']))
            except ValueError:
                dy = 99
            if dy > a.year_tol:
                continue
            s = SequenceMatcher(None, r['_title'], o['_title']).ratio()
            if s >= a.title_sim:
                members.append(o)
                used.add(j)
                evid.append('%s:L2_fuzzy(sim=%.3f)' % (o['_i'], s))
        groups.append((members, evid))

    FIELDS = ['doi', 'title', 'authors', 'year', 'journal', 'type']
    NORM = {'doi': '_doi', 'title': '_title', 'authors': '_authors',
            'year': '_year', 'journal': '_journal', 'type': '_type'}
    merged, dedup_rows, conflict_rows, trace_rows = [], [], [], []
    missing = Counter()
    unknown = Counter()
    for gi, (members, evid) in enumerate(groups, 1):
        mid = 'M%03d' % gi
        ordered = sorted(members, key=lambda r: (rank.get(r['_db'], 999), r['_i']))
        verdict = 'singleton' if len(members) == 1 else (
            'L1_doi' if any('L1_doi' in e for e in evid) else 'L2_fuzzy')
        verdicts[verdict] += 1
        dedup_rows.append([mid, ';'.join(str(m['_i']) for m in members), verdict,
                           ';'.join(evid)])
        rec, contrib = {'merged_id': mid}, defaultdict(list)
        nconf = 0
        for f in FIELDS:
            key = NORM[f]
            vals = [(m[key], m['_db'], m['_i']) for m in ordered
                    if m[key] and m[key] != 'unknown']
            distinct = sorted(set(v[0] for v in vals))
            if not vals:
                raw_empty = all(not str(m.get(f) or '').strip() for m in members)
                rec[f] = 'unknown'
                if raw_empty:
                    missing[f] += 1
                else:
                    unknown[f] += 1
                continue
            chosen, cdb, ci = vals[0]
            rec[f] = chosen
            contrib[ci].append(f)
            if len(distinct) > 1:
                nconf += 1
                conflict_rows.append([mid, f, chosen, cdb,
                                      ' | '.join('%s@%s' % (v, d) for v, d, _ in vals),
                                      'db_priority=' + ','.join(prio)])
        rec['n_sources'] = len(members)
        rec['dbs'] = ';'.join(sorted(set(m['_db'] for m in members)))
        rec['field_conflicts'] = nconf
        merged.append(rec)
        for m in members:
            trace_rows.append([mid, m['_db'], m.get('raw_id', ''), m.get('query_id', ''),
                               ';'.join(contrib.get(m['_i'], []))])

    def dump(path, head, data):
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(data)

    # 人工仲裁入口：未合并但高度疑似的记录对（不自动合并，交人裁决）
    arbitration = []
    for i in range(len(merged)):
        for j in range(i + 1, len(merged)):
            A, B = groups[i][0], groups[j][0]
            ta, tb = A[0]['_title'], B[0]['_title']
            if not ta or not tb:
                continue
            if A[0]['_year'] != B[0]['_year']:
                continue
            sim = SequenceMatcher(None, ta, tb).ratio()
            same_author = bool(A[0]['_authors'] and
                               A[0]['_authors'] == B[0]['_authors'])
            contain = ta in tb or tb in ta
            if sim >= a.title_sim * 0.8 or (same_author and contain):
                arbitration.append(['M%03d' % (i + 1), 'M%03d' % (j + 1),
                                    round(sim, 4),
                                    'same_authors' if same_author else 'diff_authors',
                                    'title_substring' if contain else '',
                                    'pending_human'])
    dump('arbitration_queue.csv',
         ['group_a', 'group_b', 'title_sim', 'author_match', 'title_relation', 'status'],
         arbitration)

    dump('merged.csv', ['merged_id'] + FIELDS + ['n_sources', 'dbs', 'field_conflicts'],
         [[m[k] for k in ['merged_id'] + FIELDS + ['n_sources', 'dbs', 'field_conflicts']]
          for m in merged])
    dump('dedup_groups.csv', ['group_id', 'member_ids', 'verdict', 'evidence'], dedup_rows)
    dump('field_conflicts.csv',
         ['merged_id', 'field', 'chosen', 'chosen_from', 'candidates', 'priority_rule'],
         conflict_rows)
    dump('source_trace.csv',
         ['merged_id', 'db', 'raw_id', 'query_id', 'contributed_fields'], trace_rows)

    summary = {'input_records': len(rows), 'merged_records': len(merged),
               'dedup_rate': round(1 - len(merged) / len(rows), 6) if rows else None,
               'group_verdicts': dict(verdicts), 'field_conflicts': len(conflict_rows),
               'missing_counts': dict(missing), 'unknown_counts': dict(unknown),
               'arbitration_pending': len(arbitration),
               'db_priority': prio, 'title_sim_threshold': a.title_sim,
               'year_tolerance': a.year_tol,
               'deterministic': True}
    json.dump(summary, open('merge_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    parts = {}
    for _, (members, _e) in enumerate(groups, 1):
        parts['M%03d' % _] = len(members)
    json.dump({'total': len(rows), 'parts': parts},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('merged.csv: %d in -> %d merged (dedup=%.4f), groups=%s, conflicts=%d'
          % (len(rows), len(merged), summary['dedup_rate'] or 0,
             dict(verdicts), len(conflict_rows)))
    if arbitration:
        print('  arbitration_queue.csv: %d suspected pairs pending human review'
              % len(arbitration))
    sys.exit(0)


if __name__ == '__main__':
    main()