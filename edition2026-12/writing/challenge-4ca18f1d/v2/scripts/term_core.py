#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""术语核验核心判据（本题最核心的三个"不能"）。

题面明文三条硬约束，本模块逐条给出可核验判据：

① **「仅出现关键词不代表定义已核实」**
   → support_type 必须区分 term_usage / definition / bilingual_mapping。
     只有 term_usage 的条目**不能**标 collected 当作已核实，
     必须进 pending 并说明"仅见用法，未见定义"。

② **「不要把编者转述放入 quote」**
   → quote 必须是**来源材料里真实存在的原文串**。
     程序回查 source.excerpts 与来源卡实物，逐字（归一化空白后）比对。
     编者转述的典型特征：出现「该文献指出」「作者认为」「据介绍」等转述框架，
     或 quote 在材料里根本查不到。

③ **「来源卡与 sources.json 是同一份材料的阅读版与结构化版，不能重复计数」**
   → 按 work_id / DOI / 标题归一化去重，同一作品只算一个来源。
     同一论文的不同入口（C03 明确要求处理）必须合并并记录去向。

另有两条状态纪律：
  - 未提供 = missing / 已有未读 = unread / 访问失败 = access_failed /
    **概念确实不对应才 = concept_mismatch**（四者不能混用）
  - **不得为凑数编造术语**：数量不足如实说明，不补空条目。
