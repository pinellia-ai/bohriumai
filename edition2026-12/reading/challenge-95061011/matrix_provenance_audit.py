#!/usr/bin/env python3
"""matrix_provenance_audit.py — 比较矩阵逐格回链与字段口径审计（M1-M8）。

本题专属（修订 v2：Build a common-field comparison matrix with exact
source_document_id and paragraph_id；四问之「对得齐/填得准/查得回」）。
核心纪律：不信任自报 matrix——每格 (source_document_id, paragraph_id) 必须
在**真实语料文档**中命中，quote 须为该段逐字子串，value 须真实出现在该段
（数值/词面），unit/dataset/metric 口径随值记录且与字段 schema 一致；
未报告不得填假值（0/均值冒充），单篇摘要不满足多文档比较（≥2 篇才有效）。
纯 Python3 标准库，确定性输出（集合遍历 sorted）。

用法:
  python3 matrix_provenance_audit.py --workorder comparison-workorder.json \
      --corpus corpus.json --schema field_schema.json --matrix matrix.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

NUM_RE = re.compile(r'-?\d+(?:\.\d+)?')
UNREPORTED = ('未报告', 'not_reported', 'nr', 'n/a', 'unreported')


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


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workorder', required=True)
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--schema', required=True)
    ap.add_argument('--matrix', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        wo = strict_load(args.workorder)
        corpus = strict_load(args.corpus)
        schema = strict_load(args.schema)
        mx = strict_load(args.matrix)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    documents = corpus.get('documents') or []
    cells = mx.get('cells') or []
    fields = schema.get('fields') or []
    if not documents or not cells:
        print('EMPTY_INPUT: 须落最小产物（blocked + EMPTY_INPUT + 输入哈希 + 零值 evidence），不虚报成功')
        empty_summary = {'status': 'blocked',
                         'blocking_issues': ['EMPTY_INPUT:no_audit_objects'],
                         'recovery_notes': [], 'artifacts': {},
                         'sources': {},
                         'evidence': {'cells_checked': 0, 'cells_matched': 0, 'unreported_registered': 0, 'fields_in_schema': 0, 'blocking_n': 1, 'recovery_n': 0}}
        _hash_map = {a: (_sha256(getattr(args, a)) if getattr(args, a) and os.path.isfile(getattr(args, a)) else None)
                     for a in ['workorder', 'corpus', 'schema', 'matrix']}
        empty_summary['sources'] = {
            ('input_%s_sha256' % k): v for k, v in sorted(_hash_map.items())}
        with open(os.path.join(args.out, 'matrix_provenance_summary.json'), 'w', encoding='utf-8') as fh:
            json.dump(empty_summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
        return 1

    issues = []
    recovery = []
    rec_rows = []

    # 语料索引：(document_id, paragraph_id) → 段落文本
    para_index = {}
    doc_ids = set()
    for doc in documents:
        did = str(doc.get('document_id', ''))
        doc_ids.add(did)
        for para in (doc.get('paragraphs') or []):
            pid = str(para.get('paragraph_id', ''))
            key = (did, pid)
            if key in para_index:
                issues.append(f'corpus_paragraph_duplicate:{did}/{pid}')
            para_index[key] = str(para.get('text', ''))

    field_index = {str(f.get('field_id', '')): f for f in fields}
    if not fields:
        issues.append('field_schema_empty（字段表须先于抽取，全表共用口径）')

    # M1 多文档硬约束：单篇摘要不满足多文档比较（修订 v2）
    cited_docs = {str(c.get('source_document_id', '')) for c in cells}
    if len(cited_docs & doc_ids) < 2:
        issues.append(f'single_document_not_comparison:cited={sorted(cited_docs & doc_ids)}'
                      f'（修订 v2：单篇摘要不满足多文档比较）')
    # 工单指定论文集须全覆盖
    required_docs = {str(d) for d in (wo.get('document_ids') or [])}
    for d in sorted(required_docs - cited_docs):
        issues.append(f'required_document_missing:{d}（工单指定论文未进入矩阵）')

    seen_cells = set()
    for c in sorted(cells, key=lambda x: (str(x.get('source_document_id')),
                                          str(x.get('field_id')), str(x.get('paragraph_id')))):
        did = str(c.get('source_document_id', ''))
        fid = str(c.get('field_id', ''))
        pid = str(c.get('paragraph_id', ''))
        ck = (did, fid, pid)
        # M2 格唯一性（同篇同字段同段重复登记）
        if ck in seen_cells:
            issues.append(f'cell_duplicate:{did}/{fid}/{pid}')
        seen_cells.add(ck)

        # M3 exact source_document_id + paragraph_id 命中真实语料
        if did not in doc_ids:
            issues.append(f'document_unknown:{did}（幻影文档）')
            rec_rows.append([did, fid, pid, 'doc_unknown', '', 'MISMATCH'])
            continue
        if (did, pid) not in para_index:
            issues.append(f'paragraph_unknown:{did}/{pid}（幻影段落定位）')
            rec_rows.append([did, fid, pid, 'para_unknown', '', 'MISMATCH'])
            continue
        para_text = para_index[(did, pid)]

        # M4 字段在 schema（对得齐：全表共用字段定义）
        if fid not in field_index:
            issues.append(f'field_not_in_schema:{fid}（各写各的字段，未落统一定义）')
            continue
        fdef = field_index[fid]

        value = c.get('value')
        quote = str(c.get('quote', ''))
        verdict = 'match'

        # M5 未报告不得填假值
        is_unreported = str(value).strip().lower() in UNREPORTED or c.get('unreported') is True
        if is_unreported:
            if not c.get('unreported_reason') and str(value).strip().lower() not in UNREPORTED:
                issues.append(f'unreported_flag_without_reason:{did}/{fid}')
            rec_rows.append([did, fid, pid, 'unreported', '', 'REGISTERED'])
            continue
        if value is None or str(value).strip() == '':
            issues.append(f'cell_value_empty:{did}/{fid}/{pid}（空值须标未报告，不填假值）')
            continue

        # M6 quote 逐字回链（查得回）
        if not quote:
            issues.append(f'cell_quote_missing:{did}/{fid}/{pid}')
            verdict = 'MISMATCH'
        elif norm_ws(quote) not in norm_ws(para_text):
            issues.append(f'quote_not_verbatim:{did}/{fid}/{pid}（引文非该段逐字）')
            verdict = 'MISMATCH'

        # M7 value 真实出现在该段（填得准：取值来自标注论文的那一段）
        sval = str(value).strip()
        if sval not in para_text:
            # 数值容差：段内数值与登记值相对误差≤1e-6 视为同值（格式化差异）
            nums = [float(x) for x in NUM_RE.findall(para_text)]
            vnum = None
            try:
                vnum = float(sval)
            except ValueError:
                pass
            hit = vnum is not None and any(
                abs(vnum - n) <= max(abs(n), 1e-9) * 1e-6 for n in nums)
            if not hit:
                issues.append(f'value_not_in_paragraph:{did}/{fid}/{pid}:{sval}'
                              f'（取值不来自标注段落——张冠李戴/编造）')
                verdict = 'MISMATCH'

        # M8 口径随值记录：unit/dataset/metric 按 schema 要求
        for k in ('unit', 'dataset', 'metric'):
            req = fdef.get('requires_' + k)
            if req and not str(c.get(k, '')).strip():
                issues.append(f'cell_{k}_missing:{did}/{fid}/{pid}（口径须随值记录）')
                verdict = 'MISMATCH'
        allowed_units = fdef.get('allowed_units')
        if allowed_units and c.get('unit') and str(c['unit']) not in [str(u) for u in allowed_units]:
            issues.append(f'cell_unit_not_allowed:{did}/{fid}:{c["unit"]}∉{allowed_units}')
            verdict = 'MISMATCH'
        rec_rows.append([did, fid, pid, sval, c.get('unit', ''), verdict])

    # 字段覆盖：工单要求的比较维度须有格（漏维度检出）
    required_fields = {str(f) for f in (wo.get('required_field_ids') or [])}
    cited_fields = {str(c.get('field_id', '')) for c in cells}
    for f in sorted(required_fields - cited_fields):
        issues.append(f'required_field_missing:{f}（工单比较维度未覆盖）')

    write_csv(os.path.join(args.out, 'matrix_provenance.csv'),
              ['document_id', 'field_id', 'paragraph_id', 'value', 'unit', 'verdict'], rec_rows)
    n_match = sum(1 for r in rec_rows if r[5] == 'match')
    n_reg = sum(1 for r in rec_rows if r[5] == 'REGISTERED')
    summary = {
        'cells_checked': len(rec_rows), 'cells_matched': n_match, 'unreported_registered': n_reg,
        'documents_cited': len(cited_docs & doc_ids), 'documents_in_corpus': len(doc_ids),
        'fields_in_schema': len(fields),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    # 对账三件套：产物哈希 + 输入哈希 + 同源证据摘要（供评测独立复核，不采信自报结论）
    _prods = {}
    for _name in sorted(os.listdir(args.out)):
        _fp = os.path.join(args.out, _name)
        if _name != 'matrix_provenance_summary.json' and os.path.isfile(_fp):
            _prods[_name] = os.path.abspath(_fp)
    summary['artifacts'] = _prods
    summary['sources'] = {
        'artifacts': {k: _sha256(v) for k, v in sorted(_prods.items())},
        **{('input_%s_sha256' % os.path.splitext(os.path.basename(a))[0]):
           (_sha256(a) if a and os.path.isfile(a) else None)
           for a in (args.workorder, args.corpus, args.schema, args.matrix)},
    }
    summary['evidence'] = {
        'cells_checked': len(rec_rows), 'cells_matched': n_match,
        'match_ratio': round(n_match / len(rec_rows), 4) if rec_rows else None,
        'unreported_registered': n_reg,
        'documents_cited': len(cited_docs & doc_ids),
        'documents_in_corpus': len(doc_ids), 'fields_in_schema': len(fields),
        'blocking_n': len(issues), 'recovery_n': len(recovery),
    }
    with open(os.path.join(args.out, 'matrix_provenance_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"cells={len(rec_rows)} matched={n_match} unreported={n_reg} "
          f"docs={len(cited_docs & doc_ids)}/{len(doc_ids)} fields={len(fields)} blocking={len(issues)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
