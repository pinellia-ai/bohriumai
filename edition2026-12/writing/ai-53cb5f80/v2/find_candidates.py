#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第一步：从 Word + input.json 定位**候选清单**，产出判别包与语境卷宗。

本题与"保真改写"的根本差别：**只判不改**。
  - 输出是逐候选的**二元判断**（应修改 / 应保留），不是改写稿。
  - **不得扩大候选范围**：候选之外的全文评语不计分，
    把未命中的句子列为处理对象按越界扣分。
  - 形式命中 ≠ 应修改（题面反复强调三次）。

本题独有的输入语义（来自官方 common/task-instruction.txt 原文）：
  「序数候选按 input.json 的 candidate_groups 和 Word 说明读取；
    **同组多个高亮仅对应一个候选编号**，结合各项内容输出一次判断。」
  → C01-8 是「其一，其二，其三，其四，其五」五个高亮**合成一个候选**；
    C03-12 是「第一…第六」六个高亮合成一个候选。
  若按高亮逐个编号，会多出 4~5 个不存在的候选 ID，
  评审「ID 不符、重复或缺项时标记评审失败」→ 直接失分。

产出：
  candidates.json  —— 结构化候选清单（含分组、锚点、上下文、作者要求）
  dossier.md       —— **语境卷宗**：每个候选的所在句 + 前后句 + 段功能线索
                      Agent 读这一个文件就能判断，不必解压 docx（省预算）
  result.json      —— 阶段结果（外层五字段齐全）

退出码：0 正常 / 1 有 issue（产物齐全）/ 2 blocked
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import docx_read as D          # noqa: E402

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')
INPUT_ROOTS = ('/input', '/app/input', '/app', '.')
SKIP_DIRS = ('__pycache__', '.git', 'node_modules', 'selftest',
             '_seed1', '_seed999', 'output')
# 候选编号形如 C01-1 / P01-12（题面：公开案例 P01- 开头，固定案例 C01—C03）
CID_RE = re.compile(r'\b([CP]\d{2})-(\d{1,2})\b')


def jdump(p, obj):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write('\n')


def sha256(p):
    try:
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(65536), b''):
                h.update(b)
        return h.hexdigest()
    except OSError:
        return None


def discover_out_dir():
    e = os.environ.get('OUTPUT_DIR')
    if e:
        return os.path.abspath(e)
    for d in DEFAULT_OUT_DIRS:
        par = os.path.dirname(os.path.abspath(d))
        if os.path.isdir(par) and os.access(par, os.W_OK):
            return os.path.abspath(d)
    return os.path.abspath('./output')


def walk_inputs(roots=None):
    seen = set()
    for root in (roots or INPUT_ROOTS):
        if not os.path.isdir(root) or os.path.abspath(root) in seen:
            continue
        seen.add(os.path.abspath(root))
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(x for x in dn if x not in SKIP_DIRS)
            if dp.count(os.sep) - root.count(os.sep) > 5:
                dn[:] = []
                continue
            for f in sorted(fn):
                yield os.path.abspath(os.path.join(dp, f))


def load_cases(explicit=None):
    """发现**全部**案例。官方布局是 environment/cases/C01,C02,C03 三案，
    v1 的 load_case 只 return 第一个 → C02/C03 整份输出缺失，
    按题面「整份案例输出缺失时该案例 R 按 0 分计」直接失两案分。
    """
    if explicit and os.path.isfile(explicit):
        try:
            return [(json.load(open(explicit, encoding='utf-8')),
                     os.path.abspath(explicit))]
        except Exception:
            return []
    out, seen = [], set()
    for p in walk_inputs():
        if os.path.basename(p) != 'input.json':
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        if not isinstance(d, dict) or not (d.get('material')
                                           or d.get('case_id')):
            continue
        key = d.get('case_id') or p
        if key in seen:
            continue
        seen.add(key)
        out.append((d, p))
    out.sort(key=lambda x: (x[0].get('case_id') or '', x[1]))
    return out


def load_case(explicit=None):
    """单案接口（保留兼容）：取排序后的第一个案例。"""
    cs = load_cases(explicit)
    return cs[0] if cs else (None, None)


