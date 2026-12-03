#!/usr/bin/env python3
"""claim_scope_status_audit.py — 权利要求版本定位与法律状态口径审计（C1-C8）。

本题专属（组织方修订：source-located claim versions；current official legal status
unknown；observed links not exhaustive families/equal claim scope；3 份 USPTO 原文传真）：
- 每条权利要求解读须定位到具体 claim 版本（来源文件+条号），引文逐字命中该版本原文；
- 保护范围解读不得越界：特征分解须来自权利要求原文，不得把说明书实施例当权利要求特征；
- 法律状态：只用快照内字段，标 snapshot_only+快照日期；current_official_status 必须
  声明 unknown（修订明确当前官方法律状态未知），不得把转载页面当登记依据；
- 同族成员权利要求范围不得声称等同（observed links ≠ equal claim scope）。
纯 Python3 标准库，确定性输出。

用法:
  python3 claim_scope_status_audit.py --case case.json --claims claim_analysis.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

STATUS_VALUES = ('granted', 'expired', 'withdrawn', 'rejected', 'pending', 'unknown')
LEGAL_BASIS = ('snapshot_field', 'uspto_facsimile', 'official_register_excerpt')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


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
    ap.add_argument('--case', required=True)
    ap.add_argument('--claims', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        ca = strict_load(args.claims)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    records = case.get('patent_records') or []
    claim_versions = case.get('claim_versions') or []
    analyses = ca.get('claim_analyses') or []
    statuses = ca.get('legal_status') or []
    if not analyses and not statuses:
        print('EMPTY_INPUT: claim_analyses 与 legal_status 均空，无审计对象')
        return 1

    issues = []
    recovery = []
    rec_by_id = {r.get('record_id'): r for r in records}
    # claim 版本索引：(record_id, version_id) → 原文
    ver_by_key = {}
    for v in claim_versions:
        ver_by_key[(v.get('record_id'), v.get('version_id'))] = v

    # C1 解读回链：每条分析须定位 record_id + version_id + claim 条号
    seen = set()
    for a in analyses:
        aid = str(a.get('analysis_id', ''))
        rid = a.get('record_id')
        vid = a.get('version_id')
        cno = a.get('claim_no')
        if not aid:
            issues.append(f'analysis_id_missing:{rid}')
        if rid not in rec_by_id:
            issues.append(f'analysis_record_unknown:{aid}:{rid}')
            continue
        key = (rid, vid)
        ver = ver_by_key.get(key)
        if ver is None:
            issues.append(f'claim_version_unknown:{aid}:{rid}/{vid}'
                          '（解读未定位到具体 claim 版本——修订要求 source-located）')
            continue
        if (rid, vid, cno) in seen:
            issues.append(f'analysis_duplicate:{aid}')
        seen.add((rid, vid, cno))
        # C2 条号真实存在 + 独立/从属类型一致
        claims = ver.get('claims') or []
        cl = next((c for c in claims if c.get('claim_no') == cno), None)
        if cl is None:
            issues.append(f'claim_no_unknown:{aid}:{rid}/{vid}/claim{cno}')
            continue
        if a.get('claim_type') and a.get('claim_type') != cl.get('claim_type'):
            issues.append(f'claim_type_mismatch:{aid}:reported={a.get("claim_type")},'
                          f'source={cl.get("claim_type")}')
        # C3 引文逐字命中该版本原文（不是别的版本/不是说明书）
        quote = a.get('quote')
        text = norm_ws(cl.get('text', ''))
        if not str(quote or '').strip():
            issues.append(f'claim_quote_missing:{aid}（解读须引权利要求原文）')
        elif norm_ws(quote) not in text:
            issues.append(f'claim_quote_not_verbatim:{aid}'
                          '（引文不在该版本该条号原文内——版本错挂或杜撰）')
        # C4 特征分解不得越界：每个特征须能在该条原文找到词面锚
        feats = a.get('features') or []
        if not feats:
            issues.append(f'features_empty:{aid}')
        for ft in feats:
            fw = set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', str(ft).lower()))
            tw = set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', text.lower()))
            if fw and len(fw - tw) / len(fw) > 0.34:
                issues.append(f'feature_not_in_claim:{aid}:{ft}'
                              '（特征词面大部分不在该条权利要求原文——说明书实施例越界嫌疑）')
        # C5 来源定位：version 须有 source_file（USPTO 传真/官方摘录）
        if not str(ver.get('source_file', '')).strip():
            issues.append(f'claim_version_source_missing:{rid}/{vid}')
        if ver.get('ocr_boundary') and not a.get('ocr_caveat'):
            recovery.append(f'{aid}: 该版本含 OCR 边界，解读须带 ocr_caveat（人工核对提示）')

    # C6 法律状态口径：snapshot_only + 快照日期 + 来源受控
    for s in statuses:
        rid = s.get('record_id')
        if rid not in rec_by_id:
            issues.append(f'status_record_unknown:{rid}')
            continue
        st = s.get('status')
        if st not in STATUS_VALUES:
            issues.append(f'status_value_unknown:{rid}:{st}')
        if not s.get('snapshot_only'):
            issues.append(f'status_not_snapshot_only:{rid}'
                          '（法律状态须标快照口径，不得声称实时有效性）')
        sd = s.get('snapshot_date')
        if not sd or not DATE_RE.match(str(sd)):
            issues.append(f'status_snapshot_date_invalid:{rid}:{sd}')
        basis = s.get('basis')
        if basis not in LEGAL_BASIS:
            issues.append(f'status_basis_invalid:{rid}:{basis}'
                          '（转载页面/二手聚合站不得当登记依据）')
        if not str(s.get('source_locator', '')).strip():
            issues.append(f'status_source_locator_missing:{rid}')
        # 快照无状态字段 → 必须 unknown+no_data，不得编造
        src = rec_by_id[rid]
        if not str(src.get('legal_status_field', '')).strip() and st != 'unknown':
            issues.append(f'status_fabricated:{rid}:{st}（源记录无法律状态字段却给出确定状态）')

    # C7 当前官方法律状态必须声明 unknown（修订：current official legal status unknown）
    decl = ca.get('current_official_status')
    if decl != 'unknown':
        issues.append('current_official_status_not_unknown'
                      '（修订明确当前官方法律状态未知，须整体声明 unknown 并建议人工回官方库核验）')
    if not str(ca.get('status_lag_note', '')).strip():
        issues.append('status_lag_note_missing（须说明快照滞后风险与查询日期口径）')

    # C8 同族权利要求范围不得声称等同（observed links ≠ equal claim scope）
    for eq in (ca.get('family_claim_equivalence') or []):
        if eq.get('claims_equal_scope'):
            issues.append(f'family_claim_scope_equated:{eq.get("family_id")}'
                          '（修订：observed links 不构成等同权利要求范围，不得声称同族范围等同）')
        if not str(eq.get('scope_difference_note', '')).strip():
            issues.append(f'family_scope_note_missing:{eq.get("family_id")}'
                          '（同族成员权利要求差异须逐件说明或标未核验）')

    # 产物：引文核验列逐条真实判定（版本+条号定位后逐字比对）
    an_rows = []
    for a in sorted(analyses, key=lambda x: str(x.get('analysis_id'))):
        ver = ver_by_key.get((a.get('record_id'), a.get('version_id'))) or {}
        cl = next((c for c in (ver.get('claims') or [])
                   if c.get('claim_no') == a.get('claim_no')), None)
        ok = cl is not None and norm_ws(a.get('quote', '')) in norm_ws(cl.get('text', ''))
        an_rows.append([a.get('analysis_id'), a.get('record_id'), a.get('version_id'),
                        a.get('claim_no'), a.get('claim_type', ''),
                        len(a.get('features') or []),
                        'verbatim' if ok else 'NOT_VERBATIM',
                        str(a.get('quote', ''))[:80]])
    write_csv(os.path.join(args.out, 'claim_analysis_ledger.csv'),
              ['analysis_id', 'record_id', 'version_id', 'claim_no', 'claim_type',
               'features', 'quote_check', 'quote_head'], an_rows)
    st_rows = []
    for s in sorted(statuses, key=lambda x: str(x.get('record_id'))):
        st_rows.append([s.get('record_id'), s.get('status'), s.get('snapshot_date'),
                        s.get('basis'), 'snapshot_only' if s.get('snapshot_only') else 'LIVE_CLAIM',
                        s.get('source_locator', '')])
    write_csv(os.path.join(args.out, 'legal_status_register.csv'),
              ['record_id', 'status', 'snapshot_date', 'basis', 'scope', 'source_locator'], st_rows)
    summary = {
        'claim_versions_in_source': len(claim_versions), 'analyses': len(analyses),
        'statuses': len(statuses),
        'current_official_status': decl,
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'claim_status_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"versions={len(claim_versions)} analyses={len(analyses)} statuses={len(statuses)} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
