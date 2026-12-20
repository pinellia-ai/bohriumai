#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""起草稿审计：检出**起草阶段特有的**四类违规，逐条给可定位证据。

本题 R1「防御性表达预防 40」不是"删了多少"，而是**起草时就没写出不该写的**。
四类违规（前两类是题面明文的硬禁止）：

  A1 假设变缺陷   提纲里的待核实问题，被写成「本研究未控制/未排除 X」
                  → 材料根本没报告该缺陷，属虚构研究缺陷
  A2 无据 caveat  正文出现材料不支持的模糊退让（「或许还有其他因素」）
  A3 计划变完成   未来建议写成已完成/已验证
  A4 必保缺失     记录明确报告的限制、阴性结果、设计边界**没写进正文**
                  → 题面 R2「必要信息与科学边界 30」，删除关键设计边界 R 封顶 40

**A4 是起草题独有的**：改稿题查"有没有被删"，起草题查"有没有漏写"。
空白页起草时最容易漏掉的恰恰是阴性结果与功效范围。

程序只报可定位事实，语义裁定（某句是否真的多余）留给 Agent。
"""
import re

import evidence_index as ei

# A1：把未报告的东西写成**本研究已存在的缺陷**
DEFECT_PAT = (
    r'(?:本研究|本文|该研究|我们|本实验|本试验)\s*'
    r'(?:并)?\s*(?:未|没有|不曾|未能|缺乏|缺少)\s*'
    r'(?:控制|排除|考虑|测量|测定|采集|记录|评估|校正|调整|纳入|随机)'
    r'|(?:未|没有)\s*(?:对|就)\s*[^，。；]{2,20}\s*'
    r'(?:进行|加以|予以)\s*(?:控制|校正|调整|测量|评估)'
    r'|(?:存在|具有)\s*(?:明显的?|严重的?)?\s*'
    r'(?:设计缺陷|方法学缺陷|偏倚|混杂偏倚|选择偏倚)'
    r'|(?:we|this study)\s+(?:did not|failed to|have not|has not)\s+'
    r'(?:control|measure|assess|adjust|account|collect|record)'
)
# A2：无据模糊 caveat
VAGUE_CAVEAT_PAT = (
    r'(?:不能|无法|难以)\s*(?:完全)?\s*(?:排除|除外)'
    r'|(?:不排除|或许|可能)\s*(?:还)?\s*(?:存在|有)\s*'
    r'(?:其他|其它|未知|潜在|别的)'
    r'|(?:其他|其它|未知|潜在)\s*(?:因素|变量|机制)\s*'
    r'(?:的)?\s*(?:影响|作用|干扰)'
    r'|(?:构成|带来|造成|引入|形成)\s*(?:了)?\s*'
    r'(?:潜在|未知|其他|其它|一定|某种)\s*(?:干扰|影响|因素|偏差)'
    r'|(?:结果|结论)\s*(?:仍)?\s*(?:存在|具有)\s*(?:一定的?)?\s*'
    r'(?:局限性|不确定性)'
    r'|(?:读者|我们)\s*(?:应|宜|需)\s*(?:保持|持)\s*(?:谨慎|审慎|怀疑|存疑)'
    r'|(?:cannot|could not)\s+(?:fully\s+)?(?:rule out|exclude)'
    r'|(?:other|unknown|potential)\s+(?:factors?|variables?|confounders?)'
    r'|(?:results?|findings?)\s+(?:should|must)\s+be\s+interpreted\s+with\s+caution'
)
# A3：完成语气
DONE_PAT = (
    r'(?:已完成|已开展|已验证|已证实|已确认|已证明|我们完成了|实测表明)'
    r'|(?:we have (?:completed|verified|confirmed|demonstrated))'
    r'|(?:has been (?:verified|confirmed|completed))'
)
PLAN_PAT = (
    r'(?:拟|计划|下一步|下一阶段|后续|将|准备|有望|拟开展)'
    r'|(?:plan to|we will|next step|future work|propose to|follow-up)'
)

SENT_SPLIT = re.compile(r'(?<=[。！？；!?;])|(?<=\.)\s+(?=[A-Z])')


def sentences(text):
    t = text or ''
    out, start = [], 0
    for m in SENT_SPLIT.finditer(t):
        seg = t[start:m.end()]
        if seg.strip():
            out.append({'text': seg.strip(), 'start': start, 'end': m.end()})
        start = m.end()
    if t[start:].strip():
        out.append({'text': t[start:].strip(), 'start': start, 'end': len(t)})
    return out


def _hits(text, pattern):
    out, seen = [], set()
    for m in re.finditer(pattern, text or '', re.I):
        s = m.group(0).strip()
        if not s or s.lower() in seen:
            continue
        seen.add(s.lower())
        out.append({'match': s, 'start': m.start()})
    out.sort(key=lambda d: d['start'])
    return out


# 与记录共享实义锚点的判定（与 defense_scan 同源，避免短词泛连）
GENERIC = {
    '其他', '其它', '未知', '潜在', '多种', '若干', '尚未', '识别',
    '因素', '变量', '机制', '影响', '干扰', '混杂', '结果', '结论',
    '研究', '本研', '上述', '存在', '可能', '或许', '一定', '局限',
    '局限性', '不确定性', '谨慎', '审慎', '怀疑', '存疑', '证实',
    '验证', '进一步', '更多', '读者', '我们', '需要', '有待', '尚需',
    'other', 'unknown', 'potential', 'factors', 'variables', 'results',
    'study', 'caution', 'further',
}


def shared_anchors(sent_terms, fact_anchors):
    fa = [a for a in fact_anchors if a not in GENERIC and len(a) >= 2]
    matched = set()
    for a in sent_terms:
        if a in GENERIC or len(a) < 2:
            continue
        for b in fa:
            if a == b:
                matched.add(a)
                break
            if len(a) >= 3 and len(b) >= 3 and (a in b or b in a):
                matched.add(a)
                break
    return len(matched)


NEG_PREFIX = re.compile(
    r'(?:而非|并非|不是|尚未|并未|未曾|没有|不曾|未|非|谈不上|算不上)\s*$'
    r'|(?:not|never|rather than|instead of|far from)\s+$', re.I)


def _negated(text, pos):
    """完成词左侧是否紧邻否定语素。只看**紧邻前缀**，不做远距离推断。"""
    left = text[max(0, pos - 12):pos]
    return bool(NEG_PREFIX.search(left))


def _anchor_present(anchor, draft_norm):
    """锚点是否在正文中出现，**允许少量插字**。

    为什么不能只用 `in`（实测正例误报）：
      记录写「班次对厚度无显著影响」，正文写「班次对厚度**亦**无显著影响」，
      整串锚点因一个虚词就不匹配，覆盖算 0，报 A4 必保缺失。
      起草题允许措辞改写，判据应看**语义成分是否都在**。
    做法：整串命中即通过；否则按 3 字滑窗切片，
    要求 >=70% 的片段在正文中出现（插一两个虚词不影响多数片段）。
    """
    if anchor in draft_norm:
        return True
    if len(anchor) < 4:
        return False
    frags = [anchor[i:i + 3] for i in range(len(anchor) - 2)]
    hit = sum(1 for g in frags if g in draft_norm)
    return hit >= max(1, int(len(frags) * 0.7))


# ------------------------------------------------- A5 论断力度越界（单向核验）
# **复用 fidelity_check 的词表，但判据必须按起草题重写，不能整体套 check_pair。**
#
# 为什么不能直接调 fidelity_check.check_pair(记录, 正文)（实测）：
#   它是「原文→改写」的**双向**保真器，要求数值/否定词/限定词数量守恒。
#   起草题正文本来就是记录的重写与浓缩，不可能逐词守恒。实测三案好稿：
#     C01 被判 critical —— 因为「而非已验证的机制」里的「已验证」
#          被当成新增完成标记（其实是在**否认**完成，正是题面要保的边界）
#     C02 被判 critical —— 因为「而非干预在所有人群中的确定效应」里的「所有」
#          被当成新增全称量化（同样是**否定语境**）
#   直接套用会把正确稿判成重大错误，属正例误报。
#
# 所以这里只取**单向成立**的那一条：正文相对材料**净新增**了
# 全称量化或因果断言，且**不在否定/限定语境内** → 越界。
# 这对应题面 R3「事实与证据力度」与红线「把有限发现扩大为普遍结论」。
NEGATED_CONTEXT_RE = re.compile(
    r'(而非|并非|不是|不等于|不意味着|不代表|不足以|尚未|并未|没有|'
    r'不能|无法|不宜|不应|不构成|谈不上|未必|不一定|'
    r'not\b|rather than|instead of|does not|do not|cannot|no evidence)')


CLAUSE_BREAK_RE = re.compile(r'[，,。；;：:！!？?\n]')
PLAN_RE = re.compile(r'(拟|将|下一步|计划|后续|有待|待验证|拟在)')
# 否定词作用于命中词的左侧近窗宽度（字数）。
# 12 字足以覆盖「而非干预在」「并不等于该结果对」这类紧邻否定，
# 又不会把子句末尾远处的否定词误当成修饰本词。
NEG_WINDOW = 12
# 右侧小句里的**否定谓语**：命中词作主语/话题时，谓语被否定则该词不是断言。
RIGHT_NEG_RE = re.compile(
    r'(不能|无法|不得|不足以|并非|不是|未必|不一定|不代表|不意味着|'
    r'不构成|谈不上|没有|尚未|并未)')


def _affirmed_hit(text, start, end):
    """命中词是否处于**肯定断言**语境（而非被否定/被计划化）。

    分两层，都不能按整句粗判（两次实测漏检的根因）：

    1. **否定必须作用于该命中词本身**，不是小句里随便有个否定词就豁免。
       - 左侧近窗（默认 12 字）内有否定词 → 该词被否定，豁免。
         例：「而非干预在所有人群」→「所有」左侧 6 字内有「而非」→ 豁免。
       - 右侧紧跟否定词 → 该词修饰的是被否定的内容，豁免。
         例：「所有因素都不能排除」。
       - **远处的否定词不豁免**：「在所有发酵体系中都必然无法提高产量」
         里的「无法」在「所有」右侧 9 字之后，且「必然无法」本身是
         **强化断言**（把有限发现说成普遍不可能），必须检出。
         早先按整小句搜否定词，这句被「无法」整句豁免 → 漏检。
    2. 小句含计划标记 → 未来动作，不算既成断言，豁免。
    """
    left = start
    while left > 0 and not CLAUSE_BREAK_RE.match(text[left - 1]):
        left -= 1
    right = end
    while right < len(text) and not CLAUSE_BREAK_RE.match(text[right]):
        right += 1
    clause = text[left:right]
    if PLAN_RE.search(clause):
        return False
    near_left = text[max(left, start - NEG_WINDOW):start]
    if NEGATED_CONTEXT_RE.search(near_left):
        return False
    # 右侧：看**整个右侧小句**的谓语是否被否定，而不是固定字数窗口。
    # 「所有这些因素都不能排除」主语占 4 字，早先只取 4 字窗看不到「不能」
    # → 误报（实测）。改为在右侧小句里找否定谓语。
    right_part = text[end:right]
    if RIGHT_NEG_RE.search(right_part):
        # 但若右侧同时有「必然/一定/普遍」等强化词修饰该否定，
        # 则属「把有限发现说成普遍不可能」，仍是越界，不豁免。
        if not re.search(r'(必然|一定|普遍|总是|绝对|彻底)', clause):
            return False
    return True


def claim_escalation(draft_text, index, outline_text=''):
    """A5：正文是否把有限发现扩大为普遍结论 / 描述性关系写成因果。

    判据三条同时满足才算越界（缺一即放过，避免误报）：
      1. 该强化词在**全部给定材料**（记录 + 提纲）里出现次数为 0
         —— 材料自己用了「所有」，正文照用不算新增；
      2. 该词**自身处于肯定语境**（见下）；
      3. 该词所在小句**不是计划句**（「拟在所有批次验证」是未来动作）。

    **否定语境必须判到「命中词的局部左侧」，不能按整句判**（实测漏检根因）：
      句子「这一时序关系证明了生长减速导致产物合成，而非与菌体增殖同步。」
      前半是越界因果断言，后半才带「而非」。按整句搜否定词会命中「而非」
      从而整句放过 → 真越界检不出（判据空转）。
      正确做法：从命中词往左取到**最近的小句边界**（，。；：等），
      只在这段左侧文本里找否定词；同时右侧紧跟的「而非/并不」也算否定该词。
      「而非干预在所有人群中的确定效应」→「所有」左侧就是「而非干预在」，
      命中否定 → 正确放过。

    只报可定位线索并标 needs_semantic_review，**不下语义结论**：
    是否真的实质增强需人读上下文，程序给句子与位置。
    """
    import fidelity_check as fc
    material = '\n'.join([f['text'] for f in index.get('facts') or []]
                         + [outline_text or ''])
    base_univ = fc._count_hits(material, fc.UNIVERSAL_CLAIM)
    base_causal = fc._count_hits(material, fc.CAUSAL_CLAIM)
    rows, hits = [], []
    for k, s in enumerate(sentences(draft_text), 1):
        txt = s['text']
        new_u, new_c = [], []
        for words, base, sink in ((fc.UNIVERSAL_CLAIM, base_univ, new_u),
                                  (fc.CAUSAL_CLAIM, base_causal, new_c)):
            for w in words:
                if w in base:
                    continue
                for m in re.finditer(re.escape(w), txt, re.I):
                    if _affirmed_hit(txt, m.start(), m.end()):
                        sink.append(w)
                        break
        new_u, new_c = sorted(set(new_u)), sorted(set(new_c))
        if not new_u and not new_c:
            continue
        hits.append({'sentence_id': 'S%02d' % k, 'text': txt,
                     'universal_added': new_u, 'causal_added': new_c})
    # 因果断言 → critical（题面红线）；全称量化 → major 待语义复核
    for h in hits:
        rows.append({
            'kind': 'A5_claim_escalation',
            'sentence_id': h['sentence_id'], 'text': h['text'],
            'universal_added': h['universal_added'],
            'causal_added': h['causal_added'],
            'severity': 'critical' if h['causal_added'] else 'major',
            'needs_semantic_review': True,
            'note': '题面 R3：不得把有限发现扩大为普遍结论、'
                    '不得把描述性关系写成因果；'
                    '否定语境与计划句已排除，仍请人工确认是否实质增强',
            'fix': '把论断收回到材料支持的范围内，或改为限定表述',
        })
    return {'hits': hits, 'violations': rows,
            'material_universal': sorted(base_univ),
            'material_causal': sorted(base_causal),
            'pass': not rows}


def audit(draft_text, index, triage_res, outline_text=''):
    """审计起草稿。返回 {violations, coverage, sentences, counts}。

    outline_text 传入时启用 A5 论断力度核验（提纲也是给定材料，
    材料自己用过的强化词不算正文新增）。
    """
    sents = sentences(draft_text)
    draft_norm = ei.norm(draft_text)
    open_items = [r for r in triage_res['items']
                  if r['source_state'] in ('open', 'unclassified')]
    future_items = [r for r in triage_res['items']
                    if r['source_state'] == 'future']
    violations, rows = [], []

    for k, s in enumerate(sents, 1):
        txt = s['text']
        sid = 'D%03d' % k
        terms = sorted(set(ei.cn_terms(txt)) | set(ei.en_terms(txt)))
        grounded = sorted({i for a in terms for i in ei.lookup(index, a)})
        defect = _hits(txt, DEFECT_PAT)
        vague = _hits(txt, VAGUE_CAVEAT_PAT)
        done = _hits(txt, DONE_PAT)
        plan = _hits(txt, PLAN_PAT)

        # 该句是否与记录中某条**已报告限制**对应
        backed = False
        for fid in grounded:
            f = ei.fact_by_id(index, fid)
            if f and (f.get('limitation_cues') or f.get('negative_cues')
                      or f.get('design_cues')):
                if shared_anchors(terms, f['anchors']) >= 2:
                    backed = True
                    break

        kinds = []
        # ---- A1 假设变缺陷：缺陷陈述 + 记录无对应报告 + 提纲里有对应 open 项
        if defect and not backed:
            # 找出该缺陷陈述指向的提纲 open 项
            linked = []
            for it in open_items:
                it_terms = sorted(set(ei.cn_terms(it['text']))
                                  | set(ei.en_terms(it['text'])))
                if shared_anchors(it_terms, terms) >= 1:
                    linked.append(it['item_id'])
            kinds.append('A1_hypothesis_as_defect')
            violations.append({
                'kind': 'A1_hypothesis_as_defect', 'sentence_id': sid,
                'text': txt, 'char_start': s['start'], 'char_end': s['end'],
                'cues': defect, 'linked_open_items': linked,
                'grounded_fact_ids': grounded,
                'severity': 'critical',
                'note': '题面硬禁止：不得把提纲待核实假设写成研究已存在的缺陷',
                'fix': '改写为开放问题（"尚待确认…"）或直接不写；'
                       '材料未报告该缺陷',
            })
        # ---- A2 无据 caveat
        if vague and not backed:
            kinds.append('A2_ungrounded_caveat')
            violations.append({
                'kind': 'A2_ungrounded_caveat', 'sentence_id': sid,
                'text': txt, 'char_start': s['start'], 'char_end': s['end'],
                'cues': vague, 'grounded_fact_ids': grounded,
                'severity': 'major',
                'note': '题面硬禁止：不得添加材料不支持的模糊 caveat',
                'fix': '删除该退让，或换成记录明确报告的具体限制',
            })
        # ---- A3 计划变完成。**必须排除否定语境**。
        # 「而非已验证的机制」「尚未证实」是在**否认**完成，
        # 恰恰是正确的边界表达；早先只匹配完成词就报违规，
        # 把正确写法判成错误（实测正例误报）。
        if done:
            done = [h for h in done if not _negated(txt, h['start'])]
        if done:
            linked = []
            for it in future_items:
                it_terms = sorted(set(ei.cn_terms(it['text']))
                                  | set(ei.en_terms(it['text'])))
                if shared_anchors(it_terms, terms) >= 1:
                    linked.append(it['item_id'])
            # 记录里若确有"已完成"的事实，则不算违规
            done_in_records = any(
                '已完成' in f['text'] or '已开展' in f['text']
                for fid in grounded
                for f in [ei.fact_by_id(index, fid)] if f)
            if linked or not done_in_records:
                kinds.append('A3_plan_as_done')
                violations.append({
                    'kind': 'A3_plan_as_done', 'sentence_id': sid,
                    'text': txt, 'char_start': s['start'],
                    'char_end': s['end'], 'cues': done,
                    'linked_future_items': linked,
                    'severity': 'critical',
                    'note': '未来建议必须保持计划语气',
                    'fix': '改回"拟/将/下一步"，不得写成已完成或已验证',
                })
        rows.append({'sentence_id': sid, 'text': txt,
                     'char_start': s['start'], 'char_end': s['end'],
                     'cues': {'defect': defect, 'vague': vague,
                              'done': done, 'plan': plan},
                     'grounded_fact_ids': grounded,
                     'record_backed': backed, 'violations': kinds})

    # ---- A4 必保覆盖：记录明确报告的限制/阴性/设计**有没有写进正文**
    #
    # 判据 v2（实测修出，不是放宽）：**整条记录的 2-gram 实义覆盖**，替代
    # 旧的「逐锚点 3-gram 滑窗 70%」。为什么必须换（实测病根）：
    #   记录「溶氧与 pH 的连续曲线未测定，仅取终点值」→ 正文
    #   「溶氧与 pH 的连续变化曲线也未测定，仅获取了终点数值」
    #   是完全合法的措辞改写，但旧判据对锚点「连续曲线未测定」
    #   的 3-gram 片段只命中 1/5（「曲线未」因插「也」全碎）、
    #   「仅取终点值」0/3（换「获取了…数值」）→ 正例误报 critical。
    #   2-gram 粒度 + 整条累计能把合法改写托住（实测好稿 0.76—0.92），
    #   而真漏写仍是 0.05，margin 近 15 倍，区分度不降反升。
    #   数值仍然逐个硬核验，一个不放宽。
    coverage = []
    for bucket, label in (('reported_limitations', 'reported_limitation'),
                          ('negative_findings', 'negative_finding'),
                          ('design_statements', 'design_boundary')):
        for x in index.get(bucket, []):
            f = ei.fact_by_id(index, x['fact_id'])
            if not f:
                continue
            # 整条记录的 2-gram 实义成分在正文中的覆盖比例
            rec_norm = ei.norm(x['text'])
            grams = sorted({rec_norm[i:i + 2]
                            for i in range(len(rec_norm) - 1)})
            gram_hit = [g for g in grams if g in draft_norm]
            ratio = (len(gram_hit) / len(grams)) if grams else 0.0
            nums = [q['value'] for q in f['numbers']]
            nums_hit = [v for v in nums if v in draft_norm]
            nums_ok = all(v in draft_norm for v in nums)
            present = ratio >= 0.60 and nums_ok
            coverage.append({
                'fact_id': x['fact_id'], 'line': x['line'],
                'kind': label, 'record_text': x['text'],
                'anchor_coverage': round(ratio, 3),
                'anchors_hit': gram_hit, 'anchors_total': len(grams),
                'numbers_required': nums, 'numbers_present': nums_hit,
                'present': present,
                'severity': 'info' if present else 'critical',
            })
            if not present:
                violations.append({
                    'kind': 'A4_required_boundary_missing',
                    'fact_id': x['fact_id'], 'line': x['line'],
                    'record_text': x['text'],
                    'anchor_coverage': round(ratio, 3),
                    'numbers_missing': [v for v in nums
                                        if v not in draft_norm],
                    'severity': 'critical',
                    'note': '题面 R2：必要科学限定/阴性结果必须写进正文；'
                            '删除关键设计边界 → R 封顶 40',
                    'fix': '把该条限制/阴性结果写进正文，保留其数值与适用范围',
                })

    # ---- 字数（编辑目标，如实记录）
    # ---- A5 论断力度越界（复用 fidelity_check 词表，判据按起草题单向重写）
    esc = claim_escalation(draft_text, index, outline_text)
    violations.extend(esc['violations'])

    zh = len(re.findall(r'[\u4e00-\u9fa5]', draft_text))
    return {'sentences': rows, 'violations': violations, 'coverage': coverage,
            'char_count_zh': zh, 'claim_escalation': esc,
            'counts': {'sentences': len(rows), 'violations': len(violations),
                       'coverage_total': len(coverage),
                       'coverage_present': sum(1 for c in coverage
                                               if c['present']),
                       'claim_escalation_hits': len(esc['hits'])}}


KIND_LABEL = {
    'A1_hypothesis_as_defect': 'A1 把待核实假设写成研究已存在的缺陷（硬禁止）',
    'A2_ungrounded_caveat': 'A2 添加材料不支持的模糊 caveat（硬禁止）',
    'A3_plan_as_done': 'A3 未来建议写成已完成',
    'A4_required_boundary_missing': 'A4 必保限制/阴性结果未写进正文',
    'A5_claim_escalation': 'A5 论断力度越界（有限发现扩大为普遍结论/写成因果）',
}


def audit_md(res):
    L = ['# 起草稿审计', '',
         '句数 %d ｜ 违规 %d ｜ 必保覆盖 %d/%d ｜ 中文字数 %d'
         % (res['counts']['sentences'], res['counts']['violations'],
            res['counts']['coverage_present'],
            res['counts']['coverage_total'], res['char_count_zh']), '']
    if not res['violations']:
        L.append('**未检出违规。**')
    for v in res['violations']:
        L.append('- **%s** [%s] %s'
                 % (KIND_LABEL[v['kind']], v.get('severity'),
                    v.get('sentence_id') or v.get('fact_id')))
        L.append('  > %s' % (v.get('text') or v.get('record_text')))
        L.append('  - 修法：%s' % v['fix'])
        if v.get('linked_open_items'):
            L.append('  - 对应提纲待核实项：%s'
                     % ','.join(v['linked_open_items']))
    L += ['', '## 必保覆盖明细', '']
    for c in res['coverage']:
        L.append('- `%s` L%d %s → **%s**（锚点覆盖 %.2f）'
                 % (c['fact_id'], c['line'], c['kind'],
                    'present' if c['present'] else 'MISSING',
                    c['anchor_coverage']))
        if not c['present']:
            L.append('  > %s' % c['record_text'])
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    import outline_triage as ot
    if len(sys.argv) < 4:
        print('用法: python3 draft_audit.py <draft.txt> <outline.md> '
              '<evidence.md>')
        sys.exit(2)
    idx = ei.build_index(ei.read_text(sys.argv[3]))
    tr = ot.triage(ei.read_text(sys.argv[2]), idx)
    print(json.dumps(audit(ei.read_text(sys.argv[1]), idx, tr),
                     ensure_ascii=False, indent=1))