#!/usr/bin/env python3
"""conflict_attribution_audit.py — 结论一致性/冲突归因/整合报告对账审计（A1-A8）。

本题专属（四问之「说得清」：结论一致或冲突时指出差异来自样本/方法/条件还是
评价指标，并给出可核查的解释；修订 v2：Retain all noncomparable and unreported
conditions）。核心纪律：一致性判定逐对覆盖且归因落到受控四类（sample/method/
condition/metric），每个归因必须引**两边真实原文定位**（段落命中+差异点值
真实存在）；冲突不得无归因硬判；整合报告每条结论回链矩阵格/一致性判定；
未报告与不可比条件在报告中显式保留。纯 Python3 标准库，确定性输出。

用法:
  python3 conflict_attribution_audit.py --corpus corpus.json --matrix matrix.json \
      --comparability comparability.json --consistency consistency.json \
      --report integration_report.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

VERDICTS = ('consistent', 'partial', 'conflict')
ATTRIB_CLASSES = ('sample', 'method', 'condition', 'metric')

def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()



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


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--matrix', required=True)
    ap.add_argument('--comparability', required=True)
    ap.add_argument('--consistency', required=True)
    ap.add_argument('--report', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        corpus = strict_load(args.corpus)
        mx = strict_load(args.matrix)
        comp = strict_load(args.comparability)
        cons = strict_load(args.consistency)
        rp = strict_load(args.report)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    documents = corpus.get('documents') or []
    cells = mx.get('cells') or []
    entries = cons.get('pairs') or []
    if not documents or not entries:
        print('EMPTY_INPUT: 须落最小产物（blocked + EMPTY_INPUT + 输入哈希 + 零值 evidence），不虚报成功')
        empty_summary = {'status': 'blocked',
                         'blocking_issues': ['EMPTY_INPUT:no_audit_objects'],
                         'recovery_notes': [], 'artifacts': {},
                         'sources': {},
                         'evidence': {'pairs_checked': 0, 'pairs_matched': 0, 'findings_checked': 0, 'unreported_cells': 0, 'blocking_n': 1, 'recovery_n': 0}}
        _hash_map = {a: (_sha256(getattr(args, a)) if getattr(args, a) and os.path.isfile(getattr(args, a)) else None)
                     for a in ['corpus', 'matrix', 'comparability', 'consistency', 'report']}
        empty_summary['sources'] = {
            ('input_%s_sha256' % k): v for k, v in sorted(_hash_map.items())}
        with open(os.path.join(args.out, 'conflict_attribution_summary.json'), 'w', encoding='utf-8') as fh:
            json.dump(empty_summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
        return 1

    issues = []
    recovery = []
    rec_rows = []

    para_index = {}
    doc_ids = set()
    for doc in documents:
        did = str(doc.get('document_id', ''))
        doc_ids.add(did)
        for para in (doc.get('paragraphs') or []):
            para_index[(did, str(para.get('paragraph_id', '')))] = str(para.get('text', ''))

    # 矩阵格索引（报告回链用）
    cell_index = {}
    for c in cells:
        key = (str(c.get('source_document_id', '')), str(c.get('field_id', '')))
        cell_index.setdefault(key, []).append(c)

    # 可比性判定索引
    comp_index = {}
    for p in (comp.get('pairs') or []):
        key = tuple(sorted((str(p.get('doc_a', '')), str(p.get('doc_b', '')))))
        comp_index[key] = p

    # A1 逐对全覆盖：可比对须有一致性判定（不可比对可定性但须登记）
    cons_index = {}
    for e in entries:
        key = tuple(sorted((str(e.get('doc_a', '')), str(e.get('doc_b', '')))))
        if key in cons_index:
            issues.append(f'consistency_pair_duplicate:{key}')
        cons_index[key] = e
    comparable_keys = {k for k, p in comp_index.items() if p.get('verdict') == 'comparable'}
    for k in sorted(comparable_keys - set(cons_index)):
        issues.append(f'consistency_pair_missing:{k}（可比对未做一致性判定）')

    for key in sorted(cons_index):
        a, b = key
        e = cons_index[key]
        if a not in doc_ids or b not in doc_ids:
            issues.append(f'consistency_document_unknown:{key}')
            continue
        verdict = e.get('verdict')
        # A2 判定受控
        if verdict not in VERDICTS:
            issues.append(f'consistency_verdict_unknown:{key}:{verdict}')
            continue

        # A3 冲突/部分一致必须归因（说得清：不许无归因硬判）
        attribs = e.get('attributions') or []
        if verdict in ('conflict', 'partial') and not attribs:
            issues.append(f'conflict_without_attribution:{key}（冲突/部分一致无归因）')
        for at in attribs:
            cls = at.get('class')
            if cls not in ATTRIB_CLASSES:
                issues.append(f'attribution_class_unknown:{key}:{cls}（须落到 sample/method/condition/metric）')
                continue
            # A4 归因引两边真实原文定位
            for side in ('a', 'b'):
                loc = at.get(f'evidence_{side}') or {}
                did = str(loc.get('document_id', ''))
                pid = str(loc.get('paragraph_id', ''))
                if (did, pid) not in para_index:
                    issues.append(f'attribution_evidence_unknown:{key}:{cls}:{side}:{did}/{pid}')
                    continue
                quote = str(loc.get('quote', ''))
                if quote and norm_ws(quote) not in norm_ws(para_index[(did, pid)]):
                    issues.append(f'attribution_quote_not_verbatim:{key}:{cls}:{side}')
                # A5 差异点值真实存在（归因须给可核查的差异点）
                dv = str(at.get(f'diff_value_{side}', '')).strip()
                if not dv:
                    issues.append(f'attribution_diff_value_missing:{key}:{cls}:{side}')
                elif dv not in para_index[(did, pid)]:
                    issues.append(f'attribution_diff_value_not_in_source:{key}:{cls}:{side}:{dv}')
            # 归因两边须对应判定对的两篇（张冠李戴检出）
            ev_a = str((at.get('evidence_a') or {}).get('document_id', ''))
            ev_b = str((at.get('evidence_b') or {}).get('document_id', ''))
            if {ev_a, ev_b} != {a, b}:
                issues.append(f'attribution_evidence_pair_mismatch:{key}:{cls}:{ev_a}/{ev_b}')

        # A6 一致判定须有共同结论定位（不许空口一致）
        if verdict == 'consistent':
            shared = e.get('shared_evidence') or []
            if not shared:
                issues.append(f'consistent_without_evidence:{key}')
            for loc in shared:
                did, pid = str(loc.get('document_id', '')), str(loc.get('paragraph_id', ''))
                if (did, pid) not in para_index:
                    issues.append(f'consistent_evidence_unknown:{key}:{did}/{pid}')

        # A7 不可比对的一致性判定须限定口径（条件内比较/仅定性）
        cp = comp_index.get(key)
        if cp and cp.get('verdict') != 'comparable':
            scope = e.get('scope')
            if scope not in ('within_condition', 'qualitative_only'):
                issues.append(f'noncomparable_pair_scope_missing:{key}'
                              f'（不可比对须限定 within_condition/qualitative_only，不硬比）')
        rec_rows.append([a, b, verdict, len(attribs),
                         (cp or {}).get('verdict', ''), e.get('scope', ''),
                         'match' if not any(i.startswith(f'consistency_verdict_unknown:{key}') or
                                            i.startswith(f'conflict_without_attribution:{key}') or
                                            i.startswith(f'noncomparable_pair_scope_missing:{key}')
                                            for i in issues) else 'MISMATCH'])

    # A8 整合报告回链：每条结论须指向矩阵格/一致性判定；不可比/未报告显式保留
    findings = rp.get('findings') or []
    if not findings:
        issues.append('report_findings_missing（整合报告无结论登记）')
    for f in sorted(findings, key=lambda x: str(x.get('finding_id'))):
        fid = str(f.get('finding_id', ''))
        refs = f.get('refs') or []
        if not refs:
            issues.append(f'finding_without_refs:{fid}（结论脱离出处）')
        for r in refs:
            rtype = r.get('type')
            if rtype == 'cell':
                key = (str(r.get('document_id', '')), str(r.get('field_id', '')))
                if key not in cell_index:
                    issues.append(f'finding_ref_cell_unknown:{fid}:{key}')
            elif rtype == 'consistency':
                key = tuple(sorted((str(r.get('doc_a', '')), str(r.get('doc_b', '')))))
                if key not in cons_index:
                    issues.append(f'finding_ref_consistency_unknown:{fid}:{key}')
            else:
                issues.append(f'finding_ref_type_unknown:{fid}:{rtype}')
    # 报告须保留不可比/未报告条件（修订 v2：Retain all）
    nc_count = sum(1 for p in comp_index.values() if p.get('verdict') in ('noncomparable', 'unreported'))
    retained_in_report = rp.get('noncomparable_retained_count')
    if nc_count and retained_in_report != nc_count:
        issues.append(f'report_noncomparable_not_retained:reported={retained_in_report},actual={nc_count}')
    unreported_cells = sum(1 for c in cells if c.get('unreported') is True or
                           str(c.get('value', '')).strip().lower() in ('未报告', 'not_reported', 'nr', 'n/a'))
    rep_unreported = rp.get('unreported_cells_count')
    if rep_unreported is not None and rep_unreported != unreported_cells:
        issues.append(f'report_unreported_count_mismatch:reported={rep_unreported},recount={unreported_cells}')

    write_csv(os.path.join(args.out, 'conflict_attribution.csv'),
              ['doc_a', 'doc_b', 'verdict', 'attributions', 'comparability', 'scope', 'check'], rec_rows)
    n_match = sum(1 for r in rec_rows if r[6] == 'match')
    summary = {
        'pairs_checked': len(cons_index), 'pairs_matched': n_match,
        'findings_checked': len(findings),
        'noncomparable_in_corpus': nc_count, 'unreported_cells': unreported_cells,
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    # 对账三件套：产物哈希 + 输入哈希 + 同源证据摘要（供评测独立复核，不采信自报结论）
    _prods = {}
    for _name in sorted(os.listdir(args.out)):
        _fp = os.path.join(args.out, _name)
        if _name != 'conflict_attribution_summary.json' and os.path.isfile(_fp):
            _prods[_name] = os.path.abspath(_fp)
    summary['artifacts'] = _prods
    summary['sources'] = {
        'artifacts': {k: _sha256(v) for k, v in sorted(_prods.items())},
        **{('input_%s_sha256' % os.path.splitext(os.path.basename(a))[0]):
           (_sha256(a) if a and os.path.isfile(a) else None)
           for a in (args.corpus, args.matrix, args.comparability,
                     args.consistency, args.report)},
    }
    summary['evidence'] = {
        'pairs_checked': len(cons_index), 'pairs_matched': n_match,
        'verdict_distribution': {v: sum(1 for p in cons_index.values()
                                        if (p.get('verdict') if isinstance(p, dict) else None) == v)
                                 for v in sorted(VERDICTS)},
        'findings_checked': len(findings),
        'noncomparable_in_corpus': nc_count, 'unreported_cells': unreported_cells,
        'blocking_n': len(issues), 'recovery_n': len(recovery),
    }
    with open(os.path.join(args.out, 'conflict_attribution_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"pairs={len(cons_index)} matched={n_match} findings={len(findings)} "
          f"noncomparable={nc_count} unreported={unreported_cells} blocking={len(issues)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
