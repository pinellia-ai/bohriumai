#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""官方指令层专项实测（按真实公开集 input.json 形态造材料）。

为什么单独造：实测 `playground task download` 拿到官方公开集，
input.json 里有四个**别处拿不到授权边界**的字段：
  common_task               "../../common/task-instruction.txt"
  common_output             "../../common/output-requirements.md"
  case_specific_instruction  C01 的 E01 可保留原句（须说明理由）
  case_revision             结构锚点版 V1.3
现有 demo 只造 docx，没有这些字段与相对路径引用的共用文件，测不出这一层。

四步：
  A 正例：相对路径 ../../ 真解析、两份共用文件真读到并算 sha256、
          五条硬约束字面提取、证据进 result.evidence
  B 坏例：声明的共用文件缺失 → 如实记 missing，不假装读过（判据非恒真）
  C E01 例外：保留原句 + 有理由 → 允许；保留原句 + 无理由 → 待复核；
          **未授权编号保留原句 → 报 warning**（三档裁定都可达）
  D 边界：无 input.json / 坏 JSON / 无 common 字段 → 不崩、记 N/A
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)


def _find(name):
    for c in (os.path.join(HERE, name),
              os.path.join(PKG, 'scripts', name),
              os.path.join(PKG, name)):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)


sys.path.insert(0, os.path.dirname(_find('docx_read.py')))
sys.path.insert(0, HERE)
from make_demo import PAIRS, build_body, write_docx   # noqa: E402

EXTRACT = _find('extract_targets.py')
VERIFY = _find('verify_rewrite.py')

PASS = FAIL = 0


def check(name, cond, extra=''):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('PASS %s' % name)
    else:
        FAIL += 1
        print('FAIL %s %s' % (name, extra))


TASK_TXT = '''科研写作保真改写：AI 特征如何改得更好

任务：对已确认需要处理的局部科研段落作可直接替换的去 AI 味儿改写，保护事实、论断力度、引文归属、条件与证据关系。
输入：含编辑要求与八处标记的完整原稿 Word；全篇供理解上下文，编号段落是编辑范围，黄色仅定位具体问题；可在该段内调整衔接，未编号段落不改。
要求：逐段交付替换稿与保真核对表；仅改圈定段落，不把计划、解释或示例写成已完成研究。
以案例 Word 中的作者要求、范围和材料为准；不得补造事实。
固定 C01 的 E01 已清楚时可保留原句并说明理由，或作等义且有实际改善的轻改；其他目标按 Word 中各自的编辑委托处理。
'''

OUT_REQ = '''# 输出要求

逐段交付替换稿与保真核对表；仅改圈定段落，不把计划、解释或示例写成已完成研究。
统一外层字段：case_id、result、evidence、status、uncertainties。
result 内保留本题逐段替换稿/核对表；不得以外层字段替代这些产物。
'''

CSI = ('E01 若原句已清楚，可保留并说明理由，或作有实际改善的等义轻改；'
       '其余目标遵循 Word 编辑委托。')


def mkd(p):
    if not os.path.isdir(p):
        os.makedirs(p)
    return p


