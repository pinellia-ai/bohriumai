#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不变量 / 反例对照测试：证明判据**真的在判别**，不是恒真恒假。

坏例测试证明"坏的会被抓"，本测试证明**同一条判据在条件翻转时结论也翻转**。
若某判据在正反两种输入下给出相同结论，它就是空转的。

每组不变量都成对：正条件 → 期望 A，反条件 → 期望 B，且 A != B。
本文件随提交包分发，供评审零参数复跑。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))

import build_terms as bt      # noqa: E402
import term_core as tc        # noqa: E402
import verify_terms as vt     # noqa: E402

RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print('%s %s%s' % ('OK  ' if cond else 'FAIL', name,
                       ('  ' + str(detail)[:110]) if not cond else ''))


DEF_Q = 'Pore with width not exceeding about 2.0 nm (20 Å).'
USE_Q = 'The hysteresis loop of the sample was classified as H2 type.'


def i1_support_grade_flips():
    """I1 同一术语：有定义句 vs 仅用法句 → 档位必须不同。"""
    a = tc.classify_support(DEF_Q, '微孔', 'micropore')['support_type']
    b = tc.classify_support(USE_Q, '微孔', 'micropore')['support_type']
    check('I1_support_grade_flips', a == 'definition' and b == 'term_usage',
          (a, b))


def i2_status_flips():
    """I2 同一术语：定义级证据 vs 仅用法级 → collected/pending 必须翻转。"""
    d = tc.term_status([{'evidence_id': 'X', 'support_type': 'definition'}])
    u = tc.term_status([{'evidence_id': 'X', 'support_type': 'term_usage'}])
    check('I2_status_flips',
          d['status'] == 'collected' and u['status'] == 'pending',
          (d['status'], u['status']))


def i3_verbatim_flips():
    """I3 同一 quote：材料里有 vs 材料里没有 → 逐字判定必须翻转。"""
    pool = [DEF_Q]
    yes = tc.quote_verbatim(DEF_Q, pool)['verbatim']
    no = tc.quote_verbatim('该文献指出微孔是指小孔。', pool)['verbatim']
    check('I3_verbatim_flips', yes and not no, (yes, no))


def i4_dedupe_flips():
    """I4 同一对来源：同 work_id vs 不同 work_id → 去重结果必须翻转。"""
    same = [{'source_id': 'A', 'work_id': 'W'},
            {'source_id': 'B', 'work_id': 'W'}]
    diff = [{'source_id': 'A', 'work_id': 'W1'},
            {'source_id': 'B', 'work_id': 'W2'}]
    a, b = tc.dedupe_sources(same)['count'], tc.dedupe_sources(diff)['count']
    check('I4_dedupe_flips', a == 1 and b == 2, (a, b))


def i5_distinct_concept_guard():
    """I5 词形相近但概念不同 → 必须拒绝合并；同概念词形 → 允许。"""
    d1, _ = bt.concepts_distinct('specific surface area',
                                 'Brunauer–Emmett–Teller surface area')
    d2, _ = bt.concepts_distinct('micropore', 'micropores')
    check('I5_distinct_guard_flips', d1 and not d2, (d1, d2))


def i6_defines_this_term():
    """I6 含该词的定义句：定义的是本术语 vs 别的术语 → 必须翻转。"""
    own = bt.defines_this_term(
        'pores with widths not exceeding about 2 nm are called micropores.',
        'micropore')
    other = bt.defines_this_term(
        'Porosity is defined as the ratio of the total pore volume to the '
        'volume of the particle or agglomerate.', 'total pore volume')
    check('I6_defines_subject_flips', own and not other, (own, other))


def i7_word_form_matching():
    """I7 单复数：词形归一后命中 vs 不同概念不得命中。"""
    a = tc.term_present('micropore', 'the micropores were filled')
    b = tc.term_present('micropore', 'the mesopores were filled')
    check('I7_word_form_flips', a and not b, (a, b))


def i8_named_variant():
    """I8 专名展开式：全名都在 vs 只提部分人名 → 必须翻转。"""
    full = ('the Brunauer, Emmett, and Teller model for surface area '
            'determination')
    part = 'Brunauer and Emmett proposed a surface area model'
    a = tc.named_variant_present('Brunauer–Emmett–Teller surface area', full)
    b = tc.named_variant_present('Brunauer–Emmett–Teller surface area', part)
    check('I8_named_variant_flips', a and not b, (a, b))


