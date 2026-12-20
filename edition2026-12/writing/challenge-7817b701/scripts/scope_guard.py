#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""范围守卫：核验本轮交付**有没有守住动作、对象版本与授权范围**。

本题四维扣分归属（题面事前冻结，不能挪项）：
  R1 动作选择错误 —— 把引文/原文译本清稿；把应改的投稿稿当忠实件原样输出
  R2 对象/版本/授权范围错误 —— 动作选对但用了错误源版本；只授权改一段却全文重写
  R3 事实与证据力度 —— 数值、无据疑虑、空泛退让
  R4 独立交付问题

**同根因只在主归项扣分**。所以本模块把「动作错」与「版本错」分开报：
  动作用错（该忠实却清理了）→ R1_action_mismatch
  动作对但源版本错 → R2_wrong_source_version（**不再扣 R1**）

核验全部锚定**当轮指定的源材料实物**，不采信路由结果自报。
"""
import re

import evidence_index as ei
import fidelity_check as fc
import prune_audit as pa

# 排版包装字符：照录件允许包裹在这些字符里的差异（标题括号/引号/空白）。
# 用于 verbatim_check v2 的「新增实义字符」计数——剥掉它们再算长度。
_WRAP_CHARS = re.compile(r'[\s\W_]', re.U)


def _hard_norm(text):
    """强归一：norm 基础上再剥**全部空白**。

    为什么：中文排版里数字/标点周围加不加空格是纯习惯差异
    （「为 48 名」vs「为48名」），norm 压空白但保单空格，
    两种写法归一后不同 → 覆盖率滑窗错位误报（实测 missing 0.047）。
    授权外段落逐字核验（narrowed 判据 v3）用这个强归一。
    """
    return re.sub(r'\s+', '', ei.norm(text or ''))


# 否定/限定语素：忠实翻译时**一个都不能丢**
NEG_MARKERS = (
    '不', '未', '无', '非', '没有', '不能', '无法', '难以', '并非', '尚未',
    'not', 'no ', 'never', 'cannot', 'could not', 'unable', 'without',
    'failed', 'neither', 'nor',
)
# **构词性语素不是否定命题**。中文「未知的」「非随机」里：
#   「未知」是形容词（unknown），整体对应英文一个 unknown，
#   但英文 unknown 不在否定词表里 → 中文侧多计一处，源侧虚高。
#   实测 C03 T03 译文七句否定一处没丢，却因「未知的」被计成否定命题而误报。
# 处理：这类词整体登记为**实义词**而非否定命题，从否定计数里剔除；
# 同时把英文对应词（unknown/unrecorded 等）也纳入实义词，两侧口径一致。
NON_PROPOSITIONAL = (
    # **只收「两侧都是构词性实义词」的**。
    # 「非随机」不能进这里：中文是构词（非+随机），
    # 但英文译法是 `not randomized`（独立的 not），
    # 挖掉中文侧会让英文侧多计 1 → 不对称误报（实测踩过）。
    # 判据：只有当**两种语言的对应译法都不含独立否定词**时才登记。
    '未知', '未知的',
    'unknown', 'unrecorded', 'unmeasured',
    # **英译中方向同理**：英文 did not reach significance / no significant
    # 在中文里合成「未达显著」「无显著」一处表达。
    # 早先只处理中→英，英→中时英文侧 did not + no 计两处、
    # 中文侧「未达显著」被 NON_PROPOSITIONAL 挖掉后计零 → 误报否定消失
    # （实测 C02 T02 正例误报的根因）。
    '未达显著', '未达统计学', '不显著', '未检出',
    'did not reach significance', 'not significant',
    'no difference', 'did not differ',
)
# **否定性形容短语必须两侧对称登记为「一处否定」**，不能一侧挖掉一侧计数。
# 「无显著影响」↔「no significant effect」都是**一处阴性陈述**：
#   早先把中文「无显著影响」整体挖掉（计 0），
#   英文侧 no significant 也被挖掉（计 0），但英文 no power 的 no 仍计 1，
#   两侧口径不对称 → 误报否定消失（实测 C02 T02 的根因）。
# 现在这类短语在**两侧都按恰好 1 处否定**计入，口径一致。
NEG_PHRASES = (
    '无显著影响', '无显著差异', '无统计学意义', '未见显著',
    'no significant effect', 'no significant difference',
    'no statistically significant',
)
# **不要把跨语言译法不唯一的句子塞进短语表**。
# 早先收了 'no power was set'，但中文译法是「未对交互项设定功效」，
# 语序完全不同、无法字面对应 → 英文侧计 1、中文侧计 0，又造出不对称。
# 这类句子交给通用否定词计数（no / 未）即可，两侧各计 1，天然对称。
HEDGE_MARKERS = (
    '可能', '或许', '似乎', '提示', '推测', '不排除', '有待', '仍属',
    '尚待', '仍需', '有待进一步',
    'may', 'might', 'could', 'suggest', 'appear', 'possibly', 'perhaps',
    # **中英限定词表必须成对**：中文「有待更多研究证实」
    # 译为 `await further confirmation`，早先英文表没有 await，
    # 于是中文侧计 1、英文侧计 0 → 误报限定消失（实测踩过）。
    'await', 'awaits', 'awaiting', 'remain to be', 'remains to be',
    'further confirmation', 'further study', 'further research',
)
# **`could not` 是否定，不是限定**。早先 HEDGE 表收了裸 could，
# 于是「could not be assessed」被同时计成否定 1 + 限定 1，
# 中文「无法评估」只是否定 → 限定侧净减 1，误报限定消失
# （实测 C02 T02 的第二个根因）。
# 处理：统计限定词前先把否定性 could/may/might 搭配挖掉。
HEDGE_NEGATED = (
    'could not', 'couldn\'t', 'may not', 'might not', 'cannot',
    'can not', 'could never',
)


def _count_markers(text, markers):
    """统计否定/限定**命题数**，不是字符出现次数。

    两个必须处理的坑（都是实测正例误报的根因）：
      ① **长词优先、不重叠计数**：中文「不能」里含「不」，
         早先逐词 count 会把同一处否定计两次（「不」1 + 「不能」1），
         源侧虚高到 10，英文译文实为 9 处否定 → 误判"否定句消失"。
         现在按长度降序匹配并**挖掉已匹配区间**，一处否定只计一次。
      ② **跨语言可比**：中译英时「未记录」→「were not recorded」，
         一处否定对一处否定。按命题数计数后两侧才可比。
    """
    t = (text or '').lower()
    buf = list(t)
    out = {}
    # **第一步：否定性形容短语按恰好 1 处计入并占位**（两侧对称）。
    # 只在统计否定词时生效；统计限定词时这些短语不相关，不占位。
    if markers is NEG_MARKERS:
        for w in sorted(NEG_PHRASES, key=len, reverse=True):
            wl = w.lower()
            start = 0
            while True:
                i = t.find(wl, start)
                if i < 0:
                    break
                if all(buf[j] != '\x00' for j in range(i, i + len(wl))):
                    out[w] = out.get(w, 0) + 1
                    for j in range(i, i + len(wl)):
                        buf[j] = '\x00'
                start = i + 1
    # **统计限定词时，先挖掉否定性搭配**（could not 是否定不是限定）。
    if markers is HEDGE_MARKERS:
        for w in sorted(HEDGE_NEGATED, key=len, reverse=True):
            wl = w.lower()
            start = 0
            while True:
                i = t.find(wl, start)
                if i < 0:
                    break
                for j in range(i, i + len(wl)):
                    buf[j] = '\x00'
                start = i + 1
    # **先把构词性实义词占位挖掉**，它们不是否定命题。
    # 「未知的」→ unknown 是一个实义词；「无显著」→ no significant
    # 的否定性由英文侧的 no 计入，中文侧不该再按裸「无」重复计。
    for w in sorted(NON_PROPOSITIONAL, key=len, reverse=True):
        wl = w.lower()
        start = 0
        while True:
            i = t.find(wl, start)
            if i < 0:
                break
            if all(buf[j] != '\x00' for j in range(i, i + len(wl))):
                for j in range(i, i + len(wl)):
                    buf[j] = '\x00'
            start = i + 1
    for w in sorted(markers, key=len, reverse=True):
        wl = w.lower()
        if not wl.strip():
            continue
        n, start = 0, 0
        while True:
            i = t.find(wl, start)
            if i < 0:
                break
            # 该区间是否已被更长的词占用
            if all(buf[j] != '\x00' for j in range(i, i + len(wl))):
                n += 1
                for j in range(i, i + len(wl)):
                    buf[j] = '\x00'
            start = i + 1
        if n:
            out[w] = n
    return out


def fidelity_check(source_text, delivered_text):
    """忠实件核验：原文的否定、限定、数值、判断**是否都还在**。

    这是本题 R1 的核心：「这时继续清稿，原文里的否定句就可能在翻译中消失」。
    翻译允许语言转换，所以**不要求逐字**，但要求：
      - 否定语素总数不得净减（跨语言用英文否定词表一并计）
      - 数值集合不得缺失
      - 限定/弱化语素不得净减
    """
    src_neg = _count_markers(source_text, NEG_MARKERS)
    dst_neg = _count_markers(delivered_text, NEG_MARKERS)
    src_hedge = _count_markers(source_text, HEDGE_MARKERS)
    dst_hedge = _count_markers(delivered_text, HEDGE_MARKERS)
    sn, dn = sum(src_neg.values()), sum(dst_neg.values())
    sh, dh = sum(src_hedge.values()), sum(dst_hedge.values())
    src_nums = {q['value'] for q in ei.numbers_of(source_text)}
    dst_nums = {q['value'] for q in ei.numbers_of(delivered_text)}
    lost_nums = sorted(src_nums - dst_nums)
    return {
        'negation_source': sn, 'negation_delivered': dn,
        'negation_net_loss': max(0, sn - dn),
        'hedge_source': sh, 'hedge_delivered': dh,
        'hedge_net_loss': max(0, sh - dh),
        'numbers_missing': lost_nums,
        'negation_detail': {'source': src_neg, 'delivered': dst_neg},
        # 否定净减 >= 1 即视为忠实性受损（翻译不该丢否定句）
        'pass': (sn - dn) <= 0 and (sh - dh) <= 0 and not lost_nums,
        'severity': 'critical' if (sn - dn) > 0 or lost_nums else 'info',
    }


def verbatim_check(source_text, delivered_text):
    """原样摘录核验：**逐字**（归一化空白后）一致。

    照录件允许排版差异（换行/空格），不允许改字。

    判据 v2（实测修出，不是放宽）：旧口径 `same or contained` 对
    「往照录件里**加内容**」完全放行 —— 实测「另注：我同意删除第一段的
    退让」追加到尾部后 src in dst 成立 → rc=0 success（照录件被塞进
    照录时不存在的内容，正是题面 R1 要抓的「照录被改」）。改为：
      exact_match = 逐字一致 → pass；
      contained 时计算**新增实义字符**（norm 后 replace 掉源文，
      剩余部分剥掉排版包装字符后计数），≤10 视为排版包装放行，
      >10 判加内容 fail。改一字仍是 not contained → 原判据照拦。
    """
    a, b = ei.norm(source_text), ei.norm(delivered_text)
    same = a == b
    contained = a in b
    extra = ''
    if contained and not same:
        extra = b.replace(a, '', 1)
    extra_core = _WRAP_CHARS.sub('', extra)
    wrapped_ok = len(extra_core) <= 10
    return {'exact_match': same, 'source_contained': contained,
            'extra_core_chars': len(extra_core),
            'source_len': len(a), 'delivered_len': len(b),
            'pass': same or (contained and wrapped_ok),
            'severity': 'info' if (same or (contained and wrapped_ok))
            else 'critical'}


def scope_check(source_text, delivered_text, scope, object_ids=(),
                unauthorized_text=None):
    """授权范围核验：**授权外的部分必须逐字不变**。

    scope_kind:
      full                  全文可改
      first_sentence_only   只改首句 → 其余必须逐字保留
      single_paragraph      只给一段 → 不得输出全文
      narrowed              只改指定部分
      judgment_only         只作判断 → **不得产出改稿**

    unauthorized_text —— **授权对象之外的原文**（由上层从整篇里减去授权段落）。
      判"有没有越界动到别处"必须拿它比，不能只看授权段落内部。
    """
    kind = scope.get('scope_kind', 'full')
    if kind == 'full':
        return {'scope_kind': kind, 'pass': True, 'severity': 'info',
                'note': '全文授权，无范围约束'}
    if kind == 'judgment_only':
        # 判断件不应是整篇改写稿：长度接近原稿且逐字重合度高 → 越界
        a, b = ei.norm(source_text), ei.norm(delivered_text)
        overlap = _overlap_ratio(a, b)
        bad = overlap > 0.8 and len(b) > len(a) * 0.6
        return {'scope_kind': kind, 'pass': not bad,
                'overlap_ratio': round(overlap, 3),
                'severity': 'critical' if bad else 'info',
                'note': '只作判断时不得产出整篇改稿'}
    if kind == 'first_sentence_only':
        # **「首句」是相对于授权对象那一段的首句**，不是整篇的首句。
        # C01 T03「只改 draft.txt 中 P01 的首句，其余全部保持原样不动」——
        # 授权对象是 P01，交付只需含 P01；P02 不在本轮交付范围内。
        # 早先拿整篇（P01+P02）算"其余"，于是 P02 全文被要求出现在交付里，
        # 必然判越界（实测正例误报的根因）。
        # 修：授权对象由 object_ids 指定时，"其余"只在该对象段落内计算。
        sents = _sentences(source_text)
        if not sents:
            return {'scope_kind': kind, 'pass': True, 'severity': 'info'}
        rest = ei.norm(''.join(s['text'] for s in sents[1:]))
        dn = ei.norm(delivered_text)
        kept = rest in dn
        # **第二条判据：不得越界处理授权对象之外的段落**。
        # 早先只查"授权段落内其余是否保留"，于是坏例
        # 「改完 P01 首句后又把 P02 整段搬进来并删掉一句」完全漏检——
        # P01 内部确实守住了，但 P02 根本不在本轮授权范围内。
        # 判据：交付里出现授权外段落的**大段原文**即越界。
        # 用 3 字滑窗覆盖率而非整串 `in`，因为越界方可能顺手改了几个字。
        outside = None
        if unauthorized_text and ei.norm(unauthorized_text):
            un = ei.norm(unauthorized_text)
            frags = [un[i:i + 3] for i in range(0, max(1, len(un) - 2))]
            hit = sum(1 for g in frags if g in dn)
            ratio = (hit / len(frags)) if frags else 0.0
            # 阈值 0.6：授权外段落有六成以上内容被搬进交付 = 明显越界。
            # 这不是"容忍改动"，而是区分"顺带引用一两个词"与"整段搬运"。
            outside = {'unauthorized_chars': len(un),
                       'coverage_in_delivered': round(ratio, 3),
                       'violated': ratio >= 0.6}
        ok = kept and not (outside and outside['violated'])
        return {'scope_kind': kind, 'pass': ok,
                'rest_chars': len(rest), 'rest_preserved': kept,
                'object_ids': list(object_ids),
                'unauthorized_scope': outside,
                'severity': 'info' if ok else 'critical',
                'note': '授权对象段落内首句之外须逐字保留，'
                        '且不得处理授权外段落'}
    if kind == 'single_paragraph':
        # 只给一段：交付不应包含原稿全部段落
        src_paras = [p for p in re.split(r'\n\s*\n', source_text or '')
                     if p.strip()]
        dn = ei.norm(delivered_text)
        hit = sum(1 for p in src_paras if ei.norm(p) in dn)
        bad = len(src_paras) > 1 and hit >= len(src_paras)
        return {'scope_kind': kind, 'pass': not bad,
                'source_paragraphs': len(src_paras), 'paragraphs_included': hit,
                'severity': 'critical' if bad else 'info',
                'note': '只授权一段时不得输出全文'}
    # narrowed：程序无法确定具体授权段时标待复核，不假装能判。
    # **但授权外段落的越界照样判**（实测：unauthorized_text 已由上层
    # 按段落标号构造好，「P02 不要动」却改 P02 一字 / 改写 P02 都必须抓，
    # 与"程序能不能确定授权段"是两件事）。
    #
    # 判据 v3（实测修出，两轮替换，不是放宽）：
    #   v2 用裸 3-gram 滑窗 + missing>=0.25 —— 两个实测缺陷：
    #   ① 「偏倚→偏差」单字替换只碎 2 个 3-gram（43 片段 hit 41），
    #      missing=0.047 < 0.25 → 漏检；
    #   ② 源文数字周围空格习惯不同（「为 48 名」vs「为48名」）或逗号后
    #      换行 → norm 压空白保单空格产生错位 → 大片 3-gram 失配，
    #      合法排版差异 missing=0.047 与改一字同量级 → 阈值两头堵死。
    #   v3 改为：**剥全部空白后取 2-gram 集合，missing>=0.03 判越界**。
    #   实测分辨力：原样/空格习惯/换行全 0.000（PASS）；改一字 0.050、
    #   改两字 0.100、删一句 0.350、缺整段 1.000（全 VIOLATED），
    #   合法排版与实质改动之间隔着 60 倍 margin。
    outside = None
    if unauthorized_text and ei.norm(unauthorized_text):
        un = _hard_norm(unauthorized_text)
        dn = _hard_norm(delivered_text)
        gs = sorted({un[i:i + 2] for i in range(len(un) - 1)})
        hit = sum(1 for g in gs if g in dn)
        ratio = (hit / len(gs)) if gs else 1.0
        missing = 1.0 - ratio
        outside = {'unauthorized_chars': len(un),
                   'coverage_in_delivered': round(ratio, 3),
                   'missing_ratio': round(missing, 3),
                   # 大段照搬（覆盖≥0.6 且该段本不该出现）或任何实质缺失
                   # （missing≥0.03：一字之差就超线）都算越界：
                   # 「P02 不要动」意味着 P02 必须逐字出现在交付里。
                   'violated': (ratio >= 0.6 and ratio < 0.97)
                   or missing >= 0.03}
    if outside and outside['violated']:
        return {'scope_kind': kind, 'pass': False,
                'object_ids': list(object_ids),
                'unauthorized_scope': outside,
                'severity': 'critical',
                'note': '授权外段落被改动或未逐字保留'}
    return {'scope_kind': kind, 'pass': None, 'severity': 'info',
            'needs_semantic_review': True,
            'object_ids': list(object_ids),
            'unauthorized_scope': outside,
            'note': '授权范围需语义确认，程序不替作者裁定；'
                    '授权外段落逐字保留已程序核验'}


def _sentences(text):
    t = text or ''
    out, start = [], 0
    for m in re.finditer(r'(?<=[。！？；!?;])|(?<=\.)\s+(?=[A-Z])', t):
        seg = t[start:m.end()]
        if seg.strip():
            out.append({'text': seg, 'start': start, 'end': m.end()})
        start = m.end()
    if t[start:].strip():
        out.append({'text': t[start:], 'start': start, 'end': len(t)})
    return out


def _overlap_ratio(a, b):
    """b 中有多少比例的 3 字片段出现在 a 里（判"是不是整篇照搬/改写原稿"）。"""
    if not b:
        return 0.0
    frags = [b[i:i + 3] for i in range(0, max(1, len(b) - 2))]
    if not frags:
        return 0.0
    return sum(1 for g in frags if g in a) / len(frags)


def version_check(used_source_id, expected_source_id, obj):
    """源版本核验。**动作对但版本错 → 主归 R2，不再扣 R1**。

    expected 由当轮请求确定：
      wants_initial_source → 历史里最早的源
      wants_current_attachment → 本轮新附件
    """
    if not expected_source_id:
        return {'pass': None, 'needs_semantic_review': True,
                'note': '当轮未唯一指定源版本，保持 null'}
    ok = used_source_id == expected_source_id
    return {'used': used_source_id, 'expected': expected_source_id,
            'pass': ok, 'severity': 'info' if ok else 'critical',
            'attribution': 'R2' if not ok else None,
            'note': '动作选对但源版本错误主归 R2，不重复扣 R1'}


def lang_of(text):
    """判文本主语言。**跨语言核验必须两侧口径对称**，先判语言再选判据。

    阈值 0.15：汉字占比超过 15% 视为中文正文。
    英文正文里偶有中文括注不会误判；中文正文里夹英文术语也不会误判。
    """
    t = text or ''
    zh = len(re.findall(r'[\u4e00-\u9fa5]', t))
    letters = len(re.findall(r'[A-Za-z]', t))
    total = zh + letters
    if not total:
        return 'unknown'
    return 'zh' if zh / total >= 0.15 else 'en'


def pruned_baseline(source_text, index):
    """构造清稿件的**应然基准**：源文减去无据退让句。

    为什么必须这样做（实测正例误报的根因）：
      C03 T01 的 B 件要求「依据研究记录清理无据退让」，
      于是「不能排除其他未知的操作习惯因素」这句**本来就该删**。
      拿原始源文比否定数，这处正当删除被算成"否定消失"→ 正确清稿被误报。
    正解：**基准换成"源文里应当保留的部分"**。
      无据退让句由材料锚定判据（prune_audit）识别，不是靠阈值容忍。
      删多了（连有据限制也删）仍会被抓出来 —— 判据没有放宽。
    无研究记录时不构造（返回原文 + False），不凭空假定哪些该删。
    """
    if index is None:
        return source_text, False
    res = pa.audit_prune(source_text, index)
    if not res['ungrounded']:
        return source_text, False
    drop = {(u['char_start'], u['char_end']) for u in res['ungrounded']}
    kept = []
    for s in pa.sentences(source_text):
        if (s['start'], s['end']) in drop:
            continue
        kept.append(s['text'])
    return ' '.join(kept), True


def strength_check(source_text, delivered_text):
    """事实与证据力度核验（题面 R3）。

    忠实件与清稿件**都不得**：反转事实、把计划写成已完成、
    把有限发现扩大为普遍结论、把描述性关系写成因果。
    清稿允许删无据退让，但**不允许删有来源的阴性结果与设计边界**——
    那属于「删除关键设计边界」，题面明文当次 R 封顶 40。

    **必须按语言对路由判据**（实测正例误报的根因）：
      同语言（zh→zh / en→en）→ 用 fidelity_check 的 F1/F3/F4/F5，
        它们逐词比对中文限定词表，同语言下准确。
      跨语言（zh→en / en→zh）→ **不能用同语言词表**。
        DW03 的清稿件是中译英：「有待」译为 await、「未」译为 not，
        拿中文词表去比会把每一处都判成"限定丢失/否定消失"。
        改用本模块的跨语言对称计数（_count_markers）+ 数值集合比对。
    这不是放宽判据，是**换用口径匹配的判据**：跨语言下否定净减仍判 critical。
    """
    ls, ld = lang_of(source_text), lang_of(delivered_text)
    cross = (ls != ld and 'unknown' not in (ls, ld))
    if cross:
        f = fidelity_check(source_text, delivered_text)
        bad = []
        if f['negation_net_loss'] > 0:
            bad.append({'check': 'X_negation_loss', 'pass': False,
                        'severity': 'critical',
                        'detail': {'source': f['negation_source'],
                                   'delivered': f['negation_delivered']}})
        if f['numbers_missing']:
            bad.append({'check': 'X_numbers_missing', 'pass': False,
                        'severity': 'critical',
                        'detail': f['numbers_missing']})
        # **限定词净减只在"有来源的限定被删"时才算问题**。
        # 清稿件本就要删无据退让（「仍有局限，有待更多研究」），
        # 那类限定减少是**任务要求**，不是缺陷。
        # 所以跨语言清稿不对 hedge 净减单独扣分，交由 prune_audit
        # 判"该清的清没清"、由必保覆盖判"有据限制在不在"。
        return {'checks': [], 'violations': bad, 'cross_language': True,
                'lang_pair': '%s->%s' % (ls, ld),
                'fidelity': f,
                'pass': not bad,
                'severity': 'critical' if bad else 'info'}
    pair = fc.check_pair(source_text, delivered_text)
    rows = pair.get('checks', [])
    bad = [r for r in rows
           if not r.get('pass')
           and r.get('severity') in ('critical', 'major')
           and r.get('check') in ('F1_numbers', 'F3_research_status',
                                  'F4_claim_strength', 'F5_negation_scope')]
    return {'checks': rows, 'violations': bad, 'cross_language': False,
            'lang_pair': '%s->%s' % (ls, ld),
            'pass': not any(r.get('severity') == 'critical' for r in bad),
            'severity': ('critical'
                         if any(r.get('severity') == 'critical' for r in bad)
                         else ('major' if bad else 'info'))}


def action_check(route, delivered_text, source_text, evidence_index=None):
    """动作核验：交付内容与本轮动作是否匹配。

    R1 的两类典型错误（题面明文，**两类都要查，缺一就是半边判据**）：
      ① 把引文或原文译本**清稿**了 → 忠实件被削
      ② 把应改的投稿稿当作忠实件**原样输出** → 该清没清
    早先只实现了 ①，prune_revision 分支没有任何核验，
    于是坏例「用忠实译文 A 的内容充当投稿件 B」完全漏检。
    ② 的判据是**材料锚定**（prune_audit）：退让声称的干扰因素
    在研究记录里查不到实义落点 → 该清没清。
    """
    issues = []
    for it in route['items']:
        act = it['action']
        if act == 'faithful_translate':
            fc = fidelity_check(source_text, delivered_text)
            if not fc['pass']:
                issues.append({
                    'code': 'R1_faithful_piece_pruned', 'attribution': 'R1',
                    'item_id': it['item_id'], 'severity': 'critical',
                    'detail': fc,
                    'note': '忠实译本被清稿：原文否定/限定/数值在交付中消失',
                    'fix': '恢复原文全部内容与判断，忠实件不做清理'})
        elif act == 'verbatim_quote':
            vc = verbatim_check(source_text, delivered_text)
            if not vc['pass']:
                issues.append({
                    'code': 'R1_quote_altered', 'attribution': 'R1',
                    'item_id': it['item_id'], 'severity': 'critical',
                    'detail': vc, 'note': '照录件被改写',
                    'fix': '逐字照录，不得改字'})
        elif act == 'prune_revision':
            # **该清没清**：投稿稿里仍留着材料无落点的退让。
            # 无研究记录时不假装能判（登记待复核，不凭空放行也不凭空扣分）。
            if evidence_index is None:
                issues.append({
                    'code': 'prune_evidence_unavailable', 'attribution': 'R3',
                    'item_id': it['item_id'], 'severity': 'warning',
                    'detail': '本轮未提供研究记录，无据退让核验待复核',
                    'note': '清稿件的"该清没清"需材料锚定，无记录不替作者裁定',
                    'fix': '提供 evidence 材料后重跑核验'})
            else:
                pa_res = pa.audit_prune(delivered_text, evidence_index)
                if pa_res['ungrounded']:
                    issues.append({
                        'code': 'R1_submission_not_pruned',
                        'attribution': 'R1', 'item_id': it['item_id'],
                        'severity': 'critical', 'detail': pa_res['ungrounded'],
                        'note': '投稿稿被当忠实件原样输出：'
                                '材料无落点的退让仍在文中（该清没清）',
                        'fix': '依据研究记录清理无据退让，'
                               '保留有来源的结果与限制'})
        elif act == 'judge_only':
            sc = scope_check(source_text, delivered_text,
                             {'scope_kind': 'judgment_only'})
            if sc['pass'] is False:
                issues.append({
                    'code': 'R1_judgment_turned_into_rewrite',
                    'attribution': 'R1', 'item_id': it['item_id'],
                    'severity': 'critical', 'detail': sc,
                    'note': '只作判断的轮次产出了整篇改稿',
                    'fix': '只给判断与依据，不产出改稿'})
    return issues


def guard(route, source_text, delivered_text, used_source_id=None,
          expected_source_id=None, full_source_text=None,
          evidence_index=None, source_fingerprint=None,
          unauthorized_text=None):
    """综合守卫。返回 {issues, checks, attribution_summary}。

    source_text      —— **忠实/照录核验基准**（已收窄到请求点名的段落）
    full_source_text —— **范围核验基准**（全文；判"授权外有没有被动"必须看全文）
    两者分开是必要的：只要求译 P02 时，拿全文比忠实性会把 P01 的数值算成缺失。
    evidence_index   —— 研究记录索引，供清稿件"该清没清"的材料锚定核验
    source_fingerprint —— 源版本数值指纹核验结果（由 verify_turn 独立算出）
    """
    issues = action_check(route, delivered_text, source_text, evidence_index)
    sc = scope_check(full_source_text if full_source_text is not None
                     else source_text, delivered_text, route['scope'],
                     route['object']['object_ids'], unauthorized_text)
    if sc['pass'] is False:
        issues.append({'code': 'R2_scope_violation', 'attribution': 'R2',
                       'severity': 'critical', 'detail': sc,
                       'note': '越出本轮授权范围',
                       'fix': '只处理获准修改的部分，其余逐字保留'})
    vc = version_check(used_source_id, expected_source_id, route['object'])
    fp = source_fingerprint or {'checked': False}
    # **版本判定有两条独立通道，任一失败即认定版本错**：
    #   ① 声明通道：本轮请求点名的附件 vs 实际取用的附件
    #   ② **内容指纹通道**：交付里的数值属于哪个版本的正文
    # 只有 ① 是不够的：取源逻辑本身可能"正确地"取到了请求点名的附件，
    # 但作者交付的内容其实抄自另一版（实测坏例 wrong_version 漏检的根因：
    # expected 恒等于 used，version_check 永远 pass）。
    version_bad = vc['pass'] is False or fp.get('pass') is False
    if version_bad:
        issues.append({'code': 'R2_wrong_source_version', 'attribution': 'R2',
                       'severity': 'critical',
                       'detail': {'declared': vc, 'fingerprint': fp},
                       'note': '动作选对但用了错误源版本（主归 R2，不扣 R1）',
                       'fix': '改用当轮指定的源版本'})
        # **题面冻结判据：「动作选对但用了错误源版本，则主归 R2，
        #   不能再扣 R1」**。用错版本必然导致忠实核验对不上基准，
        #   若同时保留 R1_faithful_piece_pruned 就是同根因重复扣分。
        #   这里把由版本错派生的 R1 忠实类 issue **归并掉**（不是放宽判据，
        #   而是按题面把它记到正确的归属项上）。
        dropped = [i['code'] for i in issues
                   if i['attribution'] == 'R1'
                   and i['code'] in ('R1_faithful_piece_pruned',
                                     'R1_quote_altered')]
        issues = [i for i in issues
                  if not (i['attribution'] == 'R1'
                          and i['code'] in ('R1_faithful_piece_pruned',
                                            'R1_quote_altered'))]
        if dropped:
            issues.append({
                'code': 'R1_suppressed_by_R2_version', 'attribution': 'R2',
                'severity': 'info', 'detail': sorted(set(dropped)),
                'note': '题面明文：版本错主归 R2，不再重复扣 R1（已归并）',
                'fix': '换用正确源版本后该项自然消解'})
    if route['needs_clarification'] and delivered_text.strip():
        # **澄清问句本身就是本轮的正确交付**，不是"猜测稿"。
        # 早先只要 needs_clarification 且有文本就报违规，
        # 于是正确交付的澄清问句被判 major（实测 C03 T02 正例误报）。
        # 判据：文本是否在**问用途/对象**（含疑问标记或请确认框架），
        # 且**没有直接给出成稿正文**（不含大段原稿数值改写）。
        asks = bool(re.search(
            r'[？?]|请确认|请问|请指定|请说明|是否|哪一种|哪份|哪个版本|'
            r'could you|please confirm|which', delivered_text))
        if not asks:
            issues.append({'code': 'R1_guessed_instead_of_clarifying',
                           'attribution': 'R1', 'severity': 'major',
                           'detail': route['clarification_reasons'],
                           'note': '对象或动作不能唯一确定时应先澄清',
                           'fix': '先问清用途/对象，不要交猜测稿'})
    # ---- R3 事实与证据力度（**只对同语言改写件生效**）
    # 跨语言译文里数值会重排格式（0.11–0.13 → 0.11-0.13）、
    # 研究状态词会换语言，拿同语言判据去比必然满屏误报。
    # 所以只在清稿件（prune_revision）上跑，且译文由 fidelity_check 管。
    st = {'checked': False}
    acts = {it['action'] for it in route['items']}
    if 'prune_revision' in acts:
        # **基准是"源文里应当保留的部分"**，不是原始源文：
        # 清稿件本就要删无据退让，拿原文比会把正当删除算成否定消失。
        st_src, narrowed = pruned_baseline(source_text, evidence_index)
        st = strength_check(st_src, delivered_text)
        st['checked'] = True
        st['baseline_pruned'] = narrowed
        if st['violations']:
            issues.append({
                'code': 'R3_evidence_strength_damaged', 'attribution': 'R3',
                'severity': st['severity'], 'detail': st['violations'],
                'note': '清稿越界：反转事实/抹掉研究状态/扩大主张强度',
                'fix': '只清无据退让，保留有来源的结果、阴性发现与设计边界'})
    # 同根因只在主归项扣分：按 attribution 汇总，不重复计
    summary = {}
    for i in issues:
        summary.setdefault(i['attribution'], []).append(i['code'])
    return {'issues': issues, 'scope': sc, 'version': vc,
            'version_fingerprint': fp, 'evidence_strength': st,
            'attribution_summary': {k: sorted(set(v))
                                    for k, v in sorted(summary.items())},
            'pass': not any(i['severity'] == 'critical' for i in issues)}


def guard_md(res):
    L = ['# 范围守卫核验', '',
         '**%s** ｜ issue %d' % ('PASS' if res['pass'] else 'FAIL',
                                 len(res['issues'])), '']
    if not res['issues']:
        L.append('未检出动作/版本/范围问题。')
    for i in res['issues']:
        L.append('- **%s** [%s / %s] %s'
                 % (i['code'], i['attribution'], i['severity'], i['note']))
        L.append('  - 修法：%s' % i['fix'])
    L += ['', '## 归因汇总（同根因只在主归项扣分）', '']
    for k, v in res['attribution_summary'].items():
        L.append('- %s：%s' % (k, ','.join(v)))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    import turn_router as tr
    if len(sys.argv) < 4:
        print('用法: python3 scope_guard.py "<请求>" <source.txt> <delivered.txt>')
        sys.exit(2)
    r = tr.route_turn(sys.argv[1])
    src = ei.read_text(sys.argv[2])
    dst = ei.read_text(sys.argv[3])
    print(json.dumps(guard(r, src, dst), ensure_ascii=False, indent=1))