#!/usr/bin/env python3
"""note_link_retrieve.py — 笔记结构化验收 + 关联依据判定 + 真实检索验证

拦截题面点名的三类失败：
  1. 笔记退化为摘抄：无结构、无来源定位，写完即沉底
  2. 知识关联依赖关键词重合：仅共享一个术语就把批注连成一片（过度连接）
  3. 沉淀条目检索不到：召回不足与误召回无处置

三段判定：
  A 结构层：每条笔记必须有 schema 槽位（问题/方法/结论/可复用/疑点之一）
            + 至少一个支撑锚点 anno_id，且该锚点必须在 anchors.csv 中非 blocking。
            纯摘抄（正文与 quote 高度重合且无判词）判 degradation。
  B 关联层：每条边必须给 basis_kind + 依据实体。只靠 1 个共享术语 -> over_link 阻断；
            要求 >=2 个**非停用**共享实体，或有显式语义关系（supports/contradicts/extends）。
            同时算图密度，密度超阈值提示过度连接。
  C 检索层：对给定真实问题跑倒排检索，记录命中 kid 与其原文回链；
            零召回记 recall_gap，命中但无原文支撑记 false_recall。

用法:
  python3 note_link_retrieve.py --notes notes.json --links links.json
        --anchors anchors.csv --questions questions.json --out .
        [--max-density 0.35] [--min-shared 2]

产物: notes_audit.csv / links_audit.csv / retrieval_log.csv / knowledge_stats.json
退出码: 0 通过 / 1 有阻断 / 2 输入不可用
"""
import argparse
import csv
import json
import math
import os
import re
import sys

SCRIPT_VERSION = '1.0.0'

# 必须是**有序**序列：用 set 会因 Python 哈希随机化导致跨进程输出顺序不同，
# 表现为"同输入换机器结果就不同"（题面点名的不可复现）。实测已捕获此 bug。
SLOTS = ('question', 'method', 'conclusion', 'reusable', 'doubt')
SLOT_SET = frozenset(SLOTS)
REL_KINDS = {'supports', 'contradicts', 'extends', 'shares_entity', 'same_source'}
# 领域高频停用词：共享这些不算关联依据（否则一个术语连成一片）
STOP = set('''方法 结果 结论 研究 分析 数据 实验 影响 问题 系统 模型 效果 提高 降低
paper study method result conclusion analysis data experiment effect improve
the and for with using based approach proposed results show that this
cell cells battery material materials performance high low'''.split())
# 路径/扩展名碎片与英文虚词：不是知识实体。若计入共享实体，
# 所有同源 PDF 笔记都会因 papers/pdf 连成一片 —— 换个形式的过度连接。
PATH_STOP = set('''papers notes clips lib pdf docx csv html md txt json png jpg
input output work src docs data files file fig figs table tables'''.split())
FUNC_STOP = set('''was were is are be been being has have had does did do
will would can could should may might must shall
and or but not nor yet so than then thus also
its its it they them their there here where which who whom whose
what when how why all any both each few more most other some such
only own same too very just now under over above below between during
after before while about into through out off again further once
been being am pm et al via per vs onto upon within without across
this that these those with from for the a an of in on at to by as'''.split())
STOP |= PATH_STOP | FUNC_STOP

WORD = re.compile(r'[A-Za-z][A-Za-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}')
# 中文按 2-gram 切，解决中文问句与英文正文/标签的跨语言召回
CJK = re.compile(r'[\u4e00-\u9fff]+')


def toks(s):
    s = s or ''
    out = [w.lower() for w in WORD.findall(s)]
    # 复合标签 residual_alkali / in_situ_xrd 拆成成分词，标签是关联的主要依据
    for comp in re.findall(r'[A-Za-z][A-Za-z0-9]*(?:[_\-][A-Za-z0-9]+)+', s):
        out.extend(p.lower() for p in re.split(r'[_\-]', comp) if len(p) > 2)
    return out


def content_toks(s):
    return {w for w in toks(s) if w not in STOP and len(w) > 2}


def entity_set(nt):
    """一条笔记的实体域 = schema 正文 + 标签 + 来源文件名 + 引文。
    标签是知识关联的显式依据，必须纳入，否则会把合法关联误判为无依据。"""
    parts = [str(nt.get(k) or '') for k in SLOTS]
    parts.append(' '.join(nt.get('tags') or []))
    parts.append(str(nt.get('source_file') or ''))
    parts.append(str(nt.get('quote') or ''))
    return content_toks(' '.join(parts))


def cjk_grams(s):
    out = set()
    for run in CJK.findall(s or ''):
        for i in range(len(run) - 1):
            out.add(run[i:i + 2])
    return out


