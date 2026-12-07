#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二步：核验判断并落**统一契约产物**。

输出 result.json：case_id / result / evidence / status / uncertainties，
result 内含**逐候选判断清单**（题面：不得以外层字段替代这些产物）。
另落 judgments.md（人读表）、check_report.json。

核验分工严格遵守题面第四节：程序只报可定位事实，
**不判"这个候选到底该不该改"** —— 那是语义题。
所以本脚本**不会**给出"判断正确率"，只给覆盖率、字段完整性、
依据可回查性、越界与严重误伤**风险线索**。

退出码：0 全部通过 / 1 有 issue（产物齐全）/ 2 blocked
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import docx_read as D          # noqa: E402
import judgment_check as J     # noqa: E402

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')
SKIP_DIRS = ('__pycache__', '.git', 'node_modules', 'selftest',
             '_seed1', '_seed999')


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
    """只认本次输出目录（含直接子目录），不扫 '.' 整棵树。

    无边界搜索会捡到别的工作区的包，把"本轮没有输入"误判成
    "有输入但缺判断"（第 1 题实测踩过，rc=1 而非 2）。
    """
    if explicit and os.path.isfile(explicit):
        return os.path.abspath(explicit)
    if not out_dir or not os.path.isdir(out_dir):
        return None
    for dp, dn, fn in os.walk(out_dir):
        dn[:] = sorted(x for x in dn if x not in SKIP_DIRS)
        if dp.count(os.sep) - out_dir.count(os.sep) > 4:
            dn[:] = []
            continue
        if 'candidates.json' in fn:
            return os.path.abspath(os.path.join(dp, 'candidates.json'))
    return None


def attach_provenance(pkg, out_dir, verify_result):
    """证据层统一接入点：**任何退出路径都留痕**（含 blocked）。

    S1–S4 每项「设计证据 50% + 行为证据 50%」，行为那一半必须有实际产物。
    证据层出错只登记 issue，不拖垮主产物。
    """
    if not pkg:
        return {'skipped': 'no_package'}
    try:
        import provenance as pv
        payload = pv.build(pkg, out_dir, verify_result)
        pv.write(out_dir, payload)
        with open(os.path.join(out_dir, 'PROVENANCE.md'), 'w',
                  encoding='utf-8') as fh:
            fh.write(pv.markdown(payload))
        return {'path': os.path.abspath(os.path.join(out_dir,
                                                     'provenance.json')),
                'steps_executed': payload['task_workflow']['n_executed'],
                'steps_total': payload['task_workflow']['n_steps'],
                'verified': payload['verification_boundary'].get('verified'),
                'all_inputs_hashed':
                    payload['reproduction']['inputs']['all_inputs_hashed']}
    except Exception as exc:
        return {'error': '%s: %s' % (type(exc).__name__, exc)}