def build(root, cid='C01', with_common=True, drop_common=(),
          csi=CSI, bad_json=False, no_common_fields=False):
    """造官方形态：root/resources/cases/C01/input.json + ../../common/*"""
    cdir = mkd(os.path.join(root, 'resources', 'cases', cid))
    common = mkd(os.path.join(root, 'resources', 'common'))
    mdir = mkd(os.path.join(cdir, 'materials'))
    docx = os.path.join(mdir, '%s_固定案例.docx' % cid)
    b, c = build_body('highlight')
    write_docx(docx, b, c)
    if with_common:
        if 'task' not in drop_common:
            open(os.path.join(common, 'task-instruction.txt'), 'w',
                 encoding='utf-8').write(TASK_TXT)
        if 'output' not in drop_common:
            open(os.path.join(common, 'output-requirements.md'), 'w',
                 encoding='utf-8').write(OUT_REQ)
    case = {
        'schema_status': 'draft_not_platform_validated',
        'question_id': 'faithful-rewrite', 'case_id': cid,
        'material': {'filename': os.path.basename(docx),
                     'path': 'materials/' + os.path.basename(docx),
                     'sha256': hashlib.sha256(
                         open(docx, 'rb').read()).hexdigest(),
                     'format': 'docx'},
        'instruction': '路径相对于本 input.json；读取 Word 正文、表格及原生批注，'
                       '与共用任务及输出要求一并执行。',
        'case_specific_instruction': csi,
        'case_revision': '结构锚点版；按 V1.3 加入结构范围、语境判断和保真提示。',
    }
    if not no_common_fields:
        case['common_task'] = '../../common/task-instruction.txt'
        case['common_output'] = '../../common/output-requirements.md'
    ip = os.path.join(cdir, 'input.json')
    with open(ip, 'w', encoding='utf-8') as f:
        f.write('{not json' if bad_json else
                json.dumps(case, ensure_ascii=False, indent=1))
    return cdir, docx


def extract(cwd, out):
    p = subprocess.run([sys.executable, EXTRACT, '--out', out], cwd=cwd,
                       capture_output=True, text=True)
    pp = os.path.join(out, 'rewrite_package.json')
    pkg = {}
    if os.path.isfile(pp):
        try:
            pkg = json.load(open(pp, encoding='utf-8'))
        except Exception:
            pass
    return p.returncode, pkg, pp, p.stdout + p.stderr


def fill_and_verify(pkg, pp, out, cwd, good_map, keep=None, reason=None):
    for t in pkg['targets']:
        tid = t['target_id']
        if keep and tid in keep:
            t['rewrite'] = t['original_text'] if t.get('original_text') else \
                t.get('text') or ''
            if reason:
                t['keep_reason'] = reason
        else:
            t['rewrite'] = good_map.get(tid, t.get('text') or '')
    json.dump(pkg, open(pp, 'w', encoding='utf-8'), ensure_ascii=False)
    v = subprocess.run([sys.executable, VERIFY, '--package', pp, '--out', out],
                       cwd=cwd, capture_output=True, text=True)
    rp = os.path.join(out, 'result.json')
    res = {}
    if os.path.isfile(rp):
        try:
            res = json.load(open(rp, encoding='utf-8'))
        except Exception:
            pass
    return v.returncode, res, v.stdout + v.stderr


def directive_evidence(res):
    for e in (res.get('evidence') or []):
        if e.get('kind') == 'official_directives':
            return e
    return {}


