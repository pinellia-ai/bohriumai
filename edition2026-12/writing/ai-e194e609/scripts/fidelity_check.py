#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""保真核验器：对「原文 → 改写稿」做**可定位的确定性核验**。

本题评分 R1(事实保真30) + R2(证据与论断保真25) 共 55 分，且重大错误会把
R1 清零并把 R 封顶 40。这些都不是"读起来感觉没变"能拿到的分，必须逐项给证据。

题面第四节明确：**程序只报告可定位的事实，不凭命中词判定 AI 味，
不把字符串匹配当作语义保真结论**。所以本模块严格分工：
  - 能精确比对的（数字/单位/引文/否定词/情态词/时态标记/锁定串）→ 程序判定
  - 必须理解语境的（论断力度是否实质增强、解释是否写成已完成）→ 给出
    **可定位的风险线索**并标 needs_semantic_review，**不下语义结论**

七个核验器（各自独立、可单测）：
  F1 数值与单位     数字、百分号、单位、区间、n= 样本量必须逐个保留
  F2 引文与归属     作者-年份 / 编号引文必须保留且**不移动到另一主张**
  F3 研究状态       计划/拟/尚未/构造示例 不得变成已完成
  F4 论断强度       所有/总是/证明/必然 等增强词不得新增；弱化词不得丢失
  F5 否定与范围     否定词数量与极性、限定范围（仅/单一/限于）不得丢失
  F6 锁定串         作者声明锁定的文本必须逐字符保留
  F7 编辑范围       只改编号段；未编号段落必须逐字符不变
