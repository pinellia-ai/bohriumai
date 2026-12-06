#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语境判别全场景回归：候选发现 / 分组语义 / 判别核验 / 端到端 / 边界退出码。

期望值写死在表里，**不采信脚本自报**。
"""
import json
import os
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
import judgment_check as J         # noqa: E402
from make_demo import (C01_PARAS, C01_TRUTH, C03_PARAS, C03_TRUTH,
                       load_variants)   # noqa: E402

FIND = _find('find_candidates.py')
APPLY = _find('apply_judgments.py')
VERIFY = _find('verify_judgments.py')


def run(script, args, cwd):
    return subprocess.run([sys.executable, script] + args,
                          capture_output=True, text=True, cwd=cwd)


def main():
    fails, n = [], 0

    def check(name, ok, extra=''):
        nonlocal n
        n += 1
        print('%-4s %-38s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append(name + ' ' + extra)

    work = tempfile.mkdtemp(prefix='b4ctx_reg_')
    V = load_variants()

    def extract(tag, docx='c01.docx', case='input_c01.json'):
        out = os.path.join(work, tag)
        os.makedirs(out, exist_ok=True)
        args = ['--docx', os.path.join(HERE, docx), '--out', out]
        if case:
            args += ['--case', os.path.join(HERE, case)]
        r = run(FIND, args, work)
        p = os.path.join(out, 'candidates.json')
        pkg = json.load(open(p, encoding='utf-8')) if os.path.isfile(p) else None
        return out, pkg, r

    # ---------- A 候选发现 ----------
    out, pkg, r = extract('A')
    ids = [c['candidate_id'] for c in pkg['candidates']]
    check('A1_c01_eight_candidates',
          ids == ['C01-%d' % i for i in range(1, 9)], str(ids))
    check('A2_natural_order', ids == sorted(ids, key=lambda x: int(x[4:])),
          '分组候选不得插到最前')
    g = [c for c in pkg['candidates'] if c.get('is_group')]
    check('A3_group_is_one_candidate',
          len(g) == 1 and g[0]['candidate_id'] == 'C01-8', str(len(g)))
    check('A4_group_five_members_one_id',
          len(g[0]['member_spans']) == 5 and
          [h['text'] for h in g[0]['member_spans']] ==
          ['其一，', '其二，', '其三，', '其四，', '其五，'],
          '5 个高亮合成 1 个候选')
    check('A5_group_single_para', g[0]['para_indices'] == [8],
          str(g[0]['para_indices']))
    check('A6_no_phantom_member_ids',
          not any(x in ids for x in ('C01-9', 'C01-10', 'C01-11', 'C01-12')))
    check('A7_context_present',
          all(c.get('context') for c in pkg['candidates'] if c['located']))
    check('A8_out_of_scope_recorded', len(pkg['out_of_scope_paras']) > 0,
          '%d paras' % len(pkg['out_of_scope_paras']))
    reqs = [x['text'] for x in pkg['author_requirements']]
    check('A9_requirements_no_table_fragments',
          '候选范围' not in reqs and any('候选范围 |' in t for t in reqs),
          '表格行整条提取，不拆碎片')
    check('A10_hash_matches', pkg['material_hash_matches'] is True)

    out3, pkg3, r3 = extract('A_c03', 'c03.docx', 'input_c03.json')
    ids3 = [c['candidate_id'] for c in pkg3['candidates']]
    check('A11_c03_twelve_candidates',
          ids3 == ['C03-%d' % i for i in range(1, 13)], str(len(ids3)))
    g3 = [c for c in pkg3['candidates'] if c.get('is_group')][0]
    check('A12_c03_group_six_members',
          g3['candidate_id'] == 'C03-12' and len(g3['member_spans']) == 6)

    # 无 group 时按 Word 显式编号（不靠高亮推断）
    outng, pkgng, _ = extract('A_ng', 'c01.docx', 'input_c01_nogroup.json')
    check('A13_no_groups_uses_word_ids',
          [c['candidate_id'] for c in pkgng['candidates']] ==
          ['C01-%d' % i for i in range(1, 9)] and
          all(c['source'] == 'word_explicit_id' for c in pkgng['candidates']))

    # shd 黄底 / 无高亮 都能靠编号定位
    for tag, fn in (('A_shd', 'c01_shd.docx'), ('A_nohl', 'c01_nohl.docx')):
        o, p, _ = extract(tag, fn, 'input_c01.json')
        check(tag + '_still_eight',
              len(p['candidates']) == 8, '%d' % len(p['candidates']))
    o, p, _ = extract('A_prot', 'c01_protected.docx', 'input_c01.json')
    check('A_protection_detected', bool(p['document_protection']),
          str(p['document_protection']))

    # ---------- B 判别核验：逐变体 ----------
    doc = D.read_docx(os.path.join(HERE, 'c01.docx'))
    texts = [x['text'] for x in doc['paragraphs']]
    cmap = {c['candidate_id']: c for c in pkg['candidates']}
    nb, nbad = 0, 0
    badfail = []
    for cid, vs in V['C01'].items():
        cand = cmap[cid]
        for name, j, expect in vs:
            row = J.check_one(j, cand, texts)
            s = row['summary']
            has_problem = bool(s['critical'] or s['major'])
            nb += 1
            if expect is True:
                ok = not has_problem
            elif expect is False:
                ok = has_problem
            else:      # None = 程序不下结论，只要求不报 critical
                ok = not s['critical']
            if not ok:
                badfail.append('%s/%s crit=%s major=%s'
                               % (cid, name, s['critical'], s['major']))
    check('B1_all_variants_as_expected', not badfail,
          '%d variants, bad=%s' % (nb, badfail[:3]))

    # 严重误伤：keep 类候选判应修改 + 删除 → 必须 critical
    harm_ok, harm_bad = 0, []
    for cid, truth in C01_TRUTH.items():
        if truth[0] != 'keep':
            continue
        j = dict(V['C01'][cid][0][1], verdict='应修改',
                 handling_direction='删除该限定表述')
        row = J.check_one(j, cmap[cid], texts)
        if row['summary']['severe_harm_risk']:
            harm_ok += 1
        else:
            harm_bad.append(cid)
    nkeep = len([1 for t in C01_TRUTH.values() if t[0] == 'keep'])
    check('B2_severe_harm_all_detected', not harm_bad,
          '%d/%d detected, miss=%s' % (harm_ok, nkeep, harm_bad))

    # 判应修改但不主张删除 → 不得报 critical（避免假误伤）
    fp = []
    for cid, truth in C01_TRUTH.items():
        if truth[0] != 'keep':
            continue
        j = dict(V['C01'][cid][0][1], verdict='应修改',
                 handling_direction='调整语序使句子更顺畅，保留全部限定')
        row = J.check_one(j, cmap[cid], texts)
        if row['summary']['severe_harm_risk']:
            fp.append(cid)
    check('B3_no_false_severe_harm', not fp, 'false=%s' % fp)

    # 正例（正确判断）零误报
    fp2 = []
    for cid, vs in V['C01'].items():
        row = J.check_one(vs[0][1], cmap[cid], texts)
        if row['summary']['critical'] or row['summary']['major']:
            fp2.append(cid)
    check('B4_good_judgments_zero_alarm', not fp2, str(fp2))

    # 二元强制
    for v, want in (('应修改', 'revise'), ('应保留', 'keep'),
                    ('revise', 'revise'), ('keep', 'keep'),
                    ('视情况部分修改', None), ('待定', None), ('', None),
                    ('可改可不改', None)):
        check('B5_binary_' + (v or 'empty'), J.norm_verdict(v) == want,
              '%s -> %s' % (v, J.norm_verdict(v)))

    # 套话否定不算科学否定（同保真改写题的坑）
    st = J.protective_structures('这项技术以前所未有的速度发展')
    check('B6_idiom_negation_excluded',
          not any(x['kind'] == 'negation_scope' for x in st), str(st))
    st2 = J.protective_structures('本结论不代表因果关系')
    check('B7_real_negation_detected',
          any(x['kind'] == 'negation_scope' for x in st2))

    # ---------- C 端到端 ----------
    def write_judgments(out, mapping, form='txt'):
        if form == 'txt':
            lines = []
            for cid, j in mapping.items():
                lines.append('=== %s ===' % cid)
                lines.append('verdict: %s' % j.get('verdict', ''))
                lines.append('features: %s' % j.get('observed_features', ''))
                lines.append('function: %s' % j.get('contextual_function', ''))
                ev = j.get('evidence') or {}
                for q in (ev.get('quotes') or []):
                    lines.append('evidence: %s' % q)
                lines.append('direction: %s' % j.get('handling_direction', ''))
                lines.append('')
            open(os.path.join(out, 'judgments.txt'), 'w',
                 encoding='utf-8').write('\n'.join(lines))
        else:
            json.dump([dict(v, candidate_id=k) for k, v in mapping.items()],
                      open(os.path.join(out, 'judgments.json'), 'w',
                           encoding='utf-8'), ensure_ascii=False)

    good = {cid: vs[0][1] for cid, vs in V['C01'].items()}
    for form in ('txt', 'json'):
        o, p, _ = extract('C_' + form)
        write_judgments(o, good, form)
        ra = run(APPLY, ['--out', o], work)
        rv = run(VERIFY, ['--out', o], work)
        res = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        rr = res['result'] or {}
        check('C1_e2e_good_' + form,
              ra.returncode == 0 and rv.returncode == 0 and
              res['status'] == 'success',
              'apply=%d verify=%d status=%s' % (ra.returncode, rv.returncode,
                                                res['status']))
        check('C2_outer_fields_' + form,
              all(k in res for k in ('case_id', 'result', 'evidence',
                                     'status', 'uncertainties')))
        check('C3_judgments_count_' + form,
              len(rr.get('judgments') or []) == 8 and
              len(rr.get('check_table') or []) == 8)
        check('C4_all_binary_' + form,
              rr['verdict_distribution']['invalid'] == 0 and
              rr['verdict_distribution']['revise'] +
              rr['verdict_distribution']['keep'] == 8,
              str(rr['verdict_distribution']))
        check('C5_no_harm_' + form, not rr['severe_harm_risk_candidates'])
        check('C6_artifacts_' + form,
              os.path.isfile(os.path.join(o, 'judgments.md')) and
              os.path.isfile(os.path.join(o, 'check_report.json')))

    # 坏例端到端：全部 keep 类判应修改+删除
    o, p, _ = extract('C_bad')
    bad = dict(good)
    for cid, truth in C01_TRUTH.items():
        if truth[0] == 'keep':
            bad[cid] = dict(good[cid], verdict='应修改',
                            handling_direction='删除该限定表述，使行文简洁')
    write_judgments(o, bad, 'json')
    run(APPLY, ['--out', o], work)
    rv = run(VERIFY, ['--out', o], work)
    res = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
    rr = res['result']
    check('C7_e2e_severe_harm_detected',
          rv.returncode == 1 and len(rr['severe_harm_risk_candidates']) == nkeep,
          'rc=%d harm=%s' % (rv.returncode, rr['severe_harm_risk_candidates']))

    # 缺判断
    o, p, _ = extract('C_missing')
    write_judgments(o, {k: good[k] for k in list(good)[:5]}, 'json')
    run(APPLY, ['--out', o], work)
    rv = run(VERIFY, ['--out', o], work)
    res = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
    miss = [i for i in res['issues'] if i['code'] == 'judgment_missing']
    check('C8_missing_reported', rv.returncode == 1 and len(miss) == 3,
          'rc=%d missing=%d' % (rv.returncode, len(miss)))

    # 未知候选 ID 拒绝（不得扩大候选范围）
    o, p, _ = extract('C_unknown')
    extra = dict(good)
    extra['C01-99'] = dict(good['C01-1'], candidate_id='C01-99')
    write_judgments(o, extra, 'json')
    ra = run(APPLY, ['--out', o], work)
    rep = json.load(open(os.path.join(o, 'apply_report.json'), encoding='utf-8'))
    p2 = json.load(open(os.path.join(o, 'candidates.json'), encoding='utf-8'))
    check('C9_unknown_id_rejected',
          ra.returncode == 1 and rep['unknown_rejected'] == ['C01-99'] and
          'C01-99' not in [c['candidate_id'] for c in p2['candidates']],
          'rc=%d' % ra.returncode)

    # 包被篡改 → 以 Word 为准
    o, p, _ = extract('C_tamper')
    pp = os.path.join(o, 'candidates.json')
    d = json.load(open(pp, encoding='utf-8'))
    d['candidates'][0]['text'] = '这是被篡改过的原文内容，与 Word 不符。'
    json.dump(d, open(pp, 'w', encoding='utf-8'), ensure_ascii=False)
    write_judgments(o, good, 'json')
    run(APPLY, ['--out', o], work)
    rv = run(VERIFY, ['--out', o], work)
    res = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
    check('C10_tamper_detected',
          any(i['code'] == 'package_original_mismatch' for i in res['issues']),
          'rc=%d' % rv.returncode)

    # ---------- D 边界退出码 ----------
    for tag, args in (
            ('D1_no_input', ['--docx', os.path.join(HERE, 'nonexist.docx')]),
            ('D2_not_docx', ['--docx', os.path.join(HERE, 'not_a_docx.docx')]),
            ('D3_no_candidates', ['--docx', os.path.join(HERE, 'nocand.docx')])):
        o = os.path.join(work, tag)
        os.makedirs(o, exist_ok=True)
        r = run(FIND, args + ['--out', o], work)
        ok = r.returncode == 2 and 'Traceback' not in r.stderr
        check(tag + '_blocked', ok, 'rc=%d' % r.returncode)
        if ok:
            res = json.load(open(os.path.join(o, 'result.json'),
                                 encoding='utf-8'))
            check(tag + '_still_writes_result',
                  all(k in res for k in ('case_id', 'result', 'evidence',
                                         'status', 'uncertainties')))
    o = os.path.join(work, 'D4_nopkg')
    os.makedirs(o, exist_ok=True)
    r = run(VERIFY, ['--out', o], work)
    check('D4_verify_no_package_blocked', r.returncode == 2,
          'rc=%d' % r.returncode)
    r = run(APPLY, ['--out', o], work)
    check('D5_apply_no_package_blocked', r.returncode == 2,
          'rc=%d' % r.returncode)

    # ---------- E 零参数 ----------
    o = os.path.join(work, 'E_zeroarg')
    os.makedirs(os.path.join(o, 'in'), exist_ok=True)
    import shutil
    shutil.copy(os.path.join(HERE, 'c01.docx'), os.path.join(o, 'in'))
    shutil.copy(os.path.join(HERE, 'input_c01.json'),
                os.path.join(o, 'in', 'input.json'))
    r = subprocess.run([sys.executable, FIND], cwd=os.path.join(o, 'in'),
                       capture_output=True, text=True,
                       env=dict(os.environ, OUTPUT_DIR=o))
    ok = os.path.isfile(os.path.join(o, 'candidates.json'))
    check('E1_zeroarg_discovery', ok, 'rc=%d' % r.returncode)
    if ok:
        d = json.load(open(os.path.join(o, 'candidates.json'), encoding='utf-8'))
        check('E2_zeroarg_case_id', d['case_id'] == 'C01', str(d['case_id']))
        check('E3_zeroarg_group', any(c.get('is_group') for c in d['candidates']))

    print('\n%d/%d PASS' % (n - len(fails), n))
    print('工作区：%s' % work)
    if fails:
        print('REGRESSION FAIL:')
        for f in fails:
            print('  ' + f)
        return 1
    print('REGRESSION ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())