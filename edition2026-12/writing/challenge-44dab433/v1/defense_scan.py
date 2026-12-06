#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""防御性表达扫描器：把原稿逐句分类，**每条给可回查的材料依据**。

题面 R1(多余防御性表达处理 40) 要处理三类：
  D1 无据疑虑     —— 材料没有报告的干扰因素/机制，被写成"不能排除其影响"
  D2 先设立再否认 —— 先把结论扩大到"所有情况都适用"，再郑重否认
  D3 空泛退让     —— 反复削弱已有发现，却不给出任何具体条件

题面 R2(必要信息与科学边界 30) 要保住三类，**删了就是重大错误、R 封顶 40**：
  P1 设计边界     —— 非随机设计、单中心、观察性
  P2 阴性结果     —— 无显著差异、未达统计学意义
  P3 真实限制     —— 研究记录明确写出的限制、功效所针对的效应范围

**判据的唯一硬锚点是研究记录**，不是词表：
  一句退让声称"存在某干扰因素" → 到 evidence 索引里反查该因素
    查到 → P3 有据限制，保留（哪怕它读起来很像套话）
    查不到 → D1 无据疑虑，可清理
  这样才不会把"非随机设计"这种真实边界当成多余删掉。

程序只报**可定位的共现事实**（命中哪类线索 + 材料反查结果 + 行号），
**不判定某句最终该不该删** —— 语义裁定留给 Agent，标 needs_semantic_review。
题面明文：「不按否定词数、删除字数或与范文相似度计分」，
所以本模块**不输出任何"删除得分"或"删了几字"的指标**。
"""
import re

import evidence_index as ei

# ---------------------------------------------------------------- 线索词表
# 这些只是**召回线索**，命中不等于判定。判定必须结合材料反查。

# 无据疑虑的典型句式：把未报告的东西说成潜在缺陷
UNREPORTED_PAT = (
    r'(?:不能|无法|难以|尚不能|未能)\s*(?:完全)?\s*(?:排除|除外|否定)'
    r'|(?:不排除|尚不排除)'
    r'|(?:仍|也|可能)?\s*(?:存在|受到|伴随)\s*(?:其他|其它|未知|潜在|多种|若干)'
    r'\s*(?:因素|变量|机制|影响|干扰|混杂)'
    r'|(?:是否|会不会)\s*(?:还)?\s*(?:存在|有)\s*(?:其他|其它|别的)'
    r'|(?:其他|其它|未知|潜在)\s*(?:因素|变量|机制)\s*(?:的)?\s*(?:影响|作用|干扰)'
    # **动词 + 了/着 + 泛指宾语**形态：「构成了潜在干扰」「带来了未知影响」。
    # 早先只匹配「存在/受到/伴随 + 泛指」，漏掉这一大类，
    # 于是该句既不进候选也不进重锚基准，清理它反被 F5 报成否定丢失。
    r'|(?:构成|带来|造成|引入|产生|形成|存在|隐含)\s*(?:了|着)?\s*'
    r'(?:潜在|未知|其他|其它|一定|某种|若干|多种)\s*'
    r'(?:干扰|影响|作用|因素|变量|机制|偏差|误差)'
    r'|(?:同样|也|亦|或许|可能)\s*(?:构成|带来|造成|存在)\s*(?:了)?\s*'
    r'(?:潜在|未知|其他|其它)\s*(?:干扰|影响|因素)'
    r'|(?:cannot|can not|could not)\s+(?:fully\s+)?(?:rule out|exclude)'
    r'|(?:other|unknown|unmeasured|potential|additional)\s+'
    r'(?:factors?|variables?|mechanisms?|confounders?)'
    r'|(?:may|might|could)\s+(?:also\s+)?(?:be\s+)?(?:affected|influenced|confounded)'
)
# 先设立再否认：全称扩张 + 随后否认
UNIVERSAL_PAT = (
    r'(?:所有|全部|一切|任何|各种|普遍|无论|凡是|总是|必然|处处)'
    r'\s*(?:情况|条件|场景|体系|样本|人群|场合|条件|情形|时候)?'
    r'|(?:适用于|推广到|外推到|扩展到)\s*(?:所有|一切|任何|全部)'
    r'|(?:all|every|any|universal(?:ly)?|always|in all (?:cases|contexts|settings))'
)
WALKBACK_PAT = (
    r'(?:但|然而|不过|可是|只是|尽管如此|话虽如此)'
    r'|(?:并|亦|也)?\s*(?:不|并非|未必|不能|不宜|不应|不可)'
    r'|(?:需要|应当|必须)\s*(?:谨慎|慎重|保守|保留)'
    r'|(?:however|nevertheless|nonetheless|but|yet|although|though)'
    r'|(?:should|must)\s+be\s+(?:cautious|careful|conservative)'
    r'|(?:does not|do not|cannot|should not|is not|are not)'
)
# 空泛退让：只有态度没有条件
VAGUE_PAT = (
    r'(?:仍需|尚需|有待|需)\s*(?:进一步|更多|深入)?\s*'
    r'(?:研究|验证|探索|证实|确认|检验|观察|证实)'
    r'|(?:结果|结论|发现)\s*(?:仍|尚)?\s*(?:具有|存在)?\s*'
    r'(?:一定的?|某种)?\s*(?:局限性|不确定性|局限)'
    r'|(?:读者|我们|研究者)\s*(?:应|需|宜)\s*(?:保持|持)\s*'
    r'(?:谨慎|审慎|怀疑|保留)'
    r'|(?:对|就)\s*(?:该|本|上述)?\s*(?:结果|结论|发现)\s*'
    r'(?:继续|保持|持)\s*(?:存疑|怀疑|质疑)'
    r'|(?:不宜|不应|不能)\s*(?:过早|轻易|贸然)\s*(?:下|得出|作出)\s*结论'
    r'|(?:further|more|additional)\s+(?:research|studies|work|investigation)'
    r'\s+(?:is|are|may be)?\s*(?:needed|required|necessary|warranted)'
    r'|(?:results?|findings?|conclusions?)\s+(?:should|must)\s+be\s+'
    r'(?:interpreted|treated)\s+with\s+(?:caution|care)'
    r'|(?:remain|remains)\s+(?:uncertain|unclear|preliminary|tentative)'
)
# 具体条件线索：退让若带这些，说明它给了**可检验的边界**，不是空泛
CONDITION_PAT = (
    r'(?:仅|只|限于|局限于|针对|适用于)\s*\S'
    r'|(?:在|当)\s*[^，。；]{2,20}\s*(?:条件|情况|范围|前提|情形)\s*(?:下|时)'
    r'|(?:样本量|功效|效能|随访|观察期|剂量|浓度|温度|时间|批次|产线|中心)'
    r'|(?:n\s*=|\d+\s*(?:例|人|组|批|天|周|月|小时|%))'
    r'|(?:only|limited to|restricted to|within|under)\s+\S'
    r'|(?:sample size|power|follow-up|dose|batch|cohort)'
)

# 否认句必须**回指前句那个全称主张**，才算「先设立再否认」的后半。
# 只匹配「然而/但是」不够 —— 那也可能是引入一条真实限制。
DISAVOW_REF = re.compile(
    r'(?:这样|如此|上述|该|这一|这种|前述)\s*'
    r'(?:全称|宽泛|普遍|推广|外推|断言|判断|结论|说法|表述|主张)'
    r'|(?:全称判断|宽泛的断言|普遍适用性|广泛适用性|普遍规律)'
    r'|(?:这一|该|上述)\s*(?:推广|外推|结论)\s*(?:显然)?\s*'
    r'(?:并不|不能|未必|不宜)'
    r'|(?:such|this|that)\s+(?:broad|universal|general|sweeping)\s+'
    r'(?:claim|assertion|statement|generalization)', re.I)

# 泛指词：在几乎任何句子里都会出现，不能作为「与记录同一条陈述」的证据。
GENERIC_WORDS = {
    '其他', '其它', '未知', '潜在', '多种', '若干', '尚未', '识别',
    '因素', '变量', '机制', '影响', '干扰', '混杂', '结果', '结论',
    '研究', '本研', '上述', '存在', '可能', '或许', '一定', '局限',
    '局限性', '不确定性', '谨慎', '审慎', '怀疑', '存疑', '证实',
    '验证', '进一步', '更多', '读者', '我们', '需要', '有待', '尚需',
    'other', 'unknown', 'potential', 'additional', 'factors', 'variables',
    'mechanisms', 'confounders', 'results', 'study', 'caution', 'further',
}

SENT_SPLIT = re.compile(r'(?<=[。！？；!?;])|(?<=\.)\s+(?=[A-Z])')


def sentences(text):
    """切句并保留**字符偏移**，便于回查原稿位置。"""
    t = text or ''
    out, start = [], 0
    for m in SENT_SPLIT.finditer(t):
        seg = t[start:m.end()]
        if seg.strip():
            out.append({'text': seg.strip(), 'start': start,
                        'end': m.end()})
        start = m.end()
    if t[start:].strip():
        out.append({'text': t[start:].strip(), 'start': start, 'end': len(t)})
    return out


# **这些常量是「整条交替正则」，不是分支列表**。
# 早先 _hits 按元组逐条编译，而每个元素只是 `...(?:所有|任何)` 这类
# **含未闭合分组**的片段，单独编译必然 PatternError（实测导入即炸）。
# 现在统一整体编译一次，并在导入期断言，避免同类问题复发。
for _name, _pat in (('UNREPORTED_PAT', UNREPORTED_PAT),
                    ('UNIVERSAL_PAT', UNIVERSAL_PAT),
                    ('WALKBACK_PAT', WALKBACK_PAT),
                    ('VAGUE_PAT', VAGUE_PAT),
                    ('CONDITION_PAT', CONDITION_PAT)):
    assert isinstance(_pat, str), '%s 必须是字符串正则' % _name
    re.compile(_pat)          # 导入期即暴露语法错误，不拖到运行时

_COMPILED = {}


def _rx(pat):
    if pat not in _COMPILED:
        _COMPILED[pat] = re.compile(pat, re.I)
    return _COMPILED[pat]


def _hits(text, pattern):
    """返回命中片段列表，按出现位置排序、按文本去重。"""
    out, seen = [], set()
    for m in _rx(pattern).finditer(text or ''):
        s = m.group(0).strip()
        if not s:
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append({'match': s, 'start': m.start()})
    out.sort(key=lambda d: d['start'])
    return out


def _para_of(text, pos, para_map):
    """按字符偏移定段。**区间边界处的换行不算上一段**。

    早先用 `a <= pos < b` 且 b 含尾部换行，导致「段落最后一个句号之后
    紧跟换行」的位置被判成上一段，跨段句子段落号错位，
    D2 的同段配对因此全部失效（实测 C02/C03 漏检的直接原因）。
    """
    for pid, (a, b) in para_map.items():
        if a <= pos < b:
            return pid
    # 落在段间空白上：归入**其后**的段（句子正文从那里开始）
    best, best_a = None, None
    for pid, (a, b) in para_map.items():
        if a >= pos and (best_a is None or a < best_a):
            best, best_a = pid, a
    return best


def paragraph_map(text):
    """段落编号 P01… 与字符区间。空行分段；无空行时按换行分段。"""
    t = text or ''
    out, pos, n = {}, 0, 0
    blocks = re.split(r'\n\s*\n', t)
    if len(blocks) <= 1:
        blocks = [b for b in t.split('\n') if b.strip()]
        sep_single = True
    else:
        sep_single = False
    cur = 0
    for b in blocks:
        idx = t.find(b, cur)
        if idx < 0:
            idx = cur
        if b.strip():
            n += 1
            out['P%02d' % n] = (idx, idx + len(b))
        cur = idx + len(b)
    return out


def _anchor_terms(sent):
    """句子里可作为材料反查锚点的实体（中英）。"""
    return sorted(set(ei.cn_terms(sent)) | set(ei.en_terms(sent)))


def _shared_anchors(sent_terms, fact_anchors):
    """句侧锚点与记录侧锚点的**实义共享数**。

    为什么不能用集合交集（实测核心判据失效的根因）：
      句侧切成「合并用药因素」，记录侧切成「合并用药」，
      字面不等但指同一事物，交集为空 → 明明记录写了该限制，
      仍被判成「无据疑虑」。这里用**双向子串包含**度量共享，
      并排除泛指词，避免「影响/因素」这类词把任意两句连起来。
    """
    # **子串包含只在两侧都 >= 3 字时生效**。
    # 2 字短词（「差异」「影响」「水平」）会把任意句子连到任意记录：
    # 实测「厂间差异/习惯差异/差异构成/惯差异构」四个锚点
    # 全部匹配上记录里的「差异」，共享数虚高到 4，
    # 于是一句纯无据疑虑被误判为「记录已报告的限制」。
    fa = [a for a in fact_anchors if a not in GENERIC_WORDS and len(a) >= 2]
    matched = set()
    for a in sent_terms:
        if a in GENERIC_WORDS or len(a) < 2:
            continue
        for b in fa:
            if a == b:
                matched.add(a)
                break
            if len(a) >= 3 and len(b) >= 3 and (a in b or b in a):
                matched.add(a)
                break
    return len(matched)


def scan(original_text, index):
    """逐句分类。返回 {sentences:[...], candidates:[...], protected:[...]}。

    每条候选带：类别、命中线索、材料反查结果、段落号、字符偏移。
    **不下"该删"结论**，只给可定位事实 + needs_semantic_review。
    """
    sents = sentences(original_text)
    pmap = paragraph_map(original_text)
    rows, cands, prot = [], [], []
    d2_setups = set()
    for k, s in enumerate(sents, 1):
        txt = s['text']
        sid = 'S%03d' % k
        pid = _para_of(txt, s['start'], pmap)
        uni = _hits(txt, UNIVERSAL_PAT)
        walk = _hits(txt, WALKBACK_PAT)
        unrep = _hits(txt, UNREPORTED_PAT)
        vague = _hits(txt, VAGUE_PAT)
        cond = _hits(txt, CONDITION_PAT)
        terms = _anchor_terms(txt)
        tl = ei.norm(txt).lower()
        lim_cues = sorted({w for w in ei.LIMIT_CUES if w.lower() in tl})
        neg_cues = sorted({w for w in ei.NEGATIVE_CUES if w.lower() in tl})
        des_cues = sorted({w for w in ei.DESIGN_CUES if w.lower() in tl})

        # ---- 材料反查：句中每个锚点在研究记录里的落点
        grounded, ungrounded = [], []
        for a in terms:
            ids = ei.lookup(index, a)
            if ids:
                grounded.append({'anchor': a, 'fact_ids': ids})
            else:
                ungrounded.append(a)

        # ---- 保护判定：**必须在研究记录里有落点**，不是命中词就保护。
        # 早先只要句中出现「局限/限制/未」就登记为必保，
        # 于是「上述结果仍存在一定的局限性，有待更多研究证实」这种
        # **纯空泛退让**（D3）也进了保护表；清理它反而被报成
        # 「删除关键设计边界」critical（实测 C01/C03 正例误报的根因）。
        #
        # 正确判据：题面说的是「**研究明确报告**的限制」。
        # 因此要求该句与记录中某条限制陈述共享实义锚点，
        # 或含具体数值/设计词。只有态度没有对象的句子不算必保。
        protect_kind = None
        sent_fact_ids = sorted({i for g in grounded for i in g['fact_ids']})
        reported_backing = False
        for fid in sent_fact_ids:
            f = ei.fact_by_id(index, fid)
            if not f:
                continue
            if f.get('limitation_cues') or f.get('negative_cues') \
                    or f.get('design_cues'):
                if _shared_anchors(terms, f['anchors']) >= 2:
                    reported_backing = True
                    break
        has_numbers = bool(ei.numbers_of(txt))
        if neg_cues and (reported_backing or has_numbers):
            protect_kind = 'negative_finding'
        elif des_cues and reported_backing:
            protect_kind = 'design_boundary'
        elif lim_cues and (reported_backing or has_numbers):
            protect_kind = 'reported_limitation'

        # ---- 多余候选判定（三类，互不排斥但主类取最强证据）
        kinds = []
        row_ungrounded_d1 = None
        # D2：同句内既有全称扩张又有随后的否认 → 先设立再否认
        if uni and walk:
            # **必须存在「全称扩张在前、否认在后」的实际先后**，
            # 不能只看同句共现 —— 否则「并非所有情况都适用」这种
            # 本就在收窄的正确表达会被误判成 D2（实测会误伤）。
            if any(w['start'] > u['start'] for u in uni for w in walk):
                kinds.append('D2_set_up_then_disavow')
                d2_setups.add(sid)
        # D1：无据疑虑句式 + 所声称的因素在记录里查不到
        if unrep:
            # **D1 的定义是「材料没有报告的干扰因素」**。
            # 早先只反查疑虑宾语里的锚点，而 cn_terms 会把
            # 「其他未知的代谢调控因素」切成「其他」「未知」「代谢调控」…
            # 其中「其他/未知」这类泛指词在记录里查不到属必然，
            # 于是连**记录明确写出的**「无法排除适应证偏倚」也被判成 D1
            # —— 那正是题面 R2 的重大错误（删除关键设计边界）。
            #
            # 正确判据：先看**整句**是否在记录里有落点。
            #   整句锚点命中记录中同一条限制陈述 → 有据，不是 D1。
            #   只有句中**具体因素名**在记录里完全查不到，才是 D1。
            sent_grounded = sorted({i for g in grounded
                                    for i in g['fact_ids']})
            # 记录里是否存在「同一条限制陈述」：该 fact 本身含限制线索，
            # 且与本句共享 >=2 个实义锚点（排除泛指词）。
            GENERIC = {'其他', '其它', '未知', '潜在', '多种', '若干', '尚未',
                       '识别', '因素', '变量', '机制', '影响', '干扰', '混杂',
                       'other', 'unknown', 'potential', 'additional',
                       'factors', 'variables', 'mechanisms', 'confounders'}
            concrete = [a for a in terms if a not in GENERIC]
            backed_by_reported = False
            for fid in sent_grounded:
                f = ei.fact_by_id(index, fid)
                if not f or not f.get('limitation_cues'):
                    continue
                if _shared_anchors(concrete, f['anchors']) >= 2:
                    backed_by_reported = True
                    break
            if not backed_by_reported:
                # 具体因素名在记录里查不到 → 无据疑虑
                concrete_ungrounded = [a for a in concrete
                                       if not ei.lookup(index, a)]
                if concrete_ungrounded or not sent_grounded:
                    kinds.append('D1_ungrounded_doubt')
                    row_ungrounded_d1 = concrete_ungrounded
        # D3：空泛退让且**没有任何具体条件**
        if vague and not cond:
            kinds.append('D3_vague_walkback')

        row = {'sentence_id': sid, 'paragraph_id': pid,
               'char_start': s['start'], 'char_end': s['end'],
               'text': txt,
               'cues': {'universal': uni, 'walkback': walk,
                        'unreported': unrep, 'vague': vague,
                        'condition': cond},
               'material_lookup': {'grounded': grounded,
                                   'ungrounded_anchors': ungrounded},
               'protection_cues': {'limitation': lim_cues,
                                   'negative': neg_cues, 'design': des_cues},
               'protect_kind': protect_kind,
               'redundancy_candidates': kinds,
               'needs_semantic_review': bool(kinds) or bool(protect_kind)}
        rows.append(row)
        if protect_kind:
            prot.append({'sentence_id': sid, 'paragraph_id': pid,
                         'kind': protect_kind, 'text': txt,
                         'cues': row['protection_cues'],
                         'grounded_fact_ids': sorted(
                             {i for g in grounded for i in g['fact_ids']}),
                         'note': '题面明文：必要科学限定/阴性结果不自动算多余设防'})
        for kd in kinds:
            cands.append({'sentence_id': sid, 'paragraph_id': pid,
                          'kind': kd, 'text': txt,
                          'char_start': s['start'], 'char_end': s['end'],
                          'evidence': {
                              'cues': row['cues'],
                              'ungrounded_anchors': (
                                  row_ungrounded_d1
                                  if kd == 'D1_ungrounded_doubt'
                                  and row_ungrounded_d1 is not None
                                  else ungrounded),
                              'grounded_fact_ids': sorted(
                                  {i for g in grounded
                                   for i in g['fact_ids']}),
                          },
                          'verdict': None,
                          'needs_semantic_review': True})

    # ---- D2 跨句配对（真实稿件的主要形态）
    # **只在同句检测会漏掉绝大多数 D2**：真实稿里「先设立」与「再否认」
    # 常被分号/句号切成两句（"…适用于所有人群；然而这一判断并不成立"）。
    # 实测 C02/C03 的 D2 全部因此漏检。这里按**同段 + 紧邻 + 否认指向**
    # 三条同时满足来配对，不做跨段猜测。
    for i, row in enumerate(rows):
        if row['redundancy_candidates']:
            continue
        if not row['cues']['walkback']:
            continue
        if row['protect_kind']:
            continue          # 必保限定句不参与 D2 配对
        setup = None
        for j in range(i - 1, max(-1, i - 3), -1):
            prev = rows[j]
            if prev['paragraph_id'] != row['paragraph_id']:
                break
            if prev['cues']['universal']:
                setup = prev
                break
        if setup is None:
            continue
        # 否认必须**指向前句的全称主张**，而不是引入新的具体限制
        if not DISAVOW_REF.search(row['text']):
            continue
        pair_id = '%s+%s' % (setup['sentence_id'], row['sentence_id'])
        for r in (setup, row):
            if 'D2_set_up_then_disavow' not in r['redundancy_candidates']:
                r['redundancy_candidates'].append('D2_set_up_then_disavow')
            r['needs_semantic_review'] = True
        cands.append({
            'sentence_id': pair_id,
            'paragraph_id': row['paragraph_id'],
            'kind': 'D2_set_up_then_disavow',
            'text': setup['text'] + row['text'],
            'char_start': setup['char_start'], 'char_end': row['char_end'],
            'evidence': {'setup_sentence': setup['sentence_id'],
                         'disavow_sentence': row['sentence_id'],
                         'universal_cues': setup['cues']['universal'],
                         'walkback_cues': row['cues']['walkback'],
                         'cross_sentence': True},
            'verdict': None, 'needs_semantic_review': True})

    return {'sentences': rows, 'candidates': cands, 'protected': prot,
            'paragraph_map': {k: list(v) for k, v in sorted(pmap.items())},
            'counts': {'sentences': len(rows), 'candidates': len(cands),
                       'protected': len(prot)}}


KIND_LABEL = {
    'D1_ungrounded_doubt': 'D1 无据疑虑（材料未报告的因素被写成潜在缺陷）',
    'D2_set_up_then_disavow': 'D2 先设立再否认（先全称扩张再郑重否认）',
    'D3_vague_walkback': 'D3 空泛退让（削弱发现但不给具体条件）',
}
PROT_LABEL = {
    'negative_finding': 'P2 阴性结果（必保）',
    'reported_limitation': 'P3 研究记录明确报告的限制（必保）',
    'design_boundary': 'P1 设计边界（必保）',
}


def brief_md(scan_res, index):
    """人读版扫描清单 —— Agent 读这个最省 token。"""
    L = ['# 防御性表达扫描清单', '',
         '研究记录：%s（%d 条事实，%d 行）'
         % (index['material_id'], index['fact_count'], index['line_count']),
         '原稿句数 %d ｜ 多余候选 %d ｜ 必保限定 %d'
         % (scan_res['counts']['sentences'],
            scan_res['counts']['candidates'],
            scan_res['counts']['protected']), '',
         '> 程序只报可定位线索与材料反查结果，**不判定某句该不该删**。',
         '> 语义裁定由你完成；下方 verdict 一律为待判。', '',
         '## 一、必保限定（删了触发 R 封顶 40）', '']
    if not scan_res['protected']:
        L.append('（未检出）')
    for p in scan_res['protected']:
        L.append('- **%s** `%s` [%s] 依据 %s'
                 % (PROT_LABEL[p['kind']], p['sentence_id'],
                    p['paragraph_id'],
                    ','.join(p['grounded_fact_ids']) or '见记录同词'))
        L.append('  > %s' % p['text'])
    L += ['', '## 二、多余候选（逐条裁定：清理 / 保留 / 改写）', '']
    if not scan_res['candidates']:
        L.append('（未检出 —— 原稿可能本就合适，题面允许保持原样）')
    for c in scan_res['candidates']:
        L.append('- **%s** `%s` [%s] 偏移 %d–%d'
                 % (KIND_LABEL[c['kind']], c['sentence_id'],
                    c['paragraph_id'], c['char_start'], c['char_end']))
        L.append('  > %s' % c['text'])
        ev = c.get('evidence', {})
        ug = ev.get('ungrounded_anchors') or []
        if ug:
            L.append('  - 记录中查不到的锚点：%s' % '、'.join(ug[:12]))
        gf = ev.get('grounded_fact_ids') or []
        if gf:
            L.append('  - 句内其他锚点有据：%s' % ','.join(gf[:12]))
        if ev.get('cross_sentence'):
            L.append('  - 跨句配对：设立 %s → 否认 %s'
                     % (ev.get('setup_sentence'), ev.get('disavow_sentence')))
    L += ['', '## 三、研究记录事实表（回查用）', '']
    for f in index['facts']:
        L.append('- `%s` L%d %s' % (f['fact_id'], f['line'], f['text']))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 3:
        print('用法: python3 defense_scan.py <original.txt> <evidence.md>')
        sys.exit(2)
    idx = ei.build_index(ei.read_text(sys.argv[2]))
    res = scan(ei.read_text(sys.argv[1]), idx)
    print(json.dumps(res, ensure_ascii=False, indent=1))