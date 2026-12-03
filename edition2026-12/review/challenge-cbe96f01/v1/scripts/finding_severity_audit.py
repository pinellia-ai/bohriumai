#!/usr/bin/env python3
"""finding_severity_audit.py — 发现分级与四件套交付审计（F1-F8）。

本题专属（修订段 Concrete source-bound audit）：typed findings 按六类问题分型
（事实核验/引用支持/方法设计/统计报告/论证链/学术规范），严重度受控，
**no forced or planted defect verdicts**（不得为凑数硬判缺陷，每条 finding 须有
原文证据定位），待复核标记不凭空补结论，四件套（findings/raw_outputs/run_log/
scoring_sheet）真实存在性核验，评分表三列逐条核过。
纯 Python3 标准库，确定性输出。

用法:
  python3 finding_severity_audit.py --case case.json --review review.json --out OUTDIR [--deliverables-dir DIR]
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

CATEGORIES = ('fact_verification', 'citation_support', 'method_design',
              'statistical_reporting', 'argument_chain', 'academic_norms')
SEVERITIES = ('critical', 'major', 'minor', 'suggestion')
KINDS = ('factual_error', 'insufficient_evidence', 'normative_issue', 'advisory')
STATUSES = ('confirmed', 'needs_review', 'unverifiable')


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip().lower()


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--review', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--deliverables-dir', default=None,
                    help='四件套文件所在目录（存在性核验）')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        rv = strict_load(args.review)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    paragraphs = case.get('paragraphs') or []
    findings = rv.get('findings') or []
    deliverables = rv.get('deliverables') or {}
    scoring = rv.get('scoring_sheet') or []
    if not paragraphs and not findings:
        print('EMPTY_INPUT: 原文/发现清单全空，无法审计')
        write_csv(os.path.join(args.out, 'finding_audit.csv'),
                  ['finding_id', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    para_by = {p.get('para'): p for p in paragraphs}
    full_text = norm_ws('\n'.join(str(p.get('src', '')) for p in paragraphs))

    # F1-F6 逐条 finding 核验
    n_ok = 0
    seen_fid = set()
    cat_count = {c: 0 for c in CATEGORIES}
    for f in sorted(findings, key=lambda x: str(x.get('finding_id', ''))):
        fid = str(f.get('finding_id', ''))
        fissues = []
        if fid in seen_fid:
            fissues.append(f'finding_duplicate:{fid}')
        seen_fid.add(fid)
        cat = str(f.get('category', ''))
        if cat not in CATEGORIES:
            fissues.append(f'category_unknown:{cat}（六类问题分型受控）')
        else:
            cat_count[cat] += 1
        sev = str(f.get('severity', ''))
        if sev not in SEVERITIES:
            fissues.append(f'severity_unknown:{sev}')
        kind = str(f.get('kind', ''))
        if kind not in KINDS:
            fissues.append(f'kind_unknown:{kind}（事实错误/证据不足/规范问题/建议性意见四分）')
        status = str(f.get('status', 'confirmed'))
        if status not in STATUSES:
            fissues.append(f'status_unknown:{status}')
        # F2 证据定位可复算：loc 段落真实 + evidence_quote 逐字命中原文
        loc = f.get('loc') or {}
        pn = loc.get('paragraph')
        sp = para_by.get(pn)
        quote = str(f.get('evidence_quote', ''))
        if status == 'confirmed':
            if sp is None:
                fissues.append(f'loc_paragraph_unknown:{pn}')
            if not quote.strip():
                fissues.append('evidence_quote_empty（confirmed 须有原文证据）')
            elif norm_ws(quote) not in full_text:
                fissues.append('evidence_quote_not_in_source（证据须逐字命中原文）')
            elif sp is not None and norm_ws(quote) not in norm_ws(sp.get('src', '')):
                fissues.append(f'evidence_quote_not_in_loc_para:{pn}（证据须落到定位段）')
        elif status == 'needs_review':
            # F4 待复核须说明疑点，不凭空补结论
            if not str(f.get('review_reason', '')).strip():
                fissues.append('needs_review_without_reason')
        elif status == 'unverifiable':
            if not str(f.get('missing_reason', '')).strip():
                fissues.append('unverifiable_without_missing_reason')
        # F3 判断依据非空（换人复核可得同一结论）
        if not str(f.get('basis', '')).strip():
            fissues.append('basis_empty（须给判断依据）')
        # F5 严重度与类型匹配：advisory 不得 critical/major
        if kind == 'advisory' and sev in ('critical', 'major'):
            fissues.append(f'severity_kind_mismatch:advisory+{sev}')
        if kind == 'factual_error' and sev == 'suggestion':
            fissues.append('severity_kind_mismatch:factual_error+suggestion（事实错误不得降为建议）')
        # F6 修改建议：critical/major 须给 suggestion
        if sev in ('critical', 'major') and not str(f.get('suggestion', '')).strip():
            fissues.append('suggestion_missing（critical/major 须给修改建议）')
        ok = not fissues
        if ok:
            n_ok += 1
        rows.append([fid, f'{cat}/{sev}/{status}', 'PASS' if ok else 'FAIL', ';'.join(fissues)])
        issues.extend(f'{fid}: {i}' for i in fissues)

    # F7 四件套存在性核验（题面硬性要求：结论清单+原始输出+运行日志+评分表）
    required = ('findings', 'run_log', 'scoring_sheet')
    for key in required:
        if not deliverables.get(key):
            issues.append(f'deliverable_missing:{key}')
    raw = deliverables.get('raw_outputs') or []
    if not raw:
        issues.append('deliverable_missing:raw_outputs')
    if args.deliverables_dir:
        for key in required:
            fn = deliverables.get(key)
            if fn and not os.path.isfile(os.path.join(args.deliverables_dir, str(fn))):
                issues.append(f'deliverable_file_absent:{fn}')
        for fn in raw:
            if not os.path.isfile(os.path.join(args.deliverables_dir, str(fn))):
                issues.append(f'deliverable_file_absent:{fn}')

    # F8 评分表核验：正确性/完整性/可复现性三列逐条核过
    if scoring:
        for s in sorted(scoring, key=lambda x: str(x.get('item', ''))):
            sissues = []
            for col in ('correctness', 'completeness', 'reproducibility'):
                v = s.get(col)
                if v is None:
                    sissues.append(f'scoring_col_missing:{col}')
                elif not isinstance(v, (int, float)) or not (0 <= v <= 1):
                    sissues.append(f'scoring_col_bad:{col}={v}')
            if not str(s.get('checked_by', '')).strip():
                sissues.append('scoring_not_checked（须逐条核过签注）')
            ok = not sissues
            rows.append([str(s.get('item', '')), 'scoring', 'PASS' if ok else 'FAIL', ';'.join(sissues)])
            issues.extend(f"scoring:{s.get('item')}: {i}" for i in sissues)
    else:
        issues.append('scoring_sheet_empty（评分表须逐条核过）')

    write_csv(os.path.join(args.out, 'finding_audit.csv'),
              ['finding_id', 'check', 'verdict', 'issues'], rows)
    summary = {
        'findings': len(findings), 'pass': n_ok, 'by_category': cat_count,
        'needs_review': sum(1 for f in findings if f.get('status') == 'needs_review'),
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'finding_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'finding_severity_audit: findings={len(findings)} pass={n_ok} '
          f'needs_review={summary["needs_review"]} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())