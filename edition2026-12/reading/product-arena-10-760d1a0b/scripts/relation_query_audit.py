#!/usr/bin/env python3
"""relation_query_audit.py — 关系证据审计 + 真实图查询执行 + 增量更新核验

本题修订段硬约束：
  * 「给出**至少 3 个实际执行的查询**及其结果和证据」→ 查询必须真跑图，不是写示例
  * 「不能把不同论文的条件、样本和数值结果**合成一个结论**」
  * 「每个实质节点/边使用独立论文 source_id、paragraph_id 及原文短引」
  * 「位置是 JATS 段落 ID，不是 PDF 页码」
  * 「未报告和源内冲突明确保留」

四段能力：
  A 关系审计：类型/方向/适用条件与原文一致；共现≠因果；转述与推断分级；
    每条边独立证据回查；**跨篇边必须标条件边界**，不得合成结论。
  B 真实查询：在真实邻接表上执行 ≥3 个查询（邻居/类型过滤/条件筛选/路径/证据回链），
    输出结果子图 + 每条结果的支撑证据；零结果如实登记不臆造。
  C 增量更新：新论文加入后既有 entity_id 必须保持不变，新增/合并/冲突分类留痕。
  D 导出：nodes.csv / edges.csv / graph.json（可读可复用）。

用法:
  python3 relation_query_audit.py --entities entities.json --edges edges.json
        --queries queries.json --corpus /input --out . [--min-queries 3]
  python3 relation_query_audit.py --entities ... --edges ... --queries ...
        --corpus /input --out . --baseline-entities old_entities.json   # 增量核验

queries.json:
  [{"qid":"q1","kind":"neighbors|type_filter|condition_filter|path|evidence_lookup",
    "question":"真实问句","params":{"entity_id":"e1","relation":"uses"},
    "expect_min":1}]

产物: edges_audit.csv / query_results.csv / query_subgraph.json /
      incremental_log.csv / nodes.csv / edges.csv / graph.json / relation_stats.json
退出码: 0 通过 / 1 有阻断 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import deque

SCRIPT_VERSION = '1.0.0'

REL_TYPES = {'uses', 'measures', 'improves', 'causes', 'compared_with',
             'part_of', 'reports', 'supports', 'contradicts', 'same_as'}
CERTAINTY = {'direct', 'transcribed', 'inferred'}
# 共现线索词：只有这些不足以建因果边
COOC_ONLY = re.compile(
    r'\b(?:also|both|together|along with|as well as|meanwhile|in addition)\b|'
    r'同时|此外|并且|以及|一并', re.I)
# 因果断言词：建 causes 边需要原文有明确因果表述
CAUSAL_CUE = re.compile(
    r'\b(?:caus\w*|lead\w* to|led to|result\w* in|trigger\w*|induc\w*|driv\w*|'
    r'because|due to|attribut\w*|thereby|hence|thus|therefore|owing to|'
    r'responsible for)\b|导致|引起|造成|归因|因此|从而|使得', re.I)
# 比较/优于断言词
COMPARE_CUE = re.compile(
    r'\b(?:higher|lower|better|worse|outperform\w*|superior|inferior|exceed\w*|'
    r'improv\w*|enhanc\w*|reduc\w*|increas\w*|decreas\w*|gain\w*|'
    r'compared (?:with|to)|relative to|versus|vs\.?|than)\b|'
    r'优于|高于|低于|相比|对比|提升|改善|提高|降低', re.I)
BANNED_LOCATOR_KEYS = {'page', 'pdf_page', 'page_number', 'pageno', 'page_no', 'pages'}
WS = re.compile(r'\s+')


def norm(s):
    return WS.sub(' ', (s or '').strip())


def load_json(p, default=None):
    if not p or not os.path.isfile(p):
        return default
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def build_index(corpus):
    index = {}

    def ingest(sid, paras):
        b = index.setdefault(str(sid), {})
        for it in paras or []:
            if isinstance(it, dict):
                pid = str(it.get('paragraph_id') or it.get('para_id')
                          or it.get('id') or it.get('pid') or '')
                txt = it.get('text') or it.get('content') or it.get('body') or ''
                if isinstance(txt, list):
                    txt = ' '.join(str(x) for x in txt)
                if pid and txt:
                    b[pid] = str(txt)

    mat = load_json(os.path.join(corpus, 'material.json'))
    if isinstance(mat, dict):
        papers = mat.get('papers') or mat.get('documents') or mat.get('sources')
        if isinstance(papers, list):
            for p in papers:
                sid = p.get('source_id') or p.get('id') or p.get('doi')
                if sid:
                    ingest(sid, p.get('paragraphs') or p.get('paras'))
        for k, v in mat.items():
            if isinstance(v, dict) and (v.get('paragraphs') or v.get('paras')):
                ingest(k, v.get('paragraphs') or v.get('paras'))
        if isinstance(mat.get('paragraphs'), list):
            by = {}
            for it in mat['paragraphs']:
                if isinstance(it, dict):
                    by.setdefault(str(it.get('source_id', '')), []).append(it)
            for sid, ps in by.items():
                if sid:
                    ingest(sid, ps)
    elif isinstance(mat, list):
        by = {}
        for it in mat:
            if isinstance(it, dict):
                by.setdefault(str(it.get('source_id', '')), []).append(it)
        for sid, ps in by.items():
            if sid:
                ingest(sid, ps)
    for fn, fb in (('primary-material.json', 'primary'),
                   ('secondary-material.json', 'secondary')):
        d = load_json(os.path.join(corpus, fn))
        if isinstance(d, dict):
            ingest(d.get('source_id') or d.get('id') or fb,
                   d.get('paragraphs') or d.get('paras') or d.get('body'))
        elif isinstance(d, list):
            ingest(fb, d)
    return {k: v for k, v in index.items() if v}


def doi_map(corpus):
    man = load_json(os.path.join(corpus, 'corpus-manifest.json'), {})
    out = {}
    if isinstance(man, dict):
        papers = man.get('papers') or man.get('sources') or []
        if isinstance(papers, list):
            for p in papers:
                if isinstance(p, dict):
                    sid = str(p.get('source_id') or p.get('id') or '')
                    if sid:
                        out[sid] = str(p.get('doi') or '')
    return out


def verify_ev(ev, index, min_len=12):
    sid = str(ev.get('source_id') or '')
    pid = str(ev.get('paragraph_id') or '')
    q = (ev.get('quote') or '').strip()
    banned = [k for k in ev if k.lower() in BANNED_LOCATOR_KEYS]
    if banned:
        return 'pdf_page_violation', f'证据含 PDF 页码字段 {",".join(banned)}', True
    if not sid or not pid:
        return 'missing_locator', '证据缺 source_id/paragraph_id', True
    if sid not in index:
        return 'unknown_source', f'source_id 不在材料中：{sid}', True
    if pid not in index[sid]:
        return 'unknown_paragraph', f'paragraph_id 不存在：{pid}', True
    if len(q) < min_len:
        return 'too_short', f'证据短引过短（{len(q)}）', True
    pt = index[sid][pid]
    if q in pt:
        return 'exact', '声明段落逐字命中', False
    if norm(q) in norm(pt):
        return 'whitespace', '空白排布差异命中', False
    # 是否在本篇别段
    for other, txt in index[sid].items():
        if other != pid and (q in txt or norm(q) in norm(txt)):
            return 'wrong_paragraph', f'原文实在 {other}，声明 {pid} 错位', True
    return 'mismatch', '声明段落未找到该短引', True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--entities', required=True)
    ap.add_argument('--edges', required=True)
    ap.add_argument('--queries', required=True)
    ap.add_argument('--corpus', required=True)
    ap.add_argument('--out', default='.')
    ap.add_argument('--min-queries', type=int, default=3)
    ap.add_argument('--baseline-entities', default=None)
    a = ap.parse_args()

    ents = load_json(a.entities)
    edges = load_json(a.edges)
    queries = load_json(a.queries)
    if not all(isinstance(x, list) for x in (ents, edges, queries)):
        print('ERROR entities/edges/queries 必须为可解析 JSON 数组', file=sys.stderr)
        return 2
    if not os.path.isdir(a.corpus):
        print(f'ERROR corpus 目录不存在: {a.corpus}', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    index = build_index(a.corpus)
    if not index:
        print('ERROR 未能从真实材料建段落索引', file=sys.stderr)
        return 2
    dmap = doi_map(a.corpus)

    ent = {}
    for e in ents:
        loc = e.get('locator') or {}
        ent[e.get('entity_id', '')] = {
            'name': e.get('name', ''), 'type': (e.get('type') or '').lower(),
            'sid': str(loc.get('source_id') or e.get('source_id') or ''),
            'pid': str(loc.get('paragraph_id') or e.get('paragraph_id') or ''),
            'quote': e.get('quote') or '', 'certainty': e.get('certainty') or '',
        }

    problems, erows = [], []
    adj = {}
    n_cross = n_cooc = n_no_cond = 0
    valid_edges = []
    for i, ed in enumerate(edges):
        eid = ed.get('edge_id') or f'edge{i+1}'
        h, t = ed.get('head') or ed.get('from', ''), ed.get('tail') or ed.get('to', '')
        rel = (ed.get('relation') or ed.get('type') or '').strip().lower()
        cond = (ed.get('condition') or '').strip()
        cert = (ed.get('certainty') or '').strip().lower()
        evs = ed.get('evidence')
        if isinstance(evs, dict):
            evs = [evs]
        if not evs:
            # 兼容单证据扁平写法
            loc = ed.get('locator') or {}
            if loc or ed.get('quote'):
                evs = [{'source_id': loc.get('source_id') or ed.get('source_id'),
                        'paragraph_id': loc.get('paragraph_id') or ed.get('paragraph_id'),
                        'quote': ed.get('quote') or ed.get('evidence') or ''}]
            else:
                evs = []
        issues = []
        if h not in ent or t not in ent:
            issues.append('端点实体不存在')
        if h == t:
            issues.append('自环')
        if rel not in REL_TYPES:
            issues.append(f'关系类型未登记：{rel or "空"}')
        if cert not in CERTAINTY:
            issues.append(f'certainty 缺失或越界：{cert or "空"}')
        if not evs:
            issues.append('边无证据')

        grades, ev_ok = [], 0
        joined_q = ''
        for ev in evs:
            g, note, blk = verify_ev(ev, index)
            grades.append(g)
            joined_q += ' ' + (ev.get('quote') or '')
            if blk:
                issues.append(f'证据 {g}：{note}')
            else:
                ev_ok += 1

        # 共现≠因果
        if rel == 'causes':
            if not CAUSAL_CUE.search(joined_q):
                issues.append('causes 边但证据无明确因果表述：共现不构成因果')
                n_cooc += 1
            elif COOC_ONLY.search(joined_q) and not CAUSAL_CUE.search(joined_q):
                issues.append('证据只有共现线索词')
                n_cooc += 1
        if rel in ('improves', 'compared_with') and not COMPARE_CUE.search(joined_q):
            issues.append(f'{rel} 边但证据无比较/优于表述')
            n_cooc += 1

        # 跨篇边：必须标适用条件，且不得合成结论
        hs = ent.get(h, {}).get('sid', '')
        ts = ent.get(t, {}).get('sid', '')
        hd, td = dmap.get(hs, hs), dmap.get(ts, ts)
        cross = bool(hd and td and hd != td)
        if cross:
            n_cross += 1
            if not cond:
                issues.append('跨篇边缺 condition：不同论文的条件/样本/数值不得合成一个结论')
                n_no_cond += 1
            if not ed.get('scope_note') and not cond:
                issues.append('跨篇边未标条件边界说明')
        if cert == 'inferred' and not ed.get('inference_basis'):
            issues.append('inferred 边未给推断依据')
        if cert == 'transcribed' and not ed.get('transcribed_from'):
            issues.append('transcribed 边未标转述来源（他人综述转述非作者自述）')

        is_block = bool(issues)
        if is_block:
            problems.append(f'{eid}: ' + '；'.join(issues))
        else:
            valid_edges.append(ed)
            adj.setdefault(h, []).append((t, rel, eid, cond, cert))
            adj.setdefault(t, []).append((h, rel, eid, cond, cert))
        erows.append([eid, h, t, rel, 'cross_paper' if cross else 'within_paper',
                      cond[:120], cert, len(evs), ev_ok,
                      ','.join(grades), 'yes' if is_block else 'no',
                      '；'.join(issues)[:400]])

    # ---------- B 真实查询执行 ----------
    qrows = []
    subgraph = {}
    n_empty = n_unmet = 0
    edge_by_id = {}
    for i, ed in enumerate(edges):
        edge_by_id[ed.get('edge_id') or f'edge{i+1}'] = ed
    for q in queries:
        qid = q.get('qid', '')
        kind = (q.get('kind') or '').strip().lower()
        params = q.get('params') or {}
        expect_min = q.get('expect_min', 0)
        hits, used_edges, note = [], [], ''
        if kind == 'neighbors':
            e0 = params.get('entity_id', '')
            if e0 not in ent:
                note = f'查询实体不存在：{e0}'
            else:
                for (nb, rel, eid2, cond, cert) in sorted(adj.get(e0, [])):
                    hits.append(nb)
                    used_edges.append(eid2)
                note = f'邻接表真实遍历 {e0}'
        elif kind == 'type_filter':
            rel_want = (params.get('relation') or '').lower()
            for eid2, ed in sorted(edge_by_id.items()):
                r = (ed.get('relation') or ed.get('type') or '').lower()
                if r == rel_want and eid2 in {x[2] for v in adj.values() for x in v}:
                    hits.append(f"{ed.get('head') or ed.get('from')}->{ed.get('tail') or ed.get('to')}")
                    used_edges.append(eid2)
            note = f'按关系类型 {rel_want} 过滤有效边'
        elif kind == 'condition_filter':
            kw = norm(params.get('condition_contains', '')).lower()
            for eid2, ed in sorted(edge_by_id.items()):
                c = norm(ed.get('condition') or '').lower()
                if kw and kw in c and eid2 in {x[2] for v in adj.values() for x in v}:
                    hits.append(eid2)
                    used_edges.append(eid2)
            note = f'按适用条件包含「{kw}」筛选'
        elif kind == 'path':
            s, t = params.get('src', ''), params.get('dst', '')
            if s not in ent or t not in ent:
                note = '路径端点不存在'
            else:
                prev = {s: None}
                dq = deque([s])
                while dq:
                    cur = dq.popleft()
                    if cur == t:
                        break
                    for (nb, rel, eid2, cond, cert) in sorted(adj.get(cur, [])):
                        if nb not in prev:
                            prev[nb] = (cur, eid2)
                            dq.append(nb)
                if t in prev:
                    chain, cur = [], t
                    while prev[cur] is not None:
                        p, eid2 = prev[cur]
                        chain.append(eid2)
                        used_edges.append(eid2)
                        cur = p
                    chain.reverse()
                    hits = chain
                    note = f'BFS 真实最短路径 {s}->{t}，{len(chain)} 跳'
                else:
                    note = f'{s} 与 {t} 在有效边子图中不连通'
        elif kind == 'evidence_lookup':
            e0 = params.get('entity_id', '')
            if e0 in ent:
                v = ent[e0]
                hits = [f"{v['sid']}#{v['pid']}"]
                note = '节点证据定位回查'
            else:
                note = f'实体不存在：{e0}'
        else:
            note = f'未支持的查询类型：{kind}'

        hits = list(dict.fromkeys(hits))
        # 每条结果附支撑证据
        ev_ref = []
        for eid2 in used_edges:
            ed = edge_by_id.get(eid2, {})
            evs = ed.get('evidence') or []
            if isinstance(evs, dict):
                evs = [evs]
            for ev in evs:
                ev_ref.append(f"{eid2}:{ev.get('source_id')}#{ev.get('paragraph_id')}")
        if kind == 'neighbors' and hits:
            for nb in hits:
                v = ent.get(nb, {})
                ev_ref.append(f"{nb}:{v.get('sid')}#{v.get('pid')}")

        # expect_min=0 是**预期无结果**的合法查询（如验证跨篇不连通、
        # 展示"无法确定的关系"）。这是题面要求的诚实展示，不是召回失败。
        expects_none = (expect_min == 0 and 'expect_min' in q)
        if not hits and expects_none:
            state = 'expected_no_relation'
            handling = ('预期无结果并已证实：如实登记两对象间无有效证据路径，'
                        '不臆造跨篇关系')
        elif not hits:
            state = 'no_result'
            n_empty += 1
            handling = '零结果：如实登记，不臆造节点或边；建议复核实体对齐与关系证据'
        elif expect_min and len(hits) < expect_min:
            state = 'below_expectation'
            n_unmet += 1
            handling = f'命中 {len(hits)} < 期望 {expect_min}：登记召回不足待复核'
        else:
            state = 'answered_with_evidence'
            handling = '真实执行命中并附支撑证据定位'
        qrows.append([qid, kind, (q.get('question') or '').replace('\n', ' ')[:150],
                      len(hits), ','.join(map(str, hits))[:200],
                      ','.join(dict.fromkeys(used_edges))[:150],
                      ','.join(dict.fromkeys(ev_ref))[:250],
                      state, handling, note[:150]])
        subgraph[qid] = {'kind': kind, 'hits': hits,
                         'edges': list(dict.fromkeys(used_edges)),
                         'evidence_refs': list(dict.fromkeys(ev_ref)),
                         'state': state}

    # ---------- C 增量更新核验 ----------
    irows = []
    id_changed = 0
    base = load_json(a.baseline_entities)
    if isinstance(base, list):
        bmap = {e.get('entity_id', ''): e for e in base}
        nmap = ent
        for bid, be in sorted(bmap.items()):
            if bid not in nmap:
                irows.append([bid, 'removed', '既有节点在增量后消失',
                              'yes', '增量更新不得删除既有节点编号'])
                id_changed += 1
                problems.append(f'增量违规：既有 entity_id {bid} 消失')
                continue
            bn = be.get('name', '')
            nn = nmap[bid]['name']
            if norm(bn) != norm(nn):
                irows.append([bid, 'renamed', f'{bn} -> {nn}', 'no',
                              '名称更新但编号保持，属合法修订'])
            else:
                irows.append([bid, 'kept', '编号与名称保持', 'no', '既有节点稳定'])
        for nid in sorted(set(nmap) - set(bmap)):
            irows.append([nid, 'added', f"新增来自 {nmap[nid]['sid']}", 'no',
                          '新论文新增节点，带独立来源'])
    else:
        irows.append(['(none)', 'not_checked', '未提供 --baseline-entities', 'no',
                      '本次未做增量核验；如需增量能力请提供基线实体表'])

    # ---------- D 导出 ----------
    nodes_out = [[eid, v['name'], v['type'], v['sid'], v['pid'],
                  v['certainty'], (v['quote'] or '').replace('\n', ' ')[:200]]
                 for eid, v in sorted(ent.items())]
    edges_out = [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[10]] for r in erows]

    n_e = len(edges)
    checks = [
        ('edges_counted', n_e, len(erows)),
        ('edge_blocking_zero', 0, sum(1 for r in erows if r[10] == 'yes')),
        ('cooccurrence_as_causal_zero', 0, n_cooc),
        ('cross_edge_without_condition_zero', 0, n_no_cond),
        ('queries_executed_ge_min', 1, 1 if len(queries) >= a.min_queries else 0),
        ('queries_counted', len(queries), len(qrows)),
        ('query_no_result_zero', 0, n_empty),
        ('query_below_expectation_zero', 0, n_unmet),
        ('incremental_ids_stable', 0, id_changed),
        ('nodes_exported_eq_entities', len(ents), len(nodes_out)),
    ]
    fails = [c for c in checks if c[1] != c[2]]
    empty = (n_e == 0 and not ents)
    stats = {
        'script_version': SCRIPT_VERSION,
        'status_hint': 'empty_input' if empty else (
            'partial' if fails or problems else 'success'),
        'counts': {'entities': len(ents), 'edges': n_e,
                   'valid_edges': len(valid_edges), 'cross_paper_edges': n_cross,
                   'cooccurrence_blocks': n_cooc, 'cross_without_condition': n_no_cond,
                   'queries_executed': len(qrows), 'query_no_result': n_empty,
                   'query_below_expectation': n_unmet,
                   'incremental_id_violations': id_changed},
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems and not empty,
        'problems': problems + (['输入为空：未产出实质审计'] if empty else []),
        'limits': [
            '因果/比较判定依据原文线索词，非语义模型；隐式因果表述可能漏判',
            '查询在**有效边**子图上执行，被阻断的边不参与查询（如实反映可用图谱）',
            '位置口径为 JATS paragraph_id，拒绝任何 PDF 页码字段',
            '不推断线性化公式数值，不合成跨篇数值结论',
        ],
    }

    def dump(name, header, data):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)

    dump('edges_audit.csv',
         ['edge_id', 'head', 'tail', 'relation', 'scope', 'condition', 'certainty',
          'evidence_count', 'evidence_verified', 'evidence_grades', 'blocking', 'issues'], erows)
    dump('query_results.csv',
         ['qid', 'kind', 'question', 'hit_count', 'hits', 'edges_used',
          'evidence_refs', 'state', 'handling', 'execution_note'], qrows)
    dump('incremental_log.csv',
         ['entity_id', 'change', 'detail', 'blocking', 'note'], irows)
    dump('nodes.csv',
         ['entity_id', 'name', 'type', 'source_id', 'paragraph_id', 'certainty', 'quote'],
         nodes_out)
    dump('edges.csv',
         ['edge_id', 'head', 'tail', 'relation', 'scope', 'condition', 'certainty', 'blocking'],
         edges_out)
    with open(os.path.join(a.out, 'query_subgraph.json'), 'w', encoding='utf-8') as f:
        json.dump(subgraph, f, ensure_ascii=False, indent=2)
    with open(os.path.join(a.out, 'graph.json'), 'w', encoding='utf-8') as f:
        json.dump({'nodes': [dict(zip(
            ['entity_id', 'name', 'type', 'source_id', 'paragraph_id', 'certainty', 'quote'], r))
            for r in nodes_out],
            'edges': [dict(zip(
                ['edge_id', 'head', 'tail', 'relation', 'scope', 'condition',
                 'certainty', 'blocking'], r)) for r in edges_out],
            'provenance': {'location_scheme': 'organizer_jats_paragraph_id',
                           'pdf_page_numbers': 'not_available_in_this_package',
                           'script_version': SCRIPT_VERSION}},
            f, ensure_ascii=False, indent=2)
    with open(os.path.join(a.out, 'relation_stats.json'), 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print(f'relations: edges={n_e} valid={len(valid_edges)} cross={n_cross} '
          f'cooc_blocks={n_cooc} no_cond={n_no_cond} | queries={len(qrows)} '
          f'no_result={n_empty} below_exp={n_unmet} | incremental_violations={id_changed}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:20]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())