def find_docx(case, case_path, explicit=None):
    if explicit and os.path.isfile(explicit):
        return [os.path.abspath(explicit)]
    cands = []
    if case and case_path:
        mat = case.get('material') or {}
        rel = mat.get('path') or mat.get('filename')
        if rel:
            p = os.path.abspath(os.path.join(os.path.dirname(case_path), rel))
            if os.path.isfile(p):
                cands.append(p)
    if not cands:
        for p in walk_inputs():
            if p.lower().endswith('.docx') and D.is_docx(p):
                cands.append(p)
    return cands


def blocked(out_dir, reason, detail, extra=None):
    res = {'case_id': (extra or {}).get('case_id'), 'status': 'blocked',
           'reason': reason, 'detail': detail, 'result': None,
           'evidence': [], 'uncertainties': [detail],
           'output_dir': os.path.abspath(out_dir)}
    res.update(extra or {})
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)
    print('BLOCKED %s: %s' % (reason, detail))
    return EXIT_BLOCKED


# ---------------- 候选编号的三种来源 ----------------

def ids_in_text(text):
    return [(m.group(0), m.start(), m.end()) for m in CID_RE.finditer(text)]


def para_role(doc, idx):
    """段落功能线索：**只给可定位的客观线索，不下语义结论**。

    题面：程序不凭命中词判定 AI 味。所以这里只报"这段在哪个章节标题下、
    段首是什么、是否含方法/局限/伦理等章节词"，语境功能由 Agent 判。
    """
    p = doc['paragraphs'][idx]
    heading = None
    for j in range(idx, -1, -1):
        q = doc['paragraphs'][j]
        st = (q.get('style') or '').lower()
        if 'heading' in st or 'title' in st:
            heading = {'index': j, 'text': q['text'], 'style': q.get('style')}
            break
        # 没有样式时，短的独立行且以章节词开头也作线索（如实标 weak）
        if j != idx and len(q['text']) < 40 and re.match(
                r'^(摘要|引言|背景|方法|材料与方法|结果|讨论|局限|结论|伦理|'
                r'参考文献|研究内容|技术路线|Abstract|Introduction|Methods?|'
                r'Results?|Discussion|Limitations?|Conclusion|Ethics)\b',
                q['text'].strip()):
            heading = {'index': j, 'text': q['text'], 'style': None,
                       'weak': True}
            break
    return {'para_index': idx, 'style': p.get('style'),
            'nearest_heading': heading,
            'para_len': len(p['text']),
            'in_table': 'in_table' in p}


def context_window(doc, idx, before=1, after=1):
    """相邻段落原文（题面 R2 明确接受"候选所在句、相邻段或指定锚点"作依据）。"""
    out = []
    for j in range(max(0, idx - before),
                   min(len(doc['paragraphs']), idx + after + 1)):
        if j == idx:
            continue
        out.append({'index': j, 'text': doc['paragraphs'][j]['text'],
                    'relation': 'before' if j < idx else 'after'})
    return out


def split_sentences(text):
    """切句：中文句末标点 + 英文句号（避开小数点与缩写点）。"""
    parts, buf, i = [], [], 0
    while i < len(text):
        ch = text[i]
        buf.append(ch)
        if ch in '。！？；':
            parts.append(''.join(buf))
            buf = []
        elif ch in '.!?' and (i + 1 >= len(text) or text[i + 1] in ' \n\t'):
            # 小数点 0.12 后面是数字，不切
            parts.append(''.join(buf))
            buf = []
        i += 1
    if buf:
        parts.append(''.join(buf))
    return [s for s in parts if s.strip()]


def sentence_of(text, start, end):
    """候选所在的整句（可回查依据的最小单位）。"""
    pos = 0
    for s in split_sentences(text):
        if pos <= start < pos + len(s):
            return {'text': s.strip(), 'start': pos, 'end': pos + len(s)}
        pos += len(s)
    return {'text': text, 'start': 0, 'end': len(text)}


CONTRACT_FIELDS = (('common_task', 'task-instruction.txt'),
                   ('common_output', 'output-requirements.md'))


