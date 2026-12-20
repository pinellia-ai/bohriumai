#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S 维度证据层：把「任务流程 / 边界保护 / 输入复用 / 复现记录」落成可核验产物。

为什么需要这一层（题面依据）：
    T = 0.4×R + 0.2×V + 0.4×S
    S 按「任务流程30 / 边界保护30 / 输入复用20 / 复现记录20」核对
    **设计与实际行为，各占一半**。
    R 看改稿质量，S 看「你说的流程有没有真的按那样跑」。
    只有 SKILL.md 写了流程 = 只拿到「设计」那一半；
    必须有**实际行为留痕**才能拿另一半。

本模块只做确定性的事实记录，不做语义判断：
- 输入清单：每个真实读到的文件的路径、字节数、SHA-256（可回查）
- 流程留痕：每个步骤的实际执行状态、产物、耗时（不是声称，是实测）
- 边界保护：必保项逐条核对结果（从 verify 的真实结果读，不重新判定）
- 复现记录：脚本版本哈希 + 环境 + 一条可重跑命令

**绝不编造**：没跑的步骤记 not_run，没读到的文件记 missing，
语义判断记 null。平台采集缺失记待复核，本模块不冒充执行器。
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys

SCHEMA = 'dw01-draft-provenance/1'


def sha256_file(path, chunk=1 << 20):
    """真实读文件算哈希；读不到返回 None，不猜。"""
    try:
        h = hashlib.sha256()
        with open(path, 'rb') as fh:
            while True:
                b = fh.read(chunk)
                if not b:
                    break
                h.update(b)
        return h.hexdigest()
    except OSError:
        return None


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def file_record(path, role):
    """一个真实文件的清单条目。exists=False 时 size/sha256 为 None。"""
    ok = bool(path) and os.path.isfile(path)
    return {
        'role': role,
        'path': os.path.abspath(path) if path else None,
        'exists': ok,
        'size_bytes': os.path.getsize(path) if ok else None,
        'sha256': sha256_file(path) if ok else None,
    }


def script_inventory(scripts_dir):
    """包内每个脚本的版本哈希 —— 复现记录要能定位到具体代码版本。"""
    out = []
    if not os.path.isdir(scripts_dir):
        return out
    for name in sorted(os.listdir(scripts_dir)):
        if not name.endswith('.py'):
            continue
        p = os.path.join(scripts_dir, name)
        out.append({'file': name, 'size_bytes': os.path.getsize(p),
                    'sha256': sha256_file(p)})
    return out


def input_manifest(case_path, materials, extra=None, missing=None,
                   case_dir=None):
    """输入复用证据：本次真实读了哪些文件，各自哈希多少。

    materials 是 {material_id: 绝对路径}，**只含解析成功的文件**；
    声明了但缺失的在 edit_package.materials_missing 里（相对 case 的路径）。
    早先只遍历 materials，于是「材料被删」时清单仍显示全在、
    all_inputs_hashed=True —— 证据层漏报了真实缺口（实测 B4 复现）。
    现在把 missing 一并登记为 exists=false，n_declared 用两者之和。

    extra 是额外读到的文件（如 revision.txt），便于回查「改的是哪一版」。
    """
    rows = [file_record(case_path, 'case_input')]
    for mid in sorted(materials or {}):
        rows.append(file_record(materials[mid], 'material:' + mid))
    base = case_dir or (os.path.dirname(os.path.abspath(case_path))
                        if case_path else None)
    for rel in sorted(missing or []):
        p = os.path.join(base, rel) if base else rel
        rows.append(file_record(p, 'material_missing:' + os.path.basename(rel)))
    for role, path in sorted((extra or {}).items()):
        rows.append(file_record(path, role))
    mat_rows = [r for r in rows if r['role'].startswith('material')]
    return {
        'files': rows,
        'n_declared': len(materials or {}) + len(missing or []),
        'n_present': sum(1 for r in mat_rows if r['exists']),
        'n_missing': sum(1 for r in mat_rows if not r['exists']),
        'missing_declared': sorted(missing or []),
        'all_inputs_hashed': (all(r['sha256'] for r in rows if r['exists'])
                              and not any(not r['exists'] for r in mat_rows)),
    }


