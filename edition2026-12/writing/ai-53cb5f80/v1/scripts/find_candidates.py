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


def load_case(explicit=None):
    if explicit and os.path.isfile(explicit):
        try:
            return json.load(open(explicit, encoding='utf-8')), \
                os.path.abspath(explicit)
        except Exception:
            return None, None
    for p in walk_inputs():
        if os.path.basename(p) == 'input.json':
            try:
                d = json.load(open(p, encoding='utf-8'))
            except Exception:
                continue
            if isinstance(d, dict) and (d.get('material') or d.get('case_id')):
                return d, p
    return None, None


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


def build_candidates(doc, case):
    """三种来源合并出候选清单，**分组语义优先**。

    1) input.json 的 candidate_groups：同组多高亮 = 一个候选（官方明文）
    2) Word 正文/批注里显式写出的 C0X-N / P01-N 编号
    3) 都没有时：按黄色高亮顺序生成序号候选，并**显式标注是推断的**
       （不假装知道官方编号；uncertainties 里说明）
    """
    issues, cands = [], []
    groups = (case or {}).get('candidate_groups') or []
    case_id = (case or {}).get('case_id')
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

    # ---- 2 Word 里显式写出的编号
    explicit = {}
    for p in doc['paragraphs']:
        for cid, s, e in ids_in_text(p['text']):
            explicit.setdefault(cid, []).append(
                {'para': p['index'], 'start': s, 'end': e})
    for c in doc['comments']:
        for cid, s, e in ids_in_text(c.get('text') or ''):
            if c.get('anchored_para') is not None:
                explicit.setdefault(cid, []).append(
                    {'para': c['anchored_para'], 'start': None, 'end': None,
                     'from_comment': c['id']})
    have = {c['candidate_id'] for c in cands}
    for cid in sorted(explicit, key=lambda x: (x.split('-')[0],
                                              int(x.split('-')[1]))):
        if cid in have:
            continue
        locs = explicit[cid]
        paras = sorted({l['para'] for l in locs})
        # 编号写在段首 = 候选定义处；写在段中/表格 = 可能只是提及
        defs = []
        for l in locs:
            p = doc['paragraphs'][l['para']]
            at_start = l['start'] is not None and \
                p['text'][:l['start']].strip() == ''
            if at_start and 'in_table' not in p:
                defs.append(l['para'])
        use = sorted(set(defs)) if defs else paras
        if not defs:
            issues.append({'code': 'candidate_id_mention_only',
                           'severity': 'warning', 'candidate': cid,
                           'detail': '编号未在段首出现，按提及处所在段登记，'
                                     '位置需复核'})
        idx = use[0]
        ptext = doc['paragraphs'][idx]['text']
        hl = [h for h in doc['paragraphs'][idx]['highlights']]
        cands.append({
            'candidate_id': cid, 'located': True, 'source': 'word_explicit_id',
            'para_indices': use, 'text': ptext,
            'highlighted_expressions': hl,
            'is_group': False,
            'sentence': sentence_of(ptext, 0, len(ptext)),
            'role': para_role(doc, idx),
            'context': context_window(doc, idx),
            'id_defined_at_paragraph_start': bool(defs),
        })

    # ---- 3 兜底：按高亮顺序推断（显式标注 inferred）
    if not cands:
        prefix = case_id or 'C01'
        n = 0
        for p in doc['paragraphs']:
            if p['index'] in grouped_paras or not p['highlights']:
                continue
            n += 1
            cid = '%s-%d' % (prefix, n)
            cands.append({
                'candidate_id': cid, 'located': True,
                'source': 'inferred_from_highlights',
                'para_indices': [p['index']], 'text': p['text'],
                'highlighted_expressions': p['highlights'],
                'is_group': False,
                'sentence': sentence_of(p['text'],
                                        p['highlights'][0]['start'],
                                        p['highlights'][0]['end']),
                'role': para_role(doc, p['index']),
                'context': context_window(doc, p['index']),
            })
        if cands:
            issues.append({'code': 'candidate_ids_inferred',
                           'severity': 'warning',
                           'detail': 'input.json 无 candidate_groups 且 Word '
                                     '未写出候选编号；按黄色高亮顺序推断编号，'
                                     '**编号本身需与官方清单核对**'})
    # **按编号自然序排序**：分组候选先被处理，若不排序 C01-8 会排在 C01-1 前面，
    # 卷宗与交付表顺序错乱，人和评审都难逐项核对（实测发现）。
    def key(c):
        cid = c.get('candidate_id') or ''
        m = re.match(r'^([CP]\d{2})-(\d+)$', cid)
        return (m.group(1), int(m.group(2))) if m else (cid, 0)
    cands.sort(key=key)
    return cands, issues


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

    case, case_path = load_case(opts.get('case'))
    docxs = find_docx(case, case_path, opts.get('docx'))
    if not docxs:
        return blocked(out_dir, 'no_word_input',
                       '在 /input、/app/input、/app、. 下未找到合法 .docx。'
                       '不猜内容、不编造稿件。',
                       {'searched_roots': list(INPUT_ROOTS)})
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

    pkg = {'schema': 'b4-context-judgment/v1',
           'case_id': (case or {}).get('case_id'),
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


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))