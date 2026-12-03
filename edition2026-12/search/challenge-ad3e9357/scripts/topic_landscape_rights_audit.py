#!/usr/bin/env python3
"""topic_landscape_rights_audit.py — 主题检索式/同主题发现/授权边界审计（T1-T8）。

本题专属（组织方修订：distinct number/topic queries；actual scientific comparison papers；
finite 6 专利语料；不绕过付费墙、不上传受限数据、不对外展示受限库原文）：
- 号码查询与主题查询须分离留档（distinct queries），检索式可解释（要素/分类号/申请人组合）；
- 同主题发现逐条给要素重合依据（引摘要原文短句），专利文献与技术文献分型；
- 对比论文（scientific comparison papers）须真实存在于语料且引文逐字；
- 授权边界：逐源许可登记+绿/黄/红分级+红源能力降级方案；受限库原文不得出现在交付物；
- 覆盖率口径：finite 语料，不得声称穷尽检索/全球覆盖。
纯 Python3 标准库，确定性输出。

用法:
  python3 topic_landscape_rights_audit.py --case case.json --search search_report.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

QUERY_KINDS = ('number', 'topic')
RECORD_TYPES = ('patent', 'literature')
LICENSE_GRADES = ('green', 'yellow', 'red')
RESTRICTED_ACTIONS = ('no_display', 'no_upload', 'metadata_only', 'escalate')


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


def words(s):
    return set(re.findall(r'[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}', str(s).lower()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--search', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        sr = strict_load(args.search)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    patents = case.get('patent_records') or []
    papers = case.get('literature_records') or []
    sources = case.get('sources') or []
    queries = sr.get('queries') or []
    landscape = sr.get('landscape') or []
    rights = sr.get('rights_register') or []
    if not queries and not landscape:
        print('EMPTY_INPUT: queries 与 landscape 均空，无审计对象')
        return 1

    issues = []
    recovery = []
    all_by_id = {}
    for r in patents:
        all_by_id[r.get('record_id')] = ('patent', r)
    for r in papers:
        all_by_id[r.get('record_id')] = ('literature', r)
    src_by_id = {s.get('source_id'): s for s in sources}

    # T1 号码/主题双查询分离留档（修订：distinct number/topic queries）
    kinds_seen = set()
    qids = set()
    for q in queries:
        qid = str(q.get('query_id', ''))
        kind = q.get('kind')
        if not qid:
            issues.append('query_id_missing')
        if qid in qids:
            issues.append(f'query_id_duplicate:{qid}')
        qids.add(qid)
        if kind not in QUERY_KINDS:
            issues.append(f'query_kind_unknown:{qid}:{kind}')
        kinds_seen.add(kind)
        expr = str(q.get('expression', ''))
        if not expr.strip():
            issues.append(f'query_expression_missing:{qid}')
        if kind == 'topic':
            # 主题检索式可解释：要素/分类号/申请人至少两类组合，或布尔+同义词
            has_class = bool(re.search(r'\b[ABCDEFGH]\d{2}[A-Z]\b', expr))
            has_bool = bool(re.search(r'\b(AND|OR|NOT)\b', expr))
            has_applicant = bool(q.get('applicant_terms'))
            has_elements = bool(q.get('tech_elements'))
            if sum([has_class, has_bool, has_applicant, has_elements]) < 2:
                issues.append(f'topic_query_not_explainable:{qid}'
                              '（主题检索式须要素/分类号/申请人/布尔至少两类组合，单词串不算）')
            if not str(q.get('intent', '')).strip():
                issues.append(f'query_intent_missing:{qid}')
        if kind == 'number':
            if not re.search(r'[A-Z]{2}\d{4,}', expr.upper()):
                issues.append(f'number_query_no_patent_number:{qid}:{expr}')
        if not str(q.get('query_date', '')).strip():
            issues.append(f'query_date_missing:{qid}（查询日期留痕）')
        if not str(q.get('source_id', '')) or q.get('source_id') not in src_by_id:
            issues.append(f'query_source_unknown:{qid}:{q.get("source_id")}')
    for k in sorted(set(QUERY_KINDS) - kinds_seen):
        issues.append(f'query_kind_absent:{k}（修订要求号码与主题双查询分离留档）')

    # T2 同主题发现：逐条要素重合依据 + 类型一致 + 引文逐字
    seen_ls = set()
    for l in landscape:
        rid = l.get('record_id')
        if rid not in all_by_id:
            issues.append(f'landscape_record_unknown:{rid}')
            continue
        rtype, rec = all_by_id[rid]
        if rid in seen_ls:
            issues.append(f'landscape_duplicate:{rid}')
        seen_ls.add(rid)
        if l.get('type') != rtype:
            issues.append(f'landscape_type_mismatch:{rid}:reported={l.get("type")},source={rtype}')
        overlaps = l.get('overlap_elements') or []
        if not overlaps:
            issues.append(f'landscape_overlap_empty:{rid}（同主题命中须给要素重合依据）')
        basis = l.get('basis_quote')
        abst = norm_ws(rec.get('abstract', '') or rec.get('title', ''))
        if not str(basis or '').strip():
            issues.append(f'landscape_basis_missing:{rid}')
        elif abst and norm_ws(basis) not in abst:
            bw, aw = words(basis), words(abst)
            if bw and len(bw - aw) / len(bw) > 0.2:
                issues.append(f'landscape_basis_not_in_abstract:{rid}'
                              '（依据引文不在该记录摘要/标题内——错挂或杜撰）')
        # 要素重合须与查询主题要素有交集
        topic_elems = set()
        for q in queries:
            if q.get('kind') == 'topic':
                topic_elems |= {str(e).lower() for e in (q.get('tech_elements') or [])}
        if topic_elems and overlaps:
            ow = set()
            for o in overlaps:
                ow |= words(o)
            tw = set()
            for e in topic_elems:
                tw |= words(e)
            if ow and tw and not (ow & tw):
                recovery.append(f'{rid}: 重合要素与主题要素词面无交集，须人工确认语义关联')
        # T3 对比论文须真实在语料（scientific comparison papers）
        if rtype == 'literature' and l.get('is_comparison_paper'):
            if not rec.get('comparison_paper'):
                issues.append(f'comparison_paper_not_in_corpus:{rid}'
                              '（声称对比论文但语料未标记——不得把普通文献当对比论文）')

    # T4 授权边界：逐源许可+分级+红源降级
    covered_src = set()
    for r in rights:
        sid = r.get('source_id')
        if sid not in src_by_id:
            issues.append(f'rights_source_unknown:{sid}')
            continue
        covered_src.add(sid)
        grade = r.get('grade')
        if grade not in LICENSE_GRADES:
            issues.append(f'rights_grade_unknown:{sid}:{grade}')
        lic = r.get('license')
        if not str(lic or '').strip():
            issues.append(f'rights_license_missing:{sid}（许可不明须显式 unknown 而非留空）')
        src = src_by_id[sid]
        if src.get('restricted') and grade == 'green':
            issues.append(f'restricted_source_graded_green:{sid}（受限源不得标绿）')
        if grade == 'red':
            plan = r.get('degradation_plan')
            if plan not in RESTRICTED_ACTIONS:
                issues.append(f'red_source_no_degradation:{sid}:{plan}'
                              '（红源须给能力降级方案：no_display/no_upload/metadata_only/escalate）')
        if grade in ('yellow', 'red') and not str(r.get('display_scope', '')).strip():
            issues.append(f'display_scope_missing:{sid}（黄/红源须登记字段可展示范围）')
    for sid in sorted(set(src_by_id) - covered_src):
        issues.append(f'source_rights_unregistered:{sid}（数据源许可须逐源登记）')

    # T5 受限原文不得出现在交付物（不对外展示受限库原文）
    restricted_ids = {sid for sid, s in src_by_id.items() if s.get('restricted')}
    for l in landscape:
        rid = l.get('record_id')
        if rid in all_by_id:
            _, rec = all_by_id[rid]
            if rec.get('source_id') in restricted_ids:
                if str(l.get('basis_quote', '')).strip() and not l.get('metadata_only'):
                    issues.append(f'restricted_fulltext_displayed:{rid}'
                                  '（受限源原文引文出现在交付物——须 metadata_only 降级）')

    # T6 覆盖率口径：finite 语料不得声称穷尽
    cov = sr.get('coverage_claim')
    if cov not in ('finite_corpus_only', 'observed_links_only'):
        issues.append(f'coverage_claim_invalid:{cov}'
                      '（修订：finite 语料，须标 finite_corpus_only，不得声称穷尽/全球覆盖）')
    if sr.get('live_search_claimed'):
        issues.append('live_search_claimed（不得声称实时联网检索）')

    # T7 查询命中对账：每条查询的 hits 须真实在语料
    for q in queries:
        for h in (q.get('hits') or []):
            if h not in all_by_id:
                issues.append(f'query_hit_unknown:{q.get("query_id")}:{h}')
        rep = q.get('hit_count')
        if rep is not None and rep != len(q.get('hits') or []):
            issues.append(f'query_hit_count_mismatch:{q.get("query_id")}:'
                          f'reported={rep},recount={len(q.get("hits") or [])}')

    # T8 无结果/权限失败如实登记
    for q in queries:
        if not (q.get('hits') or []) and not str(q.get('no_result_note', '')).strip():
            issues.append(f'no_result_unexplained:{q.get("query_id")}')

    # 产物
    q_rows = []
    for q in sorted(queries, key=lambda x: str(x.get('query_id'))):
        q_rows.append([q.get('query_id'), q.get('kind'), q.get('source_id'),
                       q.get('query_date'), len(q.get('hits') or []),
                       str(q.get('expression', ''))[:100]])
    write_csv(os.path.join(args.out, 'query_ledger.csv'),
              ['query_id', 'kind', 'source_id', 'query_date', 'hits', 'expression_head'], q_rows)
    ls_rows = []
    for l in sorted(landscape, key=lambda x: str(x.get('record_id'))):
        ls_rows.append([l.get('record_id'), l.get('type'),
                        ','.join(sorted(l.get('overlap_elements') or [])),
                        'yes' if l.get('is_comparison_paper') else 'no',
                        str(l.get('basis_quote', ''))[:80]])
    write_csv(os.path.join(args.out, 'landscape_register.csv'),
              ['record_id', 'type', 'overlap_elements', 'comparison_paper', 'basis_head'], ls_rows)
    r_rows = []
    for r in sorted(rights, key=lambda x: str(x.get('source_id'))):
        r_rows.append([r.get('source_id'), r.get('license'), r.get('grade'),
                       r.get('display_scope', ''), r.get('degradation_plan', '')])
    write_csv(os.path.join(args.out, 'rights_grade_register.csv'),
              ['source_id', 'license', 'grade', 'display_scope', 'degradation_plan'], r_rows)
    summary = {
        'queries': len(queries), 'query_kinds': sorted(kinds_seen),
        'landscape': len(landscape), 'sources': len(sources),
        'rights_registered': len(covered_src),
        'coverage_claim': cov,
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'topic_rights_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"queries={len(queries)} kinds={sorted(kinds_seen)} landscape={len(landscape)} "
          f"sources={len(sources)} rights={len(covered_src)} blocking={len(issues)} "
          f"recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    for r in sorted(recovery):
        print('RECOVERY', r)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
