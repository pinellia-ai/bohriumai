#!/usr/bin/env python3
"""batch_ops_audit.py — 批量整理操作日志 / 幂等重跑 / 回滚验证 / 失败续跑审计

题面三问之二「命名、去重、移动的操作是否留下可回滚的记录」与之三
「换一批同类文件重跑是否得到一致结果」的可执行判据。
拦截题面点名误判：改名和去重不可逆，同名不同版本直接覆盖或删除，事后无法定位原文件。

核心纪律：
  * 每条操作 {op_id, kind: move|rename|archive|tag|meta, src, dst, sha256_before,
    sha256_after, reversible, inverse} —— 无哈希前后对照的操作 ⇒ FAIL。
  * **delete 一律禁止**：去重只能 archive（归档保留），出现 kind=delete ⇒ FAIL。
  * 覆盖检测：dst 已存在且 sha256_before(dst) != sha256_before(src) 而操作未登记
    conflict ⇒ overwrite_without_conflict FAIL（同名不同版本不得静默覆盖）。
  * 幂等：重跑同一批次，第二次操作日志必须全部 no_op（src==dst 或已存在且哈希一致），
    出现重复 move/rename ⇒ idempotency FAIL。
  * 回滚验证：对每条 reversible 操作执行 inverse 后，文件哈希必须回到 sha256_before；
    脚本在 --sandbox 目录真实执行 move/rename/archive 并回滚，逐条核验。
  * 失败续跑：failed/skipped 项必须登记原因与恢复方式，续跑时只处理未完成项。

用法:
  python3 batch_ops_audit.py --ops ops.json [--ops-rerun ops_rerun.json] \
      [--sandbox DIR] [--out OUTDIR]

ops.json: {"batch_id", "operations":[{op_id, kind, src, dst, sha256_before, sha256_after,
    reversible, inverse:{kind,src,dst}, conflict:bool, status:"done|failed|skipped|no_op",
    reason, recovery}...], "failed_items":[{path, reason, recovery}...]}

产物: ops_audit.csv / rollback_verify.csv / idempotency.csv / failed_items.csv /
      ops_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用（sandbox 不可写）
确定性: 集合遍历一律 sorted()；op 按 op_id 排序执行。
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import sys

KINDS = ('move', 'rename', 'archive', 'tag', 'meta', 'no_op')  # 有序元组
FILE_OPS = ('move', 'rename', 'archive')


def sha256_of(path):
    h = hashlib.sha256()
    try:
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ops', required=True)
    ap.add_argument('--ops-rerun', default='')
    ap.add_argument('--sandbox', default='')
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    data = load_json(a.ops)
    ops = data.get('operations', [])
    failed_items = data.get('failed_items', [])
    blocking, recovery = [], []
    empty_input = (len(ops) == 0)
    if empty_input:
        recovery.append('empty_ops: 0 条操作，不得宣称批量整理完成')

    # ---------- 1. 操作日志结构审计 ----------
    op_rows = []
    ids = [o.get('op_id', '') for o in ops]
    dup_ids = sorted({i for i in ids if i and ids.count(i) > 1})
    if dup_ids:
        blocking.append(('duplicate_op_id', ','.join(dup_ids)))
    dst_seen = {}
    n_delete = 0
    for o in sorted(ops, key=lambda x: x.get('op_id', '')):
        oid = o.get('op_id', '')
        kind = o.get('kind', '')
        issues = []
        if kind == 'delete':
            issues.append('delete_forbidden（去重只能 archive）')
            n_delete += 1
        elif kind not in KINDS:
            issues.append(f'kind_invalid:{kind}')
        src, dst = o.get('src', ''), o.get('dst', '')
        if kind in FILE_OPS:
            if not src or not dst:
                issues.append('src_or_dst_missing')
            if not o.get('sha256_before'):
                issues.append('sha256_before_missing')
            if not o.get('sha256_after'):
                issues.append('sha256_after_missing')
            if o.get('sha256_before') and o.get('sha256_after') and \
               o['sha256_before'] != o['sha256_after']:
                issues.append('content_changed_during_move（移动/改名不得改内容）')
            if not o.get('reversible') or not o.get('inverse'):
                issues.append('not_reversible（无逆操作=不可回滚）')
            # 覆盖检测
            if dst in dst_seen and dst_seen[dst] != src:
                if not o.get('conflict'):
                    issues.append('overwrite_without_conflict')
                else:
                    recovery.append(f'conflict_registered:{oid}')
            dst_seen.setdefault(dst, src)
        if kind == 'no_op':
            if src != dst and o.get('sha256_before') != o.get('sha256_after'):
                issues.append('no_op_but_changed')
        st = o.get('status', '')
        if st not in ('done', 'failed', 'skipped', 'no_op'):
            issues.append(f'status_invalid:{st}')
        if st in ('failed', 'skipped'):
            if not o.get('reason') or not o.get('recovery'):
                issues.append('failed_without_reason_or_recovery')
            else:
                recovery.append(f'{st}:{oid}')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'op:{oid}', ';'.join(issues)))
        op_rows.append([oid, kind, src, dst, st, v, ';'.join(issues)])

    # ---------- 2. 沙箱真实执行 + 回滚验证 ----------
    rb_rows = []
    if a.sandbox:
        if not os.path.isdir(a.sandbox):
            try:
                os.makedirs(a.sandbox, exist_ok=True)
            except OSError as e:
                print(f'CAPABILITY_UNAVAILABLE sandbox: {e}', file=sys.stderr)
                sys.exit(3)
        # 按 src 哈希建沙箱源文件（内容以哈希为标识，真实字节由调用方预置或此处占位）
        # 真实验证：对每条 FILE_OPS 执行 dst 写入 -> 哈希对照 -> inverse 回滚 -> 哈希对照
        for o in sorted(ops, key=lambda x: x.get('op_id', '')):
            if o.get('kind') not in FILE_OPS or o.get('status') != 'done':
                continue
            oid = o.get('op_id', '')
            src = os.path.join(a.sandbox, o.get('src', '').lstrip('/'))
            dst = os.path.join(a.sandbox, o.get('dst', '').lstrip('/'))
            inv = o.get('inverse') or {}
            issues = []
            if not os.path.isfile(src):
                issues.append('sandbox_src_missing')
                rb_rows.append([oid, 'skip', 'src_missing'])
                continue
            h0 = sha256_of(src)
            if o.get('sha256_before') and h0 != o['sha256_before']:
                issues.append('sandbox_hash_mismatch_before')
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                if o['kind'] == 'archive':
                    shutil.copy2(src, dst)   # 归档保留原件
                else:
                    shutil.move(src, dst)
                h1 = sha256_of(dst)
                if h1 != h0:
                    issues.append('hash_changed_after_op')
                if o.get('sha256_after') and h1 != o['sha256_after']:
                    issues.append('sha256_after_mismatch')
                # 回滚
                back = os.path.join(a.sandbox, inv.get('dst', o.get('src', '')).lstrip('/'))
                os.makedirs(os.path.dirname(back), exist_ok=True)
                if o['kind'] == 'archive':
                    os.remove(dst)          # 仅删除沙箱内本次归档副本
                else:
                    shutil.move(dst, back)
                h2 = sha256_of(back)
                if h2 != h0:
                    issues.append('rollback_hash_mismatch')
                if back != src:
                    issues.append('rollback_path_mismatch')
            except OSError as e:
                issues.append(f'sandbox_io_error:{e}')
            v = 'PASS' if not issues else 'FAIL'
            if issues:
                blocking.append((f'rollback:{oid}', ';'.join(issues)))
            rb_rows.append([oid, v, ';'.join(issues)])
    else:
        recovery.append('rollback_not_executed: 未提供 --sandbox，回滚仅做结构核验（inverse 存在性），'
                        '未真实执行；result.json 须注明此局限')

    # ---------- 3. 幂等重跑 ----------
    idem_rows = []
    if a.ops_rerun:
        rerun = load_json(a.ops_rerun).get('operations', [])
        first_done = {o.get('op_id'): o for o in ops if o.get('status') == 'done'}
        for o in sorted(rerun, key=lambda x: x.get('op_id', '')):
            oid = o.get('op_id', '')
            issues = []
            if oid in first_done:
                if o.get('kind') != 'no_op' and o.get('status') != 'no_op':
                    issues.append(f'rerun_repeated_op:{o.get("kind")}')
                if o.get('src') != o.get('dst') and o.get('kind') in FILE_OPS:
                    issues.append('rerun_src_ne_dst')
            else:
                # 续跑项：首轮 failed/skipped 的允许重新处理
                first = next((x for x in ops if x.get('op_id') == oid), None)
                if first is None:
                    issues.append('rerun_phantom_op')
                elif first.get('status') not in ('failed', 'skipped'):
                    issues.append('rerun_new_op_not_in_first_batch')
            v = 'PASS' if not issues else 'FAIL'
            if issues:
                blocking.append((f'idempotency:{oid}', ';'.join(issues)))
            idem_rows.append([oid, o.get('kind', ''), o.get('status', ''), v, ';'.join(issues)])
    else:
        recovery.append('idempotency_not_tested: 未提供 --ops-rerun，幂等未实测；'
                        'result.json 须注明此局限')

    # ---------- 4. 失败项登记 ----------
    fi_rows = []
    for fi in sorted(failed_items, key=lambda x: x.get('path', '')):
        issues = []
        if not fi.get('reason'):
            issues.append('reason_missing')
        if not fi.get('recovery'):
            issues.append('recovery_missing')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'failed_item:{fi.get("path")}', ';'.join(issues)))
        fi_rows.append([fi.get('path', ''), fi.get('reason', ''), fi.get('recovery', ''), v])

    # ---------- 5. 对账 ----------
    n_done = sum(1 for o in ops if o.get('status') == 'done')
    n_fail = sum(1 for o in ops if o.get('status') in ('failed', 'skipped'))
    n_noop = sum(1 for o in ops if o.get('status') == 'no_op' or o.get('kind') == 'no_op')
    checks = [
        ('ops_eq_rows', len(ops), len(op_rows)),
        ('done_plus_failed_plus_noop_le_ops', n_done + n_fail + n_noop, len(ops)),
        ('no_delete_ops', 0, n_delete),
        ('file_ops_all_reversible',
         sum(1 for o in ops if o.get('kind') in FILE_OPS),
         sum(1 for o in ops if o.get('kind') in FILE_OPS and o.get('reversible') and o.get('inverse'))),
        ('ops_pass_eq_total', len(ops), sum(1 for r in op_rows if r[5] == 'PASS')),
        ('rollback_pass_eq_executed', len(rb_rows), sum(1 for r in rb_rows if r[1] == 'PASS')),
        ('idempotency_pass_eq_rerun', len(idem_rows), sum(1 for r in idem_rows if r[3] == 'PASS')),
    ]
    rec_rows = []
    all_pass = True
    for name, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([name, exp, act, 'PASS' if ok else 'FAIL'])
    for name, detail in blocking:
        all_pass = False
        rec_rows.append([name, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    wcsv('ops_audit.csv', ['op_id', 'kind', 'src', 'dst', 'status', 'verdict', 'issues'], op_rows)
    wcsv('rollback_verify.csv', ['op_id', 'verdict', 'issues'], rb_rows)
    wcsv('idempotency.csv', ['op_id', 'kind', 'status', 'verdict', 'issues'], idem_rows)
    wcsv('failed_items.csv', ['path', 'reason', 'recovery', 'verdict'], fi_rows)
    wcsv('ops_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'ops_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump({'batch_id': data.get('batch_id', ''), 'operations': len(ops),
                   'done': n_done, 'failed_skipped': n_fail, 'no_op': n_noop,
                   'rollback_executed': len(rb_rows), 'rerun_tested': len(idem_rows),
                   'recovery': sorted(recovery),
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  fh, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'batch_ops_audit: ops={len(ops)} done={n_done} failed={n_fail} '
          f'rollback={len(rb_rows)} rerun={len(idem_rows)}; '
          f'checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT: 空操作批次', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
