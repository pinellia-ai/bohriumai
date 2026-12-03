#!/usr/bin/env python3
"""patent_number_family_audit.py — 专利号规范化与同族归并口径审计（N1-N8）。

本题专属（组织方修订：finite 6 专利记录语料 + 3 份 USPTO 原文传真 + 真实科学对比论文；
号码/主题双查询；source-located claim 版本；observed links 不是穷尽同族/等同权利要求范围；
WO 合并 OCR 边界保留）：
- 号码类型受控（publication/application/grant/priority），公开号与授权号不得混用；
- 号码格式规范化留映射（国别码+编号+kind code），规范化可逆核对；
- 同族归并须优先权/族标识依据，关键词命中≠同族；简单族/扩展族口径显式；
- observed links 非穷尽：族结论须标 family_scope=observed_links_only；
- WO 合并 OCR 边界：ocr_boundary 标记保留，不得当清洁文本引用。
纯 Python3 标准库，确定性输出（集合遍历一律 sorted）。

用法:
  python3 patent_number_family_audit.py --case case.json --normalized patent_normalized.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

NUM_TYPES = ('publication', 'application', 'grant', 'priority')
FAMILY_SCOPES = ('simple', 'extended')
# 专利号规范化形态：国别码(2字母) + 数字串 + 可选 kind code（A1/B2 等）
NORM_RE = re.compile(r'^([A-Z]{2})(\d{4,15})([A-Z]\d?)?$')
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


def norm_number(raw):
    """规范化：去空格/点/斜杠/连字符/千分位逗号，大写。返回 (normalized, country, serial, kind)。"""
    s = re.sub(r'[\s./\-,]', '', str(raw)).upper()
    m = NORM_RE.match(s)
    if not m:
        return s, None, None, None
    return s, m.group(1), m.group(2), m.group(3) or ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--normalized', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        pn = strict_load(args.normalized)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    records = case.get('patent_records') or []
    numbers = pn.get('numbers') or []
    families = pn.get('families') or []
    if not records and not numbers:
        print('EMPTY_INPUT: patent_records 与 numbers 均空，无审计对象')
        return 1

    issues = []
    recovery = []
    rec_by_id = {r.get('record_id'): r for r in records}
    rec_ids = set(rec_by_id)

    # N1 号码登记结构：每条须 record_id 回链 + 类型受控 + 原值保留
    seen_nums = {}
    for n in numbers:
        nid = str(n.get('number_id', ''))
        rid = n.get('record_id')
        ntype = n.get('number_type')
        raw = n.get('raw')
        if not nid:
            issues.append(f'number_id_missing:{rid}')
        if rid not in rec_ids:
            issues.append(f'number_record_unknown:{nid}:{rid}')
            continue
        if ntype not in NUM_TYPES:
            issues.append(f'number_type_unknown:{nid}:{ntype}')
        if raw is None or not str(raw).strip():
            issues.append(f'number_raw_missing:{nid}（原始号码未保留）')
        norm, cc, serial, kind = norm_number(raw)
        rep_norm = str(n.get('normalized', ''))
        if rep_norm != norm:
            issues.append(f'normalization_mismatch:{nid}:reported={rep_norm},recompute={norm}')
        if cc is None:
            recovery.append(f'{nid}: 号码 {raw!r} 无法解析国别码/编号，须人工确认格式')
        # N2 类型与源记录字段一致性：公开号≠授权号（混用检出）
        src = rec_by_id[rid]
        src_field = {'publication': 'publication_number', 'application': 'application_number',
                     'grant': 'grant_number', 'priority': 'priority_number'}.get(ntype)
        if src_field and str(src.get(src_field, '')).strip():
            src_norm, _, _, _ = norm_number(src.get(src_field))
            if norm != src_norm:
                issues.append(f'number_type_field_mismatch:{nid}:{ntype}'
                              f'（登记号≠源记录{src_field}，公开/授权/申请号混用嫌疑）')
        # N3 日期口径：申请日≠优先权日，各自字段登记
        for dk in ('filing_date', 'priority_date'):
            dv = n.get(dk)
            if dv is not None and not DATE_RE.match(str(dv)):
                issues.append(f'date_format_invalid:{nid}:{dk}={dv}')
        if n.get('filing_date') and n.get('priority_date') \
                and n.get('filing_date') == n.get('priority_date') \
                and not n.get('same_date_confirmed'):
            recovery.append(f'{nid}: 申请日=优先权日，须确认是否同日申请（不静默混同）')
        key = (rid, ntype, norm)
        if key in seen_nums:
            issues.append(f'number_duplicate_entry:{nid}')
        seen_nums[key] = nid

    # N4 全记录覆盖：每条专利记录至少一个号码登记
    covered = {n.get('record_id') for n in numbers}
    for rid in sorted(rec_ids - covered):
        issues.append(f'record_without_number:{rid}（专利记录无号码登记）')

    # N5 同族归并依据：优先权号交集或族标识，关键词命中≠同族
    fam_members_all = set()
    for f in families:
        fid = str(f.get('family_id', ''))
        members = f.get('members') or []
        basis = f.get('basis')
        scope = f.get('family_scope')
        if not fid:
            issues.append('family_id_missing')
        if len(members) < 2:
            issues.append(f'family_singleton:{fid}（同族至少 2 成员，单件不成族）')
        for m in members:
            if m not in rec_ids:
                issues.append(f'family_member_unknown:{fid}:{m}')
            if m in fam_members_all:
                issues.append(f'family_member_duplicate:{fid}:{m}（一记录不得跨族重复归并）')
            fam_members_all.add(m)
        if basis not in ('priority_link', 'family_id_field'):
            issues.append(f'family_basis_invalid:{fid}:{basis}'
                          '（归并依据须优先权链或族标识字段，关键词命中不构成同族）')
        if basis == 'priority_link':
            # 脚本复核：成员优先权号须有交集
            prio_sets = []
            for m in sorted(members):
                if m not in rec_by_id:
                    continue
                ps = {norm_number(p)[0] for p in (rec_by_id[m].get('priority_numbers') or [])}
                prio_sets.append(ps)
            if len(prio_sets) >= 2:
                inter = set.intersection(*prio_sets) if prio_sets else set()
                if not inter:
                    issues.append(f'family_priority_no_intersection:{fid}'
                                  '（声称优先权链但成员优先权号无交集）')
        if scope not in FAMILY_SCOPES:
            issues.append(f'family_scope_missing:{fid}:{scope}（简单族/扩展族口径须显式）')
        # N6 observed links 非穷尽（修订口径）
        if f.get('family_completeness') != 'observed_links_only':
            issues.append(f'family_claims_exhaustive:{fid}'
                          '（修订：observed links 不是穷尽同族，须标 observed_links_only）')

    # N7 WO 合并 OCR 边界保留
    for r in records:
        rid = r.get('record_id')
        if r.get('ocr_merged') or str(rid).upper().startswith('WO'):
            ob = pn.get('ocr_boundaries') or []
            mine = [o for o in ob if o.get('record_id') == rid]
            if r.get('ocr_merged') and not mine:
                issues.append(f'ocr_boundary_missing:{rid}（WO 合并 OCR 边界须登记保留）')
            for o in mine:
                if not str(o.get('boundary_note', '')).strip():
                    issues.append(f'ocr_boundary_note_missing:{rid}')
                if o.get('treated_as_clean_text'):
                    issues.append(f'ocr_boundary_ignored:{rid}（OCR 边界文本不得当清洁文本引用）')

    # N8 号码映射表产物（可逆核对：raw→normalized 一一对应留痕）
    map_rows = []
    for n in sorted(numbers, key=lambda x: str(x.get('number_id'))):
        norm, cc, serial, kind = norm_number(n.get('raw'))
        map_rows.append([n.get('number_id'), n.get('record_id'), n.get('number_type'),
                         n.get('raw'), norm, cc or '', serial or '', kind])
    write_csv(os.path.join(args.out, 'number_normalization_map.csv'),
              ['number_id', 'record_id', 'number_type', 'raw', 'normalized',
               'country', 'serial', 'kind_code'], map_rows)
    fam_rows = []
    for f in sorted(families, key=lambda x: str(x.get('family_id'))):
        fam_rows.append([f.get('family_id'), ','.join(sorted(f.get('members') or [])),
                         f.get('basis'), f.get('family_scope'),
                         f.get('family_completeness')])
    write_csv(os.path.join(args.out, 'family_register.csv'),
              ['family_id', 'members', 'basis', 'family_scope', 'completeness'], fam_rows)
    summary = {
        'records': len(records), 'numbers_registered': len(numbers),
        'numbers_recomputed': len(map_rows), 'families': len(families),
        'family_members': len(fam_members_all),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'number_family_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"records={len(records)} numbers={len(numbers)} families={len(families)} "
          f"members={len(fam_members_all)} blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