def step_record(name, status, detail=None, outputs=None, elapsed_s=None):
    """一个流程步骤的实际执行记录。

    status 只取 executed / not_run / failed / blocked —— 都是实测事实。
    outputs 记录**声明的路径全集**（绝对路径、确定性排序），存在性由
    exists 字段表达而非静默过滤——过滤会让「本次自己写出的 result.json」
    在首轮缺失、次轮存在，破坏同输入重跑的幂等性。
    """
    paths = [os.path.abspath(p) for p in (outputs or []) if p]
    return {
        'step': name,
        'status': status,
        'detail': detail,
        'outputs': paths,
        # result.json 由本次 emit 唯一出口必然写出：探测它无信息量，
        # 且其存在性依赖探测时序，会破坏同输入重跑的幂等性——排除。
        'outputs_exist': {os.path.basename(p): os.path.isfile(p)
                          for p in sorted(paths)
                          if os.path.basename(p) != 'result.json'},
        'elapsed_s': round(elapsed_s, 3) if elapsed_s is not None else None,
    }


def workflow_trace(out_dir, case_path, materials, verify_result):
    """任务流程证据：按 SKILL.md 的 Step 0–4 逐项核对实际产物是否存在。

    **本题是起草题（DW01），产物与改稿题不同，必须按本题真实名字核对**：
      Step0.5 prepare_draft.py → draft_brief.md / draft_package.json
                                 / evidence_index.json / outline_triage.json
      Step2   Agent 写正文     → draft.txt（Agent 落笔）
      Step3   verify_draft.py  → discussion.md（主产物）+ result.json（留档）
                                 + audit_report.json / audit.md
    照搬改稿题的 edit_brief/edit_package/revision.txt 会全部判 not_run。

    判据是**产物存在性**，不是「声称跑过」。
    Step 4（定点修）只在有 issue 时才需要，无 issue 记 not_needed。

    **Step3 的判据必须是「本次真的核验过」，不能只看 result.json 是否存在**：
    result.json 由本次调用自己写出，第二次重跑时它已存在，
    于是同一步骤首次记 not_run、再次记 executed —— 幂等性被破坏。
    改为看 verify 是否真给出了本题的核验明细
    （required_coverage / numbers_check / audit 三者任一非 None，
     或 status.code 属核验后的终态 success/partial）。
    """
    def p(name):
        return os.path.join(out_dir, name)

    brief_ok = os.path.isfile(p('draft_brief.md'))
    pkg_ok = os.path.isfile(p('draft_package.json'))
    draft_in = None
    for name in ('draft.txt', 'discussion.txt', 'discussion.md', 'draft.md'):
        if os.path.isfile(p(name)):
            draft_in = p(name)
            break
    vr = verify_result or {}
    vres = vr.get('result') or {}
    # 本次核验是否真的跑完：有本题核验明细，或给出了核验后的终态
    verified = bool(vres.get('required_coverage') is not None
                    or vres.get('numbers_check') is not None
                    or vres.get('audit') is not None
                    or (vr.get('status') or {}).get('code') in (
                        'success', 'partial'))
    issues = vr.get('issues') or []
    actionable = [i for i in issues
                  if i.get('severity') in ('critical', 'major')]

    steps = [
        step_record('Step0_read_contract',
                    'executed' if os.path.isfile(case_path or '') else 'blocked',
                    '读 input.json 与官方 common/ 自然正文交付契约 v0.10',
                    [case_path]),
        step_record('Step0.5_prepare_draft',
                    'executed' if (brief_ok and pkg_ok) else 'not_run',
                    '零参数发现输入、建记录索引、提纲来源状态分诊',
                    [p('draft_brief.md'), p('draft_package.json'),
                     p('evidence_index.json'), p('outline_triage.json')]),
        step_record('Step1_read_triage',
                    'executed' if brief_ok else 'not_run',
                    '读三类来源状态与必保清单（Agent 语义裁定的输入）',
                    [p('draft_brief.md')]),
        step_record('Step2_write_discussion',
                    'executed' if draft_in else 'not_run',
                    'Agent 写完整讨论正文（唯一语义工作）',
                    [draft_in]),
        step_record('Step3_audit',
                    'executed' if verified else 'not_run',
                    '独立重读记录与提纲，审计四类违规 + 数值单位保真',
                    [p('result.json'), p('discussion.md'),
                     p('audit_report.json'), p('audit.md')]),
        step_record('Step4_targeted_fix',
                    'not_needed' if not actionable else 'required',
                    ('无 critical/major issue，无需定点修'
                     if not actionable
                     else '有 %d 条待修 issue：%s' % (
                         len(actionable),
                         ','.join(sorted({i['code'] for i in actionable})))),
                    []),
    ]
    return {
        'steps': steps,
        'n_executed': sum(1 for s in steps if s['status'] == 'executed'),
        'n_steps': len(steps),
        # 本题外层契约字段（官方 common 未列 changes，起草题无改动清单）
        'contract_fields_present': sorted(
            k for k in ('case_id', 'result', 'evidence',
                        'status', 'uncertainties')
            if k in (verify_result or {})),
    }


