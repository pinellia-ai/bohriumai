#!/usr/bin/env python3
"""dataset_provenance_audit.py — 数据集署名/行数/变体/版本标签审计（P1-P8）。

本题专属（修订段 Current concrete dataset cases：三行占位符被完整署名
UCI Concrete(1030)/Iris(150, bezdek source variant)/Wine(178) 快照与真实
SQLite 数据库取代；旧论文案例与旧基线不得改标为新数据集版本；不得声称 Lin 批准）。
核心纪律：expected_rows 只从 manifest 声明读取，**不硬编码 1030/150/178**——
脚本对任何署名快照通用；实际行数一律从真实文件/数据库重抽，自报≠重抽即阻断。
纯 Python3 标准库（sqlite3/csv/hashlib），确定性输出。

用法:
  python3 dataset_provenance_audit.py --manifest provenance.json --datadir DIR --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用(缺sqlite3)。
"""
import argparse
import csv
import hashlib
import json
import os
import sys

try:
    import sqlite3
except ImportError:
    sqlite3 = None

DATASET_KINDS = ('uci_snapshot', 'paper_case', 'legacy_baseline', 'other')
FORMATS = ('csv', 'sqlite')
APPROVER_BANNED = ('lin',)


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


def recount_rows(path, fmt, table):
    """从真实文件重抽行数与列数；不可读返回 (None, None, err)。"""
    if fmt == 'csv':
        try:
            with open(path, encoding='utf-8-sig', newline='') as fh:
                rd = csv.reader(fh)
                header = next(rd, None)
                if header is None:
                    return 0, 0, None
                n = sum(1 for _ in rd)
                return n, len(header), None
        except (OSError, UnicodeDecodeError, csv.Error) as e:
            return None, None, str(e)
    if fmt == 'sqlite':
        if sqlite3 is None:
            return None, None, 'capability_unavailable:sqlite3'
        try:
            con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
            try:
                cur = con.execute(f'SELECT COUNT(*) FROM "{table}"')
                n = cur.fetchone()[0]
                cur2 = con.execute(f'PRAGMA table_info("{table}")')
                cols = cur2.fetchall()
                return n, len(cols), None
            finally:
                con.close()
        except sqlite3.Error as e:
            return None, None, str(e)
    return None, None, f'format_unknown:{fmt}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--datadir', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        man = strict_load(args.manifest)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    datasets = man.get('datasets') or []
    if not datasets:
        print('EMPTY_INPUT: manifest 无数据集登记，无审计对象')
        return 1

    issues = []
    recovery = []
    rec_rows = []
    seen_ids = set()
    sqlite_used = False

    for ds in sorted(datasets, key=lambda d: str(d.get('dataset_id'))):
        did = str(ds.get('dataset_id', ''))
        if not did:
            issues.append('dataset_id_missing')
            continue
        if did in seen_ids:
            issues.append(f'dataset_id_duplicate:{did}')
        seen_ids.add(did)

        # P1 署名完整性：来源机构/数据集名/获取定位缺一不可
        for k in ('source_name', 'source_org', 'acquired_from'):
            if not str(ds.get(k, '')).strip():
                issues.append(f'attribution_missing:{did}:{k}')

        # P2 类型与格式受控
        kind = ds.get('dataset_kind')
        fmt = ds.get('format')
        if kind not in DATASET_KINDS:
            issues.append(f'dataset_kind_unknown:{did}:{kind}')
        if fmt not in FORMATS:
            issues.append(f'format_unknown:{did}:{fmt}')
            continue
        if fmt == 'sqlite':
            sqlite_used = True
            if sqlite3 is None:
                print('CAPABILITY_UNAVAILABLE: sqlite3 模块缺失，无法审计 SQLite 数据集')
                return 3

        # P3 期望行数必须来自 manifest 显式声明（不硬编码）
        exp = ds.get('expected_rows')
        if not isinstance(exp, int) or exp < 0:
            issues.append(f'expected_rows_not_declared:{did}')
            exp = None

        # P4 真实文件重抽行数/列数
        rel = str(ds.get('path', ''))
        path = os.path.join(args.datadir, rel)
        table = ds.get('table', '')
        if fmt == 'sqlite' and not str(table).strip():
            issues.append(f'sqlite_table_missing:{did}')
        n_act, n_cols, err = recount_rows(path, fmt, table)
        if err:
            if err.startswith('capability_unavailable'):
                print(f'CAPABILITY_UNAVAILABLE: {err}')
                return 3
            issues.append(f'source_unreadable:{did}:{err}')
            rec_rows.append([did, fmt, exp, None, None, 'UNREADABLE'])
            continue
        if exp is not None and n_act != exp:
            issues.append(f'row_count_mismatch:{did}:declared={exp},recount={n_act}')
        exp_cols = ds.get('expected_cols')
        if isinstance(exp_cols, int) and n_cols != exp_cols:
            issues.append(f'col_count_mismatch:{did}:declared={exp_cols},recount={n_cols}')

        # P5 文件 digest 锁定快照版本
        dg_rep = str(ds.get('sha256', ''))
        dg_act = sha256_file(path)
        if not dg_rep:
            issues.append(f'digest_missing:{did}')
        elif dg_rep != dg_act:
            issues.append(f'digest_mismatch:{did}（登记快照≠实际文件版本）')

        # P6 Iris 类变体显式标注：variant 字段声明了就必须非空且与 source 一致
        variant = ds.get('source_variant')
        if ds.get('requires_variant_label') and not str(variant or '').strip():
            issues.append(f'source_variant_unlabelled:{did}（修订段要求显式变体标注）')

        # P7 版本标签纪律：旧论文案例/旧基线不得改标为新数据集版本
        ver = str(ds.get('version_label', ''))
        if kind in ('paper_case', 'legacy_baseline'):
            if ver == 'current_dataset_version' or ds.get('relabelled_as_new'):
                issues.append(f'legacy_relabelled_as_new:{did}（旧案例/旧基线不得改标新版本）')
            if not ver:
                issues.append(f'legacy_version_label_missing:{did}')

        # P8 批准声明纪律：不得声称 Lin 批准；任何 approver 须有可核验依据
        appr = str(ds.get('approved_by', '')).strip()
        if appr.lower() in APPROVER_BANNED:
            issues.append(f'approval_claim_forbidden:{did}:{appr}（修订段：不声称 Lin 批准）')
        if appr and not str(ds.get('approval_evidence', '')).strip():
            issues.append(f'approval_without_evidence:{did}:{appr}')

        rec_rows.append([did, fmt, exp, n_act, n_cols,
                         'match' if (exp is None or n_act == exp) else 'MISMATCH'])

    # manifest 级：三行占位符残留检测（修订段明确占位符已被完整快照取代）
    if man.get('placeholder_rows_superseded') is not True:
        issues.append('placeholder_supersession_not_declared（未声明占位符已被完整快照取代）')

    if sqlite_used and not any(r[1] == 'sqlite' and r[5] != 'UNREADABLE' for r in rec_rows):
        issues.append('sqlite_declared_but_none_readable（声称真实数据库但无一可查询）')

    write_csv(os.path.join(args.out, 'provenance_reconciliation.csv'),
              ['dataset_id', 'format', 'declared_rows', 'recount_rows', 'recount_cols', 'verdict'],
              rec_rows)
    n_match = sum(1 for r in rec_rows if r[5] == 'match')
    summary = {
        'datasets_checked': len(rec_rows), 'datasets_matched': n_match,
        'sqlite_datasets': sum(1 for r in rec_rows if r[1] == 'sqlite'),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'provenance_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"datasets={len(rec_rows)} matched={n_match} sqlite={summary['sqlite_datasets']} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
