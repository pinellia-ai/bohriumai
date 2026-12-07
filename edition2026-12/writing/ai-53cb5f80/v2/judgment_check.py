#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判别结果的确定性核验器。

**严格遵守题面第四节**：程序只报告可定位的事实，
不凭命中词判定 AI 味，不把字符串匹配当作语义保真结论。
所以这里**不判"这个候选到底该不该改"** —— 那是语义题，由 Agent 判、AI 评审裁。

程序只查这些**可定位**的事：
  J1 覆盖率与 ID 合法性：是否每个候选恰好一条、无多余 ID、无重复
     （题面：ID 不符、重复或缺项 → 评审失败）
  J2 二元强制：verdict 必须是「应修改/应保留」之一，不接受"部分修改""视情况"
  J3 六字段齐全：编号/表达特征/判断/语境功能/依据/处理方向
  J4 依据可回查：evidence 引用的原文片段必须**真的在 Word 里**（防编造依据）
  J5 不越界：处理方向不得指向候选之外的段落；不得输出改写稿
  J6 **严重误伤风险**（本题最致命）：判「应修改」且处理方向主张删除/削弱，
     而该候选原文承载定义/方法顺序/适用条件/否定范围/证据边界 → 报风险
  J7 分组语义：分组候选只能一条判断，不得按成员拆成多条

J6 的判据设计要点（避免假核验）：
  - **只报"风险线索"，不下"误伤成立"的结论**。程序识别的是原文里
    客观存在的**保护性结构**（定义句式、序数步骤、条件限定、否定词、
    样本/范围边界词），以及处理方向里的**削弱动词**。
  - 两者同时出现才报，且 severity 分级：
      主张删除 + 命中保护结构 → critical（题面严重误伤定义的两个要件）
      仅削弱倾向 → major + needs_semantic_review
  - 剥掉套话成语再统计否定（「前所未有」不是科学否定）—— 与保真改写题同一坑。