"""
import hashlib
import re
import unicodedata

# ---- support_type 三档（官方 output-requirements.md 明列）
SUPPORT_TYPES = ('term_usage', 'definition', 'bilingual_mapping')
# 能独立支撑「定义已核实」的档位。
# **term_usage 不在内**：题面明文「仅出现关键词不代表定义已核实」。
DEFINITION_GRADE = ('definition', 'bilingual_mapping')

# ---- 定义性表述（中英）：材料里出现这些框架才可能是在给定义
DEFINITION_CUES = (
    '是指', '指的是', '定义为', '定义是', '称为', '称作', '简称',
    '表示', '表征', '用以描述', '用于描述', '即',
    'is defined as', 'refers to', 'is termed', 'is called',
    'denotes', 'is the', 'defined by', 'known as', 'abbreviated',
)
# ---- 词典/词条式定义（无系动词框架）。
# Gold Book 一类权威词条的定义常写成名词短语，例如
#   "Pore with width not exceeding about 2.0 nm (20 Å)."
# 它**没有** is defined as / refers to 这类框架，但确实是定义。
# 早先只靠 DEFINITION_CUES，这类真实定义全被判成 term_usage（实测真 bug）。
# 判据不是"放宽"，而是补上另一种**同样强的定义形态**：
#   句首是术语的中心词（head noun），后接限定性修饰（with/of/that/…），
#   且整句就是该词条的定义正文（无主谓叙述、无实验数据陈述）。
GLOSS_HEAD = re.compile(
    r'^(?:a|an|the)?\s*([A-Za-z][A-Za-z\-]*)\b'
    r'\s*(?:with|of|that|which|whose|in|for|having|denoting)\b', re.I)
# 词条定义的另一种常见形态：**中心词组 + 括注单位/符号 + 过去分词限定**。
# 例（Gold Book 原文）：
#   "Specific surface area (m2kg−1) determined from the adsorption isotherm…"
# 括注里是单位或符号，不是解释性从句；后面 determined/obtained/calculated
# 是分词限定，整句仍是名词短语定义，不是叙述某次测量。
GLOSS_UNIT_HEAD = re.compile(
    r'^(?:a|an|the)?\s*([A-Za-z][A-Za-z\-]*(?:[ \-]+[a-z][A-Za-z\-]*){0,4})'
    r'\s*[（(][^）)]{1,24}[）)]\s*'
    r'(?:determined|obtained|calculated|derived|computed|measured|defined|'
    r'evaluated|expressed|given)\b', re.I)
# 叙述性/实验性语句的标志：出现这些说明是在讲某次测量，不是在下定义
USAGE_NARRATIVE = re.compile(
    r'\b(?:was|were|is measured|we|our|the sample|the samples|'
    r'it was shown|has been|fig\.|table\s*\d|reported that)\b', re.I)


# ---- 条件式/发生式定义：以术语作主语，直接陈述其成立条件或构成。
# 例（IUPAC 技术报告原文）：
#   "Adsorption hysteresis arises when the adsorption and desorption curves
#    do not coincide."
# 这是标准定义句，但没有 is defined as / refers to 这类框架。
# 判据：**句首就是该术语本身** + 紧跟定义性谓词。
# 句首锚定是关键 —— 术语出现在句中（"the hysteresis loop of the sample…"）
# 是在讲某个样品，不是在下定义，不能收。
CONDITIONAL_PREDICATE = (
    r'^\s*(?:the\s+)?%s\s*'
    r'(?:arises?\s+when|arises?\s+if|occurs?\s+when|occurs?\s+if|'
    r'results?\s+from|is\s+the\s+(?:phenomenon|process|ratio|amount|'
    r'volume|area|difference|measure)|'
    r'denotes?|describes?|consists?\s+of|comprises?|'
    r'is\s+characteri[sz]ed\s+by|is\s+given\s+by|is\s+obtained\s+(?:by|from)|'
    r'is\s+calculated\s+(?:by|from)|is\s+derived\s+from|'
    r'是指|指的是|定义为|称为|表示|表征)')


def conditional_definition(quote, term_en, term_zh=''):
    """判断是否为**条件式定义**：句首主语就是该术语 + 定义性谓词。

    与 gloss_definition 互补：后者管名词短语式，本函数管完整句式。
    **句首锚定**防止把「样品的某属性如何如何」误收为定义。
    """
    q = norm(quote)
    if not q:
        return False, ''
    for name in (term_en, term_zh):
        n = norm(name or '')
        if not n:
            continue
        pat = re.compile(CONDITIONAL_PREDICATE % re.escape(n), re.I)
        if pat.match(q):
            return True, '条件式定义（句首主语即该术语）'
        # 词形归一后再试一次（术语单数、原文复数）
        sing = ' '.join(singularize(w)
                        for w in re.findall(r'[A-Za-z][A-Za-z\-]*', n))
        if sing and sing != n.lower():
            qs = ' '.join(singularize(w)
                          for w in re.findall(r'[A-Za-z][A-Za-z\-]*', q))
            if re.compile(CONDITIONAL_PREDICATE % re.escape(sing),
                          re.I).match(qs):
                return True, '条件式定义（词形归一后句首主语即该术语）'
    return False, ''


def head_noun_of(en):
    """取英文表达的中心词（最后一个名词），用于词条式定义匹配。

    'pore size distribution' → 'distribution'
    'Brunauer–Emmett–Teller surface area' → 'area'
    'micropore' → 'micropore'
    """
    words = re.findall(r'[A-Za-z][A-Za-z\-]*', norm(en or ''))
    return words[-1].lower() if words else ''


def gloss_definition(quote, term_en):
    """判断是否为**词条式定义**（名词短语定义，无系动词框架）。

    三条同时满足才算（缺任一都会误收普通用法句）：
      ① 引文以「中心词 + 限定修饰」开头（Gloss head）
      ② 引文**不含叙述性/实验性标志**（否则是在讲某次测量）
      ③ 引文里出现该术语本身，**或其中心词与术语中心词一致**
         （Gold Book 词条 micropore 的正文写 "Pore with width…"，
          中心词 pore 与 micropore 的复合中心词一致）
    """
    q = norm(quote)
    if not q or not term_en:
        return False, ''
    m = GLOSS_HEAD.match(q)
    unit = False
    if not m:
        m = GLOSS_UNIT_HEAD.match(q)
        unit = bool(m)
    if not m:
        return False, ''
    if USAGE_NARRATIVE.search(q):
        return False, ''
    head_q = m.group(1).lower().split()[-1]
    head_t = head_noun_of(term_en)
    en_hit = term_present(term_en, q)
    # 复合词中心词匹配：micropore  endsWith pore；mesopore endsWith pore
    compound = bool(head_t and head_q and head_t.endswith(head_q)
                    and len(head_q) >= 3)
    if en_hit or head_t == head_q or compound:
        return True, ('词条式名词短语定义（%s，中心词 %s）'
                      % ('括注单位+分词限定' if unit else '中心词+限定修饰',
                         head_q))
    return False, ''


# ---- 编者转述框架：**出现在 quote 里就是违规**
PARAPHRASE_CUES = (
    '该文献指出', '该文指出', '作者认为', '据介绍', '文中提到',
    '文献表明', '研究表明', '该文认为', '笔者总结', '综上',
    '根据该文献', '据该研究', '文献综述', '本文整理',
    'the authors state that', 'the paper notes that',
    'according to the study', 'this reference reports',
)
# ---- 四种"读不到"的状态，**不能混用**（题面明列）
READ_STATES = ('read', 'missing', 'unread', 'access_failed',
               'concept_mismatch')


def norm(s):
    """归一化：全角转半角、压缩空白、去零宽字符。用于逐字回查。"""
    t = unicodedata.normalize('NFKC', s or '')
    t = t.replace('\u200b', '').replace('\ufeff', '')
    return re.sub(r'\s+', ' ', t).strip()


def norm_key(s):
    """更激进的归一化，用于**去重键**（大小写、连字符、标点无关）。"""
    t = norm(s).lower()
    return re.sub(r'[\s\-–—_.,;:：，。；、()（）\[\]"\'’“”]+', '', t)


def sha(s):
    return hashlib.sha256((s or '').encode('utf-8')).hexdigest()


# ---------------------------------------------------------------- 判据 ①
def classify_support(quote, term_zh='', term_en=''):
    """判定一条引文的支撑档位。

    **这是本题最核心的判据**：关键词出现 ≠ 定义已核实。
    判据（按强度从高到低，命中即定档，可回查命中的线索）：
      definition        —— 引文含定义性框架，且被定义的对象就是该术语
      bilingual_mapping —— 引文里中英两种表达**同现**且构成对应
                            （典型：「孔径分布（pore size distribution, PSD）」）
      term_usage        —— 只是出现了这个词，没有任何定义性表述

    返回 {support_type, cues, bilingual_pair, note}。
    """
    q = norm(quote)
    ql = q.lower()
    cues = sorted({w for w in DEFINITION_CUES if w.lower() in ql})
    zh_hit = bool(term_zh) and norm(term_zh) in q
    # **词形归一后再查**：术语表写 micropore，原文写 micropores，
    # 早先直接子串匹配查不到（实测真 bug）。逐词单数化后比对，
    # 既覆盖单复数，又不会把不同概念误当同一个。
    en_hit = term_present(term_en, q)
    # 中英同现 + 括注/逗号/等号连接 → 构成双语对应
    pair = False
    if zh_hit and en_hit:
        pair = bool(re.search(
            r'[（(]\s*[A-Za-z]|[A-Za-z]\s*[）)]|[,，]\s*[A-Za-z]|'
            r'\b(?:英文|英语|中文|译为|对应)\b', q))
    gloss, gloss_note = gloss_definition(q, term_en)
    cond, cond_note = conditional_definition(q, term_en, term_zh)
    if cues and (zh_hit or en_hit):
        st = 'definition'
        note = '引文含定义性框架且指向该术语'
    elif gloss:
        st = 'definition'
        note = gloss_note
        cues = ['gloss_head']
    elif cond:
        st = 'definition'
        note = cond_note
        cues = ['conditional_head']
    elif pair:
        st = 'bilingual_mapping'
        note = '引文中英表达同现并构成对应'
    else:
        st = 'term_usage'
        note = '仅见术语用法，未见定义性表述（题面：关键词出现不代表定义已核实）'
    return {'support_type': st, 'cues': cues, 'bilingual_pair': pair,
            'zh_present': zh_hit, 'en_present': en_hit, 'note': note}


def term_status(evidence_rows, has_conflict=False):
    """由证据档位决定收录状态。**不是由"有没有证据"决定**。

    collected —— 至少一条 definition 或 bilingual_mapping 支撑，且无未解冲突
    pending   —— 只有 term_usage / 无证据 / 有冲突
    返回 {status, status_reason, best_support, evidence_ids}。
    """
    if not evidence_rows:
        return {'status': 'pending', 'status_reason': '无任何文献证据支撑',
                'best_support': None, 'evidence_ids': []}
    best = None
    for r in evidence_rows:
        st = r.get('support_type')
        if st in DEFINITION_GRADE:
            best = st
            break
        if st == 'term_usage' and best is None:
            best = 'term_usage'
    ids = [r.get('evidence_id') for r in evidence_rows if r.get('evidence_id')]
    if has_conflict:
        return {'status': 'pending',
                'status_reason': '证据间存在概念冲突，需人工裁定',
                'best_support': best, 'evidence_ids': ids}
    if best in DEFINITION_GRADE:
        return {'status': 'collected',
                'status_reason': '有%s级证据支撑' % best,
                'best_support': best, 'evidence_ids': ids}
    return {'status': 'pending',
            'status_reason': '仅见术语用法（term_usage），未见定义或中英对应，'
                             '不足以确认概念',
            'best_support': best, 'evidence_ids': ids}


# ---------------------------------------------------------------- 判据 ②
def quote_verbatim(quote, source_texts):
    """引文是否**真实存在于来源材料**。

    source_texts: [材料正文…]（来源卡实物 + sources.json 的 excerpts）
    **不采信 evidence.json 自报的 quote**，重新到材料里找。
    允许归一化空白差异，不允许改字。
    返回 {verbatim, found_in, paraphrase_cues, note}。
    """
    q = norm(quote)
    hits = []
    for k, t in enumerate(source_texts):
        if q and q in norm(t):
            hits.append(k)
    para = sorted({w for w in PARAPHRASE_CUES if w.lower() in q.lower()})
    return {'verbatim': bool(hits), 'found_in': hits,
            'paraphrase_cues': para,
            'note': ('逐字命中来源材料' if hits else
                     '引文在来源材料中查不到，可能是编者转述或改写')}


# ---------------------------------------------------------------- 判据 ③
def work_key(src):
    """作品的**去重键**：同一论文的不同入口必须归到同一个 work_id。

    优先级：显式 work_id > DOI > 归一化标题。
    **不能只用 source_id**：同一论文常有多个 source_id（不同入口）。
    """
    if src.get('work_id'):
        return 'work:' + norm_key(str(src['work_id']))
    doi = src.get('doi') or ''
    if doi:
        return 'doi:' + norm_key(doi)
    title = src.get('title') or src.get('title_zh') or src.get('title_en') or ''
    if title:
        return 'title:' + norm_key(title)
    return 'sid:' + norm_key(str(src.get('source_id') or ''))


def dedupe_sources(sources):
    """按作品去重。**来源卡与 sources.json 是同一份材料，不能重复计数**。

    返回 {works, duplicates, count}：
      works      —— {work_key: {canonical_source_id, aliases, members}}
      duplicates —— [{kept, merged, reason}]，可回查合并去向
    """
    works, dups = {}, []
    for s in sources:
        k = work_key(s)
        sid = s.get('source_id')
        if k not in works:
            works[k] = {'work_key': k, 'canonical_source_id': sid,
                        'aliases': [sid] if sid else [], 'members': [s]}
        else:
            w = works[k]
            if sid and sid not in w['aliases']:
                w['aliases'].append(sid)
            w['members'].append(s)
            dups.append({'kept': w['canonical_source_id'], 'merged': sid,
                         'work_key': k,
                         'reason': '同一作品的不同入口/阅读版与结构化版，'
                                   '按 work_id/DOI/标题归并，不重复计数'})
    return {'works': works, 'duplicates': dups, 'count': len(works)}


# ---------------------------------------------------------------- 术语归并
def term_key(zh, en):
    """术语去重键：中文优先，无中文时用英文。"""
    return norm_key(zh) or norm_key(en)


def singularize(en):
    """英文词形归一（单复数）。**只处理规则复数，不规则词不动**。

    题面允许「合理归并单复数、缩写和同义表达」，
    但**不把不同概念强行合并** —— 所以这里只做最保守的词形归一。
    """
    t = norm(en).lower()
    if t.endswith('ies') and len(t) > 4:
        return t[:-3] + 'y'
    if t.endswith('ses') and len(t) > 4:
        return t[:-2]
    if t.endswith('s') and not t.endswith(('ss', 'us', 'is')) and len(t) > 3:
        return t[:-1]
    return t


def term_present(term_en, text):
    """英文术语是否出现在文本里，**允许单复数词形差异**。

    两级判据（先严后宽，都不会把不同概念混同）：
      ① 原形直接子串命中
      ② 逐词单数化后，术语的**每个词**都能在文本的相邻词序列里按序命中
         （pore size distribution ↔ pore size distributions）
    **不做模糊匹配**：词必须逐个对上，避免蒙中无关句子。
    """
    t = norm(term_en or '').lower()
    q = norm(text or '').lower()
    if not t or not q:
        return False
    if t in q:
        return True
    tw = [singularize(w) for w in re.findall(r'[a-z][a-z\-]*', t)]
    qw = [singularize(w) for w in re.findall(r'[a-z][a-z\-]*', q)]
    if not tw or len(tw) > len(qw):
        return False
    n = len(tw)
    for i in range(len(qw) - n + 1):
        if qw[i:i + n] == tw:
            return True
    # ③ **人名连写 ↔ 展开式**变体（实测真 bug）：
    #   规范术语 "Brunauer–Emmett–Teller surface area"，
    #   原文写 "the Brunauer, Emmett, and Teller model"。
    #   连字符/破折号在分词时被当分隔符，连写名拆成多词后序贯匹配失败。
    #   判据：术语里的**专名串**（连续首字母大写词）全部在文本中出现，
    #   且术语的**中心词组**（专名之后的普通名词）也在文本中出现。
    #   要求专名**全部**命中，避免只匹配到一个姓氏就蒙中。
    if named_variant_present(term_en, text):
        return True
    return False


def named_variant_present(term_en, text):
    """专名连写式术语是否在文本里以展开式出现。

    只在术语**确实含专名串**（≥2 个首字母大写词相连）时启用，
    普通术语不走这条，避免扩大误收面。
    """
    raw = norm(term_en or '')
    q = norm(text or '')
    if not raw or not q:
        return False
    # 专名串：以 – - 或空格相连的连续大写开头词
    m = re.match(r'^([A-Z][A-Za-z]+(?:[–\-—\s]+[A-Z][A-Za-z]+)+)\s+(.*)$', raw)
    if not m:
        return False
    names = re.findall(r'[A-Z][A-Za-z]+', m.group(1))
    tail = m.group(2).strip()
    if len(names) < 2 or not tail:
        return False
    if not all(re.search(r'\b%s\b' % re.escape(nm), q) for nm in names):
        return False
    # 中心词组也要在文本里（surface area），否则只是提到了人名
    tail_words = [singularize(w) for w in re.findall(r'[a-z]+', tail.lower())]
    q_words = [singularize(w) for w in re.findall(r'[a-z]+', q.lower())]
    k = len(tail_words)
    if not k or k > len(q_words):
        return False
    return any(q_words[i:i + k] == tail_words
               for i in range(len(q_words) - k + 1))


def merge_candidates(terms):
    """找出**可能重复**的术语组，供合并判断。

    **只给候选，不自动合并**：题面明文「不把不同概念强行合并」。
    三条线索（任一命中即为候选，须人工/证据确认）：
      ① 中文归一化键相同
      ② 英文单数化后相同（pore size distributions ↔ pore size distribution）
      ③ 一方是另一方的缩写（括注里的首字母缩略）
    返回 [{key, term_ids, reason}]。
    """
    groups = {}
    for t in terms:
        tid = t.get('term_id')
        zk = norm_key(t.get('zh', ''))
        ek = singularize(t.get('en', ''))
        for kind, k in (('zh', zk), ('en_singular', ek)):
            if not k:
                continue
            g = groups.setdefault((kind, k), {'reason': kind, 'term_ids': []})
            if tid not in g['term_ids']:
                g['term_ids'].append(tid)
    out = []
    for (kind, k), g in sorted(groups.items()):
        if len(g['term_ids']) >= 2:
            out.append({'key': k, 'kind': kind,
                        'term_ids': sorted(g['term_ids']),
                        'reason': ('中文表达归一化后相同' if kind == 'zh'
                                   else '英文单复数词形归一后相同'),
                        'needs_confirmation': True,
                        'note': '仅为候选，须核对概念是否真的同一，'
                                '不得把不同概念强行合并'})
    return out


def acronym_of(en):
    """从英文表达推首字母缩略（Pore Size Distribution → PSD）。"""
    words = re.findall(r'[A-Za-z][A-Za-z\-]*', norm(en))
    stop = {'of', 'the', 'and', 'for', 'in', 'on', 'a', 'an', 'by'}
    ini = [w[0].upper() for w in words if w.lower() not in stop]
    return ''.join(ini) if len(ini) >= 2 else ''


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 2:
        print('用法: python3 term_core.py <quote> [term_zh] [term_en]')
        sys.exit(2)
    print(json.dumps(classify_support(sys.argv[1],
                                      sys.argv[2] if len(sys.argv) > 2 else '',
                                      sys.argv[3] if len(sys.argv) > 3 else ''),
                     ensure_ascii=False, indent=1))