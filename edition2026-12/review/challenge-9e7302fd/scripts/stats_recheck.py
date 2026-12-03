#!/usr/bin/env python3
"""统计报告真实验算与一致性审查（本题「结果报告审查 + 方法匹配」的可核验证据）。

用法:
    python3 stats_recheck.py reports.csv [--design design.json]

reports.csv 列（缺列按 unknown，不猜）:
    item_id,locator,test,n1,n2,mean1,mean2,sd1,sd2,stat,df,p_reported,
    ci_low,ci_high,effect_reported,effect_type,comparisons,alpha

真实验算（全部脚本计算，不口算）:
  V1 t 检验统计量复算   由 mean/sd/n 重算 t（Welch 或合并方差），与 stat 比对
  V2 自由度核对         Welch df 或 n1+n2-2，与 df 比对
  V3 p 值区间核对       由 t 与 df 用双侧 t 分布近似算 p，核对 p_reported 是否落在同量级
  V4 置信区间自洽       CI 中点是否等于效应量、半宽是否与 SE*t_crit 相符
  V5 效应量复算         Cohen's d = (mean1-mean2)/pooled_sd，与 effect_reported 比对
  V6 多重比较           comparisons > 1 且未声明校正 -> FLAG（Bonferroni 阈值 alpha/k 一并给出）
  V7 样本量/效能        design.json 给 planned_n / actual_n / dropout -> 核对入组与失访处理
  V8 方法-数据匹配      design.json 给 data_structure / paired / repeated / distribution
                        -> 检验方法与数据结构是否匹配（配对数据用独立样本检验等）

t 分布双侧 p 用标准库实现（不完全 Beta 连分数），无第三方依赖；
df 很大时退化为正态近似并注明近似口径。

产物:
    recheck.csv        item_id,check,reported,recomputed,rel_err,result,note
    design_audit.csv   check,expected,actual,result,detail
    stats_summary.json 各项计数、PASS/WARN/FAIL 分布、阻断项
    counts.json        供 reconcile.py 断言 检查数 = PASS+WARN+FAIL+SKIPPED
存在 FAIL（数值不自洽）时退出码 1。无法计算的项标 SKIPPED 并说明缺什么，不编造。
"""
import argparse
import csv
import json
import math
import os
import sys
from collections import Counter


def f(v):
    try:
        x = float(str(v).strip())
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def betacf(a, b, x):
    MAXIT, EPS, FPMIN = 200, 3e-16, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < EPS:
            break
    return h


