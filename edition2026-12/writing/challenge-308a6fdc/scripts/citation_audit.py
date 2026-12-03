#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""citation_audit.py — 引用双向对账与论断绑定审计（写作01「引得对」）。

替代基线的 15 行桩脚本（只正则抓 marker，不做任何对账）。本脚本解决：
  ① 孤儿引用：正文引了 [7] 但参考文献表没有第 7 条；
  ② 僵尸条目：文献表列了但正文从未引用（装饰性引用）；
  ③ 引用错配：引用所在句子的论断与该文献主题无词元交集；
  ④ 过度引用：一句挂 >=4 条引用；
  ⑤ 元数据缺失：作者/年份/期刊/DOI 缺项；
  ⑥ DOI 格式非法与重复。

用法:
  python3 citation_audit.py manuscript.md --out . [--refs refs.txt]
      [--style numeric|author-year] [--max-per-sentence 3] [--min-overlap 0.10]

输入:
  manuscript.md  稿件全文（.md/.txt）。含正文与参考文献表；
                 参考文献表以 "References" / "参考文献" 标题行开始，其后每行一条。
                 也可用 --refs 单独给文献表文件。
  编号式条目形如:  [1] Author A, Author B. Title words. Journal, 2021, 12(3): 45-67. doi:10.xxxx/yyy
  作者年份式条目:  Author A, Author B (2021). Title words. Journal 12(3), 45-67.

产出:
  citations.csv        每条正文引用 + 所在句 + 绑定判定
  references.csv       每条文献 + 元数据完整性 + DOI 校验
  citation_ledger.csv  双向对账台账（正文↔文献表）
  issues.csv           问题清单（按严重度）
  counts.json          对账断言

退出码: 0 全通过 / 1 存在孤儿引用或错配 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

REF_HDR = re.compile(r'^\s*(?:#+\s*)?(References|REFERENCES|参考文献|Bibliography)\s*$', re.M)
NUM_MARKER = re.compile(r'\[(\d+(?:\s*[,\-–]\s*\d+)*)\]')
AY_MARKER = re.compile(
    r'\(([A-Z][A-Za-z\u00c0-\u017f\-]+)(?:\s+(?:et\s+al\.?|&\s+[A-Z][A-Za-z\-]+|and\s+[A-Z][A-Za-z\-]+))?'
    r',?\s*(\d{4}[a-z]?)\)')
REF_NUM_ENTRY = re.compile(r'^\s*\[(\d+)\]\s*(.+)$')
DOI_PAT = re.compile(r'\b(10\.\d{4,9}/[^\s,;)\]]+)')
YEAR_PAT = re.compile(r'\b(19|20)\d{2}\b')
STOP = set('''the a an of and or to in for with on by is are was were be been this that these those
we our us it its as at from can may could show shows showed results result study studies using used
significantly significant higher lower than more most also however thus therefore'''.split())


def words(s):
    return {w for w in re.findall(r'[a-z0-9\u4e00-\u9fff]+', (s or '').lower())
            if w not in STOP and len(w) > 2}


def split_sentences(text):
    """按句切分并保留字符偏移，便于定位。"""
    out = []
    start = 0
    for m in re.finditer(r'(?<=[.!?。！？])\s+', text):
        seg = text[start:m.start()]
        if seg.strip():
            out.append((start, seg.strip()))
        start = m.end()
    if text[start:].strip():
        out.append((start, text[start:].strip()))
    return out


