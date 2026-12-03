#!/usr/bin/env python3
"""sqlite_query_recompute_audit.py — 真实 SQLite 查询与步骤依赖链复算审计（S1-S8）。

本题专属（修订段：actual SQLite databases；题面方向1/3：数据库字段、统计口径）。
核心纪律：查询登记里的 sql 必须**真实重放**到只读数据库，自报结果与重放结果
逐值比对（数值容差 1e-9 相对）；CSV 步骤的统计量从源 CSV 重抽复算；
步骤依赖链闭合（上游产物=下游输入，行数/键集对账）；查询失败必须显式登记不掩盖。
纯 Python3 标准库（sqlite3/csv/json），确定性输出（集合遍历 sorted）。

用法:
  python3 sqlite_query_recompute_audit.py --steps steps.json --datadir DIR --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用(缺sqlite3)。
"""
import argparse
import csv
import json
import math
import os
import sys

try:
    import sqlite3
except ImportError:
    sqlite3 = None

STEP_KINDS = ('sqlite_query', 'csv_stat', 'csv_filter', 'transform', 'report')
STAT_FUNCS = ('count', 'sum', 'mean', 'min', 'max', 'std_sample', 'group_count')
TOL = 1e-9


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
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(x) else None
    if x is None:
        return None
    s = str(x).strip()
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def num_eq(a, b):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= max(abs(a), abs(b), 1.0) * TOL


def replay_sql(path, sql):
    """只读重放查询；返回 (columns, rows, err)。禁止写操作。"""
    if sqlite3 is None:
        return None, None, 'capability_unavailable:sqlite3'
    head = sql.strip().split(None, 1)[0].upper() if sql.strip() else ''
    if head not in ('SELECT', 'WITH', 'PRAGMA', 'EXPLAIN'):
        return None, None, f'non_readonly_sql:{head}'
    try:
        con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
        try:
            cur = con.execute(sql)
            cols = [d[0] for d in (cur.description or [])]
            rows = [list(r) for r in cur.fetchall()]
            return cols, rows, None
        finally:
            con.close()
    except sqlite3.Error as e:
        return None, None, str(e)


def load_csv_rows(path):
    with open(path, encoding='utf-8-sig', newline='') as fh:
        rd = csv.DictReader(fh)
        return list(rd), (rd.fieldnames or [])


