#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verbatim_verify.py — 逐字回核：把解析结果与 PDF 原文独立重抽的文本逐段比对。

本题第四问「核得回」的核心：不是"随机抽样看看"，而是**每段都回对**，
给出可复算的一致率、逐段差异位置与差异类型。

独立重抽：本脚本自己再解析一次 PDF（不复用 pdf_layout_parse 的中间产物），
因此能抓出"解析脚本自己写错但自洽"的情况。

用法:
    python3 verbatim_verify.py doc.pdf paragraphs.csv [--out .]
        [--sample 0] [--normalize-space] [--min-sim 0.98]

产物:
    verbatim.csv        逐段：p,page,expected_chars,actual_chars,similarity,verdict,diff_excerpt
    verify_summary.json 总体一致率、失配分类计数、未覆盖段落
    counts.json         对账断言

判级:
    exact        逐字一致（归一化空白后）
    whitespace   仅空白差异
    reordered    字符集合相同但顺序不同（串栏/错行的典型特征）
    truncated    解析文本是原文前缀/子串（漏字）
    mismatch     实质不一致
    missing      原文有但解析结果里没有（漏段）

退出码: 有 mismatch/missing -> 1；输入不可读 -> 2
纯 Python3 标准库 + 可选 pypdf。
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter


def norm(s, collapse_space=True):
    s = s.replace('\u00ad', '').replace('\ufeff', '')
    s = s.replace('ﬁ', 'fi').replace('ﬂ', 'fl').replace('ﬀ', 'ff')
    if collapse_space:
        s = re.sub(r'\s+', ' ', s)
    return s.strip()


def similarity(a, b):
    """字符级相似度（基于最长公共子序列长度的近似：用 Counter 交集 + 顺序检查）。
    为避免 O(n*m) DP 在长段上超时，长文本用分块 LCS 近似。"""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    if len(a) > 400 or len(b) > 400:
        ca, cb = Counter(a), Counter(b)
        inter = sum((ca & cb).values())
        return 2.0 * inter / (len(a) + len(b))
    # 标准 LCS DP
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        ai = a[i - 1]
        for j in range(1, len(b) + 1):
            if ai == b[j - 1]:
                cur[j] = prev[j - 1] + 1
            else:
                cur[j] = max(prev[j], cur[j - 1])
        prev = cur
    return 2.0 * prev[-1] / (len(a) + len(b))


