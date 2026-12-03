#!/usr/bin/env python3
r"""tool_trace_evidence_audit.py — 工具调用留痕与证据回链审计（步步可复核、结论可回链）

题面判据：「工具调用不留参数与返回记录，事后说不清某个结论是从哪一步来的」
「证据表与正文脱节，结论句找不到对应的文献段落」「每条结论能否回链到具体文献段落」。
组织方修订：9 真实来源/10 记录、exact-source evidence；不声称全局完备/已完成实验。

输入 trace_evidence.json:
{
  "sources": [{"source_id": "s01", "title": "...", "records": ["r01", "r02"]}],
  "records": [{"record_id": "r01", "source_id": "s01", "text": "<记录全文>",
               "year": 2021, "kind": "journal|preprint|conference"}],
  "steps": [{"step_id": "st1", "subq_id": "s1", "action": "retrieval|parse|compute|fetch",
             "inputs": {"query": "...", "source_scope": ["..."]},
             "outputs": ["r01", "r02"], "status": "ok|failed|retried",
             "retry_of": "st0", "failed_reason": "", "resume_from": "",
             "tool_params": {...}, "return_digest": "<sha256 of 返回>"}],
  "evidence": [{"evidence_id": "e1", "subq_id": "s1", "record_id": "r01",
                "quote": "<逐字片段>", "locator": {"char_start": 10, "char_end": 60},
                "comparable_fields": {"method": "...", "n": 5, "effect": "..."}}],
  "conclusions": [{"conclusion_id": "c1", "text": "...", "subq_id": "s1",
                   "layer": "material_fact|inference|undetermined",
                   "evidence_ids": ["e1"], "inference_chain": "<推断链，inference 必填>",
                   "conflict_with": ["c2"]}]
}

判据：
  T1 步骤留痕：每步 inputs+outputs+status；action 枚举；failed 必须 failed_reason+resume_from；
     retried 必须 retry_of 指向存在步骤 ⇒ step_incomplete / failed_without_recovery。
  T2 产出真实：outputs 的 record_id 必须存在于 records；步骤产出不得凭空 ⇒ output_unknown。
  T3 来源身份：9 来源/10 记录口径（sources/records 计数登记，不强制恰好 9/10——
     以实际输入为准，但 record.source_id 必须指向存在 source）⇒ record_source_unknown。
  T4 证据回链：quote 逐字命中 record.text；char_start/end 切片==quote（至少一种可复算）；
     evidence.record_id 必须被某步骤 outputs 覆盖（结论可追溯到哪一步）⇒
     quote_not_verbatim / locator_unverifiable / evidence_not_from_steps。
  T5 结论回链：每结论 evidence_ids 非空且指向存在证据；layer=material_fact 的结论
     数字必须在证据 quote 中；inference 必须 inference_chain；undetermined 必须
     evidence_ids=[] 或显式说明缺什么 ⇒ conclusion_unlinked / number_not_in_evidence /
     inference_without_chain。
  T6 冲突并列：conflict_with 指向存在结论；冲突双方必须都保留（不得抹平取一方）；
     冲突 note 不得写「尚存争议」了事而无双方证据 ⇒ conflict_flattened。
  T7 子问题覆盖：每个 subq_id 至少一条结论或显式 undetermined；证据表 subq_id 必须
     在计划中（由 --plan 传入）⇒ subq_uncovered。

产物: trace_audit.csv / evidence_backlink.csv / conclusion_audit.csv / trace_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()。
"""
import argparse
import csv
import json
import os
import re
import sys

