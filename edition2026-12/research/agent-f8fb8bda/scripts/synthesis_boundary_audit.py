#!/usr/bin/env python3
r"""synthesis_boundary_audit.py — 证据综合边界与研究空白审计（不越界、空白有据）

题面判据：「遇到相互冲突的研究结论时直接取一方，或者把冲突写成尚存争议了事」
「研究空白写成套话，看不出是基于检索缺口还是凭空判断」「区分材料事实、合理推断和无法确定」。
组织方修订：exact-source evidence、explicit bounded proposal/constraint scenarios；
不声称全局完备/新颖、不声称已完成实验。

输入 synthesis.json:
{
  "records": [{"record_id": "r01", "source_id": "s01", "text": "...", "year": 2021}],
  "evidence": [{"evidence_id": "e1", "record_id": "r01", "quote": "...",
                "comparable_fields": {"method": "...", "n": 5, "effect": "...",
                                      "condition": "..."}}],
  "synthesis": [{"syn_id": "y1", "subq_id": "s1", "text": "<综合结论>",
                 "evidence_ids": ["e1", "e2"],
                 "strength": "strong|moderate|weak|insufficient",
                 "strength_basis": "<证据强度依据：样本/一致性/方法质量>",
                 "scope": "<适用范围>", "boundary_note": "<不越界声明>"}],
  "conflicts": [{"conflict_id": "x1", "sides": [{"evidence_id": "e1", "claim": "..."},
                                               {"evidence_id": "e2", "claim": "..."}],
                 "resolution": "unresolved|context_dependent|method_difference",
                 "note": "<双方差异分析：条件/方法/样本>",
                 "picked_side": null}],
  "gaps": [{"gap_id": "g1", "text": "<研究空白>",
            "basis": "search_gap|conflict_open|method_limit",
            "search_evidence": "<检索缺口证据：查过什么、零召回/未覆盖>",
            "bounded_proposal": "<有界提案：在什么约束下可做什么>",
            "constraints": ["<约束条件>"]}]
}

判据：
  S1 综合回链：每 synthesis evidence_ids 非空且存在；strength 枚举+basis 非空；
     scope 非空（适用范围）；strength=strong 但证据<2 条 ⇒ strong_single_evidence。
  S2 冲突不抹平：conflicts.sides≥2 且双方 evidence 存在；resolution 枚举；
     picked_side 非 null ⇒ conflict_picked_one_side（直接取一方）；
     note 只写「尚存争议」无差异分析 ⇒ conflict_note_empty；
     resolution=context_dependent/method_difference 时 note 必须含条件/方法/样本差异词。
  S3 空白有据：gaps.basis 枚举；search_evidence 非空（基于检索缺口不是凭空判断）；
     套话检测（「有待进一步研究/需要更多研究/further research is needed」且无具体缺口）
     ⇒ gap_boilerplate；bounded_proposal 非空+constraints 非空（有界提案）。
  S4 边界禁则：不得声称全局完备/新颖/已完成实验（否定语境豁免）；
     synthesis.text 不得越过 scope（出现「所有/全部/任何场景」而 scope 限定 ⇒ scope_overreach）。
  S5 可比字段：evidence.comparable_fields 至少 method/n/effect 三键（跨材料对齐）；
     同 subq 证据的 comparable_fields 键集合应一致（不一致登记 recovery 提示对齐）。

产物: synthesis_audit.csv / conflict_audit.csv / gap_audit.csv / synthesis_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()。
"""
import argparse
import csv
import json
import os
import re
import sys

STRENGTH = ('strong', 'moderate', 'weak', 'insufficient')
RESOLUTION = ('unresolved', 'context_dependent', 'method_difference')
GAP_BASIS = ('search_gap', 'conflict_open', 'method_limit')
FORBIDDEN = re.compile(r'(global(?:ly)? complete|comprehensive coverage|全领域完备|全局完备|'
                       r'首次发现|世界首次|global novelty|已完成实验|completed experiment|'
                       r'experimentally (?:verified|validated)|实验已验证)', re.I)
NEGATION = re.compile(r'(not\s+|neither|非|不是|不声称|不得|without|no\s+)', re.I)
BOILERPLATE = re.compile(r'(有待进一步研究|需要更多研究|尚需深入|further research is needed|'
                         r'more studies are needed|值得进一步探索)', re.I)
