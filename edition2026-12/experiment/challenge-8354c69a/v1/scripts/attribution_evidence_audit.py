#!/usr/bin/env python3
"""attribution_evidence_audit.py — 排除式归因与证据强度审计（E1-E8）。

本题专属（组织方修订：no fabricated wet measurements/cause/replicates——
不编造湿实验测量/原因/重复数；source units/method/threshold ambiguities retained）：
- 归因须排除式：候选原因≥2，逐个给支持证据/排除证据/三态状态（排除/可能/待复核）；
- 单猜机理（只有 1 个候选且无排除过程）阻断；
- 每条证据回链真实数据行/日志条目（定位可复核），编造测量值/日志检出；
- 相关≠因果：仅时序共现不得标 confirmed_cause；因果声称须有排除竞争假设的过程；
- 证据强度分级（strong/moderate/weak）与证据类型匹配；
- 重复数（replicates）不得编造：声称 n 须与原始数据行数对账。
纯 Python3 标准库，确定性输出。

用法:
  python3 attribution_evidence_audit.py --case case.json --attribution attribution.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

STATUSES = ('excluded', 'possible', 'needs_review')
STRENGTHS = ('strong', 'moderate', 'weak')
EVIDENCE_KINDS = ('reading_row', 'device_log', 'batch_record', 'protocol_clause',
                  'control_group', 'literature')
CAUSAL_WORDS = re.compile(r'(导致|引起|因为|造成|caused?\s+by|due\s+to|leads?\s+to|results?\s+in)', re.I)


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
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        at = strict_load(args.attribution)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    readings = case.get('readings') or []
    logs = case.get('device_logs') or []
    hypotheses = at.get('hypotheses') or []
    if not hypotheses:
        print('EMPTY_INPUT: hypotheses 空，无归因审计对象')
        return 1

    issues = []
    recovery = []
    rd_keys = {(r.get('sample'), r.get('batch'), r.get('timepoint'), r.get('metric'))
               for r in readings}
    rd_by_key = {(r.get('sample'), r.get('batch'), r.get('timepoint'), r.get('metric')): r
                 for r in readings}
    log_ids = {str(l.get('log_id')) for l in logs}
    log_by_id = {str(l.get('log_id')): l for l in logs}

    # E1 排除式结构：候选≥2（单猜机理阻断）
    if len(hypotheses) < 2:
        issues.append('single_hypothesis_guess（归因须候选原因清单≥2 并逐个排除/保留，单猜机理不可用）')
    seen_h = set()
    n_excluded = 0
    for h in hypotheses:
        hid = str(h.get('hypothesis_id', ''))
        name = str(h.get('hypothesis', ''))
        status = h.get('status')
        if not hid:
            issues.append(f'hypothesis_id_missing:{name[:30]}')
        if hid in seen_h:
            issues.append(f'hypothesis_duplicate:{hid}')
        seen_h.add(hid)
        if not name.strip():
            issues.append(f'hypothesis_name_missing:{hid}')
        if status not in STATUSES:
            issues.append(f'hypothesis_status_unknown:{hid}:{status}')
        if status == 'excluded':
            n_excluded += 1
        # E2 三态都须证据：排除须排除证据，可能/待复核须支持证据或证据缺口说明
        support = h.get('support_evidence') or []
        exclude = h.get('exclusion_evidence') or []
        if status == 'excluded' and not exclude:
            issues.append(f'excluded_without_evidence:{hid}（排除须给排除证据）')
        if status in ('possible', 'needs_review') and not support:
            if not str(h.get('evidence_gap', '')).strip():
                issues.append(f'possible_without_support:{hid}（可能/待复核须支持证据或证据缺口说明）')
        # E3 证据回链真实数据/日志
        for ev in support + exclude:
            kind = ev.get('kind')
            if kind not in EVIDENCE_KINDS:
                issues.append(f'evidence_kind_unknown:{hid}:{kind}')
                continue
            loc = ev.get('locator')
            if kind == 'reading_row':
                key = tuple(loc) if isinstance(loc, (list, tuple)) else None
                if key not in rd_keys:
                    issues.append(f'evidence_reading_unknown:{hid}:{loc}（证据定位不到原始读数行）')
                    continue
                # 编造测量值检出：证据引用的值必须等于原始行真值
                cited = to_num(ev.get('value'))
                raw = to_num(rd_by_key[key].get('value'))
                if cited is not None and raw is not None \
                        and abs(cited - raw) > max(abs(raw), 1e-12) * 1e-6:
                    issues.append(f'evidence_value_fabricated:{hid}:{loc}'
                                  f':cited={cited},raw={raw}（不编造湿实验测量）')
            elif kind == 'device_log':
                if str(loc) not in log_ids:
                    issues.append(f'evidence_log_unknown:{hid}:{loc}（证据定位不到设备日志条目）')
                    continue
                claim = str(ev.get('claim', ''))
                log_text = str(log_by_id[str(loc)].get('entry', ''))
                if claim and log_text:
                    cw = set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', claim.lower()))
                    lw = set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', log_text.lower()))
                    if cw and len(cw - lw) / len(cw) > 0.5:
                        issues.append(f'evidence_log_claim_unsupported:{hid}:{loc}'
                                      '（日志解读词面大部分不在日志原文——编造日志内容嫌疑）')
            elif kind in ('batch_record', 'protocol_clause', 'control_group', 'literature'):
                if not str(loc or '').strip():
                    issues.append(f'evidence_locator_missing:{hid}:{kind}')
            if not str(ev.get('claim', '')).strip():
                issues.append(f'evidence_claim_missing:{hid}:{kind}')
        # E4 证据强度分级与状态匹配
        strength = h.get('evidence_strength')
        if strength not in STRENGTHS:
            issues.append(f'evidence_strength_unknown:{hid}:{strength}')
        if status == 'excluded' and strength == 'weak':
            recovery.append(f'{hid}: 排除结论但证据强度 weak，须人工确认排除充分性')
        # E5 相关≠因果：仅共现不得 confirmed_cause
        if h.get('confirmed_cause'):
            if status != 'possible' or not exclude:
                issues.append(f'causal_overclaim:{hid}'
                              '（确认因果须排除竞争假设的过程；仅时序共现不构成因果）')
            if not str(h.get('causal_mechanism_note', '')).strip():
                issues.append(f'causal_mechanism_missing:{hid}')
        # E6 归因到具体样本/批次须有定位
        target = h.get('target') or {}
        if target.get('sample') or target.get('batch'):
            if not support and not exclude:
                issues.append(f'attribution_target_without_evidence:{hid}')

    # E7 全部候选都 possible 且零排除 → 排除过程缺失
    if hypotheses and n_excluded == 0 and len(hypotheses) >= 2:
        if not any(str(h.get('evidence_gap', '')).strip() for h in hypotheses):
            issues.append('no_exclusion_process（候选全部保留且无排除证据/证据缺口说明——排除式归因未执行）')

    # E8 重复数对账：声称 replicates 须与原始数据行数一致（不编造重复数）
    for h in hypotheses:
        rep_n = to_num(h.get('claimed_replicates'))
        if rep_n is None:
            continue
        target = h.get('target') or {}
        sample, batch = target.get('sample'), target.get('batch')
        if sample:
            actual = sum(1 for r in readings if r.get('sample') == sample
                         and (batch is None or r.get('batch') == batch))
            if int(rep_n) != actual:
                issues.append(f'replicates_fabricated:{h.get("hypothesis_id")}'
                              f':claimed={int(rep_n)},actual_rows={actual}（不编造重复数）')

    # 产物
    h_rows = []
    for h in sorted(hypotheses, key=lambda x: str(x.get('hypothesis_id'))):
        h_rows.append([h.get('hypothesis_id'), str(h.get('hypothesis', ''))[:60],
                       h.get('status'), h.get('evidence_strength'),
                       len(h.get('support_evidence') or []),
                       len(h.get('exclusion_evidence') or []),
                       'yes' if h.get('confirmed_cause') else 'no'])
    write_csv(os.path.join(args.out, 'hypothesis_matrix.csv'),
              ['hypothesis_id', 'hypothesis', 'status', 'strength',
               'support_n', 'exclusion_n', 'confirmed_cause'], h_rows)
    ev_rows = []
    for h in sorted(hypotheses, key=lambda x: str(x.get('hypothesis_id'))):
        for ev in (h.get('support_evidence') or []):
            ev_rows.append([h.get('hypothesis_id'), 'support', ev.get('kind'),
                            str(ev.get('locator')), str(ev.get('claim', ''))[:80]])
        for ev in (h.get('exclusion_evidence') or []):
            ev_rows.append([h.get('hypothesis_id'), 'exclusion', ev.get('kind'),
                            str(ev.get('locator')), str(ev.get('claim', ''))[:80]])
    write_csv(os.path.join(args.out, 'evidence_ledger.csv'),
              ['hypothesis_id', 'role', 'kind', 'locator', 'claim_head'], ev_rows)
    summary = {
        'hypotheses': len(hypotheses), 'excluded': n_excluded,
        'possible': sum(1 for h in hypotheses if h.get('status') == 'possible'),
        'needs_review': sum(1 for h in hypotheses if h.get('status') == 'needs_review'),
        'evidence_total': len(ev_rows),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'attribution_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"hypotheses={len(hypotheses)} excluded={n_excluded} evidence={len(ev_rows)} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
