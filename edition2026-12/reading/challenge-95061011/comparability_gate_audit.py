#!/usr/bin/env python3
"""comparability_gate_audit.py — 六维可比性闸门与量化综合准入审计（C1-C8）。

本题专属（修订 v2：test comparability of task, metric, units, material,
pollutant and budget BEFORE quantitative synthesis；Retain all noncomparable
and unreported conditions; do not pool unlike datasets or dyes）。
核心纪律：任何量化综合（pooled mean/合并排名/跨文档差值）必须先过六维闸门
（task/metric/units/material/pollutant/budget 逐维比对，维度值从真实矩阵格
重抽而非自报）；不可比/未报告条件全部保留登记不静默剔除；不同数据集/染料
不得合并；综合值须可从准入子集复算。纯 Python3 标准库，确定性输出。

用法:
  python3 comparability_gate_audit.py --workorder comparison-workorder.json \
      --corpus corpus.json --matrix matrix.json --comparability comparability.json \
      --synthesis synthesis.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用。
"""
import argparse
import csv
import json
import math
import os
import sys

DIMS = ('task', 'metric', 'units', 'material', 'pollutant', 'budget')
VERDICTS = ('comparable', 'noncomparable', 'unreported')
SYNTH_KINDS = ('pooled_mean', 'pooled_range', 'rank', 'delta', 'qualitative_only')

