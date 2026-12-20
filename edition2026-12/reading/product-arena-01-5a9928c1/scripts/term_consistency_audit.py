#!/usr/bin/env python3
"""term_consistency_audit.py — 术语表真实执行审计（T1-T7）。

本题专属（术语稳）：术语表不是写在提示里而是被真正执行——
逐处出现回查译名一致（含标题/图注/结论）、首现位置可复算、
缩写首现格式、译名来源受控、歧义术语登记、违规逐处定位。
纯 Python3 标准库，确定性输出。

用法:
  python3 term_consistency_audit.py --case case.json --translation translation.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

SOURCES = ('original', 'contextual', 'common_sense')
# 段落角色（题面要求标题/摘要/正文/图注/结论全覆盖）
ROLES = ('title', 'abstract', 'body', 'caption', 'conclusion', 'table_header', 'reference')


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
    terms = tr.get('term_table') or []
    bilingual = tr.get('bilingual') or []
    if not src_paras and not terms and not bilingual:
        print('EMPTY_INPUT: 原文/术语表/译文全空，无法审计')
        write_csv(os.path.join(args.out, 'term_audit.csv'),
                  ['term', 'para', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    src_by_para = {p.get('para'): p for p in src_paras}
    tgt_by_para = {b.get('para'): b for b in bilingual}
    # 跨页归并映射：被归并源段 → 译文段（术语核验须查归并后的译文）
    pmap = tr.get('paragraph_map') or []
    merged_to = {}
    for m in pmap:
        for s in (m.get('merged_from') or []):
            merged_to[s] = m.get('tgt_para')

    # T1 术语表条目齐备、来源受控
    seen_en = set()
    term_map = {}
    for t in terms:
        en = str(t.get('en', '')).strip()
        zh = str(t.get('zh', '')).strip()
        tissues = []
        if not en or not zh:
            tissues.append('term_entry_incomplete')
        if en.lower() in seen_en:
            tissues.append(f'term_duplicate_entry:{en}')
        seen_en.add(en.lower())
        src = str(t.get('source', ''))
        if src not in SOURCES:
            tissues.append(f'term_source_unknown:{src}')
        # T2 首现位置可复算：first_seen 指向的段落原文须真实含该术语
        fs = str(t.get('first_seen', ''))
        m = re.search(r'para\s*(\d+)', fs)
        if not m:
            tissues.append(f'first_seen_unparseable:{fs}')
        else:
            pn = int(m.group(1))
            sp = src_by_para.get(pn)
            if sp is None:
                tissues.append(f'first_seen_para_unknown:{pn}')
            elif en.lower() not in str(sp.get('src', '')).lower():
                tissues.append(f'first_seen_not_containing_term:{pn}')
            else:
                # 首现须是全文最早出现段
                earlier = [p.get('para') for p in src_paras
                           if isinstance(p.get('para'), int) and p['para'] < pn
                           and en.lower() in str(p.get('src', '')).lower()]
                if earlier:
                    tissues.append(f'first_seen_not_earliest:{pn}>para{min(earlier)}')
        # T3 缩写首现格式：全大写缩写须"中文全称（英文缩写）"或译名含缩写
        if re.fullmatch(r'[A-Z][A-Z0-9\-]{1,9}', en):
            if en not in zh and f'（{en}）' not in zh and f'({en})' not in zh:
                tissues.append(f'abbr_first_format:{en}:zh={zh}')
        term_map[en.lower()] = t
        ok = not tissues
        rows.append([en, fs, 'PASS' if ok else 'FAIL', ';'.join(tissues)])
        issues.extend(f'{en}: {i}' for i in tissues)

    # T4 逐处出现核验：原文每段含术语 ⇒ 译文该段必须用锁定译名
    #     且不得出现该术语的其他译名（violations 逐处定位）
    alt_names = {}
    for t in terms:
        for a in (t.get('rejected_variants') or []):
            alt_names.setdefault(str(t.get('en', '')).lower(), []).append(str(a))
    n_occ = 0
    n_ok = 0
    for p in sorted(src_paras, key=lambda x: x.get('para', 0)):
        pn = p.get('para')
        src_text = str(p.get('src', ''))
        role = str(p.get('role', 'body'))
        tb = tgt_by_para.get(pn)
        if tb is None and pn in merged_to:
            tb = tgt_by_para.get(merged_to[pn])  # 跨页归并段查归并后译文
        tgt_text = str(tb.get('tgt', '')) if tb else ''
        for en_l, t in sorted(term_map.items()):
            if not re.search(r'(?<![A-Za-z0-9])' + re.escape(en_l) + r'(?![A-Za-z0-9])',
                             src_text.lower()):
                continue
            n_occ += 1
            zh = str(t.get('zh', ''))
            oissues = []
            if tb is None:
                oissues.append('term_occurrence_untranslated（原文含术语但译文段缺失）')
            else:
                # 缩写允许以英文原形出现在译文中（中文全称（缩写）格式）
                zh_core = re.sub(r'[（(][A-Z0-9\-]+[)）]', '', zh).strip()
                if zh not in tgt_text and zh_core and zh_core not in tgt_text:
                    if re.search(r'(?<![A-Za-z0-9])' + re.escape(en_l) + r'(?![A-Za-z0-9])',
                                 tgt_text.lower()) and re.fullmatch(r'[A-Z][A-Z0-9\-]{1,9}', t.get('en', '')):
                        pass  # 缩写以原形保留合规
                    else:
                        oissues.append(f'term_not_locked:期望「{zh}」')
                for a in alt_names.get(en_l, []):
                    if a and a in tgt_text:
                        oissues.append(f'term_variant_used:{a}（须用锁定译名{zh}）')
            if oissues:
                rows.append([t.get('en'), f'para{pn}({role})', 'FAIL', ';'.join(oissues)])
                issues.extend(f"{t.get('en')}@para{pn}: {i}" for i in oissues)
            else:
                n_ok += 1
                rows.append([t.get('en'), f'para{pn}({role})', 'PASS', ''])

    # T5 角色覆盖：术语出现的角色分布登记（标题/图注/结论不得漏查）
    roles_hit = sorted({str(p.get('role', 'body')) for p in src_paras
                        if any(re.search(r'(?<![A-Za-z0-9])' + re.escape(en) + r'(?![A-Za-z0-9])',
                                         str(p.get('src', '')).lower()) for en in term_map)})
    # T6 术语表漏收：原文高频领域词未进表（recovery 升级人工确认，非阻断）
    word_freq = {}
    for p in src_paras:
        for w in re.findall(r'[A-Za-z][A-Za-z\-]{5,}', str(p.get('src', ''))):
            wl = w.lower()
            if wl not in term_map:
                word_freq[wl] = word_freq.get(wl, 0) + 1
    for w, c in sorted(word_freq.items()):
        if c >= 3:
            recovery.append(f'{w}: 原文出现{c}次未入术语表，请人工确认是否领域术语')

    write_csv(os.path.join(args.out, 'term_audit.csv'),
              ['term', 'para', 'verdict', 'issues'], rows)
    summary = {
        'terms': len(terms), 'occurrences': n_occ, 'consistent': n_ok,
        'violations': n_occ - n_ok, 'roles_covered': roles_hit,
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    # 对账三件套：产物绝对路径 + sources 哈希（排除 result.json 自身）+ evidence 同源统计
    _mine = {'term_audit.csv': os.path.join(args.out, 'term_audit.csv'),
             'term_summary.json': os.path.join(args.out, 'term_summary.json')}
    summary['artifacts'] = {k: os.path.abspath(v) for k, v in sorted(_mine.items())
                            if os.path.isfile(v)}
    summary['sources'] = {'artifacts': {k: _sha256(v)
                                        for k, v in sorted(summary['artifacts'].items())
                                        if os.path.isfile(v)},
                          'inputs': {'case.json': _sha256(args.case),
                                     'translation.json': _sha256(args.translation)}}
    summary['evidence'] = {'terms': len(terms), 'occurrences': n_occ,
                           'consistent': n_ok,
                           'consistency_ratio': (round(n_ok / n_occ, 4) if n_occ else None),
                           'violations': n_occ - n_ok,
                           'roles_covered': roles_hit,
                           'recovery_count': len(recovery),
                           'blocking': len(issues)}
    with open(os.path.join(args.out, 'term_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'term_consistency_audit: terms={len(terms)} occurrences={n_occ} '
          f'consistent={n_ok} violations={n_occ - n_ok} blocking={len(issues)} recovery={len(recovery)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())