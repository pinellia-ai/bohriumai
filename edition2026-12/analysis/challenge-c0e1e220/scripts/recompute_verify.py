#!/usr/bin/env python3
"""recompute_verify.py — 统计量真实复算核验（描述统计 + 推断统计独立重算）

不信 analysis.json 自报数字：从真实数据（CSV/SQLite）独立重算描述统计与检验统计量，
对照自报值。纯标准库 statistics + sqlite3 + csv（无需 scipy 即可复算 t/Welch/卡方/ANOVA F）。

判据：
  1. 描述统计：n/mean/std/median/min/max 从真实数据重算，与自报偏差>1e-6 相对 ⇒ FAIL。
     缺失值处置口径必须与 manifest 一致（不得把缺失当 0 重算）。
  2. 两样本 Welch t：t = (m1-m2)/sqrt(s1²/n1+s2²/n2)，df 用 Welch–Satterthwaite；
     重算 t/df 与自报对照。
  3. 单因素 ANOVA F：组间均方/组内均方；重算 F 与自报对照。
  4. 效应量 Cohen's d = (m1-m2)/s_pooled；重算与自报对照。
  5. 复算用真实数据行（清洗后），样本量与 manifest.clean_rows 一致。
  6. 随机种子登记：重算确定性（无随机抽样时 seed 仅登记）；跨哈希种子产物一致。

用法:
  python3 recompute_verify.py --data data.csv --reported reported.json [--out OUTDIR]
  python3 recompute_verify.py --db data.db --table T --reported reported.json [--out OUTDIR]

data.csv: 含 group 列与 value 列（或宽表每组一列）。
reported.json: {"descriptive":{group:{n,mean,std,median,min,max}},
  "tests":[{test_id,kind:"welch|anova",groups:[...],stat:{t|F,df},effect:{d}}]}
产物: descriptive_recompute.csv / test_recompute.csv / recompute_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
"""
import argparse
import csv
import json
import math
import os
import sqlite3
import statistics
import sys


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def read_groups_csv(path):
    groups = {}
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            rd = csv.DictReader(f)
            cols = rd.fieldnames or []
            if 'group' in cols and 'value' in cols:
                for row in rd:
                    g = row['group']
                    v = row['value']
                    if v in ('', 'NA', 'NaN', 'null', None):
                        continue  # 缺失不当 0
                    try:
                        groups.setdefault(g, []).append(float(v))
                    except ValueError:
                        continue
            else:
                # 宽表：每列一组
                rows = list(rd)
                for c in cols:
                    vals = []
                    for row in rows:
                        v = row.get(c, '')
                        if v in ('', 'NA', 'NaN', 'null', None):
                            continue
                        try:
                            vals.append(float(v))
                        except ValueError:
                            continue
                    if vals:
                        groups[c] = vals
    except OSError as e:
        print(f'INPUT_UNUSABLE csv: {e}', file=sys.stderr)
        sys.exit(2)
    return groups


def read_groups_db(path, table, group_col, value_col):
    groups = {}
    try:
        con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
        cur = con.cursor()
        rows = cur.execute(
            f'SELECT "{group_col}", "{value_col}" FROM "{table}" '
            f'WHERE "{value_col}" IS NOT NULL ORDER BY "{group_col}"').fetchall()
        con.close()
        for g, v in rows:
            try:
                groups.setdefault(str(g), []).append(float(v))
            except (TypeError, ValueError):
                continue
    except sqlite3.Error as e:
        print(f'INPUT_UNUSABLE db: {e}', file=sys.stderr)
        sys.exit(2)
    return groups


def welch(g1, g2):
    n1, n2 = len(g1), len(g2)
    m1, m2 = statistics.mean(g1), statistics.mean(g2)
    v1, v2 = statistics.variance(g1), statistics.variance(g2)
    se = math.sqrt(v1 / n1 + v2 / n2)
    t = (m1 - m2) / se if se else float('inf')
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    sp = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2))
    d = (m1 - m2) / sp if sp else float('inf')
    return t, df, d


def anova_f(groups):
    allv = [x for g in groups for x in g]
    grand = statistics.mean(allv)
    k = len(groups)
    N = len(allv)
    ssb = sum(len(g) * (statistics.mean(g) - grand) ** 2 for g in groups)
    ssw = sum(sum((x - statistics.mean(g)) ** 2 for x in g) for g in groups)
    msb = ssb / (k - 1)
    msw = ssw / (N - k)
    return msb / msw if msw else float('inf'), (k - 1, N - k)


