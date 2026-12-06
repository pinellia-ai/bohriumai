#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二步：核验 Agent 填好的改写稿，落**统一契约产物**。

输入：rewrite_package.json（rewrite 字段已填）+ 原 Word（用于范围核验）
输出：/app/output/result.json —— 统一外层字段
      case_id / result / evidence / status / uncertainties
      result 内含**逐段替换稿 + 保真核对表**（题面：不得以外层字段替代这些产物）
      另落 replacements.md（可直接粘贴）、fidelity_checklist.md、verify_report.json

核验分工严格遵守题面第四节：
  程序只报告**可定位的事实**（数字/单位/引文/状态组/否定/锁定串/步骤顺序/范围），
  **不凭命中词判定 AI 味，不把字符串匹配当作语义保真结论**。
  必须理解语境的项目 → 标 needs_semantic_review 并给出可定位线索，不下结论。

退出码：0 全部通过 / 1 有 issue（产物齐全）/ 2 blocked
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import docx_read as D          # noqa: E402
import fidelity_check as F     # noqa: E402

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')
INPUT_ROOTS = ('/input', '/app/input', '/app', '.')
SKIP_DIRS = ('__pycache__', '.git', 'node_modules', '_seed1', '_seed999',
             'selftest')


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


def find_package(explicit=None, out_dir=None):
    """定位编辑包。

    **只在输入根与本次输出目录里找**，不做无边界的 './output' './out' 兜底：
    那会捡到上一次运行留下的、与本轮无关的包，于是"没有输入"被误判成
    "有输入但全部缺改写"（实测踩过的坑：应 blocked 却报 failed）。
    """
    if explicit and os.path.isfile(explicit):
        return os.path.abspath(explicit)
    # **只认本次输出目录**（含其直接子目录），不扫 '.' 整棵树：
    # 扫当前目录会把其他工作区刚生成的包捡进来，
    # 于是"本轮没有输入"被误判成"有输入但缺改写"（实测 rc=1 而非 2）。
    # 编辑包是本 Skill 上一步的产物，天然属于本次输出目录。
    roots = [out_dir] if out_dir else []
    seen = set()
    for root in roots:
        if not os.path.isdir(root) or os.path.abspath(root) in seen:
            continue
        seen.add(os.path.abspath(root))
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(x for x in dn if x not in SKIP_DIRS)
            if dp.count(os.sep) - root.count(os.sep) > 4:
                dn[:] = []
                continue
            for f in sorted(fn):
                if f == 'rewrite_package.json':
                    return os.path.abspath(os.path.join(dp, f))
    return None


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


