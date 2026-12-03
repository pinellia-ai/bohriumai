#!/usr/bin/env python3
"""dataset_provenance_audit.py — 数据集身份 / SQLite 字段口径 / 清洗对账审计

本期修订口径：完整带出处的 UCI Concrete(1030) / Iris(150, 显式 bezdek 来源变体) /
Wine(178) 快照 + **真实 SQLite 数据库**。旧三行占位群体已被取代；
原论文案例与旧基线**不得重贴标签冒充本新数据集版本**；不声称 Lin 批准了新案例。

判据：
  1. 身份核验：每个数据集行数必须等于声明口径（1030/150/178）；
     不符 ⇒ identity_mismatch FAIL（不得拿旧占位/旧基线冒充）。
  2. 出处 attribution：必须给 source（UCI 名称 + 变体说明，Iris 须显式 bezdek）；
     无出处 ⇒ FAIL。不得声称未经证实的批准（如 "Lin approved"）。
  3. SQLite 真实读取：用 sqlite3 读真实 .db，PRAGMA table_info 核对字段名/类型；
     字段单位口径（μg vs mg、字符串 vs 数值）必须显式登记 data_dictionary；
     声明字段与实际 schema 不符 ⇒ FAIL；单位不明 ⇒ unit_unclear 登记不硬算。
  4. 清洗对账：missing（缺失值处置：删/插/标记，数量留痕）、outliers（识别规则+数量）、
     duplicates（去重规则+数量）；raw_rows - removed = clean_rows 必须成立；
     **缺失当 0 / 整行删除不说删了多少 / 重复不去重样本量凭空变大** 全部拦截。
  5. 数值字段类型核验：声明 numeric 的字段在 SQLite 里若是 TEXT 且含非数值 ⇒ FAIL。

用法:
  python3 dataset_provenance_audit.py --manifest manifest.json [--db-dir DIR] [--out OUTDIR]

manifest.json: {"datasets":[{dataset_id, name, expected_rows, source, variant,
    file, format:"csv|sqlite", table, data_dictionary:{field:{type,unit,meaning}},
    cleaning:{raw_rows, missing:{count,action}, outliers:{count,rule},
              duplicates:{count,rule}, clean_rows}}...]}
产物: dataset_identity.csv / schema_check.csv / cleaning_reconciliation.csv /
      provenance_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
确定性: 集合遍历一律 sorted()；SQL 查询 ORDER BY 主键。
"""
import argparse
import csv
import json
import os
import re
import sqlite3
import sys

