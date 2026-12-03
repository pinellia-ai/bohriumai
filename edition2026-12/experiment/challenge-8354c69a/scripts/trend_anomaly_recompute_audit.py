#!/usr/bin/env python3
"""trend_anomaly_recompute_audit.py — 趋势与异常判定可复算审计（T1-T8 / A1-A6）。

本题专属（组织方修订：197 条原始弯曲 traces + 原始样本 workbook/MATLAB；
新 5-split/2-estimator Iris 计算实验；Cefixime 12-sheet workbook + 全文论文；
不编造湿实验测量/原因/重复数；源单位/方法/阈值歧义保留）：
- 趋势=方向+幅度+对照+数据定位，幅度由脚本从原始读数复算（不是读数复述）；
- 异常判定标准前置（基线来源+阈值方法），偏离度（σ 倍数/超限幅度）脚本复算；
- 正常波动不得当异常（阈值内点标 anomaly 即阻断）；异常不得归错样本/批次（定位回链原始行）；
- 无基线时降级为描述性并声明，不得静默用自造阈值。
纯 Python3 标准库，确定性输出（集合遍历一律 sorted）。

用法:
  python3 trend_anomaly_recompute_audit.py --case case.json --interpretation interpretation.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import math
import os
import sys

TOL_REL = 1e-6
DIRECTIONS = ('increase', 'decrease', 'flat', 'non_monotonic')
ANOMALY_METHODS = ('control_limit', 'sigma', 'baseline_range', 'protocol_threshold')
VERDICTS = ('true_anomaly', 'normal_fluctuation', 'borderline', 'undetermined')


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
        return float(x) if x == x and abs(x) != float('inf') else None
    if x is None:
        return None
    s = str(x).strip().replace(',', '')
    try:
        v = float(s)
        return v if v == v and abs(v) != float('inf') else None
    except ValueError:
        return None


def mean(vals):
    return sum(vals) / len(vals) if vals else None


def stdev(vals):
    if len(vals) < 2:
        return None
    m = mean(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--interpretation', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        it = strict_load(args.interpretation)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    readings = case.get('readings') or []
    baseline = it.get('baseline') or {}
    trends = it.get('trends') or []
    anomalies = it.get('anomalies') or []
    if not readings and not trends:
        print('EMPTY_INPUT: readings 与 trends 均空，无审计对象')
        return 1

    issues = []
    recovery = []
    rd_by_id = {}
    for r in readings:
        rid = (r.get('sample'), r.get('batch'), r.get('timepoint'), r.get('metric'))
        rd_by_id[rid] = r
    samples = sorted({r.get('sample') for r in readings})
    batches = sorted({r.get('batch') for r in readings})

    # ---- 基线登记（A1）----
    bsource = baseline.get('source')
    normal = baseline.get('normal_range') or {}
    degraded = baseline.get('degraded')
    if not bsource:
        issues.append('baseline_source_missing（异常判定须先登记基线来源：对照/历史/方案标准）')
    if not normal and not degraded:
        issues.append('baseline_range_missing_without_degradation（无基线须显式降级声明）')
    if degraded and not str(baseline.get('degradation_note', '')).strip():
        issues.append('degradation_note_missing')

    # ---- 趋势审计（T1-T8）----
    tr_rows = []
    for t in trends:
        tid = str(t.get('trend_id', ''))
        if not tid:
            issues.append('trend_id_missing')
        stmt = str(t.get('statement', ''))
        direction = t.get('direction')
        if direction not in DIRECTIONS:
            issues.append(f'trend_direction_unknown:{tid}:{direction}')
        # T2 趋势三要素：方向+幅度+对照/条件限定，非读数复述
        mag = t.get('magnitude')
        if mag is None or not str(mag).strip():
            issues.append(f'trend_magnitude_missing:{tid}（趋势须有幅度，读数罗列不算趋势）')
        if not str(t.get('comparison', '')).strip() and not str(t.get('condition', '')).strip():
            issues.append(f'trend_comparison_missing:{tid}（须对照或条件限定）')
        # T3 数据定位回链原始行
        loc = t.get('data_loc') or {}
        rows_ref = loc.get('reading_ids') or []
        if not rows_ref:
            issues.append(f'trend_data_loc_missing:{tid}')
        vals = []
        for ref in rows_ref:
            key = tuple(ref) if isinstance(ref, (list, tuple)) else None
            r = rd_by_id.get(key)
            if r is None:
                issues.append(f'trend_loc_unknown:{tid}:{ref}（定位不到原始读数行）')
                continue
            v = to_num(r.get('value'))
            if v is not None:
                vals.append((len(vals), v))
        # T4 幅度复算：声明 percent_change 时脚本按 data_loc 声明的序列首末点复算
        # （data_loc 按时间顺序列出读数行；均值口径趋势应引用聚合行或声明 aggregation）
        pc = t.get('percent_change')
        if pc is not None and len(vals) >= 2:
            v0, v1 = vals[0][1], vals[-1][1]
            if v0 != 0:
                calc = (v1 - v0) / abs(v0) * 100.0
                rep = to_num(pc)
                if rep is None or abs(calc - rep) > max(abs(calc), 1.0) * 0.02 + 1e-9:
                    issues.append(f'trend_percent_not_recomputable:{tid}'
                                  f':reported={rep},calc={round(calc, 6)}')
                # T5 方向与复算符号一致
                if direction == 'increase' and calc < -1e-9:
                    issues.append(f'trend_direction_contradicts_data:{tid}:increase但复算{round(calc, 4)}%')
                if direction == 'decrease' and calc > 1e-9:
                    issues.append(f'trend_direction_contradicts_data:{tid}:decrease但复算{round(calc, 4)}%')
                if direction == 'flat' and abs(calc) > 5.0:
                    recovery.append(f'{tid}: 声称 flat 但首末变化{round(calc, 2)}%，须确认平台期口径')
        # T6 拟合方式声明（若声称拐点/平台期）
        if t.get('inflection_claimed') or t.get('plateau_claimed'):
            if not str(t.get('fit_method', '')).strip():
                issues.append(f'trend_fit_method_missing:{tid}（拐点/平台期判断须说明拟合/判读方式）')
        tr_rows.append([tid, direction, pc if pc is not None else '',
                        len(rows_ref), stmt[:80]])

    # ---- 异常审计（A1-A6）----
    method = baseline.get('method')
    if anomalies and method not in ANOMALY_METHODS:
        issues.append(f'anomaly_method_unknown:{method}（判定方法受控：control_limit/sigma/baseline_range/protocol_threshold）')
    an_rows = []
    seen_an = set()
    for a in anomalies:
        aid = str(a.get('anomaly_id', ''))
        sample, batch = a.get('sample'), a.get('batch')
        metric = a.get('metric')
        tp = a.get('timepoint')
        key = (sample, batch, tp, metric)
        if not aid:
            issues.append(f'anomaly_id_missing:{sample}')
        if key in seen_an:
            issues.append(f'anomaly_duplicate:{aid}')
        seen_an.add(key)
        # A2 定位回链：异常点必须是真实原始行（归错样本/批次检出）
        r = rd_by_id.get(key)
        if r is None:
            issues.append(f'anomaly_loc_unknown:{aid}:{key}（异常点定位不到原始读数——归错样本/批次嫌疑）')
            continue
        v = to_num(r.get('value'))
        rep_v = to_num(a.get('value'))
        if v is None:
            issues.append(f'anomaly_value_non_numeric:{aid}')
            continue
        # A3 报告值==原始值（不得改值后判异常）
        if rep_v is not None and abs(rep_v - v) > max(abs(v), 1e-12) * TOL_REL:
            issues.append(f'anomaly_value_mismatch:{aid}:reported={rep_v},raw={v}')
        # A4 偏离度复算
        verdict = a.get('verdict')
        if verdict not in VERDICTS:
            issues.append(f'anomaly_verdict_unknown:{aid}:{verdict}')
        dev_rep = to_num(a.get('deviation_sigma'))
        if method == 'sigma':
            # 同批同指标对照群（排除该点）均值/σ 脚本复算
            peers = [to_num(x.get('value')) for x in readings
                     if x.get('batch') == batch and x.get('metric') == metric
                     and (x.get('sample'), x.get('batch'), x.get('timepoint'), x.get('metric')) != key]
            peers = [p for p in peers if p is not None]
            m, sd = mean(peers), stdev(peers)
            if m is None or sd is None or sd == 0:
                recovery.append(f'{aid}: 对照群不足或零方差，σ 偏离降级人工确认')
            else:
                calc = abs(v - m) / sd
                if dev_rep is not None and abs(calc - dev_rep) > max(calc, 1.0) * 0.02 + 1e-9:
                    issues.append(f'anomaly_sigma_not_recomputable:{aid}'
                                  f':reported={dev_rep},calc={round(calc, 6)}')
                thr = to_num(baseline.get('sigma_threshold')) or 3.0
                # A5 正常波动不得当异常：阈值内点标 true_anomaly 阻断
                if verdict == 'true_anomaly' and calc < thr:
                    issues.append(f'normal_fluctuation_as_anomaly:{aid}'
                                  f':{round(calc, 3)}σ<{thr}σ（阈值内正常波动不得判真异常）')
                if verdict == 'normal_fluctuation' and calc >= thr:
                    issues.append(f'anomaly_missed:{aid}:{round(calc, 3)}σ>={thr}σ（超阈值却标正常波动）')
        elif method in ('control_limit', 'baseline_range', 'protocol_threshold'):
            lo = to_num(normal.get('min'))
            hi = to_num(normal.get('max'))
            if lo is None and hi is None:
                issues.append(f'anomaly_limits_missing:{aid}（判定方法需要正常范围上下限）')
            else:
                outside = (lo is not None and v < lo) or (hi is not None and v > hi)
                if verdict == 'true_anomaly' and not outside:
                    issues.append(f'normal_fluctuation_as_anomaly:{aid}:value={v}在正常范围[{lo},{hi}]内')
                if verdict == 'normal_fluctuation' and outside:
                    issues.append(f'anomaly_missed:{aid}:value={v}超出正常范围[{lo},{hi}]')
                dev_amt = to_num(a.get('deviation_amount'))
                if outside and dev_amt is not None:
                    calc_amt = (lo - v) if (lo is not None and v < lo) else (v - hi)
                    if abs(calc_amt - dev_amt) > max(abs(calc_amt), 1e-12) * 0.02 + 1e-9:
                        issues.append(f'anomaly_deviation_not_recomputable:{aid}'
                                      f':reported={dev_amt},calc={round(calc_amt, 6)}')
        # A6 真异常须给排除正常波动的依据
        if verdict == 'true_anomaly' and not str(a.get('confirmation_basis', '')).strip():
            issues.append(f'anomaly_confirmation_missing:{aid}（真异常须说明确认依据，如对照/同批其余正常）')
        an_rows.append([aid, sample, batch, tp, metric, v, verdict,
                        dev_rep if dev_rep is not None else a.get('deviation_amount', '')])

    # ---- 全量扫描对账：超阈值点漏报检出（sigma 法）----
    missed_scan = []
    if method == 'sigma' and readings:
        thr = to_num(baseline.get('sigma_threshold')) or 3.0
        for batch in batches:
            for metric in sorted({r.get('metric') for r in readings}):
                group = [r for r in readings if r.get('batch') == batch and r.get('metric') == metric]
                vals = [to_num(r.get('value')) for r in group]
                vals = [v for v in vals if v is not None]
                m, sd = mean(vals), stdev(vals)
                if m is None or sd is None or sd == 0:
                    continue
                for r in group:
                    v = to_num(r.get('value'))
                    if v is None:
                        continue
                    z = abs(v - m) / sd
                    key = (r.get('sample'), r.get('batch'), r.get('timepoint'), r.get('metric'))
                    if z >= thr and key not in seen_an:
                        missed_scan.append(f'{key}:{round(z, 3)}σ')
        for ms in sorted(missed_scan):
            issues.append(f'anomaly_unreported:{ms}（全量扫描超阈值点未登记）')

    write_csv(os.path.join(args.out, 'trend_ledger.csv'),
              ['trend_id', 'direction', 'percent_change', 'data_points', 'statement_head'], tr_rows)
    write_csv(os.path.join(args.out, 'anomaly_register.csv'),
              ['anomaly_id', 'sample', 'batch', 'timepoint', 'metric', 'raw_value',
               'verdict', 'deviation'], an_rows)
    summary = {
        'readings': len(readings), 'samples': len(samples), 'batches': len(batches),
        'trends': len(trends), 'anomalies_registered': len(anomalies),
        'anomaly_method': method, 'full_scan_missed': sorted(missed_scan),
        'baseline_degraded': bool(degraded),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'trend_anomaly_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"readings={len(readings)} trends={len(trends)} anomalies={len(anomalies)} "
          f"method={method} missed_scan={len(missed_scan)} blocking={len(issues)} "
          f"recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
