#!/usr/bin/env python3
"""quality_report_reconcile_audit.py — 质量报告与清洗表逐项对账审计（Q1-Q8）。

本题专属（题面五类处理之「数据质量报告」；第3期教训：报告最后一页的数字和
清洗后的表对不上）：报告里每一个数字都由脚本从清洗表/故障日志/变换日志重抽复算，
自报≠重算即阻断；字段级问题清单全覆盖；快照 digest 锁定输入版本；
无 quality-gold.md（修订2 明确不存在该运行时文件），对账基准=源表+日志，不是金标准。
纯 Python3 标准库，确定性输出。

用法:
  python3 quality_report_reconcile_audit.py --case case.json --faults fault_log.json \
      --transforms transform_log.json --report quality_report.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import hashlib
import json
import os
import sys

NUM_RE_CHARS = set('+-0123456789.eE')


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


def to_num(x):
    if isinstance(x, (int, float)):
        return float(x) if x == x else None
    if x is None:
        return None
    s = str(x).strip().replace(',', '')
    if s and set(s) <= NUM_RE_CHARS:
        try:
            v = float(s)
            return v if v == v and abs(v) != float('inf') else None
        except ValueError:
            return None
    return None


def is_missing(v, sentinels):
    if v is None:
        return True
    s = str(v).strip().lower()
    return s in sentinels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--faults', required=True)
    ap.add_argument('--transforms', required=True)
    ap.add_argument('--report', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        fl = strict_load(args.faults)
        tl = strict_load(args.transforms)
        rp = strict_load(args.report)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    rows = case.get('table_rows') or []
    dictionary = case.get('dictionary') or {}
    faults = fl.get('faults') or []
    transforms = tl.get('transforms') or []
    cleaned = tl.get('cleaned_rows') or []
    if not cleaned and not rows:
        print('EMPTY_INPUT: 源表与清洗表均空，无对账对象')
        return 1

    issues = []
    recovery = []
    fields = sorted(dictionary)
    cleaned_by_row = {r.get('row_id'): r for r in cleaned}

    # Q1 输入版本锁定：源表 digest 复算
    digest_calc = hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
    digest_rep = str(rp.get('source_digest', ''))
    if not digest_rep:
        issues.append('source_digest_missing（报告未锁定输入版本）')
    elif digest_rep != digest_calc:
        issues.append('source_digest_mismatch（报告锁定的源表版本≠实际输入）')

    # Q2 行数对账：rows_before/after/quarantined
    quarantined = sorted({t.get('row') for t in transforms if t.get('action') == 'quarantine'})
    recount_rows = {
        'rows_before': len(rows),
        'rows_after': len(cleaned),
        'rows_quarantined': len(quarantined),
    }
    if recount_rows['rows_before'] != recount_rows['rows_after'] + recount_rows['rows_quarantined']:
        issues.append(f"row_conservation_broken:before={recount_rows['rows_before']},"
                      f"after={recount_rows['rows_after']},quarantined={recount_rows['rows_quarantined']}")
    for k in sorted(recount_rows):
        rep = rp.get(k)
        if rep is None:
            issues.append(f'report_field_missing:{k}')
        elif rep != recount_rows[k]:
            issues.append(f'row_count_mismatch:{k}:reported={rep},recount={recount_rows[k]}')

    # Q3 故障计数对账（总数+分类）
    by_kind = {}
    for ft in faults:
        by_kind[ft.get('kind')] = by_kind.get(ft.get('kind'), 0) + 1
    rep_faults = rp.get('faults_total')
    if rep_faults is None:
        issues.append('report_field_missing:faults_total')
    elif rep_faults != len(faults):
        issues.append(f'faults_total_mismatch:reported={rep_faults},recount={len(faults)}')
    rep_kind = rp.get('faults_by_kind') or {}
    for k in sorted(set(rep_kind) | set(by_kind)):
        if rep_kind.get(k, 0) != by_kind.get(k, 0):
            issues.append(f'faults_kind_mismatch:{k}:reported={rep_kind.get(k, 0)},'
                          f'recount={by_kind.get(k, 0)}')

    # Q4 字段级问题清单全覆盖：每个字典字段一行，缺失计数脚本重抽
    field_issues = rp.get('field_issues') or []
    fi_by_field = {}
    for fi in field_issues:
        f = fi.get('field')
        if f in fi_by_field:
            issues.append(f'field_issue_duplicate:{f}')
        fi_by_field[f] = fi
    for f in fields:
        if f not in fi_by_field:
            issues.append(f'field_issue_missing:{f}（字段级清单须覆盖全部字典字段）')
    sentinels_global = {'', 'na', 'n/a', 'null', 'none'}
    recount_missing = {}
    for f in fields:
        sent = sentinels_global | {str(s).strip().lower()
                                   for s in (dictionary[f].get('missing_sentinels') or [])}
        # 清洗表口径：缺失=仍为哨兵/空（keep_flag 保留原样），已修复的编码/格式不算缺失
        n = sum(1 for r in cleaned if is_missing(r.get(f), sent))
        recount_missing[f] = n
    for f in sorted(fi_by_field):
        if f not in dictionary:
            issues.append(f'field_issue_unknown:{f}（清单字段不在字典）')
            continue
        fi = fi_by_field[f]
        rep_m = fi.get('missing_count')
        if rep_m is None:
            issues.append(f'field_missing_count_absent:{f}')
        elif rep_m != recount_missing[f]:
            issues.append(f'field_missing_mismatch:{f}:reported={rep_m},'
                          f'recount={recount_missing[f]}')
        # 字段级动作计数与变换日志对账
        n_tr = sum(1 for t in transforms if t.get('field') == f)
        rep_tr = fi.get('transforms_count')
        if rep_tr is not None and rep_tr != n_tr:
            issues.append(f'field_transforms_mismatch:{f}:reported={rep_tr},recount={n_tr}')

    # Q5 QC 越界计数对账
    rep_qc = rp.get('qc_outliers_flagged')
    n_qc = sum(1 for t in transforms if t.get('action') == 'qc_flag')
    if rep_qc is None:
        issues.append('report_field_missing:qc_outliers_flagged')
    elif rep_qc != n_qc:
        issues.append(f'qc_count_mismatch:reported={rep_qc},recount={n_qc}')

    # Q6 单位换算计数对账
    rep_uc = rp.get('unit_conversions')
    n_uc = sum(1 for t in transforms if t.get('action') == 'unit_convert')
    if rep_uc is not None and rep_uc != n_uc:
        issues.append(f'unit_conversion_count_mismatch:reported={rep_uc},recount={n_uc}')

    # Q7 禁止填补口径自检：报告若声称 imputed>0 与修订2 冲突
    rep_imp = rp.get('imputed_values')
    if rep_imp is not None and rep_imp != 0:
        issues.append(f'report_claims_imputation:{rep_imp}（修订2：不得填补，报告口径违规）')
    n_imp = sum(1 for t in transforms
                if t.get('action') in ('impute', 'fill_mean', 'fill_median', 'interpolate', 'fill_zero'))
    if n_imp:
        issues.append(f'imputation_in_transforms:{n_imp}')

    # Q8 不确定性/人工确认登记非空占位检查
    unc = rp.get('uncertainty_notes')
    if unc is None:
        issues.append('report_field_missing:uncertainty_notes')
    escalations = [t for t in transforms if t.get('action') == 'escalate']
    if escalations and not unc:
        issues.append('escalations_without_uncertainty（有人工升级但报告无不确定性登记）')

    # 产物：逐项对账表
    rec_rows = []
    for k in sorted(recount_rows):
        rec_rows.append([k, rp.get(k), recount_rows[k],
                         'match' if rp.get(k) == recount_rows[k] else 'MISMATCH'])
    rec_rows.append(['faults_total', rep_faults, len(faults),
                     'match' if rep_faults == len(faults) else 'MISMATCH'])
    for f in fields:
        fi = fi_by_field.get(f) or {}
        rec_rows.append([f'missing:{f}', fi.get('missing_count'), recount_missing[f],
                         'match' if fi.get('missing_count') == recount_missing[f] else 'MISMATCH'])
    rec_rows.append(['qc_outliers_flagged', rep_qc, n_qc,
                     'match' if rep_qc == n_qc else 'MISMATCH'])
    write_csv(os.path.join(args.out, 'report_reconciliation.csv'),
              ['metric', 'reported', 'recount', 'verdict'], rec_rows)
    n_match = sum(1 for r in rec_rows if r[3] == 'match')
    summary = {
        'metrics_checked': len(rec_rows), 'metrics_matched': n_match,
        'source_digest_recount': digest_calc,
        'missing_recount_by_field': recount_missing,
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'report_reconcile_summary.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"metrics={len(rec_rows)} matched={n_match} fields={len(fields)} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