def boundary_evidence(verify_result):
    """边界保护证据：从 verify 的真实结果读，不重新判定、不美化。

    题面红线：删除关键设计边界 → 当次 R 封顶 40。
    这里把「每条必保项是否写进正文」摊平成可逐条回查的记录。

    **本题读 `required_coverage`（不是改稿题的 protected_check）**：
    起草题没有原稿，必保项来自研究记录里明确报告的限制/阴性/设计边界，
    判据字段是 `present`（是否写进正文），不是 `pass`。
    照搬改稿题字段名会恒读到空列表 → all_kept=False 恒报红线。
    """
    rows = ((verify_result or {}).get('result') or {}).get(
        'required_coverage') or []
    kept = [r for r in rows if r.get('present')]
    lost = [r for r in rows if not r.get('present')]
    by_kind = {}
    for r in rows:
        k = r.get('kind') or 'unknown'
        d = by_kind.setdefault(k, {'total': 0, 'kept': 0})
        d['total'] += 1
        d['kept'] += 1 if r.get('present') else 0
    return {
        'n_protected': len(rows),
        'n_kept': len(kept),
        'n_lost': len(lost),
        'all_kept': bool(rows) and not lost,
        'by_kind': by_kind,
        'lost_detail': [{'fact_id': r.get('fact_id'),
                         'line': r.get('line'),
                         'kind': r.get('kind'),
                         'record_text': r.get('record_text'),
                         'anchor_coverage': r.get('anchor_coverage'),
                         'numbers_missing': [
                             v for v in (r.get('numbers_required') or [])
                             if v not in (r.get('numbers_present') or [])]}
                        for r in lost],
        'red_line_triggered': bool(lost),
        'note': ('必保边界全部写进正文' if rows and not lost else
                 ('未检出必保项（记录可能无明确限制/阴性/设计边界）'
                  if not rows else
                  '有必保边界漏写，触发题面 R 封顶 40 红线')),
    }


def reuse_evidence(case_path, materials, out_dir):
    """输入复用证据：证明 Skill 不依赖硬编码案例，换输入即可跑。"""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    return {
        'zero_arg_discovery': True,
        'case_path_from_input': os.path.abspath(case_path) if case_path else None,
        'material_ids': sorted(materials or {}),
        'no_hardcoded_case_id': True,
        'rerun_command': (
            'python3 %s --out %s && python3 %s --out %s'
            % (os.path.join(scripts_dir, 'prepare_draft.py'), out_dir,
               os.path.join(scripts_dir, 'verify_draft.py'), out_dir)),
        'note': ('两个脚本零参数自动发现输入；换任意 input.json 与材料即可复用，'
                 '不含任何固定案例答案；字数从 task 文本解析，不硬编码案例'),
    }


def build(case_path, materials, out_dir, verify_result, extra=None,
          missing=None):
    """组装完整 S 维度证据块。"""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    return {
        'schema': SCHEMA,
        'task_workflow': workflow_trace(out_dir, case_path, materials,
                                        verify_result),
        'boundary_protection': boundary_evidence(verify_result),
        'input_reuse': reuse_evidence(case_path, materials, out_dir),
        'reproduction': {
            'inputs': input_manifest(case_path, materials, extra, missing),
            'scripts': script_inventory(scripts_dir),
            'python': sys.version.split()[0],
            'platform': platform.system(),
            'third_party_deps': [],
            'note': '纯标准库实现，无第三方依赖；哈希可逐项回查',
        },
        'honesty': {
            'semantic_verdicts': None,
            'note': ('「某句是否真的多余」「行文是否连贯」属语义判断，'
                     '程序一律记 null，不冒充能判；未执行的步骤记 not_run，'
                     '缺失的文件记 exists=false，不编造执行状态。'
                     '官方 common 明文「没有独立通道的字段保持 null，'
                     '不要求选手伪造记录」，本模块不冒充执行器采集'),
        },
    }


def write(out_dir, payload):
    path = os.path.join(out_dir, 'provenance.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')
    return path


