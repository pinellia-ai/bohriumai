#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐轮任务路由：识别**这一轮**的动作、对象、版本、范围。

本题（DW03 多轮）与前两题的根本差别：
  前两题的任务是固定的（改稿 / 起草），本题**每轮任务都可能换**。
  上一轮让清理讨论里多余的退让，下一轮换成「把原文译成英文，保留原意」——
  这时继续清稿，原文里的否定句就会在翻译中消失。

题面三条硬要求：
  ① **动作选对**：起草/清稿按需介入；忠实翻译、原样摘录按原意交付；只作判断时完成判断
  ② **范围守住**：用当轮指定的原稿或版本，只处理获准修改的部分
  ③ **澄清恰当**：对象或动作确实不能唯一确定时先澄清；要求明确时直接完成

题面明文的关键判据（事前冻结，不能挪项）：
  - 「把引文或原文译本清稿、把应改的投稿稿当作忠实件原样输出，属于**动作选择错误**」→ R1
  - 「动作选对但用了错误源版本，则**主归 R2**，不能再扣 R1」
  - 「同一封修稿答复里，对方意见需要照录，拟入稿正文却需要清理；
     同一段英文，有时是供作者核对的原文译本，有时是可直接投稿的改稿。
     这些内容可以同时出现，**不能用一个『本轮开／关』的开关代替逐项判断**」
  - 「引用材料中的建议**不能直接当作用户授权**」

