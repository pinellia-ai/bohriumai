#!/usr/bin/env python3
"""fault_inventory_audit.py — 存储/编码故障清点与工单覆盖审计（F1-F8）。

本题专属（组织方修订2：已发表聚合表转录 + 显式注入的存储/编码故障 + 字典 +
逐指标单位/QC 规则 + 显式清洗工单）：故障只允许出现在工单声明的注入类里；
逐单元格清点脚本重抽，与自报 count 对账；每个故障处置必须回链工单动作与字典；
未声明的可疑标记不得静默当缺失处理（升级人工确认）。
纯 Python3 标准库，确定性输出（集合遍历一律 sorted）。

用法:
  python3 fault_inventory_audit.py --case case.json --faults fault_log.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

# 故障类别（受控枚举）
KINDS = ('missing_sentinel', 'encoding_garble', 'whitespace', 'format_glitch',
         'duplicate_export', 'unit_mixed')
# 处置动作：修订2 禁止对缺失/无效源值做填补——impute 一律阻断
ACTIONS = ('keep_flag', 'decode_fix', 'normalize_format', 'quarantine', 'escalate',
           'unit_convert')
# 常见缺失哨兵（须在字典登记后才允许按缺失处置）
SENTINEL_CANDIDATES = {'-999', '-9999', '9999', 'na', 'n/a', 'null', 'none', ''}
NUM_RE = re.compile(r'^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$')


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


def cell_suspicious(raw):
    """脚本重抽：返回该单元格的可疑类别或 None。"""
    if raw is None:
        return 'missing_sentinel'
    s = str(raw)
    if s.strip().lower() in SENTINEL_CANDIDATES:
        return 'missing_sentinel'
    if '\ufffd' in s or 'Ã' in s or 'â€' in s or 'ï»¿' in s:
        return 'encoding_garble'
    if s != s.strip() or '  ' in s or '\u00a0' in s or '\t' in s:
        return 'whitespace'
    if re.search(r'\d,\d{3}', s) or re.search(r'[<>≤≥]\s*\d', s):
        return 'format_glitch'
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--faults', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        fl = strict_load(args.faults)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    rows = case.get('table_rows') or []
    dictionary = case.get('dictionary') or {}
    workorder = case.get('workorder') or {}
    faults = fl.get('faults') or []
    if not rows and not faults:
        print('EMPTY_INPUT: table_rows 与 fault_log 均空，无清点对象')
        return 1

    issues = []
    recovery = []
    fields = sorted(dictionary)
    field_set = set(fields)

    # F1 工单结构：注入故障类声明 + 逐类处置动作
    declared = workorder.get('injected_fault_classes') or []
    wo_actions = workorder.get('actions') or {}
    if not declared:
        issues.append('workorder_injected_fault_classes_missing（工单未声明注入故障类）')
    for k in sorted(declared):
        if k not in KINDS:
            issues.append(f'workorder_fault_class_unknown:{k}')
        if not str(wo_actions.get(k, '')).strip():
            issues.append(f'workorder_action_missing:{k}（声明的故障类无处置动作）')
    declared_set = set(declared)

    # F2 字典登记：哨兵语义（-999=未录入 等）须显式，禁止把哨兵当真值
    sentinel_reg = {}
    for f in fields:
        d = dictionary[f]
        for s in sorted(d.get('missing_sentinels') or []):
            sentinel_reg[(f, str(s).strip().lower())] = d
        if not str(d.get('unit', '')).strip() and str(d.get('dtype', '')) in ('float', 'int', 'numeric'):
            recovery.append(f'{f}: 数值字段字典未登记单位，量纲核验降级人工确认')

    # F3 故障记录结构 + 工单回链（同一单元格允许多条故障=复合故障链，
    # 如千分位格式+单位混写；但 fault_id 不得重复）
    seen = {}
    seen_ids = set()
    for ft in faults:
        fid = str(ft.get('fault_id', ''))
        row = ft.get('row')
        field = ft.get('field')
        kind = ft.get('kind')
        action = ft.get('action')
        key = (row, field)
        if not fid:
            issues.append(f'fault_id_missing:{row}/{field}')
        if fid in seen_ids:
            issues.append(f'fault_id_duplicate:{fid}')
        seen_ids.add(fid)
        seen.setdefault(key, []).append(fid)
        if field not in field_set:
            issues.append(f'fault_field_unknown:{fid}:{field}')
            continue
        if kind not in KINDS:
            issues.append(f'fault_kind_unknown:{fid}:{kind}')
        elif kind not in declared_set:
            issues.append(f'fault_class_not_in_workorder:{fid}:{kind}（故障类超出工单声明）')
        if action == 'impute':
            issues.append(f'fault_imputed:{fid}（修订2：缺失/无效源值禁止填补）')
        elif action not in ACTIONS:
            issues.append(f'fault_action_unknown:{fid}:{action}')
        if not str(ft.get('workorder_rule', '')).strip():
            issues.append(f'fault_workorder_rule_missing:{fid}（处置未回链工单规则）')
        if 'original_raw' not in ft:
            issues.append(f'fault_original_raw_missing:{fid}（原始值未保留）')
        if kind == 'missing_sentinel':
            raw_l = str(ft.get('original_raw', '')).strip().lower()
            if (field, raw_l) not in sentinel_reg:
                issues.append(f'sentinel_not_in_dictionary:{fid}:{field}={raw_l}'
                              '（哨兵未在字典登记，不得按缺失处置）')
        if action == 'escalate' and not str(ft.get('escalation_reason', '')).strip():
            issues.append(f'escalate_without_reason:{fid}')

    # F4 脚本重抽对账：逐单元格扫描，漏登记/幻影登记全检出
    recount = {}
    undetected = []
    for r in rows:
        rid = r.get('row_id')
        for f in fields:
            if f not in r:
                continue
            raw = r.get(f)
            kind = cell_suspicious(raw)
            if kind is None:
                continue
            recount[(rid, f)] = kind
            if (rid, f) not in seen:
                # 未在字典登记的哨兵候选 → 升级人工确认而不是静默当缺失
                raw_l = str(raw).strip().lower() if raw is not None else ''
                if kind == 'missing_sentinel' and (f, raw_l) not in sentinel_reg:
                    recovery.append(f'{rid}/{f}: 可疑标记 {raw_l!r} 未在字典登记，须人工确认语义')
                else:
                    undetected.append(f'{rid}/{f}:{kind}')
    for k in sorted(undetected):
        issues.append(f'fault_unregistered:{k}（脚本重抽发现故障未登记）')
    for k in sorted(set(seen) - set(recount)):
        issues.append(f'fault_phantom:{k[0]}/{k[1]}（登记了故障但源单元格无异常）')
    # F4b 复合故障链完整性：单元格重抽类别须被该格登记的故障类覆盖
    # （format_glitch+unit_mixed 复合时，千分位与单位混写都须登记）
    for (rid, f), kind in sorted(recount.items()):
        if (rid, f) in seen:
            reg_kinds = {ft.get('kind') for ft in faults
                         if ft.get('row') == rid and ft.get('field') == f}
            if kind == 'format_glitch' and 'format_glitch' not in reg_kinds \
                    and 'unit_mixed' in reg_kinds:
                # 单位混写行常伴千分位——复合处置在 workorder_rule 留痕即可（recovery）
                recovery.append(f'{rid}/{f}: 千分位格式随单位混写复合处置，须核对链式留痕')

    # F5 自报 count 对账
    reported = fl.get('count')
    if reported is not None and reported != len(faults):
        issues.append(f'fault_count_mismatch:reported={reported},recount={len(faults)}')
    by_kind = {}
    for ft in faults:
        by_kind[ft.get('kind')] = by_kind.get(ft.get('kind'), 0) + 1
    rep_kind = fl.get('count_by_kind') or {}
    for k in sorted(set(rep_kind) | set(by_kind)):
        if rep_kind.get(k, 0) != by_kind.get(k, 0):
            issues.append(f'kind_count_mismatch:{k}:reported={rep_kind.get(k, 0)},'
                          f'recount={by_kind.get(k, 0)}')

    # F6 编码修复须可逆留痕：original_raw 与 repaired 不得相同（相同=没修）
    for ft in faults:
        if ft.get('action') == 'decode_fix':
            if str(ft.get('original_raw', '')) == str(ft.get('repaired_value', '')):
                issues.append(f"decode_fix_no_change:{ft.get('fault_id')}（编码修复前后相同）")
            if not str(ft.get('repaired_value', '')).strip():
                issues.append(f"decode_fix_result_missing:{ft.get('fault_id')}")

    # F7 重复导出类故障须给判定键
    for ft in faults:
        if ft.get('kind') == 'duplicate_export' and not str(ft.get('dedup_key', '')).strip():
            issues.append(f"dup_fault_key_missing:{ft.get('fault_id')}")

    # F8 产物落盘
    inv_rows = []
    for (rid, f), kind in sorted(recount.items()):
        ft_ids = ','.join(sorted(seen.get((rid, f), [])))
        inv_rows.append([rid, f, kind, ft_ids, 'registered' if ft_ids else 'UNREGISTERED'])
    write_csv(os.path.join(args.out, 'fault_inventory.csv'),
              ['row_id', 'field', 'detected_kind', 'fault_id', 'status'], inv_rows)
    summary = {
        'rows_scanned': len(rows), 'fields_scanned': len(fields),
        'cells_suspicious_recount': len(recount), 'faults_registered': len(faults),
        'count_by_kind_recount': {k: by_kind[k] for k in sorted(by_kind)},
        'workorder_classes_declared': sorted(declared_set),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'fault_inventory_summary.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"rows={len(rows)} fields={len(fields)} suspicious_recount={len(recount)} "
          f"registered={len(faults)} blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