def betainc(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * betacf(a, b, x) / a
    return 1.0 - math.exp(lbeta + b * math.log(1 - x) + a * math.log(x)) * betacf(b, a, 1 - x) / b


def t_two_sided_p(t, df):
    """双侧 t 检验 p 值。"""
    if df is None or df <= 0:
        return None
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def t_crit(df, alpha=0.05):
    """双侧临界 t，二分求解。"""
    lo, hi = 0.0, 100.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_two_sided_p(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('reports')
    ap.add_argument('--design')
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.reports, encoding='utf-8-sig')))
    D = {}
    if a.design and os.path.exists(a.design):
        D = json.load(open(a.design, encoding='utf-8'))

    out, cnt = [], Counter()

    def add(iid, chk, rep, rec, res, note=''):
        rel = ''
        if isinstance(rep, (int, float)) and isinstance(rec, (int, float)):
            rel = round(abs(rep - rec) / max(abs(rep), 1e-12), 6)
        out.append([iid, chk, rep, rec, rel, res, note])
        cnt[res] += 1

    for r in rows:
        iid = r.get('item_id')
        n1, n2 = f(r.get('n1')), f(r.get('n2'))
        m1, m2 = f(r.get('mean1')), f(r.get('mean2'))
        s1, s2 = f(r.get('sd1')), f(r.get('sd2'))
        stat, df = f(r.get('stat')), f(r.get('df'))
        pr = f(r.get('p_reported'))
        cl, ch = f(r.get('ci_low')), f(r.get('ci_high'))
        er = f(r.get('effect_reported'))
        test = (r.get('test') or '').lower()
        paired = str(D.get('paired', '')).lower() in ('true', '1', 'yes')

        if None in (n1, n2, m1, m2, s1, s2) or n1 < 2 or n2 < 2:
            add(iid, 'V1_t_recompute', stat, '', 'SKIPPED', '缺 mean/sd/n，无法复算')
        elif 't' not in test and test:
            add(iid, 'V1_t_recompute', stat, '', 'SKIPPED', '非 t 检验（%s），本脚本不复算' % test)
        else:
            if paired:
                add(iid, 'V1_t_recompute', stat, '', 'SKIPPED', '配对设计需原始配对差值')
            else:
                v1, v2 = s1 * s1 / n1, s2 * s2 / n2
                tw = (m1 - m2) / math.sqrt(v1 + v2)
                dfw = (v1 + v2) ** 2 / (v1 * v1 / (n1 - 1) + v2 * v2 / (n2 - 1))
                sp = math.sqrt(((n1 - 1) * s1 * s1 + (n2 - 1) * s2 * s2) / (n1 + n2 - 2))
                tp = (m1 - m2) / (sp * math.sqrt(1 / n1 + 1 / n2))
                best = min([tw, tp], key=lambda x: abs(x - stat)) if stat is not None else tw
                kind = 'welch' if best == tw else 'pooled'
                if stat is None:
                    add(iid, 'V1_t_recompute', '', round(best, 6), 'WARN', '未报告统计量，给出复算值')
                else:
                    ok = abs(best - stat) <= max(0.02 * abs(stat), 0.02)
                    add(iid, 'V1_t_recompute', stat, round(best, 6),
                        'PASS' if ok else 'FAIL', '口径=%s' % kind)
                dfexp = dfw if kind == 'welch' else n1 + n2 - 2
                if df is None:
                    add(iid, 'V2_df', '', round(dfexp, 4), 'WARN', '未报告自由度')
                else:
                    ok = abs(df - dfexp) <= max(0.02 * dfexp, 0.5)
                    add(iid, 'V2_df', df, round(dfexp, 4), 'PASS' if ok else 'FAIL',
                        '口径=%s' % kind)
                pcalc = t_two_sided_p(best, dfexp)
                if pr is None:
                    add(iid, 'V3_p_value', '', round(pcalc, 8), 'WARN', '未报告精确 p 值')
                else:
                    same = (pr < 0.05) == (pcalc < 0.05)
                    close = abs(pr - pcalc) <= max(0.2 * max(pcalc, 1e-6), 0.005)
                    ratio = max(pr, pcalc) / max(min(pr, pcalc), 1e-12)
                    if close:
                        res, note = 'PASS', '双侧 t 分布精确计算'
                    elif ratio > 5:
                        # 量级失真：即使显著性方向一致，精确 p 值严重不符仍属不自洽
                        res = 'FAIL'
                        note = ('精确 p 值量级失真 %.1f 倍（报告 %s vs 复算 %.6g）；'
                                '显著性方向%s' % (ratio, pr, pcalc,
                                                '一致' if same else '亦不一致'))
                    elif same:
                        res, note = 'WARN', '显著性判定一致但数值偏差超容差'
                    else:
                        res, note = 'FAIL', '显著性判定与复算相反'
                    add(iid, 'V3_p_value', pr, round(pcalc, 8), res, note)
                diff = m1 - m2
                se = math.sqrt(v1 + v2) if kind == 'welch' else sp * math.sqrt(1 / n1 + 1 / n2)
                tc = t_crit(dfexp)
                lo, hi = diff - tc * se, diff + tc * se
                if cl is None or ch is None:
                    add(iid, 'V4_ci', '', '[%.4f, %.4f]' % (lo, hi), 'WARN', '未报告置信区间')
                else:
                    mid_ok = abs((cl + ch) / 2 - diff) <= max(0.02 * abs(diff), 0.02)
                    wid_ok = abs((ch - cl) / 2 - tc * se) <= max(0.05 * tc * se, 0.02)
                    add(iid, 'V4_ci', '[%s, %s]' % (cl, ch), '[%.4f, %.4f]' % (lo, hi),
                        'PASS' if (mid_ok and wid_ok) else 'FAIL',
                        '中点对齐=%s 半宽对齐=%s' % (mid_ok, wid_ok))
                d = (m1 - m2) / sp if sp else None
                if er is None:
                    add(iid, 'V5_effect', '', round(d, 6) if d else '', 'WARN', '未报告效应量')
                elif (r.get('effect_type') or 'd').lower() in ('d', 'cohen_d', 'cohens_d'):
                    ok = d is not None and abs(er - d) <= max(0.03 * abs(d), 0.02)
                    add(iid, 'V5_effect', er, round(d, 6) if d else '',
                        'PASS' if ok else 'FAIL', "Cohen's d")
                else:
                    add(iid, 'V5_effect', er, round(d, 6) if d else '', 'SKIPPED',
                        '效应量类型 %s 非 Cohen d' % r.get('effect_type'))

        k = f(r.get('comparisons')) or 1
        alpha = f(r.get('alpha')) or 0.05
        if k > 1:
            corrected = str(D.get('multiple_comparison_correction', '')).lower()
            has = corrected not in ('', 'none', 'false', 'no')
            add(iid, 'V6_multiplicity', 'k=%d' % k,
                'bonferroni_alpha=%.5f' % (alpha / k),
                'PASS' if has else 'FAIL',
                '已声明校正=%s' % corrected if has else '多重比较未声明校正方法')
        else:
            add(iid, 'V6_multiplicity', 'k=1', '', 'PASS', '单次比较')

    design_rows = []
    if D:
        pn, an, dr = f(D.get('planned_n')), f(D.get('actual_n')), f(D.get('dropout'))
        if pn and an:
            ok = an >= pn
            design_rows.append(['V7_enrollment', pn, an, 'PASS' if ok else 'WARN',
                                '实际入组低于计划' if not ok else '入组达标'])
            if dr is not None:
                design_rows.append(['V7_dropout_handling', 'declared',
                                    'dropout=%s (%.1f%%)' % (dr, 100 * dr / max(an, 1)),
                                    'PASS' if D.get('dropout_handling') else 'FAIL',
                                    D.get('dropout_handling') or '未说明失访/剔除处理'])
        else:
            design_rows.append(['V7_enrollment', 'planned_n', 'missing', 'WARN',
                                '未报告样本量估算依据'])
        if not D.get('power_basis'):
            design_rows.append(['V7_power', 'effect_size+alpha+power', 'missing', 'FAIL',
                                '未报告效应量来源/显著性水平/把握度'])
        else:
            design_rows.append(['V7_power', 'declared', D['power_basis'], 'PASS', ''])
        ds = (D.get('data_structure') or '').lower()
        rep = (D.get('repeated_measures') or False)
        if rep and not D.get('repeated_method'):
            design_rows.append(['V8_method_fit', 'repeated-measures model', 'not_declared',
                                'FAIL', '重复测量数据未用相应模型（混合模型/RM-ANOVA）'])
        if str(D.get('paired', '')).lower() in ('true', '1', 'yes') and \
                (D.get('test_used') or '').lower().find('independent') >= 0:
            design_rows.append(['V8_method_fit', 'paired test', 'independent test', 'FAIL',
                                '配对数据用了独立样本检验'])
        if ds in ('binary', 'count', 'ordinal') and \
                (D.get('test_used') or '').lower().startswith('t'):
            design_rows.append(['V8_method_fit', 'non-continuous appropriate test',
                                D.get('test_used'), 'FAIL',
                                '%s 数据用 t 检验不当' % ds])
        if not design_rows:
            design_rows.append(['V8_method_fit', 'matched', 'matched', 'PASS', ''])

    with open('recheck.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['item_id', 'check', 'reported', 'recomputed', 'rel_err', 'result', 'note'])
        w.writerows(out)
    with open('design_audit.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['check', 'expected', 'actual', 'result', 'detail'])
        w.writerows(design_rows)
    dc = Counter(r[3] for r in design_rows)
    blockers = [[r[0], r[1], r[6]] for r in out if r[5] == 'FAIL'] + \
               [[r[0], r[1], r[4]] for r in design_rows if r[3] == 'FAIL']
    summary = {'items': len(rows), 'numeric_checks': len(out), 'counts': dict(cnt),
               'design_checks': len(design_rows), 'design_counts': dict(dc),
               'blocking_failures': blockers, 'numerically_consistent': not blockers,
               'p_method': 'exact two-sided t via incomplete beta (stdlib)'}
    json.dump(summary, open('stats_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump({'total': len(out), 'parts': dict(cnt)},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('recheck.csv: %d items, %d checks, %s' % (len(rows), len(out), dict(cnt)))
    if design_rows:
        print('  design_audit.csv: %d checks, %s' % (len(design_rows), dict(dc)))
    for b in blockers:
        print('  BLOCK %s %s: %s' % tuple(b))
    sys.exit(1 if blockers else 0)


if __name__ == '__main__':
    main()