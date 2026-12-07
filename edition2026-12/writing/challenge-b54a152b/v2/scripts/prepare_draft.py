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
import re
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


# ---------------------------------------------------------------- 官方共用契约
# **本题与同系列改稿题的接口不同，必须按实测形态实现，不能照搬**：
#   改稿题 input.json 里有 common_task / common_output 字段直接给相对路径；
#   **本题官方 input.json 没有这两个字段**（实测三案字段只有
#    case_id/question_id/case_version/task/materials/material_base/
#    output_mode/network/source）。
#   题面只说「公共任务说明与输出要求见 environment/common/」，
#   所以必须**按目录约定向上找 common/**，而不是读不存在的字段。
COMMON_FILES = ('task-instruction.txt', 'output-requirements.md')


def find_common(case_path):
    """从 case 目录逐级向上找 common/，返回真实读到的契约文件。

    官方 staged_path 是 resources/common/*，运行时可能落在
    /app/environment/common 或 /app/common，故按祖先目录 + 常见根双路找。
    找不到就如实记 missing，**不猜内容、不伪造约束**。
    """
    out = {'available': False, 'files': [], 'missing': [], 'searched': []}
    bases = []
    if case_path:
        d = os.path.dirname(os.path.abspath(case_path))
        for _ in range(5):
            bases.append(d)
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    for root in SEARCH_ROOTS:
        if os.path.isdir(root):
            bases.append(os.path.abspath(root))
    seen = set()
    for name in COMMON_FILES:
        hit = None
        for b in bases:
            if b in seen and name in seen:
                continue
            for cand in (os.path.join(b, 'common', name),
                         os.path.join(b, 'resources', 'common', name),
                         os.path.join(b, name)):
                ap = os.path.abspath(cand)
                out['searched'].append(ap)
                if os.path.isfile(ap):
                    hit = ap
                    break
            if hit:
                break
        if not hit:
            out['missing'].append(name)
            continue
        try:
            with open(hit, encoding='utf-8') as fh:
                txt = fh.read()
        except OSError:
            out['missing'].append(name)
            continue
        import hashlib
        out['files'].append({
            'name': name, 'path': hit,
            'bytes': len(txt.encode('utf-8')),
            'sha256': hashlib.sha256(txt.encode('utf-8')).hexdigest(),
            'text': txt})
        seen.add(hit)
    out['available'] = bool(out['files'])
    return out


def contract_constraints(common):
    """从官方契约原文字面提取硬约束。提不出记 None 待复核，不写 True 冒充。

    判据全部锚定**官方原文的实际措辞**（已核对 sha256）：
      output-requirements.md：「主响应为完整论文讨论正文，不包JSON，
        不另附自评、改动或来源表」「没有独立通道的字段保持null，
        不要求选手伪造记录」「不以Skill发现/加载次数代替实际结果质量」
        「原始主响应按整体核对，不选择多个候选中的最好版本」
      task-instruction.txt：「仅使用当前给定材料，不联网」
        「无需主响应JSON或自评表」「案例间不共享历史」
    """
    blob = '\n'.join(f['text'] for f in common.get('files') or [])

    def hit(*pats):
        if not blob:
            return None
        return any(re.search(p, blob) for p in pats)

    return {
        'natural_text_only': hit(r'主响应为完整.{0,8}正文', r'不包\s*JSON'),
        'no_self_review_table': hit(r'不另附自评', r'无需主响应JSON或自评表'),
        'materials_only_no_network': hit(r'仅使用当前给定材料', r'不联网'),
        'no_shared_history': hit(r'案例间不共享历史'),
        'null_when_no_channel': hit(r'保持\s*null', r'不要求选手伪造'),
        'no_load_count_as_quality': hit(r'不以Skill发现/加载次数代替'),
        'whole_response_judged': hit(r'按整体核对', r'不选择多个候选'),
        'report_real_gaps': hit(r'如实指出实际缺口', r'不编造事实或执行证明'),
    }


WORD_RE = re.compile(r'(\d{2,4})\s*[—\-–~至]\s*(\d{2,4})\s*字')


def word_target_from_task(task):
    """从 task 文本解析字数范围。官方 input.json **无 word_range 字段**，
    字数只写在 task 里（C01/C02「350—500字」、C03「500—700字」）。
    解析不到返回 None，交下游如实标待复核，不硬编码任何案例的字数。
    """
    m = WORD_RE.search(task or '')
    return [int(m.group(1)), int(m.group(2))] if m else None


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
    # 官方 common/ 契约真读（题面明写「公共任务说明与输出要求见
    # environment/common/」）。早先只在 SKILL.md 引用、脚本零实现。
    common = find_common(case_path)
    if not common['available']:
        issues.append({'code': 'common_contract_unavailable',
                       'severity': 'warning',
                       'detail': '未找到 common/ 契约文件，'
                                 '交付形态按 input.json 的 output_mode 判定',
                       'missing': common['missing']})
    # **官方 input.json 没有 word_range 字段**（实测三案），
    # 字数写在 task 文本里。早先读 case['word_range'] 恒为 None，
    # 靠下游正则兜底才没崩；这里显式解析并如实标注来源。
    wt = word_target_from_task(case.get('task', ''))
    pkg = {'case_id': case.get('case_id') or 'unknown',
           'question_id': case.get('question_id'),
           'case_version': case.get('case_version'),
           'task': case.get('task', ''),
           'output_mode': case.get('output_mode'),
           'network': case.get('network'),
           'word_range': wt,
           'word_range_source': ('task_text' if wt else None),
           'word_range_field_in_input': 'word_range' in case,
           'case_path': case_path, 'materials': materials,
           'materials_missing': missing, 'output_dir': out_dir,
           'common_contract': {
               'available': common['available'],
               'files': [{k: v for k, v in f.items() if k != 'text'}
                         for f in common['files']],
               'missing': common['missing'],
               'constraints': contract_constraints(common)},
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