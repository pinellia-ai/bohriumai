#!/usr/bin/env python3
"""dedup_conflict_audit.py — 重复/版本归并与冲突夹具审计（D1-D7）。

本题专属（修订段 search09 口径）：合成重复导出与冲突意见是**输入夹具**，
须显式标注 fixture、不当预期答案；预印本与正式版归并须按标识符（DOI/标题指纹）
且保留版本链；同研究多篇报道合并；冲突元数据并列保留双方不擅自择一。
纯 Python3 标准库，确定性输出。

用法:
  python3 dedup_conflict_audit.py --case case.json --screening screening.json --out OUTDIR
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


def norm_title(s):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', str(s).lower())


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--screening', required=True)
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
    dedup = scr.get('dedup_log') or []
    conflicts = scr.get('conflicts') or []
    screening = scr.get('screening') or []
    if not records and not dedup and not conflicts:
        print('EMPTY_INPUT: 无候选/归并/冲突记录，无法审计')
        write_csv(os.path.join(args.out, 'dedup_audit.csv'),
                  ['key', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    by_rid = {str(r.get('record_id', '')): r for r in records}
    s_by_rid = {str(s.get('record_id', '')): s for s in screening}

    # 输入侧真实重复组（按 DOI 或标题指纹，确定性）
    doi_groups = {}
    title_groups = {}
    for rid in sorted(by_rid):
        r = by_rid[rid]
        doi = str(r.get('doi', '')).strip().lower()
        if doi:
            doi_groups.setdefault(doi, []).append(rid)
        nt = norm_title(r.get('title', ''))
        if nt:
            title_groups.setdefault(nt, []).append(rid)
    true_dups = {k: v for k, v in sorted(doi_groups.items()) if len(v) > 1}
    # 标题指纹重复但 DOI 不同的组：可能是同研究多篇报道，升级人工复核而非静默归并
    doi_covered = {rid for rids in true_dups.values() for rid in rids}
    true_title_dups = {k: v for k, v in sorted(title_groups.items())
                       if len(v) > 1 and not set(v) <= doi_covered}

    # D1 归并条目两端真实存在
    merged_all = set()
    kept_all = set()
    for d in dedup:
        kept = str(d.get('kept', ''))
        merged = [str(x) for x in (d.get('merged') or [])]
        key = str(d.get('key', ''))
        dissues = []
        if kept not in by_rid:
            dissues.append(f'kept_unknown:{kept}')
        for m in merged:
            if m not in by_rid:
                dissues.append(f'merged_unknown:{m}')
            if m == kept:
                dissues.append(f'merged_self:{m}')
            if m in merged_all:
                dissues.append(f'merged_twice:{m}')
            merged_all.add(m)
        kept_all.add(kept)
        # D2 归并须有真实同一性依据（同 DOI 或同标题指纹）
        if kept in by_rid and merged:
            kd = str(by_rid[kept].get('doi', '')).strip().lower()
            kt = norm_title(by_rid[kept].get('title', ''))
            for m in merged:
                if m not in by_rid:
                    continue
                md = str(by_rid[m].get('doi', '')).strip().lower()
                mt = norm_title(by_rid[m].get('title', ''))
                same_doi = bool(kd and md and kd == md)
                same_title = bool(kt and mt and kt == mt)
                if not (same_doi or same_title):
                    dissues.append(f'merge_without_identity:{kept}/{m}（DOI/标题均不同不得归并）')
                # D3 版本链保留：preprint+published 归并须标 version_chain
                kv = str(s_by_rid.get(kept, {}).get('version', ''))
                mv = str(s_by_rid.get(m, {}).get('version', ''))
                if {kv, mv} == {'preprint', 'published'}:
                    if not d.get('version_chain'):
                        dissues.append(f'version_chain_unmarked:{kept}/{m}')
        # D4 夹具标注：输入标 fixture 的重复导出，归并须带 fixture_note
        fixture_ids = {rid for rid in by_rid if by_rid[rid].get('fixture')}
        if (set(merged) | {kept}) & fixture_ids and not str(d.get('fixture_note', '')).strip():
            dissues.append('fixture_dedup_unlabelled（合成重复导出是输入夹具须标注）')
        if key not in ('doi', 'title', 'identifier', 'version_chain'):
            dissues.append(f'dedup_key_unknown:{key}')
        ok = not dissues
        rows.append([f'{kept}+{",".join(sorted(merged))}', 'dedup',
                     'PASS' if ok else 'FAIL', ';'.join(dissues)])
        issues.extend(dissues)

    # D5 真实重复组漏归并（同 DOI 多条却无 dedup 覆盖）
    covered = kept_all | merged_all
    for doi, rids in sorted(true_dups.items()):
        if not set(rids) <= covered:
            un = sorted(set(rids) - covered)
            issues.append(f'duplicate_group_unmerged:doi={doi}:{",".join(un)}')
            rows.append([doi, 'dup_group', 'FAIL', f'unmerged:{",".join(un)}'])
    # D6 被归并记录不得再独立出现在排序（见 ranking 审计），此处查 screening 重复行
    for m in sorted(merged_all):
        s = s_by_rid.get(m)
        if s and not s.get('merged_into'):
            recovery.append(f'{m}: 已归并但 screening 未标 merged_into，排序侧须剔除')
    # D6b 同标题不同 DOI（同研究多篇报道嫌疑）：不得静默，须归并或升级人工复核
    for nt, rids in sorted(true_title_dups.items()):
        if not set(rids) <= covered:
            un = sorted(set(rids) - covered)
            escalated = any(str(c.get('record_id', '')) in rids and
                            'escalate' in str(c.get('note', '')).lower() for c in conflicts)
            if not escalated:
                issues.append(f'same_study_multi_report_unhandled:{",".join(un)}'
                              '（同标题不同DOI须归并或升级人工复核）')
                rows.append([nt[:40], 'multi_report', 'FAIL', 'unhandled'])

    # D7 冲突处理：并列双方、不擅自择一、夹具标注
    input_conflicts = case.get('conflict_fixtures') or []
    declared_rids = set()
    for c in conflicts:
        rid = str(c.get('record_id', ''))
        cissues = []
        if rid not in by_rid:
            cissues.append(f'conflict_record_unknown:{rid}')
        fields = c.get('fields') or []
        values = c.get('values') or []
        if not fields or len(values) < 2:
            cissues.append('conflict_values_insufficient（须并列≥2个互斥值）')
        if c.get('picked') is not None:
            cissues.append('conflict_picked_one_side（夹具冲突不得擅自择一）')
        if not str(c.get('note', '')).strip():
            cissues.append('conflict_note_empty')
        if by_rid.get(rid, {}).get('fixture') and 'fixture' not in str(c.get('note', '')).lower():
            cissues.append('conflict_fixture_unlabelled（合成冲突意见是输入夹具）')
        declared_rids.add(rid)
        ok = not cissues
        rows.append([rid, 'conflict', 'PASS' if ok else 'FAIL', ';'.join(cissues)])
        issues.extend(cissues)
    for cf in input_conflicts:
        rid = str(cf.get('record_id', ''))
        if rid and rid not in declared_rids:
            issues.append(f'input_conflict_undeclared:{rid}（输入夹具冲突须登记）')
            rows.append([rid, 'conflict', 'FAIL', 'input_conflict_undeclared'])

    write_csv(os.path.join(args.out, 'dedup_audit.csv'),
              ['key', 'check', 'verdict', 'issues'], rows)
    summary = {
        'records': len(records), 'dedup_entries': len(dedup), 'merged': len(merged_all),
        'conflicts': len(conflicts), 'true_doi_dup_groups': len(true_dups),
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'dedup_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'dedup_conflict_audit: records={len(records)} dedup={len(dedup)} '
          f'merged={len(merged_all)} conflicts={len(conflicts)} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())