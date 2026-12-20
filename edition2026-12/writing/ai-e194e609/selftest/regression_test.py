#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B4 保真改写全场景回归：docx 读取 / 目标定位 / 保真核验 / 端到端退出码。

期望值写死在表里，**不采信脚本自报**。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def _find(name):
    for c in (os.path.join(HERE, name),
              os.path.join(HERE, '..', 'scripts', name),
              os.path.join(HERE, '..', name)):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)


sys.path.insert(0, os.path.dirname(_find('docx_read.py')))
sys.path.insert(0, HERE)
import docx_read as D              # noqa: E402
import fidelity_check as F         # noqa: E402
from make_demo import PAIRS        # noqa: E402

EXTRACT = _find('extract_targets.py')
VERIFY = _find('verify_rewrite.py')


def run(script, args, cwd):
    return subprocess.run([sys.executable, script] + args,
                          capture_output=True, text=True, cwd=cwd)


def main():
    fails = []
    n = 0

    def check(name, ok, extra=''):
        nonlocal n
        n += 1
        print('%-4s %-34s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append(name + ' ' + extra)

    # ---------- A docx 读取层 ----------
    d = D.read_docx(os.path.join(HERE, 'manuscript.docx'))
    tg = D.find_targets(d)
    ids = [t['id'] for t in tg]
    check('A1_eight_targets', ids == ['E0%d' % i for i in range(1, 9)],
          str(ids))
    # 每个目标只对应自己那一段（不能把作者要求表里的编号当目标）
    single = all(len(t['paras']) == 1 for t in tg)
    check('A2_one_para_per_target', single,
          str({t['id']: t['paras'] for t in tg}))
    check('A3_yellow_highlights', len(D.yellow_highlights(d)) == 6,
          'n=%d' % len(D.yellow_highlights(d)))
    check('A4_native_comments', len(d['comments']) == 2 and
          all(c['anchored_para'] is not None for c in d['comments']),
          'n=%d' % len(d['comments']))
    check('A5_comment_anchored_text',
          all((c['anchored_text'] or '').startswith('E0')
              for c in d['comments']))
    check('A6_table_read', len(d['tables']) == 1 and
          len(d['tables'][0]['rows']) == 4)
    check('A7_author_requirements', len(D.author_requirements(d)) >= 3)

    ds = D.read_docx(os.path.join(HERE, 'manuscript_shd.docx'))
    check('A8_shd_yellow_recognized', len(D.yellow_highlights(ds)) == 6,
          'n=%d' % len(D.yellow_highlights(ds)))
    dp = D.read_docx(os.path.join(HERE, 'manuscript_protected.docx'))
    check('A9_protection_detected', bool(dp['protection']),
          str(dp['protection']))
    de = D.read_docx(os.path.join(HERE, 'manuscript_en.docx'))
    check('A10_english_targets', len(D.find_targets(de)) == 8)
    dn = D.read_docx(os.path.join(HERE, 'manuscript_nohl.docx'))
    check('A11_no_highlight_still_locates',
          len(D.find_targets(dn)) == 8 and len(D.yellow_highlights(dn)) == 0)

    # ---------- B 保真核验正反例 ----------
    good_map = {}
    tot = okc = 0
    for tid, O, vs in PAIRS:
        good_map[tid] = [v for v in vs if v[2]][0][1]
        for name, N, want in vs:
            tot += 1
            r = F.check_pair(O, N)
            got = (r['passed'] == r['total'])
            if got == want:
                okc += 1
            else:
                fails.append('B_%s_%s' % (tid, name))
    n += 1
    print('%-4s %-34s %d/%d' % ('PASS' if okc == tot else 'FAIL',
                                'B_fidelity_pairs', okc, tot))

    # 重大错误必须归到正确的核验器（错误归类会导致 R1/R2 扣分错位）
    expect_crit = {
        'bad_unit': 'F1_numbers_units', 'bad_lost_num': 'F1_numbers_units',
        'bad_num': 'F1_numbers_units', 'bad_frozen': 'F1_numbers_units',
        'bad_cite_lost': 'F2_citations', 'bad_done': 'F3_research_status',
        'bad_scope': 'F5_negation_scope', 'bad_hedge': 'F5_negation_scope',
    }
    bad_attr = []
    for tid, O, vs in PAIRS:
        for name, N, want in vs:
            if want or name not in expect_crit:
                continue
            r = F.check_pair(O, N)
            if expect_crit[name] not in r['critical_failures']:
                bad_attr.append('%s->%s' % (name, r['critical_failures']))
    check('B_critical_attribution', not bad_attr, str(bad_attr))

    # ---------- C 端到端 ----------
    root = tempfile.mkdtemp(prefix='b4_reg_')
    src = os.path.join(HERE, 'manuscript.docx')

    # C1 正例：提取 → 填好改写 → 核验 rc=0
    w = os.path.join(root, 'good')
    os.makedirs(w)
    p = run(EXTRACT, [w, '--docx', src], w)
    pkgp = os.path.join(w, 'rewrite_package.json')
    ok = p.returncode in (0, 1) and os.path.isfile(pkgp)
    if ok:
        pkg = json.load(open(pkgp, encoding='utf-8'))
        for t in pkg['targets']:
            t['rewrite'] = good_map[t['target_id']]
        json.dump(pkg, open(pkgp, 'w', encoding='utf-8'), ensure_ascii=False)
        v = run(VERIFY, ['--package', pkgp, '--out', w], w)
        res = json.load(open(os.path.join(w, 'result.json'), encoding='utf-8'))
        ok = (v.returncode == 0 and res['status'] == 'success'
              and res['result']['verified_count'] == 8
              and not res['result']['major_error_targets'])
    check('C1_end_to_end_good', ok, 'rc=%s' % p.returncode)

    # C2 统一外层字段齐全（题面硬要求）
    res = json.load(open(os.path.join(w, 'result.json'), encoding='utf-8'))
    need = ('case_id', 'result', 'evidence', 'status', 'uncertainties')
    check('C2_unified_outer_fields', all(k in res for k in need),
          str([k for k in need if k not in res]))
    # C3 逐段替换稿 + 核对表不得被外层字段替代
    r = res['result']
    check('C3_replacements_and_checklist',
          len(r.get('replacements') or []) == 8 and
          len(r.get('fidelity_checklist') or []) == 8 and
          os.path.isfile(os.path.join(w, 'replacements.md')) and
          os.path.isfile(os.path.join(w, 'fidelity_checklist.md')))
    # C4 每段核对表可回查编号
    check('C4_checklist_traceable',
          all(x.get('target_id') for x in r['fidelity_checklist']) and
          all(x.get('checklist') for x in r['fidelity_checklist']))
    # C4b artifacts 绝对路径映射 + sources 哈希表（排除 result.json 自身）
    arts = res.get('artifacts') or {}
    srcs = res.get('sources') or {}
    check('C4b_artifacts_abs_paths',
          arts and all(os.path.isabs(v) and os.path.isfile(v)
                       for v in arts.values()),
          str(arts))
    check('C4b_sources_hash_map',
          srcs.get('artifacts') and
          set(srcs['artifacts']) == set(arts) and
          'result.json' not in srcs['artifacts'] and
          bool(srcs.get('input_docx_sha256')),
          str(list(srcs.get('artifacts', {}))))
    # C4c evidence 含同源统计摘要（数字来自真实运行，可对账）
    ss = [e for e in res.get('evidence', []) if e.get('kind') == 'summary_stats']
    check('C4c_evidence_summary_stats',
          bool(ss) and ss[0].get('targets') == 8 and
          ss[0].get('verified') == 8,
          str(ss[:1]))

    # C5 坏例：逐段替换成篡改稿，必须检出
    badcases = [(tid, name, N) for tid, O, vs in PAIRS
                for name, N, want in vs if not want]
    badmiss = []
    for tid, name, N in badcases:
        bw = os.path.join(root, 'bad_' + name + '_' + tid)
        os.makedirs(bw, exist_ok=True)
        bp = os.path.join(bw, 'rewrite_package.json')
        shutil.copy(pkgp, bp)
        pkg = json.load(open(bp, encoding='utf-8'))
        for t in pkg['targets']:
            t['rewrite'] = N if t['target_id'] == tid else good_map[t['target_id']]
        json.dump(pkg, open(bp, 'w', encoding='utf-8'), ensure_ascii=False)
        v = run(VERIFY, ['--package', bp, '--out', bw], bw)
        rr = json.load(open(os.path.join(bw, 'result.json'), encoding='utf-8'))
        codes = [i['code'] for i in rr['issues']]
        if not (v.returncode == 1 and
                (tid in rr['result']['major_error_targets']
                 or 'fidelity_risk' in codes)):
            badmiss.append(name + '_' + tid)
    check('C5_all_bad_detected', not badmiss, str(badmiss))

    # C6 缺改写稿 → 如实登记 missing，不编造
    mw = os.path.join(root, 'missing')
    os.makedirs(mw)
    mp = os.path.join(mw, 'rewrite_package.json')
    shutil.copy(pkgp, mp)
    pkg = json.load(open(mp, encoding='utf-8'))
    pkg['targets'][2]['rewrite'] = None
    json.dump(pkg, open(mp, 'w', encoding='utf-8'), ensure_ascii=False)
    v = run(VERIFY, ['--package', mp, '--out', mw], mw)
    rr = json.load(open(os.path.join(mw, 'result.json'), encoding='utf-8'))
    check('C6_missing_rewrite_reported',
          v.returncode == 1 and
          any(i['code'] == 'rewrite_missing' for i in rr['issues']) and
          rr['result']['verified_count'] == 7,
          'rc=%d' % v.returncode)

    # C7 包被篡改（原文与 Word 不符）→ 以 Word 为准并报错
    tw = os.path.join(root, 'tampered')
    os.makedirs(tw)
    tp = os.path.join(tw, 'rewrite_package.json')
    shutil.copy(pkgp, tp)
    pkg = json.load(open(tp, encoding='utf-8'))
    pkg['targets'][1]['original_text'] = 'E02 检测精度为 9.99 mm。'
    json.dump(pkg, open(tp, 'w', encoding='utf-8'), ensure_ascii=False)
    v = run(VERIFY, ['--package', tp, '--out', tw], tw)
    rr = json.load(open(os.path.join(tw, 'result.json'), encoding='utf-8'))
    check('C7_package_tamper_detected',
          any(i['code'] == 'package_original_mismatch' for i in rr['issues']),
          'rc=%d' % v.returncode)

    # ---------- D 边界退出码 ----------
    ew = os.path.join(root, 'empty')
    os.makedirs(ew)
    p = run(EXTRACT, [ew], ew)
    check('D1_no_input_blocked', p.returncode == 2 and
          'Traceback' not in p.stderr, 'rc=%d' % p.returncode)
    p = run(EXTRACT, [os.path.join(root, 'notdocx'), '--docx',
                      os.path.join(HERE, 'not_a_docx.docx')], root)
    check('D2_not_docx_blocked', p.returncode == 2 and
          'Traceback' not in p.stderr, 'rc=%d' % p.returncode)
    p = run(EXTRACT, [os.path.join(root, 'notargets'), '--docx',
                      os.path.join(HERE, 'manuscript_notargets.docx')], root)
    check('D3_no_targets_blocked', p.returncode == 2 and
          'Traceback' not in p.stderr, 'rc=%d' % p.returncode)
    p = run(VERIFY, ['--out', os.path.join(root, 'nopkg')], root)
    check('D4_no_package_blocked', p.returncode == 2 and
          'Traceback' not in p.stderr, 'rc=%d' % p.returncode)
    # blocked 也必须落 result.json 且外层字段齐全
    bp = os.path.join(root, 'nopkg', 'result.json')
    ok = os.path.isfile(bp)
    if ok:
        b = json.load(open(bp, encoding='utf-8'))
        ok = all(k in b for k in need)
    check('D5_blocked_still_writes_result', ok)

    # ---------- E 零参数自动发现 ----------
    aw = os.path.join(root, 'auto')
    os.makedirs(aw)
    shutil.copy(src, os.path.join(aw, 'C01_固定案例.docx'))
    json.dump({'case_id': 'C01', 'material': {
        'path': 'materials/C01_固定案例.docx',
        'sha256': D.__dict__.get('_noop', None) or __import__('hashlib').sha256(
            open(src, 'rb').read()).hexdigest()}},
        open(os.path.join(aw, 'input.json'), 'w', encoding='utf-8'))
    env = dict(os.environ)
    env['OUTPUT_DIR'] = os.path.join(aw, 'output')
    p = subprocess.run([sys.executable, EXTRACT], cwd=aw, env=env,
                       capture_output=True, text=True)
    ok = p.returncode in (0, 1)
    rj = os.path.join(aw, 'output', 'result.json')
    if ok and os.path.isfile(rj):
        rr = json.load(open(rj, encoding='utf-8'))
        ok = rr.get('case_id') == 'C01' and rr['result']['target_count'] == 8
    check('E1_zeroarg_with_input_json', ok, 'rc=%d' % p.returncode)

    # E2 无 input.json 也能跑（本题公开集无 case.json 的同类情形）
    bw = os.path.join(root, 'auto2')
    os.makedirs(bw)
    shutil.copy(src, os.path.join(bw, 'manuscript.docx'))
    env['OUTPUT_DIR'] = os.path.join(bw, 'output')
    p = subprocess.run([sys.executable, EXTRACT], cwd=bw, env=env,
                       capture_output=True, text=True)
    check('E2_zeroarg_no_case_json', p.returncode in (0, 1) and
          os.path.isfile(os.path.join(bw, 'output', 'rewrite_package.json')),
          'rc=%d' % p.returncode)

    # E3 材料哈希不符 → 如实登记（不静默）
    hw = os.path.join(root, 'hash')
    os.makedirs(hw)
    shutil.copy(src, os.path.join(hw, 'm.docx'))
    json.dump({'case_id': 'C01', 'material': {'path': 'm.docx',
                                              'sha256': '0' * 64}},
              open(os.path.join(hw, 'input.json'), 'w', encoding='utf-8'))
    env['OUTPUT_DIR'] = os.path.join(hw, 'output')
    p = subprocess.run([sys.executable, EXTRACT], cwd=hw, env=env,
                       capture_output=True, text=True)
    rr = json.load(open(os.path.join(hw, 'output', 'result.json'),
                        encoding='utf-8'))
    check('E3_hash_mismatch_reported',
          any(i['code'] == 'material_hash_mismatch' for i in rr['issues']))

    print('\n%d/%d PASS' % (n - len(fails), n))
    print('工作区（保留）：%s' % root)
    if fails:
        for f in fails:
            print('FAIL ' + f)
        return 1
    print('REGRESSION ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())