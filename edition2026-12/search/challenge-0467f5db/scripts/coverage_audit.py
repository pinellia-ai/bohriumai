#!/usr/bin/env python3
"""参考集覆盖率与漏检归因（本题「覆盖测量 + 漏检分类」的量化证据）。

用法:
    python3 coverage_audit.py reference.csv retrieved.csv [--out coverage.csv] \
        [--fuzzy-year 1] [--title-sim 0.88]

reference.csv  参考集（冻结版本），列: ref_id,doi,title,authors,year,source,include_reason[,status]
retrieved.csv  检索结果，列: doi,title,authors,year,db[,query_id]

命中判定三级（逐级降级，每条记录判定级别）:
    L1 identifier   DOI/PMID/arXiv 归一化后精确匹配
    L2 fuzzy        标题归一化相似度 >= --title-sim 且年份差 <= --fuzzy-year
    L3 manual       以上都不成立 -> 未命中，进人工裁决队列（不自动判命中）

漏检归因（未命中项逐条给可操作类别 + 判定证据）:
    synonym_gap      标题词与已用查询词无交集 -> 查询词未覆盖同义表达
    field_narrow     参考集 source 不在检索库集合内 -> 来源库未收录
    window_cut       参考集 year 落在检索年份范围之外 -> 时间窗截断
    identifier_broken 参考集标识符缺失或格式异常
    unknown          以上均不成立，需人工裁决

产物:
    coverage.csv        ref_id,matched,hit_level,retrieved_id,doi,title,year,miss_reason,evidence
    coverage_summary.json  参考集数/命中数/覆盖率/遗漏率/各级命中计数/各漏因计数
    supplementary_queries.csv  按漏因给出的补检建议（查询式方向 + 预期新增来源）
覆盖率与漏因计数由脚本真实统计，不手算。
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher


def norm_id(s):
    t = str(s or '').strip().lower()
    t = re.sub(r'^https?://(dx\.)?doi\.org/', '', t)
    t = re.sub(r'^doi:\s*', '', t)
    return t.strip()


def norm_title(s):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff ]', '', str(s or '').lower()).strip()


def words(s):
    return set(w for w in norm_title(s).split() if len(w) > 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('reference')
    ap.add_argument('retrieved')
    ap.add_argument('--out', default='coverage.csv')
    ap.add_argument('--fuzzy-year', type=int, default=1)
    ap.add_argument('--title-sim', type=float, default=0.88)
    a = ap.parse_args()

    ref = list(csv.DictReader(open(a.reference, encoding='utf-8-sig')))
    ret = list(csv.DictReader(open(a.retrieved, encoding='utf-8-sig')))
    by_id = {}
    for i, r in enumerate(ret):
        k = norm_id(r.get('doi'))
        if k:
            by_id.setdefault(k, i)
    ret_titles = [(i, norm_title(r.get('title')), r.get('year')) for i, r in enumerate(ret)]
    dbs = set(str(r.get('db') or '').strip().lower() for r in ret if r.get('db'))
    qwords = set()
    for r in ret:
        qwords |= words(r.get('title'))
    years = []
    for r in ret:
        try:
            years.append(int(str(r.get('year'))[:4]))
        except (TypeError, ValueError):
            pass
    ylo, yhi = (min(years), max(years)) if years else (None, None)

    rows, levels, misses = [], Counter(), Counter()
    hit = 0
    for r in ref:
        rid = r.get('ref_id') or r.get('doi') or r.get('title')
        doi = norm_id(r.get('doi'))
        lvl, idx = '', None
        if doi and doi in by_id:
            lvl, idx = 'L1_identifier', by_id[doi]
        else:
            nt = norm_title(r.get('title'))
            try:
                ry = int(str(r.get('year'))[:4])
            except (TypeError, ValueError):
                ry = None
            best, bsim = None, 0.0
            for i, t, y in ret_titles:
                if not nt or not t:
                    continue
                try:
                    iy = int(str(y)[:4])
                except (TypeError, ValueError):
                    iy = None
                if ry is not None and iy is not None and abs(ry - iy) > a.fuzzy_year:
                    continue
                s = SequenceMatcher(None, nt, t).ratio()
                if s > bsim:
                    best, bsim = i, s
            if best is not None and bsim >= a.title_sim:
                lvl, idx = 'L2_fuzzy', best
        if lvl:
            hit += 1
            levels[lvl] += 1
            rows.append([rid, 'YES', lvl, idx, r.get('doi'), r.get('title'),
                         r.get('year'), '', 'title_sim=%.3f' % bsim if lvl == 'L2_fuzzy' else 'id_exact'])
            continue
        reason, ev = 'unknown', '需人工裁决'
        src = str(r.get('source') or '').strip().lower()
        try:
            ry = int(str(r.get('year'))[:4])
        except (TypeError, ValueError):
            ry = None
        if not doi or not re.match(r'^10\.\d{4,9}/', doi):
            reason, ev = 'identifier_broken', 'doi=%r 缺失或非标准格式' % r.get('doi')
        elif ylo is not None and ry is not None and not (ylo <= ry <= yhi):
            reason, ev = 'window_cut', 'ref_year=%s 超出检索年份范围[%s,%s]' % (ry, ylo, yhi)
        elif src and dbs and src not in dbs:
            reason, ev = 'field_narrow', 'ref_source=%s 不在检索库集合 %s' % (src, sorted(dbs))
        elif words(r.get('title')) and not (words(r.get('title')) & qwords):
            reason, ev = 'synonym_gap', '标题实词与已检索标题词无交集'
        misses[reason] += 1
        rows.append([rid, 'NO', 'L3_manual', '', r.get('doi'), r.get('title'),
                     r.get('year'), reason, ev])

    with open(a.out, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['ref_id', 'matched', 'hit_level', 'retrieved_idx', 'doi',
                    'title', 'year', 'miss_reason', 'evidence'])
        w.writerows(rows)
    n = len(ref)
    summary = {'reference_total': n, 'retrieved_total': len(ret), 'hit': hit,
               'coverage_rate': round(hit / n, 6) if n else None,
               'miss_rate': round((n - hit) / n, 6) if n else None,
               'hit_levels': dict(levels), 'miss_reasons': dict(misses),
               'retrieved_dbs': sorted(dbs), 'retrieved_year_range': [ylo, yhi],
               'title_sim_threshold': a.title_sim, 'fuzzy_year_tolerance': a.fuzzy_year}
    json.dump(summary, open('coverage_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    sug = {'synonym_gap': ('扩展同义词/缩写/旧称，用 OR 组配主题词', '同库扩词'),
           'field_narrow': ('新增未覆盖来源库', '跨库补检'),
           'window_cut': ('放宽时间窗至参考集年份范围', '同库扩窗'),
           'identifier_broken': ('用标题+作者+年份人工核对标识符', '人工裁决'),
           'unknown': ('人工裁决后再定补检方向', '人工裁决')}
    with open('supplementary_queries.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['miss_reason', 'count', 'suggested_action', 'channel', 'expected_gain_refs'])
        for k, v in misses.most_common():
            act, ch = sug.get(k, ('人工裁决', '人工裁决'))
            w.writerow([k, v, act, ch, v])
    print('%s: ref=%d hit=%d coverage=%.4f miss_reasons=%s'
          % (a.out, n, hit, summary['coverage_rate'] or 0, dict(misses)))
    json.dump({'total': n, 'parts': {'hit': hit, 'missed': n - hit}},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    sys.exit(0)


if __name__ == '__main__':
    main()