ACTIONS = ('retrieval', 'parse', 'compute', 'fetch')
LAYERS = ('material_fact', 'inference', 'undetermined')


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def norm(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def numbers(s):
    s = re.sub(r'\b[vV](?:er(?:sion)?)?[\s._-]*\d+(?:\.\d+)*\b', ' ', str(s))
    return set(re.findall(r'(?<![A-Za-z0-9_.])\d+(?:\.\d+)?%?(?![A-Za-z0-9_.])', s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--trace', required=True)
    ap.add_argument('--plan', default='', help='research_plan.json（子问题覆盖用）')
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.trace)
    sources = {str(s.get('source_id', '')): s for s in data.get('sources', [])}
    records = {str(r.get('record_id', '')): r for r in data.get('records', [])}
    steps = data.get('steps', [])
    evidence = data.get('evidence', [])
    conclusions = data.get('conclusions', [])
    if not steps or not records:
        print('EMPTY_INPUT: steps 或 records 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'steps': len(steps), 'records': len(records)},
                  open(os.path.join(outdir, 'trace_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    plan_subq = set()
    if args.plan and os.path.isfile(args.plan):
        pd = load_json(args.plan)
        plan_subq = {str(s.get('subq_id', '')) for s in pd.get('subquestions', [])}
    issues = []
    step_rows, ev_rows, con_rows = [], [], []
    step_ids = {str(s.get('step_id', '')) for s in steps}
    produced = set()
    # T1/T2 步骤
    for st in sorted(steps, key=lambda x: str(x.get('step_id', ''))):
        sid = str(st.get('step_id', ''))
        sissues = []
        act = str(st.get('action', ''))
        if act not in ACTIONS:
            sissues.append(f'action_invalid:{act or "MISSING"}')
        if not st.get('inputs'):
            sissues.append('inputs_missing')
        st_status = str(st.get('status', ''))
        if st_status not in ('ok', 'failed', 'retried'):
            sissues.append(f'status_invalid:{st_status or "MISSING"}')
        if st_status == 'failed':
            if not str(st.get('failed_reason', '')).strip() or not str(st.get('resume_from', '')).strip():
                sissues.append('failed_without_recovery')
        if st_status == 'retried':
            ro = str(st.get('retry_of', ''))
            if ro not in step_ids:
                sissues.append(f'retry_of_unknown:{ro}')
        for o in st.get('outputs', []):
            o = str(o)
            if o not in records:
                sissues.append(f'output_unknown:{o}')
            else:
                produced.add(o)
        if not st.get('return_digest') and act in ('retrieval', 'fetch') and st_status != 'failed':
            sissues.append('return_digest_missing（检索/抓取返回须留哈希）')
        step_rows.append([sid, str(st.get('subq_id', '')), act, st_status,
                          'FAIL' if sissues else 'PASS', '; '.join(sissues)])
        issues.extend(f'{sid}:{i}' for i in sissues)
    # T3 来源身份
    for rid in sorted(records):
        r = records[rid]
        src = str(r.get('source_id', ''))
        if src not in sources:
            issues.append(f'record_source_unknown:{rid}->{src}')
    # T4 证据回链
    ev_by_id = {}
    for e in sorted(evidence, key=lambda x: str(x.get('evidence_id', ''))):
        eid = str(e.get('evidence_id', ''))
        rid = str(e.get('record_id', ''))
        quote = str(e.get('quote', ''))
        eissues = []
        ev_by_id[eid] = e
        r = records.get(rid)
        if r is None:
            eissues.append(f'record_unknown:{rid}')
        else:
            text = str(r.get('text', ''))
            nq = norm(quote)
            if not nq:
                eissues.append('empty_quote')
            elif nq not in norm(text):
                eissues.append('quote_not_verbatim')
            loc = e.get('locator', {}) or {}
            cs, ce = loc.get('char_start'), loc.get('char_end')
            loc_ok = False
            if isinstance(cs, int) and isinstance(ce, int) and 0 <= cs < ce <= len(text):
                if norm(text[cs:ce]) == nq:
                    loc_ok = True
                else:
                    eissues.append('char_range_mismatch')
            if not loc_ok and 'char_range_mismatch' not in eissues:
                if nq and nq in norm(text):
                    loc_ok = True  # quote 逐字命中本身可复算（index 可重定位）
                else:
                    eissues.append('locator_unverifiable')
            if rid not in produced:
                eissues.append('evidence_not_from_steps（证据须可追溯到某步骤产出）')
        if not e.get('comparable_fields'):
            eissues.append('comparable_fields_missing')
        ev_rows.append([eid, str(e.get('subq_id', '')), rid, len(quote),
                        'FAIL' if eissues else 'PASS', '; '.join(eissues)])
        issues.extend(f'{eid}:{i}' for i in eissues)
    # T5/T6 结论
    con_ids = {str(c.get('conclusion_id', '')) for c in conclusions}
    covered = set()
    for c in sorted(conclusions, key=lambda x: str(x.get('conclusion_id', ''))):
        cid = str(c.get('conclusion_id', ''))
        layer = str(c.get('layer', ''))
        eids = [str(x) for x in c.get('evidence_ids', [])]
        cissues = []
        covered.add(str(c.get('subq_id', '')))
        if layer not in LAYERS:
            cissues.append(f'layer_invalid:{layer or "MISSING"}')
        if layer != 'undetermined':
            if not eids:
                cissues.append('conclusion_unlinked')
            for eid in eids:
                if eid not in ev_by_id:
                    cissues.append(f'evidence_unknown:{eid}')
        if layer == 'material_fact':
            pool = set()
            for eid in eids:
                e = ev_by_id.get(eid)
                if e:
                    pool |= numbers(e.get('quote', ''))
                    r = records.get(str(e.get('record_id', '')))
                    if r:
                        pool |= numbers(r.get('text', ''))
            miss = sorted(numbers(c.get('text', '')) - pool)
            if miss:
                cissues.append('number_not_in_evidence:' + ','.join(miss))
        if layer == 'inference' and not str(c.get('inference_chain', '')).strip():
            cissues.append('inference_without_chain')
        if layer == 'undetermined' and eids:
            cissues.append('undetermined_with_evidence（应降 partial 或说明缺什么）')
        for cw in c.get('conflict_with', []):
            if str(cw) not in con_ids:
                cissues.append(f'conflict_target_unknown:{cw}')
        con_rows.append([cid, str(c.get('subq_id', '')), layer, len(eids),
                         'FAIL' if cissues else 'PASS', '; '.join(cissues)])
        issues.extend(f'{cid}:{i}' for i in cissues)
    # T6 冲突抹平检测：冲突注记不得只有「尚存争议」而无双方证据
    for c in conclusions:
        note = str(c.get('conflict_note', ''))
        if c.get('conflict_with') and note:
            if re.search(r'(尚存争议|存在争议|仍有争议)', note) and not re.search(r'(e\d|证据|双方|并列)', note):
                issues.append(f'conflict_flattened:{c.get("conclusion_id")}')
    # T7 子问题覆盖
    if plan_subq:
        uncovered = sorted(plan_subq - covered)
        for sid in uncovered:
            issues.append(f'subq_uncovered:{sid}')
    with open(os.path.join(outdir, 'trace_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['step_id', 'subq_id', 'action', 'status', 'verdict', 'issues'])
        w.writerows(step_rows)
    with open(os.path.join(outdir, 'evidence_backlink.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['evidence_id', 'subq_id', 'record_id', 'quote_len', 'verdict', 'issues'])
        w.writerows(ev_rows)
    with open(os.path.join(outdir, 'conclusion_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['conclusion_id', 'subq_id', 'layer', 'evidence_count', 'verdict', 'issues'])
        w.writerows(con_rows)
    summary = {'sources': len(sources), 'records': len(records), 'steps': len(steps),
               'evidence': len(evidence), 'conclusions': len(conclusions),
               'blocking': len(issues), 'issues': issues,
               'status_hint': 'success' if not issues else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'trace_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'tool_trace_evidence_audit: sources={len(sources)} records={len(records)} '
          f'steps={len(steps)} evidence={len(evidence)} conclusions={len(conclusions)} '
          f'blocking={len(issues)}')
    sys.exit(0 if not issues else 1)


if __name__ == '__main__':
    main()