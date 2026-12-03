#!/usr/bin/env python3
"""quality_synthesis_audit.py — 质量评价与证据综合回链审计（G1-G8）。

本题专属（质量评价+可复核综述流程）：评价量表维度受控、逐维判断锚定原文
（不是一句"质量较高"）、质量等级影响后续结论、证据表可比字段对齐、
综合论断回链到具体证据（材料事实/合理推断/无法确定三层）、
冲突并列双方、空白由纳入集边界推导（不把"没检索到"当空白）、有界提案。
纯 Python3 标准库，确定性输出。

用法:
  python3 quality_synthesis_audit.py --case case.json --review review.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

DIMENSIONS = ('design', 'sample', 'control', 'statistics', 'bias')
GRADES = ('high', 'medium', 'low')
LAYERS = ('material_fact', 'inference', 'undetermined')
THEME_VERDICTS = ('consistent', 'partial', 'conflict')
NEGATION = re.compile(r'(not\s+a\s+|not\s+|非|不是|不声称|不得|without|no\s+)', re.I)
OVERCLAIM = re.compile(r'(全球首次|首创|已完成实验|global completeness|novelty\s+claimed|'
                       r'completed experiments)', re.I)


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip().lower()


def numbers(s):
    s = re.sub(r'\b[vV](?:er(?:sion)?)?[\s._-]*\d+(?:\.\d+)*\b', ' ', str(s))
    return set(re.findall(r'(?<![A-Za-z0-9_.])\d+(?:\.\d+)?%?(?![A-Za-z0-9_.])', str(s)))


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True)
    ap.add_argument('--review', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        case = strict_load(args.case)
        rv = strict_load(args.review)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    records = case.get('records') or []
    quality = rv.get('quality') or []
    evidence = rv.get('evidence_table') or []
    synthesis = rv.get('synthesis') or {}
    if not records and not quality and not evidence:
        print('EMPTY_INPUT: 语料/质量/证据表全空，无法审计')
        write_csv(os.path.join(args.out, 'quality_audit.csv'),
                  ['item', 'check', 'verdict', 'issues'], [])
        return 1

    issues = []
    recovery = []
    rows = []
    by_rid = {str(r.get('record_id', '')): r for r in records}
    fulltexts = {str(r.get('record_id', '')): str(r.get('fulltext', '')) for r in records}
    included = {str(s.get('paper')) for s in (rv.get('screening_log') or [])
                if s.get('round') == 'fulltext' and s.get('decision') == 'included'}
    ev_by = {str(e.get('paper', '')): e for e in evidence}

    # G1 质量评价覆盖纳入集（不漏评）
    q_papers = {str(q.get('paper', '')) for q in quality}
    missing_q = sorted(included - q_papers)
    if missing_q:
        issues.append(f'quality_missing_for_included:{missing_q}')
    extra_q = sorted(q_papers - included)
    if extra_q:
        issues.append(f'quality_for_non_included:{extra_q}（质量评价只针对纳入研究）')

    # G2 逐维判断+锚定原文（不是一句"质量较高"）
    for q in sorted(quality, key=lambda x: str(x.get('paper', ''))):
        paper = str(q.get('paper', ''))
        qissues = []
        grades = q.get('grades') or {}
        ft = norm_ws(fulltexts.get(paper, ''))
        for dim in DIMENSIONS:
            g = grades.get(dim)
            if g is None:
                qissues.append(f'grade_missing:{dim}')
            elif g not in GRADES:
                qissues.append(f'grade_unknown:{dim}={g}')
        # 每维须有依据位置且锚定原文
        basis = q.get('basis') or {}
        for dim in DIMENSIONS:
            b = basis.get(dim) or {}
            quote = str(b.get('quote', ''))
            if not quote.strip():
                qissues.append(f'basis_quote_missing:{dim}（逐维须锚定原文）')
            elif ft and norm_ws(quote) not in ft:
                qissues.append(f'basis_not_in_fulltext:{dim}')
        # 总体等级须由维度推导（不得只写一句质量较高）
        overall = str(q.get('overall', ''))
        if overall not in GRADES:
            qissues.append(f'overall_unknown:{overall}')
        if not str(q.get('overall_rule', '')).strip():
            qissues.append('overall_rule_missing（总体等级须说明推导规则）')
        # G3 质量等级如何影响后续结论
        if not str(q.get('influence_on_synthesis', '')).strip():
            qissues.append('influence_missing（须说明等级如何影响结论）')
        ok = not qissues
        rows.append([paper, 'quality', 'PASS' if ok else 'FAIL', ';'.join(qissues)])
        issues.extend(f'{paper}: {x}' for x in qissues)

    # G4 证据表可比字段对齐
    REQUIRED_EV = ('design', 'n', 'key_result', 'conditions', 'quality')
    for e in sorted(evidence, key=lambda x: str(x.get('paper', ''))):
        paper = str(e.get('paper', ''))
        eissues = []
        if paper not in included:
            eissues.append('evidence_for_non_included')
        for fld in REQUIRED_EV:
            if e.get(fld) in (None, ''):
                eissues.append(f'evidence_field_missing:{fld}')
        # key_result 须回链原文
        kr = str(e.get('key_result', ''))
        ft = norm_ws(fulltexts.get(paper, ''))
        kr_nums = numbers(kr)
        ft_nums = numbers(fulltexts.get(paper, ''))
        lost = sorted(kr_nums - ft_nums)
        if lost:
            eissues.append(f'key_result_numbers_not_in_source:{",".join(lost)}')
        q = ev_by.get(paper, {})
        ok = not eissues
        rows.append([paper, 'evidence', 'PASS' if ok else 'FAIL', ';'.join(eissues)])
        issues.extend(f'{paper}: {x}' for x in eissues)

    # G5 综合论断三层+回链证据
    themes = synthesis.get('themes') or []
    for t in sorted(themes, key=lambda x: str(x.get('topic', ''))):
        topic = str(t.get('topic', ''))
        tissues = []
        verdict = str(t.get('verdict', ''))
        if verdict not in THEME_VERDICTS:
            tissues.append(f'theme_verdict_unknown:{verdict}')
        papers = [str(p) for p in (t.get('papers') or [])]
        if not papers:
            tissues.append('theme_without_papers（论断须回链具体证据）')
        for p in papers:
            if p not in ev_by:
                tissues.append(f'theme_paper_not_in_evidence:{p}')
        layer = str(t.get('layer', ''))
        if layer not in LAYERS:
            tissues.append(f'layer_unknown:{layer}（材料事实/推断/无法确定三层）')
        if layer == 'inference' and not str(t.get('inference_basis', '')).strip():
            tissues.append('inference_without_basis')
        if layer == 'undetermined' and not str(t.get('missing', '')).strip():
            tissues.append('undetermined_without_missing')
        # 冲突须并列双方数据
        if verdict == 'conflict':
            sides = t.get('conflict_sides') or []
            if len(sides) < 2:
                tissues.append('conflict_not_both_sides（冲突须并列双方）')
        # 禁则+否定豁免
        note = str(t.get('note', ''))
        for m in OVERCLAIM.finditer(note):
            ctx = note[max(0, m.start() - 24):m.start()]
            if not NEGATION.search(ctx):
                tissues.append('forbidden_claim（不声称全球完备/新颖/已完成实验）')
                break
        ok = not tissues
        rows.append([topic, 'theme', 'PASS' if ok else 'FAIL', ';'.join(tissues)])
        issues.extend(f'{topic}: {x}' for x in tissues)

    # G6 空白由纳入集边界推导（不把"没检索到"当空白）
    gaps = synthesis.get('gaps') or []
    for g in sorted(gaps, key=lambda x: str(x.get('gap', ''))):
        gissues = []
        basis = str(g.get('basis', ''))
        if not basis.strip():
            gissues.append('gap_without_basis')
        elif re.search(r'(没检索到|未检索到|not\s+found|no\s+results)', basis, re.I):
            gissues.append('gap_from_search_failure（没检索到不是研究空白）')
        elif not re.search(r'(纳入|included|边界|boundary|均未|none\s+of)', basis, re.I):
            gissues.append('gap_not_from_included_boundary（空白须由纳入集边界推导）')
        # 有界提案+约束
        if not str(g.get('bounded_proposal', '')).strip():
            gissues.append('bounded_proposal_missing')
        if not g.get('constraints'):
            gissues.append('constraints_missing（提案须有界）')
        ok = not gissues
        rows.append([str(g.get('gap', ''))[:30], 'gap', 'PASS' if ok else 'FAIL', ';'.join(gissues)])
        issues.extend(f'gap: {x}' for x in gissues)

    # G7 复跑要素：协议版本+语料身份锁定
    replay = rv.get('replay') or {}
    if not str(replay.get('corpus_digest', '')).strip():
        issues.append('corpus_digest_missing（输入身份未锁定，换人无法复跑）')
    if not str(replay.get('protocol_version', '')).strip():
        issues.append('replay_protocol_version_missing')

    write_csv(os.path.join(args.out, 'quality_audit.csv'),
              ['item', 'check', 'verdict', 'issues'], rows)
    summary = {
        'included': len(included), 'quality': len(quality), 'evidence': len(evidence),
        'themes': len(themes), 'gaps': len(gaps),
        'blocking': len(issues), 'issues': issues, 'recovery': recovery,
    }
    with open(os.path.join(args.out, 'quality_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f'quality_synthesis_audit: included={len(included)} quality={len(quality)} '
          f'evidence={len(evidence)} themes={len(themes)} gaps={len(gaps)} blocking={len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())