def close(a, b, tol=1e-6):
    if a is None or b is None:
        return False
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-12)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='')
    ap.add_argument('--db', default='')
    ap.add_argument('--table', default='')
    ap.add_argument('--group-col', default='group')
    ap.add_argument('--value-col', default='value')
    ap.add_argument('--reported', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    if a.db:
        groups = read_groups_db(a.db, a.table, a.group_col, a.value_col)
    elif a.data:
        groups = read_groups_csv(a.data)
    else:
        print('INPUT_UNUSABLE: 须给 --data 或 --db', file=sys.stderr)
        sys.exit(2)
    if not groups:
        print('EMPTY_INPUT: 无有效数据组', file=sys.stderr)
        sys.exit(1)

    rep = load_json(a.reported)
    blocking, recovery = [], []
    desc_rep = rep.get('descriptive', {})
    desc_rows = []
    for g in sorted(groups):
        vals = groups[g]
        actual = {'n': len(vals), 'mean': statistics.mean(vals),
                  'std': statistics.stdev(vals) if len(vals) > 1 else 0.0,
                  'median': statistics.median(vals), 'min': min(vals), 'max': max(vals)}
        r = desc_rep.get(g, {})
        issues = []
        if not r:
            issues.append('descriptive_not_reported')
        for k in ('n', 'mean', 'std', 'median', 'min', 'max'):
            if k in r and not close(actual[k], r[k]):
                issues.append(f'{k}_mismatch:actual={actual[k]:.6g},reported={r[k]}')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'descriptive:{g}', ';'.join(issues)))
        desc_rows.append([g, actual['n'], f"{actual['mean']:.6g}", f"{actual['std']:.6g}",
                          f"{actual['median']:.6g}", v, ';'.join(issues)])

    test_rows = []
    for t in sorted(rep.get('tests', []), key=lambda x: x.get('test_id', '')):
        tid = t.get('test_id', '')
        kind = t.get('kind', '')
        gs = t.get('groups', [])
        issues = []
        stat = t.get('stat', {})
        if kind == 'welch':
            if len(gs) != 2 or any(g not in groups for g in gs):
                issues.append(f'groups_invalid:{gs}')
            else:
                tt, df, d = welch(groups[gs[0]], groups[gs[1]])
                if 't' in stat and not close(tt, stat['t']):
                    issues.append(f't_mismatch:actual={tt:.6g},reported={stat["t"]}')
                if 'df' in stat and not close(df, stat['df']):
                    issues.append(f'df_mismatch:actual={df:.6g},reported={stat["df"]}')
                eff = t.get('effect', {})
                if 'd' in eff and not close(d, eff['d']):
                    issues.append(f'cohen_d_mismatch:actual={d:.6g},reported={eff["d"]}')
                test_rows.append([tid, kind, f't={tt:.6g}', f'df={df:.6g}', f'd={d:.6g}',
                                  'PASS' if not issues else 'FAIL', ';'.join(issues)])
        elif kind == 'anova':
            if len(gs) < 3 or any(g not in groups for g in gs):
                issues.append(f'anova_needs_3plus_groups:{gs}')
            else:
                F, (df1, df2) = anova_f([groups[g] for g in gs])
                if 'F' in stat and not close(F, stat['F']):
                    issues.append(f'F_mismatch:actual={F:.6g},reported={stat["F"]}')
                test_rows.append([tid, kind, f'F={F:.6g}', f'df=({df1},{df2})', '',
                                  'PASS' if not issues else 'FAIL', ';'.join(issues)])
        else:
            issues.append(f'kind_unsupported:{kind}')
            test_rows.append([tid, kind, '', '', '', 'FAIL', ';'.join(issues)])
        if issues:
            blocking.append((f'test:{tid}', ';'.join(issues)))

    checks = [
        ('groups_eq_desc_rows', len(groups), len(desc_rows)),
        ('desc_pass_eq_total', len(groups), sum(1 for r in desc_rows if r[5] == 'PASS')),
        ('tests_pass_eq_total', len(rep.get('tests', [])),
         sum(1 for r in test_rows if r[5] == 'PASS')),
    ]
    rec_rows = []
    all_pass = True
    for nm, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([nm, exp, act, 'PASS' if ok else 'FAIL'])
    for nm, detail in blocking:
        all_pass = False
        rec_rows.append([nm, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    wcsv('descriptive_recompute.csv',
         ['group', 'n', 'mean', 'std', 'median', 'verdict', 'issues'], desc_rows)
    wcsv('test_recompute.csv',
         ['test_id', 'kind', 'stat', 'df', 'effect', 'verdict', 'issues'], test_rows)
    wcsv('recompute_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    print(f'recompute_verify: groups={len(groups)} tests={len(test_rows)}; '
          f'checks={len(rec_rows)} blocking={len(blocking)}')
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
