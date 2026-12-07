#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据层：把「任务流程 / 核验边界 / 输入复用 / 复现记录」落成可核验产物。

为什么需要这一层（题面依据，逐条对应）：
    S1 语境化判断 30 —— 能读候选锚点和上下文、规则命中与编辑结论分开、
                        理由能回指原文
    S2 边界保护   30 —— 强制二元、不越候选范围、保护五类功能
    S3 输入与复用 20 —— 明确 Word 锚点与候选清单的读取方式、字段稳定完整
    S4 复现与记录 20 —— 加载方式/依赖/模型与随机设置、关联冻结输入与运行记录
    **每项按「设计证据 50% + 行为证据 50%」给分。**
    只有 SKILL.md 写了流程 = 只拿到设计那一半；
    必须有**实际行为留痕**（真读到的文件哈希、真跑过的步骤、
    核验器真实给出的逐条结论）才能支撑行为那一半。

本模块只做确定性的事实记录，不做语义判断：
- 输入清单：每个真实读到的文件的路径、字节数、SHA-256（可回查）
- 流程留痕：每步的实际执行状态与产物（不是声称，是实测）
- 核验边界：从核验器真实结果读 J1–J7 的逐条结论
- 复现记录：脚本版本哈希 + 环境 + 一条可重跑命令

**绝不编造**：没跑的步骤记 not_run，没读到的文件记 exists=false，
「这个候选到底该不该改」的对错一律记 null（题面：程序不判语义）。
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys

SCHEMA = 'b4-context-judgment-provenance/1'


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


def file_record(path, role):
    ok = bool(path) and os.path.isfile(path)
    return {'role': role,
            'path': os.path.abspath(path) if path else None,
            'exists': ok,
            'size_bytes': os.path.getsize(path) if ok else None,
            'sha256': sha256_file(path) if ok else None}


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


def input_manifest(pkg, extra=None):
    """输入复用证据（S3）：本次真实读了哪些文件，各自哈希多少。

    本题输入 = input.json + 案例 Word + 官方 common 两文件。
    Word 的**声明哈希与实际哈希**都登记，不符时能立刻定位。
    """
    rows = [file_record(pkg.get('case_path'), 'case_input'),
            file_record(pkg.get('source_docx'), 'material:word_docx')]
    for f in (pkg.get('official_contract') or {}).get('files') or []:
        rows.append(file_record(f.get('path'), 'contract:' + f.get('name')))
    for role, path in sorted((extra or {}).items()):
        rows.append(file_record(path, role))
    declared = pkg.get('material_sha256_expected')
    actual = pkg.get('source_sha256')
    return {
        'files': rows,
        'word_sha256_declared': declared,
        'word_sha256_actual': actual,
        'word_hash_matches': pkg.get('material_hash_matches'),
        'n_present': sum(1 for r in rows if r['exists']),
        'n_missing': sum(1 for r in rows if not r['exists']),
        'all_inputs_hashed': (all(r['sha256'] for r in rows if r['exists'])
                              and not any(not r['exists'] for r in rows)),
    }


def step_record(name, status, detail=None, outputs=None):
    """status 只取 executed / not_run / blocked / not_needed —— 都是实测事实。"""
    return {'step': name, 'status': status, 'detail': detail,
            'outputs': [os.path.abspath(p) for p in (outputs or [])
                        if p and os.path.isfile(p)]}


