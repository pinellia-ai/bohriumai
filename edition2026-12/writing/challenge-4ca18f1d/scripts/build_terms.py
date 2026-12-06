#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三模式术语库处理器：audit / build / maintain。

设计原则（全部来自题面与官方 output-requirements.md 明文）：

① **不采信旧表自报的 status**。audit 与 maintain 都要**逐条重判** support_type：
   旧表说 collected 不算数，要重新把 quote 拿回材料里逐字回查，
   再按定义档位决定它到底该 collected 还是 pending。

② **不采信旧证据自报的 quote 与 support_type**。
   quote 要回查材料（quote_verbatim），support_type 要重新分类（classify_support）。
   编者转述（材料里查不到 / 含转述框架）→ 该条证据作废，术语降级 pending。

③ **不为凑数编造**。目标条数是范围控制，达不到就如实说明，
   **绝不生成空壳条目**。宁可 collected=4 也不写 6 条假表。

④ **合并只归并词形，不合并概念**。
   单复数 / 缩写 / 明确同义 → 可合并并记录旧 ID 去向；
   上位/下位概念（如 specific surface area vs BET surface area）→ **不合并**。

⑤ **四种读不到状态不混用**：missing / unread / access_failed / concept_mismatch。
   只有材料明确说明"概念确实不对应"才用 concept_mismatch。

