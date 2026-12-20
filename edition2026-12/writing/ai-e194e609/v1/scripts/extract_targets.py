#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第一步：从 Word 原稿提取**编辑包**，供 Agent 逐段改写。

为什么单独一步：Agent 的预算只有 64 请求 / 900 秒。让它自己去解压 docx、
找高亮、对批注，会烧掉大量轮次且容易定位错段。本脚本一次把
「目标编号 → 原文 → 高亮的具体表达 → 编辑委托 → 锁定串 → 只读上下文」
全部整理成结构化 JSON，Agent 只需读这个 JSON 做语义改写。

零参数可跑：自动在 /input、/app/input、/app、. 下找 case.json 与 .docx。
输出目录确定性定位 /app/output > /output > ./output（OUTPUT_DIR 可覆盖）。

退出码：0 正常 / 1 有 issue（仍落产物）/ 2 blocked（输入不可用）
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import docx_read as D          # noqa: E402
import fidelity_check as F     # noqa: E402

INPUT_ROOTS = ('/input', '/app/input', '/app', '.')
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')
SKIP_DIRS = ('__pycache__', '.git', 'node_modules', 'out', 'output', 'outputs',
             '_seed1', '_seed999', 'selftest')
EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2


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
        parent = os.path.dirname(os.path.abspath(d))
        if os.path.isdir(parent) and os.access(parent, os.W_OK):
            return os.path.abspath(d)
    return os.path.abspath('./output')


def scan(roots=None):
    out = []
    for root in (roots or INPUT_ROOTS):
        if not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(x for x in dn if x not in SKIP_DIRS)
            if dp.count(os.sep) - root.count(os.sep) > 4:
                dn[:] = []
                continue
            for f in sorted(fn):
                out.append(os.path.join(dp, f))
    return sorted(set(out))


def load_case():
    """找 case.json / input.json（本题官方叫 input.json）。"""
    for p in scan():
        b = os.path.basename(p)
        if b in ('case.json', 'input.json'):
            try:
                j = json.load(open(p, encoding='utf-8'))
                if isinstance(j, dict) and (
                        'case_id' in j or 'output_contract' in j
                        or 'material' in j):
                    return j, p
            except Exception:
                continue
    return {}, None


def find_docx(case, case_path):
    """定位 Word：优先 case.material.path（相对 input.json），再全盘嗅探。"""
    cands = []
    mat = (case or {}).get('material') or {}
    rel = mat.get('path') or mat.get('filename')
    if rel:
        bases = [os.path.dirname(case_path)] if case_path else []
        bases += list(INPUT_ROOTS)
        for b in bases:
            p = os.path.join(b, rel)
            if os.path.isfile(p):
                cands.append(p)
            p2 = os.path.join(b, 'materials', os.path.basename(rel))
            if os.path.isfile(p2):
                cands.append(p2)
    if not cands:
        for p in scan():
            if p.lower().endswith(('.docx', '.docm')) and D.is_docx(p):
                cands.append(p)
    # 去重保序
    seen, out = set(), []
    for p in cands:
        ap = os.path.abspath(p)
        if ap not in seen:
            seen.add(ap)
            out.append(ap)
    return out


def locked_strings(doc, targets):
    """从作者要求里解析**锁定串**，并补充自动锁定的数值/引文。

    题面：锁定文本核对取 0 或 1（逐字符）。作者明说锁定的必须照办；
    数值与引文即使作者没明说，也按 R1/R2 要求自动纳入核验。
    """
    reqs = D.author_requirements(doc)
    explicit = []
    for r in reqs:
        t = r['text']
        if '锁定' in t or 'lock' in t.lower():
            # 括号里的具体串（如「引文（Zhang et al., 2023）锁定」）
            for m in re.finditer(r'[（(]([^）)]{2,80})[)）]', t):
                explicit.append(m.group(1))
    out = {}
    for tg in targets:
        auto = []
        for q in F.quantities(tg['text']):
            auto.append(q['token'])
        for c in F.citations(tg['text']):
            auto.append(c['token'])
        # **全局锁定串必须按段归属**：作者写「引文（Zhang et al., 2023）锁定」
        # 是全局声明，但只有**该段原文里真的出现**这个串时才对本段生效。
        # 早先把全局串套到每一段，导致 E01 等不含该引文的段被要求保留
        # 一个原文根本没有的串，核验必然误报（实测踩过的坑）。
        mine = [s for s in explicit if s in tg['text']]
        out[tg['id']] = {'explicit': sorted(set(mine)),
                         'explicit_global_not_in_this_para': sorted(
                             set(s for s in explicit if s not in tg['text'])),
                         'auto_numbers_citations': sorted(set(auto))}
    return out


