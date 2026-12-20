#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""table_gap_audit.py — 原表对账与缺口审计（T1–T6 + G1–G4）。本题专属。

修订 v2 硬口径：
  必做对象 = 每例 1 张原图片 + **全部原表**；未给像素的其他图注**明确列缺口，不能构造**。

核心设计（吸取 agent-6aefb2fd 教训）：原表行数/列数/单元格值一律**从真实源文件独立重抽**，
不自报对自报。支持 CSV/TSV 与 Markdown 管道表；xlsx 等二进制表无解析能力时如实 recovery，
不虚构行数。

输入：
  --workorder workorder.json  {"case_id":..., "required_image":"fig.png",
                               "required_tables":[{"table_id":"Table 1","file":"table1.csv"},...],
                               "caption_figure_refs":["Fig. 2b","Fig. 3"],
                               "provided_images":["fig.png"]}
  --tables-dir  原表真实文件目录
  --extracted   extracted.json  自报提取 {"tables":[{"table_id","file","rows_extracted",
                "cols_extracted","cells":[{"r","c","value"}]}], "image_series":[...],
                "gaps":[{"figure_ref","reason","constructed":false}]}
  --image-meta  image_meta.json（必做图片真实可读核验）
产物：table_reconciliation.csv + table_gap_summary.json
退出码：0 全 PASS；1 有阻断或空输入；2 输入不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