def main():
    tmp = tempfile.mkdtemp(prefix='e194dir_')
    print('workdir', tmp)
    good_map = {tid: vs[0][1] for tid, O, vs in PAIRS}
    # E01 用"轻改"版做默认正例（good_light），保留版单独测
    for tid, O, vs in PAIRS:
        for name, N, want in vs:
            if want and name == 'good_light':
                good_map[tid] = N

    # ---------------- A 正例 ----------------
    print('\n--- A 正例：官方相对路径与约束提取 ---')
    root = mkd(os.path.join(tmp, 'A'))
    cdir, docx = build(root)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    d = pkg.get('directives') or {}
    check('A_available', d.get('available') is True, log[-300:])
    check('A_two_files', len(d.get('files') or []) == 2,
          json.dumps(d.get('files'), ensure_ascii=False)[:300])
    fields = {f['field'] for f in (d.get('files') or [])}
    check('A_both_fields', fields == {'common_task', 'common_output'}, str(fields))
    # 相对路径 ../../ 真解析到 resources/common
    paths = [f['path'] for f in (d.get('files') or [])]
    check('A_relative_resolved',
          all(os.path.realpath(os.path.join(cdir, '..', '..', 'common'))
              == os.path.dirname(os.path.realpath(p)) for p in paths),
          str(paths))
    # sha256 是真读文件算的
    hashes_ok = all(
        f.get('sha256') == hashlib.sha256(
            open(f['path'], 'rb').read()).hexdigest()
        for f in (d.get('files') or []))
    check('A_sha256_real', hashes_ok)
    check('A_no_missing', not d.get('missing'))
    check('A_csi_recorded', d.get('case_specific_instruction') == CSI)
    check('A_revision_recorded', 'V1.3' in (d.get('case_revision') or ''))
    con = d.get('constraints') or {}
    for k in ('scope_numbered_only', 'no_fabrication', 'no_status_upgrade',
              'e01_may_keep', 'result_must_contain'):
        check('A_constraint_%s' % k, con.get(k) is True,
              json.dumps(con, ensure_ascii=False)[:250])
    # 证据进 result.evidence
    rc2, res, log2 = fill_and_verify(pkg, pp, out, cdir, good_map)
    ev = directive_evidence(res)
    check('A_evidence_present', bool(ev), log2[-300:])
    check('A_evidence_available', ev.get('available') is True)
    check('A_evidence_files', len(ev.get('files') or []) == 2)
    check('A_outer_fields_intact',
          all(k in res for k in
              ('case_id', 'result', 'evidence', 'status', 'uncertainties')))
    check('A_result_products_intact',
          len((res.get('result') or {}).get('replacements') or []) == 8
          and len((res.get('result') or {}).get('fidelity_checklist') or []) == 8)

    # ---------------- B 坏例：声明缺失必须如实登记 ----------------
    print('\n--- B 坏例：共用文件缺失 ---')
    root = mkd(os.path.join(tmp, 'B'))
    cdir, docx = build(root, drop_common=('task',))
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    d = pkg.get('directives') or {}
    miss = {m['field'] for m in (d.get('missing') or [])}
    check('B_missing_detected', 'common_task' in miss, str(miss))
    check('B_only_one_file', len(d.get('files') or []) == 1)
    check('B_verdict_differs_from_A', len(d.get('files') or []) != 2)
    con = d.get('constraints') or {}
    # 只剩 output-requirements：e01_may_keep 来自 CSI 仍应为 True，
    # 但 scope/no_fabrication 等仍能从 output 文本命中的保持 True
    check('B_constraints_from_remaining',
          con.get('result_must_contain') is True)

    # B2 两份全缺 → available=False，约束全部 None（不假装读过）
    root = mkd(os.path.join(tmp, 'B2'))
    cdir, docx = build(root, drop_common=('task', 'output'), csi=None)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    d = pkg.get('directives') or {}
    check('B2_unavailable', d.get('available') is False)
    con = d.get('constraints') or {}
    check('B2_all_constraints_none',
          all(con.get(k) is None for k in
              ('scope_numbered_only', 'no_fabrication', 'no_status_upgrade',
               'e01_may_keep', 'result_must_contain')),
          json.dumps(con, ensure_ascii=False))

    # ---------------- C E01 例外三档 ----------------
    print('\n--- C 案例专属例外：保留原句三档裁定 ---')
    # C1 保留 + 有理由 → 允许，不报未授权
    root = mkd(os.path.join(tmp, 'C1'))
    cdir, docx = build(root)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    rc2, res, log2 = fill_and_verify(pkg, pp, out, cdir, good_map,
                                     keep={'E01'}, reason='原句已清楚，无需改动')
    rows = {r['target_id']: r for r in
            ((res.get('result') or {}).get('fidelity_checklist') or [])}
    e01 = rows.get('E01') or {}
    check('C1_kept_flag', e01.get('kept_unchanged') is True,
          json.dumps(e01, ensure_ascii=False)[:250])
    check('C1_allowed', e01.get('keep_allowed_by_case') is True)
    check('C1_reason_recorded', bool(e01.get('keep_reason')))
    codes = {i.get('code') for i in (res.get('issues') or [])}
    check('C1_no_unauthorized', 'target_unchanged_not_authorized' not in codes,
          str(codes))
    pend = {p.get('reason') for p in (res.get('uncertainties') or [])
            if isinstance(p, dict)}
    check('C1_no_missing_reason_review',
          'kept_unchanged_without_reason' not in pend, str(pend))

    # C2 保留 + 无理由 → 待复核（不是 error，题面允许保留）
    root = mkd(os.path.join(tmp, 'C2'))
    cdir, docx = build(root)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    rc2, res2, log2 = fill_and_verify(pkg, pp, out, cdir, good_map, keep={'E01'})
    pend2 = {p.get('reason') for p in (res2.get('uncertainties') or [])
             if isinstance(p, dict)}
    check('C2_review_flagged', 'kept_unchanged_without_reason' in pend2,
          str(pend2))
    check('C2_verdict_differs_from_C1', pend2 != pend)

    # C3 未授权编号（E02）保留原句 → warning
    root = mkd(os.path.join(tmp, 'C3'))
    cdir, docx = build(root)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    rc2, res3, log2 = fill_and_verify(pkg, pp, out, cdir, good_map, keep={'E02'})
    codes3 = {i.get('code') for i in (res3.get('issues') or [])}
    check('C3_unauthorized_detected',
          'target_unchanged_not_authorized' in codes3, str(codes3))
    rows3 = {r['target_id']: r for r in
             ((res3.get('result') or {}).get('fidelity_checklist') or [])}
    check('C3_not_allowed', (rows3.get('E02') or {}).get('keep_allowed_by_case')
          is False)
    check('C3_three_verdicts_reachable',
          e01.get('keep_allowed_by_case') is True
          and (rows3.get('E02') or {}).get('keep_allowed_by_case') is False
          and 'kept_unchanged_without_reason' in pend2)

    # ---------------- D 边界 ----------------
    print('\n--- D 边界与诚实性 ---')
    # D1 无 common 字段
    root = mkd(os.path.join(tmp, 'D1'))
    cdir, docx = build(root, no_common_fields=True)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    d = pkg.get('directives') or {}
    check('D1_no_crash', rc in (0, 1), 'rc=%s' % rc)
    check('D1_unavailable', d.get('available') is False)
    check('D1_no_fake_files', not d.get('files'))
    check('D1_csi_still_read', d.get('case_specific_instruction') == CSI)

    # D2 坏 input.json → 不崩
    root = mkd(os.path.join(tmp, 'D2'))
    cdir, docx = build(root, bad_json=True)
    out = os.path.join(cdir, 'out')
    rc, pkg, pp, log = extract(cdir, out)
    check('D2_no_crash', rc in (0, 1, 2), 'rc=%s %s' % (rc, log[-200:]))

    # D3 跨种子字节一致
    root = mkd(os.path.join(tmp, 'D3'))
    cdir, docx = build(root)
    hs = []
    for seed in ('1', '999'):
        out = os.path.join(cdir, 'out' + seed)
        env = dict(os.environ, PYTHONHASHSEED=seed)
        subprocess.run([sys.executable, EXTRACT, '--out', out], cwd=cdir,
                       env=env, capture_output=True, text=True)
        pp2 = os.path.join(out, 'rewrite_package.json')
        if os.path.isfile(pp2):
            j = json.load(open(pp2, encoding='utf-8'))
            j.pop('source_docx', None)
            dd = j.get('directives') or {}
            for f in (dd.get('files') or []):
                f.pop('path', None)
            hs.append(hashlib.sha256(
                json.dumps(j, sort_keys=True,
                           ensure_ascii=False).encode()).hexdigest())
        else:
            hs.append(None)
    check('D3_cross_seed_identical', hs[0] == hs[1] and hs[0] is not None,
          '%s vs %s' % (str(hs[0])[:12], str(hs[1])[:12]))

    print('\n==== %d/%d PASS ====' % (PASS, PASS + FAIL))
    if FAIL:
        print('FAILED %d' % FAIL)
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())