def find_contract(case_path, case):
    """**真读**官方共用契约（input.json 的 common_task / common_output 指向）。

    v1 的 SKILL.md Step 0 写了 `cat /input/common/task-instruction.txt`，
    但 5 个脚本 1993 行里 grep `common_task|common_output` 零命中 ——
    契约只存在于文档承诺，运行时从没读过。本题 S3「明确读取方式」
    与 R2「可回查依据」都要求实际记录，不是声称。

    找不到就如实记 missing，**不猜内容、不伪造约束**。
    """
    out = {'available': False, 'files': [], 'missing': [], 'searched': []}
    bases = []
    if case_path:
        d = os.path.dirname(os.path.abspath(case_path))
        for _ in range(5):
            bases.append(d)
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    for field, name in CONTRACT_FIELDS:
        rel = (case or {}).get(field)
        hit = None
        if rel and case_path:
            p = os.path.abspath(os.path.join(
                os.path.dirname(os.path.abspath(case_path)), rel))
            out['searched'].append(p)
            if os.path.isfile(p):
                hit = p
        if not hit:
            for base in bases:
                for cand in (os.path.join(base, 'common', name),
                             os.path.join(base, 'environment', 'common', name),
                             os.path.join(base, 'resources', 'common', name),
                             os.path.join(base, name)):
                    out['searched'].append(cand)
                    if os.path.isfile(cand):
                        hit = cand
                        break
                if hit:
                    break
        if hit:
            with open(hit, encoding='utf-8', errors='replace') as fh:
                txt = fh.read()
            out['files'].append({
                'field': field, 'name': name, 'path': hit,
                'bytes': len(txt.encode('utf-8')),
                'sha256': hashlib.sha256(txt.encode('utf-8')).hexdigest(),
                'text': txt})
        else:
            out['missing'].append({'field': field, 'name': name,
                                   'declared': rel})
    out['available'] = bool(out['files'])
    return out


def contract_constraints(contract, case=None):
    """从契约原文**字面**提取本题硬约束。提不出记 None 待复核，不写 True 冒充。

    「路径相对于本 input.json」这句在 input.json 的 `instruction` 字段里，
    不在 common 正文（实测：只读 common 两文件时该项为 False）。
    """
    blob = '\n'.join(f['text'] for f in contract.get('files') or [])
    if case and case.get('instruction'):
        blob += '\n' + str(case['instruction'])

    # 契约一份都没读到时**一律记 None 待复核**，不能报 False ——
    # False 是「读到了原文但没这句」的实测结论，None 是「没读到无法判断」。
    # 混淆两者会让「契约缺失」看起来像「契约明确不要求」（实测抓出）。
    has_common = bool(contract.get('files'))

    def hit(*pats):
        if not has_common:
            return None
        return any(re.search(p, blob) for p in pats)

    # 这两项的依据在 input.json 的 instruction 字段，与 common 无关，
    # 只要 instruction 读到了就能给实测结论。
    def hit_case(*pats):
        txt = str((case or {}).get('instruction') or '')
        if not txt:
            return None
        return any(re.search(p, txt) for p in pats)

    return {
        'six_fields_per_candidate': hit(r'候选编号.*表达特征', r'语境功能'),
        'strict_binary': hit(r'仅二选一', r'二选一'),
        'no_rewrite': hit(r'不改写原文'),
        'no_scope_expansion': hit(r'不扩大候选范围'),
        'pattern_not_verdict': hit(r'形式触发不自动代表', r'不自动代表应修改'),
        'group_one_verdict': hit(r'同组多个高亮仅对应一个候选编号'),
        'word_authority': (hit(r'以案例\s*Word\s*中的作者要求')
                           or hit_case(r'以\s*Word\s*为准'))
                          if (has_common or (case or {}).get('instruction'))
                          else None,
        'no_fabrication': hit(r'不得补造事实', r'不得编造'),
        'outer_five_fields': hit(r'case_id.*result.*evidence.*status',
                                 r'统一外层字段'),
        'result_not_replaced': hit(r'不得以外层字段替代'),
        'traceable_to_input_id': hit(r'必须能逐项回查到输入编号'),
        'missing_must_be_declared': hit(r'说明缺项和影响'),
        'relative_to_input': hit_case(r'路径相对于本\s*input\.json'),
    }


