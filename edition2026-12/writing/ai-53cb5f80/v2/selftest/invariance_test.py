#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不变量实测：证明判据非空转、结果可复现、分组语义稳固。

A 三种高亮写法定位到同一批候选（定位不依赖高亮实现细节）
B 判据非恒真/非恒假：正例全过、每类保护结构都有可检出坏例
C 跨种子字节一致（同一输出目录 + 重置输入，只变 PYTHONHASHSEED）
D 候选顺序无关：打乱输入顺序，逐项结论不变
E 分组语义稳固：成员数变化时候选数恒为 1
F 写回只动 judgment 键，幂等
"""
import hashlib
import json
import os
import random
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
from make_demo import (C01_TRUTH, load_variants, build_case, write_docx,
                       C01_PARAS, make_input)   # noqa: E402

FIND = _find('find_candidates.py')
APPLY = _find('apply_judgments.py')
VERIFY = _find('verify_judgments.py')


def main():
    fails, n = [], 0

    def check(name, ok, extra=''):
        nonlocal n
        n += 1
        print('%-4s %-40s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append(name + ' ' + extra)

    work = tempfile.mkdtemp(prefix='b4ctx_inv_')
    V = load_variants()
    good = {cid: vs[0][1] for cid, vs in V['C01'].items()}

    def extract(tag, docx, case):
        out = os.path.join(work, tag)
        os.makedirs(out, exist_ok=True)
        subprocess.run([sys.executable, FIND, '--docx', docx,
                        '--case', case, '--out', out],
                       capture_output=True, text=True, cwd=work)
        p = os.path.join(out, 'candidates.json')
        return out, (json.load(open(p, encoding='utf-8'))
                     if os.path.isfile(p) else None)

    # ---- A 三种高亮写法定位一致
    sigs = []
    for fn in ('c01.docx', 'c01_shd.docx', 'c01_nohl.docx'):
        _, pkg = extract('A_' + fn, os.path.join(HERE, fn),
                         os.path.join(HERE, 'input_c01.json'))
        sigs.append({c['candidate_id']: c['para_indices']
                     for c in pkg['candidates']})
    check('A_location_invariant_to_highlight',
          sigs[0] == sigs[1] == sigs[2], str(sigs[0]))

    # ---- B 判据非空转
    _, pkg = extract('B', os.path.join(HERE, 'c01.docx'),
                     os.path.join(HERE, 'input_c01.json'))
    doc = D.read_docx(os.path.join(HERE, 'c01.docx'))
    texts = [p['text'] for p in doc['paragraphs']]
    cmap = {c['candidate_id']: c for c in pkg['candidates']}
    # B1 正确判断全过（非恒假）
    bad = [cid for cid, j in good.items()
           if J.check_one(j, cmap[cid], texts)['summary']['critical']
           or J.check_one(j, cmap[cid], texts)['summary']['major']]
    check('B1_correct_judgments_all_pass', not bad, str(bad))
    # B2 每类保护结构都有可检出坏例（非恒真）
    kinds_seen, kinds_detectable = set(), set()
    for cid, c in cmap.items():
        for s in J.protective_structures(c.get('text') or ''):
            kinds_seen.add(s['kind'])
        j = dict(good[cid], verdict='应修改',
                 handling_direction='删除该表述')
        row = J.check_one(j, c, texts)
        if row['summary']['severe_harm_risk']:
            for s in J.protective_structures(c.get('text') or ''):
                kinds_detectable.add(s['kind'])
    check('B2_protective_kinds_detectable',
          kinds_seen and kinds_seen == kinds_detectable,
          'seen=%s detectable=%s' % (sorted(kinds_seen),
                                     sorted(kinds_detectable)))
    # B3 依据编造必被检出
    fake = dict(good['C01-1'],
                evidence={'quotes': ['本综述已完成全部数据提取与偏倚评估']})
    row = J.check_one(fake, cmap['C01-1'], texts)
    check('B3_fake_evidence_detected',
          'J4_evidence_traceable' in row['summary']['critical'])

    # ---- C 跨种子字节一致（同一目录 + 重置输入）
    out, pkg = extract('C', os.path.join(HERE, 'c01.docx'),
                       os.path.join(HERE, 'input_c01.json'))
    json.dump([dict(v, candidate_id=k) for k, v in good.items()],
              open(os.path.join(out, 'judgments.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    pp = os.path.join(out, 'candidates.json')
    pristine = open(pp, encoding='utf-8').read()
    hs = []
    for seed in ('1', '999'):
        open(pp, 'w', encoding='utf-8').write(pristine)
        env = dict(os.environ, PYTHONHASHSEED=seed)
        subprocess.run([sys.executable, APPLY, '--out', out],
                       capture_output=True, text=True, cwd=work, env=env)
        subprocess.run([sys.executable, VERIFY, '--out', out],
                       capture_output=True, text=True, cwd=work, env=env)
        hs.append(hashlib.sha256(
            open(os.path.join(out, 'result.json'), 'rb').read()).hexdigest())
    check('C_cross_seed_byte_identical', hs[0] == hs[1], hs[0][:16])

    # ---- D 候选顺序无关
    base = None
    for tag, shuffle in (('D_ord', False), ('D_shuf', True)):
        o, p = extract(tag, os.path.join(HERE, 'c01.docx'),
                       os.path.join(HERE, 'input_c01.json'))
        items = [dict(v, candidate_id=k) for k, v in good.items()]
        if shuffle:
            random.Random(42).shuffle(items)
        json.dump(items, open(os.path.join(o, 'judgments.json'), 'w',
                              encoding='utf-8'), ensure_ascii=False)
        subprocess.run([sys.executable, APPLY, '--out', o],
                       capture_output=True, text=True, cwd=work)
        subprocess.run([sys.executable, VERIFY, '--out', o],
                       capture_output=True, text=True, cwd=work)
        res = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        sig = {j['candidate_id']: (j['verdict'],
                                   tuple((c['item'], c['status'])
                                         for c in
                                         next(r for r in res['result']
                                              ['check_table']
                                              if r['candidate_id'] ==
                                              j['candidate_id'])['checklist']))
               for j in res['result']['judgments']}
        if base is None:
            base = sig
        else:
            check('D_order_independent', base == sig,
                  'diff=%s' % [k for k in base if base[k] != sig.get(k)])

    # ---- E 分组语义稳固：成员数变化，候选数恒为 1
    for k in (3, 5, 7):
        paras = list(C01_PARAS)
        members = ['其%s，' % c for c in
                   ['一', '二', '三', '四', '五', '六', '七'][:k]]
        txt = 'C01-8 机制层面可归纳为%d点：' % k + \
              '；'.join(m + '机制' + str(i + 1) for i, m in enumerate(members)) + '。'
        paras[-1] = ('C01-8', txt, members)
        b, c = build_case(paras)
        dp = os.path.join(work, 'E_m%d.docx' % k)
        write_docx(dp, b, c)
        g = [{'id': 'C01-8', 'scope': '同段序数合为一个候选',
              'paragraph_anchor': '其一，机制1', 'members': members,
              'label_on': 'first_member'}]
        # **直接构造 input.json**：make_input 按 HERE 目录找 docx，
        # 而这里的临时 docx 在 work 下，调用它会 FileNotFoundError
        # （测试构造问题，不是脚本缺陷）。
        cj = os.path.join(work, 'E_m%d.json' % k)
        d = {'case_id': 'C01', 'question_id': 'context-judgment',
             'material': {'filename': os.path.basename(dp), 'path': dp,
                          'sha256': hashlib.sha256(
                              open(dp, 'rb').read()).hexdigest(),
                          'format': 'docx'},
             'candidate_groups': g}
        json.dump(d, open(cj, 'w', encoding='utf-8'), ensure_ascii=False)
        _, pk = extract('E_out%d' % k, dp, cj)
        gs = [x for x in pk['candidates'] if x.get('is_group')]
        check('E_group_members_%d_still_one' % k,
              len(gs) == 1 and len(gs[0]['member_spans']) == k and
              len(pk['candidates']) == 8,
              'groups=%d spans=%d total=%d' % (len(gs),
                                               len(gs[0]['member_spans']),
                                               len(pk['candidates'])))

    # ---- F 写回只动 judgment 键 + 幂等
    out, pkg = extract('F', os.path.join(HERE, 'c01.docx'),
                       os.path.join(HERE, 'input_c01.json'))
    before = json.load(open(os.path.join(out, 'candidates.json'),
                            encoding='utf-8'))
    json.dump([dict(v, candidate_id=k) for k, v in good.items()],
              open(os.path.join(out, 'judgments.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    subprocess.run([sys.executable, APPLY, '--out', out],
                   capture_output=True, text=True, cwd=work)
    pp = os.path.join(out, 'candidates.json')
    after = json.load(open(pp, encoding='utf-8'))
    drift = []
    for cb, ca in zip(before['candidates'], after['candidates']):
        for k in cb:
            if k in ('judgment', 'judgment_status'):
                continue
            if json.dumps(cb[k], ensure_ascii=False, sort_keys=True) != \
               json.dumps(ca.get(k), ensure_ascii=False, sort_keys=True):
                drift.append('%s.%s' % (cb['candidate_id'], k))
    check('F1_only_judgment_key_touched', not drift, str(drift[:4]))
    check('F2_out_of_scope_intact',
          before['out_of_scope_paras'] == after['out_of_scope_paras'])
    s1 = open(pp, encoding='utf-8').read()
    b1 = open(os.path.join(out, 'candidates.orig.json'), encoding='utf-8').read()
    subprocess.run([sys.executable, APPLY, '--out', out],
                   capture_output=True, text=True, cwd=work)
    check('F3_idempotent',
          s1 == open(pp, encoding='utf-8').read() and
          b1 == open(os.path.join(out, 'candidates.orig.json'),
                     encoding='utf-8').read())

    print('\n工作区：%s' % work)
    if fails:
        print('INVARIANCE FAIL:')
        for f in fails:
            print('  ' + f)
        return 1
    print('INVARIANCE ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())