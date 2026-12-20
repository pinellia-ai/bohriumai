#!/usr/bin/env python3
"""relation_fidelity_audit.py — 关系准保真审计（F1-F8）。

本题专属（关系准）：数字/单位/公式/文献编号原样保留（不改写不换算）、
否定与限定范围保持、因果让步强度对应、指代对象明确、
图表编号与题注对应、译不准部分明确标注。
纯 Python3 标准库，确定性输出（数字池逐段对照）。

用法:
  python3 relation_fidelity_audit.py --case case.json --translation translation.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

# 否定/限定/因果/让步标记（中英对照核验）
NEG_EN = re.compile(r'\b(not|no|never|neither|nor|without|fail(?:ed|s)?\s+to|unlikely)\b', re.I)
NEG_ZH = re.compile(r'(没有|未|不|无|并非|绝不|从不|未能|不会|难以)')
LIMIT_EN = re.compile(r'\b(only|just|merely|solely|at\s+least|at\s+most|up\s+to|approximately|about)\b', re.I)
LIMIT_ZH = re.compile(r'(仅|只|唯一|至少|至多|最多|高达|约|大约|左右)')
CAUS_EN = re.compile(r'\b(because|since|therefore|thus|hence|leads?\s+to|results?\s+in|causes?|due\s+to)\b', re.I)
CAUS_ZH = re.compile(r'(因为|由于|因此|所以|从而|导致|引起|使得|致使)')
CONC_EN = re.compile(r'\b(although|though|even\s+though|despite|however|nevertheless|whereas)\b', re.I)
CONC_ZH = re.compile(r'(虽然|尽管|即使|然而|但是|不过|却)')


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def numbers(s):
    """独立数字 token（含小数/百分号）；公式/文献编号中的数字单独核验。"""
    return set(re.findall(r'(?<![A-Za-z0-9_.])\d+(?:\.\d+)?%?(?![A-Za-z0-9_.])', str(s)))


def units(s):
    return set(re.findall(r'\d+(?:\.\d+)?\s*(?:mg|g|kg|ml|mL|L|mm|cm|nm|um|μm|°C|K|Pa|kPa|MPa|'
                          r'mM|μM|nM|wt%|vol%|h|min|s|days?|weeks?|cycles?|mA/cm2|mA\s*h/g)', str(s)))


def formulas(s):
    return set(re.findall(r'\$[^$]+\$|\\\([^)]+\\\)|\b[A-Z][a-z]?\d+(?:[A-Z][a-z]?\d+)+\b', str(s)))


def citations(s):
    return set(re.findall(r'\[\d+(?:[,，\-–]\s*\d+)*\]|\(\d{4}\)|\b(?:et\s+al\.?|ibid\.)', str(s)))


def figrefs(s):
    """图表/公式编号 → 规范化 (kind, num)：Fig. 2 与 图 2 视为同一编号。"""
    out = set()
    for m in re.finditer(r'\b(Fig(?:ure)?\.?|Table|Eq(?:uation)?\.?)\s*(\d+[a-z]?)\b', str(s), re.I):
        kind = m.group(1).lower().rstrip('.')
        kind = {'fig': 'figure', 'figure': 'figure', 'table': 'table',
                'eq': 'equation', 'equation': 'equation'}.get(kind, kind)
        out.add((kind, m.group(2).lower()))
    for m in re.finditer(r'(图|表|式)\s*(\d+[a-z]?)', str(s)):
        kind = {'图': 'figure', '表': 'table', '式': 'equation'}[m.group(1)]
        out.add((kind, m.group(2).lower()))
    return out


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
    rel_audit = tr.get('relations_audit') or []
    if not src_paras and not bilingual:
        print('EMPTY_INPUT: 原文/译文全空，无法审计')
        write_csv(os.path.join(args.out, 'relation_audit.csv'),
                  ['para', 'type', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    src_by = {p.get('para'): p for p in src_paras}
    tgt_by = {b.get('para'): b for b in bilingual}
    # 跨页归并：原文侧也须按 merged_from 拼接后再与译文对照
    pmap = tr.get('paragraph_map') or []
    merge_src = {}
    for m in pmap:
        mf = m.get('merged_from') or []
        if mf and m.get('tgt_para') is not None:
            merge_src[m['tgt_para']] = ' '.join(
                str(src_by[s].get('src', '')) for s in mf if s in src_by)
    rel_by = {}
    for r in rel_audit:
        rel_by.setdefault(r.get('para'), []).append(r)

    n_checks = 0
    for pn in sorted(set(src_by) | set(tgt_by), key=lambda x: (x is None, x)):
        sp = src_by.get(pn)
        tb = tgt_by.get(pn)
        if sp is None or tb is None:
            continue  # 漏段/幻影由段落审计器负责
        src = merge_src.get(pn, str(sp.get('src', '')))  # 归并段用拼接原文
        tgt = str(tb.get('tgt', ''))
        if tgt in ('[未译]', '[untranslated]', 'TODO', ''):
            continue  # 未译段由段落审计器核验 reason
        pissues = []

        # F1 数字原样保留（不改写不换算）：原文数字池 ⊆ 译文数字池
        sn, tn = numbers(src), numbers(tgt)
        lost = sorted(sn - tn)
        if lost:
            pissues.append(f'number_lost:{",".join(lost)}（数字须原样保留）')
        added = sorted(tn - sn)
        # 译文新增数字须有依据（中文数字转写如"三"不产生阿拉伯数字；新增即疑似改写）
        if added:
            note = str(tb.get('translation_note', '')) + str(tb.get('basis', ''))
            if not any(a in note for a in added):
                pissues.append(f'number_added_unexplained:{",".join(added)}')
        n_checks += 1
        rows.append([pn, 'number', 'PASS' if not any('number' in i for i in pissues) else 'FAIL',
                     ';'.join(i for i in pissues if 'number' in i)])

        # F2 单位一致（含数值+单位组合）
        su, tu = units(src), units(tgt)
        u_lost = sorted(su - tu)
        if u_lost:
            pissues.append(f'unit_lost:{",".join(u_lost)}')
        n_checks += 1
        rows.append([pn, 'unit', 'PASS' if not u_lost else 'FAIL', ';'.join(u_lost)])

        # F3 公式/化学式原样
        sf, tf = formulas(src), formulas(tgt)
        f_lost = sorted(sf - tf)
        if f_lost:
            pissues.append(f'formula_lost:{",".join(f_lost)}')
        n_checks += 1
        rows.append([pn, 'formula', 'PASS' if not f_lost else 'FAIL', ';'.join(f_lost)])

        # F4 文献引用标记保留
        sc, tc = citations(src), citations(tgt)
        c_lost = sorted(sc - tc)
        if c_lost:
            pissues.append(f'citation_lost:{",".join(c_lost)}')
        n_checks += 1
        rows.append([pn, 'citation', 'PASS' if not c_lost else 'FAIL', ';'.join(c_lost)])

        # F5 图表/公式编号对应（Fig. 2 ↔ 图 2 规范化后对照）
        sg, tg = figrefs(src), figrefs(tgt)
        g_lost = sorted(sg - tg)
        if g_lost:
            pissues.append('figref_lost:' + ','.join(f'{k}#{n}' for k, n in g_lost))
        n_checks += 1
        rows.append([pn, 'figref', 'PASS' if not g_lost else 'FAIL', ';'.join(g_lost)])

        # F6 否定范围保持：原文有否定 ⇒ 译文须有否定（不得把否定译丢）
        if NEG_EN.search(src) and not NEG_ZH.search(tgt):
            pissues.append('negation_lost（原文否定译文缺失）')
        n_checks += 1
        rows.append([pn, 'negation', 'PASS' if 'negation_lost' not in ';'.join(pissues) else 'FAIL',
                     'negation_lost' if 'negation_lost（原文否定译文缺失）' in pissues else ''])

        # F7 限定/因果/让步对应（recovery 级：词面缺失升级人工确认，不硬阻断）
        for name, en_re, zh_re in (('limit', LIMIT_EN, LIMIT_ZH),
                                   ('causal', CAUS_EN, CAUS_ZH),
                                   ('concessive', CONC_EN, CONC_ZH)):
            if en_re.search(src) and not zh_re.search(tgt):
                recovery.append(f'para{pn}: {name} 标记译文词面缺失，请人工确认范围/强度是否保持')
        n_checks += 1
        rows.append([pn, 'logic', 'PASS', ''])

        # F8 指代核验：原文 it/they/this 开头小句 ⇒ relations_audit 须有 reference 条目
        if re.search(r'\b(It|They|This|These|Those)\b', src):
            refs = [r for r in rel_by.get(pn, []) if r.get('type') == 'reference']
            if not refs:
                pissues.append('reference_unaudited（指代句须登记先行词复核）')
            else:
                for r in refs:
                    if not str(r.get('antecedent', '')).strip():
                        pissues.append('reference_antecedent_empty')
        n_checks += 1
        rows.append([pn, 'reference', 'PASS' if not any('reference' in i for i in pissues) else 'FAIL',
                     ';'.join(i for i in pissues if 'reference' in i)])

        issues.extend(f'para{pn}: {i}' for i in pissues)

    # relations_audit 自报 ok=true 须与实测一致（自报标志不得替代真实核验）
    for r in sorted(rel_audit, key=lambda x: (str(x.get('para')), str(x.get('type')))):
        if r.get('ok') is True:
            pn = r.get('para')
            measured_fail = [i for i in issues if i.startswith(f'para{pn}:')]
            if measured_fail:
                issues.append(f"para{pn}: relations_audit_self_report_conflict（自报ok=true但实测有失败项）")
                rows.append([pn, 'self_report', 'FAIL', 'self_report_conflict'])

    write_csv(os.path.join(args.out, 'relation_audit.csv'),
              ['para', 'type', 'verdict', 'issues'], rows)
    summary = {
        'paras_checked': len(set(src_by) & set(tgt_by)), 'checks': n_checks,
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    # 对账三件套：产物绝对路径 + sources 哈希（排除 result.json 自身）+ evidence 同源统计
    _mine = {'relation_audit.csv': os.path.join(args.out, 'relation_audit.csv'),
             'relation_summary.json': os.path.join(args.out, 'relation_summary.json')}
    summary['artifacts'] = {k: os.path.abspath(v) for k, v in sorted(_mine.items())
                            if os.path.isfile(v)}
    summary['sources'] = {'artifacts': {k: _sha256(v)
                                        for k, v in sorted(summary['artifacts'].items())
                                        if os.path.isfile(v)},
                          'inputs': {'case.json': _sha256(args.case),
                                     'translation.json': _sha256(args.translation)}}
    summary['evidence'] = {'paras_checked': summary['paras_checked'],
                           'checks': n_checks,
                           'recovery_count': len(recovery),
                           'blocking': len(issues)}
    with open(os.path.join(args.out, 'relation_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'relation_fidelity_audit: paras={summary["paras_checked"]} checks={n_checks} '
          f'blocking={len(issues)} recovery={len(recovery)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())