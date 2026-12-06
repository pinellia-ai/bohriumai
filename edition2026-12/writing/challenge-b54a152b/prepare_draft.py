#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""零参数入口：发现输入 → 建记录索引 → 提纲分诊 → 落起草材料包。

本题运行时接口（官方 cases/C0X/input.json 实物）：
  输入  cases/C0X/input.json + materials/{evidence.json, evidence.md, outline.md}
  输出  output_mode = "natural_text" —— **主响应是完整讨论正文**
  字数  C01/C02 350–500 字，C03 500–700 字（写在 task 里，是编辑目标）

自动发现是硬要求：评测机 stage 路径不完全固定，写死单一路径会让
Skill 在 harness 里根本跑不起来。
"""
import json
import os
import sys

import evidence_index as ei
import outline_triage as ot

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


def pick(materials, *names):
    for n in names:
        if n in materials:
            return materials[n]
    return None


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


def build_package(case_path, case, out_dir):
    materials, missing = resolve_materials(case_path, case)
    ev_path = pick(materials, 'evidence.md', 'evidence.json', 'evidence.txt')
    ol_path = pick(materials, 'outline.md', 'outline.txt', 'outline.json')
    issues = []
    if missing:
        issues.append({'code': 'materials_declared_missing',
                       'severity': 'warning', 'detail': missing})
    if not ev_path:
        issues.append({'code': 'no_evidence_material', 'severity': 'blocked',
                       'detail': '找不到研究记录，无法起草'})
    pkg = {'case_id': case.get('case_id') or 'unknown',
           'question_id': case.get('question_id'),
           'task': case.get('task', ''),
           'output_mode': case.get('output_mode'),
           'word_range': case.get('word_range'),
           'case_path': case_path, 'materials': materials,
           'materials_missing': missing, 'output_dir': out_dir,
           'issues': issues}
    if not ev_path:
        pkg['status'] = 'blocked'
        return pkg, None, None
    ev_text = read_any(ev_path)
    if not ev_text.strip():
        issues.append({'code': 'empty_evidence_material',
                       'severity': 'blocked',
                       'detail': '研究记录为空，无法起草'})
        pkg['status'] = 'blocked'
        return pkg, None, None
    ol_text = read_any(ol_path) if ol_path else ''
    if not ol_text.strip():
        issues.append({'code': 'no_outline_material', 'severity': 'warning',
                       'detail': '未提供讨论提纲，按研究记录直接起草'})
    index = ei.build_index(ev_text, os.path.basename(ev_path))
    tr = ot.triage(ol_text, index)
    pkg.update({'status': 'ready',
                'evidence_material_id': os.path.basename(ev_path),
                'outline_material_id': (os.path.basename(ol_path)
                                        if ol_path else None),
                'evidence_sha256': index['sha256'],
                'triage_counts': tr['counts']})
    return pkg, index, tr


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = parse_opts(argv)
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir')
                              or (pos[0] if pos else discover_out_dir()))
    os.makedirs(out_dir, exist_ok=True)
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
                   {'case_id': None, 'result': {'text': ''}, 'evidence': [],
                    'status': {'code': 'blocked', 'reason': 'no_case_input'},
                    'uncertainties': [{'code': 'no_case_input',
                                       'detail': '未发现 input.json/case.json'}]})
        print('blocked: no_case_input -> %s' % out_dir)
        return 2
    case_path, case = cases[0]
    pkg, index, tr = build_package(case_path, case, out_dir)
    write_json(os.path.join(out_dir, 'draft_package.json'), pkg)
    if pkg['status'] != 'ready':
        write_json(os.path.join(out_dir, 'result.json'),
                   {'case_id': pkg['case_id'], 'result': {'text': ''},
                    'evidence': [],
                    'status': {'code': 'blocked',
                               'reason': ';'.join(i['code']
                                                  for i in pkg['issues'])},
                    'uncertainties': pkg['issues']})
        print('blocked: %s' % pkg['issues'])
        return 2
    write_json(os.path.join(out_dir, 'evidence_index.json'), index)
    write_json(os.path.join(out_dir, 'outline_triage.json'), tr)
    with open(os.path.join(out_dir, 'draft_brief.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(ot.brief_md(tr, index))
    print('case=%s  facts=%d  outline=%s'
          % (pkg['case_id'], index['fact_count'], tr['counts']))
    print('-> %s/draft_brief.md' % out_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())