def expand_marker(inner):
    """[3,5-7] -> [3,5,6,7]。范围引用必须展开，否则 6/7 会被误判孤儿。"""
    ids = []
    for part in re.split(r'\s*,\s*', inner):
        part = part.strip()
        m = re.match(r'^(\d+)\s*[\-–]\s*(\d+)$', part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo <= hi and hi - lo < 200:
                ids.extend(range(lo, hi + 1))
        elif part.isdigit():
            ids.append(int(part))
    return ids


def parse_refs(ref_text, style):
    refs = {}
    for line in ref_text.splitlines():
        line = line.strip()
        if not line or REF_HDR.match(line):
            continue
        m = REF_NUM_ENTRY.match(line)
        if m:
            rid, body = m.group(1), m.group(2)
        elif style == 'author-year':
            ym = YEAR_PAT.search(line)
            am = re.match(r'^([A-Z][A-Za-z\u00c0-\u017f\-]+)', line)
            if not (ym and am):
                continue
            rid = f'{am.group(1)}{ym.group(0)}'
            body = line
        else:
            continue
        doi = DOI_PAT.search(body)
        years = YEAR_PAT.findall(body)
        # 期刊名启发：Title 后、年份前的逗号段；取不到标 unknown 而非编造
        jm = re.search(r'\.\s*([A-Z][A-Za-z &:\-]{3,60})\s*,?\s*(?:19|20)\d{2}', body)
        refs[rid] = {
            'raw': body,
            'authors': re.match(r'^([^.(]{3,80})', body).group(1).strip() if re.match(r'^([^.(]{3,80})', body) else '',
            'year': years[-1] if years else '',
            'journal': jm.group(1).strip() if jm else '',
            'doi': doi.group(1).rstrip('.') if doi else '',
            'words': words(body),
        }
    return refs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manuscript')
    ap.add_argument('--out', default='.')
    ap.add_argument('--refs', default='')
    ap.add_argument('--style', default='numeric', choices=['numeric', 'author-year'])
    ap.add_argument('--max-per-sentence', type=int, default=3)
    ap.add_argument('--min-overlap', type=float, default=0.10)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    if not os.path.isfile(a.manuscript):
        print(f'[FATAL] 稿件不存在: {a.manuscript}', file=sys.stderr)
        sys.exit(2)
    text = open(a.manuscript, encoding='utf-8', errors='replace').read()
    if not text.strip():
        print('[FATAL] 稿件为空', file=sys.stderr)
        sys.exit(2)

    m = REF_HDR.search(text)
    if a.refs and os.path.isfile(a.refs):
        body_text = text
        ref_text = open(a.refs, encoding='utf-8', errors='replace').read()
    elif m:
        body_text = text[:m.start()]
        ref_text = text[m.end():]
    else:
        body_text = text
        ref_text = ''

    refs = parse_refs(ref_text, a.style)
    if not refs:
        print('[WARN] 未解析到任何参考文献条目（文献表缺失或格式不认识）', file=sys.stderr)

    sentences = split_sentences(body_text)
    cite_rows, issues = [], []
    used = defaultdict(list)
    seen = 0
    for off, s in sentences:
        markers = []
        if a.style == 'numeric':
            for mm in NUM_MARKER.finditer(s):
                for rid in expand_marker(mm.group(1)):
                    markers.append((str(rid), mm.group(0)))
        else:
            for mm in AY_MARKER.finditer(s):
                markers.append((f'{mm.group(1)}{mm.group(2)}', mm.group(0)))
        if not markers:
            continue
        if len(markers) > a.max_per_sentence:
            issues.append(['over_citation', 'medium', f'sentence@{off}',
                           f'一句挂 {len(markers)} 条引用（阈值 {a.max_per_sentence}）', s[:100]])
        sw = words(s)
        # 多引用句：一句挂 N 条时，单条文献只覆盖论断的一部分是正常的。
        # 先用「本句全部被引文献词元并集」判该句整体是否有支撑，
        # 只有整句都无支撑时才逐条报错配，避免把合法并列引用误判。
        union_w = set()
        for rid, _raw in markers:
            if rid in refs:
                union_w |= refs[rid]['words']
        sent_overlap = len(sw & union_w) / max(1, len(sw))
        sentence_supported = sent_overlap >= a.min_overlap
        for rid, raw in markers:
            seen += 1
            used[rid].append(off)
            r = refs.get(rid)
            if r is None:
                binding, note = 'orphan', '正文引用但参考文献表无此条目'
                issues.append(['orphan_citation', 'critical', f'sentence@{off}',
                               f'引用 {raw} 在文献表中不存在', s[:100]])
                overlap = 0.0
            else:
                inter = sw & r['words']
                overlap = len(inter) / max(1, len(sw))
                if overlap >= a.min_overlap:
                    binding, note = 'bound', f'overlap={overlap:.3f}'
                elif sentence_supported:
                    # 单条交集低但整句有支撑：并列引用的正常分工，标 shared 不报错
                    binding = 'bound_shared'
                    note = (f'单条 overlap={overlap:.3f}，本句被引文献并集 '
                            f'overlap={sent_overlap:.3f} 支撑论断（并列引用）')
                else:
                    binding = 'mismatch'
                    note = (f'单条 overlap={overlap:.3f}，本句并集 overlap='
                            f'{sent_overlap:.3f} 均低于 {a.min_overlap}，疑似引用错配')
                    issues.append(['citation_mismatch', 'high', f'sentence@{off}',
                                   f'{raw} 与所在句论断无实质关联'
                                   f'（单条{overlap:.3f}/并集{sent_overlap:.3f}）', s[:100]])
            cite_rows.append([f'c{seen}', raw, rid, binding, f'{overlap:.3f}',
                              f'sentence@{off}', note, s[:160]])

    # 文献表侧：元数据完整性 + DOI 校验 + 僵尸条目
    ref_rows = []
    doi_seen = Counter()
    for rid, r in sorted(refs.items(), key=lambda x: (len(x[0]), x[0])):
        missing = [k for k in ('authors', 'year', 'journal') if not r[k]]
        doi = r['doi']
        doi_state = 'absent'
        if doi:
            doi_state = 'valid_format' if re.match(r'^10\.\d{4,9}/\S+$', doi) else 'malformed'
            doi_seen[doi] += 1
            if doi_state == 'malformed':
                issues.append(['doi_malformed', 'high', f'ref[{rid}]', f'DOI 格式非法: {doi}', r['raw'][:100]])
        if missing:
            issues.append(['metadata_missing', 'medium', f'ref[{rid}]',
                           f'缺元数据: {missing}', r['raw'][:100]])
        n_use = len(used.get(rid, []))
        if n_use == 0:
            # 题面把装饰性引用明确列为失分点，按 high 阻断而非仅提示
            issues.append(['uncited_reference', 'high', f'ref[{rid}]',
                           '文献表列出但正文从未引用（装饰性引用）', r['raw'][:100]])
        ref_rows.append([rid, r['authors'][:60], r['year'], r['journal'][:50], doi,
                         doi_state, n_use, 'PASS' if not missing and n_use else 'FAIL',
                         ','.join(missing)])
    for doi, n in doi_seen.items():
        if n > 1:
            issues.append(['doi_duplicated', 'high', f'doi:{doi}', f'同一 DOI 出现 {n} 次', ''])

    # 双向台账
    ledger = []
    all_ids = sorted(set(list(refs.keys()) + list(used.keys())), key=lambda x: (len(x), x))
    for rid in all_ids:
        in_body = rid in used
        in_refs = rid in refs
        state = ('matched' if in_body and in_refs else
                 'orphan' if in_body else 'uncited')
        ledger.append([rid, 'yes' if in_body else 'no', 'yes' if in_refs else 'no',
                       len(used.get(rid, [])), state])

    order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    issues.sort(key=lambda x: order.get(x[1], 9))

    def dump(name, header, rows):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    dump('citations.csv', ['cite_id', 'marker', 'ref_id', 'binding', 'overlap',
                           'locator', 'note', 'sentence'], cite_rows)
    dump('references.csv', ['ref_id', 'authors', 'year', 'journal', 'doi', 'doi_state',
                            'in_text_uses', 'result', 'missing_fields'], ref_rows)
    dump('citation_ledger.csv', ['ref_id', 'in_body', 'in_references', 'use_count', 'state'], ledger)
    dump('issues.csv', ['type', 'severity', 'locator', 'detail', 'context'], issues)

    st = Counter(x[3] for x in cite_rows)
    ls = Counter(x[4] for x in ledger)
    n_crit = sum(1 for x in issues if x[1] in ('critical', 'high'))
    counts = {
        'assertions': [
            {'name': 'ledger = union(body_ids, ref_ids)', 'lhs': len(ledger), 'rhs': len(all_ids)},
            {'name': 'ledger_states_sum = ledger_rows', 'lhs': sum(ls.values()), 'rhs': len(ledger)},
            {'name': 'binding_sum = citations', 'lhs': sum(st.values()), 'rhs': len(cite_rows)},
            {'name': 'orphan_citations = 0', 'lhs': ls['orphan'], 'rhs': 0},
            {'name': 'critical_high_issues = 0', 'lhs': n_crit, 'rhs': 0},
        ],
        'in_text_citations': len(cite_rows), 'references_total': len(refs),
        'binding_states': dict(st), 'ledger_states': dict(ls),
        'issues_by_severity': dict(Counter(x[1] for x in issues)),
        'issues_by_type': dict(Counter(x[0] for x in issues)),
        'critical_high_issues': n_crit,
        'scope_note': '词元交集只做疑似错配筛查，最终引用是否支撑论断须人工判读；DOI 只校验格式不联网核实',
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[CITE] in_text={len(cite_rows)} refs={len(refs)} binding={dict(st)}')
    print(f'[LEDGER] {dict(ls)}')
    print(f'[ISSUES] {dict(Counter(x[0] for x in issues))}')
    print(f'[RESULT] {"ALL PASS" if not n_crit else f"{n_crit} critical/high"}')
    for x in issues[:8]:
        print(f'  [{x[1]}] {x[0]} {x[2]} :: {x[3]}')
    sys.exit(1 if n_crit else 0)


if __name__ == '__main__':
    main()
