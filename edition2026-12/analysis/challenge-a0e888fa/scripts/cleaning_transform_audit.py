#!/usr/bin/env python3
"""cleaning_transform_audit.py — 清洗动作合规与转换无损审计（C1-C9）。

本题专属（组织方修订2：聚合表转录，非原始实验）：
- 禁止填补：缺失/无效源值只允许标记/隔离/升级，任何 impute/均值填充一律阻断；
- 禁止推断总体统计：聚合表不得输出总体均值/率等推断口径（只允许转录口径的描述性汇总，
  且须标 aggregation_scope=transcribed）；
- 单位换算可逆：换算公式+因子留痕，round-trip 复算容差内还原原值；
- 每个变换回链故障登记与工单规则；QC 越界只标不删；原始值全程保留。
纯 Python3 标准库，确定性输出。

用法:
  python3 cleaning_transform_audit.py --case case.json --faults fault_log.json \
      --transforms transform_log.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

TOL = 1e-9
ACTIONS = ('keep_flag', 'decode_fix', 'normalize_format', 'quarantine', 'escalate',
           'unit_convert', 'qc_flag')
NUM_RE = re.compile(r'^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$')
# 修订2：不得由聚合表推断总体统计
POP_STAT_WORDS = re.compile(
    r'(population[_ ]?(mean|rate|prevalence|estimate)|总体(均值|率|患病率|估计)|'
    r'pooled[_ ]?(mean|estimate)|infer(red)?[_ ]?population)', re.I)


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
    if x is None:
        return None
    s = str(x).strip().replace(',', '')
    if NUM_RE.match(s):
        try:
            v = float(s)
            return v if v == v and abs(v) != float('inf') else None
        except ValueError:
            return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--faults', required=True)
    ap.add_argument('--transforms', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        fl = strict_load(args.faults)
        tl = strict_load(args.transforms)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    rows = case.get('table_rows') or []
    dictionary = case.get('dictionary') or {}
    qc_rules = case.get('qc_rules') or {}
    faults = fl.get('faults') or []
    transforms = tl.get('transforms') or []
    cleaned = tl.get('cleaned_rows') or []
    if not rows and not transforms:
        print('EMPTY_INPUT: 源表与变换日志均空，无审计对象')
        return 1

    issues = []
    recovery = []
    fault_by_cell = {}
    for ft in faults:
        fault_by_cell[(ft.get('row'), ft.get('field'))] = ft
    src_by_row = {r.get('row_id'): r for r in rows}
    cleaned_by_row = {r.get('row_id'): r for r in cleaned}
    fields = sorted(dictionary)

    # C1 行数守恒：聚合表转录不得静默丢行/加行（quarantine 须显式登记）
    quarantined = {t.get('row') for t in transforms if t.get('action') == 'quarantine'}
    expected_rows = set(src_by_row)
    got_rows = set(cleaned_by_row)
    missing_rows = sorted(expected_rows - got_rows - quarantined)
    extra_rows = sorted(got_rows - expected_rows)
    for rid in missing_rows:
        issues.append(f'row_lost_without_quarantine:{rid}（源行丢失且无隔离登记）')
    for rid in extra_rows:
        issues.append(f'row_fabricated:{rid}（清洗表出现源表没有的行）')

    # C2 逐变换审计
    seen_cells = set()
    for t in transforms:
        tid = str(t.get('transform_id', ''))
        rid, f = t.get('row'), t.get('field')
        action = t.get('action')
        key = (rid, f)
        if not tid:
            issues.append(f'transform_id_missing:{rid}/{f}')
        if key in seen_cells:
            issues.append(f'transform_duplicate_cell:{rid}/{f}')
        seen_cells.add(key)
        if rid not in src_by_row:
            issues.append(f'transform_row_unknown:{tid}:{rid}')
            continue
        if f not in dictionary:
            issues.append(f'transform_field_unknown:{tid}:{f}')
            continue
        # C3 禁止填补（修订2 硬边界）
        if action in ('impute', 'fill_mean', 'fill_median', 'interpolate', 'fill_zero'):
            issues.append(f'imputation_forbidden:{tid}:{action}'
                          '（修订2：缺失/无效源值不得填补，只允许标记/隔离/升级）')
            continue
        if action not in ACTIONS:
            issues.append(f'transform_action_unknown:{tid}:{action}')
        # C4 回链：改值动作必须对应故障登记（qc_flag 除外，其依据是 QC 规则）
        ft = fault_by_cell.get(key)
        if action in ('decode_fix', 'normalize_format', 'unit_convert', 'keep_flag',
                      'quarantine', 'escalate'):
            if ft is None and action != 'keep_flag':
                issues.append(f'transform_without_fault:{tid}:{rid}/{f}'
                              '（改值/隔离无对应故障登记）')
            if ft is not None and str(t.get('fault_id', '')) != str(ft.get('fault_id', '')):
                issues.append(f'transform_fault_link_mismatch:{tid}')
        if not str(t.get('rule_basis', '')).strip():
            issues.append(f'transform_rule_basis_missing:{tid}（未回链工单/字典规则）')
        # C5 原始值保留
        src_raw = src_by_row[rid].get(f)
        if 'original_raw' not in t:
            issues.append(f'transform_original_raw_missing:{tid}')
        elif str(t.get('original_raw')) != str(src_raw):
            issues.append(f'transform_original_raw_mismatch:{tid}'
                          f'（登记原值≠源单元格真值）')
        # C6 单位换算可逆复算
        if action == 'unit_convert':
            factor = to_num(t.get('factor'))
            before = to_num(t.get('original_raw'))
            after = to_num(t.get('value_after'))
            if factor is None or factor <= 0:
                issues.append(f'unit_factor_invalid:{tid}:{t.get("factor")}')
            elif before is None or after is None:
                issues.append(f'unit_convert_non_numeric:{tid}')
            else:
                calc = before * factor
                rel = abs(calc - after) / max(abs(calc), 1e-12)
                if rel > 1e-6:
                    issues.append(f'unit_convert_not_recomputable:{tid}'
                                  f':before={before}*factor={factor}≠after={after}')
                back = after / factor
                relb = abs(back - before) / max(abs(before), 1e-12)
                if relb > 1e-6:
                    issues.append(f'unit_convert_not_reversible:{tid}')
                if not str(t.get('from_unit', '')).strip() or not str(t.get('to_unit', '')).strip():
                    issues.append(f'unit_convert_units_missing:{tid}')
                elif str(t.get('to_unit')) != str(dictionary[f].get('unit', '')):
                    issues.append(f'unit_convert_target_mismatch:{tid}'
                                  f'（目标单位≠字典单位{dictionary[f].get("unit")}）')
        # C7 keep_flag：值不得被改动（标记不是改值）
        if action == 'keep_flag':
            if 'value_after' in t and str(t.get('value_after')) != str(src_raw):
                issues.append(f'keep_flag_value_changed:{tid}（标记动作不得改源值）')
            if not str(t.get('flag', '')).strip():
                issues.append(f'keep_flag_label_missing:{tid}')
        # C7b 改值动作须真正落到清洗表（变换日志≠清洗表=报告与表对不上）
        if action in ('decode_fix', 'normalize_format', 'unit_convert'):
            cr = cleaned_by_row.get(rid)
            if cr is not None and 'value_after' in t:
                if str(cr.get(f)) != str(t.get('value_after')):
                    issues.append(f'cleaned_value_not_applied:{tid}:{rid}/{f}'
                                  f'（清洗表值≠变换登记值）')

    # C8 QC 越界核验：以清洗表口径重抽（单位换算后的值才是下游口径），
    # 越界必须 qc_flag/escalate 标记 + 标记列，不得删除、不得静默改值（盖帽）。
    # 哨兵（-999 等缺失标记）不是测量值，不参与 QC 界限判定。
    qc_detected = []
    tr_cells = {(t.get('row'), t.get('field')): t for t in transforms}

    def sentinel_set(f):
        return {'', 'na', 'n/a', 'null', 'none'} | {
            str(x).strip().lower()
            for x in (dictionary[f].get('missing_sentinels') or [])}

    for rid in sorted(cleaned_by_row):
        cr = cleaned_by_row[rid]
        for f in fields:
            rules = qc_rules.get(f) or dictionary[f].get('qc') or {}
            lo, hi = to_num(rules.get('min')), to_num(rules.get('max'))
            raw = cr.get(f)
            if raw is not None and str(raw).strip().lower() in sentinel_set(f):
                continue
            v = to_num(raw)
            if v is None or (lo is None and hi is None):
                continue
            if (lo is not None and v < lo) or (hi is not None and v > hi):
                qc_detected.append((rid, f, v))
                t = tr_cells.get((rid, f))
                flagged = t is not None and t.get('action') in ('qc_flag', 'keep_flag', 'escalate')
                if not flagged:
                    issues.append(f'qc_outlier_unflagged:{rid}/{f}:v={v}'
                                  f'（超出物理界限[{lo},{hi}]未标记）')
                if not str(cr.get(f'{f}__flag', '')).strip():
                    issues.append(f'cleaned_outlier_flag_column_missing:{rid}/{f}')
    # 源表越界值不得被静默改值/盖帽：源值越界而清洗值不同且无变换登记 → 阻断
    for rid in sorted(src_by_row):
        sr = src_by_row[rid]
        for f in fields:
            rules = qc_rules.get(f) or dictionary[f].get('qc') or {}
            lo, hi = to_num(rules.get('min')), to_num(rules.get('max'))
            sraw = sr.get(f)
            if sraw is not None and str(sraw).strip().lower() in sentinel_set(f):
                continue
            sv = to_num(sraw)
            if sv is None or (lo is None and hi is None):
                continue
            if (lo is not None and sv < lo) or (hi is not None and sv > hi):
                cr = cleaned_by_row.get(rid)
                if cr is None:
                    if rid not in quarantined:
                        issues.append(f'qc_outlier_deleted:{rid}/{f}（越界值只标不删）')
                    continue
                cv = to_num(cr.get(f))
                if cv is not None and cv != sv and (rid, f) not in tr_cells:
                    issues.append(f'qc_outlier_silently_changed:{rid}/{f}'
                                  f':{sv}→{cv}（无变换登记的静默改值/盖帽）')

    # C9 禁止推断总体统计（修订2）
    scope = tl.get('aggregation_scope')
    stats = tl.get('descriptive_stats') or []
    if stats and scope != 'transcribed':
        issues.append('aggregation_scope_not_transcribed（聚合表描述性汇总须标转录口径）')
    for s in stats:
        label = str(s.get('label', '')) + ' ' + str(s.get('note', ''))
        if POP_STAT_WORDS.search(label):
            issues.append(f'population_stat_inferred:{s.get("label")}'
                          '（修订2：不得由聚合表推断总体统计）')
        # 描述性汇总可复算：若声明 based_on 列，脚本重算均值对账
        # （口径=清洗表转录有效值：排除该字段字典登记的缺失哨兵与空串）
        col = s.get('column')
        if col and s.get('kind') == 'mean_of_transcribed_values':
            sent = {'', 'na', 'n/a', 'null', 'none'} | {
                str(x).strip().lower()
                for x in (dictionary.get(col, {}).get('missing_sentinels') or [])}
            vals = []
            for r in cleaned:
                raw = r.get(col)
                if raw is not None and str(raw).strip().lower() in sent:
                    continue
                v = to_num(raw)
                if v is not None:
                    vals.append(v)
            if vals:
                calc = sum(vals) / len(vals)
                rep = to_num(s.get('value'))
                if rep is None or abs(calc - rep) > max(abs(calc), 1e-12) * 1e-6:
                    issues.append(f'stat_not_recomputable:{s.get("label")}'
                                  f':reported={rep},calc={round(calc, 9)}')

    # 产物
    tr_rows = []
    for t in sorted(transforms, key=lambda x: (str(x.get('row')), str(x.get('field')))):
        tr_rows.append([t.get('transform_id'), t.get('row'), t.get('field'),
                        t.get('action'), t.get('original_raw'), t.get('value_after', ''),
                        t.get('rule_basis', '')])
    write_csv(os.path.join(args.out, 'transform_ledger.csv'),
              ['transform_id', 'row_id', 'field', 'action', 'original_raw',
               'value_after', 'rule_basis'], tr_rows)
    write_csv(os.path.join(args.out, 'qc_outlier_register.csv'),
              ['row_id', 'field', 'value', 'detected_by'],
              [[a, b, c, 'script_recount'] for a, b, c in qc_detected])
    summary = {
        'rows_source': len(rows), 'rows_cleaned': len(cleaned),
        'quarantined': sorted(quarantined), 'transforms': len(transforms),
        'qc_outliers_recount': len(qc_detected),
        'imputation_count': sum(1 for t in transforms
                                if t.get('action') in ('impute', 'fill_mean', 'fill_median',
                                                       'interpolate', 'fill_zero')),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'transform_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"rows={len(rows)} cleaned={len(cleaned)} transforms={len(transforms)} "
          f"qc_outliers={len(qc_detected)} blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