⑥ **原始输出另存 raw/**，人工修订 actor=human 单独留痕。
"""
import json
import os
import re

import term_core as tc

# ---------------------------------------------------------------- 概念关系
# 明确的上位/下位或不同概念对，**不得强行合并**。
# 键是归一化英文单数形，值说明为什么不同。
# 这不是领域答案表，而是**合并的禁止清单**：判据要能拦住错误合并。
DISTINCT_CONCEPT_PAIRS = (
    (('specific surface area', 'bet surface area'),
     'BET 比表面积是比表面积按 BET 模型测得的下位量，上位/下位关系，不是同一概念'),
    (('specific surface area', 'brunauer emmett teller surface area'),
     'BET 比表面积是比表面积的一种测定方法所得量，上位/下位关系'),
    (('micropore', 'mesopore'), 'IUPAC 孔宽分类中互斥的两类孔'),
    (('micropore', 'macropore'), 'IUPAC 孔宽分类中互斥的两类孔'),
    (('mesopore', 'macropore'), 'IUPAC 孔宽分类中互斥的两类孔'),
    (('pore volume', 'pore size distribution'),
     '孔容是体积量，孔径分布是分布函数，量纲与概念均不同'),
    (('adsorption hysteresis', 'capillary condensation'),
     '毛细凝聚是滞后的一种成因，不是同一概念'),
)


def _ek(s):
    return tc.norm_key(tc.singularize(s or ''))


def concepts_distinct(a_en, b_en):
    """两个英文表达是否**明确属于不同概念**。命中则禁止合并。

    返回 (distinct: bool, reason: str)。
    """
    ka, kb = _ek(a_en), _ek(b_en)
    if not ka or not kb:
        return False, ''
    for (x, y), why in DISTINCT_CONCEPT_PAIRS:
        kx, ky = _ek(x), _ek(y)
        if (ka == kx and kb == ky) or (ka == ky and kb == kx):
            return True, why
    return False, ''


# ---------------------------------------------------------------- 证据重判
def regrade_evidence(ev_row, sources_by_id, source_texts):
    """**重新判定**一条证据，不采信它自报的 support_type。

    返回 {ok, verdict, row}：
      ok=False 表示这条证据不可用（引文查不到 / 来源不存在 / 是转述）。
      row 是修正后的证据行（support_type 与 concept_note 已重判）。
    """
    row = dict(ev_row)
    sid = row.get('source_id')
    quote = row.get('quote') or ''
    problems = []
    if sid not in sources_by_id:
        problems.append('source_id 不在来源索引中')
    vb = tc.quote_verbatim(quote, source_texts)
    if not vb['verbatim']:
        problems.append('引文在来源材料中逐字查不到')
    if vb['paraphrase_cues']:
        problems.append('引文含编者转述框架：%s' % '、'.join(vb['paraphrase_cues']))
    # excerpt_id 必须真实存在于该来源
    src = sources_by_id.get(sid) or {}
    ex_ids = {e.get('excerpt_id') for e in src.get('excerpts', []) or []}
    eid = row.get('excerpt_id')
    if eid and ex_ids and eid not in ex_ids:
        problems.append('excerpt_id %s 在该来源中不存在' % eid)
    row['verbatim'] = vb['verbatim']
    row['verbatim_checked'] = True
    if problems:
        row['rejected_reasons'] = problems
        return {'ok': False, 'problems': problems, 'row': row}
    return {'ok': True, 'problems': [], 'row': row}


def grade_for_term(term, ev_rows, sources_by_id, source_texts):
    """给一个术语重判所有证据 → 决定 status。

    **这是 audit/maintain 的核心**：旧表 status 完全不作数。
    返回 {status, status_reason, evidence, rejected, best_support}。
    """
    good, rejected = [], []
    for e in ev_rows:
        r = regrade_evidence(e, sources_by_id, source_texts)
        if not r['ok']:
            rejected.append(r['row'])
            continue
        row = r['row']
        cls = tc.classify_support(row.get('quote', ''), term.get('zh', ''),
                                  term.get('en', ''))
        row['support_type'] = cls['support_type']
        row['support_cues'] = cls['cues']
        row['concept_note'] = cls['note']
        good.append(row)
    st = tc.term_status(good)
    if rejected and not good:
        st['status_reason'] = ('原有证据全部不可用（%s），需重新取证'
                               % '；'.join(sorted({p for r in rejected
                                                  for p in r['rejected_reasons']})))
    elif rejected:
        st['status_reason'] += '；另有 %d 条旧证据被剔除' % len(rejected)
    return {'status': st['status'], 'status_reason': st['status_reason'],
            'evidence': good, 'rejected': rejected,
            'best_support': st['best_support']}


# ---------------------------------------------------------------- 索引工具
def index_sources(sources_obj):
    return {s.get('source_id'): s
            for s in (sources_obj or {}).get('sources', []) or []
            if s.get('source_id')}


def all_source_texts(sources_obj, cards):
    """可回查的原文池：excerpts + 来源卡正文。

    **来源卡与 sources.json 是同一份材料的两种形态**，
    都放进回查池是为了让 quote 有处可查，**不是把它们算成两个来源**。
    """
    texts = []
    for s in (sources_obj or {}).get('sources', []) or []:
        for ex in s.get('excerpts', []) or []:
            if ex.get('quote'):
                texts.append(ex['quote'])
    for name in sorted(cards or {}):
        texts.append(cards[name])
    return texts


def evidence_for(term_id, ev_rows):
    return [e for e in ev_rows if e.get('term_id') == term_id]


# ---------------------------------------------------------------- 术语装配
TERM_FIELDS = ('term_id', 'zh', 'en', 'subfield', 'definition',
               'usage_boundary', 'aliases', 'evidence_ids', 'status',
               'status_reason')


def shape_term(t):
    """按官方字段清单整形。**字段一个不少**，缺的给空值而不是省略。"""
    out = {}
    for f in TERM_FIELDS:
        v = t.get(f)
        if f == 'aliases' or f == 'evidence_ids':
            out[f] = list(v or [])
        else:
            out[f] = v if v is not None else ''
    return out


def next_term_id(used):
    """分配新 ID，**不与既有 ID 冲突**（旧 ID 尽量保留）。"""
    n = 1
    while 'T%02d' % n in used:
        n += 1
    return 'T%02d' % n


# ---------------------------------------------------------------- audit
def run_audit(pkg):
    """核对旧表：逐条重判 → 找重复词形 → 报中英对应问题 → 分表。

    **不采信旧表 status**，也**不自动合并**（只给候选 + 依据）。
    """
    lib = pkg.get('existing_library') or {}
    old_terms = lib.get('terms', []) or []
    old_ev = (pkg.get('existing_evidence') or {}).get('evidence', []) or []
    sobj = pkg.get('sources')
    by_id = index_sources(sobj)
    texts = all_source_texts(sobj, pkg.get('source_cards'))
    changes, issues = [], []

    graded = {}
    all_good, all_rejected = [], []
    for t in old_terms:
        tid = t.get('term_id')
        g = grade_for_term(t, evidence_for(tid, old_ev), by_id, texts)
        graded[tid] = g
        all_good.extend(g['evidence'])
        all_rejected.extend(g['rejected'])
        nt = dict(t)
        nt['status'] = g['status']
        nt['status_reason'] = g['status_reason']
        nt['evidence_ids'] = [e['evidence_id'] for e in g['evidence']
                              if e.get('evidence_id')]
        graded[tid]['term'] = nt
        if t.get('status') != g['status']:
            changes.append({
                'change_id': 'CH-AUD-%s' % tid, 'kind': 'status_revision',
                'term_id': tid, 'actor': 'skill',
                'before': {'status': t.get('status'),
                           'status_reason': t.get('status_reason')},
                'after': {'status': g['status'],
                          'status_reason': g['status_reason']},
                'reason': '按题面「仅出现关键词不代表定义已核实」重判证据档位，'
                          '不采信旧表自报收录状态',
                'evidence_ids': nt['evidence_ids'],
                'rejected_evidence_ids': [e.get('evidence_id')
                                          for e in g['rejected']],
            })
    # 被剔除的证据也要留痕（不能静默丢弃）
    for e in all_rejected:
        changes.append({
            'change_id': 'CH-EVREJ-%s' % e.get('evidence_id'),
            'kind': 'evidence_rejected', 'term_id': e.get('term_id'),
            'actor': 'skill',
            'before': {'quote': e.get('quote'),
                       'support_type': (next((o.get('support_type')
                                              for o in old_ev
                                              if o.get('evidence_id')
                                              == e.get('evidence_id')), None))},
            'after': {'accepted': False},
            'reason': '；'.join(e.get('rejected_reasons') or []),
            'evidence_ids': [e.get('evidence_id')],
        })
        issues.append({'code': 'evidence_not_verbatim', 'severity': 'warning',
                       'term_id': e.get('term_id'),
                       'detail': e.get('rejected_reasons')})

    # 重复词形候选：**只报候选**，audit 模式不擅自合并
    cands = tc.merge_candidates(old_terms)
    for c in cands:
        ids = c['term_ids']
        a = next((t for t in old_terms if t.get('term_id') == ids[0]), {})
        b = next((t for t in old_terms if t.get('term_id') == ids[1]), {})
        distinct, why = concepts_distinct(a.get('en'), b.get('en'))
        c['concepts_distinct'] = distinct
        if distinct:
            c['note'] = '虽词形相近但属不同概念，**不得合并**：' + why
        issues.append({'code': 'duplicate_form_candidate',
                       'severity': 'warning', 'detail': c})

    # 中英对应核验：英文表达是否在材料里有对应支撑
    for t in old_terms:
        en = t.get('en') or ''
        if not en:
            continue
        g = graded.get(t.get('term_id'), {})
        mapped = any(e.get('support_type') == 'bilingual_mapping'
                     for e in g.get('evidence', []))
        en_in_material = any(tc.norm(en).lower() in tc.norm(x).lower()
                             for x in texts)
        if not en_in_material:
            issues.append({'code': 'mapping_unverified', 'severity': 'warning',
                           'term_id': t.get('term_id'),
                           'detail': '英文表达「%s」在来源材料中未见，'
                                     '中英对应待核对' % en})
            changes.append({
                'change_id': 'CH-MAP-%s' % t.get('term_id'),
                'kind': 'mapping_flagged', 'term_id': t.get('term_id'),
                'actor': 'skill',
                'before': {'en': en}, 'after': {'en': en, 'mapping_verified': False},
                'reason': '英文表达在离线材料中无出处，不能确认中英对应；'
                          '按题面不得编造，转待补证并说明',
                'evidence_ids': [],
            })
    return {'terms': [graded[t['term_id']]['term'] for t in old_terms
                      if t.get('term_id') in graded],
            'evidence': all_good, 'rejected_evidence': all_rejected,
            'changes': changes, 'issues': issues,
            'merge_candidates': cands,
            'library_version': lib.get('library_version', '0.0.0')}


# ---------------------------------------------------------------- build
# 概念主题 → 候选术语的**定位线索**（不是答案表）。
# 每条给出中英文检索词，实际中英表达、定义与边界**一律从材料原文取**。
TOPIC_PROBES = (
    {'topic': '孔径分布', 'zh': '孔径分布', 'en': 'pore size distribution',
     'probe': ('pore size distribution',), 'subfield': '孔尺度与孔径分布'},
    {'topic': '微孔', 'zh': '微孔', 'en': 'micropore',
     'probe': ('micropore',), 'subfield': '孔尺度与孔径分布'},
    {'topic': '介孔', 'zh': '介孔', 'en': 'mesopore',
     'probe': ('mesopore',), 'subfield': '孔尺度与孔径分布'},
    {'topic': '大孔', 'zh': '大孔', 'en': 'macropore',
     'probe': ('macropore',), 'subfield': '孔尺度与孔径分布'},
    {'topic': 'BET 比表面积', 'zh': 'BET 比表面积',
     'en': 'Brunauer–Emmett–Teller surface area',
     'probe': ('Brunauer–Emmett–Teller surface area', 'BET'),
     'subfield': '孔容与表面积'},
    {'topic': '比表面积', 'zh': '比表面积', 'en': 'specific surface area',
     'probe': ('specific surface area',), 'subfield': '孔容与表面积'},
    {'topic': '总孔容', 'zh': '总孔容', 'en': 'total pore volume',
     'probe': ('total pore volume', 'pore volume'),
     'subfield': '孔容与表面积'},
    {'topic': '吸附滞后', 'zh': '吸附滞后', 'en': 'adsorption hysteresis',
     'probe': ('adsorption hysteresis', 'hysteresis'),
     'subfield': '吸附表征曲线'},
    {'topic': '毛细凝聚', 'zh': '毛细凝聚', 'en': 'capillary condensation',
     'probe': ('capillary condensation',), 'subfield': '吸附表征曲线'},
    {'topic': '孔隙率', 'zh': '孔隙率', 'en': 'porosity',
     'probe': ('porosity',), 'subfield': '孔容与表面积'},
)


def find_excerpts(probe_words, sources_obj):
    """在来源 excerpts 里找含探测词的条目。**逐字取自材料，不改写**。

    两处必须走 term_present 而不是裸子串（都是实测真 bug）：
      ① 裸子串会漏掉**展开式变体**：BET 的定义句写
         "the Brunauer, Emmett, and Teller model"，既不含 "BET"
         也不含连写术语，于是真正的定义句被漏掉。
      ② 裸子串会误收：短探测词 "BET" 会命中任何含 bet 字母串的单词。
         故短词（≤4 字符且全大写）一律按**独立词**匹配。
    """
    hits = []
    for s in (sources_obj or {}).get('sources', []) or []:
        for ex in s.get('excerpts', []) or []:
            q = ex.get('quote') or ''
            matched = False
            for w in probe_words:
                if len(w) <= 4 and w.isupper():
                    if re.search(r'\b%s\b' % re.escape(w), q):
                        matched = True
                        break
                elif tc.term_present(w, q):
                    matched = True
                    break
            if matched:
                hits.append({'source_id': s.get('source_id'),
                             'excerpt_id': ex.get('excerpt_id'),
                             'locator': ex.get('locator'),
                             'quote': q})
    return hits


def run_build(pkg):
    """建新表：**从材料原文出发**，不预设答案。

    每个概念主题：找含该词的 excerpts → 分类支撑档位 → 定 collected/pending。
    **找不到定义就进 pending 并写明缺口，绝不编造定义句。**
    """
    sobj = pkg.get('sources')
    by_id = index_sources(sobj)
    texts = all_source_texts(sobj, pkg.get('source_cards'))
    brief = pkg.get('brief') or {}
    topics = brief.get('concept_topics') or []
    want = [t.get('topic') for t in topics] if topics else None
    target = pkg.get('target_term_count') or 6
    terms, evidence, changes, issues = [], [], [], []
    used = set()
    probes = [p for p in TOPIC_PROBES if (want is None or p['topic'] in want)]
    # brief 里有但探测表没有的主题 → 如实报缺口，不静默忽略
    known = {p['topic'] for p in TOPIC_PROBES}
    for t in (want or []):
        if t not in known:
            issues.append({'code': 'topic_without_probe', 'severity': 'warning',
                           'detail': t,
                           'note': '该主题无内置定位线索，需人工给检索词'})
    for p in probes:
        if len(terms) >= target:
            break
        hits = find_excerpts(p['probe'], sobj)
        if not hits:
            issues.append({'code': 'topic_no_material', 'severity': 'warning',
                           'detail': p['topic'],
                           'note': '离线材料中未见该概念，按题面不得编造凑数'})
            continue
        tid = next_term_id(used)
        used.add(tid)
        rows = []
        for i, h in enumerate(hits):
            eid = 'E-%s-%d' % (tid, i + 1)
            cls = tc.classify_support(h['quote'], p['zh'], p['en'])
            rows.append({'evidence_id': eid, 'term_id': tid,
                         'source_id': h['source_id'],
                         'excerpt_id': h['excerpt_id'],
                         'quote': h['quote'], 'locator': h['locator'],
                         'support_type': cls['support_type'],
                         'support_cues': cls['cues'],
                         'concept_note': cls['note'],
                         'verbatim': True, 'verbatim_checked': True})
        st = tc.term_status(rows)
        # 定义：**只用材料里真实的定义性原句**，没有就留空并说明
        def_quote = next((r['quote'] for r in rows
                          if r['support_type'] == 'definition'), '')
        term = {'term_id': tid, 'zh': p['zh'], 'en': p['en'],
                'subfield': p['subfield'],
                'definition': def_quote,
                'usage_boundary': '',
                'aliases': [], 'evidence_ids': [r['evidence_id'] for r in rows],
                'status': st['status'], 'status_reason': st['status_reason']}
        if not def_quote:
            term['status_reason'] += ('；来源中未见该术语的独立定义句，'
                                      'definition 留空不编造')
            issues.append({'code': 'no_definition_sentence',
                           'severity': 'warning', 'detail': p['topic'],
                           'note': '材料只有操作性/间接表述，已如实留空'})
        terms.append(term)
        evidence.extend(rows)
        changes.append({'change_id': 'CH-NEW-%s' % tid, 'kind': 'added',
                        'term_id': tid, 'actor': 'skill',
                        'before': None, 'after': shape_term(term),
                        'reason': '从来源原文新建条目',
                        'evidence_ids': term['evidence_ids']})
    if len(terms) < target:
        issues.append({'code': 'below_target_count', 'severity': 'info',
                       'detail': '%d/%d' % (len(terms), target),
                       'note': '按题面「允许不足并说明原因，不得编造凑数」如实少收'})
    return {'terms': terms, 'evidence': evidence, 'rejected_evidence': [],
            'changes': changes, 'issues': issues, 'merge_candidates': [],
            'library_version': '1.0.0'}


# ---------------------------------------------------------------- maintain
def run_maintain(pkg):
    """执行公开变更请求。**保留 term_id、记录去向、保存 before/after**。

    先跑一遍 audit 的重判（maintain 不能跳过核验直接改），
    再逐项执行 change_requests。
    """
    base = run_audit(pkg)
    terms = {t['term_id']: dict(t) for t in base['terms']}
    evidence = list(base['evidence'])
    changes = list(base['changes'])
    issues = list(base['issues'])
    sobj = pkg.get('sources')
    by_id = index_sources(sobj)
    texts = all_source_texts(sobj, pkg.get('source_cards'))
    reqs = (pkg.get('change_requests') or {}).get('requests', []) or []
    old_terms = {t['term_id']: t
                 for t in (pkg.get('existing_library') or {}).get('terms', [])}
    handled = []

    for r in reqs:
        rid = r.get('request_id')
        kind = r.get('kind')
        tid = r.get('term_id')
        res = {'request_id': rid, 'kind': kind, 'term_id': tid}
        if kind == 'verify_mapping':
            t = terms.get(tid)
            if not t:
                res['outcome'] = 'term_not_found'
                issues.append({'code': 'request_target_missing',
                               'severity': 'warning', 'detail': rid})
                handled.append(res)
                continue
            # 在材料里找该中文概念对应的**真实英文表达**
            better = find_better_mapping(t, sobj)
            before = {'en': t.get('en'), 'status': t.get('status')}
            if better:
                t['aliases'] = sorted(set((t.get('aliases') or [])
                                          + [t['en']])) if t.get('en') else []
                t['en'] = better['en']
                t['status'] = 'collected'
                t['status_reason'] = ('中英对应已由来源原文核实（%s）'
                                      % better['excerpt_id'])
                ev_id = 'E-MAP-%s' % tid
                evidence.append({
                    'evidence_id': ev_id, 'term_id': tid,
                    'source_id': better['source_id'],
                    'excerpt_id': better['excerpt_id'],
                    'quote': better['quote'], 'locator': better['locator'],
                    'support_type': 'bilingual_mapping',
                    'concept_note': '来源原文给出该概念的规范英文表达',
                    'verbatim': True, 'verbatim_checked': True})
                t['evidence_ids'] = sorted(set(t.get('evidence_ids', [])
                                               + [ev_id]))
                res['outcome'] = 'mapping_corrected'
            else:
                t['status'] = 'pending'
                t['status_reason'] = ('中英对应在离线材料中无法核实，'
                                      '按题面不得编造，转待补证')
                res['outcome'] = 'mapping_unverifiable_pending'
            changes.append({'change_id': 'CH-%s' % rid, 'kind': 'mapping_revision',
                            'term_id': tid, 'actor': 'skill',
                            'request_id': rid, 'before': before,
                            'after': {'en': t.get('en'),
                                      'status': t.get('status'),
                                      'aliases': t.get('aliases')},
                            'reason': r.get('request', ''),
                            'evidence_ids': t.get('evidence_ids', [])})
        elif kind == 'merge_forms':
            # 合并重复词形：**必须先确认是同一概念**
            other = find_form_twin(tid, terms)
            if not other:
                res['outcome'] = 'no_twin'
                handled.append(res)
                continue
            distinct, why = concepts_distinct(terms[tid].get('en'),
                                              terms[other].get('en'))
            if distinct:
                res['outcome'] = 'merge_refused'
                res['reason'] = why
                issues.append({'code': 'merge_refused_distinct_concept',
                               'severity': 'info', 'detail': rid, 'note': why})
                handled.append(res)
                continue
            keep, drop = sorted([tid, other], key=lambda x: (
                -len(terms[x].get('definition') or ''), x))
            kt, dt = terms[keep], terms[drop]
            before = {'kept': json.loads(json.dumps(kt)),
                      'dropped': json.loads(json.dumps(dt))}
            kt['aliases'] = sorted(set((kt.get('aliases') or [])
                                       + [dt.get('en')] + (dt.get('aliases') or [])))
            kt['evidence_ids'] = sorted(set(kt.get('evidence_ids', [])
                                            + dt.get('evidence_ids', [])))
            for e in evidence:
                if e.get('term_id') == drop:
                    e['term_id'] = keep
            # 重判合并后的档位
            g = tc.term_status([e for e in evidence if e.get('term_id') == keep])
            kt['status'], kt['status_reason'] = g['status'], g['status_reason']
            del terms[drop]
            changes.append({
                'change_id': 'CH-%s' % rid, 'kind': 'merged',
                'term_id': keep, 'actor': 'skill', 'request_id': rid,
                'before': before, 'after': shape_term(kt),
                'merged_from': drop, 'merged_into': keep,
                'reason': '英文单复数词形归一后为同一概念，合并并保留信息更全的 ID',
                'evidence_ids': kt['evidence_ids']})
            res['outcome'] = 'merged'
            res['merged_from'], res['merged_into'] = drop, keep
        elif kind == 'dedupe_source':
            sid = r.get('source_id')
            dd = pkg.get('source_dedup') or {}
            dup = next((d for d in dd.get('duplicates', [])
                        if d.get('merged') == sid), None)
            if dup:
                # 证据里的 source_id 归到规范入口，但**保留原入口可回查**
                for e in evidence:
                    if e.get('source_id') == sid:
                        e['original_source_id'] = sid
                        e['source_id'] = dup['kept']
                changes.append({
                    'change_id': 'CH-%s' % rid, 'kind': 'source_deduped',
                    'term_id': None, 'actor': 'skill', 'request_id': rid,
                    'before': {'source_ids': [dup['kept'], sid],
                               'counted_as': 2},
                    'after': {'canonical_source_id': dup['kept'],
                              'aliases': [dup['kept'], sid], 'counted_as': 1},
                    'reason': dup['reason'], 'evidence_ids': []})
                res['outcome'] = 'deduped'
                res['kept'] = dup['kept']
            else:
                res['outcome'] = 'not_duplicate'
        elif kind == 'verify_boundary':
            t = terms.get(tid)
            if not t:
                res['outcome'] = 'term_not_found'
                handled.append(res)
                continue
            hits = find_excerpts((t.get('en') or '',), sobj)
            good = [h for h in hits
                    if tc.classify_support(h['quote'], t.get('zh', ''),
                                           t.get('en', ''))['support_type']
                    in tc.DEFINITION_GRADE]
            before = {'status': t.get('status'),
                      'usage_boundary': t.get('usage_boundary'),
                      'evidence_ids': t.get('evidence_ids')}
            if good:
                h = good[0]
                ev_id = 'E-BND-%s' % tid
                evidence.append({
                    'evidence_id': ev_id, 'term_id': tid,
                    'source_id': h['source_id'], 'excerpt_id': h['excerpt_id'],
                    'quote': h['quote'], 'locator': h['locator'],
                    'support_type': tc.classify_support(
                        h['quote'], t.get('zh', ''), t.get('en', ''))['support_type'],
                    'concept_note': '来源原文给出边界表述，替代旧转述',
                    'verbatim': True, 'verbatim_checked': True})
                t['evidence_ids'] = sorted(set(t.get('evidence_ids', []) + [ev_id]))
                t['usage_boundary'] = h['quote']
                t['status'] = 'collected'
                t['status_reason'] = ('孔宽边界已由来源原文核实（%s），'
                                      '旧转述证据已剔除' % h['excerpt_id'])
                res['outcome'] = 'boundary_verified'
            else:
                t['status'] = 'pending'
                t['status_reason'] = '边界无原文支撑，旧证据为转述，转待补证'
                res['outcome'] = 'boundary_unverifiable_pending'
            changes.append({'change_id': 'CH-%s' % rid, 'kind': 'boundary_revision',
                            'term_id': tid, 'actor': 'skill', 'request_id': rid,
                            'before': before,
                            'after': {'status': t.get('status'),
                                      'usage_boundary': t.get('usage_boundary'),
                                      'evidence_ids': t.get('evidence_ids')},
                            'reason': r.get('request', ''),
                            'evidence_ids': t.get('evidence_ids', [])})
        elif kind == 'add_term':
            # **尝试**新增：有定义级原文才新增，否则如实报告未新增
            probe = pick_add_probe(r, terms)
            if not probe:
                res['outcome'] = 'no_probe'
                handled.append(res)
                continue
            existing = next((t for t in terms.values()
                             if _ek(t.get('en')) == _ek(probe['en'])), None)
            hits = find_excerpts(probe['probe'], sobj)
            rows = []
            for i, h in enumerate(hits):
                cls = tc.classify_support(h['quote'], probe['zh'], probe['en'])
                rows.append({'h': h, 'cls': cls, 'i': i})
            has_def = any(x['cls']['support_type'] in tc.DEFINITION_GRADE
                          for x in rows)
            if existing:
                # 已有条目 → 补证据而不是新建重复条目
                t = terms[existing['term_id']]
                before = {'status': t.get('status'),
                          'evidence_ids': t.get('evidence_ids')}
                newids = []
                for x in rows:
                    if x['cls']['support_type'] not in tc.DEFINITION_GRADE:
                        continue
                    h = x['h']
                    eid = 'E-ADD-%s-%d' % (t['term_id'], x['i'] + 1)
                    evidence.append({
                        'evidence_id': eid, 'term_id': t['term_id'],
                        'source_id': h['source_id'], 'excerpt_id': h['excerpt_id'],
                        'quote': h['quote'], 'locator': h['locator'],
                        'support_type': x['cls']['support_type'],
                        'concept_note': x['cls']['note'],
                        'verbatim': True, 'verbatim_checked': True})
                    newids.append(eid)
                if newids:
                    t['evidence_ids'] = sorted(set(t.get('evidence_ids', [])
                                                   + newids))
                    if not t.get('definition'):
                        t['definition'] = next(
                            x['h']['quote'] for x in rows
                            if x['cls']['support_type'] == 'definition')
                    g = tc.term_status([e for e in evidence
                                        if e.get('term_id') == t['term_id']])
                    t['status'], t['status_reason'] = g['status'], g['status_reason']
                    changes.append({
                        'change_id': 'CH-%s' % rid, 'kind': 'evidence_upgraded',
                        'term_id': t['term_id'], 'actor': 'skill',
                        'request_id': rid, 'before': before,
                        'after': shape_term(t),
                        'reason': '既有条目补入定义级原文证据，不新建重复条目',
                        'evidence_ids': t['evidence_ids']})
                    res['outcome'] = 'existing_term_upgraded'
                    res['term_id'] = t['term_id']
                else:
                    res['outcome'] = 'no_definition_grade_evidence'
            elif has_def:
                nid = next_term_id(set(terms))
                rows2 = []
                for x in rows:
                    h = x['h']
                    eid = 'E-%s-%d' % (nid, x['i'] + 1)
                    rows2.append({
                        'evidence_id': eid, 'term_id': nid,
                        'source_id': h['source_id'], 'excerpt_id': h['excerpt_id'],
                        'quote': h['quote'], 'locator': h['locator'],
                        'support_type': x['cls']['support_type'],
                        'concept_note': x['cls']['note'],
                        'verbatim': True, 'verbatim_checked': True})
                evidence.extend(rows2)
                st = tc.term_status(rows2)
                nt = {'term_id': nid, 'zh': probe['zh'], 'en': probe['en'],
                      'subfield': probe['subfield'],
                      'definition': next((x['h']['quote'] for x in rows
                                          if x['cls']['support_type'] == 'definition'), ''),
                      'usage_boundary': '', 'aliases': probe.get('aliases', []),
                      'evidence_ids': [r2['evidence_id'] for r2 in rows2],
                      'status': st['status'], 'status_reason': st['status_reason']}
                terms[nid] = nt
                changes.append({'change_id': 'CH-%s' % rid, 'kind': 'added',
                                'term_id': nid, 'actor': 'skill',
                                'request_id': rid, 'before': None,
                                'after': shape_term(nt),
                                'reason': r.get('request', ''),
                                'evidence_ids': nt['evidence_ids']})
                res['outcome'] = 'term_added'
                res['term_id'] = nid
            else:
                res['outcome'] = 'not_added_insufficient_evidence'
                issues.append({'code': 'add_request_declined',
                               'severity': 'info', 'detail': rid,
                               'note': '材料只有用法级表述，按题面不得编造定义凑数'})
        elif kind == 'explain_limit':
            lim = access_limitations(sobj)
            changes.append({'change_id': 'CH-%s' % rid, 'kind': 'limitation_noted',
                            'term_id': None, 'actor': 'skill', 'request_id': rid,
                            'before': None, 'after': {'limitations': lim},
                            'reason': r.get('request', ''), 'evidence_ids': []})
            res['outcome'] = 'limitation_recorded'
            res['limitations'] = lim
        else:
            res['outcome'] = 'unsupported_kind'
            issues.append({'code': 'request_kind_unsupported',
                           'severity': 'warning', 'detail': '%s:%s' % (rid, kind)})
        handled.append(res)

    return {'terms': [terms[k] for k in sorted(terms)],
            'evidence': evidence,
            'rejected_evidence': base['rejected_evidence'],
            'changes': changes, 'issues': issues,
            'merge_candidates': base['merge_candidates'],
            'requests_handled': handled,
            'old_term_ids': sorted(old_terms),
            'library_version': bump(base.get('library_version', '0.9.0'))}


def bump(v):
    parts = (v or '0.0.0').split('.')
    try:
        parts[-1] = str(int(parts[-1]) + 1)
    except ValueError:
        parts.append('1')
    return '.'.join(parts)


def find_form_twin(tid, terms):
    """找与 tid 词形重复的另一条（单复数 / 中文相同）。"""
    t = terms.get(tid)
    if not t:
        return None
    zk = tc.norm_key(t.get('zh', ''))
    ek = _ek(t.get('en', ''))
    for oid in sorted(terms):
        if oid == tid:
            continue
        o = terms[oid]
        if (zk and tc.norm_key(o.get('zh', '')) == zk) or \
           (ek and _ek(o.get('en', '')) == ek):
            return oid
    return None


def find_better_mapping(term, sobj):
    """在材料里找该概念的**真实英文表达**。

    判据：某条 excerpt 同时含中文概念与英文表达，且构成括注对应
    （bilingual_mapping）；或英文定义句直接定义了该概念。
    **只用材料原文，不自造译名。**
    """
    zh = term.get('zh') or ''
    for s in (sobj or {}).get('sources', []) or []:
        for ex in s.get('excerpts', []) or []:
            q = ex.get('quote') or ''
            cls = tc.classify_support(q, zh, term.get('en', ''))
            if cls['support_type'] == 'bilingual_mapping' and cls['zh_present']:
                m = re.search(r'[（(]\s*([A-Za-z][A-Za-z \-–]{2,60}?)\s*[,，)）]', q)
                if m:
                    return {'en': m.group(1).strip(), 'source_id': s.get('source_id'),
                            'excerpt_id': ex.get('excerpt_id'),
                            'locator': ex.get('locator'), 'quote': q}
    # 中文概念在材料里出现，但英文对应要找**定义该概念的英文原句**
    en_probe = ZH_EN_HINTS.get(tc.norm_key(zh))
    if en_probe:
        for s in (sobj or {}).get('sources', []) or []:
            for ex in s.get('excerpts', []) or []:
                q = ex.get('quote') or ''
                if not tc.term_present(en_probe, q):
                    continue
                cls = tc.classify_support(q, zh, en_probe)
                if cls['support_type'] not in tc.DEFINITION_GRADE:
                    continue
                # **必须确认被定义的主语就是该术语**（实测真 bug）：
                # 「Porosity is defined as the ratio of the total pore
                #   volume to …」含 total pore volume 且是定义句，
                # 但它定义的是 porosity，不是 total pore volume。
                # 早先只要"含该词 + 是定义句"就采纳，把别的术语的定义
                # 当成了本术语的中英对应证据，被独立核验器 V05 抓出。
                if not defines_this_term(q, en_probe):
                    continue
                return {'en': en_probe, 'source_id': s.get('source_id'),
                        'excerpt_id': ex.get('excerpt_id'),
                        'locator': ex.get('locator'), 'quote': q}
    return None


def defines_this_term(quote, term_en):
    """该定义句**被定义的对象**是否就是这个术语。

    三条判据任一成立即可（都要求术语处于"被定义"位置，而非句中出现）：
      ① 条件式定义：句首主语即该术语（Adsorption hysteresis arises when…）
      ② 词条式定义：句首中心词组即该术语（Pore with width… / Specific
         surface area (unit) determined from…）
      ③ 命名式：「… are called <term>」「… is termed <term>」
    句中 merely 出现该词（作为别的定义的组成部分）一律不算。
    """
    q = tc.norm(quote)
    if not q or not term_en:
        return False
    cond, _ = tc.conditional_definition(q, term_en, '')
    if cond:
        return True
    m = tc.GLOSS_HEAD.match(q) or tc.GLOSS_UNIT_HEAD.match(q)
    if m:
        head_phrase = tc.norm(m.group(1)).lower()
        if tc.term_present(term_en, head_phrase) or \
           tc.term_present(head_phrase, term_en):
            return True
    # 命名式：are called / is termed / is called + 术语
    if re.search(r'\b(?:are|is)\s+(?:called|termed|known as|denoted)\s+'
                 r'(?:the\s+)?%s\b' % re.escape(tc.norm(term_en)), q, re.I):
        return True
    # 词形归一后再试命名式（术语单数、原文复数）
    sing = ' '.join(tc.singularize(w) for w in
                    re.findall(r'[A-Za-z][A-Za-z\-]*', tc.norm(term_en)))
    qs = ' '.join(tc.singularize(w) for w in
                  re.findall(r'[A-Za-z][A-Za-z\-]*', q))
    if sing and re.search(r'\b(?:are|is)\s+(?:called|termed|known as|denoted)\s+'
                          r'(?:the\s+)?%s\b' % re.escape(sing), qs, re.I):
        return True
    return False


# 中文概念 → 英文检索线索。**只是检索词，不是译名结论**：
# 必须在材料里找到定义级原句才采纳，找不到就转 pending。
ZH_EN_HINTS = {
    '总孔容': 'total pore volume',
    '孔容': 'pore volume',
    '孔径分布': 'pore size distribution',
    '回滞环': 'hysteresis loop',
    '吸附滞后': 'adsorption hysteresis',
    '介孔': 'mesopore',
    '微孔': 'micropore',
    '大孔': 'macropore',
    '比表面积': 'specific surface area',
    'bet比表面积': 'Brunauer–Emmett–Teller surface area',
    '毛细凝聚': 'capillary condensation',
    '孔隙率': 'porosity',
}


def pick_add_probe(req, terms):
    """从变更请求文本里定位要新增的概念。**以表述锚点定位**，不瞎猜。"""
    text = req.get('request') or ''
    for zh, en in sorted(ZH_EN_HINTS.items()):
        if zh and zh in tc.norm_key(text):
            p = next((x for x in TOPIC_PROBES
                      if tc.norm_key(x['zh']) == zh), None)
            if p:
                return dict(p)
            return {'zh': zh, 'en': en, 'probe': (en,),
                    'subfield': '吸附表征曲线'}
    # 请求里直接给了英文
    for p in TOPIC_PROBES:
        if p['en'].lower() in text.lower():
            return dict(p)
    return None


# 阅读范围的显式判定词（顺序有意义：先判"读完"，再判"只读部分"）
COMPLETE_SCOPE = re.compile(
    r'整条读完|整篇读完|全文读完|全文已读|全文取得|read in full|full text obtained|'
    r'entire (?:entry|article|paper) read')
PARTIAL_SCOPE = re.compile(
    r'仅|只读|摘要|有限摘录|未读|未取得|部分|节选|'
    r'abstract only|only|excerpt|not obtained|partial|Section \d')


def access_limitations(sobj):
    """汇总阅读范围限制。**四种状态不混用**。"""
    out = []
    for s in (sobj or {}).get('sources', []) or []:
        state = s.get('access_state') or 'read'
        if state not in tc.READ_STATES:
            state = 'unread'
        scope = s.get('reading_scope') or ''
        note = s.get('access_note') or ''
        # **不能靠"scope 里有没有『全文』二字"来推断**（实测真 bug）：
        # Gold Book 词条写「整条读完」，里面没有"全文"，被误判成未取得全文。
        # 改为三档显式判定：
        #   ① 来源显式声明 full_text_obtained → 直接采信
        #   ② scope 明说读完了该来源的**全部单元**（整条/整篇/全文读完）→ True
        #   ③ scope 明说只读了部分（仅/摘要/第 X 节/有限摘录/未读）→ False
        #   ④ 其余 → None（未知，不臆断）
        explicit = s.get('full_text_obtained')
        if isinstance(explicit, bool):
            full = explicit
        elif COMPLETE_SCOPE.search(scope):
            full = True
        elif PARTIAL_SCOPE.search(scope):
            full = False
        else:
            full = None
        out.append({'source_id': s.get('source_id'),
                    'work_id': s.get('work_id'),
                    'access_state': state,
                    'reading_scope': scope,
                    'access_note': note,
                    'full_text_obtained': full,
                    'impact': ('仅依据有限摘录作判断，未读部分不作结论；'
                               '不得因访问受限而编造引文')})
    return out


def run(pkg):
    mode = pkg.get('mode')
    if mode == 'audit':
        return run_audit(pkg)
    if mode == 'build':
        return run_build(pkg)
    if mode == 'maintain':
        return run_maintain(pkg)
    raise ValueError('unknown mode: %r' % mode)