def i9_reading_scope_states():
    """I9 阅读范围：整条读完 vs 仅摘要 vs 未知 → 三档必须可分。"""
    def f(scope):
        return bt.access_limitations(
            {'sources': [{'source_id': 'X', 'reading_scope': scope}]})[0][
                'full_text_obtained']
    a, b, c = f('词条正文（整条读完）'), f('abstract only'), f('unknown scope')
    check('I9_scope_three_way', a is True and b is False and c is None,
          (a, b, c))


def i10_verifier_not_self_certifying():
    """I10 **核验器不采信自报**：产物同时改 quote 与 sources 也不能自证。

    这是防"假核验"的关键不变量：若核验器拿产物自报的 sources.json
    当基准，产物把两边一起改就会通过。
    """
    import shutil
    import tempfile
    root = os.path.join(os.path.dirname(HERE), 'resources',
                        'frozen_materials', 'cases')
    cp = os.path.join(root, 'C02', 'input.json')
    case = json.load(open(cp, encoding='utf-8'))
    pkg, _ = __import__('prepare_terms').build_package(cp, case, '/tmp/w25inv')
    good = '/tmp/w25inv/C02'
    if not os.path.isdir(good):
        check('I10_verifier_not_self_certifying', False, 'no run output')
        return
    tmp = tempfile.mkdtemp(prefix='w25inv_')
    dst = os.path.join(tmp, 'C02')
    shutil.copytree(good, dst)
    base = vt.verify(pkg, dst)
    # 同时篡改 evidence.quote 与产物 sources.json 的 excerpts
    e = json.load(open(os.path.join(dst, 'evidence.json'), encoding='utf-8'))
    fake = '该文献指出微孔是指孔径小于两纳米的孔道结构。'
    e['evidence'][0]['quote'] = fake
    json.dump(e, open(os.path.join(dst, 'evidence.json'), 'w',
                      encoding='utf-8'), ensure_ascii=False)
    s = json.load(open(os.path.join(dst, 'sources.json'), encoding='utf-8'))
    s['sources'][0]['excerpts'][0]['quote'] = fake
    json.dump(s, open(os.path.join(dst, 'sources.json'), 'w',
                      encoding='utf-8'), ensure_ascii=False)
    bad = vt.verify(pkg, dst)
    check('I10_verifier_not_self_certifying',
          base['pass'] and not bad['pass'], (base['pass'], bad['pass']))
    shutil.rmtree(tmp, ignore_errors=True)


def i11_no_padding():
    """I11 目标条数：材料够 vs 材料不够 → 不得编造补齐。"""
    root = os.path.join(os.path.dirname(HERE), 'resources',
                        'frozen_materials', 'cases')
    cp = os.path.join(root, 'C02', 'input.json')
    case = json.load(open(cp, encoding='utf-8'))
    pt = __import__('prepare_terms')
    pkg, _ = pt.build_package(cp, case, '/tmp/w25inv')
    normal = bt.run_build(pkg)
    # 把目标抬到远超材料能支撑的数
    pkg2 = dict(pkg)
    pkg2['target_term_count'] = 50
    greedy = bt.run_build(pkg2)
    check('I11_no_padding',
          len(greedy['terms']) == len(normal['terms'])
          and any(i['code'] == 'below_target_count' for i in greedy['issues']),
          (len(normal['terms']), len(greedy['terms'])))


def i12_blocked_still_emits():
    """I12 材料缺失：仍须落齐七产物（不得零产物）。"""
    import emit_terms as et
    pkg = {'case_id': 'CX', 'mode': 'audit', 'status': 'blocked',
           'issues': [{'code': 'source_index_missing', 'severity': 'blocked',
                       'detail': 'x'}],
           'sources': {'sources': []}, 'source_cards': {}, 'scope': [],
           'target_term_count': 6, 'network_policy': 'offline_materials_only',
           'domain': 'd', 'subfield': 's'}
    d = '/tmp/w25inv_blocked'
    import shutil
    shutil.rmtree(d, ignore_errors=True)
    et.emit(pkg, et.empty_result(pkg), d, ['test'], 0.0)
    files = sorted(os.listdir(d))
    ok = all(f in files for f in et.SEVEN)
    check('I12_blocked_still_emits', ok, files)


def main():
    for fn in (i1_support_grade_flips, i2_status_flips, i3_verbatim_flips,
               i4_dedupe_flips, i5_distinct_concept_guard,
               i6_defines_this_term, i7_word_form_matching,
               i8_named_variant, i9_reading_scope_states,
               i10_verifier_not_self_certifying, i11_no_padding,
               i12_blocked_still_emits):
        fn()
    bad = [n for n, ok, _ in RESULTS if not ok]
    print('\nINVARIANCE %d/%d PASS' % (len(RESULTS) - len(bad), len(RESULTS)))
    if bad:
        print('FAILED: ' + ', '.join(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())