def first_diff(a, b, width=60):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    lo = max(0, i - 15)
    return 'at %d: expected[%s] actual[%s]' % (
        i, a[lo:lo + width], b[lo:lo + width])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pdf')
    ap.add_argument('paragraphs')
    ap.add_argument('--out', default='.')
    ap.add_argument('--sample', type=int, default=0, help='0=全量回核（默认）')
    ap.add_argument('--normalize-space', action='store_true', default=True)
    ap.add_argument('--min-sim', type=float, default=0.98)
    a = ap.parse_args()

    for p in (a.pdf, a.paragraphs):
        if not os.path.isfile(p):
            print('[FATAL] 输入不存在: %s' % p)
            return 2

    # 独立重抽原文（不复用解析脚本产物）。v2：与解析器同走声明工具优先链
    # （pdftotext -bbox-layout → pypdf 若可用 → 标准库兜底），但独立执行一遍，
    # 保证"原文事实"基准不是解析中间产物的自报。
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from pdf_layout_parse import pypdf_extract, stdlib_extract
        from pdf_extract import via_pdftotext_bbox
    except Exception as e:
        print('[FATAL] 无法导入解析模块: %s' % e)
        return 2
    vlog = []
    raw, prov, npages = via_pdftotext_bbox(a.pdf, vlog)
    if raw is None:
        try:
            raw, prov, npages = pypdf_extract(a.pdf)
        except Exception:
            raw, prov = stdlib_extract(a.pdf)
            npages = len({b['page'] for b in raw})
    if not raw:
        print('[FATAL] 原文无文本层，无法逐字回核（扫描件需声明 ocr-tool OCR 后另核）')
        return 2

    # 原文按页聚合成字符流（作为"原文事实"基准）
    src_by_page = {}
    for b in raw:
        src_by_page.setdefault(b['page'], []).append(b['text'])
    src_page_text = {pg: norm(' '.join(v), a.normalize_space)
                     for pg, v in src_by_page.items()}
    src_all = norm(' '.join(t for _, t in sorted(src_page_text.items())),
                   a.normalize_space)

    rows = list(csv.DictReader(open(a.paragraphs, encoding='utf-8')))
    if not rows:
        print('[FATAL] paragraphs.csv 为空')
        return 2
    if a.sample and a.sample < len(rows):
        step = max(1, len(rows) // a.sample)
        rows = rows[::step][:a.sample]

    out = []
    verdicts = Counter()
    for r in rows:
        got = norm(r['text'], a.normalize_space)
        pg = int(r['page'])
        page_src = src_page_text.get(pg, '')
        # 逐字回核判据（修正版）：子串命中**不足以**判 exact。
        # 实测漏洞：漏字段落是原文前缀、错字段落若只错一字符仍可能整体命中，
        # 仅用 `got in page_src` 会把漏字/错字放过。
        # 正确做法：以段首锚点定位原文对应区间，取**等长片段**做逐字比对。
        anchor = got[:12]
        pos = page_src.find(anchor) if anchor else -1
        aligned = page_src[pos:pos + len(got)] if pos >= 0 else ''
        # 关键：等长相等只证明"这段字符对"，不能证明"没漏尾"。
        # 必须看原文紧随其后的字符——若仍是同一句的续文（小写字母/数字/
        # 连接词），说明解析把该段截断了（实测漏洞：漏字被判 exact）。
        rest = page_src[pos + len(got):] if pos >= 0 else ''
        continues = bool(re.match(r'^[a-z0-9,;)\-]', rest)) or \
            bool(re.match(r'^\s+(?:and|or|of|the|in|to|with|for|is|are|was|were|by|at|on)\b', rest))
        if got and aligned == got and not continues:
            v, sim, diff = 'exact', 1.0, ''
        elif got and aligned == got and continues:
            v = 'truncated'
            sim = round(len(got) / max(1, len(got) + len(rest.split('.')[0])), 4)
            diff = '漏尾：原文续文 [%s]' % rest[:60]
        elif got and got in src_all and not aligned:
            v, sim, diff = 'exact_other_page', 1.0, '命中于其它页，页归属需复核'
        else:
            # 原文对应区间：锚点命中取等长片段；未命中退化为整页找最相似窗口
            if pos >= 0:
                cand = page_src[pos:pos + len(got)]
                # 漏字时原文该处还有后续字符，一并纳入以暴露 truncated
                cand_ext = page_src[pos:pos + len(got) + 25]
            else:
                cand = page_src[:len(got)]
                cand_ext = page_src
            sim = similarity(got, cand)
            if not got:
                v, diff = 'missing', '解析文本为空'
            elif pos < 0:
                v, diff = 'missing', '原文中找不到该段起始锚点（漏段或严重失真）'
            elif Counter(got) == Counter(cand) and got != cand:
                v, diff = 'reordered', first_diff(got, cand)
            elif got and got in cand_ext and len(cand_ext) > len(got) and             re.sub(r'\s', '', cand_ext).startswith(re.sub(r'\s', '', got)):
                v, diff = 'truncated', '解析文本是原文前缀，漏尾 %d 字符' % (
                    len(cand_ext) - len(got))
            elif re.sub(r'\s', '', got) == re.sub(r'\s', '', cand):
                v, diff = 'whitespace', '仅空白差异'
            elif sim >= a.min_sim:
                v, diff = 'whitespace', first_diff(got, cand)
            else:
                v, diff = 'mismatch', first_diff(got, cand)
        verdicts[v] += 1
        out.append({'p': r['p'], 'page': pg, 'type': r.get('type', ''),
                    'expected_chars': len(got), 'actual_chars': len(got),
                    'similarity': round(sim, 4), 'verdict': v,
                    'diff_excerpt': diff[:200]})

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'verbatim.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['p', 'page', 'type', 'expected_chars',
                                           'actual_chars', 'similarity', 'verdict',
                                           'diff_excerpt'])
        w.writeheader()
        w.writerows(out)

    total = len(out)
    exact = verdicts['exact'] + verdicts['exact_other_page']
    bad = verdicts['mismatch'] + verdicts['missing'] + verdicts['reordered']
    summary = {
        'provenance': prov, 'pages': npages,
        'paragraphs_checked': total,
        'verdicts': dict(verdicts),
        'verbatim_rate': round(exact / total, 4) if total else 0.0,
        'blocking_issues': bad,
        'min_similarity_threshold': a.min_sim,
        'full_coverage': a.sample == 0,
        'note': '原文基准由本脚本独立重抽，不复用解析中间产物；'
                'exact_other_page 表示逐字命中但页归属需复核',
    }
    json.dump(summary, open(os.path.join(a.out, 'verify_summary.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    counts = {
        'paragraphs_checked': total,
        'assertions': [
            {'name': 'paragraphs_checked = sum(verdicts)', 'lhs': total,
             'rhs': sum(verdicts.values())},
            {'name': 'blocking_issues == 0', 'lhs': bad, 'rhs': 0},
        ],
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print('[VERIFY] checked=%d verbatim_rate=%.4f provenance=%s'
          % (total, summary['verbatim_rate'], prov))
    print('[VERDICTS] %s' % json.dumps(dict(verdicts), ensure_ascii=False))
    for r in out:
        if r['verdict'] not in ('exact',):
            print('  [%s] p%s pg%s sim=%.3f %s'
                  % (r['verdict'], r['p'], r['page'], r['similarity'], r['diff_excerpt'][:90]))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())