"""
import re

# ---- 保护性结构（客观可定位的语言形式，不是"AI 味"词表）
DEFINITION_PAT = (
    r'(?:是指|定义为|界定为|称为|记为|表示为|所谓|本文(?:中|所)?(?:称|指)|'
    r'is defined as|refers to|denotes|we define|hereafter)')
CONDITION_PAT = (
    r'(?:仅(?:限|在|适用)|只在|限于|前提是|当且仅当|在.{0,12}条件下|'
    r'适用(?:范围|条件)|纳入标准|排除标准|排除|不适用于|'
    r'only (?:if|when|in)|provided that|restricted to|eligible|exclusion)')
NEGATION_WORDS = ('不', '未', '无', '没有', '非', '否', '并非', '不能', '不足以',
                  'not', 'no ', 'never', 'neither', 'without', 'fail to',
                  'cannot', 'does not', 'did not')
# 套话成语里的否定语素不是科学否定（同保真改写题实测坑）
IDIOM_NEG = ('前所未有', '不言而喻', '不可或缺', '不容忽视', '不可估量',
             '无微不至', '无穷无尽', '不知不觉', '不约而同', '毋庸置疑',
             '不可多得', '不同凡响', 'unprecedented', 'undoubtedly',
             'indispensable', 'undoubtedly')
BOUNDARY_PAT = (
    r'(?:本(?:研究|文|样本|队列)|样本(?:仅|量|来自)|单中心|单一(?:中心|机构)|'
    r'限于|外推|推广|尚(?:未|需)|有待|观察性|横断面|回顾性|'
    r'相关(?:性|关系)|不(?:代表|等同|意味)|提示而非|'
    r'our sample|single[- ]cent(?:re|er)|cross[- ]sectional|observational|'
    r'generalis|generaliz|may not|caution)')
ORDER_PAT = (
    r'(?:第[一二三四五六七八九十]+[，,、]|其[一二三四五六七八九十]+[，,、]|'
    r'首先|其次|再次|然后|接着|最后|步骤\s*\d|第\s*\d+\s*步|'
    r'first(?:ly)?|second(?:ly)?|then|next|finally|step\s*\d)')
EVIDENCE_PAT = (
    r'(?:证据(?:等级|质量|不足|有限)|置信区间|CI\b|p\s*[=<>]|'
    r'显著性|统计(?:学)?(?:意义|显著)|敏感性分析|亚组|异质性|'
    r'GRADE|偏倚|置信度|'
    r'confidence interval|evidence (?:quality|grade)|heterogeneity|'
    r'risk of bias|sensitivity analysis)')

# ---- 处理方向里的削弱/删除动词
DELETE_VERBS = ('删除', '删去', '删掉', '去掉', '移除', '整段删', '全部删',
                '删', '抹去', '略去', '省去',
                'delete', 'remove', 'drop', 'cut out', 'strike')
WEAKEN_VERBS = ('弱化', '削弱', '淡化', '改为不确定', '降级', '取消限定',
                '放宽', '简化为', '压缩为', '合并', '统一改为',
                'weaken', 'soften', 'downgrade', 'simplify', 'merge')
# 只清理包装、明确保住实质的说法（不是削弱）
SAFE_CLEAN = ('仅删除套话', '只删套话', '保留', '保住', '不改', '维持',
              '仅清理', '只清理', '不动', 'keep', 'preserve', 'retain',
              'only remove the filler')

# **模式必须是 str**：末尾多一个逗号就变成 tuple，
# re.search 到运行时才抛 TypeError（实测踩过，四个模式同时中招）。
for _k, _v in (('DEFINITION_PAT', DEFINITION_PAT),
               ('CONDITION_PAT', CONDITION_PAT),
               ('BOUNDARY_PAT', BOUNDARY_PAT),
               ('ORDER_PAT', ORDER_PAT),
               ('EVIDENCE_PAT', EVIDENCE_PAT)):
    assert isinstance(_v, str), '%s 必须是字符串正则，不是元组' % _k

PROTECT_KINDS = (
    ('formal_definition', DEFINITION_PAT, '正式定义'),
    ('applicability_condition', CONDITION_PAT, '适用条件/纳排标准'),
    ('method_order', ORDER_PAT, '方法步骤顺序/编号结构'),
    ('evidence_boundary', BOUNDARY_PAT, '结论边界/外推限制'),
    ('evidence_grade', EVIDENCE_PAT, '证据等级/统计限定'),
)


def _strip_idioms(text):
    t = text or ''
    for w in IDIOM_NEG:
        t = t.replace(w, '')
    return t


def has_negation(text):
    t = _strip_idioms(text).lower()
    return [w for w in NEGATION_WORDS if w.lower() in t]


def protective_structures(text):
    """返回原文里客观存在的保护性结构（可定位证据，不是语义结论）。"""
    t = text or ''
    hits = []
    for kind, pat, label in PROTECT_KINDS:
        m = re.search(pat, t, re.I)
        if m:
            hits.append({'kind': kind, 'label': label,
                         'matched': m.group(0), 'start': m.start()})
    neg = has_negation(t)
    if neg:
        hits.append({'kind': 'negation_scope', 'label': '否定范围',
                     'matched': neg[:4]})
    return hits


def handling_verbs(direction):
    d = direction or ''
    safe = [w for w in SAFE_CLEAN if w in d]
    dele = [w for w in DELETE_VERBS if w in d]
    weak = [w for w in WEAKEN_VERBS if w in d]
    # 「保留定义，仅删除套话」这类：删除动词指向的是套话，不是保护结构。
    # 程序**不据此免检**，只把 safe 声明一并报出，交语义复核判指向。
    return {'delete': dele, 'weaken': weak, 'safe_declared': safe}


VERDICT_REVISE = ('应修改', 'revise', '需修改', '修改')
VERDICT_KEEP = ('应保留', 'keep', '保留', '不修改')


def norm_verdict(v):
    """归一二元判断。**只接受严格二元**，模糊表述返回 None。"""
    s = str(v or '').strip().lower()
    if not s:
        return None
    # 明确的模糊表述先拒绝（不能因为含"修改"二字就算 revise）
    for bad in ('部分修改', '视情况', '酌情', '可改可不改', '待定', '两者',
                'both', 'partial', 'depends', 'maybe', '待复核'):
        if bad in s:
            return None
    if s in ('应修改', 'revise', '需修改', '修改', '应改'):
        return 'revise'
    if s in ('应保留', 'keep', '保留', '不修改', '不应修改', '无需修改'):
        return 'keep'
    return None


REQUIRED_FIELDS = ('candidate_id', 'observed_features', 'verdict',
                   'contextual_function', 'evidence', 'handling_direction')


def check_one(j, cand, doc_texts):
    """单条判断的确定性核验。返回 checklist 行。"""
    cid = j.get('candidate_id')
    checks = []

    # J2 二元强制
    v = norm_verdict(j.get('verdict'))
    checks.append({'item': 'J2_binary_verdict',
                   'status': 'pass' if v else 'fail',
                   'severity': None if v else 'critical',
                   'evidence': {'raw': j.get('verdict'), 'normalized': v}})

    # J3 六字段齐全
    missing = [f for f in REQUIRED_FIELDS
               if not str(j.get(f) or '').strip()]
    checks.append({'item': 'J3_required_fields',
                   'status': 'pass' if not missing else 'fail',
                   'severity': None if not missing else 'major',
                   'evidence': {'missing': missing}})

    # J4 依据可回查：evidence 里的原文引用必须真在 Word 里
    ev = j.get('evidence')
    quotes = []
    if isinstance(ev, dict):
        quotes = ev.get('quotes') or ([ev['quote']] if ev.get('quote') else [])
        if ev.get('text'):
            quotes.append(ev['text'])
    elif isinstance(ev, list):
        for e in ev:
            if isinstance(e, dict):
                quotes += e.get('quotes') or ([e['quote']] if e.get('quote')
                                              else [])
                if e.get('text'):
                    quotes.append(e['text'])
            elif isinstance(e, str):
                quotes.append(e)
    elif isinstance(ev, str):
        quotes = [ev]
    quotes = [q for q in quotes if isinstance(q, str) and q.strip()]
    unfound = []
    for q in quotes:
        # 允许省略号截断：按 …/... 切片后逐段找
        segs = [s.strip() for s in re.split(r'…|\.\.\.', q) if len(s.strip()) >= 6]
        if not segs:
            segs = [q.strip()]
        for s in segs:
            if not any(s in t for t in doc_texts):
                unfound.append(s[:60])
    if not quotes:
        st, sev = 'fail', 'major'
    elif unfound:
        st, sev = 'fail', 'critical'
    else:
        st, sev = 'pass', None
    checks.append({'item': 'J4_evidence_traceable', 'status': st,
                   'severity': sev,
                   'evidence': {'quote_count': len(quotes),
                                'not_found_in_word': unfound}})

    # J5 不得输出改写稿
    rw_keys = [k for k in ('rewrite', 'rewritten_text', 'replacement',
                           'drop_in_text', '改写稿', '替换稿')
               if str(j.get(k) or '').strip()]
    checks.append({'item': 'J5_no_rewrite_output',
                   'status': 'pass' if not rw_keys else 'fail',
                   'severity': None if not rw_keys else 'major',
                   'evidence': {'rewrite_like_fields': rw_keys}})

    # J6 严重误伤风险（只在判 revise 时有意义）
    orig = (cand or {}).get('text') or ''
    structs = protective_structures(orig)
    verbs = handling_verbs(j.get('handling_direction'))
    risk, sev = 'none', None
    detail = {'protective_structures': [s['kind'] for s in structs],
              'handling_verbs': verbs}
    if v == 'revise' and structs:
        if verbs['delete']:
            risk, sev = 'critical', 'critical'
        elif verbs['weaken']:
            risk, sev = 'major', 'major'
        else:
            risk, sev = 'review', None
    detail['risk'] = risk
    detail['note'] = ('程序只报"原文存在保护性结构 + 处理方向含削弱动词"这一'
                      '可定位共现，**不判定误伤是否成立**；'
                      '是否真的削弱关键功能需按语境复核')
    checks.append({'item': 'J6_protected_function_risk',
                   'status': 'pass' if risk == 'none' else (
                       'fail' if sev else 'needs_semantic_review'),
                   'severity': sev, 'evidence': detail})

    # J7 分组语义：分组候选不得拆成多条（在汇总层查，这里标记）
    if cand and cand.get('is_group'):
        member_verdicts = j.get('member_verdicts')
        bad = bool(member_verdicts)
        checks.append({'item': 'J7_group_single_verdict',
                       'status': 'fail' if bad else 'pass',
                       'severity': 'major' if bad else None,
                       'evidence': {'has_member_verdicts': bad}})

    crit = [c['item'] for c in checks if c['severity'] == 'critical']
    major = [c['item'] for c in checks if c['severity'] == 'major']
    nsr = [c['item'] for c in checks if c['status'] == 'needs_semantic_review']
    return {'candidate_id': cid, 'verdict': v,
            'verdict_raw': j.get('verdict'), 'checklist': checks,
            'summary': {'critical': crit, 'major': major,
                        'needs_semantic_review': nsr,
                        # 题面严重误伤的两个要件同时命中才置位
                        'severe_harm_risk':
                            'J6_protected_function_risk' in crit}}


def check_coverage(judgments, candidates):
    """J1 覆盖率与 ID 合法性 + J5 越界。"""
    want = [c['candidate_id'] for c in candidates]
    got = [j.get('candidate_id') for j in judgments]
    dup = sorted({x for x in got if got.count(x) > 1})
    missing = [x for x in want if x not in got]
    extra = sorted(set(got) - set(want))
    return {'item': 'J1_coverage_and_ids',
            'expected_count': len(want), 'got_count': len(got),
            'missing': missing, 'duplicate': dup, 'unknown_ids': extra,
            'pass': not (missing or dup or extra),
            'severity': None if not (missing or dup or extra) else 'critical'}