def csv_stat(rows, col, func, group_col=None):
    """从源 CSV 重抽统计量；group_count 返回 {组值: 行数}。"""
    if func == 'group_count':
        out = {}
        for r in rows:
            k = str(r.get(group_col, ''))
            out[k] = out.get(k, 0) + 1
        return out
    if func == 'count':
        return sum(1 for r in rows if to_num(r.get(col)) is not None)
    vals = [to_num(r.get(col)) for r in rows]
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    if func == 'sum':
        return math.fsum(vals)
    if func == 'mean':
        return math.fsum(vals) / len(vals)
    if func == 'min':
        return min(vals)
    if func == 'max':
        return max(vals)
    if func == 'std_sample':
        if len(vals) < 2:
            return None
        m = math.fsum(vals) / len(vals)
        return math.sqrt(math.fsum((v - m) ** 2 for v in vals) / (len(vals) - 1))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--steps', required=True)
    ap.add_argument('--datadir', required=True)
    ap.add_argument('--artifacts', default='', help='上游产物目录（重跑链输入可在此解析）')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        doc = strict_load(args.steps)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    steps = doc.get('steps') or []
    if not steps:
        print('EMPTY_INPUT: 无步骤登记，无复算对象')
        return 1

    issues = []
    recovery = []
    rec_rows = []
    by_id = {}
    for st in steps:
        sid = str(st.get('step_id', ''))
        if not sid:
            issues.append('step_id_missing')
            continue
        if sid in by_id:
            issues.append(f'step_id_duplicate:{sid}')
        by_id[sid] = st

    sqlite_needed = any(st.get('kind') == 'sqlite_query' for st in steps)
    if sqlite_needed and sqlite3 is None:
        print('CAPABILITY_UNAVAILABLE: sqlite3 模块缺失，无法重放 SQL 步骤')
        return 3

    for sid in sorted(by_id):
        st = by_id[sid]
        kind = st.get('kind')
        if kind not in STEP_KINDS:
            issues.append(f'step_kind_unknown:{sid}:{kind}')
            continue

        # S1 依赖链闭合：depends_on 必须指向已登记步骤，且上游产物存在
        deps = st.get('depends_on') or []
        for d in sorted(set(str(x) for x in deps)):
            if d not in by_id:
                issues.append(f'dependency_unknown:{sid}->{d}')
            elif d == sid:
                issues.append(f'dependency_self:{sid}')
        # 拓扑序检查：依赖必须先于本步执行（order 字段）
        order = st.get('order')
        if isinstance(order, int):
            for d in sorted(set(str(x) for x in deps)):
                do = by_id.get(d, {}).get('order')
                if isinstance(do, int) and do >= order:
                    issues.append(f'dependency_order_violation:{sid}(order={order})->{d}(order={do})')

        # S2 输入声明与真实文件存在性
        inp = st.get('input') or {}
        rel = str(inp.get('path', ''))
        if not rel:
            issues.append(f'input_path_missing:{sid}')
            continue
        path = os.path.join(args.datadir, rel)
        if not os.path.isfile(path):
            # 上游产物型输入允许在 artifacts 目录或 out 目录（重跑链），否则阻断
            candidates = []
            if args.artifacts:
                candidates.append(os.path.join(args.artifacts, rel))
            candidates.append(os.path.join(args.out, rel))
            alt = next((c for c in candidates if os.path.isfile(c)), None)
            if alt:
                path = alt
                recovery.append(f'input_from_upstream_artifact:{sid}:{rel}')
            else:
                issues.append(f'input_file_missing:{sid}:{rel}')
                continue

        reported = st.get('reported_result')
        status = st.get('status', 'ok')

        # S3 失败查询显式登记：status=failed 必须有 error 与处置，不得静默
        if status == 'failed':
            if not str(st.get('error', '')).strip():
                issues.append(f'failed_step_no_error:{sid}')
            if not str(st.get('disposition', '')).strip():
                issues.append(f'failed_step_no_disposition:{sid}（失败须登记处置/降级路径）')
            rec_rows.append([sid, kind, 'failed', '', '', 'REGISTERED'])
            continue

        if kind == 'sqlite_query':
            sql = str(st.get('sql', '')).strip()
            if not sql:
                issues.append(f'sql_missing:{sid}')
                continue
            cols, rows, err = replay_sql(path, sql)
            if err:
                if err.startswith('capability_unavailable'):
                    print(f'CAPABILITY_UNAVAILABLE: {err}')
                    return 3
                if err.startswith('non_readonly_sql'):
                    issues.append(f'sql_not_readonly:{sid}:{err}')
                else:
                    issues.append(f'sql_replay_failed:{sid}:{err}')
                rec_rows.append([sid, kind, 'replay_error', '', '', 'FAIL'])
                continue
            # S4 自报结果与重放逐值比对
            if reported is None:
                issues.append(f'reported_result_missing:{sid}')
                rec_rows.append([sid, kind, 'no_report', len(rows), '', 'FAIL'])
                continue
            rep_rows = reported.get('rows')
            rep_cols = reported.get('columns')
            if rep_cols is not None and list(rep_cols) != cols:
                issues.append(f'query_columns_mismatch:{sid}:reported={rep_cols},replay={cols}')
            if rep_rows is None:
                issues.append(f'query_rows_missing:{sid}')
                continue
            if len(rep_rows) != len(rows):
                issues.append(f'query_rowcount_mismatch:{sid}:reported={len(rep_rows)},replay={len(rows)}')
            n_cmp = min(len(rep_rows), len(rows))
            mism = 0
            for i in range(n_cmp):
                rr, ar = list(rep_rows[i]), rows[i]
                if len(rr) != len(ar):
                    mism += 1
                    continue
                for a, b in zip(rr, ar):
                    na, nb = to_num(a), to_num(b)
                    if na is not None and nb is not None:
                        if not num_eq(na, nb):
                            mism += 1
                    elif str(a) != str(b):
                        mism += 1
            if mism:
                issues.append(f'query_result_not_recomputable:{sid}:cell_mismatches={mism}')
            rec_rows.append([sid, kind, len(rep_rows), len(rows), mism,
                             'match' if mism == 0 and len(rep_rows) == len(rows) else 'MISMATCH'])

        elif kind in ('csv_stat', 'csv_filter'):
            try:
                rows, fieldnames = load_csv_rows(path)
            except (OSError, UnicodeDecodeError, csv.Error) as e:
                issues.append(f'csv_unreadable:{sid}:{e}')
                continue
            if not rows:
                issues.append(f'csv_empty:{sid}')
                continue
            if kind == 'csv_filter':
                # S5 过滤行数守恒：kept+dropped=源行数，dropped 须有规则
                kept = st.get('kept_rows')
                dropped = st.get('dropped_rows')
                rule = str(st.get('filter_rule', '')).strip()
                if not rule:
                    issues.append(f'filter_rule_missing:{sid}')
                if isinstance(kept, int) and isinstance(dropped, int):
                    if kept + dropped != len(rows):
                        issues.append(f'filter_conservation_broken:{sid}:'
                                      f'kept={kept}+dropped={dropped}!=source={len(rows)}')
                    rec_rows.append([sid, kind, kept + dropped, len(rows), 0,
                                     'match' if kept + dropped == len(rows) else 'MISMATCH'])
                else:
                    issues.append(f'filter_counts_missing:{sid}')
                continue
            # csv_stat：逐统计量重抽
            stats = st.get('stats') or []
            if not stats:
                issues.append(f'stats_missing:{sid}')
                continue
            for sp in sorted(stats, key=lambda s: (str(s.get('col')), str(s.get('func')),
                                                   str(s.get('group_col')))):
                col, func = sp.get('col'), sp.get('func')
                gcol = sp.get('group_col')
                if func not in STAT_FUNCS:
                    issues.append(f'stat_func_unknown:{sid}:{func}')
                    continue
                if func != 'group_count' and col not in fieldnames:
                    issues.append(f'stat_col_unknown:{sid}:{col}')
                    continue
                if func == 'group_count' and gcol not in fieldnames:
                    issues.append(f'stat_group_col_unknown:{sid}:{gcol}')
                    continue
                calc = csv_stat(rows, col, func, gcol)
                rep = sp.get('reported')
                label = f'{func}({col or gcol})'
                if func == 'group_count':
                    rep_d = rep if isinstance(rep, dict) else {}
                    calc_d = calc if isinstance(calc, dict) else {}
                    bad = [k for k in sorted(set(rep_d) | set(calc_d))
                           if rep_d.get(k) != calc_d.get(k)]
                    if bad:
                        issues.append(f'stat_not_recomputable:{sid}:{label}:groups={bad}')
                    rec_rows.append([sid, kind, label, len(calc_d), len(bad),
                                     'match' if not bad else 'MISMATCH'])
                else:
                    rn, cn = to_num(rep), to_num(calc)
                    ok = num_eq(rn, cn) if (rn is not None or cn is not None) else (rep == calc)
                    if not ok:
                        issues.append(f'stat_not_recomputable:{sid}:{label}:'
                                      f'reported={rep},recount={calc}')
                    rec_rows.append([sid, kind, label, rep, calc, 'match' if ok else 'MISMATCH'])

        elif kind == 'transform':
            # S6 变换步骤：输入行数→输出行数登记 + 规则非空
            n_in, n_out = st.get('rows_in'), st.get('rows_out')
            if not str(st.get('rule', '')).strip():
                issues.append(f'transform_rule_missing:{sid}')
            if not isinstance(n_in, int) or not isinstance(n_out, int):
                issues.append(f'transform_rowcounts_missing:{sid}')
            elif n_out > n_in and not st.get('row_gain_explained'):
                issues.append(f'transform_row_gain_unexplained:{sid}:{n_in}->{n_out}')
            rec_rows.append([sid, kind, n_in, n_out, '', 'REGISTERED'])

        elif kind == 'report':
            # S7 报告步骤：数字回填来源必须指向已登记步骤
            backfill = st.get('backfill') or []
            if not backfill:
                issues.append(f'report_backfill_missing:{sid}')
            for bf in sorted(backfill, key=lambda b: str(b.get('metric'))):
                src = str(bf.get('from_step', ''))
                if src not in by_id:
                    issues.append(f'backfill_source_unknown:{sid}:{bf.get("metric")}->{src}')
            rec_rows.append([sid, kind, len(backfill), '', '', 'REGISTERED'])

    # S8 跨步骤数字一致性：下游声明的 upstream_check 与上游实际产物对账
    for st in steps:
        sid = str(st.get('step_id', ''))
        for uc in (st.get('upstream_checks') or []):
            src = str(uc.get('from_step', ''))
            metric = uc.get('metric')
            claimed = uc.get('value')
            up = by_id.get(src)
            if up is None:
                issues.append(f'upstream_check_source_unknown:{sid}->{src}')
                continue
            actual = (up.get('reported_result') or {}).get('scalar')
            if actual is None:
                actual = up.get('rows_out')
            if actual is None:
                issues.append(f'upstream_check_metric_absent:{sid}:{src}/{metric}')
            elif to_num(claimed) is not None and to_num(actual) is not None:
                if not num_eq(to_num(claimed), to_num(actual)):
                    issues.append(f'upstream_check_mismatch:{sid}:{src}/{metric}:'
                                  f'claimed={claimed},upstream={actual}')
            elif str(claimed) != str(actual):
                issues.append(f'upstream_check_mismatch:{sid}:{src}/{metric}:'
                              f'claimed={claimed},upstream={actual}')

    write_csv(os.path.join(args.out, 'query_recompute_reconciliation.csv'),
              ['step_id', 'kind', 'reported', 'replay_or_recount', 'mismatches', 'verdict'],
              rec_rows)
    n_match = sum(1 for r in rec_rows if r[5] == 'match')
    summary = {
        'steps_checked': len(by_id), 'recompute_rows': len(rec_rows), 'recompute_matched': n_match,
        'sqlite_steps': sum(1 for r in rec_rows if r[1] == 'sqlite_query'),
        'failed_steps_registered': sum(1 for r in rec_rows if r[5] == 'REGISTERED' and r[2] == 'failed'),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'query_recompute_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"steps={len(by_id)} checks={len(rec_rows)} matched={n_match} "
          f"sqlite={summary['sqlite_steps']} failed_reg={summary['failed_steps_registered']} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