def jaccard(a, b):
    return len(a & b) / max(1, len(a | b))


def load_json(p, default):
    if not p or not os.path.isfile(p):
        return default
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--notes', required=True)
    ap.add_argument('--links', required=True)
    ap.add_argument('--anchors', required=True)
    ap.add_argument('--questions', required=True)
    ap.add_argument('--out', default='.')
    ap.add_argument('--max-density', type=float, default=0.35)
    ap.add_argument('--max-degree', type=float, default=6.0)
    ap.add_argument('--min-shared', type=int, default=2)
    a = ap.parse_args()

    notes = load_json(a.notes, None)
    links = load_json(a.links, None)
    questions = load_json(a.questions, None)
    if notes is None or links is None or questions is None:
        print('ERROR notes/links/questions 必须为可解析 JSON', file=sys.stderr)
        return 2
    if not os.path.isfile(a.anchors):
        print('ERROR anchors.csv 不存在，请先跑 annotation_anchor.py', file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)

    anchor_ok, anchor_all = {}, {}
    with open(a.anchors, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            anchor_all[r['anno_id']] = r
            anchor_ok[r['anno_id']] = (r.get('blocking') == 'no')

    problems = []
    note_rows, note_by_id = [], {}
    for nt in notes:
        kid = nt.get('kid', '')
        note_by_id[kid] = nt
        slots = [s for s in SLOTS if (nt.get(s) or '').strip()]
        sup = nt.get('support_anno_ids') or []
        if isinstance(sup, str):
            sup = [x.strip() for x in sup.split(',') if x.strip()]
        missing = [s for s in sup if s not in anchor_all]
        blocked = [s for s in sup if s in anchor_ok and not anchor_ok[s]]
        good_sup = [s for s in sup if anchor_ok.get(s)]

        # 摘抄退化：正文与引文高度重合，且没有任何**独立于引文**的判词。
        # 关键：把原文照抄进 conclusion 槽只是套了 schema 的壳，
        # 形式上有槽位但实质仍是摘抄 —— 必须逐槽比对，不能只看槽位是否非空。
        quotes = str(nt.get('quote') or '')
        qt_set = content_toks(quotes)
        body = ' '.join(str(nt.get(s) or '') for s in SLOTS)
        jac = jaccard(content_toks(body), qt_set) if quotes else 0.0
        independent = []
        for s in ('conclusion', 'reusable', 'doubt'):
            val = (nt.get(s) or '').strip()
            if not val:
                continue
            vs = content_toks(val)
            if not vs:
                continue
            # 该槽位有 >=30% 自有内容（不在引文里）才算独立判断
            own = len(vs - qt_set) / len(vs)
            if own >= 0.30:
                independent.append(s)
        has_judgment = bool(independent)
        degraded = bool(quotes) and jac >= 0.85 and not has_judgment

        external = bool(nt.get('external'))
        issues = []
        if not slots:
            issues.append('无 schema 槽位：笔记退化为无结构摘抄')
        if not sup:
            issues.append('无支撑锚点：论断无来源定位')
        if missing:
            issues.append(f'支撑锚点不存在：{",".join(missing)}')
        if blocked:
            issues.append(f'支撑锚点自身阻断：{",".join(blocked)}')
        if degraded:
            issues.append(f'纯摘抄（与引文 jaccard={jac:.2f}，'
                          f'无独立于引文的判词内容；套 schema 壳不算结构化）')
        if external and not nt.get('external_reason'):
            issues.append('标 external 但未说明理由，不得入库为事实')
        blocking = bool(issues) and not (external and not sup and slots)
        if blocking:
            problems.append(f'{kid}: ' + '；'.join(issues))
        note_rows.append([kid, ','.join(slots), len(sup), len(good_sup),
                          f'{jac:.3f}', 'yes' if degraded else 'no',
                          'yes' if external else 'no',
                          'yes' if blocking else 'no', '；'.join(issues)[:300]])

    # ---------- B 关联层 ----------
    link_rows = []
    n_over = 0
    valid_edges = 0
    for lk in links:
        s, t = lk.get('src', ''), lk.get('dst', '')
        kind = (lk.get('basis_kind') or '').strip().lower()
        basis = lk.get('basis') or ''
        shared_declared = lk.get('shared_entities') or []
        if isinstance(shared_declared, str):
            shared_declared = [x.strip() for x in shared_declared.split(',') if x.strip()]
        issues = []
        if s not in note_by_id or t not in note_by_id:
            issues.append('端点 kid 不存在')
        if s == t:
            issues.append('自环')
        if kind not in REL_KINDS:
            issues.append(f'关联类型未登记：{kind or "空"}')
        if not basis:
            issues.append('无关联依据说明')

        # 真实共享实体：从两端实体域（正文+标签+来源+引文）算，不只信声明
        bs = entity_set(note_by_id.get(s, {}))
        bt = entity_set(note_by_id.get(t, {}))
        real_shared = sorted(bs & bt)
        # 声明的共享实体必须在两端实体域里真实出现（防编造依据）
        fake_decl = [x for x in shared_declared
                     if x.lower() not in bs and x.lower() not in bt]
        if fake_decl:
            issues.append(f'声明的共享实体在正文中不存在：{",".join(fake_decl)}')

        semantic = kind in ('supports', 'contradicts', 'extends')
        if kind == 'shares_entity' or not semantic:
            if len(real_shared) < a.min_shared:
                issues.append(f'过度连接：仅 {len(real_shared)} 个非停用共享实体 '
                              f'< {a.min_shared}（{",".join(real_shared) or "无"}）')
                n_over += 1
        if semantic and not real_shared and not basis:
            issues.append('语义关系但无共享实体也无依据')
        if kind == 'contradicts' and not lk.get('needs_review'):
            issues.append('矛盾关系必须标 needs_review 待人工确认')

        blocking = bool(issues)
        if not blocking:
            valid_edges += 1
        if blocking:
            problems.append(f'link {s}->{t}: ' + '；'.join(issues))
        link_rows.append([s, t, kind, len(real_shared),
                          ','.join(real_shared[:8]), basis.replace('\n', ' ')[:200],
                          'yes' if lk.get('needs_review') else 'no',
                          'yes' if blocking else 'no', '；'.join(issues)[:300]])

    n_nodes = len(notes)
    max_edges = n_nodes * (n_nodes - 1) / 2 if n_nodes > 1 else 1
    density = len(links) / max_edges if max_edges else 0.0
    # 小图天然高密度（5 节点一棵树就 0.4），固定阈值会误报。
    # 改用**平均度**为主判据：过度连接的实质是每条笔记连出的边过多。
    avg_degree = (2 * len(links) / n_nodes) if n_nodes else 0.0
    eff_max_density = a.max_density
    if n_nodes < 12:
        # 小图放宽到"接近完全图"才算异常，主判据交给平均度
        eff_max_density = max(a.max_density, 0.60)
    density_flag = density > eff_max_density
    degree_flag = avg_degree > a.max_degree
    if density_flag:
        problems.append(f'关联图密度 {density:.3f} > {eff_max_density:.2f}'
                        f'（n={n_nodes} 自适应阈值），疑过度连接')
    if degree_flag:
        problems.append(f'平均度 {avg_degree:.2f} > {a.max_degree}，每条笔记关联过多，疑过度连接')

    # ---------- C 检索层：真实倒排（词形 + 中文 2-gram 双通道） ----------
    index, cjk_index = {}, {}
    for nt in notes:
        kid = nt.get('kid', '')
        text = ' '.join(str(nt.get(k) or '') for k in SLOTS)
        text += ' ' + ' '.join(nt.get('tags') or [])
        text += ' ' + str(nt.get('source_file') or '')
        text += ' ' + str(nt.get('quote') or '')
        for w in sorted(set(toks(text))):
            index.setdefault(w, set()).add(kid)
        for g in sorted(cjk_grams(text)):
            cjk_index.setdefault(g, set()).add(kid)

    ret_rows = []
    n_gap = n_false = 0
    for q in questions:
        qid = q.get('qid', '')
        qt = q.get('question', '')
        expect = q.get('expect_kids') or []
        if isinstance(expect, str):
            expect = [x.strip() for x in expect.split(',') if x.strip()]
        # 全部遍历排序，保证跨进程/跨机器打分与排序完全确定
        qtoks = content_toks(qt)
        scores = {}
        for w in sorted(qtoks):
            for kid in sorted(index.get(w, ())):
                scores[kid] = scores.get(kid, 0) + 2.0   # 词形/标签命中权重高
        qg = cjk_grams(qt)
        for g in sorted(qg):
            for kid in sorted(cjk_index.get(g, ())):
                scores[kid] = scores.get(kid, 0) + 1.0   # 中文 2-gram 命中权重低
        ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:5]
        hits = [k for k, _ in ranked]
        channel = ('bilingual' if qtoks and qg else
                   'lexical' if qtoks else 'cjk_gram' if qg else 'none')
        # 命中项必须能回链到非阻断锚点
        traceable = []
        for k in hits:
            sup = note_by_id.get(k, {}).get('support_anno_ids') or []
            if isinstance(sup, str):
                sup = [x.strip() for x in sup.split(',') if x.strip()]
            if any(anchor_ok.get(x) for x in sup):
                traceable.append(k)
        recall = (len(set(hits) & set(expect)) / len(expect)) if expect else None
        if not hits:
            state = 'recall_gap'
            n_gap += 1
            handling = '零召回：登记缺口，建议补标签/同义词或人工补录，不臆造条目'
        elif not traceable:
            state = 'false_recall'
            n_false += 1
            handling = '命中但无原文支撑：判误召回，剔除或降级为待验证'
        elif expect and not (set(hits) & set(expect)):
            state = 'off_target'
            n_false += 1
            handling = '命中与预期不符：登记误召回，需复核标签与问句表述'
        else:
            state = 'hit_traceable'
            handling = '命中且可回链原文，记录 kid 与 anno_id'
        ret_rows.append([qid, qt.replace('\n', ' ')[:160], channel, len(hits),
                         ','.join(hits), ','.join(traceable),
                         ','.join(expect),
                         f'{recall:.3f}' if recall is not None else 'n/a',
                         state, handling])

    checks = [
        ('notes_counted', len(notes), len(note_rows)),
        ('unique_kids', len(notes), len({n.get('kid', '') for n in notes})),
        ('links_counted', len(links), len(link_rows)),
        ('questions_counted', len(questions), len(ret_rows)),
        ('note_blocking_zero', 0, sum(1 for r in note_rows if r[7] == 'yes')),
        ('link_blocking_zero', 0, sum(1 for r in link_rows if r[7] == 'yes')),
        ('over_link_zero', 0, n_over),
        ('recall_gap_zero', 0, n_gap),
        ('false_recall_zero', 0, n_false),
        ('density_within_limit', 1, 0 if density_flag else 1),
        ('avg_degree_within_limit', 1, 0 if degree_flag else 1),
    ]
    fails = [c for c in checks if c[1] != c[2]]
    stats = {
        'script_version': SCRIPT_VERSION,
        'counts': {'notes': len(notes), 'links': len(links), 'questions': len(questions),
                   'valid_edges': valid_edges, 'over_link': n_over,
                   'recall_gap': n_gap, 'false_recall': n_false,
                   'index_terms': len(index)},
        'graph': {'nodes': n_nodes, 'edges': len(links),
                  'density': round(density, 4),
                  'effective_max_density': eff_max_density,
                  'avg_degree': round(avg_degree, 3), 'max_degree': a.max_degree,
                  'density_formula': 'edges / (n*(n-1)/2)',
                  'small_graph_note': 'n<12 时密度阈值放宽至 0.60，过度连接主判据为平均度'},
        'checks': [{'check': k, 'expected': e, 'actual': v,
                    'result': 'PASS' if e == v else 'FAIL'} for k, e, v in checks],
        'all_pass': not fails and not problems,
        'problems': problems,
        'limits': [
            '共享实体判定基于词形重合与停用词表，非语义模型；跨语言同义不识别',
            'expect_kids 为调用方给出的检索期望，缺省时只判可回链性不判准确率',
            '密度阈值是过度连接的提示线，不是学术定论',
        ],
    }

    def dump(name, header, data):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fo:
            w = csv.writer(fo)
            w.writerow(header)
            w.writerows(data)

    dump('notes_audit.csv',
         ['kid', 'slots', 'support_count', 'good_support', 'quote_jaccard',
          'degraded', 'external', 'blocking', 'issues'], note_rows)
    dump('links_audit.csv',
         ['src', 'dst', 'basis_kind', 'real_shared_count', 'real_shared_sample',
          'basis', 'needs_review', 'blocking', 'issues'], link_rows)
    dump('retrieval_log.csv',
         ['qid', 'question', 'channel', 'hit_count', 'hit_kids', 'traceable_kids',
          'expect_kids', 'recall', 'state', 'handling'], ret_rows)
    with open(os.path.join(a.out, 'knowledge_stats.json'), 'w', encoding='utf-8') as fo:
        json.dump(stats, fo, ensure_ascii=False, indent=2)

    print(f'knowledge: notes={len(notes)} links={len(links)} density={density:.3f} '
          f'over_link={n_over} questions={len(questions)} gap={n_gap} false={n_false}')
    for k, e, v in checks:
        print(f"  [{'PASS' if e == v else 'FAIL'}] {k}: expected={e} actual={v}")
    for p in problems[:20]:
        print(f'  [PROBLEM] {p}')
    print('RESULT:', 'ALL PASS' if stats['all_pass'] else 'HAS ISSUES')
    return 0 if stats['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())