TOL = 1e-6
GAP_REASONS = ('pixels_not_provided', 'not_in_scope', 'unreadable', 'missing_file')


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=lambda x: (_ for _ in ()).throw(
            ValueError('NaN/Infinity not allowed: %s' % x)))


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def parse_table_file(path):
    """独立重抽真实表：返回 (rows, cols, grid, kind, err)。grid[r][c] 为单元格文本。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.csv', '.tsv', '.txt'):
        delim = '\t' if ext == '.tsv' else ','
        try:
            with open(path, encoding='utf-8-sig', newline='') as fh:
                sample = fh.read(4096)
                fh.seek(0)
                if ext == '.txt':
                    delim = '\t' if '\t' in sample.split('\n')[0] else ','
                grid = [row for row in csv.reader(fh, delimiter=delim)]
            grid = [r for r in grid if any(norm_ws(c) for c in r)]
            if not grid:
                return 0, 0, [], 'csv', 'empty_table'
            cols = max(len(r) for r in grid)
            return len(grid), cols, grid, 'csv', None
        except Exception as e:
            return 0, 0, [], 'csv', str(e)
    if ext in ('.md', '.markdown'):
        try:
            lines = [l.strip() for l in open(path, encoding='utf-8') if l.strip()]
            grid = []
            for l in lines:
                if not l.startswith('|'):
                    continue
                cells = [norm_ws(c) for c in l.strip('|').split('|')]
                if all(re.fullmatch(r':?-{3,}:?', c) for c in cells if c):
                    continue  # 分隔行
                grid.append(cells)
            if not grid:
                return 0, 0, [], 'markdown', 'no_pipe_rows'
            cols = max(len(r) for r in grid)
            return len(grid), cols, grid, 'markdown', None
        except Exception as e:
            return 0, 0, [], 'markdown', str(e)
    return 0, 0, [], ext.lstrip('.'), 'unsupported_format_needs_human_or_tool'


def num_eq(a, b):
    try:
        fa, fb = float(a), float(b)
        return abs(fa - fb) <= max(abs(fa), abs(fb), 1e-9) * TOL
    except Exception:
        return norm_ws(a) == norm_ws(b)



def _sha256(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workorder', required=True)
    ap.add_argument('--tables-dir', required=True)
    ap.add_argument('--extracted', required=True)
    ap.add_argument('--image-meta', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()

    for p in (a.workorder, a.extracted, a.image_meta):
        if not os.path.isfile(p):
            print('[FATAL] 输入文件缺失: %s' % p)
            return 2
    if not os.path.isdir(a.tables_dir):
        print('[FATAL] 原表目录不存在: %s' % a.tables_dir)
        return 2
    try:
        wo = load_json(a.workorder)
        ext = load_json(a.extracted)
        meta = load_json(a.image_meta)
    except Exception as e:
        print('[FATAL] JSON 不可用: %s' % e)
        return 2

    issues = []
    recovery = []
    rows = []

    req_tables = wo.get('required_tables') or []
    req_image = wo.get('required_image')
    ext_tables = ext.get('tables') or []
    gaps = ext.get('gaps') or []

    if not req_tables and not req_image:
        print('status_hint=empty_input 工单无必做对象，空输入不判 PASS')
        return 1

    # ---- T1 必做对象全覆盖（1 图 + 全部原表） ----
    images = meta.get('images') or []
    readable = {m['file'] for m in images if m.get('readable')}
    if req_image:
        if req_image not in readable:
            issues.append('required_image_unreadable_or_missing:%s' % req_image)
    ext_by_id = {}
    for t in ext_tables:
        tid = t.get('table_id')
        if tid in ext_by_id:
            issues.append('table_duplicate_extraction:%s' % tid)
        ext_by_id[tid] = t
    req_ids = set()
    for rt in req_tables:
        tid = rt.get('table_id')
        req_ids.add(tid)
        if tid not in ext_by_id:
            issues.append('required_table_not_extracted:%s（全部原表必做）' % tid)
    for tid in sorted(ext_by_id):
        if tid not in req_ids:
            issues.append('extracted_table_not_required:%s（不得替组织方增补必做对象）' % tid)

    # ---- T2–T4 逐表独立重抽对账 ----
    cells_checked = cells_matched = 0
    for rt in req_tables:
        tid = rt.get('table_id')
        fname = rt.get('file')
        t = ext_by_id.get(tid)
        if t is None:
            continue
        src = os.path.join(a.tables_dir, fname) if fname else None
        if not src or not os.path.isfile(src):
            issues.append('table_source_missing:%s:%s' % (tid, fname))
            continue
        real_rows, real_cols, grid, kind, err = parse_table_file(src)
        if err:
            if err == 'unsupported_format_needs_human_or_tool':
                recovery.append('table_format_unsupported:%s:%s（须人工或声明工具核验，不虚构行数）' % (tid, kind))
                continue
            issues.append('table_source_unparseable:%s:%s' % (tid, err))
            continue
        rep_rows = t.get('rows_extracted')
        rep_cols = t.get('cols_extracted')
        if rep_rows is not None and rep_rows != real_rows:
            issues.append('table_row_count_mismatch:%s:reported=%s,recount=%s' % (tid, rep_rows, real_rows))
        if rep_cols is not None and rep_cols != real_cols:
            issues.append('table_col_count_mismatch:%s:reported=%s,recount=%s' % (tid, rep_cols, real_cols))
        # 单元格值必须在真实源格（按 r/c 定位，1-based）
        for cell in t.get('cells') or []:
            cells_checked += 1
            r, c = cell.get('r'), cell.get('c')
            val = cell.get('value')
            if not isinstance(r, int) or not isinstance(c, int) or r < 1 or c < 1:
                issues.append('table_cell_coord_invalid:%s:(%s,%s)' % (tid, r, c))
                continue
            if r > len(grid) or c > len(grid[r - 1]):
                issues.append('table_cell_out_of_range:%s:(%s,%s)real=%dx%d' % (tid, r, c, real_rows, real_cols))
                continue
            src_val = grid[r - 1][c - 1]
            if not num_eq(val, src_val):
                issues.append('table_cell_value_not_in_source:%s:(%s,%s):reported=%s,source=%s' % (tid, r, c, val, src_val))
                continue
            cells_matched += 1
            rows.append({'table_id': tid, 'r': r, 'c': c, 'reported': val,
                         'source': src_val, 'verdict': 'matched'})
        # 提取行数不得少于真实行数（漏行即不完整）——以 cells 覆盖行计
        covered_rows = {cell.get('r') for cell in t.get('cells') or []
                        if isinstance(cell.get('r'), int)}
        if t.get('cells') and len(covered_rows) < real_rows:
            missing = sorted(set(range(1, real_rows + 1)) - covered_rows)
            issues.append('table_rows_missing:%s:rows=%s' % (tid, missing))

    # ---- G1–G4 缺口登记（未给像素的图注：列缺口，不构造） ----
    # provided 集合按图注引用口径（figure_ref）：workorder 须声明 provided_figure_refs
    # （图号↔像素文件映射）；仅给文件名而无图号映射时如实 recovery，不臆断对应关系。
    provided = set(wo.get('provided_figure_refs') or [])
    refs = wo.get('caption_figure_refs') or []
    if refs and not wo.get('provided_figure_refs'):
        recovery.append('provided_figure_refs_not_declared（图号↔像素映射缺失，'
                        '缺口判定需人工核对，不臆断）')
    gap_by_ref = {}
    for g in gaps:
        ref = g.get('figure_ref')
        gap_by_ref[ref] = g
    for ref in refs:
        if ref in provided:
            continue  # 已给像素的图是必做对象，不是缺口
        g = gap_by_ref.get(ref)
        if g is None:
            issues.append('caption_figure_gap_not_registered:%s（未给像素必须列缺口）' % ref)
            continue
        if g.get('constructed'):
            issues.append('gap_figure_constructed:%s（未给像素禁止构造数据）' % ref)
        reason = g.get('reason')
        if reason not in GAP_REASONS:
            issues.append('gap_reason_invalid:%s:%s' % (ref, reason))
        if not norm_ws(g.get('note')):
            issues.append('gap_note_missing:%s' % ref)
    # 缺口不得混入数据系列/表
    img_series = ext.get('image_series') or []
    for s in img_series:
        ref = s.get('figure_ref')
        if ref in gap_by_ref:
            issues.append('gap_figure_has_data_series:%s:%s' % (ref, s.get('name')))
    for g in gaps:
        if g.get('constructed') and (g.get('data_csv') or g.get('points')):
            issues.append('gap_constructed_data_present:%s' % g.get('figure_ref'))

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'table_reconciliation.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['table_id', 'r', 'c', 'reported', 'source', 'verdict'])
        w.writeheader()
        w.writerows(rows)
    summary = {'required_tables': len(req_tables), 'extracted_tables': len(ext_tables),
               'cells_checked': cells_checked, 'cells_matched': cells_matched,
               'caption_refs': len(refs), 'gaps_registered': len(gaps),
               'required_image': req_image, 'image_readable': req_image in readable,
               'blocking_issues': len(issues), 'recovery': recovery, 'issues': issues}
    # ---- 对账三件套：产物绝对路径 + sources 哈希（排除 result.json 自身）----
    # Agent 组装 result.json 时直接合并这两个键；数字来自本次真实运行。
    _mine = {'table_reconciliation.csv': os.path.join(a.out, 'table_reconciliation.csv'),
             'table_gap_summary.json': os.path.join(a.out, 'table_gap_summary.json')}
    summary['artifacts'] = {k: os.path.abspath(v) for k, v in sorted(_mine.items())
                            if os.path.isfile(v)}
    summary['sources'] = {'artifacts': {k: _sha256(v)
                                        for k, v in sorted(summary['artifacts'].items())
                                        if os.path.isfile(v)},
                          'inputs': {os.path.basename(p): _sha256(p)
                                     for p in (a.workorder, a.tables_dir, a.extracted,
                                               a.image_meta)
                                     if os.path.isfile(p)}}
    _gd = {}
    for g in gaps:
        _gd[g.get('reason') or 'unknown'] = _gd.get(g.get('reason') or 'unknown', 0) + 1
    summary['evidence'] = {'required_tables': len(req_tables),
                           'extracted_tables': len(ext_tables),
                           'cells_checked': cells_checked,
                           'cells_matched': cells_matched,
                           'cell_match_ratio': (round(cells_matched / cells_checked, 4)
                                                if cells_checked else None),
                           'gaps_registered': len(gaps),
                           'gap_reason_distribution': _gd,
                           'required_image_readable': req_image in readable,
                           'blocking_issues': len(issues)}
    with open(os.path.join(a.out, 'table_gap_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    for iss in issues:
        print('BLOCK %s' % iss)
    print('tables=%d/%d cells=%d matched=%d gaps=%d/%d image_ok=%s blocking=%d' % (
        len(ext_tables), len(req_tables), cells_checked, cells_matched,
        len(gaps), len([r for r in refs if r not in provided]),
        req_image in readable, len(issues)))
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())