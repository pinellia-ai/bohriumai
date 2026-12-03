#!/usr/bin/env python3
"""主张-证据-强度对账与前后一致性检查（本题「证据支撑核查 + 章节衔接」的量化证据）。

用法:
    python3 claim_evidence_audit.py claims.csv [--sections sections.json]

claims.csv 列:
    claim_id,section,text,claim_type,strength,evidence_ids,quote,locator
    claim_type: author_claim | cited_view | hypothesis   （区分作者主张/引用他人/假设情形）
    strength:   causal | comparative | associative | descriptive | speculative
                （表述强度，用于判断"结论超出数据"）
    evidence_ids: 分号分隔的证据编号；空 = 无支撑
    quote: 原文逐字短句；locator: 页/段/图表号

evidence.csv（可选，同目录）列:
    evidence_id,kind,design,locator,quote
    kind: own_experiment | own_observation | cited_result | model_simulation | expert_opinion

判定规则:
    E1 无证据            evidence_ids 为空 -> unsupported (FAIL)
    E2 强度超出证据      causal 但证据非 own_experiment(含随机/对照) -> overclaim (FAIL)
                         comparative 但无对照证据 -> overclaim
    E3 引用不支持        claim_type=author_claim 但证据全为 cited_result 且无本文数据 -> citation_mismatch
    E4 假设当结论        claim_type=hypothesis 但 strength=causal/comparative -> hypothesis_as_fact
    E5 定位缺失          quote 或 locator 为空 -> unlocatable
    E6 前后一致性        sections.json 给出 abstract_conclusion / intro_promises /
                         methods_delivered / results_claims / figure_refs / text_figure_refs
                         -> 逐项比对，缺口登记 consistency_gaps

严重度分级（可解释，不是拍脑袋）:
    critical  影响主结论且不可仅靠改写修复（overclaim on primary claim / unsupported primary）
    major     影响可复现性或需补实验/补分析
    minor     可改写修复（措辞降级、补定位）
产物:
    claim_audit.csv   claim_id,section,claim_type,strength,n_evidence,issues,severity,fix_suggestion,locator
    consistency.csv   check,expected,actual,result,detail
    audit_summary.json 主张数/各类型计数/各问题计数/各严重度计数/一致性问题数
    counts.json       供 reconcile.py 断言 主张数 = 各严重度计数之和 + clean
"""
import argparse
import csv
import json
import os
import sys
from collections import Counter

STRONG = {'causal', 'comparative'}


def sev(issues, is_primary):
    hard = {'unsupported', 'overclaim'} & set(issues)
    if hard and is_primary:
        return 'critical'
    if hard or 'hypothesis_as_fact' in issues:
        return 'major'
    if issues:
        return 'minor'
    return 'clean'