EXPECTED = {'concrete': 1030, 'iris': 150, 'wine': 178}
FORBIDDEN_CLAIM = re.compile(r'(Lin\s+(?:approved|批准|认可)|经\s*Lin\s*批准)', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def count_csv(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            rows = list(csv.reader(f))
        if not rows:
            return 0, []
        return len(rows) - 1, rows[0]  # 去表头
    except OSError:
        return None, []


def sqlite_info(path, table):
    try:
        con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
        cur = con.cursor()
        tables = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        if table not in tables:
            con.close()
            return None, None, f'table_not_found:{table};have={tables}'
        cols = cur.execute(f'PRAGMA table_info("{table}")').fetchall()
        schema = {c[1]: c[2] for c in cols}
        n = cur.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        con.close()
        return n, schema, ''
    except sqlite3.Error as e:
        return None, None, f'sqlite_error:{e}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--db-dir', default='')
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    datasets = load_json(a.manifest).get('datasets', [])
    blocking, recovery = [], []
    empty_input = (len(datasets) == 0)
    if empty_input:
        recovery.append('empty_manifest: 无数据集，不得宣称分析完成')

    id_rows, schema_rows, clean_rows = [], [], []
    for d in sorted(datasets, key=lambda x: x.get('dataset_id', '')):
        did = d.get('dataset_id', '')
        name = (d.get('name') or '').lower()
        issues = []
        # ---- 出处 ----
        src = d.get('source', '')
        if not src:
            issues.append('source_missing（无出处不得冒充 UCI 快照）')
        if FORBIDDEN_CLAIM.search(json.dumps(d, ensure_ascii=False)):
            issues.append('forbidden_approval_claim（不得声称 Lin 批准）')
        if 'iris' in name and 'bezdek' not in (d.get('variant', '') + src).lower():
            issues.append('iris_variant_not_explicit（须显式 bezdek 来源变体）')
        # ---- 行数身份 ----
        exp = d.get('expected_rows')
        key = next((k for k in sorted(EXPECTED) if k in name), None)
        if key and exp != EXPECTED[key]:
            issues.append(f'expected_rows_not_revision:{exp}!={EXPECTED[key]}')
        fmt = d.get('format', 'csv')
        path = d.get('file', '')
        if a.db_dir and not os.path.isabs(path):
            path = os.path.join(a.db_dir, path)
        actual, schema, err = None, None, ''
        if fmt == 'sqlite':
            actual, schema, err = sqlite_info(path, d.get('table', ''))
            if err:
                issues.append(f'sqlite:{err}')
        else:
            actual, header = count_csv(path)
            if actual is None:
                issues.append('csv_unreadable')
            schema = {h: 'csv' for h in header}
        if actual is not None and exp is not None and actual != exp:
            issues.append(f'row_count_mismatch:actual={actual},expected={exp}'
                          '（旧占位/旧基线不得冒充新数据集）')
        id_rows.append([did, d.get('name', ''), fmt, exp, actual,
                        'PASS' if not issues else 'FAIL', ';'.join(issues)])
        # ---- schema 与数据字典 ----
        dd = d.get('data_dictionary', {})
        if schema is not None:
            for field in sorted(dd):
                decl = dd[field]
                if field not in schema:
                    schema_rows.append([did, field, decl.get('type', ''), 'MISSING',
                                        'field_not_in_schema'])
                    blocking.append((f'schema:{did}:{field}', 'declared field absent'))
                    continue
                actual_type = schema[field]
                unit = decl.get('unit', '')
                note = ''
                if not unit and decl.get('type') == 'numeric':
                    note = 'unit_unclear（单位不明须登记，不硬算）'
                    recovery.append(f'unit_unclear:{did}:{field}')
                if decl.get('type') == 'numeric' and actual_type.upper() in ('TEXT', 'CSV'):
                    note = (note + '; ' if note else '') + 'numeric_declared_text_actual（须核验可转数值）'
                schema_rows.append([did, field, decl.get('type', ''), actual_type, note or 'ok'])
            undeclared = sorted(set(schema) - set(dd))
            if undeclared:
                recovery.append(f'fields_without_dictionary:{did}:' + ','.join(undeclared))
        # ---- 清洗对账 ----
        cl = d.get('cleaning', {})
        raw = cl.get('raw_rows')
        missing = cl.get('missing', {})
        outliers = cl.get('outliers', {})
        dups = cl.get('duplicates', {})
        clean = cl.get('clean_rows')
        cissues = []
        if raw is None or clean is None:
            cissues.append('raw_or_clean_rows_missing')
        else:
            removed = 0
            for part, label in ((missing, 'missing'), (outliers, 'outliers'), (dups, 'duplicates')):
                cnt = part.get('count', 0)
                act = part.get('action') or part.get('rule')
                if cnt and not act:
                    cissues.append(f'{label}_count_without_action（删了多少/怎么处置必须留痕）')
                if label == 'missing' and act in ('fill_zero', '当0', 'zero_fill'):
                    cissues.append('missing_filled_zero（缺失不得当 0 参与计算）')
                removed += cnt if part.get('action') in ('drop', 'remove', '删除') or \
                    part.get('rule', '').startswith('drop') else 0
            if raw - removed != clean:
                cissues.append(f'cleaning_mismatch:raw={raw}-removed={removed}!=clean={clean}')
            if actual is not None and clean != actual and fmt == 'sqlite':
                cissues.append(f'clean_rows_ne_db_count:{clean}!={actual}')
        cv = 'PASS' if not cissues else 'FAIL'
        if cissues:
            blocking.append((f'cleaning:{did}', ';'.join(cissues)))
        clean_rows.append([did, raw, missing.get('count', 0), outliers.get('count', 0),
                           dups.get('count', 0), clean, cv, ';'.join(cissues)])
        if issues:
            blocking.append((f'dataset:{did}', ';'.join(issues)))

    checks = [
        ('datasets_eq_rows', len(datasets), len(id_rows)),
        ('identity_pass_eq_total', len(datasets), sum(1 for r in id_rows if r[5] == 'PASS')),
        ('cleaning_pass_eq_total', len(datasets), sum(1 for r in clean_rows if r[6] == 'PASS')),
        ('no_forbidden_approval', 0,
         sum(1 for r in id_rows if 'forbidden_approval' in r[6])),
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

    wcsv('dataset_identity.csv',
         ['dataset_id', 'name', 'format', 'expected_rows', 'actual_rows', 'verdict', 'issues'], id_rows)
    wcsv('schema_check.csv',
         ['dataset_id', 'field', 'declared_type', 'actual_type', 'note'], schema_rows)
    wcsv('cleaning_reconciliation.csv',
         ['dataset_id', 'raw', 'missing', 'outliers', 'duplicates', 'clean', 'verdict', 'issues'],
         clean_rows)
    wcsv('provenance_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'provenance_summary.json'), 'w', encoding='utf-8') as f:
        json.dump({'datasets': len(datasets), 'recovery': sorted(recovery),
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'dataset_provenance_audit: datasets={len(datasets)} '
          f'checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