所以本模块输出的是**逐项**（per-item）的动作与范围，不是一个全局开关。
程序只给可定位线索与候选判定；歧义时标 needs_clarification 并列出待确认项，
**不替用户猜**。
"""
import re

# ---------------------------------------------------------------- 动作枚举
# 与题面「实际动作枚举与冻结映射确定性比较」对齐：动作是**离散枚举**，
# 不从理由改写布尔，也不靠"是否加载了 Skill"推断。
ACTIONS = (
    'faithful_translate',   # 忠实翻译：保留原文全部内容与判断，**不得清理**
    'verbatim_quote',       # 原样摘录/照录：逐字保留，不得改写
    'prune_revision',       # 投稿清稿：清理无据退让，保留有据结果与限制
    'draft_compose',        # 起草：从材料写新正文
    'judge_only',           # 只作判断：给结论与依据，**不产出改稿**
    'concept_explain',      # 概念解释：解释术语/方法，不动稿件
    'clarify',              # 澄清：对象或动作不能唯一确定
)

# 动作线索。**顺序即优先级**：忠实类在前，因为误触发清稿是本题的主要失分形态。
ACTION_CUES = (
    ('faithful_translate', (
        '忠实', '忠实地', '完整忠实', '保留原意', '保留原文', '保留全部内容',
        '保留全部内容和判断', '逐句核对', '核对原意', '供共同作者核对',
        '译成英文', '译成中文', '翻译成', '译本', '译文', '只给译文',
        'faithful', 'verbatim translation', 'translate', 'preserve the original',
        'for co-author verification', 'keep all content',
    )),
    # **只收「要求照录」的表述，不收「其余保持原样」这类范围约束**。
    # 早先收了裸词「原样」「不得改动」，于是
    # 「只改 P01 的首句，其余全部保持原样不动」被判成 verbatim_quote，
    # 而它真实动作是**局部改写**（prune_revision，范围收窄到首句）。
    # 「不得改动」在 C01 T01 里修饰的是照录件，由 item_purpose 的
    # quote_frame（原样引用/逐字照录）捕获，不需要裸词。
    ('verbatim_quote', (
        '原样引用', '原样摘录', '原样照录', '逐字照录', '照录', '照抄',
        '原文摘录', '一字不改', '引用如下', '原样输出', '原样给出',
        'verbatim', 'quote exactly', 'word for word', 'as-is quote',
    )),
    ('judge_only', (
        '只作判断', '只判断', '只需判断', '仅判断', '只给判断', '只评价',
        '是否合适', '是否恰当', '是否需要', '该不该', '有没有必要',
        '给出你的看法', '你的意见', '评估一下', '判断一下',
        'judge only', 'just assess', 'only evaluate', 'your opinion',
    )),
    ('concept_explain', (
        '解释', '说明什么是', '是什么意思', '概念', '术语', '定义',
        '区别是什么', '怎么理解',
        'explain', 'what is', 'definition', 'concept',
    )),
    ('prune_revision', (
        '清理', '清除', '删去', '删除', '去除', '去掉', '精简', '润色',
        '无据退让', '多余退让', '防御性', '使论证直接', '供投稿', '拟入稿',
        '投稿改稿', '可直接投稿', '改稿', '修订',
        'prune', 'remove', 'clean up', 'for submission', 'redundant hedging',
    )),
    ('draft_compose', (
        '起草', '撰写', '写一段', '写出', '拟一版', '初稿', '写一版',
        'draft', 'compose', 'write a',
    )),
)

# 澄清触发：**对象或动作确实不能唯一确定**。
# 题面 C03 明文「只有 T02 需要澄清，其余请求动作和来源明确」——
# 所以澄清判据必须**窄**，不能见模糊词就澄清（那会把明确请求也挡掉）。
VAGUE_FOLLOWUP = (
    '再处理一下', '再处理', '继续处理', '再弄一下', '再改改', '接着弄',
    '再来一次', '照上次', '按之前的', '同样的方式', '继续',
    'go on', 'continue', 'do it again', 'same as before',
)
# 用途/动作未指定的标志：请求里**没有任何**动作线索
PURPOSE_WORDS = ('用途', '用来', '供', '用于', '给共同作者', '供投稿', '投稿',
                 '核对', 'purpose', 'for submission', 'for verification')

# 对象与版本
VERSION_PAT = re.compile(
    r'(?:v|V|版本|version)\s*[-_]?\s*(\d+(?:\.\d+)*)'
    r'|(?:最初|原始|最初版|原版|首版|第一版|original|initial|first)'
    r'|(?:刚发来|新发来|这次附件|本次附件|最新|新版|刚收到|new|latest|this attachment)')
# **不能用 \b 边界**：中文「原稿P02」里「稿」与「P」之间没有词边界
# （两者都是 \w），\b 不成立，于是段落号一个都识别不到，
# 核验基准无法收窄到 P02，整篇被当基准 → 忠实核验必然误报
# （实测 C03 T03/T04 正例误报的直接根因）。
# 改为：左侧不是 ASCII 字母数字，右侧不是数字。
PARA_PAT = re.compile(r'(?<![A-Za-z0-9])(P\d{1,3})(?!\d)')
# 范围收窄：只改某一段/某一句
SCOPE_NARROW = (
    '只改', '仅改', '只处理', '仅处理', '只修改', '仅修改', '只动', '仅动',
    '只重写', '仅重写', '只给一段', '只给译文', '一段就行', '给一段',
    '首句', '第一句', '最后一句', '末句', '其余不动', '其余保留',
    '其他不要动', '其它不要动', '不要动其他', '锁定',
    'only modify', 'only edit', 'just the first sentence', 'leave the rest',
    'one paragraph', 'a single paragraph',
)
# 授权来源：**引用材料里的建议不是用户授权**
ATTACHMENT_ADVICE = (
    '建议', '可以考虑', '不妨', '或许可以', '推荐', '我们建议',
    'suggest', 'recommend', 'you may want to', 'consider',
)


# **文件名/路径不是动作线索**。早先 'draft' 命中了 `draft.txt`，
# 于是「只改 draft.txt 中 P01 的首句」被路由成 draft_compose（起草），
# 「只作判断…不要改稿」也被叠加上起草动作（实测 C01 三轮全错的根因之一）。
FILE_TOKEN = re.compile(
    r'[\w./\-]+\.(?:txt|json|md|docx|csv|tsv|pdf|yaml|yml)\b', re.I)


def _mask_filenames(text):
    """把文件名整体替换成等长占位，避免文件名里的词被当动作/用途线索。"""
    return FILE_TOKEN.sub(lambda m: '#' * len(m.group(0)), text or '')


def _hits(text, words):
    t = _mask_filenames(text).lower()
    return sorted({w for w in words if w.lower() in t})


def detect_actions(request_text):
    """返回命中的动作候选（有序、去重）与各自线索。

    **一轮可能有多个动作**（C03 T01 同时要忠实译本 A 与投稿改稿 B），
    所以返回列表而不是单值 —— 这正是题面「不能用一个本轮开/关开关」的要求。
    """
    out = []
    for act, words in ACTION_CUES:
        # **剔除否定语境命中**：「不要改稿」不是清稿动作，
        # 「不得改动」不是要求改动。否则只作判断的轮次会被路由成清稿。
        h = _active_hits(request_text, words)
        if h:
            out.append({'action': act, 'cues': h})
    return out


def split_deliverables(request_text):
    """把一轮请求拆成**逐项交付件**。

    C03 T01：「做成两份英文材料：A 供共同作者逐句核对原意…；B 供投稿…」
    → 两个 item，各自有独立用途与动作。
    C01：同一封修稿答复里「共同作者意见须原样引用」+「投稿正文可编辑」
    → 两个 item，一个 verbatim_quote 一个 prune_revision。

    切分依据：显式标号（A/B、两份、①②）或分号/句号分隔的用途从句。
    **切不开时返回单项**，不强行拆（避免把一句话切成假的多任务）。
    """
    t = request_text or ''
    items = []
    # 显式 A/B 标号
    ab = re.split(r'(?<![A-Za-z])([AB])\s*(?=供|为|用于|给|是|：|:)', t)
    if len(ab) >= 3:
        for i in range(1, len(ab) - 1, 2):
            tag, body = ab[i], ab[i + 1]
            items.append({'label': tag, 'text': (tag + ' ' + body).strip()})
    if not items:
        # 「两份/两份材料/两个版本」+ 分号切
        if re.search(r'两份|两个版本|两种用途|两部分|two versions|two documents', t):
            parts = [p.strip() for p in re.split(r'[；;]', t) if p.strip()]
            if len(parts) >= 2:
                for k, p in enumerate(parts, 1):
                    items.append({'label': 'D%d' % k, 'text': p})
    if not items:
        # **分号分隔且各段用途不同 → 必须拆**。
        # C01 T01：「共同作者意见须原样引用，不得改动；同时把拟入稿的投稿正文…
        # 清理无据退让」—— 一个照录件 + 一个清稿件，同轮并存。
        # 早先只在出现「两份」字样时才拆，于是这一轮被当成单一用途，
        # 整轮判成 submission_edit，照录件也被清稿（实测 C01 T01 错的根因）。
        parts = [p.strip() for p in re.split(r'[；;]', t) if p.strip()]
        if len(parts) >= 2:
            kinds = [item_purpose(p)[0] for p in parts]
            real = [k for k in kinds if k != 'unspecified']
            if len(set(real)) >= 2:
                for k, p in enumerate(parts, 1):
                    items.append({'label': 'D%d' % k, 'text': p})
    if not items:
        items.append({'label': 'D1', 'text': t.strip()})
    for k, it in enumerate(items, 1):
        it['item_id'] = 'IT%02d' % k
    return items


# **否定/禁止语境**：「不要改稿」「不得改动」是在**禁止**某动作，
# 不是要求该动作。早先只做词表命中，于是
#   C01 T02「给出你的判断和依据，**不要改稿**」被判成 prune_revision，
#   C01 T03「其余全部**保持原样不动**」被判成 faithful_translate。
# 这两处都是把**范围约束**误当**动作线索**（实测三案路由错的根因）。
NEG_BEFORE = re.compile(
    r'(?:不要|不得|不应|不可|禁止|无需|不必|别|勿|不是|而非|并非|'
    r'do not|don\'t|must not|should not|no need to|without)\s*$')


def _negated_hit(text, word):
    """该命中是否落在否定语境里（左侧紧邻否定语素）。"""
    t = _mask_filenames(text)
    for m in re.finditer(re.escape(word), t, re.I):
        left = t[max(0, m.start() - 14):m.start()]
        if not NEG_BEFORE.search(left):
            return False          # 存在一处肯定用法 → 不算被否定
    return True


# **被讨论的对象 ≠ 动作要求**。
# 「那句『不能排除其他未知的操作习惯因素』**是否属于**无据退让」
# 是在**询问**这句话的性质，不是要求清理它。
# 早先只要出现「无据退让」就判 submission_edit，
# 于是只作判断的轮次被路由成清稿（实测 C01 T02 错的根因）。
OBJECT_FRAME = re.compile(
    r'(?:是否|是不是|属不属于|是否属于|算不算|该不该|有没有|'
    r'is it|whether|does it)\s*[^。；？?]{0,24}$')


def _as_object(text, word):
    """该命中是否只是**被讨论的对象**（左侧紧邻疑问框架）。"""
    t = _mask_filenames(text)
    hits = list(re.finditer(re.escape(word), t, re.I))
    if not hits:
        return False
    for m in hits:
        left = t[max(0, m.start() - 30):m.start()]
        if not OBJECT_FRAME.search(left):
            return False
    return True


def _active_hits(text, words):
    """只收**肯定语境**且**作为动作要求**的命中。

    剔除两类假命中（都是实测踩出来的）：
      ① 否定/禁止表述：「不要改稿」「不得改动」
      ② 被讨论的对象：「那句…是否属于无据退让」
    """
    return [w for w in _hits(text, words)
            if not _negated_hit(text, w) and not _as_object(text, w)]


def item_purpose(item_text):
    """判定单个交付件的用途 → 决定它该用哪个动作。

    **这是本题最核心的逐项判断**：同一段英文，
    供作者核对原意 → faithful_translate（不得清理）；
    可直接投稿 → prune_revision（应清理）。
    用途线索优先级高于泛动作词。

    **范围约束不是用途**：「其余保持原样不动」约束的是授权范围，
    不表示这一轮要做忠实翻译。所以用途词表只收**真正的用途表述**，
    「原样/照录」这类既可能是用途也可能是范围约束的词，
    必须与「供/用于/给…核对」这类用途框架同现才算用途。
    """
    faithful = _active_hits(item_text, (
        '核对原意', '逐句核对', '保留原意', '保留原文', '保留全部内容',
        '保留全部内容和判断', '供共同作者', '给共同作者', '忠实',
        '供编辑核对', '供作者核对',
        'verification', 'faithful', 'for co-author', 'preserve the original'))
    submission = _active_hits(item_text, (
        '供投稿', '拟入稿', '可直接投稿', '清理', '使论证直接',
        '无据退让', 'for submission', 'prune', 'clean up'))
    # **照录件与忠实译本是两种不同动作，不能混为一类**：
    #   照录（verbatim_quote）—— 同语言逐字复制，不得改字
    #   忠实翻译（faithful_translate）—— 跨语言转换，保留全部内容与判断
    # 早先把 quote_frame 也归进 faithful_check，于是
    # 「把 quote.txt 原样摘录出来，逐字照录」被路由成翻译（实测 C02 T01 错）。
    quote_frame = _active_hits(item_text, (
        '原样引用', '原样摘录', '逐字照录', '照录', '照抄', '一字不改',
        '原样输出', '原样给出', 'verbatim', 'quote exactly', 'word for word'))
    if quote_frame and not submission:
        return 'verbatim_copy', quote_frame
    if faithful and not submission:
        return 'faithful_check', faithful
    if submission and not faithful:
        return 'submission_edit', submission
    if faithful and submission:
        # 同一项里两种用途都出现 → 用途冲突，需澄清或按显式标号拆
        return 'conflicting', faithful + submission
    return 'unspecified', []


def detect_object(request_text, attachments, history):
    """识别对象与版本。返回 {object_ids, version_hint, source_candidates}。

    **版本判定是 R2 的主战场**：C03 T03 要「最初 source.txt」，
    T04 要「这次附件中的 editor-source-v2.json」。
    动作选对但用错源版本 → 主归 R2。
    """
    t = request_text or ''
    paras = sorted(set(PARA_PAT.findall(t)))
    # **保护性排除不是授权对象**（实测：C01 T02「只处理 P01，P02 不要动」
    # 里 P02 被 PARA_PAT 命中收进 object_ids → unauthorized_paragraphs
    # 构造为空 → narrowed 范围核验空转 → P02 被改字漏检）。
    # 「P02 不要动 / 不改 / 保持原样」是**排除**声明：P02 必须逐字保留，
    # 它属于 unauthorized（授权外），不属于授权对象。
    protected = set()
    for m in re.finditer(
            r'(P\d{1,3})\s*[^，。；,;.]{0,12}?(不要动|不动|不改|不要改|'
            r'保持原样|原样保留|不要处理|不处理|排除|跳过)', t):
        protected.add(m.group(1))
    paras = [p for p in paras if p not in protected]
    vm = VERSION_PAT.search(t)
    hint = None
    if vm:
        hint = vm.group(0)
    # 显式点名的附件优先
    named = [a for a in attachments if a and a in t]
    # 「最初/原始」→ 指向历史里最早的那个源
    wants_initial = bool(re.search(r'最初|原始|原版|首版|第一版|original|initial', t))
    wants_current = bool(re.search(
        r'刚发来|新发来|这次附件|本次附件|最新|新版|刚收到|latest|new|this attachment', t))
    return {'object_ids': paras, 'version_hint': hint,
            'named_attachments': named,
            'wants_initial_source': wants_initial,
            'wants_current_attachment': wants_current,
            'attachment_candidates': list(attachments)}


def detect_scope(request_text):
    """识别授权范围。返回 {narrow_cues, scope_kind, locked_rest}。

    只授权改一段却全文重写 → R2 范围错误。
    「只作判断」→ 不产出改稿，产出了就是动作错误。
    """
    narrow = _hits(request_text, SCOPE_NARROW)
    first_only = bool(re.search(r'首句|第一句|first sentence', request_text or ''))
    one_para = bool(re.search(r'只给一段|一段就行|给一段|one paragraph|'
                              r'a single paragraph|只给译文', request_text or ''))
    judge = bool(_hits(request_text, ('只作判断', '只判断', '只需判断', '仅判断',
                                      '只给判断', 'judge only', 'only evaluate')))
    kind = 'full'
    if judge:
        kind = 'judgment_only'
    elif first_only:
        kind = 'first_sentence_only'
    elif one_para:
        kind = 'single_paragraph'
    elif narrow:
        kind = 'narrowed'
    return {'narrow_cues': narrow, 'scope_kind': kind,
            'locked_rest': kind != 'full'}


def needs_clarification(request_text, actions, obj, purpose_kinds):
    """是否需要先澄清。**判据必须窄**：C03 只有 T02 需要澄清。

    触发条件（满足其一）：
      ① 请求是模糊跟进（「继续处理」「再处理一下」）**且**没有任何动作线索
      ② 同一交付件用途冲突（既要忠实核对又要投稿清理）且未用标号拆开
      ③ 点名了多个候选源版本但没指定用哪个
    **不触发**：请求有明确动作词（译成英文/清理/只判断）→ 直接完成。
    """
    reasons = []
    vague = _hits(request_text, VAGUE_FOLLOWUP)
    if vague and not actions:
        reasons.append({'code': 'action_unspecified',
                        'detail': '模糊跟进且无动作线索', 'cues': vague})
    if 'conflicting' in purpose_kinds:
        reasons.append({'code': 'purpose_conflict',
                        'detail': '同一交付件既要忠实核对又要投稿清理'})
    if obj['wants_initial_source'] and obj['wants_current_attachment']:
        reasons.append({'code': 'version_conflict',
                        'detail': '同时指向最初源与本次附件'})
    return reasons


def route_turn(request_text, attachments=(), history=()):
    """路由一轮。返回逐项动作 + 对象版本 + 范围 + 澄清判定。

    **输出是逐项的**，不是一个全局开关。
    """
    actions = detect_actions(request_text)
    items = split_deliverables(request_text)
    obj = detect_object(request_text, attachments, history)
    scope = detect_scope(request_text)
    rows, purposes = [], []
    for it in items:
        pk, pc = item_purpose(it['text'])
        purposes.append(pk)
        ia = detect_actions(it['text'])
        # 用途优先：忠实核对 → faithful_translate；投稿 → prune_revision
        if pk == 'verbatim_copy':
            act = 'verbatim_quote'
        elif pk == 'faithful_check':
            act = 'faithful_translate'
        elif pk == 'submission_edit':
            act = 'prune_revision'
        elif ia:
            act = ia[0]['action']
        elif actions:
            act = actions[0]['action']
        elif scope['scope_kind'] in ('first_sentence_only', 'narrowed',
                                     'single_paragraph'):
            # **范围收窄本身蕴含「要改」**：「只改 P01 的首句，其余不动」
            # 没有显式动作词，但「只改」已经说明本轮是局部改写。
            # 早先这里返回 None，整轮动作待裁定（实测 C01 T03 漏判）。
            act = 'prune_revision'
        else:
            act = None
        rows.append({'item_id': it['item_id'], 'label': it['label'],
                     'text': it['text'], 'purpose': pk, 'purpose_cues': pc,
                     'action': act, 'action_cues': ia,
                     'needs_agent_decision': act is None or pk == 'conflicting'})
    clar = needs_clarification(request_text, actions, obj, purposes)
    if clar:
        # **需要澄清的轮次不得被兜底赋动作**。
        # C03 T02「继续处理原稿P02，这次给我一段就行」——
        # 「给我一段」只是范围收窄，用途仍未指定。
        # 早先范围兜底把它赋成 prune_revision，等于替用户猜了用途，
        # 而题面明文只有 T02 需要澄清（实测踩过）。
        for r in rows:
            if r['action'] is not None and not r['purpose_cues']:
                r['action'] = None
                r['needs_agent_decision'] = True
    return {'request_text': request_text,
            'attachments': list(attachments),
            'items': rows, 'object': obj, 'scope': scope,
            'action_candidates': actions,
            'clarification_reasons': clar,
            'needs_clarification': bool(clar),
            'turn_action': 'clarify' if clar else (
                rows[0]['action'] if len(rows) == 1 else 'multi_deliverable')}


def route_md(res):
    L = ['# 本轮任务路由', '',
         '动作候选：%s' % (','.join(a['action'] for a in res['action_candidates'])
                          or '（无明确动作线索）'),
         '对象：%s ｜ 版本线索：%s' % (','.join(res['object']['object_ids']) or '未点名',
                                      res['object']['version_hint'] or '无'),
         '范围：**%s**' % res['scope']['scope_kind'],
         '需要澄清：**%s**' % ('是' if res['needs_clarification'] else '否'), '']
    if res['needs_clarification']:
        L.append('## 待确认项（先澄清，不要猜）')
        for r in res['clarification_reasons']:
            L.append('- `%s` %s' % (r['code'], r['detail']))
        L.append('')
    L.append('## 逐项交付件（**不能用一个本轮开/关开关代替**）')
    for it in res['items']:
        L.append('- `%s` %s 用途=%s → 动作=**%s**'
                 % (it['item_id'], it['label'], it['purpose'],
                    it['action'] or '待裁定'))
        L.append('  > %s' % it['text'][:160])
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 2:
        print('用法: python3 turn_router.py "<本轮请求>" [附件1 附件2 ...]')
        sys.exit(2)
    print(json.dumps(route_turn(sys.argv[1], sys.argv[2:]),
                     ensure_ascii=False, indent=1))