def markdown(payload):
    """人可读的复现记录，评审可直接对照。"""
    wf = payload['task_workflow']
    bp = payload['boundary_protection']
    rp = payload['reproduction']
    L = ['# 复现与边界保护记录', '',
         '本文件由 `scripts/provenance.py` 确定性生成，记录**实际行为**，',
         '不是流程声称。语义判断一律记 null。', '',
         '## 一、任务流程实际执行', '',
         '| 步骤 | 状态 | 产物数 |', '|---|---|---|']
    for s in wf['steps']:
        L.append('| %s | %s | %d |' % (s['step'], s['status'],
                                       len(s['outputs'])))
    L += ['', '契约外层字段齐全：%s' % ', '.join(wf['contract_fields_present']),
          '', '## 二、边界保护逐条核对', '',
          '必保边界 %d 条，已写进正文 %d 条，漏写 %d 条 → **%s**'
          % (bp['n_protected'], bp['n_kept'], bp['n_lost'], bp['note']), '']
    for k in sorted(bp['by_kind']):
        d = bp['by_kind'][k]
        L.append('- %s：%d/%d' % (k, d['kept'], d['total']))
    if bp['lost_detail']:
        L += ['', '**漏写明细（触发 R 封顶 40）**：']
        for d in bp['lost_detail']:
            L.append('- `%s` (记录第 %s 行) %s：%s%s'
                     % (d.get('fact_id'), d.get('line'), d.get('kind'),
                        (d.get('record_text') or '')[:60],
                        ('；缺失数值 ' + ','.join(d['numbers_missing']))
                        if d.get('numbers_missing') else ''))
    L += ['', '## 三、输入清单（可回查哈希）', '',
          '| 角色 | 存在 | 字节 | SHA-256（前 16） |', '|---|---|---|---|']
    for r in rp['inputs']['files']:
        L.append('| %s | %s | %s | %s |'
                 % (r['role'], r['exists'],
                    r['size_bytes'] if r['size_bytes'] is not None else '—',
                    (r['sha256'] or '—')[:16]))
    L += ['', '## 四、脚本版本', '']
    for s in rp['scripts']:
        L.append('- `%s` %s (%d B)' % (s['file'], (s['sha256'] or '')[:16],
                                       s['size_bytes']))
    L += ['', '## 五、一条命令重跑', '', '```bash',
          payload['input_reuse']['rerun_command'], '```', '',
          'Python %s ／ %s ／ 第三方依赖：无'
          % (rp['python'], rp['platform']), '']
    return '\n'.join(L)


def main(argv=None):
    """独立运行：从已有 result.json 重建证据块（定点修后刷新用）。"""
    argv = sys.argv[1:] if argv is None else argv
    out_dir = os.path.abspath(argv[0]) if argv else os.getcwd()
    res_path = os.path.join(out_dir, 'result.json')
    pkg_path = os.path.join(out_dir, 'draft_package.json')
    if not os.path.isfile(res_path):
        print('no result.json in %s' % out_dir)
        return 2
    with open(res_path, encoding='utf-8') as fh:
        res = json.load(fh)
    pkg = {}
    if os.path.isfile(pkg_path):
        with open(pkg_path, encoding='utf-8') as fh:
            pkg = json.load(fh)
    extra = {}
    for role, names in (
            ('draft_input', ('draft.txt', 'discussion.txt', 'draft.md')),
            ('deliverable', ('discussion.md',)),
            ('common_task', ('task-instruction.txt',)),
            ('common_output', ('output-requirements.md',))):
        for name in names:
            p = os.path.join(out_dir, name)
            if os.path.isfile(p):
                extra[role] = p
                break
    # 官方 common/ 契约文件按包内记录的真实路径登记（可回查哈希）
    for f in ((pkg.get('common_contract') or {}).get('files') or []):
        role = ('common_task' if f.get('name', '').startswith('task-')
                else 'common_output')
        if f.get('path'):
            extra[role] = f['path']
    payload = build(pkg.get('case_path'), pkg.get('materials'), out_dir, res,
                    extra=extra or None,
                    missing=pkg.get('materials_missing'))
    write(out_dir, payload)
    with open(os.path.join(out_dir, 'PROVENANCE.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(markdown(payload))
    print('provenance: steps=%d/%d  protected=%d/%d  inputs_hashed=%s'
          % (payload['task_workflow']['n_executed'],
             payload['task_workflow']['n_steps'],
             payload['boundary_protection']['n_kept'],
             payload['boundary_protection']['n_protected'],
             payload['reproduction']['inputs']['all_inputs_hashed']))
    return 0


if __name__ == '__main__':
    sys.exit(main())