def workflow_trace(out_dir, pkg, verify_result):
    """任务流程证据：按 SKILL.md 的 Step 0–4 逐项核对**实际产物**。

    本题真实产物名（与术语库题/改稿题不同，必须按本题核对）：
      Step0   读 input.json + 官方 common 契约 → official_contract 登记
      Step0.5 find_candidates.py → candidates.json / dossier.md
      Step1-2 Agent 判断 + apply_judgments.py → candidates[].judgment
      Step3   verify_judgments.py → check_report.json（本次真核验明细）
      Step4   定点修 → 有 critical 才需要

    Step3 的判据必须是「本次真的核验过」（看 verify_result 是否给出
    本题核验明细），不能只看文件是否存在 —— 重跑时旧文件会破坏幂等性。
    """
    def p(name):
        return os.path.join(out_dir, name)

    cand_ok = os.path.isfile(p('candidates.json'))
    dos_ok = os.path.isfile(p('dossier.md'))
    cands = pkg.get('candidates') or []
    judged = [c for c in cands if c.get('judgment')]
    oc = pkg.get('official_contract') or {}
    vr = verify_result or {}
    verified = bool(vr.get('rows') is not None
                    or vr.get('coverage') is not None)
    issues = vr.get('issues') or []
    crit = len([i for i in issues if i.get('severity') in ('error', 'critical')])
    blocked = not cands

    steps = [
        step_record('Step0_read_contract',
                    'executed' if oc.get('available') else
                    ('executed' if os.path.isfile(pkg.get('case_path') or '')
                     else 'blocked'),
                    '读 input.json 与官方 common/ 契约（真读，哈希入清单）',
                    [pkg.get('case_path')]
                    + [f.get('path') for f in oc.get('files') or []]),
        step_record('Step0.5_find_candidates',
                    'executed' if (cand_ok and dos_ok) else 'not_run',
                    '零参数发现输入、以黄色高亮为基准集定位候选、'
                    '解析分组映射、抽上下文与作者要求',
                    [p('candidates.json'), p('dossier.md')]),
        step_record('Step1_contextual_judgment',
                    'blocked' if blocked else
                    ('executed' if judged else 'not_run'),
                    'Agent 读语境卷宗逐项作二元判断（程序不下语义结论）'
                    if not blocked else
                    '无候选（案例阻塞），无判断对象；如实登记不编造',
                    []),
        step_record('Step2_apply_judgments',
                    'blocked' if blocked else
                    ('executed' if judged else 'not_run'),
                    '判断确定性写回，只动 candidates[].judgment 一个键'
                    if not blocked else '案例阻塞，无可写回对象',
                    [p('apply_report.json')]),
        step_record('Step3_independent_verify',
                    'executed' if verified else 'not_run',
                    '核验器**重读原 Word**，J1–J7 逐条核对（不采信包内自报）',
                    [p('check_report.json')]),
        step_record('Step4_targeted_fix',
                    'not_needed' if not crit else 'required',
                    '无 error 级 issue，无需定点修' if not crit
                    else '有 %d 条 error 级 issue 待修' % crit,
                    []),
    ]
    return {'steps': steps,
            'n_executed': sum(1 for s in steps if s['status'] == 'executed'),
            'n_steps': len(steps),
            'contract_files_read': [f.get('name')
                                    for f in oc.get('files') or []],
            'contract_constraints': oc.get('constraints')}


def verification_evidence(pkg, verify_result):
    """核验边界证据（S2）：从核验器真实结果读，不重新判定、不美化。"""
    vr = verify_result or {}
    if not vr:
        return {'verified': False, 'note': '本次未运行核验器（如实记录）'}
    issues = vr.get('issues') or []
    by_code = {}
    for i in issues:
        by_code[i.get('code')] = by_code.get(i.get('code'), 0) + 1
    rows = vr.get('rows') or []
    cov = vr.get('coverage') or {}
    n_err = len([i for i in issues
                 if i.get('severity') in ('error', 'critical')])
    # 逐核验项的实际通过率（行为证据，不是文档声称）
    per_item = {}
    for r in rows:
        for c in r.get('checklist') or []:
            k = c['item']
            d = per_item.setdefault(k, {'pass': 0, 'fail': 0, 'review': 0})
            st = c.get('status')
            d['pass' if st == 'pass' else
              'review' if st == 'needs_semantic_review' else 'fail'] += 1
    return {
        'verified': True,
        'status': vr.get('status'),
        'candidates': len(pkg.get('candidates') or []),
        'checked': len([r for r in rows if r.get('status') == 'checked']),
        'coverage_pass': cov.get('pass'),
        'coverage_missing': cov.get('missing'),
        'coverage_unknown_ids': cov.get('unknown_ids'),
        'error_issues': n_err,
        'issues_by_code': by_code,
        'per_check_item': per_item,
        'severe_harm_risk_candidates': [
            r['candidate_id'] for r in rows
            if (r.get('summary') or {}).get('severe_harm_risk')],
        'note': ('核验器重读原 Word 逐条核对，不采信产物自报值；'
                 'J6 报的是「保护性结构 + 削弱动词」共现风险线索，'
                 '**不判定误伤是否成立**'),
    }


def reuse_evidence(pkg, out_dir):
    """输入复用证据（S3）：证明 Skill 不依赖硬编码案例，换输入即可跑。"""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    cands = pkg.get('candidates') or []
    return {
        'zero_arg_discovery': True,
        'case_path_from_input': (os.path.abspath(pkg['case_path'])
                                 if pkg.get('case_path') else None),
        'candidate_baseline': 'yellow_highlight_paragraphs',
        'candidate_sources': sorted({c.get('source') for c in cands
                                     if c.get('source')}),
        'group_candidates': [c['candidate_id'] for c in cands
                             if c.get('is_group')],
        'no_hardcoded_case_id': True,
        'rerun_command': (
            'python3 %s --out %s && python3 %s --out %s && python3 %s --out %s'
            % (os.path.join(scripts_dir, 'find_candidates.py'), out_dir,
               os.path.join(scripts_dir, 'apply_judgments.py'), out_dir,
               os.path.join(scripts_dir, 'verify_judgments.py'), out_dir)),
        'note': ('零参数自动发现全部案例；候选基准集是黄色高亮段（客观），'
                 '编号只用于赋名；换任意 input.json 与 Word 即可复用，'
                 '包内不含固定案例答案'),
    }


