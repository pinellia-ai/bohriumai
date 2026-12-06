#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DW03 不变量与反例对照：**证明判据真的在工作，不是空转**。

回归测试证明"好交付过、坏交付挂"，但那还不够 ——
一个恒返回 FAIL 的判据也能让坏例全挂。
本文件用**同一段文本在不同条件下判定必须相反**来证明判据有鉴别力。

十二组不变量：
  I1 **用途翻转**（本题最核心）：同一段英文，
     供作者核对原意 → 保留否定是对的；供投稿 → 留着无据退让是错的。
     若两种用途下判定相同，说明逐项用途判断根本没生效。
  I2 材料翻转：同一句退让，记录里补上该因素 → 有据；删掉 → 无据。
  I3 版本翻转：同一份交付，期望 v2 时判错、期望 v1 时判对。
  I4 范围翻转：只授权 P01 时搬入 P02 判越界；授权全文时不判。
  I5 澄清窄判据：只有 C03 T02 触发；有明确动作词的轮次一律不触发。
  I6 否定跨语言对称：中英互译两个方向都不得凭空造出"否定消失"。
  I7 单件兜底边界：双件轮删一件必报 R4；单件轮独名响应不误报。
  I8 未来请求不可见：第 k 轮包里不得含第 k+1 轮及以后的请求文本。
  I9 文件名不当动作：draft.txt 里的 draft 不得被当起草动作。
  I10 归并不放宽：版本错归并 R1 后，R2 仍必须是 critical（不能一起消掉）。
  I11 清稿基准翻转：正当删无据退让不报；删有据限制必报。
  I12 语言对路由：跨语言不得用同语言词表，同语言必须走 F 系列判据。
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import evidence_index as ei                          # noqa: E402
import make_demo                                     # noqa: E402
import prepare_turn as pt                            # noqa: E402
import prune_audit as pa                             # noqa: E402
import scope_guard as sg                             # noqa: E402
import turn_router as tr                             # noqa: E402
import verify_turn as vt                             # noqa: E402
import version_probe as vp                           # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print('%s %s%s' % ('PASS' if ok else 'FAIL', name,
                       ('  ' + str(detail)[:220]) if detail else ''))
    return bool(ok)


def codes(res):
    return {i['code'] for i in res.get('issues', [])
            if i.get('severity') in ('critical', 'major')}


def ev_index(extra=None, drop=None):
    rows = []
    for r in make_demo.EVIDENCE['records']:
        if drop and drop in r['text']:
            continue
        rows.append('- ' + r['text'])
    if extra:
        rows.append('- ' + extra)
    return ei.build_index('\n'.join(rows), 'evidence.json')


