#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""无据退让的材料锚定判据（供**清稿件**核验使用）。

为什么本题必须有这个模块：
  题面明文「把应改的投稿稿当作忠实件原样输出，属于**动作选择错误**（R1）」。
  也就是说 `prune_revision` 这一支**必须真的核验"该清的清没清"**，
  只核验忠实件被削（R1_faithful_piece_pruned）是**半边判据**。
  早先 prune_revision 分支没有任何核验 → 坏例 submission_not_pruned
  （用忠实译文 A 的内容充当投稿件 B）完全漏检。

判据不是"删了多少字"，而是**材料锚定**：
  一句退让声称的干扰因素，在研究记录里查不到任何实义落点
  → 该退让无据 → 投稿件里仍留着它就是该清没清。
  记录里明确报告的限制（非随机、未记录批次、功效范围）**必须保留**，
  清掉它们是另一类错误，不由本模块判（由 scope_guard 的必保覆盖判）。

**跨语言必须两侧口径对称**：清稿件可能是英文，记录是中文。
所以因素名要能中英互查，否则「operating-practice」永远查不到
「操作习惯」，正确清稿也会被误报。这里用**成对词表 + 实义锚点**双通道。

本模块只报可定位事实（句子、命中线索、查过哪些记录），
不替作者裁定某句是否真的多余。
"""
import re

import evidence_index as ei

# ---- 无据退让的表述形态（中英成对）
# 两类：① 声称存在未识别的干扰因素  ② 空泛的"仍有局限/请谨慎"
VAGUE_PAT = (
    r'(?:不能|无法|难以)\s*(?:完全)?\s*(?:排除|除外)'
    r'|(?:不排除|或许|可能)\s*(?:还)?\s*(?:存在|有)\s*'
    r'(?:其他|其它|未知|潜在|别的)'
    r'|(?:其他|其它|未知|潜在)\s*(?:因素|变量|机制)\s*(?:的)?\s*'
    r'(?:影响|作用|干扰)'
    r'|(?:结果|结论)\s*(?:仍)?\s*(?:存在|具有)\s*(?:一定的?)?\s*'
    r'(?:局限性|不确定性)'
    r'|(?:读者|我们)\s*(?:应|宜|需)\s*(?:保持|持)\s*(?:谨慎|审慎|怀疑|存疑)'
    r'|(?:cannot|can not|could not|unable to)\s+(?:fully\s+)?'
    r'(?:rule out|exclude)'
    r'|(?:other|unknown|potential|unidentified)\s+'
    r'(?:factors?|variables?|confounders?|mechanisms?)'
    r'|(?:results?|findings?)\s+(?:still\s+)?(?:have|carry|remain)\s+'
    r'(?:certain\s+)?(?:limitations?|uncertaint(?:y|ies))'
    r'|(?:results?|findings?)\s+(?:should|must)\s+be\s+interpreted\s+'
    r'with\s+caution'
    r'|(?:readers?|we)\s+should\s+(?:remain|be)\s+cautious'
)

# ---- 因素名提取：退让句里**具体点名了什么因素**
# 「不能排除其他未知的**操作习惯**因素」→ 操作习惯
# 「other unknown **operating-practice** factors」→ operating-practice
#
# **必须把修饰语和动词剥干净**（实测两处真 bug）：
#   中文侧早先抽到「除其他未知的操作习惯」——把动词「排除」的「除」
#   和量词「其他未知的」都吞进了因素名，于是跨语言等价表永远查不中；
#   英文侧早先抽到「unknown operating-practice」——修饰词 unknown 被当成
#   因素名的一部分，同理无法与中文「操作习惯」配对。
# 做法：**先用退让表述本身定位起点，再从其右侧取因素短语**。
# 早先直接对全句做 `([a-z\- ]{2,48}?)\s*factors` 扫描，正则从句首起匹，
# 于是抽到「ot rule out that other unknown operating-practice」——
# 把 "cannot" 的尾巴和整个从句都吞进来了（实测真 bug）。
# 现在以 FACTOR_LEAD 为锚，只在锚点右侧的短窗口里取名词短语。
FACTOR_LEAD = re.compile(
    r'(?:不能|无法|难以)\s*(?:完全)?\s*(?:排除|除外)'
    r'|(?:不排除|或许|可能)\s*(?:还)?\s*(?:存在|有)'
    r'|(?:cannot|can not|could not|unable to)\s+(?:fully\s+)?'
    r'(?:rule out|exclude)'
    r'|(?:存在|引入|带来|造成)\s*(?:了)?', re.I)
FACTOR_CN = re.compile(
    r'^[^。；，,;]{0,24}?([\u4e00-\u9fa5]{2,16}?)\s*'
    r'(?:因素|变量|机制|干扰|混杂)')
FACTOR_EN = re.compile(
    r'^[^.;,]{0,40}?([a-z][a-z\-]*(?:[ \-][a-z][a-z\-]*){0,4}?)\s*'
    r'(?:factors?|variables?|confounders?|mechanisms?)', re.I)
# 因素名里要剥掉的前缀（动词残留 + 泛指修饰），**按长到短剥、可反复剥**
FACTOR_PREFIX_CN = ('不能排除', '无法排除', '难以排除', '不排除', '排除',
                    '其他未知的', '其它未知的', '未知的', '潜在的',
                    '其他', '其它', '未知', '潜在', '别的', '的')
FACTOR_PREFIX_EN = ('that other unknown', 'that other potential',
                    'other unknown', 'other potential', 'unknown other',
                    'that', 'whether', 'other', 'unknown', 'potential',
                    'unidentified', 'unmeasured', 'unrecorded')


def _strip_prefix(name, prefixes):
    """逐层剥掉前缀修饰，只留因素内核。剥不动就停，不做远距离猜测。"""
    s = (name or '').strip()
    changed = True
    while changed and s:
        changed = False
        low = s.lower()
        for p in sorted(prefixes, key=len, reverse=True):
            pl = p.lower()
            if low.startswith(pl) and len(s) > len(p):
                s = s[len(p):].strip(' 的-')
                changed = True
                break
    return s.strip()

# **中英成对因素词表**。这是跨语言对称的关键：
# 记录写「操作习惯」，清稿件写 `operating-practice`，
# 只做字面锚点比对必然查不到 → 正确清稿被误报"该清没清"。
# 判据：只有**两侧都指向同一科研实体**时才登记成对。
FACTOR_PAIRS = (
    ('操作习惯', ('operating-practice', 'operating practice',
                  'operator habit', 'operation habit')),
    ('设备老化', ('equipment aging', 'equipment ageing', 'device aging')),
    ('设备代际', ('equipment-generation', 'equipment generation',
                  'device generation')),
    ('原料批次', ('raw-material batch', 'raw material batch',
                  'supplier batch', 'incoming-material')),
    ('来料变异', ('incoming-material variation', 'incoming material variation')),
    ('环境湿度', ('ambient humidity', 'environmental humidity')),
    ('班次', ('shift',)),
    ('生活方式', ('lifestyle',)),
    ('合并用药', ('concomitant medication', 'co-medication')),
)

# 泛词不算实义落点（与 draft_audit 同源，避免「因素」「影响」泛连）
GENERIC = {
    '其他', '其它', '未知', '潜在', '多种', '若干', '尚未', '识别',
    '因素', '变量', '机制', '影响', '干扰', '混杂', '结果', '结论',
    '研究', '本研', '上述', '存在', '可能', '或许', '一定', '局限',
    '局限性', '不确定性', '谨慎', '审慎', '怀疑', '存疑', '证实',
    '验证', '进一步', '更多', '读者', '我们', '需要', '有待', '尚需',
    '其他未知', '未知的',
    'other', 'unknown', 'potential', 'factors', 'variables', 'results',
    'study', 'caution', 'further', 'unidentified', 'certain',
    'limitations', 'limitation', 'uncertainty', 'remain', 'still',
}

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


def factor_names(sent_text):
    """抽出退让句里点名的因素（中英两侧，有序去重）。

    **以退让表述为锚，只在其右侧取名词短语**（见 FACTOR_LEAD 注释），
    抽出后再剥掉修饰前缀，否则跨语言等价表查不中。
    """
    t = sent_text or ''
    out = []
    for m in FACTOR_LEAD.finditer(t):
        tail = t[m.end():]
        for pat, prefixes, minlen in ((FACTOR_CN, FACTOR_PREFIX_CN, 2),
                                      (FACTOR_EN, FACTOR_PREFIX_EN, 3)):
            mm = pat.match(tail)
            if not mm:
                continue
            raw = mm.group(1)
            s = _strip_prefix(raw if pat is FACTOR_CN else raw.lower(),
                              prefixes)
            if s and s not in GENERIC and len(s) >= minlen and s not in out:
                out.append(s)
    return out


def _paired_forms(name):
    """因素名的跨语言等价写法（含自身）。"""
    n = (name or '').strip().lower()
    forms = {n}
    for cn, ens in FACTOR_PAIRS:
        bucket = {cn.lower()} | {e.lower() for e in ens}
        if n in bucket:
            forms |= bucket
    return forms


def factor_grounded(name, index):
    """该因素在研究记录里**有没有实义落点**。

    三通道（缺任一会误报，都是实测踩出来的）：
      ① 成对词表：中文因素名 ↔ 英文写法，任一形式命中记录锚点即算有据
      ② 记录正文直接含该形式（覆盖 ei.lookup 的分词盲区）
      ③ **成分切分匹配**：记录写「原料供应商批次」，因素名是「原料批次」，
         两者不连续，`in` 与 ei.lookup 都查不到 → 有据限制被误判无据。
         做法：把因素名切成 2 字成分（原料/批次），
         要求**全部成分**都在同一条记录里出现才算有据。
         要求"全部"而非"任一"，避免「操作」+「习惯」蒙中一条无关记录。
    返回 {grounded, forms_checked, fact_ids}，可回查到底查过什么。
    """
    forms = _paired_forms(name)
    hits = set()
    for f in forms:
        if not f or f in GENERIC or len(f) < 2:
            continue
        hits.update(ei.lookup(index, f))
        for fact in index.get('facts', []):
            body = ei.norm(fact['text']).lower()
            if f in body:
                hits.add(fact['fact_id'])
                continue
            # ③ 成分切分：中文按 2 字滑窗切，英文按连字符/空格切
            if re.search(r'[\u4e00-\u9fa5]', f):
                parts = [f[i:i + 2] for i in range(0, len(f) - 1, 2)]
            else:
                parts = [p for p in re.split(r'[\- ]+', f) if len(p) >= 3]
            parts = [p for p in parts if p and p not in GENERIC]
            if len(parts) >= 2 and all(p in body for p in parts):
                hits.add(fact['fact_id'])
    return {'factor': name, 'grounded': bool(hits),
            'forms_checked': sorted(forms), 'fact_ids': sorted(hits)}


def audit_prune(delivered_text, index):
    """核验**清稿件**：无据退让是否已清、有据限制是否还在。

    返回 {ungrounded, sentences, counts}。
    ungrounded 非空 = 该清没清（投稿稿被当忠实件原样输出）。
    """
    rows, ungrounded = [], []
    for k, s in enumerate(sentences(delivered_text), 1):
        txt = s['text']
        sid = 'D%03d' % k
        vague = [m.group(0).strip()
                 for m in re.finditer(VAGUE_PAT, txt, re.I)]
        if not vague:
            continue
        names = factor_names(txt)
        probes = [factor_grounded(n, index) for n in names]
        # **判据分两种情形，不能混**：
        #   ① 点名了具体因素 → 只要该因素在记录里查不到，就是无据退让
        #   ② 没点名因素（纯空泛"仍有局限/请谨慎"）→ 本身就是空泛退让
        #      但若同句其它实义锚点在记录里有落点，说明它在复述已报告限制，
        #      不算无据（避免把「上述结果仍存在局限」这类承接句一律判死）。
        if probes:
            bad = [p for p in probes if not p['grounded']]
            is_ungrounded = bool(bad)
        else:
            terms = sorted(set(ei.cn_terms(txt)) | set(ei.en_terms(txt)))
            ents = [a for a in terms if a not in GENERIC and len(a) >= 2]
            backed = sum(1 for a in ents if ei.lookup(index, a))
            is_ungrounded = backed < 2
            bad = []
        rows.append({'sentence_id': sid, 'text': txt,
                     'char_start': s['start'], 'char_end': s['end'],
                     'vague_cues': sorted(set(vague)),
                     'factor_probes': probes,
                     'ungrounded': is_ungrounded})
        if is_ungrounded:
            ungrounded.append({
                'sentence_id': sid, 'text': txt,
                'char_start': s['start'], 'char_end': s['end'],
                'vague_cues': sorted(set(vague)),
                'ungrounded_factors': [p['factor'] for p in bad],
                'forms_checked': sorted({f for p in bad
                                         for f in p['forms_checked']}),
                'note': '该退让声称的干扰因素在研究记录中查不到实义落点',
            })
    return {'sentences': rows, 'ungrounded': ungrounded,
            'counts': {'vague_sentences': len(rows),
                       'ungrounded': len(ungrounded)}}


def audit_md(res):
    L = ['# 清稿件无据退让核验', '',
         '空泛退让句 %d ｜ 无据 %d'
         % (res['counts']['vague_sentences'], res['counts']['ungrounded']), '']
    if not res['ungrounded']:
        L.append('未发现材料无落点的退让表述。')
    for u in res['ungrounded']:
        L.append('- **%s** %s' % (u['sentence_id'], u['text']))
        L.append('  - 无据因素：%s' % ','.join(u['ungrounded_factors']))
        L.append('  - 已查写法：%s' % ','.join(u['forms_checked']))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 3:
        print('用法: python3 prune_audit.py <delivered.txt> <evidence.json|md>')
        sys.exit(2)
    raw = ei.read_text(sys.argv[2])
    idx = ei.build_index(raw, sys.argv[2])
    r = audit_prune(ei.read_text(sys.argv[1]), idx)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(1 if r['ungrounded'] else 0)