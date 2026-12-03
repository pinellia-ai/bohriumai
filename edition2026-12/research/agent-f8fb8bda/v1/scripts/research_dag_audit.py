#!/usr/bin/env python3
r"""research_dag_audit.py — 研究问题拆解与检索规划审计（拆得开、查得省）

题面判据：「研究问题被拆成了哪些可独立检索的子问题」「子问题之间的依赖」
「检索计划没有依赖关系，多个子问题重复查同一批文献」「问题拆解停在表层，只把原句改写成几个关键词」。
组织方修订：9 真实来源/10 记录、具体领域研究问题、前瞻筛选/检索协议；
不声称全局完备/新颖、不声称已完成实验。

输入 research_plan.json:
{
  "research_question": "<原研究问题>",
  "subquestions": [
    {"subq_id": "s1", "text": "<子问题>", "depends": ["s0"],
     "aspect": "object | mechanism | method | timerange | comparison | evidence_requirement",
     "search_terms": ["..."], "source_scope": ["<来源范围>"],
     "stop_condition": "<停止条件>", "deliverable": "<预期产出>",
     "parallel_group": "g1"}
  ],
  "protocol": {"frozen_before_run": true, "inclusion": ["..."], "exclusion": ["..."],
               "search_log": [{"query": "...", "source": "...", "hits": 3, "kept": 2}]}
}

判据：
  D1 拆解深度：子问题≥3；aspect 覆盖≥3 类（object/mechanism/method/timerange/comparison/
     evidence_requirement）；子问题 text 与原问题相似度过高（词重合>0.8）⇒ surface_rewrite
     （只把原句改写成关键词）。
  D2 依赖 DAG：depends 指向必须存在；无环（拓扑排序可完成）⇒ dependency_unknown / dag_cycle；
     依赖必须影响执行顺序（被依赖者先于依赖者）。
  D3 检索省重：两个无依赖关系的子问题 search_terms 重合>0.7 且 source_scope 相同 ⇒
     redundant_search（重复查同一批文献）；有依赖关系的允许复用（登记 recovery 不阻断）。
  D4 停止条件：每子问题 stop_condition 非空（无边际收益的追加检索须有界）。
  D5 前瞻协议：protocol.frozen_before_run=true（事后协议不算前瞻）；
     inclusion/exclusion 非空；search_log 每条 query+source+hits+kept。
  D6 边界禁则：不得声称全局完备/新颖/已完成实验（FORBIDDEN 正则，否定语境豁免）。
  D7 parallel_group：同组子问题必须互不依赖（可并行）⇒ parallel_with_dependency。

产物: dag_audit.csv / execution_order.csv / plan_summary.json
退出码: 0 全过 / 1 有阻断或空输入 / 2 输入不可用
确定性: 集合遍历一律 sorted()；拓扑排序按 subq_id 字典序稳定。
"""
import argparse
import csv
import json
import os
import re
import sys

ASPECTS = ('object', 'mechanism', 'method', 'timerange', 'comparison', 'evidence_requirement')
FORBIDDEN = re.compile(r'(global(?:ly)? complete|comprehensive coverage|全领域完备|全局完备|'
                       r'首次发现|世界首次|global novelty|已完成实验|completed experiment|'
                       r'experimentally (?:verified|validated)|实验已验证)', re.I)
