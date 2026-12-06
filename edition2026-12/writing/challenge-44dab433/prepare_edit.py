#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""零参数入口：发现输入 → 建研究记录索引 → 扫描防御性表达 → 落编辑包。

本题运行时接口（官方 output-contract.md 与题面 Harbor 节约定）：
  输入  /input/case.json 与 /input/materials/{evidence.md, original.txt}
  工作  /app/work
  产物  /app/output/result.json
        {case_id, result:{text}, evidence:[{material_id, supports}],
         changes:[], status:{code, reason}, uncertainties:[]}

**自动发现**是硬要求：评测机把案例材料 stage 到何处不完全固定
（/input、/app/input、environment/cases/C0X、./ 都见过），
写死单一路径会让 Skill 在 harness 里根本跑不起来 —— 那正是 0 分的典型形态。
"""
import json
import os
import re
import sys

import defense_scan as ds
import evidence_index as ei

CASE_NAMES = ('case.json', 'input.json')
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
    """找所有 case.json / input.json。返回 [(path, dict)]，按路径排序。"""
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
    """按 case.materials 相对 case 文件解析。返回 {basename: abspath}。

    **不猜文件名**：只解析 case 里声明的路径；声明缺失时再按目录实物兜底，
    并如实登记 `materials_declared_missing`，不假装读到了不存在的文件。
    """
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
    """读文本材料。docx 走纯标准库解析层，其余按 UTF-8 文本。"""
    if path.lower().endswith('.docx'):
        import docx_read
        doc = docx_read.read_docx(path)
        return '\n'.join(p.get('text', '') for p in doc.get('paragraphs', []))
    return ei.read_text(path)


def build_package(case_path, case, out_dir):
    materials, missing = resolve_materials(case_path, case)
    ev_path = pick(materials, 'evidence.md', 'evidence.json', 'evidence.txt')
    or_path = pick(materials, 'original.txt', 'original.md', 'draft.txt',
                   'original.docx', 'manuscript.txt')
    issues = []
    if missing:
        issues.append({'code': 'materials_declared_missing',
                       'severity': 'warning', 'detail': missing})
    if not ev_path:
        issues.append({'code': 'no_evidence_material', 'severity': 'blocked',
                       'detail': '找不到研究记录，无法判定退让是否有据'})
    if not or_path:
        issues.append({'code': 'no_original_material', 'severity': 'blocked',
                       'detail': '找不到原稿，无法交付修订稿'})

    pkg = {'case_id': case.get('case_id') or 'unknown',
           'question_id': case.get('question_id'),
           'task': case.get('task', ''),
           'case_path': case_path,
           'materials': materials,
           'materials_missing': missing,
           'output_dir': out_dir,
           'issues': issues}
    if not ev_path or not or_path:
        pkg['status'] = 'blocked'
        return pkg, None, None

    ev_text = read_any(ev_path)
    or_text = read_any(or_path)
    # **空材料必须 blocked，不能当正常输入放行**。
    # 文件存在但内容为空时，扫描器会给出 0 句 0 候选，
    # 流程"成功"跑完却没有任何可核验内容 —— 那是虚假成功（实测踩过）。
    if not ev_text.strip():
        issues.append({'code': 'empty_evidence_material',
                       'severity': 'blocked',
                       'detail': '研究记录为空，无法判定任何退让是否有据'})
    if not or_text.strip():
        issues.append({'code': 'empty_original_material',
                       'severity': 'blocked',
                       'detail': '原稿为空，无法交付修订稿'})
    if any(i['severity'] == 'blocked' for i in issues):
        pkg['status'] = 'blocked'
        return pkg, None, None
    index = ei.build_index(ev_text, os.path.basename(ev_path))
    scan = ds.scan(or_text, index)
    pkg.update({
        'status': 'ready',
        'evidence_material_id': os.path.basename(ev_path),
        'original_material_id': os.path.basename(or_path),
        'evidence_sha256': index['sha256'],
        'original_sha256': ei.hashlib.sha256(
            or_text.encode('utf-8')).hexdigest(),
        'original_text': or_text,
        'paragraph_map': scan['paragraph_map'],
        'scan_counts': scan['counts'],
        'protected': scan['protected'],
        'candidates': scan['candidates'],
    })
    return pkg, index, scan


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write('\n')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts, pos = parse_opts(argv)
    # 输出目录三种写法都认，与 apply_revision / verify_revision 保持一致
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir')
                              or (pos[0] if pos else discover_out_dir()))
    os.makedirs(out_dir, exist_ok=True)

    cases = find_cases()
    if opts.get('case'):
        # **显式指定的 case 必须能直接用**，不依赖自动发现是否覆盖该目录。
        # 早先只在 find_cases 结果里过滤，自测材料放在 /tmp 时搜不到，
        # 于是 --case 形同虚设、整条链在第一步就 blocked（实测踩过）。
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
        res = {'case_id': None, 'result': {'text': ''}, 'evidence': [],
               'changes': [], 'status': {'code': 'blocked',
                                         'reason': 'no_case_input'},
               'uncertainties': [{'code': 'no_case_input',
                                  'detail': '未发现 case.json/input.json'}]}
        write_json(os.path.join(out_dir, 'result.json'), res)
        print('blocked: no_case_input -> %s' % out_dir)
        return 2

    case_path, case = cases[0]
    pkg, index, scan = build_package(case_path, case, out_dir)
    write_json(os.path.join(out_dir, 'edit_package.json'), pkg)

    if pkg['status'] != 'ready':
        res = {'case_id': pkg['case_id'], 'result': {'text': ''},
               'evidence': [], 'changes': [],
               'status': {'code': 'blocked',
                          'reason': ';'.join(i['code'] for i in pkg['issues'])},
               'uncertainties': pkg['issues']}
        write_json(os.path.join(out_dir, 'result.json'), res)
        print('blocked: %s -> %s' % (res['status']['reason'], out_dir))
        return 2

    write_json(os.path.join(out_dir, 'evidence_index.json'), index)
    write_json(os.path.join(out_dir, 'defense_scan.json'), scan)
    with open(os.path.join(out_dir, 'edit_brief.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(ds.brief_md(scan, index))
    with open(os.path.join(out_dir, 'original.txt'), 'w',
              encoding='utf-8') as fh:
        fh.write(pkg['original_text'])

    print('case=%s  facts=%d  sentences=%d  candidates=%d  protected=%d'
          % (pkg['case_id'], index['fact_count'], scan['counts']['sentences'],
             scan['counts']['candidates'], scan['counts']['protected']))
    print('-> %s/edit_brief.md' % out_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())