UNIVERSAL = re.compile(r'(所有|全部|任何|总是|always|all\s|every|never)', re.I)
DIFF_WORDS = re.compile(r'(条件|方法|样本|温度|浓度|剂量|人群|模型|condition|method|sample|'
                        r'temperature|dose|population|model|不同|差异|区别)', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--synthesis', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.synthesis)
    evidence = {str(e.get('evidence_id', '')): e for e in data.get('evidence', [])}
    synthesis = data.get('synthesis', [])
    conflicts = data.get('conflicts', [])
    gaps = data.get('gaps', [])
    if not synthesis and not gaps:
        print('EMPTY_INPUT: synthesis 与 gaps 均空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input'},
                  open(os.path.join(outdir, 'synthesis_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    issues, recovery = [], []
    syn_rows, cf_rows, gap_rows = [], [], []
    # S1 综合
    for y in sorted(synthesis, key=lambda x: str(x.get('syn_id', ''))):
        yid = str(y.get('syn_id', ''))
        eids = [str(x) for x in y.get('evidence_ids', [])]
        yissues = []
        if not eids:
            yissues.append('synthesis_unlinked')
        for eid in eids:
            if eid not in evidence:
                yissues.append(f'evidence_unknown:{eid}')
        st = str(y.get('strength', ''))
        if st not in STRENGTH:
            yissues.append(f'strength_invalid:{st or "MISSING"}')
        if not str(y.get('strength_basis', '')).strip():
            yissues.append('strength_basis_missing')
        if not str(y.get('scope', '')).strip():
            yissues.append('scope_missing')
        if st == 'strong' and len(eids) < 2:
            yissues.append('strong_single_evidence')
        # S4 越界
        if UNIVERSAL.search(str(y.get('text', ''))) and str(y.get('scope', '')).strip():
            scope = str(y.get('scope', ''))
            if not UNIVERSAL.search(scope):
                yissues.append('scope_overreach（结论全称但 scope 限定）')
        syn_rows.append([yid, str(y.get('subq_id', '')), st, len(eids),
                         'FAIL' if yissues else 'PASS', '; '.join(yissues)])
        issues.extend(f'{yid}:{i}' for i in yissues)
    # S2 冲突
    for x in sorted(conflicts, key=lambda x: str(x.get('conflict_id', ''))):
        xid = str(x.get('conflict_id', ''))
        sides = x.get('sides', [])
        xissues = []
        if len(sides) < 2:
            xissues.append('conflict_one_sided')
        for sd in sides:
            eid = str(sd.get('evidence_id', ''))
            if eid not in evidence:
                xissues.append(f'conflict_evidence_unknown:{eid}')
            if not str(sd.get('claim', '')).strip():
                xissues.append('conflict_claim_missing')
        res = str(x.get('resolution', ''))
        if res not in RESOLUTION:
            xissues.append(f'resolution_invalid:{res or "MISSING"}')
        if x.get('picked_side') is not None:
            xissues.append('conflict_picked_one_side（不得直接取一方）')
        note = str(x.get('note', ''))
        if not note.strip():
            xissues.append('conflict_note_empty')
        elif re.search(r'(尚存争议|存在争议|仍有争议)', note) and not DIFF_WORDS.search(note):
            xissues.append('conflict_note_empty（只写尚存争议无差异分析）')
        if res in ('context_dependent', 'method_difference') and not DIFF_WORDS.search(note):
            xissues.append('resolution_without_diff_analysis')
        cf_rows.append([xid, len(sides), res, 'FAIL' if xissues else 'PASS', '; '.join(xissues)])
        issues.extend(f'{xid}:{i}' for i in xissues)
    # S3 空白
    for g in sorted(gaps, key=lambda x: str(x.get('gap_id', ''))):
        gid = str(g.get('gap_id', ''))
        gissues = []
        basis = str(g.get('basis', ''))
        if basis not in GAP_BASIS:
            gissues.append(f'gap_basis_invalid:{basis or "MISSING"}')
        if not str(g.get('search_evidence', '')).strip():
            gissues.append('gap_without_search_evidence（凭空判断不是检索缺口）')
        text = str(g.get('text', ''))
        if BOILERPLATE.search(text) and not str(g.get('search_evidence', '')).strip():
            gissues.append('gap_boilerplate')
        if not str(g.get('bounded_proposal', '')).strip():
            gissues.append('bounded_proposal_missing')
        if not g.get('constraints'):
            gissues.append('constraints_missing（提案须有界）')
        gap_rows.append([gid, basis, 'FAIL' if gissues else 'PASS', '; '.join(gissues)])
        issues.extend(f'{gid}:{i}' for i in gissues)
    # S4 全局禁则
    blob = json.dumps(data, ensure_ascii=False)
    for m in FORBIDDEN.finditer(blob):
        ctx = blob[max(0, m.start() - 30):m.start()]
        if not NEGATION.search(ctx):
            issues.append(f'forbidden_claim:{m.group(0)}')
    # S5 可比字段
    for eid in sorted(evidence):
        e = evidence[eid]
        cf = e.get('comparable_fields', {}) or {}
        miss = sorted({'method', 'n', 'effect'} - set(cf))
        if miss:
            issues.append(f'{eid}:comparable_fields_missing:' + ','.join(miss))
    by_subq = {}
    for y in synthesis:
        for eid in y.get('evidence_ids', []):
            e = evidence.get(str(eid))
            if e:
                by_subq.setdefault(str(y.get('subq_id', '')), set()).add(
                    tuple(sorted((e.get('comparable_fields', {}) or {}).keys())))
    for sq in sorted(by_subq):
        if len(by_subq[sq]) > 1:
            recovery.append(f'{sq}: 证据可比字段键集合不一致，建议对齐 {sorted(by_subq[sq])}')
    with open(os.path.join(outdir, 'synthesis_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['syn_id', 'subq_id', 'strength', 'evidence_count', 'verdict', 'issues'])
        w.writerows(syn_rows)
    with open(os.path.join(outdir, 'conflict_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['conflict_id', 'sides', 'resolution', 'verdict', 'issues'])
        w.writerows(cf_rows)
    with open(os.path.join(outdir, 'gap_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['gap_id', 'basis', 'verdict', 'issues'])
        w.writerows(gap_rows)
    summary = {'synthesis': len(synthesis), 'conflicts': len(conflicts), 'gaps': len(gaps),
               'blocking': len(issues), 'recovery': len(recovery),
               'status_hint': 'success' if not issues else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'synthesis_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(recovery, open(os.path.join(outdir, 'synthesis_recovery.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'synthesis_boundary_audit: synthesis={len(synthesis)} conflicts={len(conflicts)} '
          f'gaps={len(gaps)} blocking={len(issues)} recovery={len(recovery)}')
    sys.exit(0 if not issues else 1)


if __name__ == '__main__':
    main()