NEGATION = re.compile(r'(not\s+|neither|非|不是|不声称|不得|without|no\s+)', re.I)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def words(s):
    zh = re.findall(r'[\u4e00-\u9fff]{2,}', str(s))
    en = [w.lower() for w in re.findall(r'[A-Za-z][A-Za-z0-9\-]{2,}', str(s))]
    return set(zh + en)


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', required=True)
    ap.add_argument('--out', default='.')
    args = ap.parse_args()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    data = load_json(args.plan)
    rq = str(data.get('research_question', ''))
    subs = data.get('subquestions', [])
    protocol = data.get('protocol', {}) or {}
    if not subs or not rq.strip():
        print('EMPTY_INPUT: subquestions 或 research_question 为空，不得声称 ALL PASS')
        json.dump({'status': 'empty_input', 'subquestions': len(subs)},
                  open(os.path.join(outdir, 'plan_summary.json'), 'w'),
                  ensure_ascii=False, indent=2)
        sys.exit(1)
    issues, recovery = [], []
    by_id = {str(s.get('subq_id', '')): s for s in subs}
    # D1 拆解深度
    if len(subs) < 3:
        issues.append(f'too_few_subquestions:{len(subs)}<3')
    aspects = {str(s.get('aspect', '')) for s in subs}
    valid_aspects = aspects & set(ASPECTS)
    if len(valid_aspects) < 3:
        issues.append(f'aspect_coverage_low:{len(valid_aspects)}<3')
    for s in sorted(subs, key=lambda x: str(x.get('subq_id', ''))):
        sid = str(s.get('subq_id', ''))
        if str(s.get('aspect', '')) not in ASPECTS:
            issues.append(f'aspect_invalid:{sid}:{s.get("aspect") or "MISSING"}')
        sim = jaccard(words(s.get('text', '')), words(rq))
        if sim > 0.8:
            issues.append(f'surface_rewrite:{sid}:jaccard={sim:.2f}')
        if not str(s.get('stop_condition', '')).strip():
            issues.append(f'stop_condition_missing:{sid}')
        if not s.get('search_terms'):
            issues.append(f'search_terms_missing:{sid}')
        if not s.get('source_scope'):
            issues.append(f'source_scope_missing:{sid}')
    # D2 DAG
    for s in sorted(subs, key=lambda x: str(x.get('subq_id', ''))):
        sid = str(s.get('subq_id', ''))
        for d in s.get('depends', []):
            if str(d) not in by_id:
                issues.append(f'dependency_unknown:{sid}->{d}')
    # 拓扑排序（Kahn，按字典序稳定）
    indeg = {sid: 0 for sid in by_id}
    adj = {sid: [] for sid in by_id}
    for sid in sorted(by_id):
        for d in by_id[sid].get('depends', []):
            d = str(d)
            if d in by_id:
                adj[d].append(sid)
                indeg[sid] += 1
    order, ready = [], sorted(sid for sid in indeg if indeg[sid] == 0)
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
        ready.sort()
    if len(order) != len(by_id):
        issues.append('dag_cycle:' + ','.join(sorted(set(by_id) - set(order))))
    # D3 检索省重
    sids = sorted(by_id)
    for i in range(len(sids)):
        for j in range(i + 1, len(sids)):
            a, b = by_id[sids[i]], by_id[sids[j]]
            dep_related = (sids[j] in [str(x) for x in a.get('depends', [])] or
                           sids[i] in [str(x) for x in b.get('depends', [])])
            ta = {str(t).lower() for t in a.get('search_terms', [])}
            tb = {str(t).lower() for t in b.get('search_terms', [])}
            sa = {str(x) for x in a.get('source_scope', [])}
            sb = {str(x) for x in b.get('source_scope', [])}
            ov = jaccard(ta, tb)
            if ov > 0.7 and sa == sb:
                if dep_related:
                    recovery.append(f'reuse_allowed:{sids[i]}/{sids[j]} 有依赖关系，复用检索合规')
                else:
                    issues.append(f'redundant_search:{sids[i]}/{sids[j]}:overlap={ov:.2f}')
    # D7 并行组
    groups = {}
    for sid in sids:
        g = str(by_id[sid].get('parallel_group', ''))
        if g:
            groups.setdefault(g, []).append(sid)
    for g in sorted(groups):
        members = groups[g]
        for sid in members:
            for d in by_id[sid].get('depends', []):
                if str(d) in members:
                    issues.append(f'parallel_with_dependency:{g}:{sid}->{d}')
    # D5 前瞻协议
    pissues = []
    if not protocol.get('frozen_before_run'):
        pissues.append('not_frozen_before_run（事后协议不算前瞻）')
    if not protocol.get('inclusion'):
        pissues.append('inclusion_missing')
    if not protocol.get('exclusion'):
        pissues.append('exclusion_missing')
    for i, lg in enumerate(protocol.get('search_log', []), 1):
        if not str(lg.get('query', '')).strip() or not str(lg.get('source', '')).strip():
            pissues.append(f'search_log{i}_incomplete')
        if not isinstance(lg.get('hits'), int) or not isinstance(lg.get('kept'), int):
            pissues.append(f'search_log{i}_counts_missing')
        elif lg['kept'] > lg['hits']:
            pissues.append(f'search_log{i}_kept_gt_hits')
    issues.extend(pissues)
    # D6 边界禁则（全文扫描，否定语境豁免）
    blob = json.dumps(data, ensure_ascii=False)
    for m in FORBIDDEN.finditer(blob):
        ctx = blob[max(0, m.start() - 30):m.start()]
        if not NEGATION.search(ctx):
            issues.append(f'forbidden_claim:{m.group(0)}')
    rows = [['plan', len(subs), len(valid_aspects), len(order),
             'FAIL' if issues else 'PASS', '; '.join(issues)]]
    with open(os.path.join(outdir, 'dag_audit.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['scope', 'subquestions', 'aspects', 'topo_order_len', 'verdict', 'issues'])
        w.writerows(rows)
    with open(os.path.join(outdir, 'execution_order.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['order', 'subq_id', 'depends', 'parallel_group'])
        for i, sid in enumerate(order, 1):
            s = by_id[sid]
            w.writerow([i, sid, ','.join(str(x) for x in s.get('depends', [])),
                        s.get('parallel_group', '')])
    summary = {'subquestions': len(subs), 'aspects': len(valid_aspects),
               'topo_complete': len(order) == len(by_id),
               'blocking': len(issues), 'recovery': len(recovery),
               'status_hint': 'success' if not issues else 'partial'}
    json.dump(summary, open(os.path.join(outdir, 'plan_summary.json'), 'w'),
              ensure_ascii=False, indent=2)
    json.dump(recovery, open(os.path.join(outdir, 'plan_recovery.json'), 'w'),
              ensure_ascii=False, indent=2)
    print(f'research_dag_audit: subquestions={len(subs)} aspects={len(valid_aspects)} '
          f'topo={len(order)}/{len(by_id)} blocking={len(issues)} recovery={len(recovery)}')
    sys.exit(0 if not issues else 1)


if __name__ == '__main__':
    main()