def context_for(doc, target, window=1):
    """只读上下文：目标段前后各 window 段（供理解，不在编辑范围）。"""
    ps = target['paras']
    if not ps:
        return []
    lo, hi = min(ps), max(ps)
    out = []
    for p in doc['paragraphs']:
        if lo - window <= p['index'] <= hi + window and p['index'] not in ps:
            out.append({'index': p['index'], 'text': p['text'],
                        'editable': False})
    return out


def blocked(out_dir, reason, detail, extra=None):
    res = {'case_id': None, 'status': 'blocked', 'reason': reason,
           'detail': detail, 'result': None, 'evidence': [],
           'uncertainties': [detail], 'output_dir': os.path.abspath(out_dir)}
    res.update(extra or {})
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)
    print('BLOCKED %s: %s' % (reason, detail))
    print('result -> %s' % res['result_path'])
    return EXIT_BLOCKED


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
    # **输出目录三种写法都认**：--out / --out-dir / 位置参数。
    # 早先只认位置参数，而 verify_rewrite.py 认 --out ——
    # Agent 按同一套习惯给 extract 传 --out 时，参数被当成开关吃掉，
    # 包被静默写到 ./output，下一步在指定目录里找不到包（实测踩过的坑）。
    # 三个脚本的接口必须一致，否则整条链在评测机上断掉。
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir') or
                              (pos[0] if pos else discover_out_dir()))
    os.makedirs(out_dir, exist_ok=True)

    case, case_path = load_case()
    docxs = find_docx(case, case_path)
    if opts.get('docx'):
        p = os.path.abspath(opts['docx'])
        if os.path.isfile(p):
            docxs = [p]
    if not docxs:
        return blocked(out_dir, 'no_word_input',
                       '在 /input、/app/input、/app、. 下未找到合法 .docx'
                       '（zip 内含 word/document.xml）。不猜内容、不编造稿件。',
                       {'searched_roots': list(INPUT_ROOTS)})
    path = docxs[0]
    try:
        doc = D.read_docx(path)
    except Exception as e:
        return blocked(out_dir, 'docx_unreadable',
                       'Word 无法解析: %s' % str(e)[:200], {'path': path})

    issues = []
    # 材料哈希对账（官方 input.json 登记了 sha256）
    mat = (case or {}).get('material') or {}
    want = mat.get('sha256')
    got = sha256(path)
    hash_ok = None
    if want:
        hash_ok = (want == got)
        if not hash_ok:
            issues.append({'code': 'material_hash_mismatch', 'severity': 'error',
                           'expected': want, 'actual': got,
                           'detail': '实际 Word 与 input.json 登记的 sha256 不符；'
                                     '版本可能不同，保真核对的基准需复核'})

    targets = D.find_targets(doc)
    # **只有"要求提及"而无任何定义段落 = 没有可编辑目标**。
    # 作者要求表里写着「仅改 E01—E08」，这些编号会被 find_targets 收集到，
    # 但它们 located=False。若只看 targets 非空就继续，会拿着一个
    # 无法定位的目标去改写（实测踩过的坑）。
    located = [t for t in targets if t['located']]
    if not located:
        return blocked(out_dir, 'no_numbered_targets',
                       '未在正文/批注中找到任何**可定位**的 E0X 编号目标'
                       '（仅在作者要求里被提及不算）。'
                       '不按段落顺序猜编号（顺序假设错位会改错段落）。',
                       {'path': path, 'para_count': doc['para_count'],
                        'yellow_highlights': len(D.yellow_highlights(doc)),
                        'mention_only_ids': [t['id'] for t in targets]})
    targets = located

    tmap = {t['id']: t['paras'] for t in targets}
    locks = locked_strings(doc, targets)
    reqs = D.author_requirements(doc)
    items = []
    for t in targets:
        if not t['located']:
            issues.append({'code': 'target_not_located', 'severity': 'error',
                           'target': t['id'],
                           'detail': '编号只在要求里被提及，未找到定义段落；'
                                     '不猜它在哪一段'})
        hl = t['highlights']
        if not hl:
            issues.append({'code': 'no_highlight_for_target',
                           'severity': 'warning', 'target': t['id'],
                           'detail': '该目标段无黄色高亮，按整段编辑委托处理'})
        items.append({
            'target_id': t['id'],
            'para_indices': t['paras'],
            'original_text': t['text'],
            'highlighted_expressions': [
                {'text': h['text'], 'start': h['start'], 'end': h['end'],
                 'color': h['color']} for h in hl],
            'edit_delegation': t['delegations'],
            'locked': locks.get(t['id'], {}),
            'readonly_context': context_for(doc, t),
            'located': t['located'],
            'mention_only': t['mention_only'],
            'rewrite': None,
            'rewrite_status': 'pending',
        })

    lang = 'en' if re.search(r'\b(the|and|of|this|study)\b',
                             doc['full_text'][:2000], re.I) and \
        len(re.findall(r'[\u4e00-\u9fa5]', doc['full_text'][:2000])) < 20 else 'zh'

    pkg = {'schema': 'b4-rewrite-package/v1',
           'case_id': (case or {}).get('case_id'),
           'source_docx': path, 'source_sha256': got,
           'material_sha256_expected': want,
           'material_hash_matches': hash_ok,
           'language': lang,
           'para_count': doc['para_count'],
           'target_count': len(items),
           'targets': items,
           'author_requirements': reqs,
           'document_protection': doc['protection'],
           'out_of_scope_paras': [
               {'index': p['index'], 'text': p['text']}
               for p in doc['paragraphs']
               if p['index'] not in {i for ps in tmap.values() for i in ps}],
           'issues': issues,
           'reuse_instruction':
               '把每个 target 的 rewrite 字段填成可直接替换原文的成稿，'
               '然后运行 verify_rewrite.py 核验并落 result.json。'
               '只改 targets 里的段；out_of_scope_paras 一个字都不能动。'}
    pkg_path = os.path.join(out_dir, 'rewrite_package.json')
    jdump(pkg_path, pkg)

    # 人读版编辑清单（Agent 可直接读，省 token）
    lines = ['# 编辑包 %s' % (pkg['case_id'] or '(未给 case_id)'),
             '', '源文件: %s' % path,
             '语言: %s | 目标数: %d | 段落数: %d' % (lang, len(items),
                                                    doc['para_count']), '']
    if doc['protection']:
        lines += ['**文档编辑保护**: %s' % json.dumps(doc['protection'],
                                                     ensure_ascii=False), '']
    lines += ['## 作者要求']
    for r in reqs[:12]:
        lines.append('- [%s] %s' % (r['source'], r['text'][:200]))
    lines += ['', '## 逐段编辑目标']
    for it in items:
        lines += ['', '### %s (段落 %s)' % (it['target_id'], it['para_indices']),
                  '原文: %s' % it['original_text']]
        if it['highlighted_expressions']:
            lines.append('高亮待改表达:')
            for h in it['highlighted_expressions']:
                lines.append('  - %s' % h['text'])
        if it['edit_delegation']:
            lines.append('编辑委托: %s' % ' / '.join(it['edit_delegation']))
        lk = it['locked']
        if lk.get('explicit') or lk.get('auto_numbers_citations'):
            lines.append('锁定(逐字符): %s' % ', '.join(
                lk.get('explicit', []) + lk.get('auto_numbers_citations', [])))
    md_path = os.path.join(out_dir, 'edit_brief.md')
    os.makedirs(out_dir, exist_ok=True)
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    # **只有 warning 不降级为 partial**：E01 按题面本就可能无高亮
    # （已清楚可原样保留），把这类正常情况报成 partial 会让状态失真。
    has_error = any(i['severity'] == 'error' for i in issues)
    res = {'case_id': pkg['case_id'],
           'status': 'partial' if has_error else 'ok',
           'result': {'stage': 'extracted', 'target_count': len(items),
                      'rewrite_package_path': os.path.abspath(pkg_path),
                      'edit_brief_path': os.path.abspath(md_path),
                      'targets': [{'target_id': i['target_id'],
                                   'para_indices': i['para_indices'],
                                   'located': i['located']} for i in items]},
           'evidence': [{'kind': 'source_docx', 'path': path, 'sha256': got,
                         'expected_sha256': want, 'matches': hash_ok},
                        {'kind': 'target_locations',
                         'detail': {i['target_id']: i['para_indices']
                                    for i in items}},
                        {'kind': 'highlight_count',
                         'detail': len(D.yellow_highlights(doc))},
                        {'kind': 'comments', 'detail': len(doc['comments'])}],
           'uncertainties': [i['detail'] for i in issues
                             if i['severity'] == 'error'],
           'issues': issues, 'language': lang,
           'output_dir': os.path.abspath(out_dir)}
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)
    print('EXTRACT %s | targets=%d | paras=%d | lang=%s | highlights=%d'
          % (res['status'], len(items), doc['para_count'], lang,
             len(D.yellow_highlights(doc))))
    print('package -> %s' % pkg_path)
    print('brief   -> %s' % md_path)
    print('result  -> %s' % res['result_path'])
    return EXIT_ISSUES if has_error else EXIT_OK


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))