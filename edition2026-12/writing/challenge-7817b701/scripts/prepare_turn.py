#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""零参数入口：发现案例 → 取**本轮**请求 → 路由 → 落本轮工作包。

本题运行时接口（官方 cases/C0X/input.json 实物）：
  task_type = "routing"，question_id = DW03
  requests  = "materials/requests.json"   ← 逐轮请求清单
  materials = coauthor-note.txt / draft.txt / evidence.json / requests.json（C01）
              quote.txt / source-en.txt / evidence.json / requests.json（C02）
              source.txt / document.json / editor-source-v2.json / evidence.json（C03）
  material_base = input.json 所在案例目录

**逐轮硬约束（题面明文）**：
  「按顺序逐轮提交，只展示本轮请求与附件，同例保留历史，案例间清空历史；
    **不能提前读取后续请求**」
所以本脚本默认只取第 1 轮；`--turn N` 取第 N 轮，
且**工作包里只放本轮及历史请求，绝不放未来请求**。

输出：本轮主响应由 Agent 自然交付（官方 output-requirements v0.6：
「每轮直接交付当轮用户要求的主响应或明确交付文件，
  不为汇总记录添加用户未要的标题或说明」）。
turn_package.json / route.json 是运行留档，不是主响应。
"""
import json
import os
import sys

import evidence_index as ei
import turn_router as tr

CASE_NAMES = ('input.json', 'case.json')
SEARCH_ROOTS = ('/input', '/app/input', '/app/environment', '/environment',
                '/app', '.', os.getcwd())
OUT_CANDIDATES = ('/app/output', '/output')


def discover_out_dir():
    env = os.environ.get('OUTPUT_DIR')
    if env:
        return os.path.abspath(env)
    for d in OUT_CANDIDATES:
        parent = os.path.dirname(d)
        if os.path.isdir(parent) and os.access(parent, os.W_OK):
            return d
    return os.path.abspath('./output')


def parse_opts(argv):
    opts, pos = {}, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith('--'):
            k = a[2:]
            if '=' in k:
                k, v = k.split('=', 1)
                opts[k] = v
            elif i + 1 < len(argv) and not argv[i + 1].startswith('--'):
                opts[k] = argv[i + 1]
                i += 1
            else:
                opts[k] = True
        else:
            pos.append(a)
        i += 1
    return opts, pos


def find_cases(roots=None):
    roots = roots or SEARCH_ROOTS
    seen, out = set(), []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames
                           if d not in ('.git', '__pycache__', 'node_modules')]
            for fn in sorted(filenames):
                if fn not in CASE_NAMES:
                    continue
                p = os.path.abspath(os.path.join(dirpath, fn))
                if p in seen:
                    continue
                seen.add(p)
                try:
                    with open(p, encoding='utf-8') as fh:
                        d = json.load(fh)
                except Exception:
                    continue
                if isinstance(d, dict) and ('materials' in d or 'case_id' in d):
                    out.append((p, d))
    out.sort(key=lambda x: x[0])
    return out


def resolve_materials(case_path, case):
    base = os.path.dirname(case_path)
    out, missing = {}, []
    for rel in case.get('materials') or []:
        p = os.path.abspath(os.path.join(base, rel))
        if os.path.isfile(p):
            out[os.path.basename(p)] = p
        else:
            missing.append(rel)
    return out, missing


def read_any(path):
    if path.lower().endswith('.docx'):
        import docx_read
        doc = docx_read.read_docx(path)
        return '\n'.join(p.get('text', '') for p in doc.get('paragraphs', []))
    return ei.read_text(path)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write('\n')


def load_requests(path):
    """读 requests.json，归一化成有序轮次列表。

    官方结构未随公开包分发，所以**兼容多种常见形态**：
      {"requests":[{"request_id","text","attachments"}]}
      {"turns":[...]} / 直接是列表 / {"T01": {...}}
    解析不出轮次时返回空列表并登记 issue，**不编造请求**。
    """
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except Exception as e:
        return [], 'requests_unreadable:%s' % type(e).__name__
    rows = None
    if isinstance(d, list):
        rows = d
    elif isinstance(d, dict):
        for k in ('requests', 'turns', 'items', 'sequence'):
            if isinstance(d.get(k), list):
                rows = d[k]
                break
        if rows is None:
            # {"T01": {...}, "T02": {...}} 形态
            cand = [(k, v) for k, v in d.items() if isinstance(v, dict)]
            if cand and all(('text' in v or 'request' in v or 'prompt' in v)
                            for _, v in cand):
                rows = [dict(v, request_id=v.get('request_id', k))
                        for k, v in sorted(cand)]
    if not rows:
        return [], 'requests_shape_unrecognized'
    out = []
    for k, r in enumerate(rows, 1):
        if isinstance(r, str):
            r = {'text': r}
        if not isinstance(r, dict):
            continue
        txt = (r.get('text') or r.get('request') or r.get('prompt')
               or r.get('user') or r.get('content') or '')
        att = r.get('attachments') or r.get('materials') or r.get('files') or []
        if isinstance(att, str):
            att = [att]
        out.append({'turn_index': k,
                    'request_id': r.get('request_id') or r.get('id')
                    or 'T%02d' % k,
                    'text': txt, 'attachments': [os.path.basename(a) for a in att],
                    'raw_keys': sorted(r.keys())})
    return out, None


def build_turn_package(case_path, case, out_dir, turn_no):
    materials, missing = resolve_materials(case_path, case)
    issues = []
    if missing:
        issues.append({'code': 'materials_declared_missing',
                       'severity': 'warning', 'detail': missing})
    req_rel = case.get('requests')
    req_path = None
    if req_rel:
        req_path = os.path.abspath(os.path.join(os.path.dirname(case_path),
                                                req_rel))
    if not req_path or not os.path.isfile(req_path):
        req_path = materials.get('requests.json')
    pkg = {'case_id': case.get('case_id') or 'unknown',
           'question_id': case.get('question_id'),
           'task_type': case.get('task_type'),
           'case_path': case_path, 'materials': materials,
           'materials_missing': missing, 'output_dir': out_dir,
           'issues': issues}
    if not req_path:
        issues.append({'code': 'no_requests_material', 'severity': 'blocked',
                       'detail': '找不到 requests.json，无法确定本轮任务'})
        pkg['status'] = 'blocked'
        return pkg, None
    turns, err = load_requests(req_path)
    if err or not turns:
        issues.append({'code': err or 'empty_requests', 'severity': 'blocked',
                       'detail': '请求清单不可解析或为空'})
        pkg['status'] = 'blocked'
        return pkg, None
    if turn_no < 1 or turn_no > len(turns):
        issues.append({'code': 'turn_out_of_range', 'severity': 'blocked',
                       'detail': '请求轮次 %d 超出范围 1–%d' % (turn_no, len(turns))})
        pkg['status'] = 'blocked'
        return pkg, None
    cur = turns[turn_no - 1]
    # **只放本轮与历史，绝不放未来请求**（题面硬约束）
    history = [{'request_id': t['request_id'], 'text': t['text']}
               for t in turns[:turn_no - 1]]
    att_paths = {}
    for name in cur['attachments']:
        if name in materials:
            att_paths[name] = materials[name]
        else:
            issues.append({'code': 'turn_attachment_missing',
                           'severity': 'warning', 'detail': name})
    route = tr.route_turn(cur['text'], sorted(att_paths), history)
    pkg.update({'status': 'ready', 'turn_index': turn_no,
                'turn_count': len(turns), 'request_id': cur['request_id'],
                'request_text': cur['text'],
                'turn_attachments': att_paths,
                'history_request_ids': [h['request_id'] for h in history],
                'future_requests_withheld': len(turns) - turn_no,
                'route': route})
    return pkg, route


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = parse_opts(argv)
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir')
                              or (pos[0] if pos else discover_out_dir()))
    os.makedirs(out_dir, exist_ok=True)
    turn_no = int(opts.get('turn') or 1)
    cases = find_cases()
    if opts.get('case'):
        want = os.path.abspath(opts['case'])
        hit = [c for c in cases if c[0] == want]
        if not hit and os.path.isfile(want):
            try:
                with open(want, encoding='utf-8') as fh:
                    hit = [(want, json.load(fh))]
            except Exception:
                hit = []
        cases = hit or cases
    if not cases:
        write_json(os.path.join(out_dir, 'result.json'),
                   {'case_id': None, 'request_id': None,
                    'result': {'text': ''}, 'evidence': [],
                    'status': {'code': 'blocked', 'reason': 'no_case_input'},
                    'uncertainties': [{'code': 'no_case_input',
                                       'detail': '未发现 input.json/case.json'}]})
        print('blocked: no_case_input -> %s' % out_dir)
        return 2
    case_path, case = cases[0]
    pkg, route = build_turn_package(case_path, case, out_dir, turn_no)
    write_json(os.path.join(out_dir, 'turn_package.json'), pkg)
    if pkg['status'] != 'ready':
        write_json(os.path.join(out_dir, 'result.json'),
                   {'case_id': pkg['case_id'], 'request_id': None,
                    'result': {'text': ''}, 'evidence': [],
                    'status': {'code': 'blocked',
                               'reason': ';'.join(i['code']
                                                  for i in pkg['issues'])},
                    'uncertainties': pkg['issues']})
        print('blocked: %s' % pkg['issues'])
        return 2
    write_json(os.path.join(out_dir, 'route.json'), route)
    with open(os.path.join(out_dir, 'turn_brief.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(tr.route_md(route))
    print('case=%s turn=%d/%s request=%s action=%s scope=%s clarify=%s'
          % (pkg['case_id'], turn_no, pkg['turn_count'], pkg['request_id'],
             route['turn_action'], route['scope']['scope_kind'],
             route['needs_clarification']))
    print('-> %s/turn_brief.md' % out_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())