def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()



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
    try:
        v = float(str(x).strip())
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workorder', required=True)
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--matrix', required=True)
    ap.add_argument('--comparability', required=True)
    ap.add_argument('--synthesis', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        wo = strict_load(args.workorder)
        corpus = strict_load(args.corpus)
        mx = strict_load(args.matrix)
        comp = strict_load(args.comparability)
        syn = strict_load(args.synthesis)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    cells = mx.get('cells') or []
    documents = corpus.get('documents') or []
    if not cells or not documents:
        print('EMPTY_INPUT: 须落最小产物（blocked + EMPTY_INPUT + 输入哈希 + 零值 evidence），不虚报成功')
        empty_summary = {'status': 'blocked',
                         'blocking_issues': ['EMPTY_INPUT:no_audit_objects'],
                         'recovery_notes': [], 'artifacts': {},
                         'sources': {},
                         'evidence': {'pairs_checked': 0, 'pairs_matched': 0, 'comparable_pairs': 0, 'syntheses_checked': 0, 'blocking_n': 1, 'recovery_n': 0}}
        _hash_map = {a: (_sha256(getattr(args, a)) if getattr(args, a) and os.path.isfile(getattr(args, a)) else None)
                     for a in ['workorder', 'corpus', 'matrix', 'comparability', 'synthesis']}
        empty_summary['sources'] = {
            ('input_%s_sha256' % k): v for k, v in sorted(_hash_map.items())}
        with open(os.path.join(args.out, 'comparability_gate_summary.json'), 'w', encoding='utf-8') as fh:
            json.dump(empty_summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
        return 1

    issues = []
    recovery = []
    rec_rows = []

    doc_ids = sorted({str(d.get('document_id', '')) for d in documents})
    # 条件格索引：document_id → {dim_field: value}（从真实矩阵格重抽）
    cond_fields = wo.get('condition_field_map') or {}
    # 默认映射：六维各对应一个 field_id（工单可自定义）
    dim_by_doc = {}
    for c in cells:
        did = str(c.get('source_document_id', ''))
        fid = str(c.get('field_id', ''))
        for dim in DIMS:
            if fid == cond_fields.get(dim, f'cond_{dim}'):
                dim_by_doc.setdefault(did, {})[dim] = c.get('value')

    # C1 六维条件登记全覆盖：每篇文档六维都要有格（未报告须显式 unreported）
    for did in doc_ids:
        dims = dim_by_doc.get(did, {})
        for dim in DIMS:
            if dim not in dims:
                issues.append(f'condition_dim_missing:{did}/{dim}（六维条件须逐篇登记）')

    # C2 逐对可比性判定：判定须基于真实维度值重抽，非自报
    pairs = comp.get('pairs') or []
    pair_index = {}
    for p in pairs:
        a, b = str(p.get('doc_a', '')), str(p.get('doc_b', ''))
        key = tuple(sorted((a, b)))
        if key in pair_index:
            issues.append(f'pair_duplicate:{key}')
        pair_index[key] = p
    # 工单要求的比较对须全覆盖
    required_pairs = {tuple(sorted((str(x[0]), str(x[1])))) for x in (wo.get('required_pairs') or [])}
    for key in sorted(required_pairs - set(pair_index)):
        issues.append(f'required_pair_missing:{key}')

    comparable_pairs = set()
    for key in sorted(pair_index):
        a, b = key
        p = pair_index[key]
        if a not in doc_ids or b not in doc_ids:
            issues.append(f'pair_document_unknown:{key}')
            continue
        claimed = p.get('verdict')
        if claimed not in VERDICTS:
            issues.append(f'pair_verdict_unknown:{key}:{claimed}')
            continue
        da, db = dim_by_doc.get(a, {}), dim_by_doc.get(b, {})
        # 脚本重抽六维比对
        mismatch_dims, unreported_dims = [], []
        for dim in DIMS:
            va, vb = da.get(dim), db.get(dim)
            sa = str(va).strip().lower() if va is not None else ''
            sb = str(vb).strip().lower() if vb is not None else ''
            if sa in ('', '未报告', 'not_reported', 'nr', 'n/a', 'unreported') or \
               sb in ('', '未报告', 'not_reported', 'nr', 'n/a', 'unreported'):
                unreported_dims.append(dim)
            elif sa != sb:
                # units 维度数值换算不在此器（口径不同即不可比，换算须显式登记）
                mismatch_dims.append(dim)
        if unreported_dims:
            calc = 'unreported'
        elif mismatch_dims:
            calc = 'noncomparable'
        else:
            calc = 'comparable'
        if claimed != calc:
            issues.append(f'pair_verdict_not_recomputable:{key}:claimed={claimed},'
                          f'recount={calc}:mismatch={mismatch_dims},unreported={unreported_dims}')
        # C3 不可比/未报告须给具体维度与理由（说得清）
        if calc != 'comparable':
            reasons = p.get('reason_dims') or []
            expected = sorted(set(mismatch_dims + unreported_dims))
            if sorted(set(str(r) for r in reasons)) != expected:
                issues.append(f'pair_reason_dims_mismatch:{key}:claimed={sorted(set(reasons))},'
                              f'recount={expected}')
            if not str(p.get('note', '')).strip():
                issues.append(f'pair_note_missing:{key}（不可比/未报告须解释）')
        else:
            comparable_pairs.add(key)
        rec_rows.append([a, b, claimed, calc, ';'.join(mismatch_dims), ';'.join(unreported_dims),
                         'match' if claimed == calc else 'MISMATCH'])

    # C4 不可比/未报告条件全部保留（不静默剔除）：矩阵格数不得少于语料条件格
    retained = comp.get('retained_noncomparable') or []
    retained_keys = {tuple(sorted((str(x.get('doc_a', '')), str(x.get('doc_b', ''))))) for x in retained}
    nc_pairs = {k for k in pair_index if pair_index[k].get('verdict') in ('noncomparable', 'unreported')}
    for k in sorted(nc_pairs - retained_keys):
        issues.append(f'noncomparable_not_retained:{k}（不可比对须保留登记，不静默剔除）')

    # C5 量化综合准入：synthesis 每项的输入对必须全部 comparable
    syntheses = syn.get('items') or []
    for s in sorted(syntheses, key=lambda x: str(x.get('synthesis_id'))):
        sid = str(s.get('synthesis_id', ''))
        kind = s.get('kind')
        if kind not in SYNTH_KINDS:
            issues.append(f'synthesis_kind_unknown:{sid}:{kind}')
            continue
        if kind == 'qualitative_only':
            rec_rows.append([sid, '', kind, 'qualitative', '', '', 'REGISTERED'])
            continue
        members = [str(d) for d in (s.get('members') or [])]
        if len(members) < 2:
            issues.append(f'synthesis_single_member:{sid}（量化综合须≥2篇）')
            continue
        # 成员两两须 comparable（准入闸门）
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                key = tuple(sorted((members[i], members[j])))
                if key not in comparable_pairs:
                    issues.append(f'synthesis_gate_violation:{sid}:{key}'
                                  f'（不可比/未报告对进入量化综合——修订 v2 禁止）')
        # C6 不同数据集/染料不得合并（do not pool unlike datasets or dyes）
        ds_vals = {str(dim_by_doc.get(d, {}).get('material', '')) for d in members}
        poll_vals = {str(dim_by_doc.get(d, {}).get('pollutant', '')) for d in members}
        if len(ds_vals - {'', 'None'}) > 1:
            issues.append(f'synthesis_pool_unlike_material:{sid}:{sorted(ds_vals)}')
        if len(poll_vals - {'', 'None'}) > 1:
            issues.append(f'synthesis_pool_unlike_dye:{sid}:{sorted(poll_vals)}')
        # C7 综合值复算：pooled_mean/range 从准入成员的真实指标格重抽
        metric_fid = str(s.get('metric_field_id', ''))
        vals = []
        for d in members:
            for c in cells:
                if str(c.get('source_document_id')) == d and str(c.get('field_id')) == metric_fid:
                    v = to_num(c.get('value'))
                    if v is not None:
                        vals.append(v)
        rep = to_num(s.get('value'))
        if kind == 'pooled_mean':
            calc = math.fsum(vals) / len(vals) if vals else None
            if rep is None or calc is None or abs(rep - calc) > max(abs(calc), 1.0) * 1e-6:
                issues.append(f'synthesis_value_not_recomputable:{sid}:reported={rep},recount={calc}')
        elif kind == 'pooled_range':
            lo, hi = (min(vals), max(vals)) if vals else (None, None)
            rlo, rhi = to_num(s.get('low')), to_num(s.get('high'))
            if lo is None or rlo is None or rhi is None or \
               abs(rlo - lo) > max(abs(lo), 1.0) * 1e-6 or abs(rhi - hi) > max(abs(hi), 1.0) * 1e-6:
                issues.append(f'synthesis_range_not_recomputable:{sid}:reported=[{rlo},{rhi}],recount=[{lo},{hi}]')
        elif kind == 'delta':
            if len(vals) != 2:
                issues.append(f'synthesis_delta_needs_two:{sid}:n={len(vals)}')
            else:
                calc = vals[1] - vals[0]
                if rep is None or abs(rep - calc) > max(abs(calc), 1.0) * 1e-6:
                    issues.append(f'synthesis_delta_not_recomputable:{sid}:reported={rep},recount={calc}')
        elif kind == 'rank':
            order = s.get('order') or []
            calc_order = [d for _, d in sorted(zip(vals, members), reverse=True)] if len(vals) == len(members) else None
            if calc_order is None or [str(x) for x in order] != calc_order:
                issues.append(f'synthesis_rank_not_recomputable:{sid}:reported={order},recount={calc_order}')
        rec_rows.append([sid, kind, rep, len(vals), '', '', 'REGISTERED'])

    # C8 综合须声明准入依据（gate_basis 指向 comparability 判定）
    for s in syntheses:
        if s.get('kind') != 'qualitative_only' and not str(s.get('gate_basis', '')).strip():
            issues.append(f'synthesis_gate_basis_missing:{s.get("synthesis_id")}')

    write_csv(os.path.join(args.out, 'comparability_gate.csv'),
              ['doc_a', 'doc_b', 'claimed', 'recount', 'mismatch_dims', 'unreported_dims', 'verdict'],
              rec_rows)
    n_match = sum(1 for r in rec_rows if r[6] == 'match')
    summary = {
        'pairs_checked': len(pair_index), 'pairs_matched': n_match,
        'comparable_pairs': len(comparable_pairs),
        'noncomparable_retained': len(retained_keys & nc_pairs),
        'syntheses_checked': len(syntheses),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    # 对账三件套：产物哈希 + 输入哈希 + 同源证据摘要（供评测独立复核，不采信自报结论）
    _prods = {}
    for _name in sorted(os.listdir(args.out)):
        _fp = os.path.join(args.out, _name)
        if _name != 'comparability_gate_summary.json' and os.path.isfile(_fp):
            _prods[_name] = os.path.abspath(_fp)
    summary['artifacts'] = _prods
    summary['sources'] = {
        'artifacts': {k: _sha256(v) for k, v in sorted(_prods.items())},
        **{('input_%s_sha256' % os.path.splitext(os.path.basename(a))[0]):
           (_sha256(a) if a and os.path.isfile(a) else None)
           for a in (args.workorder, args.corpus, args.matrix,
                     args.comparability, args.synthesis)},
    }
    summary['evidence'] = {
        'pairs_checked': len(pair_index), 'pairs_matched': n_match,
        'comparable_pairs': len(comparable_pairs),
        'verdict_distribution': {v: sum(1 for p in pair_index.values()
                                        if (p.get('verdict') if isinstance(p, dict) else None) == v)
                                 for v in sorted(VERDICTS)},
        'noncomparable_retained': len(retained_keys & nc_pairs),
        'syntheses_checked': len(syntheses),
        'blocking_n': len(issues), 'recovery_n': len(recovery),
    }
    with open(os.path.join(args.out, 'comparability_gate_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"pairs={len(pair_index)} matched={n_match} comparable={len(comparable_pairs)} "
          f"retained={len(retained_keys & nc_pairs)}/{len(nc_pairs)} syntheses={len(syntheses)} "
          f"blocking={len(issues)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