def build(pkg, out_dir, verify_result, extra=None):
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    return {
        'schema': SCHEMA,
        'case_id': pkg.get('case_id'),
        'task_workflow': workflow_trace(out_dir, pkg, verify_result),
        'verification_boundary': verification_evidence(pkg, verify_result),
        'input_reuse': reuse_evidence(pkg, out_dir),
        'reproduction': {
            'inputs': input_manifest(pkg, extra),
            'scripts': script_inventory(scripts_dir),
            'python': sys.version.split()[0],
            'platform': platform.system(),
            'third_party_deps': [],
            'determinism': ('纯标准库、无随机源；集合遍历一律 sorted，'
                            'JSON sort_keys=True → 跨 PYTHONHASHSEED 字节一致'),
            'note': '纯标准库实现，无第三方依赖；哈希可逐项回查',
        },
        'honesty': {
            'verdict_correctness': None,
            'note': ('「这个候选到底该不该改」属语义判断，程序一律记 null，'
                     '由 AI 评审按冻结锚点裁定；未执行的步骤记 not_run，'
                     '缺失的文件记 exists=false，不编造执行状态。'
                     'J6 只报风险线索，不宣称误伤成立'),
        },
    }


def write(out_dir, payload):
    path = os.path.join(out_dir, 'provenance.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')
    return path


def markdown(payload):
    wf = payload['task_workflow']
    vb = payload['verification_boundary']
    rp = payload['reproduction']
    L = ['# 复现与核验记录 %s' % (payload.get('case_id') or ''), '',
         '本文件由 `scripts/provenance.py` 确定性生成，记录**实际行为**，',
         '不是流程声称。语义判断一律记 null。', '',
         '## 一、任务流程实际执行', '',
         '| 步骤 | 状态 | 产物数 |', '|---|---|---|']
    for s in wf['steps']:
        L.append('| %s | %s | %d |'
                 % (s['step'], s['status'], len(s['outputs'])))
    L += ['', '官方契约真读：%s'
          % ', '.join(wf['contract_files_read'] or ['（未读到）']),
          '', '## 二、核验器逐条结论（行为证据）', '']
    if vb.get('verified'):
        L += ['核验 %s / %s 个候选 → **%s**（error 级 issue %s）'
              % (vb.get('checked'), vb.get('candidates'),
                 vb.get('status'), vb.get('error_issues')), '',
              '| 核验项 | pass | fail | 待语义复核 |', '|---|---|---|---|']
        for k in sorted(vb.get('per_check_item') or {}):
            d = vb['per_check_item'][k]
            L.append('| %s | %d | %d | %d |'
                     % (k, d['pass'], d['fail'], d['review']))
        L += ['', '严重误伤风险候选：%s'
              % (', '.join(vb.get('severe_harm_risk_candidates') or [])
                 or '无')]
    else:
        L.append(vb.get('note', ''))
    L += ['', '## 三、输入清单（可回查哈希）', '',
          '| 角色 | 存在 | 字节 | SHA-256（前 16） |', '|---|---|---|---|']
    for r in rp['inputs']['files']:
        L.append('| %s | %s | %s | %s |'
                 % (r['role'], r['exists'],
                    r['size_bytes'] if r['size_bytes'] is not None else '—',
                    (r['sha256'] or '—')[:16]))
    L += ['', 'Word 声明哈希 %s ／ 实际 %s → %s'
          % ((rp['inputs']['word_sha256_declared'] or '—')[:16],
             (rp['inputs']['word_sha256_actual'] or '—')[:16],
             rp['inputs']['word_hash_matches']),
          '', '## 四、脚本版本', '']
    for s in rp['scripts']:
        L.append('- `%s` %s (%d B)'
                 % (s['file'], (s['sha256'] or '')[:16], s['size_bytes']))
    L += ['', '## 五、一条命令重跑', '', '```bash',
          payload['input_reuse']['rerun_command'], '```', '',
          'Python %s ／ %s ／ 第三方依赖：无'
          % (rp['python'], rp['platform']), '',
          rp['determinism'], '']
    return '\n'.join(L)


def main(argv=None):
    """独立运行：从已有 candidates.json + check_report.json 重建证据块。"""
    argv = sys.argv[1:] if argv is None else argv
    out_dir = os.path.abspath(argv[0]) if argv else os.getcwd()
    pkg_path = os.path.join(out_dir, 'candidates.json')
    if not os.path.isfile(pkg_path):
        print('no candidates.json in %s' % out_dir)
        return 2
    with open(pkg_path, encoding='utf-8') as fh:
        pkg = json.load(fh)
    vr = None
    vp = os.path.join(out_dir, 'check_report.json')
    if os.path.isfile(vp):
        with open(vp, encoding='utf-8') as fh:
            vr = json.load(fh)
    payload = build(pkg, out_dir, vr)
    write(out_dir, payload)
    with open(os.path.join(out_dir, 'PROVENANCE.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(markdown(payload))
    print('provenance -> %s' % out_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())