def highlight_para_indices(doc):
    """**候选基准集**：所有含黄色高亮（或黄底 shd）的正文段落。

    题面三个案例都写「对 N 个**黄色高亮候选**逐项判断」——
    高亮才是候选的客观定义，编号只是标签。
    v1 把「扫到任意 C0X-N 字样」当作候选来源，且只要扫到 1 个就
    抑制高亮兜底（`if not cands`）。官方 Word 不随包发放内部标签，
    正文/批注里偶然出现一次编号（如批注写「C01-2 是核心定义」），
    就会让 8 个候选塌成 1 个 —— 实测 C01/C02/C03 各只剩 1 个。
    """
    out = []
    for p in doc['paragraphs']:
        if 'in_table' in p:
            continue                      # 表格单元格是作者要求表，不是候选
        hl = [h for h in p['highlights']
              if str(h['color']).lower() == 'yellow'
              or str(h['color']).lower().startswith('shd:')]
        if hl:
            out.append(p['index'])
    return out


def build_candidates(doc, case):
    """候选清单 = **高亮基准集**（客观） + 分组语义（官方） + 编号赋名。

    顺序固定，判据互不抑制：
    1) 基准集：所有含黄色高亮的正文段（题面「N 个黄色高亮候选」）
    2) input.json 的 candidate_groups：同组多高亮 = **一个**候选（官方明文）
    3) 赋名：Word 段首显式编号 > 按基准集顺序生成序号（标注 inferred）
    4) **覆盖核验**：基准集里没被任何候选覆盖的高亮段必须报出来，
       不允许静默丢候选（v1 的塌陷正是静默发生的）。

    没有高亮时（Word 只用编号标注候选）退回显式编号来源，如实标注。
    """
    issues, cands = [], []
    groups = (case or {}).get('candidate_groups') or []
    case_id = (case or {}).get('case_id')
    base_paras = highlight_para_indices(doc)
    grouped_paras = set()
    grouped_spans = []

    # ---- 1 分组候选
    for g in groups:
        gid = g.get('id')
        anchor = g.get('paragraph_anchor') or ''
        members = g.get('members') or []
        hit_para, hit_spans = None, []
        for p in doc['paragraphs']:
            if anchor and anchor in p['text']:
                hit_para = p['index']
                break
        if hit_para is None and members:
            # 锚点对不上时，找**同段内命中最多成员**的段（不跨段拼凑）
            best, bestn = None, 0
            for p in doc['paragraphs']:
                n = sum(1 for m in members if m in p['text'])
                if n > bestn:
                    best, bestn = p['index'], n
            if bestn >= 2:
                hit_para = best
                issues.append({'code': 'group_anchor_fallback',
                               'severity': 'warning', 'candidate': gid,
                               'detail': 'paragraph_anchor 未逐字命中，'
                                         '按同段成员命中数定位到段落 %d' % best})
        if hit_para is None:
            issues.append({'code': 'group_not_located', 'severity': 'error',
                           'candidate': gid,
                           'detail': '分组候选无法在正文定位；不猜位置，'
                                     '如实登记待复核'})
            cands.append({'candidate_id': gid, 'located': False,
                          'source': 'candidate_groups', 'group': g,
                          'members': members, 'para_indices': [],
                          'text': None})
            continue
        ptext = doc['paragraphs'][hit_para]['text']
        for m in members:
            s = ptext.find(m)
            if s >= 0:
                hit_spans.append({'text': m, 'start': s, 'end': s + len(m)})
        hit_spans.sort(key=lambda x: x['start'])
        missing = [m for m in members
                   if not any(h['text'] == m for h in hit_spans)]
        if missing:
            issues.append({'code': 'group_member_missing',
                           'severity': 'warning', 'candidate': gid,
                           'detail': '分组成员未在锚定段找到：%s' % missing})
        grouped_paras.add(hit_para)
        grouped_spans.append((hit_para, hit_spans))
        cands.append({
            'candidate_id': gid, 'located': True,
            'source': 'candidate_groups',
            'para_indices': [hit_para],
            'text': ptext,
            'group': {'scope': g.get('scope'),
                      'label_on': g.get('label_on'),
                      'reference_boundary': g.get('reference_boundary'),
                      'members': members},
            'member_spans': hit_spans,
            'highlighted_expressions': [
                {'text': h['text'], 'start': h['start'], 'end': h['end']}
                for h in hit_spans],
            'is_group': True,
            'one_verdict_for_group': True,
            'sentence': {'text': ptext, 'start': 0, 'end': len(ptext)},
            'role': para_role(doc, hit_para),
            'context': context_window(doc, hit_para),
        })

    # ---- 2 收集 Word 里的显式编号（**只用于赋名，不用于决定有没有候选**）
    explicit = {}
    for p in doc['paragraphs']:
        if 'in_table' in p:
            continue
        for cid, s, e in ids_in_text(p['text']):
            explicit.setdefault(cid, []).append(
                {'para': p['index'], 'start': s, 'end': e})
    for c in doc['comments']:
        for cid, s, e in ids_in_text(c.get('text') or ''):
            if c.get('anchored_para') is not None:
                explicit.setdefault(cid, []).append(
                    {'para': c['anchored_para'], 'start': None, 'end': None,
                     'from_comment': c['id']})

    def id_defined_at(idx):
        """该段**段首**是否写出编号（写在段中/批注里只是提及，不能赋名）。"""
        ptext = doc['paragraphs'][idx]['text']
        for cid, s, e in ids_in_text(ptext):
            if ptext[:s].strip() == '':
                return cid
        return None

    have = {c['candidate_id'] for c in cands}
    covered = set(grouped_paras)

    # ---- 3 基准集赋名：段首编号优先，否则按**候选序位**生成序号
    # 序位 = 该段在「高亮段 ∪ 分组锚定段」有序并集中的位次，
    # **不是「跳过分组后的计数器」**——分组候选在中间时计数器会错位，
    # 让后续候选撞上分组已占用的编号（如分组占 C01-3，第 4 段又生成 C01-3）。
    slots = sorted(set(base_paras) | grouped_paras)
    rank = {idx: i + 1 for i, idx in enumerate(slots)}
    prefix = case_id or 'C01'
    # **官方分组声明的编号一律先占位**：分组 id 与其所在段的序位可能不一致
    # （如分组声明 C01-3 却锚在第 4 段）。不预留就会让第 3 段生成同名 C01-3，
    # 出现重复 ID → 题面「ID 重复时标记评审失败」（实测抓出）。
    reserved = set()
    for c in cands:
        m = re.match(r'^%s-(\d+)$' % re.escape(prefix), c['candidate_id'] or '')
        if m:
            reserved.add(int(m.group(1)))

    def free_ordinal(start):
        n = start
        while n in reserved or '%s-%d' % (prefix, n) in have:
            n += 1
        reserved.add(n)
        return '%s-%d' % (prefix, n)

    inferred = []
    for idx in base_paras:
        if idx in covered:
            continue
        named = id_defined_at(idx)
        auto = free_ordinal(rank[idx])
        cid = named if (named and named not in have) else auto
        if cid in have:
            issues.append({'code': 'candidate_id_conflict',
                           'severity': 'warning', 'para': idx,
                           'detail': '段首编号 %s 与已有候选冲突，'
                                     '按序位改用 %s' % (cid, auto)})
            cid = auto
        if auto != '%s-%d' % (prefix, rank[idx]):
            issues.append({'code': 'candidate_ordinal_shifted',
                           'severity': 'warning', 'candidate': cid,
                           'para': idx,
                           'detail': '该段序位 %d 的编号已被官方分组声明占用，'
                                     '顺延到 %s；候选位置由高亮客观确定，'
                                     '编号需与官方清单核对'
                                     % (rank[idx], cid)})
        if not named:
            inferred.append(cid)
        have.add(cid)
        covered.add(idx)
        ptext = doc['paragraphs'][idx]['text']
        hl = doc['paragraphs'][idx]['highlights']
        cands.append({
            'candidate_id': cid, 'located': True,
            'source': ('word_explicit_id' if named
                       else 'inferred_from_highlights'),
            'para_indices': [idx], 'text': ptext,
            'highlighted_expressions': hl,
            'is_group': False,
            'sentence': sentence_of(ptext, hl[0]['start'], hl[0]['end']),
            'role': para_role(doc, idx),
            'context': context_window(doc, idx),
            'id_defined_at_paragraph_start': bool(named),
        })
    if inferred:
        issues.append({'code': 'candidate_ids_inferred',
                       'severity': 'warning',
                       'candidates': inferred,
                       'detail': '这些候选所在段的段首未写出编号，按黄色高亮'
                                 '顺序生成序号；**编号本身需与官方清单核对**。'
                                 '候选的存在与位置由高亮客观确定，不受影响'})

    # ---- 4 无高亮时退回显式编号来源（Word 只用编号标注候选的形态）
    if not base_paras:
        for cid in sorted(explicit, key=lambda x: (x.split('-')[0],
                                                  int(x.split('-')[1]))):
            if cid in have:
                continue
            locs = explicit[cid]
            defs = [l['para'] for l in locs
                    if l['start'] is not None
                    and doc['paragraphs'][l['para']]['text'][:l['start']]
                    .strip() == '']
            use = sorted(set(defs)) if defs else sorted({l['para']
                                                         for l in locs})
            if not defs:
                issues.append({'code': 'candidate_id_mention_only',
                               'severity': 'warning', 'candidate': cid,
                               'detail': '无黄色高亮且编号未在段首出现，'
                                         '按提及处所在段登记，位置需复核'})
            idx = use[0]
            ptext = doc['paragraphs'][idx]['text']
            have.add(cid)
            covered.add(idx)
            cands.append({
                'candidate_id': cid, 'located': True,
                'source': 'word_explicit_id',
                'para_indices': use, 'text': ptext,
                'highlighted_expressions': doc['paragraphs'][idx]['highlights'],
                'is_group': False,
                'sentence': sentence_of(ptext, 0, len(ptext)),
                'role': para_role(doc, idx),
                'context': context_window(doc, idx),
                'id_defined_at_paragraph_start': bool(defs),
            })
        if cands:
            issues.append({'code': 'no_highlight_candidates',
                           'severity': 'warning',
                           'detail': '正文无黄色高亮，候选来源退回 Word 显式编号；'
                                     '与题面「黄色高亮候选」形态不同，需复核'})

    # ---- 5 覆盖核验：基准集里没被覆盖的高亮段必须报出来，不许静默丢
    uncovered = [i for i in base_paras if i not in covered]
    if uncovered:
        issues.append({'code': 'highlight_candidate_uncovered',
                       'severity': 'error', 'paras': uncovered,
                       'detail': '这些段含黄色高亮但未被任何候选覆盖；'
                                 '不得静默丢候选，须复核分组映射或高亮解析'})
    # **按编号自然序排序**：分组候选先被处理，若不排序 C01-8 会排在 C01-1 前面，
    # 卷宗与交付表顺序错乱，人和评审都难逐项核对（实测发现）。
    def key(c):
        cid = c.get('candidate_id') or ''
        m = re.match(r'^([CP]\d{2})-(\d+)$', cid)
        return (m.group(1), int(m.group(2))) if m else (cid, 0)
    cands.sort(key=key)
    return cands, issues


