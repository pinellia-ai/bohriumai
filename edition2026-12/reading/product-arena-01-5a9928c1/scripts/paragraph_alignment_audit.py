#!/usr/bin/env python3
"""paragraph_alignment_audit.py — 段落全与双语对照审计（P1-P7）。

本题专属（段落全+可核验）：长文跨页跨栏不漏段不重段不错位，
段号与原文一一对应，跨页归并保留两端定位，双语对照逐段可回查，
译法依据非空，未译部分诚实标注而不是含混处理。
纯 Python3 标准库，确定性输出。

用法:
  python3 paragraph_alignment_audit.py --case case.json --translation translation.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys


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



def _sha256(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--translation', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        tr = strict_load(args.translation)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    src_paras = case.get('paragraphs') or []
    bilingual = tr.get('bilingual') or []
    pmap = tr.get('paragraph_map') or []
    if not src_paras and not bilingual:
        print('EMPTY_INPUT: 原文/译文全空，无法审计')
        write_csv(os.path.join(args.out, 'paragraph_audit.csv'),
                  ['para', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    src_ids = [p.get('para') for p in src_paras]
    tgt_ids = [b.get('para') for b in bilingual]
    src_by = {p.get('para'): p for p in src_paras}
    tgt_by = {b.get('para'): b for b in bilingual}

    # P1 count 对账：原文段数 == 译文段数（跨页归并须显式 merge 登记）
    merges = {m.get('tgt_para'): m for m in pmap if m.get('merged_from')}
    expected = len(src_paras) - sum(len(m.get('merged_from', [])) - 1
                                    for m in merges.values() if m.get('merged_from'))
    if len(bilingual) != expected:
        issues.append(f'paragraph_count_mismatch:src={len(src_paras)},tgt={len(bilingual)},expected={expected}')

    # P2 漏段/重段/幻影段（漏段按源段覆盖核验，含归并段；重段按译文段号）
    if len(tgt_ids) != len(set(tgt_ids)):
        dup = sorted({x for x in tgt_ids if tgt_ids.count(x) > 1}, key=str)
        issues.append(f'tgt_duplicate_para:{dup}')
    mapped_src = set()
    for m in pmap:
        if m.get('merged_from'):
            mapped_src.update(m['merged_from'])
        elif m.get('src_para') is not None:
            mapped_src.add(m['src_para'])
    for b in bilingual:
        if b.get('src_para') is not None:
            mapped_src.add(b['src_para'])
    missing = sorted(set(src_ids) - mapped_src, key=str)
    # 源段在 map 中登记但译文段实际缺失（幻影映射）同样算漏段
    map_tgt = {m.get('tgt_para') for m in pmap}
    ghost = sorted(t for t in map_tgt if t not in set(tgt_ids))
    if ghost:
        issues.append(f'map_tgt_missing_in_bilingual:{ghost}（映射登记但译文段缺失）')
        for t in ghost:
            for m in pmap:
                if m.get('tgt_para') == t:
                    if m.get('merged_from'):
                        missing = sorted(set(missing) | set(m['merged_from']), key=str)
                    elif m.get('src_para') is not None:
                        missing = sorted(set(missing) | {m['src_para']}, key=str)
    phantom = sorted(set(tgt_ids) - set(src_ids) - set(merges), key=str)
    if missing:
        issues.append(f'src_para_untranslated:{missing}（不漏段）')
    if phantom:
        issues.append(f'tgt_phantom_para:{phantom}（译文段号须对应原文）')

    # P3 段号一一对应 + 顺序不错位（译文段序须与原文段序单调一致）
    pairs = []
    for b in sorted(bilingual, key=lambda x: x.get('para', 0)):
        sp = b.get('src_para', b.get('para'))
        if isinstance(sp, int) and isinstance(b.get('para'), int):
            pairs.append((b['para'], sp))
    inversions = [(a, b) for i, a in enumerate(pairs) for b in pairs[i + 1:]
                  if a[0] < b[0] and a[1] > b[1]]
    if inversions:
        issues.append(f'paragraph_order_inverted:{inversions[:5]}（错位）')

    # P4 逐段核验：src 逐字一致、tgt 非空、译法依据、回查定位
    n_ok = 0
    for b in sorted(bilingual, key=lambda x: x.get('para', 0)):
        pn = b.get('para')
        bissues = []
        sp = src_by.get(b.get('src_para', pn))
        if sp is None:
            bissues.append('src_para_unknown')
        else:
            # 双语对照的 src 必须逐字等于原文（防改写原文冒充对照）
            # 跨页归并段：src 须等于 merged_from 各源段按序拼接（空白规范化）
            merge = merges.get(pn)
            if merge and merge.get('merged_from'):
                expect = ' '.join(str(src_by[s].get('src', '')).strip()
                                  for s in merge['merged_from'] if s in src_by)
                got = re.sub(r'\s+', ' ', str(b.get('src', '')).strip())
                if got != re.sub(r'\s+', ' ', expect):
                    bissues.append('bilingual_src_not_verbatim（归并对照须等于源段按序拼接）')
            elif str(b.get('src', '')).strip() != str(sp.get('src', '')).strip():
                bissues.append('bilingual_src_not_verbatim（对照原文须逐字一致）')
        tgt = str(b.get('tgt', '')).strip()
        if not tgt:
            bissues.append('tgt_empty（未译须诚实标注而非空串含混）')
        elif tgt in ('[未译]', '[untranslated]', 'TODO'):
            if not str(b.get('untranslated_reason', '')).strip():
                bissues.append('untranslated_without_reason')
        # 译法依据（可核验：每段说明译法依据或标注难点）
        if not str(b.get('translation_note', '')).strip() and not str(b.get('basis', '')).strip():
            bissues.append('translation_basis_missing（每段须可说明译法依据）')
        # 回查定位：page/para 至少一种可复算
        loc = b.get('src_loc') or {}
        if sp is not None:
            page = loc.get('page', sp.get('page'))
            if page is not None and sp.get('page') is not None and page != sp.get('page'):
                bissues.append(f'src_loc_page_mismatch:{page}!={sp.get("page")}')
        ok = not bissues
        if ok:
            n_ok += 1
        rows.append([pn, 'bilingual', 'PASS' if ok else 'FAIL', ';'.join(bissues)])
        issues.extend(f'para{pn}: {i}' for i in bissues)

    # P5 跨页归并核验：merged_from 各段须真实存在且页号不同，两端定位保留
    for tp, m in sorted(merges.items(), key=lambda x: str(x[0])):
        mfrom = m.get('merged_from') or []
        missues = []
        pages = set()
        for s in mfrom:
            if s not in src_by:
                missues.append(f'merged_from_unknown:{s}')
            else:
                pages.add(src_by[s].get('page'))
        if len(pages) < 2 and len(mfrom) > 1:
            missues.append('merge_without_cross_page（同页段落不应归并）')
        if not m.get('src_loc_both_ends'):
            missues.append('merge_ends_loc_missing（跨页归并须保留两端定位）')
        if tp not in tgt_by:
            missues.append(f'merge_tgt_missing:{tp}')
        ok = not missues
        rows.append([tp, 'merge', 'PASS' if ok else 'FAIL', ';'.join(missues)])
        issues.extend(f'merge{tp}: {i}' for i in missues)

    # P6 paragraph_map 覆盖核验
    map_tgt = {m.get('tgt_para') for m in pmap}
    unmapped = sorted(set(tgt_ids) - map_tgt, key=str)
    if pmap and unmapped:
        issues.append(f'paragraph_map_incomplete:{unmapped}')

    write_csv(os.path.join(args.out, 'paragraph_audit.csv'),
              ['para', 'check', 'verdict', 'issues'], rows)
    summary = {
        'src_paras': len(src_paras), 'tgt_paras': len(bilingual), 'merges': len(merges),
        'pass': n_ok, 'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    # 对账三件套：产物绝对路径 + sources 哈希（排除 result.json 自身）+ evidence 同源统计
    _mine = {'paragraph_audit.csv': os.path.join(args.out, 'paragraph_audit.csv'),
             'paragraph_summary.json': os.path.join(args.out, 'paragraph_summary.json')}
    summary['artifacts'] = {k: os.path.abspath(v) for k, v in sorted(_mine.items())
                            if os.path.isfile(v)}
    summary['sources'] = {'artifacts': {k: _sha256(v)
                                        for k, v in sorted(summary['artifacts'].items())
                                        if os.path.isfile(v)},
                          'inputs': {'case.json': _sha256(args.case),
                                     'translation.json': _sha256(args.translation)}}
    summary['evidence'] = {'src_paras': len(src_paras), 'tgt_paras': len(bilingual),
                           'merges': len(merges), 'pass': n_ok,
                           'coverage': (round(len(bilingual) / len(src_paras), 4)
                                        if src_paras else None),
                           'recovery_count': len(recovery),
                           'blocking': len(issues)}
    with open(os.path.join(args.out, 'paragraph_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'paragraph_alignment_audit: src={len(src_paras)} tgt={len(bilingual)} '
          f'merges={len(merges)} pass={n_ok} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())