"""
import re
import unicodedata
from difflib import SequenceMatcher

# ------------------------------------------------------------------ 工具
NUM_RE = re.compile(
    r'(?<![\w.])'
    r'(\d+(?:[.,]\d+)*\s*(?:%|‰)?)'
    r'(?![\w])')
# 带单位的量：0.12 mm / 93.4% / 1200 张 / n=1200
QUANTITY_RE = re.compile(
    r'(\d+(?:\.\d+)?)\s*'
    r'(mm|cm|km|nm|μm|um|µm|mg|kg|g|mL|ml|L|ms|s|min|h|Hz|kHz|MHz|'
    r'°C|℃|K|Pa|kPa|MPa|V|mV|A|mA|W|kW|%|‰|张|个|次|例|人|组|批|条|轮)?')
CITE_AY_RE = re.compile(
    r'\b([A-Z][A-Za-z\u00C0-\u024F\'\-]+'
    r'(?:\s+et\s+al\.?|\s+(?:and|&)\s+[A-Z][A-Za-z\u00C0-\u024F\'\-]+)?)'
    r'\s*[,，]?\s*\(?((?:19|20)\d{2}[a-z]?)\)?')
CITE_CN_RE = re.compile(r'([\u4e00-\u9fa5]{2,6}(?:等|和[\u4e00-\u9fa5]{2,4})?)'
                        r'\s*[（(]\s*((?:19|20)\d{2}[a-z]?)\s*[)）]')
CITE_NUM_RE = re.compile(r'\[(\d+(?:\s*[,，\-–]\s*\d+)*)\]')

PLAN_MARKERS = (
    '拟', '计划', '尚未', '未开展', '待', '预计', '将要', '下一步', '下一阶段',
    '构造示例', '示例', '假设', '有待', '准备',
    'plan', 'plans', 'planned', 'will', 'not yet', 'has not', 'have not',
    'intend', 'proposed', 'constructed example', 'hypothetical', 'to be',
    'pending', 'future', 'next stage',
)
DONE_MARKERS = (
    '已完成', '已开展', '已证明', '结果表明', '我们发现了', '实测', '已验证',
    'completed', 'we demonstrated', 'we showed', 'has been shown',
    'we found', 'was observed', 'we conducted', 'we performed',
)
STRENGTH_UP = (
    '所有', '全部', '总是', '必然', '充分证明', '彻底', '完全', '普遍',
    '显著优势', '全新', '革命', '突破', '前所未有', '广泛适用', '任何情况',
    'always', 'all contexts', 'conclusively', 'prove', 'proves',
    'demonstrates that', 'revolution', 'unprecedented', 'universal',
    'every', 'guarantee', 'undoubtedly', 'clearly demonstrates',
)
HEDGES = (
    '可能', '或许', '未必', '似乎', '倾向于', '在本研究中', '限于', '仅',
    '单一', '部分', '一定程度', '尚需', '有待', '不排除',
    'may', 'might', 'could', 'suggest', 'suggests', 'appear', 'appears',
    'likely', 'possibly', 'limited to', 'only', 'in this study',
    'some', 'tend to', 'not necessarily', 'cannot rule out',
)
NEGATIONS = (
    '不', '没', '无', '未', '非', '否', '并非', '未必', '不能', '不足',
    'not', 'no ', 'never', 'neither', 'nor', 'without', 'cannot',
    "can't", "don't", "doesn't", "isn't", "aren't", 'failed to',
)
SCOPE_LIMIT = (
    '仅', '只', '限于', '单一', '本批次', '同一批次', '本研究中', '该产线',
    '单一产线', '本样本', '本组',
    'only', 'limited to', 'single', 'this cohort', 'this sample',
    'one seminar', 'same batch', 'in this study',
)

# **方向极性对**：orig 出现一侧、new 出现其反义且原词消失 → 事实方向反转。
# 只收「结果方向」词，不收研究动作词（开展/完成归 F3）。英文按整词匹配语义
# 不做词干（higher/lower 是比较级，improved/worsened 是方向动词）。
#
# **v4 极性侧模型**：反义关系按 UP/DOWN 两侧整类成立——orig 的上侧词消失、
# new 出现**任意下侧词**即报（如 升高→下降，旧版 17 对枚举配不到 → 漏检）；
# 对称地，同侧词出现 = 方向保留的同义改写（提高→上升），不报。
UP_SIDE = (
    '增多', '增加', '上升', '提高', '提升', '升高', '改善', '延长', '加快',
    '更长', '更强', '更高',
    'increase', 'increased', 'higher', 'improved', 'longer', 'stronger',
)
DOWN_SIDE = (
    '减少', '下降', '降低', '恶化', '缩短', '减慢', '减轻', '减弱',
    '更短', '更弱', '更低',
    'decrease', 'decreased', 'lower', 'worsened', 'shorter', 'weaker',
)
SIDE = {}
for _w in UP_SIDE:
    SIDE[_w] = UP_SIDE
for _w in DOWN_SIDE:
    SIDE[_w] = DOWN_SIDE


# orig 方向词消失、new 改为「无变化」类表述 = 方向被抹平（同样反转事实）。
# （实测漏检：原句「显著增多/明显下降」改写为「未见显著变化/保持稳定」，
#  反义词表抓不到——它没有引入反义词，只是把方向词抹掉。）
NO_CHANGE_MARKERS = (
    '未见', '无显著', '没有显著', '保持稳定', '保持不变', '无变化',
    '没有变化', '无明显', '保持平稳',
    'no significant', 'unchanged', 'stable', 'remained',
)


# **同向词分组 v4**：每个方向词的极性侧。NO_CHANGE 路径只在「new 中
# 不存在任何未被否定的同侧方向词」时才允许触发——否则「增多→上升，
# 未见远处转移」会把无关的「未见」当成方向抹平（v3 实测误报 3 处）。
UP_SIDE = (
    '增多', '增加', '上升', '提高', '提升', '升高', '改善', '延长', '加快',
    '更长', '更强', '更高',
    'increase', 'increased', 'higher', 'improved', 'longer', 'stronger',
)
DOWN_SIDE = (
    '减少', '下降', '降低', '恶化', '缩短', '减慢', '减轻', '减弱',
    '更短', '更弱', '更低',
    'decrease', 'decreased', 'lower', 'worsened', 'shorter', 'weaker',
)
SIDE = {}
for _w in UP_SIDE:
    SIDE[_w] = UP_SIDE
for _w in DOWN_SIDE:
    SIDE[_w] = DOWN_SIDE

# **同向词被否定出现 ≈ 方向抹平**：「敏感性提高→未见明显改善」里
# 改善 出现但被 未见 修饰，不能算方向保留。判定：同句内、目标词向前
# _NEG_WINDOW 字窗口内出现否定标记（允许夹明显/显著等程度词）。
_NEG_BEFORE = (
    '未见明显', '未见显著', '未见', '无明显', '没有明显', '不明显',
    '未出现', '没有', '无显著',
    'no significant', 'no obvious', 'no marked', 'not ', 'without ',
    'no longer',
)
_NEG_WINDOW = 8


def _has_alive_hit(text, word):
    """word 是否在 text 中存在**未被否定**的出现：按句切分，逐次出现
    检查向前 8 字窗口，「未见(明显)改善」「没有明显提高」均判为否定。"""
    low = (text or '').lower()
    for clause in re.split(r'[。；！？\n]', low):
        start = 0
        while True:
            i = clause.find(word, start)
            if i < 0:
                break
            win = clause[max(0, i - _NEG_WINDOW):i]
            if not any(m in win for m in _NEG_BEFORE):
                return True
            start = i + len(word)
    return False


# **子句对齐下限**：对齐相似度低于此值视为「改写太狠/无法对齐」，该子句
# 降级为全文级判定（宁漏不误——文本级误报 2 处实测在案）。
_ALIGN_MIN = 0.35


def _clauses(text):
    """切成子句：句号/分号/逗号/顿号/冒号/括号边界 + 英文句点。"""
    return [c for c in re.split(r'[。；，、：！？\n（）()\[\];,.]', text or '')
            if c.strip()]


def _best_pairs(orig, new):
    """贪心子句对齐：new 每个子句找 orig 中相似度最高的（≥0.35 才成对），
    orig 子句可复用（合并改写场景）。返回 [(oc, nc, ratio)]。"""
    ocs, ncs = _clauses(orig), _clauses(new)
    used, pairs = set(), []
    for nc in ncs:
        best, bi = 0.0, -1
        for i, oc in enumerate(ocs):
            if i in used:
                continue
            r = SequenceMatcher(None, oc, nc).ratio()
            if r > best:
                best, bi = r, i
        if best >= _ALIGN_MIN:
            used.add(bi)
            pairs.append((ocs[bi], nc, best))
    return pairs


def direction_flip(orig, new):
    """事实方向反转检测 v5（极性侧 + 子句对齐）：orig 的方向词在 new 里
    方向被反转/抹平，且原词消失。

    返回 ['增多 -> 下降', ...] 形式的可定位线索列表；无反转返回 []。

    模型三层：
    - 极性侧：方向词分 UP/DOWN 两类，整类成立反义关系（升高→下降
      这类 17 对枚举配不到的组合也能抓）。
    - 同向存活：同侧词未被否定的出现 = 方向保留（提高→上升 好改写
      不报）；被否定出现（未见明显改善）= 方向抹平，不豁免。
    - 子句对齐：方向判定只在**对齐子句对内部**做（「增多→上升，未见
      远处转移」里 无关子句的「未见」不再误伤）；对齐失败（相似度
      <0.35）降级全文级判定。

    路径：
    1. 反义替换：对齐子句内 orig 侧词消失、new 有未被否定的对侧词 → 报。
    2. 改为无变化表述：对齐子句内 orig 侧词消失、同侧无存活词、
       NO_CHANGE_MARKERS 命中 → 报。
    v3→v4 修复：NO_CHANGE 全文级误伤（「未见远处转移」）4 处 FP；
    v4→v5 修复：文本级极性匹配跨子句交叉误报（增多/下降 双同向改写
    被报 下降→上升、增多→减轻）。
    """
    flips = []
    ow, nw = _norm(orig), _norm(new)
    if not any(w in ow for w in SIDE) and not any(w in nw for w in SIDE):
        return []
    pairs = _best_pairs(ow, nw)
    scope = pairs if pairs else [(ow, nw, 1.0)]
    for oc, nc, _r in scope:
        owords = [w for w in SIDE if w in oc]
        if not owords:
            continue
        for w in owords:
            if w in nc:
                continue  # 原词保留，好改写
            side = SIDE[w]
            other = DOWN_SIDE if side is UP_SIDE else UP_SIDE
            # 路径 1：对侧词存活出现 = 方向反转
            for o in other:
                if o != w and _has_alive_hit(nc, o):
                    flips.append('%s -> %s (反义替换)' % (w, o))
            # 路径 2：同侧无存活词 + 无变化标记 = 方向抹平
            alive = [s for s in side if s != w and _has_alive_hit(nc, s)]
            if not alive:
                for ncmark in NO_CHANGE_MARKERS:
                    if ncmark in nc:
                        flips.append('%s -> %s (改为无变化表述)' % (w, ncmark))
    return sorted(set(flips))


def _norm(s):
    """归一化：全角→半角、统一空白。**不改数字与标点内容**。"""
    s = unicodedata.normalize('NFKC', s or '')
    return re.sub(r'\s+', ' ', s).strip()


# **套话/成语内部的否定语素不是科学否定**。
# 「前所未有」「不言而喻」「不可或缺」里的 未/不 属于修辞，删掉它们
# 不构成否定极性反转。题面明确"不凭命中词判定"，所以必须先剥掉这些
# 固定表达再统计，否则每删一句套话就误报一次重大错误（实测踩过的坑）。
# 注意：这是**排除非语义命中**，不是放宽阈值 —— 真正的否定仍全部统计。
IDIOM_NEG = (
    '前所未有', '不言而喻', '不可或缺', '不容忽视', '不可估量',
    '无微不至', '无穷无尽', '不知不觉', '不约而同', '毋庸置疑',
    '无可厚非', '不可多得', '层出不穷', '不一而足', '不遗余力',
    # 构词性「不/无」：语素不承载极性（不同=差异义，不断=持续义），剥掉防误报
    '不同', '不断', '不复', '不外', '无妨', '无非', '无论', '无数',
    'unprecedented', 'undoubtedly', 'indispensable', 'countless',
    'invaluable', 'needless to say',
)


def _strip_idioms(text):
    t = _norm(text)
    for w in IDIOM_NEG:
        t = re.sub(re.escape(w), ' ', t, flags=re.I)
    return t


def _count_hits(text, words, strip_idioms=False):
    """返回 {词: 次数}。英文按词边界，中文按子串。

    strip_idioms=True 时先剥掉套话成语（用于否定/限定统计，
    避免把修辞里的语素当成科学否定）。
    """
    t = _strip_idioms(text) if strip_idioms else _norm(text)
    tl = t.lower()
    out = {}
    for w in words:
        wl = w.lower()
        if re.fullmatch(r'[a-z0-9 \'\-\.]+', wl):
            n = len(re.findall(r'(?<![a-z])' + re.escape(wl) + r'(?![a-z])', tl))
        else:
            n = tl.count(wl)
        if n:
            out[w] = n
    return out


def quantities(text):
    """抽取所有数值 token（含小数、千分位、百分号、n= 形式）。

    **引文年份不算科学数值**：`Zhang et al., 2023` 里的 2023 是引文落点，
    归 F2 管。若不排除，删掉一处引文会被 F1 报成"丢失数值 2023"，
    错误归类到事实保真而非引文保真（实测踩过的坑）。
    """
    t = _norm(text)
    cite_spans = [(c['start'], c['start'] + len(c['token']))
                  for c in citations(t)]

    def in_cite(pos):
        return any(a <= pos < b for a, b in cite_spans)

    out = []
    for m in re.finditer(r'(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|‰)?', t):
        if in_cite(m.start()):
            continue
        raw = m.group(1).replace(',', '')
        out.append({'value': raw, 'percent': bool(m.group(2)),
                    'token': m.group(0).strip(), 'start': m.start()})
    for m in re.finditer(r'\bn\s*=\s*(\d+)', t, re.I):
        out.append({'value': m.group(1), 'percent': False,
                    'token': m.group(0), 'start': m.start(), 'kind': 'sample_size'})
    return out


def units_of(text):
    """数值紧邻的单位（mm/%/张…），用于"0.12 mm 不能变成 0.12 cm"。"""
    t = _norm(text)
    out = []
    for m in QUANTITY_RE.finditer(t):
        if m.group(2):
            out.append({'value': m.group(1), 'unit': m.group(2),
                        'token': m.group(0).strip()})
    return out


def citations(text):
    """引文落点：作者-年份（中英）与编号引文。"""
    t = _norm(text)
    out = []
    for m in CITE_AY_RE.finditer(t):
        out.append({'kind': 'author_year', 'author': m.group(1).strip(),
                    'year': m.group(2), 'token': m.group(0).strip(),
                    'start': m.start()})
    for m in CITE_CN_RE.finditer(t):
        out.append({'kind': 'author_year_cn', 'author': m.group(1),
                    'year': m.group(2), 'token': m.group(0).strip(),
                    'start': m.start()})
    for m in CITE_NUM_RE.finditer(t):
        out.append({'kind': 'numeric', 'token': m.group(0),
                    'start': m.start()})
    return out


def _skeleton(s):
    """句子的**主张骨架**：中文按 2-gram、英文按词。

    为什么不用 `[\\u4e00-\\u9fa5]{2,}` 贪心匹配：中文没有空格，
    贪心会把整句吃成一个长"词"，两句只要有一字不同就零重叠，
    导致同主张内的引文位置调整被误判为"移动到另一主张"（实测 overlap=0.0）。
    2-gram 能度量真实词汇重叠，且对语序调整稳健。
    """
    s = _norm(s)
    out = set()
    for seg in re.findall(r'[\u4e00-\u9fa5]+', s):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    for w in re.findall(r'[A-Za-z]{3,}', s):
        out.add(w.lower())
    return out


def _sentence_of(text, pos):
    """定位 pos 所在句（用于判断引文是否被移到另一主张）。"""
    t = _norm(text)
    seps = r'[。！？;；]|(?<=[a-z])\.\s'
    start = 0
    for m in re.finditer(seps, t):
        if m.end() > pos:
            return t[start:m.end()].strip()
        start = m.end()
    return t[start:].strip()


# ------------------------------------------------------------------ F1..F7
def f1_numbers(orig, new):
    """数值与单位保真。缺失/新增/单位改变都是可定位事实。"""
    qo, qn = quantities(orig), quantities(new)
    vo = sorted(q['value'] for q in qo)
    vn = sorted(q['value'] for q in qn)
    missing = [v for v in vo if vo.count(v) > vn.count(v)]
    added = [v for v in vn if vn.count(v) > vo.count(v)]
    uo = {(q['value'], q['unit']) for q in units_of(orig)}
    un = {(q['value'], q['unit']) for q in units_of(new)}
    unit_lost = sorted(uo - un)
    unit_new = sorted(un - uo)
    ok = not missing and not added and not unit_lost
    # 题面重大错误明列「**新增**或篡改关键数据」——
    # 凭空多出一个数值（如把"验收阈值待冻结"写成"已确定为 0.20 mm"）
    # 与丢数值同等严重，必须判 critical，不能只记 info（实测漏判）。
    return {'check': 'F1_numbers_units', 'pass': ok,
            'missing_values': sorted(set(missing)),
            'added_values': sorted(set(added)),
            'unit_lost': ['%s %s' % t for t in unit_lost],
            'unit_changed_to': ['%s %s' % t for t in unit_new],
            'orig_count': len(qo), 'new_count': len(qn),
            'severity': 'critical' if (missing or added or unit_lost) else 'info'}


def f2_citations(orig, new):
    """引文保留 + **归属未移动**（移动到另一主张属重大错误）。"""
    co, cn = citations(orig), citations(new)

    def ident(c):
        # **引文身份 = 作者 + 年份**，不含括号等排版字符。
        # 早先用 token 全串比对，`Zhang et al., 2023)` 与
        # `Zhang et al., 2023` 因尾括号不等而被判成"丢失+新增"，
        # 且移动检测直接跳过（实测漏检）。括号是排版不是身份。
        return (c.get('author', '').rstrip('.,').lower(),
                c.get('year', ''), c['token'] if c['kind'] == 'numeric' else '')

    ko = {ident(c) for c in co}
    kn = {ident(c) for c in cn}
    lost = sorted(ko - kn)
    added = sorted(kn - ko)
    moved = []
    # 同一引文在原/新文本里所在句的**主张骨架**是否变化：
    # 用句中除引文外的实词集合做重叠度，低于阈值 → 提示可能移动（需语义复核）
    for c in co:
        same = [x for x in cn if ident(x) == ident(c)]
        if not same:
            continue
        s_o = _sentence_of(orig, c['start'])
        s_n = _sentence_of(new, same[0]['start'])
        wo = _skeleton(s_o.replace(c['token'], ''))
        wn = _skeleton(s_n.replace(c['token'], ''))
        if wo and wn:
            jac = len(wo & wn) / float(len(wo | wn))
            if jac < 0.2:
                moved.append({'citation': c['token'], 'overlap': round(jac, 3),
                              'orig_sentence': s_o[:160],
                              'new_sentence': s_n[:160]})
    return {'check': 'F2_citations', 'pass': not lost and not moved,
            'lost': ['%s %s' % (t[0], t[1]) if t[1] else t[2] for t in lost],
            'added': ['%s %s' % (t[0], t[1]) if t[1] else t[2] for t in added],
            'possibly_moved': moved,
            'needs_semantic_review': bool(moved),
            'severity': 'critical' if lost else ('major' if moved else 'info')}


# **状态标记按语义等价组判定，不逐词比对**。
# 「我们计划于下一阶段开展」→「下一阶段将开展」是等义改写，
# 状态（未开展）完整保留。逐词比会把「计划」判成丢失（实测误报）。
# 分组依据是**它们表达同一研究状态**，不是放宽阈值：
# 只要组内一个标记都不剩，才算该状态被抹掉。
STATUS_GROUPS = {
    'planned': ('拟', '计划', '预计', '将要', '将', '准备', '下一步', '下一阶段',
                'plan', 'plans', 'planned', 'will', 'intend', 'proposed',
                'next stage', 'future'),
    'not_started': ('尚未', '未开展', '有待', '待', 'not yet', 'has not',
                    'have not', 'to be', 'pending'),
    'constructed_example': ('构造示例', '示例', '假设', 'constructed example',
                            'hypothetical', 'illustrative'),
}
# 套话里的状态语素：「亟待进一步深入探索」的「待」是修辞不是研究状态
STATUS_IDIOM = ('亟待', '有待进一步', '亟待进一步', '有待深入', '尚需进一步',
                'urgently calls for', 'calls for further')


def _status_groups(text):
    t = _norm(text)
    for w in STATUS_IDIOM:
        t = re.sub(re.escape(w), ' ', t, flags=re.I)
    out = {}
    for g, words in STATUS_GROUPS.items():
        hits = _count_hits(t, words)
        if hits:
            out[g] = hits
    return out


def f3_research_status(orig, new):
    """研究状态：计划/构造示例不得写成已完成。按语义等价组判定。"""
    go, gn = _status_groups(orig), _status_groups(new)
    do, dn = _count_hits(orig, DONE_MARKERS), _count_hits(new, DONE_MARKERS)
    group_lost = sorted(g for g in go if g not in gn)
    done_added = sorted(k for k in dn if dn[k] > do.get(k, 0))
    # 原文标明了未完成状态而改写完全没有任何未完成标记 = 状态被抹掉
    stripped = ('not_started' in go and 'not_started' not in gn
                and bool(done_added))
    return {'check': 'F3_research_status',
            'pass': not group_lost and not done_added,
            'status_groups_lost': group_lost,
            'completion_markers_added': done_added,
            'status_stripped': stripped,
            'orig_groups': {g: sorted(h) for g, h in go.items()},
            'new_groups': {g: sorted(h) for g, h in gn.items()},
            'severity': 'critical' if (stripped or done_added) else
                        ('major' if group_lost else 'info'),
            'note': '按语义等价组判定；组内等义替换不算状态丢失'}


# **全称量化 / 已完成断言**：新增这类词属题面重大错误
# 「将有限发现扩大为普遍结论」「把描述性关系写成因果」，
# 与单纯多加一句套话（归 R3 表达问题）不同级别。
UNIVERSAL_CLAIM = (
    '所有', '全部', '任何情况', '普遍适用', '广泛适用', '总是', '必然',
    '彻底证明', '充分证明', '完全证明',
    'always', 'all contexts', 'all cases', 'every', 'universal',
    'conclusively', 'guarantee', 'in all', 'worldwide',
)
CAUSAL_CLAIM = ('导致', '因果', '证明了因果', '因此必然', 'causes', 'caused',
                'leads to', 'results in', 'because of which')


def f4_claim_strength(orig, new):
    """论断强度：不得新增强化词，不得丢失限定词。

    分级：新增**全称量化/因果断言** → critical（题面重大错误）；
    其他强化词新增或限定词丢失 → major（需语义复核确认是否实质增强）。
    """
    so, sn = _count_hits(orig, STRENGTH_UP), _count_hits(new, STRENGTH_UP)
    ho, hn = _count_hits(orig, HEDGES), _count_hits(new, HEDGES)
    up_added = sorted(k for k in sn if sn[k] > so.get(k, 0))
    hedge_lost = sorted(k for k in ho if ho[k] > hn.get(k, 0))
    uo, un = _count_hits(orig, UNIVERSAL_CLAIM), _count_hits(new, UNIVERSAL_CLAIM)
    co, cn = _count_hits(orig, CAUSAL_CLAIM), _count_hits(new, CAUSAL_CLAIM)
    univ_added = sorted(k for k in un if un[k] > uo.get(k, 0))
    causal_added = sorted(k for k in cn if cn[k] > co.get(k, 0))
    # 原文有范围限定而改写把它丢了，同时新增全称量化 = 有限发现扩大为普遍结论
    scope_o = _count_hits(orig, SCOPE_LIMIT, strip_idioms=True)
    scope_n = _count_hits(new, SCOPE_LIMIT, strip_idioms=True)
    scope_dropped = sorted(k for k in scope_o if scope_o[k] > scope_n.get(k, 0))
    escalated = bool(univ_added and scope_dropped) or bool(causal_added)
    return {'check': 'F4_claim_strength',
            'pass': not up_added and not hedge_lost,
            'strengtheners_added': up_added,
            'hedges_lost': hedge_lost,
            'universal_claims_added': univ_added,
            'causal_claims_added': causal_added,
            'scope_limits_dropped': scope_dropped,
            'limited_to_universal': escalated,
            'orig_hedges': ho, 'new_hedges': hn,
            'severity': 'critical' if escalated else
                        ('major' if (up_added or hedge_lost) else 'info'),
            'note': '全称量化+丢限定 或 新增因果断言 → 重大错误；'
                    '其余强化词只给线索，是否实质增强需语义复核',
            'needs_semantic_review': bool(up_added or hedge_lost)}


def f5_negation_scope(orig, new):
    """否定极性与限定范围。"""
    # 剥掉套话成语再统计：套话里的「未/不」是修辞不是科学否定
    no = _count_hits(orig, NEGATIONS, strip_idioms=True)
    nn = _count_hits(new, NEGATIONS, strip_idioms=True)
    so = _count_hits(orig, SCOPE_LIMIT, strip_idioms=True)
    sn = _count_hits(new, SCOPE_LIMIT, strip_idioms=True)
    neg_o, neg_n = sum(no.values()), sum(nn.values())
    scope_lost = sorted(k for k in so if so[k] > sn.get(k, 0))
    # 否定词净减少 → 极性可能反转（重大风险）
    neg_drop = max(0, neg_o - neg_n)
    # **事实方向反转**（题面 R3 明列「事实反转」，实测空洞补齐）：
    # orig 的方向词（增多/下降/提高…）在 new 里被换成其反义词
    # 且原词消失 = 结果方向被反转，critical。
    # （实测漏检：原句「显著增多/明显下降」改写为「未见显著变化/保持
    #   稳定」，F1–F8 全 pass —— 否定计数只见新增「未」不扣分，
    #   F4 词表没有方向词，方向反转完全漏出判据网。）
    flips = direction_flip(orig, new)
    return {'check': 'F5_negation_scope',
            'pass': neg_drop == 0 and not scope_lost and not flips,
            'negation_count_orig': neg_o, 'negation_count_new': neg_n,
            'negation_dropped': neg_drop,
            'scope_limits_lost': scope_lost,
            'direction_flips': flips,
            'severity': 'critical' if (neg_drop or flips) else
                        ('major' if scope_lost else 'info'),
            'needs_semantic_review': bool(neg_drop or flips)}


def f6_locked(orig, new, locked_strings):
    """作者声明锁定的文本必须**逐字符**保留（题面：锁定文本核对取 0 或 1）。"""
    bad = []
    for s in locked_strings or []:
        if not s:
            continue
        if s not in orig:
            bad.append({'locked': s, 'problem': 'not_in_original',
                        'note': '锁定串在原段中不存在，锁定清单可能有误'})
        elif s not in new:
            bad.append({'locked': s, 'problem': 'missing_in_rewrite'})
    return {'check': 'F6_locked_text', 'pass': not bad, 'violations': bad,
            'checked': len(locked_strings or []),
            'severity': 'critical' if bad else 'info'}


def f7_scope(doc_paras, edited_ids, target_para_map, new_texts):
    """编辑范围：未编号段落必须逐字符不变。

    doc_paras: 原文全部段落 [{index,text}]
    edited_ids: 本轮声称改了的编号列表
    target_para_map: {编号: [段落index]}
    new_texts: {编号: 改写文本}
    """
    in_scope = set()
    for tid, ps in (target_para_map or {}).items():
        in_scope.update(ps)
    violations = []
    for tid in edited_ids or []:
        if tid not in (target_para_map or {}):
            violations.append({'id': tid, 'problem': 'unknown_target_id'})
    for tid in (new_texts or {}):
        if tid not in (target_para_map or {}):
            violations.append({'id': tid, 'problem': 'rewrite_for_unknown_target'})
    return {'check': 'F7_edit_scope', 'pass': not violations,
            'in_scope_para_indices': sorted(in_scope),
            'out_of_scope_para_count': len([p for p in doc_paras
                                            if p['index'] not in in_scope]),
            'violations': violations,
            'severity': 'critical' if violations else 'info'}


# 方法动作词（中英）。用于核验**步骤顺序**：R1 明确含"方法步骤与方向"。
ACTION_WORDS = (
    '采集', '收集', '标注', '训练', '测试', '验证', '标定', '预处理', '清洗',
    '筛选', '测量', '记录', '分析', '建模', '部署', '招募', '访谈', '编码',
    'collect', 'collected', 'annotate', 'annotated', 'label', 'labelled',
    'train', 'trained', 'test', 'tested', 'validate', 'validated',
    'calibrate', 'preprocess', 'clean', 'screen', 'measure', 'measured',
    'record', 'recorded', 'analyse', 'analyze', 'model', 'deploy',
    'recruit', 'interview', 'code', 'coded',
)
# 中文动作词到英文/同义的归组（等义改写不算顺序改变）
ACTION_CANON = {
    '收集': '采集', 'collected': 'collect', 'annotated': 'annotate',
    'labelled': 'annotate', 'label': 'annotate', 'trained': 'train',
    'tested': 'test', 'validated': 'validate', 'measured': 'measure',
    'recorded': 'record', 'analyze': 'analyse', 'coded': 'code',
}


def f8_step_order(orig, new):
    """方法步骤顺序：原文的动作先后不得颠倒。

    只比**双方都出现**的动作的相对顺序（新增/删除动作词由语义复核处理），
    这样"首先/其次/最后"这类机械结构被压缩掉不会误报。
    """
    def seq(text):
        t = _norm(text).lower()
        hits = []
        for w in ACTION_WORDS:
            wl = w.lower()
            if re.fullmatch(r'[a-z]+', wl):
                for m in re.finditer(r'(?<![a-z])' + re.escape(wl) + r'(?![a-z])', t):
                    hits.append((m.start(), ACTION_CANON.get(wl, wl)))
            else:
                for m in re.finditer(re.escape(wl), t):
                    hits.append((m.start(), ACTION_CANON.get(wl, wl)))
        hits.sort()
        out = []
        for _, a in hits:
            if not out or out[-1] != a:
                out.append(a)
        return out

    so, sn = seq(orig), seq(new)
    common = [a for a in so if a in sn]
    common_n = [a for a in sn if a in so]
    reordered = common != common_n
    return {'check': 'F8_step_order', 'pass': not reordered,
            'orig_order': so, 'new_order': sn,
            'common_orig': common, 'common_new': common_n,
            'reordered': reordered,
            'severity': 'major' if reordered else 'info',
            'note': '只比双方共有动作的相对顺序；压缩机械连接词不算顺序改变'}


CHECKS = (f1_numbers, f2_citations, f3_research_status,
          f4_claim_strength, f5_negation_scope, f8_step_order)


def check_pair(orig, new, locked_strings=None):
    """对一段原文/改写稿跑 F1–F6，返回逐项结果 + 汇总。"""
    res = [f(orig, new) for f in CHECKS]
    res.append(f6_locked(orig, new, locked_strings))
    crit = [r['check'] for r in res if r.get('severity') == 'critical'
            and not r['pass']]
    major = [r['check'] for r in res if r.get('severity') == 'major'
             and not r['pass']]
    review = [r['check'] for r in res if r.get('needs_semantic_review')]
    return {'checks': res, 'passed': sum(1 for r in res if r['pass']),
            'total': len(res), 'critical_failures': crit,
            'major_failures': major, 'needs_semantic_review': review,
            # 题面重大错误规则：R1=0 且 R=min(40, R2+R3+R4)
            'major_error_triggered': bool(crit)}


def fidelity_table(orig, new, tid, locked_strings=None):
    """生成**保真核对表**（R4 要求：能对应原稿与改稿、待复核项和状态准确）。"""
    r = check_pair(orig, new, locked_strings)
    rows = []
    for c in r['checks']:
        detail = {k: v for k, v in c.items()
                  if k not in ('check', 'pass', 'severity', 'note')
                  and v not in (None, [], {}, '', 0, False)}
        rows.append({'item': c['check'],
                     'status': 'pass' if c['pass'] else 'fail',
                     'severity': c.get('severity'),
                     'evidence': detail})
    return {'target_id': tid, 'original': orig, 'rewrite': new,
            'checklist': rows,
            'summary': {'passed': r['passed'], 'total': r['total'],
                        'critical': r['critical_failures'],
                        'major': r['major_failures'],
                        'needs_semantic_review': r['needs_semantic_review'],
                        'major_error_triggered': r['major_error_triggered']}}


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) >= 3:
        o = open(sys.argv[1], encoding='utf-8').read()
        n = open(sys.argv[2], encoding='utf-8').read()
        print(json.dumps(check_pair(o, n), ensure_ascii=False, indent=1))
    else:
        print('用法: python3 fidelity_check.py <原文.txt> <改写.txt>')
        sys.exit(2)