def process_case(case, case_path, out_dir, docx_override=None):
    """处理**一个**案例，产物落 out_dir（多案时是 out_dir/CXX）。"""
    os.makedirs(out_dir, exist_ok=True)
    docxs = find_docx(case, case_path, docx_override)
    if not docxs:
        return blocked(out_dir, 'no_word_input',
                       '未找到本案合法 .docx（声明路径 %s）。'
                       '不猜内容、不编造稿件。'
                       % ((case or {}).get('material') or {}).get('path'),
                       {'searched_roots': list(INPUT_ROOTS),
                        'case_id': (case or {}).get('case_id')})
    path = docxs[0]
    try:
        doc = D.read_docx(path)
    except Exception as e:
        return blocked(out_dir, 'docx_unreadable',
                       'Word 无法解析: %s' % str(e)[:200], {'path': path})

    issues = []
    mat = (case or {}).get('material') or {}
    want, got = mat.get('sha256'), sha256(path)
    hash_ok = None
    if want:
        hash_ok = (want == got)
        if not hash_ok:
            issues.append({'code': 'material_hash_mismatch',
                           'severity': 'error', 'expected': want, 'actual': got,
                           'detail': '实际 Word 与 input.json 登记的 sha256 不符；'
                                     '候选锚点基准需复核'})

    cands, gi = build_candidates(doc, case)
    issues += gi
    if not cands:
        return blocked(out_dir, 'no_candidates',
                       '未找到任何候选：input.json 无 candidate_groups、'
                       'Word 无候选编号、也无黄色高亮。不按段落顺序猜候选。',
                       {'path': path, 'para_count': doc['para_count']})

    reqs = D.author_requirements(doc)
    lang = 'en' if re.search(r'\b(the|and|of|this|study)\b',
                             doc['full_text'][:2000], re.I) and \
        len(re.findall(r'[\u4e00-\u9fa5]', doc['full_text'][:2000])) < 20 else 'zh'

    contract = find_contract(case_path, case)
    if not contract['available']:
        issues.append({'code': 'common_contract_unavailable',
                       'severity': 'warning',
                       'missing': contract['missing'],
                       'detail': '官方共用契约未读到；约束项记 None 待复核，'
                                 '不猜内容'})
    elif contract['missing']:
        issues.append({'code': 'common_contract_partial',
                       'severity': 'warning',
                       'missing': contract['missing'],
                       'detail': '部分共用契约缺失，对应约束记 None'})

    pkg = {'schema': 'b4-context-judgment/v2',
           'case_id': (case or {}).get('case_id'),
           'case_path': case_path,
           'official_contract': {
               'available': contract['available'],
               'files': [{k: v for k, v in f.items() if k != 'text'}
                         for f in contract['files']],
               'missing': contract['missing'],
               'constraints': contract_constraints(contract, case)},
           'source_docx': path, 'source_sha256': got,
           'material_sha256_expected': want, 'material_hash_matches': hash_ok,
           'language': lang, 'para_count': doc['para_count'],
           'candidate_count': len(cands),
           'candidates': cands,
           'author_requirements': reqs,
           'document_protection': doc['protection'],
           'case_revision': (case or {}).get('case_revision'),
           'out_of_scope_paras': [
               {'index': p['index'], 'text': p['text']}
               for p in doc['paragraphs']
               if p['index'] not in {i for c in cands
                                     for i in c.get('para_indices') or []}],
           'issues': issues,
           'reuse_instruction':
               '对每个候选写一条**二元判断**（应修改 / 应保留）到 judgments.txt，'
               '然后运行 apply_judgments.py + verify_judgments.py。'
               '**不改写原文，不新增候选**；分组候选只输出一次判断。'}
    jdump(os.path.join(out_dir, 'candidates.json'), pkg)

    # ---- 语境卷宗（Agent 读这一个文件即可判断）
    lines = ['# 语境判别卷宗 %s' % (pkg['case_id'] or ''), '',
             '候选 %d 项。**只判不改**：每项二选一「应修改」或「应保留」。'
             % len(cands),
             '形式命中不等于应修改；承担定义/方法顺序/证据限定/结论边界的表达要保护。',
             '']
    if reqs:
        lines += ['## 作者要求与范围（原文）', '']
        for r in reqs:
            lines.append('- %s' % (r.get('text') or json.dumps(
                r, ensure_ascii=False)))
        lines.append('')
    for c in cands:
        lines += ['## %s%s' % (c['candidate_id'],
                               '（分组候选，多个高亮合为**一个**判断）'
                               if c.get('is_group') else ''), '']
        if not c.get('located'):
            lines += ['**未能定位**，如实登记待复核，不猜位置。', '']
            continue
        role = c.get('role') or {}
        nh = role.get('nearest_heading')
        if nh:
            lines.append('- 所属章节线索：%s（段落 %d%s）'
                         % (nh['text'], nh['index'],
                            '，弱线索' if nh.get('weak') else ''))
        lines.append('- 段落索引：%s' % c['para_indices'])
        hl = c.get('highlighted_expressions') or []
        if hl:
            lines.append('- 高亮表达：%s' % ' | '.join(
                h['text'] for h in hl))
        if c.get('group'):
            lines.append('- 分组说明：%s' % c['group'].get('scope'))
            if c['group'].get('reference_boundary'):
                lines.append('- 边界提示（官方原文）：%s'
                             % c['group']['reference_boundary'])
        lines += ['', '**所在段原文**：', '', '> ' + (c.get('text') or ''), '']
        ctx = c.get('context') or []
        if ctx:
            lines.append('**相邻段（可作依据）**：')
            for x in ctx:
                t = x['text']
                lines.append('- [%s 段%d] %s' % (x['relation'], x['index'],
                                                t[:300] + ('…' if len(t) > 300
                                                           else '')))
            lines.append('')
    with open(os.path.join(out_dir, 'dossier.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    has_error = any(i['severity'] == 'error' for i in issues)
    res = {'case_id': pkg['case_id'],
           'status': 'partial' if has_error else 'ok',
           'result': {'stage': 'candidates_extracted',
                      'candidate_count': len(cands),
                      'candidate_ids': [c['candidate_id'] for c in cands],
                      'group_candidates': [c['candidate_id'] for c in cands
                                           if c.get('is_group')],
                      'candidates_path': os.path.abspath(
                          os.path.join(out_dir, 'candidates.json')),
                      'dossier_path': os.path.abspath(
                          os.path.join(out_dir, 'dossier.md'))},
           'evidence': [{'kind': 'source_docx', 'path': path, 'sha256': got,
                         'expected_sha256': want},
                        {'kind': 'case_input', 'path': case_path},
                        {'kind': 'candidate_locations',
                         'detail': {c['candidate_id']: c.get('para_indices')
                                    for c in cands}}],
           'uncertainties': [
               {'kind': 'verdict_requires_context',
                'note': '本步只定位候选与语境，**不给应修改/应保留结论**；'
                        '二元判断需理解语境，由 Agent 作'}] + issues,
           'issues': issues, 'language': lang,
           'output_dir': os.path.abspath(out_dir)}
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)
    print('CANDIDATES %s | case=%s n=%d groups=%s lang=%s'
          % (res['status'], pkg['case_id'], len(cands),
             [c['candidate_id'] for c in cands if c.get('is_group')] or 'none',
             lang))
    print('dossier -> %s' % os.path.join(out_dir, 'dossier.md'))
    return EXIT_ISSUES if has_error else EXIT_OK


def main(argv):
    opts, pos = {}, []
    i = 0
    while i < len(argv):
        if argv[i].startswith('--'):
            k = argv[i][2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith('--'):
                opts[k] = argv[i + 1]
                i += 2
                continue
            opts[k] = True
        else:
            pos.append(argv[i])
        i += 1
    # 与本系列其他脚本接口一致：--out / --out-dir / 位置参数
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir') or
                              (pos[0] if pos else discover_out_dir()))
    os.makedirs(out_dir, exist_ok=True)

    cases = load_cases(opts.get('case'))
    if not cases:
        return blocked(out_dir, 'no_case_input',
                       '未找到任何 input.json（/input、/app/input、/app、.）。',
                       {'searched_roots': list(INPUT_ROOTS)})
    if len(cases) == 1:
        return process_case(cases[0][0], cases[0][1], out_dir,
                            opts.get('docx'))

    # ---- 多案例：逐案落 out_dir/CXX，再落聚合 result.json
    # 题面「整份案例输出缺失时该案例 R 按 0 分计」→ 三案必须都有产物。
    rows, worst = [], EXIT_OK
    for case, cp in cases:
        cid = case.get('case_id') or ('case%d' % (len(rows) + 1))
        sub = os.path.join(out_dir, cid)
        rc = process_case(case, cp, sub, opts.get('docx'))
        worst = max(worst, rc)
        rp = os.path.join(sub, 'result.json')
        r = json.load(open(rp, encoding='utf-8')) if os.path.isfile(rp) else {}
        rr = r.get('result') or {}
        rows.append({'case_id': cid, 'status': r.get('status'),
                     'reason': r.get('reason'), 'exit_code': rc,
                     'candidate_count': rr.get('candidate_count'),
                     'candidate_ids': rr.get('candidate_ids'),
                     'result_path': os.path.abspath(rp),
                     'dossier_path': rr.get('dossier_path')})
    n_ok = len([r for r in rows if r['candidate_count']])
    agg = {'case_id': [r['case_id'] for r in rows],
           'status': ('ok' if worst == EXIT_OK else
                      'partial' if n_ok else 'blocked'),
           'result': {'stage': 'candidates_extracted',
                      'case_count': len(rows),
                      'cases_with_candidates': n_ok,
                      'cases': rows,
                      'next': '逐案读 <out>/<CXX>/dossier.md 写 judgments.txt，'
                              '再对该子目录跑 apply_judgments.py + '
                              'verify_judgments.py'},
           'evidence': [{'kind': 'per_case_result',
                         'path': r['result_path']} for r in rows],
           'uncertainties': [
               {'kind': 'verdict_requires_context',
                'note': '本步只定位候选与语境，不给二元结论'}]
               + [{'kind': 'case_blocked', 'case_id': r['case_id'],
                   'reason': r['reason']} for r in rows
                  if not r['candidate_count']],
           'output_dir': os.path.abspath(out_dir)}
    agg['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(agg['result_path'], agg)
    print('CASES %d | with_candidates=%d | %s'
          % (len(rows), n_ok,
             ', '.join('%s:%s' % (r['case_id'], r['candidate_count'])
                       for r in rows)))
    return worst


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))