FIX = {
    'unsupported': '补本文证据或删去该主张；无法补则降级为 limitation 中的开放问题',
    'overclaim': '把因果/比较表述降级为相关性或描述性，句尾补限定条件（在本样本/本条件下）',
    'citation_mismatch': '改写为"X 等报道…"并明确这是他人结论，或补本文验证数据',
    'hypothesis_as_fact': '加"我们推测/有待验证"限定，移出结论段',
    'unlocatable': '补页码/段落/图表号与原文逐字短句',
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('claims')
    ap.add_argument('--evidence', default='evidence.csv')
    ap.add_argument('--sections')
    ap.add_argument('--primary', default='', help='主结论 claim_id，逗号分隔')
    a = ap.parse_args()
    primary = set(x.strip() for x in a.primary.split(',') if x.strip())

    ev = {}
    if os.path.exists(a.evidence):
        for r in csv.DictReader(open(a.evidence, encoding='utf-8-sig')):
            ev[r['evidence_id']] = r
    claims = list(csv.DictReader(open(a.claims, encoding='utf-8-sig')))

    rows, issues_c, sev_c, type_c = [], Counter(), Counter(), Counter()
    for c in claims:
        cid = c.get('claim_id')
        ct = (c.get('claim_type') or 'author_claim').strip()
        st = (c.get('strength') or 'descriptive').strip()
        type_c[ct] += 1
        eids = [x.strip() for x in (c.get('evidence_ids') or '').split(';') if x.strip()]
        kinds = [ev[e]['kind'] for e in eids if e in ev]
        designs = [ev[e].get('design', '') for e in eids if e in ev]
        iss = []
        if not eids:
            iss.append('unsupported')
        else:
            controlled = any(('random' in d.lower() or 'control' in d.lower()
                              or '对照' in d or '随机' in d) for d in designs)
            own_exp = 'own_experiment' in kinds
            if st == 'causal' and not (own_exp and controlled):
                iss.append('overclaim')
            if st == 'comparative' and not controlled:
                iss.append('overclaim')
            if ct == 'author_claim' and kinds and all(k == 'cited_result' for k in kinds):
                iss.append('citation_mismatch')
        if ct == 'hypothesis' and st in STRONG:
            iss.append('hypothesis_as_fact')
        if not (c.get('quote') or '').strip() or not (c.get('locator') or '').strip():
            iss.append('unlocatable')
        iss = list(dict.fromkeys(iss))
        s = sev(iss, cid in primary)
        for i in iss:
            issues_c[i] += 1
        sev_c[s] += 1
        fix = '; '.join(FIX[i] for i in iss) if iss else ''
        rows.append([cid, c.get('section'), ct, st, len(eids),
                     ';'.join(iss), s, fix, c.get('locator')])

    with open('claim_audit.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['claim_id', 'section', 'claim_type', 'strength', 'n_evidence',
                    'issues', 'severity', 'fix_suggestion', 'locator'])
        w.writerows(rows)

    cons = []
    if a.sections and os.path.exists(a.sections):
        S = json.load(open(a.sections, encoding='utf-8'))
        promises = set(S.get('intro_promises', []))
        delivered = set(S.get('methods_delivered', []))
        for p in sorted(promises - delivered):
            cons.append(['intro_promise_delivered', p, 'missing', 'FAIL',
                         '引言承诺的问题未在方法/结果中交付'])
        for p in sorted(promises & delivered):
            cons.append(['intro_promise_delivered', p, 'present', 'PASS', ''])
        ac = (S.get('abstract_conclusion') or '').strip().lower()
        bc = (S.get('body_conclusion') or '').strip().lower()
        if ac and bc:
            same = ac == bc
            cons.append(['abstract_vs_body', ac[:60], bc[:60],
                         'PASS' if same else 'FAIL',
                         '' if same else '摘要与正文结论表述不一致，需核对强度与限定条件'])
        fr = set(S.get('figure_refs', []))
        tr = set(S.get('text_figure_refs', []))
        for x in sorted(tr - fr):
            cons.append(['figure_reference', x, 'not_found', 'FAIL', '正文引用了不存在的图表编号'])
        for x in sorted(fr - tr):
            cons.append(['figure_reference', x, 'never_cited', 'WARN', '图表存在但正文未引用'])
        for x in sorted(fr & tr):
            cons.append(['figure_reference', x, 'matched', 'PASS', ''])
    with open('consistency.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['check', 'expected', 'actual', 'result', 'detail'])
        w.writerows(cons)

    summary = {'claims': len(claims), 'claim_types': dict(type_c),
               'issue_counts': dict(issues_c), 'severity_counts': dict(sev_c),
               'consistency_checks': len(cons),
               'consistency_failures': sum(1 for r in cons if r[3] == 'FAIL'),
               'primary_claims': sorted(primary)}
    json.dump(summary, open('audit_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump({'total': len(claims), 'parts': dict(sev_c)},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('claim_audit.csv: %d claims, severity=%s, issues=%s'
          % (len(claims), dict(sev_c), dict(issues_c)))
    if cons:
        print('  consistency.csv: %d checks, %d FAIL'
              % (len(cons), summary['consistency_failures']))
    sys.exit(1 if sev_c.get('critical') else 0)


if __name__ == '__main__':
    main()