def strip_id(text, tid):
    """去掉改写稿开头可能重复的编号前缀（原文已带编号，避免粘贴后重复）。

    只剥**与本目标一致**的编号；不一致的编号说明改错了对象，保留并报错。
    """
    t = (text or '').strip()
    m = re.match(r'^(E\d{2})[\s:：.、-]*', t)
    if m and m.group(1) == tid:
        return t[m.end():].strip(), True
    return t, False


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
    # 与 extract_targets.py / apply_rewrites.py 接口保持一致：
    # --out / --out-dir / 位置参数都认（接口不一致会让链在评测机上断掉）。
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir') or
                              (pos[1] if len(pos) > 1 else discover_out_dir()))
    pkg_path = find_package(opts.get('package') or (pos[0] if pos else None),
                            out_dir)
    os.makedirs(out_dir, exist_ok=True)
    if not pkg_path:
        return blocked(out_dir, 'no_rewrite_package',
                       '未找到 rewrite_package.json。请先运行 extract_targets.py。')
    try:
        pkg = json.load(open(pkg_path, encoding='utf-8'))
    except Exception as e:
        return blocked(out_dir, 'package_unreadable', str(e)[:200],
                       {'package_path': pkg_path})

    targets = pkg.get('targets') or []
    if not targets:
        return blocked(out_dir, 'no_targets_in_package',
                       '编辑包里没有目标段落', {'case_id': pkg.get('case_id')})

    # 原 Word 独立重读（不采信包里记的原文，防止包被篡改后自证）
    doc = None
    src = pkg.get('source_docx')
    if opts.get('docx'):
        src = os.path.abspath(opts['docx'])
    if src and os.path.isfile(src):
        try:
            doc = D.read_docx(src)
        except Exception:
            doc = None

    issues, rows, replacements = [], [], []
    pending_review = []
    for t in targets:
        tid = t['target_id']
        orig_pkg = t.get('original_text') or ''
        # **以原 Word 的真实段落为准**；包里的原文只作对照
        orig = orig_pkg
        if doc is not None and t.get('para_indices'):
            real = '\n'.join(doc['paragraphs'][i]['text']
                             for i in t['para_indices']
                             if i < len(doc['paragraphs']))
            if real and real != orig_pkg:
                issues.append({'code': 'package_original_mismatch',
                               'severity': 'error', 'target': tid,
                               'detail': '编辑包记的原文与 Word 实际段落不符；'
                                         '以 Word 为准核验'})
                orig = real
        rw = t.get('rewrite')
        if not rw or not str(rw).strip():
            pending_review.append({'target': tid, 'reason': 'rewrite_missing'})
            issues.append({'code': 'rewrite_missing', 'severity': 'error',
                           'target': tid,
                           'detail': '该目标未提供改写稿；按题面缺失项计 0 分，'
                                     '如实登记不编造'})
            rows.append({'target_id': tid, 'original': orig, 'rewrite': None,
                         'status': 'missing', 'checklist': []})
            continue
        body, had_id = strip_id(str(rw), tid)
        # 编号前缀保持一致：原文带编号则替换稿也带（可直接粘贴）
        drop_in = ('%s %s' % (tid, body)) if re.match(r'^%s\b' % tid, orig) \
            else body
        locked = (t.get('locked') or {}).get('explicit', []) + \
            (t.get('locked') or {}).get('auto_numbers_citations', [])
        # 自动锁定串里含引文 token 的尾括号差异由 F2 身份比对处理，
        # F6 只锁**作者显式声明**的串 + 原文中真实存在的数值 token
        locked_effective = [s for s in locked if s in orig]
        tbl = F.fidelity_table(orig, drop_in, tid, locked_effective)
        tbl['rewrite_status'] = 'verified'
        tbl['id_prefix_normalized'] = had_id
        rows.append(tbl)
        replacements.append({'target_id': tid, 'para_indices': t['para_indices'],
                             'drop_in_text': drop_in,
                             'original_text': orig})
        s = tbl['summary']
        if s['critical']:
            issues.append({'code': 'major_fidelity_error', 'severity': 'error',
                           'target': tid, 'checks': s['critical'],
                           'detail': '触发题面重大保真错误规则：R1=0 且 '
                                     'R=min(40, R2+R3+R4)'})
        if s['major']:
            issues.append({'code': 'fidelity_risk', 'severity': 'warning',
                           'target': tid, 'checks': s['major']})
        if s['needs_semantic_review']:
            pending_review.append({'target': tid, 'checks': s['needs_semantic_review'],
                          'reason': 'needs_semantic_review',
                          'note': '程序只给可定位线索，语义结论需人工/AI 复核'})

    # F7 编辑范围：未编号段落逐字符不变
    scope = None
    if doc is not None:
        tmap = {t['target_id']: t['para_indices'] for t in targets}
        scope = F.f7_scope(doc['paragraphs'],
                           [r['target_id'] for r in replacements], tmap,
                           {r['target_id']: r['drop_in_text']
                            for r in replacements})
        if not scope['pass']:
            issues.append({'code': 'edit_scope_violation', 'severity': 'error',
                           'detail': scope['violations']})

    n_verified = len([r for r in rows if r.get('rewrite_status') == 'verified'])
    n_clean = len([r for r in rows
                   if r.get('summary') and not r['summary']['critical']
                   and not r['summary']['major']])
    major_err = [r['target_id'] for r in rows
                 if r.get('summary') and r['summary']['major_error_triggered']]

    status = 'success' if (n_verified == len(targets) and not issues) else (
        'partial' if n_verified else 'failed')

    res = {
        'case_id': pkg.get('case_id'),
        'status': status,
        'result': {
            'stage': 'verified',
            'target_count': len(targets),
            'verified_count': n_verified,
            'clean_count': n_clean,
            # 题面硬要求：逐段替换稿 + 保真核对表，不能被外层字段替代
            'replacements': replacements,
            'fidelity_checklist': rows,
            'edit_scope_check': scope,
            'major_error_targets': major_err,
            'replacements_md_path': os.path.abspath(
                os.path.join(out_dir, 'replacements.md')),
            'checklist_md_path': os.path.abspath(
                os.path.join(out_dir, 'fidelity_checklist.md')),
        },
        'evidence': [
            {'kind': 'source_docx', 'path': src, 'sha256': sha256(src) if src else None,
             'expected_sha256': pkg.get('material_sha256_expected'),
             'reread_independently': doc is not None},
            {'kind': 'package', 'path': pkg_path, 'sha256': sha256(pkg_path)},
            {'kind': 'per_target_checks',
             'detail': {r['target_id']: {c['item']: c['status']
                                         for c in r['checklist']}
                        for r in rows if r.get('checklist')}},
            {'kind': 'target_locations',
             'detail': {t['target_id']: t['para_indices'] for t in targets}},
        ],
        'uncertainties': pending_review + [
            {'kind': 'semantic_judgement_not_programmatic',
             'note': '表达是否真正改善、论断力度是否实质变化、'
                     '解释与已完成研究的区分等需语境判断，'
                     '程序只给可定位线索，不下语义结论'},
            {'kind': 'aesthetic_improvement_verified', 'value': None},
        ],
        'issues': issues,
        'language': pkg.get('language'),
        'output_dir': os.path.abspath(out_dir),
    }
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)

    # 可直接粘贴的替换稿
    lines = ['# 逐段替换稿 %s' % (pkg.get('case_id') or ''), '',
             '共 %d 段，可直接替换原文对应段落。' % len(replacements), '']
    for r in replacements:
        lines += ['## %s（原文段落 %s）' % (r['target_id'], r['para_indices']),
                  '', r['drop_in_text'], '']
    with open(os.path.join(out_dir, 'replacements.md'), 'w',
              encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    # 保真核对表（人读）
    cl = ['# 保真核对表 %s' % (pkg.get('case_id') or ''), '',
          '| 目标 | 核验项 | 状态 | 证据 |', '|---|---|---|---|']
    for r in rows:
        if not r.get('checklist'):
            cl.append('| %s | — | missing | 未提供改写稿 |' % r['target_id'])
            continue
        for c in r['checklist']:
            ev = json.dumps(c['evidence'], ensure_ascii=False)
            if len(ev) > 200:
                ev = ev[:200] + '…'
            cl.append('| %s | %s | %s | %s |'
                      % (r['target_id'], c['item'], c['status'],
                         ev.replace('|', '\\|')))
    cl += ['', '## pending_review项']
    for u in pending_review:
        cl.append('- %s' % json.dumps(u, ensure_ascii=False))
    with open(os.path.join(out_dir, 'fidelity_checklist.md'), 'w',
              encoding='utf-8') as f:
        f.write('\n'.join(cl) + '\n')

    jdump(os.path.join(out_dir, 'verify_report.json'),
          {'status': status, 'issues': issues, 'pending_review': pending_review,
           'scope': scope, 'rows': rows})

    print('VERIFY %s | targets=%d verified=%d clean=%d major_errors=%s'
          % (status, len(targets), n_verified, n_clean, major_err or 'none'))
    print('result -> %s' % res['result_path'])
    return EXIT_OK if not issues else EXIT_ISSUES


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))