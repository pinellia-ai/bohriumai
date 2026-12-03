#!/usr/bin/env python3
"""next_step_executability_audit.py — 复核步骤可执行性与后续实验建议审计（X1-X8）。

本题专属（题面四问之「复核步骤/后续实验建议」；修订：no fabricated replicates，
源单位/方法/阈值歧义保留）：
- 复核动作可执行：具体对象（哪个样品/哪个文件/哪个字段/哪台设备）+具体操作+预期分辨力
  （能区分哪些假设），拒绝「检查数据质量」式空话；
- 动作回链假设矩阵：每个 possible/needs_review 假设至少一个动作能区分它；
- 后续实验建议须针对证据缺口，改动参数须给范围与依据；补重复数不得编造现有 n；
- 单位/方法/阈值歧义须保留登记（修订），不得静默假定口径；
- 成本/时间量级如实（估算标 estimated）。
纯 Python3 标准库，确定性输出。

用法:
  python3 next_step_executability_audit.py --case case.json --attribution attribution.json \
      --steps next_steps.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

ACTION_KINDS = ('recheck_data', 'recheck_log', 'remeasure', 'add_control',
                'add_replicate', 'adjust_parameter', 'expert_confirm')
# 空话模式：无具体对象/操作的泛化短语
VAGUE_PATTERNS = [
    re.compile(r'^(检查|核查|确认|保证|确保)(数据|结果|实验)?(质量|可靠性|准确性|正确性)$'),
    re.compile(r'^(check|verify|ensure)\s+(data\s+)?(quality|reliability|accuracy)$', re.I),
    re.compile(r'^(进一步|继续)(分析|研究|观察|验证)$'),
    re.compile(r'^(优化|改进)(实验|流程|方案)$'),
]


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
    try:
        return float(str(x).strip().replace(',', ''))
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--attribution', required=True)
    ap.add_argument('--steps', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        at = strict_load(args.attribution)
        ns = strict_load(args.steps)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    readings = case.get('readings') or []
    logs = case.get('device_logs') or []
    hypotheses = at.get('hypotheses') or []
    steps = ns.get('steps') or []
    followups = ns.get('followup_experiments') or []
    ambiguities = ns.get('source_ambiguities') or []
    if not steps and not followups:
        print('EMPTY_INPUT: steps 与 followup_experiments 均空，无审计对象')
        return 1

    issues = []
    recovery = []
    h_ids = {str(h.get('hypothesis_id')) for h in hypotheses}
    open_h = {str(h.get('hypothesis_id')) for h in hypotheses
              if h.get('status') in ('possible', 'needs_review')}
    samples = {r.get('sample') for r in readings}
    log_ids = {str(l.get('log_id')) for l in logs}
    metrics = sorted({r.get('metric') for r in readings})

    # X1-X5 逐步骤审计
    covered_h = set()
    st_rows = []
    seen_ids = set()
    for s in steps:
        sid = str(s.get('step_id', ''))
        if not sid:
            issues.append('step_id_missing')
        if sid in seen_ids:
            issues.append(f'step_duplicate:{sid}')
        seen_ids.add(sid)
        kind = s.get('kind')
        if kind not in ACTION_KINDS:
            issues.append(f'step_kind_unknown:{sid}:{kind}')
        action = str(s.get('action', ''))
        # X1 拒绝空话
        if not action.strip():
            issues.append(f'step_action_missing:{sid}')
        else:
            for pat in VAGUE_PATTERNS:
                if pat.match(action.strip()):
                    issues.append(f'step_vague_action:{sid}:{action}（无法执行的空话）')
                    break
        # X2 具体对象：target 须有样品/文件/字段/设备/日志至少一项且真实
        target = s.get('target') or {}
        obj_keys = ('sample', 'file', 'field', 'device', 'log_id', 'metric')
        if not any(str(target.get(k, '')).strip() for k in obj_keys):
            issues.append(f'step_target_missing:{sid}（须指明具体对象：样品/文件/字段/设备/日志）')
        if target.get('sample') and target['sample'] not in samples:
            issues.append(f'step_target_sample_unknown:{sid}:{target["sample"]}')
        if target.get('log_id') and str(target['log_id']) not in log_ids:
            issues.append(f'step_target_log_unknown:{sid}:{target["log_id"]}')
        if target.get('metric') and target['metric'] not in metrics:
            issues.append(f'step_target_metric_unknown:{sid}:{target["metric"]}')
        # X3 具体操作步骤非空
        if not str(s.get('procedure', '')).strip():
            issues.append(f'step_procedure_missing:{sid}（须给第二人可执行的具体步骤）')
        # X4 预期分辨力：能区分哪些假设（回链真实 hypothesis_id）
        distinguishes = s.get('distinguishes') or []
        if not distinguishes:
            issues.append(f'step_distinguishes_missing:{sid}（须说明该动作能区分哪些假设）')
        for h in distinguishes:
            if str(h) not in h_ids:
                issues.append(f'step_distinguishes_unknown:{sid}:{h}（回链不到假设矩阵）')
            else:
                covered_h.add(str(h))
        # X5 成本/时间量级（估算标 estimated）
        cost = s.get('cost_estimate')
        if cost is not None and not s.get('cost_is_estimate'):
            recovery.append(f'{sid}: 成本/时间量级未标 estimated，须声明为估算')
        st_rows.append([sid, kind, action[:60], ','.join(sorted(str(d) for d in distinguishes)),
                        str(s.get('procedure', ''))[:60]])

    # X6 开放假设全覆盖：每个 possible/needs_review 假设至少一个动作能区分
    uncovered = sorted(open_h - covered_h)
    for h in uncovered:
        issues.append(f'open_hypothesis_no_action:{h}（待复核假设无对应复核动作）')

    # X7 后续实验建议：针对证据缺口+参数范围+依据；补重复数不编造现有 n
    fu_rows = []
    for f in followups:
        fid = str(f.get('followup_id', ''))
        if not fid:
            issues.append('followup_id_missing')
        gap = str(f.get('addresses_gap', ''))
        if not gap.strip():
            issues.append(f'followup_gap_missing:{fid}（后续实验须针对证据缺口）')
        change = f.get('change') or {}
        if not change:
            issues.append(f'followup_change_missing:{fid}')
        if change.get('parameter'):
            rng = change.get('range')
            if not rng or not str(change.get('basis', '')).strip():
                issues.append(f'followup_parameter_no_range_basis:{fid}'
                              '（调参须给范围与依据）')
        if change.get('add_replicates') is not None:
            add_n = to_num(change.get('add_replicates'))
            existing = to_num(change.get('existing_n'))
            if add_n is None or add_n <= 0:
                issues.append(f'followup_replicates_invalid:{fid}')
            # 现有 n 须与原始数据对账（不编造重复数）
            if existing is not None:
                target_sample = change.get('sample')
                if target_sample:
                    actual = sum(1 for r in readings if r.get('sample') == target_sample)
                    if int(existing) != actual:
                        issues.append(f'followup_existing_n_fabricated:{fid}'
                                      f':claimed={int(existing)},actual_rows={actual}')
        if not str(f.get('expected_resolution', '')).strip():
            issues.append(f'followup_resolution_missing:{fid}（须说明预期能分辨什么）')
        fu_rows.append([fid, gap[:50], str(change.get('parameter', '')),
                        str(change.get('range', '')), str(f.get('expected_resolution', ''))[:50]])

    # X8 源歧义保留登记（修订：source units/method/threshold ambiguities retained）
    case_amb = case.get('source_ambiguities') or []
    if case_amb:
        reg_keys = {str(a.get('ambiguity_id')) for a in ambiguities}
        for a in case_amb:
            aid = str(a.get('ambiguity_id'))
            if aid not in reg_keys:
                issues.append(f'source_ambiguity_unregistered:{aid}'
                              '（源单位/方法/阈值歧义须保留登记，不得静默假定口径）')
        for a in ambiguities:
            if a.get('silently_assumed'):
                issues.append(f'ambiguity_silently_assumed:{a.get("ambiguity_id")}')
            if not str(a.get('handling', '')).strip():
                issues.append(f'ambiguity_handling_missing:{a.get("ambiguity_id")}')

    write_csv(os.path.join(args.out, 'next_step_ledger.csv'),
              ['step_id', 'kind', 'action_head', 'distinguishes', 'procedure_head'], st_rows)
    write_csv(os.path.join(args.out, 'followup_register.csv'),
              ['followup_id', 'addresses_gap', 'parameter', 'range', 'expected_resolution'], fu_rows)
    summary = {
        'steps': len(steps), 'followups': len(followups),
        'open_hypotheses': len(open_h), 'open_covered': len(open_h & covered_h),
        'open_uncovered': uncovered,
        'source_ambiguities_in_case': len(case_amb), 'registered': len(ambiguities),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'next_step_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"steps={len(steps)} followups={len(followups)} open_h={len(open_h)} "
          f"covered={len(open_h & covered_h)} ambiguities={len(case_amb)}/{len(ambiguities)} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