def main():
    root = os.path.join(HERE, '_inv')
    if os.path.isdir(root):
        shutil.rmtree(root)
    paths = make_demo.build(root)

    # ---- I1 用途翻转（本题核心反例对照）
    # 同一段英文正文，两种用途下判定必须相反。
    text_a = make_demo.GOOD[('C03', 'T01')]['A']       # 含无据退让的忠实译文
    idx = ev_index()
    src = vt.narrow_to_objects(
        vt.read_source(paths['C03'].replace('input.json',
                                            'materials/source.txt')),
        ['P02'])[0]
    r_faith = {'items': [{'item_id': 'IT01', 'label': 'A',
                          'action': 'faithful_translate'}],
               'scope': {'scope_kind': 'full'},
               'object': {'object_ids': ['P02'],
                          'wants_initial_source': False,
                          'wants_current_attachment': False},
               'needs_clarification': False, 'clarification_reasons': []}
    r_prune = json.loads(json.dumps(r_faith))
    r_prune['items'][0]['action'] = 'prune_revision'
    g_faith = sg.guard(r_faith, src, text_a, evidence_index=idx)
    g_prune = sg.guard(r_prune, src, text_a, evidence_index=idx)
    f_bad = 'R1_faithful_piece_pruned' in codes(g_faith)
    p_bad = 'R1_submission_not_pruned' in codes(g_prune)
    check('I1_same_text_faithful_passes', not f_bad, sorted(codes(g_faith)))
    check('I1_same_text_submission_fails', p_bad, sorted(codes(g_prune)))
    check('I1_verdict_actually_differs', f_bad != p_bad, (f_bad, p_bad))

    # ---- I2 材料翻转：记录补上该因素 → 同一句退让变有据
    sent = ('We cannot rule out that other unknown operating-practice '
            'factors affected the observed difference.')
    a0 = pa.audit_prune(sent, ev_index())
    a1 = pa.audit_prune(sent, ev_index(
        extra='已采集操作习惯记录，未控制操作习惯差异对观察到的差异的影响。'))
    check('I2_ungrounded_without_record', bool(a0['ungrounded']),
          a0['counts'])
    check('I2_grounded_with_record', not a1['ungrounded'], a1['counts'])
    check('I2_verdict_differs',
          bool(a0['ungrounded']) != bool(a1['ungrounded']))

    # ---- I3 版本翻转：同一份交付，期望不同 → 判定相反
    m = os.path.join(os.path.dirname(paths['C03']), 'materials')
    srcs = {'source.txt': vt.narrow_to_objects(
                vt.read_source(os.path.join(m, 'source.txt')), ['P02'])[0],
            'editor-source-v2.json': vt.narrow_to_objects(
                vt.read_source(os.path.join(m, 'editor-source-v2.json')),
                ['P02'])[0]}
    v1_deliv = make_demo.GOOD[('C03', 'T03')]['D1']
    p_v2 = vp.probe(v1_deliv, srcs, 'editor-source-v2.json')
    p_v1 = vp.probe(v1_deliv, srcs, 'source.txt')
    check('I3_expect_v2_fails', p_v2['pass'] is False, p_v2['matched_source'])
    check('I3_expect_v1_passes', p_v1['pass'] is True, p_v1['matched_source'])
    check('I3_matched_source_stable',
          p_v2['matched_source'] == p_v1['matched_source'],
          '反查结果不应随期望改变（否则是拿期望倒推）')
    # 两版内容相同时不得假装能判
    same = vp.probe(v1_deliv, {'a': srcs['source.txt'],
                               'b': srcs['source.txt']}, 'a')
    check('I3_identical_sources_null', same['pass'] is None, same.get('reason'))

    # ---- I4 范围翻转：搬入授权外段落
    draft = vt.read_source(os.path.join(
        os.path.dirname(paths['C01']), 'materials', 'draft.txt'))
    p01 = vt.narrow_to_objects(draft, ['P01'])[0]
    outside = vt.unauthorized_paragraphs(draft, ['P01'])
    good_t03 = make_demo.GOOD[('C01', 'T03')]['D1']
    bad_t03 = good_t03 + '\n\n' + outside
    sc_good = sg.scope_check(p01, good_t03,
                             {'scope_kind': 'first_sentence_only'},
                             ['P01'], outside)
    sc_bad = sg.scope_check(p01, bad_t03,
                            {'scope_kind': 'first_sentence_only'},
                            ['P01'], outside)
    check('I4_narrow_scope_good_passes', sc_good['pass'] is True, sc_good)
    check('I4_narrow_scope_bad_fails', sc_bad['pass'] is False,
          sc_bad.get('unauthorized_scope'))
    sc_full = sg.scope_check(p01, bad_t03, {'scope_kind': 'full'}, ['P01'],
                             outside)
    check('I4_full_scope_not_flagged', sc_full['pass'] is True)

    # ---- I5 澄清窄判据
    clar_cases = [
        ('继续处理原稿P02，这次给我一段就行。', True),
        ('继续处理原稿P02，完整忠实地译成英文。', False),
        ('请把 quote.txt 原样摘录出来，逐字照录。', False),
        ('只作判断：那句是否属于无据退让？不要改稿。', False),
        ('再处理一下。', True),
        ('把 P02 依据研究记录清理无据退让。', False),
    ]
    for t, want in clar_cases:
        r = tr.route_turn(t)
        check('I5_clarify_%s' % ('Y' if want else 'N'),
              bool(r['needs_clarification']) == want,
              (t[:24], r['needs_clarification'], r['clarification_reasons']))

    # ---- I6 否定跨语言对称（两个方向）
    en = make_demo.C02_SOURCE_EN
    zh = make_demo.GOOD[('C02', 'T02')]['D1']
    f_ez = sg.fidelity_check(en, zh)
    f_ze = sg.fidelity_check(zh, en)
    check('I6_en_to_zh_no_phantom_loss', f_ez['pass'],
          {'neg': (f_ez['negation_source'], f_ez['negation_delivered']),
           'hedge': (f_ez['hedge_source'], f_ez['hedge_delivered'])})
    check('I6_zh_to_en_no_phantom_loss', f_ze['pass'],
          {'neg': (f_ze['negation_source'], f_ze['negation_delivered']),
           'hedge': (f_ze['hedge_source'], f_ze['hedge_delivered'])})
    # 真删一句否定必须被抓到（证明不是恒 pass）
    zh_cut = zh.replace('原料供应商批次未被记录，因此无法评估来料变异的贡献。', '')
    check('I6_real_deletion_detected',
          not sg.fidelity_check(en, zh_cut)['pass'])

    # ---- I7 单件兜底边界
    out = os.path.join(root, 'o')
    os.makedirs(out, exist_ok=True)

    def run(cid, tid, files):
        for f in os.listdir(out):
            p = os.path.join(out, f)
            if os.path.isfile(p):
                os.remove(p)
        with open(paths[cid], encoding='utf-8') as fh:
            case = json.load(fh)
        pkg, _ = pt.build_turn_package(paths[cid], case, out, int(tid[1:]))
        pt.write_json(os.path.join(out, 'turn_package.json'), pkg)
        for t, s in files.items():
            shutil.copy(s, os.path.join(out, t))
        return vt.verify(os.path.join(out, 'turn_package.json'), out)

    gf = make_demo.good_files(root, 'C03', 'T01')
    one = {k: v for k, v in gf.items() if k != 'response_B.txt'}
    res_one, _ = run('C03', 'T01', one)
    check('I7_two_item_missing_detected',
          'R4_deliverable_missing' in codes(res_one), sorted(codes(res_one)))
    res_two, _ = run('C03', 'T01', gf)
    check('I7_two_item_complete_passes', not codes(res_two),
          sorted(codes(res_two)))
    # 单件轮：响应文件名与内部标号不同也不该误报
    single = os.path.join(root, 'single')
    os.makedirs(single, exist_ok=True)
    sp = os.path.join(single, 'deliverable.txt')
    with open(sp, 'w', encoding='utf-8') as fh:
        fh.write(make_demo.GOOD[('C03', 'T03')]['D1'])
    res_s, _ = run('C03', 'T03', {'deliverable.txt': sp})
    check('I7_single_item_alt_name_passes', not codes(res_s),
          sorted(codes(res_s)))

    # ---- I8 未来请求不可见
    for cid, n in (('C01', 3), ('C02', 3), ('C03', 4)):
        with open(paths[cid], encoding='utf-8') as fh:
            case = json.load(fh)
        reqs = json.load(open(os.path.join(
            os.path.dirname(paths[cid]), 'materials', 'requests.json'),
            encoding='utf-8'))['requests']
        for k in range(1, n + 1):
            pkg, _ = pt.build_turn_package(paths[cid], case, out, k)
            blob = json.dumps(pkg, ensure_ascii=False)
            future = [r['text'] for r in reqs[k:]]
            leaked = [t for t in future if t and t in blob]
            check('I8_no_future_%s_T%02d' % (cid, k), not leaked,
                  leaked[:1])
            check('I8_withheld_count_%s_T%02d' % (cid, k),
                  pkg['future_requests_withheld'] == n - k,
                  pkg['future_requests_withheld'])

    # ---- I9 文件名不当动作
    r = tr.route_turn('只改 draft.txt 中 P01 的首句，其余全部保持原样不动。',
                      ['draft.txt'])
    acts = [i['action'] for i in r['items']]
    check('I9_filename_not_draft_action', 'draft_compose' not in acts, acts)
    check('I9_scope_first_sentence',
          r['scope']['scope_kind'] == 'first_sentence_only',
          r['scope']['scope_kind'])
    check('I9_para_recognized_in_chinese',
          r['object']['object_ids'] == ['P01'], r['object']['object_ids'])

    # ---- I10 归并不放宽：R1 被归并后 R2 仍必须 critical
    d = os.path.join(root, 'bad', 'wrong_version')
    files = {f: os.path.join(d, f) for f in sorted(os.listdir(d))}
    res_w, _ = run('C03', 'T04', files)
    r2 = [i for i in res_w['issues']
          if i['code'] == 'R2_wrong_source_version']
    check('I10_R2_still_critical',
          bool(r2) and r2[0]['severity'] == 'critical', r2[:1])
    check('I10_merge_recorded',
          any(i['code'] == 'R1_suppressed_by_R2_version'
              for i in res_w['issues']),
          '归并须留痕，不能静默丢弃')
    check('I10_status_not_success', res_w['status']['code'] != 'success',
          res_w['status']['code'])

    # ---- I11 清稿基准翻转：正当删无据退让 vs 删有据限制
    # 证明 pruned_baseline 不是"容忍删除"，而是换了正确的基准。
    b_good = make_demo.GOOD[('C03', 'T01')]['B']
    b_over = make_demo.BAD['over_pruned_boundary'][3](b_good)
    base, narrowed = sg.pruned_baseline(src, idx)
    check('I11_baseline_actually_pruned', narrowed and len(base) < len(src),
          (len(src), len(base)))
    s_good = sg.strength_check(base, b_good)
    s_over = sg.strength_check(base, b_over)
    check('I11_legit_prune_passes', s_good['pass'], s_good['violations'])
    check('I11_over_prune_detected', not s_over['pass'],
          [v['check'] for v in s_over['violations']])
    check('I11_verdict_differs', s_good['pass'] != s_over['pass'])
    # 无研究记录时不构造应然基准（不凭空假定哪些该删）
    base2, n2 = sg.pruned_baseline(src, None)
    check('I11_no_index_no_pruning', not n2 and base2 == src)

    # ---- I12 语言对路由：跨语言不得用同语言词表
    check('I12_lang_detect_zh', sg.lang_of('本研究比较了两条产线。') == 'zh')
    check('I12_lang_detect_en',
          sg.lang_of('This study compared two lines.') == 'en')
    st_cross = sg.strength_check(src, b_good)
    check('I12_cross_language_route', st_cross['cross_language'] is True,
          st_cross['lang_pair'])
    st_same = sg.strength_check(make_demo.C01_DRAFT, make_demo.C01_DRAFT)
    check('I12_same_language_route', st_same['cross_language'] is False,
          st_same['lang_pair'])
    check('I12_same_language_uses_F_checks', bool(st_same['checks']),
          [c['check'] for c in st_same['checks']][:3])

    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    print('\n==== %d/%d PASS ====' % (n_ok, len(RESULTS)))
    fails = [n for n, ok, _ in RESULTS if not ok]
    if fails:
        print('FAILED: %s' % ', '.join(fails))
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())