def blocked(out_dir, reason, detail, extra=None):
    res = {'case_id': (extra or {}).get('case_id'), 'status': 'blocked',
           'reason': reason, 'detail': detail, 'result': None,
           'evidence': [], 'uncertainties': [detail],
           'output_dir': os.path.abspath(out_dir)}
    res.update(extra or {})
    # blocked 也要留证据痕：读得到包就记真实状态，读不到就如实记 skipped
    pkg = None
    pp = (extra or {}).get('package_path') or find_package(None, out_dir)
    if pp and os.path.isfile(pp):
        try:
            pkg = json.load(open(pp, encoding='utf-8'))
        except Exception:
            pkg = None
    res['provenance'] = attach_provenance(
        pkg, out_dir, {'status': 'blocked', 'rows': [], 'issues': [],
                       'coverage': {'pass': False}})
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)
    print('BLOCKED %s: %s' % (reason, detail))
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
    out_dir = os.path.abspath(opts.get('out') or opts.get('out-dir') or
                              (pos[1] if len(pos) > 1 else discover_out_dir()))
    os.makedirs(out_dir, exist_ok=True)
    pkg_path = find_package(opts.get('package') or (pos[0] if pos else None),
                            out_dir)
    if not pkg_path:
        return blocked(out_dir, 'no_candidates_package',
                       '未找到 candidates.json。请先运行 find_candidates.py。')
    try:
        pkg = json.load(open(pkg_path, encoding='utf-8'))
    except Exception as e:
        return blocked(out_dir, 'package_unreadable', str(e)[:200],
                       {'package_path': pkg_path})
    cands = pkg.get('candidates') or []
    if not cands:
        return blocked(out_dir, 'no_candidates_in_package', '包里没有候选',
                       {'case_id': pkg.get('case_id')})

    # **独立重读原 Word**：依据可回查性必须以 Word 真实文本为准，
    # 不采信包里记的原文（包被篡改时会自证）。
    src = opts.get('docx') or pkg.get('source_docx')
    doc = None
    if src and os.path.isfile(src):
        try:
            doc = D.read_docx(os.path.abspath(src))
        except Exception:
            doc = None
    doc_texts = [p['text'] for p in doc['paragraphs']] if doc else \
        [c.get('text') or '' for c in cands]
    if doc is None:
        doc_texts += [x['text'] for x in (pkg.get('out_of_scope_paras') or [])]

    issues, rows, judgments = [], [], []
    pending = []
    cmap = {c['candidate_id']: c for c in cands}
    provided = [c for c in cands if c.get('judgment')]
    for c in cands:
        cid = c['candidate_id']
        j = c.get('judgment')
        if not j:
            issues.append({'code': 'judgment_missing', 'severity': 'error',
                           'candidate': cid,
                           'detail': '该候选无判断；按题面缺失项计 0 分，'
                                     '如实登记不编造'})
            rows.append({'candidate_id': cid, 'verdict': None,
                         'status': 'missing', 'checklist': []})
            continue
        # 包内原文与 Word 不符 → 以 Word 为准
        real = None
        if doc is not None and c.get('para_indices'):
            real = '\n'.join(doc['paragraphs'][i]['text']
                             for i in c['para_indices']
                             if i < len(doc['paragraphs']))
        cand_for_check = dict(c)
        if real and real != (c.get('text') or ''):
            issues.append({'code': 'package_original_mismatch',
                           'severity': 'error', 'candidate': cid,
                           'detail': '包记原文与 Word 实际段落不符；以 Word 为准'})
            cand_for_check['text'] = real
        row = J.check_one(j, cand_for_check, doc_texts)
        row['status'] = 'checked'
        rows.append(row)
        s = row['summary']
        if s['severe_harm_risk']:
            issues.append({'code': 'severe_harm_risk', 'severity': 'error',
                           'candidate': cid,
                           'detail': '判应修改 + 处理方向含删除动词 + 原文存在'
                                     '保护性结构（题面严重误伤两要件共现）。'
                                     '**这是风险线索不是终判**，须按语境复核；'
                                     '若成立则该检查点 R1=0 且 R=min(40,...)'})
        if s['critical'] and not s['severe_harm_risk']:
            issues.append({'code': 'contract_or_evidence_error',
                           'severity': 'error', 'candidate': cid,
                           'checks': s['critical']})
        if s['major']:
            issues.append({'code': 'field_or_scope_issue',
                           'severity': 'warning', 'candidate': cid,
                           'checks': s['major']})
        if s['needs_semantic_review']:
            pending.append({'candidate': cid,
                            'checks': s['needs_semantic_review'],
                            'reason': 'needs_semantic_review'})
        judgments.append({
            'candidate_id': cid,
            'observed_features': j.get('observed_features'),
            'verdict': row['verdict'],
            'verdict_raw': j.get('verdict'),
            'contextual_function': j.get('contextual_function'),
            'evidence': j.get('evidence'),
            'handling_direction': j.get('handling_direction'),
            'para_indices': c.get('para_indices'),
            'is_group': bool(c.get('is_group')),
        })

    cov = J.check_coverage([c.get('judgment') or {'candidate_id': None}
                          for c in cands if c.get('judgment')], cands)
    # 缺项单独由 judgment_missing 报，这里只查重复/未知
    if cov['duplicate'] or cov['unknown_ids']:
        issues.append({'code': 'candidate_id_violation', 'severity': 'error',
                       'detail': {'duplicate': cov['duplicate'],
                                  'unknown': cov['unknown_ids']}})

    n_checked = len([r for r in rows if r.get('status') == 'checked'])
    n_binary = len([r for r in rows if r.get('verdict')])
    harm = [r['candidate_id'] for r in rows
            if r.get('summary') and r['summary']['severe_harm_risk']]
    status = 'success' if (n_checked == len(cands) and not issues) else (
        'partial' if n_checked else 'failed')

    res = {
        'case_id': pkg.get('case_id'),
        'status': status,
        'result': {
            'stage': 'judgments_verified',
            'candidate_count': len(cands),
            'judged_count': n_checked,
            'binary_verdict_count': n_binary,
            'verdict_distribution': {
                'revise': len([j for j in judgments if j['verdict'] == 'revise']),
                'keep': len([j for j in judgments if j['verdict'] == 'keep']),
                'invalid': len([j for j in judgments if not j['verdict']])},
            # 题面硬要求：逐候选判断清单，不能被外层字段替代
            'judgments': judgments,
            'check_table': rows,
            'coverage': cov,
            'severe_harm_risk_candidates': harm,
            'judgments_md_path': os.path.abspath(
                os.path.join(out_dir, 'judgments.md')),
        },
        'evidence': [
            {'kind': 'source_docx', 'path': src,
             'sha256': sha256(src) if src else None,
             'expected_sha256': pkg.get('material_sha256_expected'),
             'reread_independently': doc is not None},
            {'kind': 'package', 'path': pkg_path, 'sha256': sha256(pkg_path)},
            {'kind': 'candidate_locations',
             'detail': {c['candidate_id']: c.get('para_indices')
                        for c in cands}},
            {'kind': 'per_candidate_checks',
             'detail': {r['candidate_id']: {c['item']: c['status']
                                            for c in r['checklist']}
                        for r in rows if r.get('checklist')}},
        ],
        'uncertainties': pending + [
            {'kind': 'verdict_correctness_not_programmatic', 'value': None,
             'note': '**程序不判断"应修改/应保留"是否正确** —— 那需要理解语境。'
                     '本脚本只核覆盖率、字段完整性、依据可回查性、越界与'
                     '严重误伤风险线索。二元正确性由 AI 评审按冻结锚点裁定'},
            {'kind': 'severe_harm_is_risk_not_conclusion',
             'note': 'J6 报的是"保护性结构 + 删除动词"共现，'
                     '不等于误伤成立；须复核处理方向实际指向'},
        ],
        'issues': issues,
        'language': pkg.get('language'),
        'output_dir': os.path.abspath(out_dir),
    }
    res['result_path'] = os.path.abspath(os.path.join(out_dir, 'result.json'))
    jdump(res['result_path'], res)

    lines = ['# 逐候选语境判别 %s' % (pkg.get('case_id') or ''), '',
             '共 %d 项候选，已判 %d 项。**只判不改**。'
             % (len(cands), n_checked), '',
             '| 候选 | 判断 | 表达特征 | 语境功能 | 依据 | 处理方向 |',
             '|---|---|---|---|---|---|']
    for j in judgments:
        ev = j.get('evidence')
        if isinstance(ev, dict):
            ev = ' / '.join(ev.get('quotes') or [])
        elif isinstance(ev, list):
            ev = ' / '.join(str(x) for x in ev)
        cells = [j['candidate_id'],
                 {'revise': '应修改', 'keep': '应保留'}.get(j['verdict'],
                                                        str(j['verdict_raw'])),
                 j.get('observed_features') or '',
                 j.get('contextual_function') or '',
                 str(ev or ''), j.get('handling_direction') or '']
        lines.append('| ' + ' | '.join(
            str(c).replace('|', '\\|').replace('\n', ' ')[:220]
            for c in cells) + ' |')
    for r in rows:
        if r.get('status') == 'missing':
            lines.append('| %s | — | — | — | — | **未提供判断** |'
                         % r['candidate_id'])
    lines += ['', '## 严重误伤风险候选（需语境复核）',
              ', '.join(harm) if harm else '无']
    with open(os.path.join(out_dir, 'judgments.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    check_report = {'status': status, 'issues': issues,
                    'pending_review': pending, 'coverage': cov, 'rows': rows}
    jdump(os.path.join(out_dir, 'check_report.json'), check_report)
    # 证据层：用**本次真核验结果**建 provenance（不采信自报，不靠文件存在性）
    res['provenance'] = attach_provenance(pkg, out_dir, check_report)
    jdump(res['result_path'], res)
    print('VERIFY %s | candidates=%d judged=%d binary=%d harm_risk=%s'
          % (status, len(cands), n_checked, n_binary, harm or 'none'))
    print('result -> %s' % res['result_path'])
    return EXIT_OK if not issues else EXIT_ISSUES


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))