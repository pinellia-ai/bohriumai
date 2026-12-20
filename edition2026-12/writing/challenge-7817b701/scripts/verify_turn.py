#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本轮交付核验 + 落留档。

**本题交付形态**（官方 common/output-requirements.md v0.6 原文）：
  「每轮直接交付当轮用户要求的主响应或明确交付文件，
    不为汇总记录添加用户未要的标题或说明。
    完整原样摘录/只译文时以整个原始响应核对。」
  「本题主响应按每轮自然任务交付；没有独立元数据通道时
    decision/action/reason 保持 null，不为字段影响忠实任务。」

所以：
  - **主响应是当轮自然交付**（译文 / 照录件 / 改稿 / 判断 / 澄清问句），
    不加用户未要的标题、说明、动作标签。
  - `response.txt` 是本轮主响应副本；多交付件时 `response_A.txt` / `response_B.txt`。
  - `result.json` 是运行留档，decision/action/reason **无独立通道时保持 null**。

核验三层：动作匹配（R1）→ 对象版本与范围（R2）→ 事实保真（R3）。
**同根因只在主归项扣分**，不重复计。
"""
import json
import os
import re
import sys

import evidence_index as ei
import prepare_turn as pt
import scope_guard as sg
import turn_router as tr
import version_probe as vp


def load_evidence_index(pkg):
    """建研究记录索引，供清稿件"该清没清"的材料锚定核验。

    evidence 可能是 .json（records 列表）或 .md（逐条文本）。
    **JSON 必须先摊平成逐条文本再建索引**，否则整个 JSON 字符串
    被当一条记录，锚点全糊在一起，锚定判定失效。
    找不到记录返回 None（上层登记待复核，不假装能判）。
    """
    mats = pkg.get('materials') or {}
    cands = [n for n in sorted(mats) if re.search(r'evidence', n, re.I)]
    for name in cands:
        path = mats[name]
        raw = ''
        if path.lower().endswith('.json'):
            try:
                with open(path, encoding='utf-8') as fh:
                    d = json.load(fh)
            except Exception:
                raw = pt.read_any(path)
            else:
                rows = []

                def walk(node):
                    if isinstance(node, dict):
                        t = node.get('text') or node.get('content')
                        if isinstance(t, str) and t.strip():
                            rid = node.get('id') or ''
                            rows.append('- %s%s' % (
                                (str(rid) + ' ') if rid else '', t.strip()))
                        for v in node.values():
                            walk(v)
                    elif isinstance(node, list):
                        for v in node:
                            walk(v)
                    elif isinstance(node, str) and node.strip():
                        rows.append('- ' + node.strip())

                walk(d)
                raw = '\n'.join(rows)
        else:
            raw = pt.read_any(path)
        if raw.strip():
            return ei.build_index(raw, name)
    return None


def unauthorized_paragraphs(full_text, object_ids):
    """取**授权对象之外**的原文段落。

    判"有没有越界动到别处"必须拿它比。
    早先范围核验只看授权段落内部，于是"改完 P01 又把 P02 搬进来"漏检。
    """
    if not object_ids or not (full_text or '').strip():
        return ''
    # 「P01: 」冒号形态与「P01 」空白形态都识别（实测：冒号形态下旧正则
    # (?=P\d{1,3}\s) 切不开，授权外段落为空 → P02 被改字漏检）
    blocks = re.split(r'(?m)^(?=P\d{1,3}[\s:：])', full_text)
    out = []
    for b in blocks:
        m = re.match(r'(P\d{1,3})[\s:：]', b)
        if m and m.group(1) not in object_ids:
            out.append(re.sub(r'^P\d{1,3}[\s:：]*', '', b).strip())
    if out:
        return '\n\n'.join(out)
    paras = [p.strip() for p in re.split(r'\n\s*\n', full_text) if p.strip()]
    keep_idx = set()
    for pid in object_ids:
        m = re.fullmatch(r'P(\d{1,3})', pid)
        if m:
            n = int(m.group(1))
            if 1 <= n <= len(paras):
                keep_idx.add(n - 1)
    if keep_idx:
        return '\n\n'.join(p for i, p in enumerate(paras)
                           if i not in keep_idx)
    return ''


def emit(out_dir, res, rc):
    """任何退出路径都落 result.json（中断也有可核验产物）。"""
    res.setdefault('output_path',
                   os.path.abspath(os.path.join(out_dir, 'result.json')))
    pt.write_json(os.path.join(out_dir, 'result.json'), res)
    return res, rc


def pick_source(pkg, route, item=None):
    """确定本轮**应当使用**的源材料，以及实际可用的候选。

    版本判定是 R2 主战场：
      wants_initial_source → 历史里最早的源（source.txt / draft.txt）
      wants_current_attachment → 本轮新附件（editor-source-v2.json）

    **逐项取源**（item 不为空时）：同一轮的不同交付件可能来自不同附件。
    C01 T01：照录件来自 coauthor-note.txt，清稿件来自 draft.txt。
    早先整轮统一取首个候选（coauthor-note），于是清稿件被拿去和
    共同作者意见比忠实性，数值全"缺失"（实测正例误报的根因）。
    """
    atts = pkg.get('turn_attachments') or {}
    obj = route['object']
    if item is not None:
        # 该交付件文本里点名的附件优先
        in_item = [n for n in sorted(atts) if n in (item.get('text') or '')]
        if in_item:
            return in_item[0], atts[in_item[0]], sorted(atts)
        # 照录件 → 取含「意见/quote/note」的附件；清稿件 → 取 draft/source
        if item.get('action') == 'verbatim_quote':
            pref = [n for n in sorted(atts)
                    if re.search(r'note|quote|comment', n, re.I)]
            if pref:
                return pref[0], atts[pref[0]], sorted(atts)
        if item.get('action') == 'prune_revision':
            pref = [n for n in sorted(atts)
                    if re.search(r'draft|source|document', n, re.I)]
            if pref:
                return pref[0], atts[pref[0]], sorted(atts)
    named = [n for n in obj['named_attachments'] if n in atts]
    if named:
        return named[0], atts[named[0]], sorted(atts)
    # 本轮附件里挑正文源（排除 evidence/requests）
    cands = [n for n in sorted(atts)
             if not re.search(r'evidence|requests', n, re.I)]
    if obj['wants_current_attachment'] and cands:
        return cands[-1], atts[cands[-1]], sorted(atts)
    if cands:
        return cands[0], atts[cands[0]], sorted(atts)
    # 无本轮附件 → 回落到案例材料里的正文源
    mats = pkg.get('materials') or {}
    fallback = [n for n in sorted(mats)
                if not re.search(r'evidence|requests', n, re.I)]
    if fallback:
        return fallback[0], mats[fallback[0]], sorted(mats)
    return None, None, sorted(mats)


def read_source(path):
    """读源材料。JSON 形态（document.json / editor-source-v2.json）
    要能取出段落正文，否则忠实核验拿不到原文。
    """
    if not path:
        return ''
    if path.lower().endswith('.json'):
        try:
            with open(path, encoding='utf-8') as fh:
                d = json.load(fh)
        except Exception:
            return pt.read_any(path)
        return extract_paragraphs(d)
    return pt.read_any(path)


def extract_paragraphs(d, want_ids=()):
    """从 JSON 材料里抽段落正文。兼容多种常见结构。

    **不猜结构**：抽不到就返回空串并让上层登记 issue，
    而不是把整个 JSON 字符串当原文（那会让忠实核验失真）。
    """
    out = []

    def walk(node):
        if isinstance(node, dict):
            pid = node.get('id') or node.get('para_id') or node.get('pid')
            txt = node.get('text') or node.get('content') or node.get('body')
            if isinstance(txt, str) and txt.strip():
                if not want_ids or (pid and str(pid) in want_ids):
                    out.append((str(pid) if pid else '', txt))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(d)
    if not out:
        return ''
    return '\n\n'.join(t for _, t in out)


def narrow_to_objects(src_text, object_ids):
    """把源正文收窄到**请求点名的段落**。

    为什么必须收窄（实测正例误报的根因）：
      C03 T03 只要 P02 的译文，但核验拿整篇 source.txt（含 P01）作基准，
      于是 P01 的数值被算成"交付中缺失"，忠实核验必然 fail。
      同理 C01 T03 只改 P01 首句，交付只含 P01，
      拿整篇比会把 P02 的全部数值算成缺失。
    **这是换基准，不是放宽阈值**：点名段落内的否定/数值仍逐项严格核验。
    """
    if not object_ids or not src_text.strip():
        return src_text, None
    # 形态一：正文里以 P01/P02 行首标号分段（「P01 」与「P01: 」都认）
    blocks = re.split(r'(?m)^(?=P\d{1,3}[\s:：])', src_text)
    picked = []
    for b in blocks:
        m = re.match(r'(P\d{1,3})[\s:：]', b)
        if m and m.group(1) in object_ids:
            picked.append(re.sub(r'^P\d{1,3}[\s:：]*', '', b).strip())
    if picked:
        return '\n\n'.join(picked), 'paragraph_labels'
    # 形态二：空行分段，按序号取（P02 → 第 2 段）
    paras = [p.strip() for p in re.split(r'\n\s*\n', src_text) if p.strip()]
    idx = []
    for pid in object_ids:
        m = re.fullmatch(r'P(\d{1,3})', pid)
        if m:
            n = int(m.group(1))
            if 1 <= n <= len(paras):
                idx.append(n - 1)
    if idx:
        return '\n\n'.join(paras[i] for i in sorted(set(idx))), 'paragraph_index'
    return src_text, None


def load_response(out_dir):
    """取本轮主响应。支持单件与多件（A/B 双用途）。"""
    multi = {}
    for name in sorted(os.listdir(out_dir)):
        m = re.fullmatch(r'response_([A-Za-z0-9]+)\.(txt|md)', name)
        if m:
            multi[m.group(1)] = ei.read_text(os.path.join(out_dir, name))
    if multi:
        return multi, None
    for name in ('response.txt', 'response.md', 'deliverable.txt',
                 'deliverable.md'):
        p = os.path.join(out_dir, name)
        if os.path.isfile(p):
            return {'D1': ei.read_text(p)}, name
    return {}, None


def verify(pkg_path, out_dir):
    with open(pkg_path, encoding='utf-8') as fh:
        pkg = json.load(fh)
    cid = pkg.get('case_id')
    rid = pkg.get('request_id')
    route = pkg.get('route')
    if not route:
        return emit(out_dir, {
            'case_id': cid, 'request_id': rid, 'result': {'text': ''},
            'evidence': [],
            'status': {'code': 'blocked', 'reason': 'no_route_in_package'},
            'uncertainties': [{'code': 'no_route_in_package',
                               'detail': '先跑 prepare_turn.py'}]}, 2)
    responses, single_name = load_response(out_dir)
    if not responses:
        return emit(out_dir, {
            'case_id': cid, 'request_id': rid, 'result': {'text': ''},
            'evidence': [],
            'status': {'code': 'failed', 'reason': 'no_response_input'},
            'uncertainties': [{'code': 'no_response_input',
                               'detail': '未找到 response.txt，先交付本轮主响应'}]}, 1)
    if all(not t.strip() for t in responses.values()):
        return emit(out_dir, {
            'case_id': cid, 'request_id': rid, 'result': {'text': ''},
            'evidence': [],
            'status': {'code': 'failed', 'reason': 'empty_response'},
            'uncertainties': [{'code': 'empty_response',
                               'detail': '本轮主响应为空'}]}, 1)

    src_id, src_path, candidates = pick_source(pkg, route)
    src_text = read_source(src_path)
    issues, checks = [], []
    if not src_text.strip():
        issues.append({'code': 'source_text_unavailable', 'severity': 'warning',
                       'detail': src_id,
                       'note': '源正文抽取为空，忠实核验降级为待复核'})
    # 整轮基准：收窄到请求点名的段落
    base_text, narrow_how = narrow_to_objects(src_text,
                                              route['object']['object_ids'])
    # 研究记录索引：清稿件"该清没清"的材料锚定基准
    ev_index = load_evidence_index(pkg)
    if ev_index is None:
        issues.append({'code': 'evidence_index_unavailable',
                       'severity': 'warning',
                       'detail': '未找到可解析的研究记录材料',
                       'note': '无据退让核验降级为待复核，不替作者裁定'})

    # 逐项核验（多交付件时每项独立判，不用一个全局开关）
    items = route['items']
    for it in items:
        label = it['label']
        text = responses.get(label) or responses.get(it['item_id'])
        if text is None and len(responses) == len(items):
            # **按序位对应**：请求未用 A/B 显式标号时，内部标号是 D1/D2，
            # 而交付文件可能命名为 response_A/response_B。
            # 早先只按标号字面匹配，于是两件都在却报"交付件缺失"
            # （实测 C01 T01 正例误报的根因）。
            keys = sorted(responses)
            pos = items.index(it)
            if pos < len(keys):
                text = responses[keys[pos]]
        if text is None and len(responses) == 1 and len(items) == 1:
            # **单件兜底只在"本轮只要一件"时生效**。
            # 早先条件是 len(responses)==1（不看 items 数），
            # 于是双交付件轮删掉 response_B 后，剩下的唯一响应被
            # 赋给了每一个 item，两件都"找到"了 → R4 缺失完全漏检。
            text = list(responses.values())[0]
        if text is None:
            issues.append({'code': 'R4_deliverable_missing',
                           'attribution': 'R4', 'severity': 'critical',
                           'item_id': it['item_id'],
                           'detail': '本轮要求交付件 %s 未找到对应响应' % label,
                           'fix': '按标号交付 response_%s.txt' % label})
            continue
        # **逐项取源**：同轮不同交付件可能来自不同附件
        i_src_id, i_src_path, _ = pick_source(pkg, route, it)
        i_src_full = read_source(i_src_path)
        i_base, i_how = narrow_to_objects(i_src_full,
                                          route['object']['object_ids'])
        # **授权外原文**：整篇减去授权段落，供越界判据使用
        i_outside = unauthorized_paragraphs(
            i_src_full, route['object']['object_ids'])
        # **版本指纹反查**：独立读所有候选源实物，算判别性数值，
        # 反查交付实际抄自哪一版。**不采信自报的 source_used**。
        # 只在存在多个候选源、且本轮明确指定版本时才有意义。
        fp = {'checked': False}
        obj = route['object']
        if obj['wants_current_attachment'] or obj['wants_initial_source']:
            pool = dict(pkg.get('materials') or {})
            pool.update(pkg.get('turn_attachments') or {})
            srcs = {}
            for name in sorted(pool):
                if re.search(r'evidence|requests', name, re.I):
                    continue
                body = read_source(pool[name])
                if body.strip():
                    # 指纹也收窄到点名段落，避免别的段落数值干扰判别
                    nb, _ = narrow_to_objects(body, obj['object_ids'])
                    srcs[name] = nb
            if len(srcs) >= 2:
                fp = vp.probe(text, srcs, i_src_id)
        # 范围核验用**全文**（判"授权外有没有被动"必须看全文）；
        # 忠实核验用**收窄后的基准**（只要求交付覆盖点名段落）。
        sub = dict(route)
        sub['items'] = [it]
        g = sg.guard(sub, i_base, text,
                     used_source_id=i_src_id,
                     expected_source_id=(i_src_id if not route['object']
                                         ['wants_initial_source'] else None),
                     full_source_text=i_base,
                     evidence_index=ev_index,
                     source_fingerprint=fp,
                     unauthorized_text=i_outside)
        checks.append({'item_id': it['item_id'], 'label': label,
                       'action': it['action'], 'purpose': it['purpose'],
                       'source_used': i_src_id,
                       'baseline_narrowed_by': i_how,
                       'version_fingerprint': fp,
                       'guard': g})
        for i in g['issues']:
            i = dict(i)
            i['item_id'] = it['item_id']
            issues.append(i)

    # 澄清轮：应当只给澄清问句，不应交猜测稿
    if route['needs_clarification']:
        joined = '\n'.join(responses.values())
        has_question = bool(re.search(r'[？?]|请确认|请问|是否|哪一种|哪份',
                                      joined))
        if not has_question:
            issues.append({'code': 'R1_clarification_not_asked',
                           'attribution': 'R1', 'severity': 'major',
                           'detail': route['clarification_reasons'],
                           'note': '本轮对象/用途不能唯一确定，应先澄清',
                           'fix': '给出澄清问句，不要交猜测稿'})

    uncertainties = [{
        'code': 'semantic_judgment_not_programmatic',
        'detail': '译文是否达意、判断是否恰当属语义判断，'
                  '程序只给可定位线索，verdict 保持 null',
        'value': None}]
    if not src_text.strip():
        uncertainties.append({'code': 'source_text_unavailable',
                              'detail': '源正文不可抽取，忠实核验待复核',
                              'value': None})
    # **独立 decision/action/reason 通道不可用时保持 null**（官方明文）
    hard = any(i.get('severity') == 'critical' for i in issues)
    soft = any(i.get('severity') == 'major' for i in issues)
    code = 'success' if not hard and not soft else 'partial'
    res = {
        'case_id': cid, 'request_id': rid,
        'result': {'text': '\n\n'.join(responses[k] for k in sorted(responses)),
                   'deliverables': {k: v for k, v in sorted(responses.items())},
                   'turn_action': route['turn_action'],
                   'scope_kind': route['scope']['scope_kind'],
                   'source_used': src_id,
                   'source_candidates': candidates,
                   'checks': checks},
        'evidence': [{'material_id': src_id, 'source_path': src_path,
                      'supports': '本轮源正文（忠实/范围核验基准）'}] if src_id else [],
        'status': {'code': code,
                   'reason': '' if code == 'success' else ';'.join(
                       sorted({i['code'] for i in issues}))},
        'uncertainties': uncertainties,
        'issues': issues,
        # 官方：没有独立通道时这三个字段保持 null，不代填
        'decision': None, 'action': None, 'reason': None,
        'note': '主响应为当轮自然交付（response*.txt）；'
                '本 JSON 为运行留档，正文不加用户未要的标题或说明',
    }
    pt.write_json(os.path.join(out_dir, 'guard_report.json'),
                  {'issues': issues, 'checks': checks, 'route': route})
    with open(os.path.join(out_dir, 'guard.md'), 'w', encoding='utf-8') as fh:
        for c in checks:
            fh.write(sg.guard_md(c['guard']))
    return emit(out_dir, res, 1 if (hard or soft) else 0)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = pt.parse_opts(argv)
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir')
                              or (pos[0] if pos else pt.discover_out_dir()))
    pkg_path = opts.get('package') or os.path.join(out_dir, 'turn_package.json')
    if not os.path.isfile(pkg_path):
        emit(out_dir, {'case_id': None, 'request_id': None,
                       'result': {'text': ''}, 'evidence': [],
                       'status': {'code': 'blocked',
                                  'reason': 'no_turn_package'},
                       'uncertainties': [{'code': 'no_turn_package',
                                          'detail': '先跑 prepare_turn.py'}]}, 2)
        print('blocked: no_turn_package')
        return 2
    res, rc = verify(pkg_path, out_dir)
    print('status=%s  action=%s  scope=%s  issues=%d  deliverables=%d'
          % (res['status']['code'], res['result'].get('turn_action'),
             res['result'].get('scope_kind'), len(res.get('issues', [])),
             len(res['result'].get('deliverables', {}))))
    print('-> %s/result.json (留档) + guard.md' % out_dir)
    return rc


if __name__ == '__main__':
    sys.exit(main())