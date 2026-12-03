#!/usr/bin/env python3
"""criteria_screening_audit.py — 文献筛选判据与全记录覆盖审计（C1-C8）。

本题专属：判据从研究问题推导（非标题词面）、全记录筛选一条不漏、
依据必须引摘要原文（不是标题）、综述/原创与预印本/正式版分离、
缺失元数据诚实登记。纯 Python3 标准库，确定性输出。

用法:
  python3 criteria_screening_audit.py --case case.json --screening screening.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入/证据不足; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

DIMENSIONS = ('subject', 'design', 'population', 'type', 'timerange', 'evidence')
VERDICTS = ('relevant', 'partially_relevant', 'not_relevant')
TYPES = ('original_research', 'review', 'preprint', 'published', 'other', 'unknown')
# 标题词面依据的特征：只引标题不引摘要
TITLE_ONLY = re.compile(r'^(标题|title)[:：]', re.I)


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
    ap.add_argument('--case', required=True, help='case.json（研究问题+候选记录全量）')
    ap.add_argument('--screening', required=True, help='筛选产物 JSON')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        scr = strict_load(args.screening)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    records = case.get('records') or case.get('candidates') or []
    question = str(case.get('research_question', '')).strip()
    criteria = scr.get('criteria') or []
    screening = scr.get('screening') or []
    if not records and not criteria and not screening:
        print('EMPTY_INPUT: 候选集/判据/筛选全空，无法审计')
        write_csv(os.path.join(args.out, 'screening_audit.csv'),
                  ['record_id', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    by_rid = {str(r.get('record_id', '')): r for r in records}
    crit_ids = set()

    # C1 判据齐备且维度受控、从研究问题推导
    if not question:
        issues.append('research_question_missing（判据无从推导）')
    if not criteria:
        issues.append('criteria_missing（无判据表，筛选不可复核）')
    q_words = set(re.findall(r'[A-Za-z][A-Za-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', question.lower()))
    for c in criteria:
        cid = str(c.get('criterion_id', ''))
        if not cid or cid in crit_ids:
            issues.append(f'criterion_id_bad:{cid}')
        crit_ids.add(cid)
        dim = str(c.get('dimension', ''))
        if dim not in DIMENSIONS:
            issues.append(f'criterion_dimension_unknown:{cid}:{dim}')
        rule = str(c.get('rule', '')).strip()
        if not rule:
            issues.append(f'criterion_rule_empty:{cid}')
        w = c.get('weight')
        if not isinstance(w, (int, float)) or not (0 < w <= 1):
            issues.append(f'criterion_weight_bad:{cid}:{w}')
        # C2 判据须与研究问题词面有交集（防凭空判据）
        rule_words = set(re.findall(r'[A-Za-z][A-Za-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', rule.lower()))
        if q_words and rule_words and not (q_words & rule_words):
            recovery.append(f'{cid}: 判据规则与研究问题无词面交集，请人工确认推导链')
        rows.append([cid, 'criteria', 'PASS' if not any(
            i.endswith(f':{cid}') or f':{cid}:' in i for i in issues) else 'FAIL',
            dim])

    # C3 全记录覆盖（count 对账，一条不漏）
    sids = [str(s.get('record_id', '')) for s in screening]
    if len(sids) != len(set(sids)):
        dup = sorted({x for x in sids if sids.count(x) > 1})
        issues.append(f'screening_duplicate_rows:{",".join(dup)}')
    missing = sorted(set(by_rid) - set(sids))
    extra = sorted(set(sids) - set(by_rid))
    if missing:
        issues.append(f'records_unscreened:{",".join(missing)}（全记录筛选一条不漏）')
    if extra:
        issues.append(f'screening_phantom_record:{",".join(extra)}')

    # C4-C8 逐条筛选核验
    n_ok = 0
    for s in sorted(screening, key=lambda x: str(x.get('record_id', ''))):
        rid = str(s.get('record_id', ''))
        rec = by_rid.get(rid, {})
        sissues = []
        verdict = str(s.get('verdict', ''))
        if verdict not in VERDICTS:
            sissues.append(f'verdict_unknown:{verdict}')
        # C4 依据引摘要原文（不是标题）
        basis = str(s.get('basis', '')).strip()
        abstract = str(rec.get('abstract', ''))
        title = str(rec.get('title', ''))
        if not basis:
            sissues.append('basis_empty（每条决定须可复核）')
        else:
            nb = norm_ws(basis)
            # 提取 basis 中的引文部分（冒号后或整句）
            quote = nb.split('：', 1)[-1].split(':', 1)[-1].strip()
            if TITLE_ONLY.match(basis):
                sissues.append('basis_title_only（依据不得只引标题）')
            elif norm_ws(abstract) and quote and quote not in norm_ws(abstract):
                # 允许短语级命中：basis 的实词至少 80% 出现在摘要
                bw = set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', quote))
                aw = set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', norm_ws(abstract)))
                if bw and len(bw - aw) / len(bw) > 0.2:
                    if norm_ws(title) and quote in norm_ws(title):
                        sissues.append('basis_from_title_not_abstract')
                    else:
                        sissues.append('basis_not_in_abstract（依据须引摘要原文）')
            elif not norm_ws(abstract):
                # C7 摘要缺失：允许依据标题但必须登记 uncertainty
                unc = str(s.get('uncertainty', '')).strip()
                if not unc:
                    sissues.append('abstract_missing_without_uncertainty')
        # C5 类型/版本分离标注
        rtype = str(s.get('type', ''))
        if rtype not in TYPES:
            sissues.append(f'type_unknown:{rtype}')
        src_type = str(rec.get('type', ''))
        if src_type and rtype and rtype != 'unknown' and src_type != rtype:
            sissues.append(f'type_mismatch_source:{rtype}!={src_type}')
        ver = str(s.get('version', ''))
        if not ver:
            sissues.append('version_missing（preprint/published 须标注）')
        # C6 判据命中须真实存在
        breakdown = s.get('score_breakdown') or {}
        for k in sorted(breakdown):
            if k not in crit_ids:
                sissues.append(f'breakdown_criterion_unknown:{k}')
        # C8 年份缺失诚实登记
        year = rec.get('year')
        if year in (None, '', 0) and not str(s.get('uncertainty', '')).strip():
            sissues.append('year_missing_without_uncertainty')
        # not_relevant 也须给依据（排除决定可复核）
        if verdict == 'not_relevant' and not basis:
            sissues.append('exclusion_without_basis')
        ok = not sissues
        if ok:
            n_ok += 1
        rows.append([rid, 'screening', 'PASS' if ok else 'FAIL', ';'.join(sissues)])
        issues.extend(f'{rid}: {i}' for i in sissues)

    write_csv(os.path.join(args.out, 'screening_audit.csv'),
              ['record_id', 'check', 'verdict', 'issues'], rows)
    summary = {
        'records': len(records), 'criteria': len(criteria), 'screening': len(screening),
        'coverage_ok': not missing and not extra, 'pass': n_ok,
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'screening_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(args.out, 'screening_recovery.json'), 'w', encoding='utf-8') as fh:
        json.dump({'recovery': recovery}, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'criteria_screening_audit: records={len(records)} criteria={len(criteria)} '
          f'screening={len(screening)} pass={n_ok} blocking={len(issues)} recovery={len(recovery)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())