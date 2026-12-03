#!/usr/bin/env python3
"""step_chain_reconcile_audit.py — 步骤链/单步重跑/报告回填对账审计（R1-R8）。

本题专属（基线四问：立得住=每步验收对账；连得上=步骤依赖链闭合；改得动=按
step_id 单步重跑；查得清=中间产物全留痕）。基线 reconcile.py 只对账自报
counts.json（自报 vs 自报），本器全部从**真实落盘产物**重抽：报告每个数字
回填到产物文件复算；重跑步骤产物 digest 前后比对验证确定性；计划-执行-日志
三方全覆盖；产物清单逐文件存在性+digest 核验；status 诚实性机器判定。
纯 Python3 标准库，确定性输出（集合遍历 sorted）。

用法:
  python3 step_chain_reconcile_audit.py --plan plan.json --exec execution.json \
      --report report.json --artifacts DIR --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用。
"""
import argparse
import csv
import hashlib
import json
import os
import sys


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


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def artifact_metric(path, metric):
    """从真实产物文件重抽指标：csv_rows / json_scalar:<key> / json_len:<key>。"""
    if not os.path.isfile(path):
        return None, 'artifact_missing'
    try:
        if metric == 'csv_rows':
            with open(path, encoding='utf-8-sig', newline='') as fh:
                rd = csv.reader(fh)
                next(rd, None)
                return sum(1 for _ in rd), None
        if metric.startswith('json_scalar:') or metric.startswith('json_len:'):
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
            key = metric.split(':', 1)[1]
            cur = doc
            for part in key.split('.'):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    return None, f'json_key_absent:{key}'
            if metric.startswith('json_len:'):
                return len(cur), None
            return cur, None
        if metric == 'sha256':
            return sha256_file(path), None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, csv.Error) as e:
        return None, str(e)
    return None, f'metric_unknown:{metric}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', required=True)
    ap.add_argument('--exec', dest='exec_path', required=True)
    ap.add_argument('--report', required=True)
    ap.add_argument('--artifacts', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        plan = strict_load(args.plan)
        ex = strict_load(args.exec_path)
        rp = strict_load(args.report)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    planned = plan.get('steps') or []
    executed = ex.get('steps') or []
    if not planned and not executed:
        print('EMPTY_INPUT: 计划与执行记录均空，无对账对象')
        return 1

    issues = []
    recovery = []
    rec_rows = []

    plan_ids = {}
    for p in planned:
        pid = str(p.get('step_id', ''))
        if pid in plan_ids:
            issues.append(f'plan_step_duplicate:{pid}')
        plan_ids[pid] = p
    exec_ids = {}
    for e in executed:
        eid = str(e.get('step_id', ''))
        if eid in exec_ids:
            issues.append(f'exec_step_duplicate:{eid}')
        exec_ids[eid] = e

    # R1 计划-执行双向覆盖：计划步骤须有执行记录（或显式 gap），执行步骤须在计划内
    gaps = {str(g.get('step_id', '')) for g in (ex.get('gaps') or [])}
    for pid in sorted(plan_ids):
        if pid not in exec_ids and pid not in gaps:
            issues.append(f'planned_step_not_executed:{pid}（未执行也未登记 gap）')
    for eid in sorted(exec_ids):
        if eid not in plan_ids:
            issues.append(f'unplanned_step_executed:{eid}')

    # R2 报告数字回填复算：每个 metric 从真实产物文件重抽
    backfill = rp.get('metrics') or []
    if not backfill:
        issues.append('report_metrics_missing（报告无数字回填登记）')
    for bf in sorted(backfill, key=lambda b: str(b.get('name'))):
        name = str(bf.get('name', ''))
        rel = str(bf.get('artifact', ''))
        metric = str(bf.get('metric', ''))
        reported = bf.get('value')
        path = os.path.join(args.artifacts, rel)
        calc, err = artifact_metric(path, metric)
        if err:
            issues.append(f'backfill_artifact_unusable:{name}:{rel}:{err}')
            rec_rows.append([name, rel, reported, None, 'UNUSABLE'])
            continue
        if isinstance(reported, (int, float)) and isinstance(calc, (int, float)):
            ok = abs(reported - calc) <= max(abs(calc), 1.0) * 1e-9
        else:
            ok = str(reported) == str(calc)
        if not ok:
            issues.append(f'report_number_not_recomputable:{name}:reported={reported},recount={calc}')
        rec_rows.append([name, rel, reported, calc, 'match' if ok else 'MISMATCH'])

    # R3 单步重跑确定性：rerun 记录前后 digest 必须一致（或差异显式登记）
    reruns = ex.get('reruns') or []
    for rr in sorted(reruns, key=lambda r: (str(r.get('step_id')), str(r.get('artifact')))):
        sid = str(rr.get('step_id', ''))
        rel = str(rr.get('artifact', ''))
        if sid not in exec_ids:
            issues.append(f'rerun_step_unknown:{sid}')
        path = os.path.join(args.artifacts, rel)
        if not os.path.isfile(path):
            issues.append(f'rerun_artifact_missing:{sid}:{rel}')
            continue
        now = sha256_file(path)
        before = str(rr.get('digest_before', ''))
        after = str(rr.get('digest_after', ''))
        if not before or not after:
            issues.append(f'rerun_digest_missing:{sid}:{rel}')
            continue
        if before != after and not rr.get('diff_registered'):
            issues.append(f'rerun_nondeterministic:{sid}:{rel}（重跑产物变化且未登记差异）')
        if after != now:
            issues.append(f'rerun_digest_stale:{sid}:{rel}（登记的重跑后 digest≠当前产物）')
        rec_rows.append([f'rerun:{sid}', rel, after[:16], now[:16],
                         'match' if after == now else 'MISMATCH'])

    # R4 产物清单逐文件核验：存在性 + digest
    inventory = ex.get('artifacts') or []
    if not inventory:
        issues.append('artifact_inventory_missing（中间产物未留痕）')
    for it in sorted(inventory, key=lambda i: str(i.get('path'))):
        rel = str(it.get('path', ''))
        path = os.path.join(args.artifacts, rel)
        if not os.path.isfile(path):
            issues.append(f'artifact_missing:{rel}')
            continue
        dg_rep = str(it.get('sha256', ''))
        dg_act = sha256_file(path)
        if not dg_rep:
            issues.append(f'artifact_digest_missing:{rel}')
        elif dg_rep != dg_act:
            issues.append(f'artifact_digest_mismatch:{rel}')
        rec_rows.append([f'artifact:{rel}', '', dg_rep[:16], dg_act[:16],
                         'match' if dg_rep == dg_act else 'MISMATCH'])

    # R5 run_log 全覆盖：每个执行步骤须有日志条目（命令+输出摘要）
    log_entries = ex.get('run_log') or []
    logged = {str(l.get('step_id', '')) for l in log_entries}
    for eid in sorted(exec_ids):
        if eid not in logged:
            issues.append(f'run_log_missing:{eid}')
    for l in log_entries:
        if not str(l.get('command', '')).strip() or not str(l.get('output_summary', '')).strip():
            issues.append(f'run_log_incomplete:{l.get("step_id")}')

    # R6 status 诚实性：success 要求无 FAIL 且无未登记 gap；partial 须列明未完成
    status = rp.get('status')
    n_fail = sum(1 for r in rec_rows if r[4] == 'MISMATCH')
    if status == 'success':
        if n_fail or issues:
            issues.append(f'status_dishonest:success_with_{n_fail}_mismatches_and_{len(issues)}_issues')
        if gaps:
            issues.append('status_success_with_gaps（有 gap 不得宣称 success）')
    elif status == 'partial':
        if not (ex.get('gaps') or rp.get('gaps')):
            issues.append('partial_without_gap_list（partial 须列明未完成项）')
    elif status not in ('failed',):
        issues.append(f'status_unknown:{status}')

    # R7 四问验收登记：立得住/连得上/改得动/查得清 每问须有证据指针
    four = rp.get('four_questions') or {}
    for q in ('verifiable', 'chain_closed', 'rerunnable', 'traceable'):
        ev = four.get(q)
        if not ev or not str(ev.get('evidence', '')).strip():
            issues.append(f'four_question_unanswered:{q}')

    # R8 不确定性登记：有 failed/unverifiable 步骤时报告须有对应说明
    n_failed = sum(1 for e in executed if e.get('status') == 'failed')
    unc = rp.get('uncertainty_notes') or []
    if n_failed and not unc:
        issues.append('failed_steps_without_uncertainty（失败步骤无不确定性说明）')

    write_csv(os.path.join(args.out, 'chain_reconciliation.csv'),
              ['item', 'artifact', 'reported', 'recount', 'verdict'], rec_rows)
    n_match = sum(1 for r in rec_rows if r[4] == 'match')
    summary = {
        'planned_steps': len(plan_ids), 'executed_steps': len(exec_ids),
        'reconcile_rows': len(rec_rows), 'reconcile_matched': n_match,
        'reruns_checked': len(reruns), 'artifacts_checked': len(inventory),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'chain_reconcile_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"plan={len(plan_ids)} exec={len(exec_ids)} checks={len(rec_rows)} matched={n_match} "
          f"reruns={len(reruns)} artifacts={len(inventory)} blocking={len(issues)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
