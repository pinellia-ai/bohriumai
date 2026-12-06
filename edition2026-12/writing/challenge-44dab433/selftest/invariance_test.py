#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不变量测试：证明判据**真的在工作**，不是恒真/恒假的摆设。

只测正例证明不了判据有效。这里逐项构造反例对照：
  I1 判据非恒真：把必保限定删掉，必保核验必须从 pass 翻成 fail
  I2 判据非恒假：把多余退让留着不清，多余核验必须报 retained
  I3 材料锚定有效：同一句退让，在「记录有该因素」与「记录无该因素」
     两种材料下必须得到**相反**的判定（这是本题的核心判据）
  I4 保护不依赖词表：记录里写出的限制即使措辞完全改写，仍须保住
  I5 分句粒度有效：一句多限制里删任意一条，必须报出**那一条**
  I6 数值锚定材料：材料有据的数值复述不算虚构，材料无据的必须报
  I7 跨种子字节一致
  I8 输入只读
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, HERE)

import make_demo                                    # noqa: E402
import defense_scan as ds                           # noqa: E402
import evidence_index as ei                         # noqa: E402
import verify_revision as vr                        # noqa: E402

R = []


def check(name, cond, detail=''):
    R.append((name, bool(cond), detail))
    print('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                       ('  <<< ' + str(detail)) if not cond else ''))


def main():
    work = tempfile.mkdtemp(prefix='d44_inv_')
    demo = os.path.join(work, 'demo')
    make_demo.build(demo)
    ev2 = ei.read_text(os.path.join(demo, 'cases', 'C02', 'materials',
                                    'evidence.md'))
    or2 = ei.read_text(os.path.join(demo, 'cases', 'C02', 'materials',
                                    'original.txt'))
    good2 = ei.read_text(os.path.join(demo, 'revisions', 'good_C02.txt'))
    idx2 = ei.build_index(ev2)
    scan2 = ds.scan(or2, idx2)

    # ---- I1 判据非恒真
    print('\n--- I1 必保判据非恒真 ---')
    ok_rows = vr.protected_still_present(scan2['protected'], good2)
    check('I1_good_all_pass', all(p['pass'] for p in ok_rows))
    bad = ei.read_text(os.path.join(demo, 'revisions',
                                    'bad_design_deleted.txt'))
    bad_rows = vr.protected_still_present(scan2['protected'], bad)
    check('I1_bad_flips_to_fail', any(not p['pass'] for p in bad_rows),
          [p['sentence_id'] for p in bad_rows if not p['pass']])

    # ---- I2 多余判据非恒假
    print('\n--- I2 多余判据非恒假 ---')
    kept = vr.redundancy_handled(scan2['candidates'], or2)
    check('I2_unrevised_all_retained',
          all(x['state'] == 'retained' for x in kept),
          [x['state'] for x in kept])
    cleaned = vr.redundancy_handled(scan2['candidates'], good2)
    check('I2_revised_all_removed',
          all(x['state'] != 'retained' for x in cleaned),
          [x['state'] for x in cleaned])

    # ---- I3 材料锚定：同句在不同材料下判定相反（本题核心）
    print('\n--- I3 材料锚定有效性（核心反例对照）---')
    sent = '不能排除其他潜在的合并用药因素影响了观察到的改善。'
    # 材料 A：记录里**没有**合并用药相关限制 → 应判 D1
    ev_a = ev2.replace('- 未采集合并用药的完整记录。', '')
    idx_a = ei.build_index(ev_a)
    ra = ds.scan(sent, idx_a)
    d1_a = any(c['kind'] == 'D1_ungrounded_doubt' for c in ra['candidates'])
    # 材料 B：记录里**明确写出**该限制且共享实义锚点 → 不应判 D1
    ev_b = ev2.replace(
        '- 未采集合并用药的完整记录。',
        '- 未采集合并用药的完整记录，无法排除合并用药因素对观察到的改善的影响。')
    idx_b = ei.build_index(ev_b)
    rb = ds.scan(sent, idx_b)
    d1_b = any(c['kind'] == 'D1_ungrounded_doubt' for c in rb['candidates'])
    check('I3_ungrounded_material_flags_D1', d1_a, ra['candidates'])
    check('I3_grounded_material_no_D1', not d1_b, rb['candidates'])
    check('I3_verdict_actually_differs', d1_a != d1_b, (d1_a, d1_b))

    # ---- I4 措辞改写不触发误报
    print('\n--- I4 语义等价改写不误报 ---')
    reworded = good2.replace(
        '本研究为非随机设计，无法排除适应证偏倚对组间比较的影响',
        '本研究未做随机化分组，适应证偏倚对组间比较的影响无法排除')
    rows = vr.protected_still_present(scan2['protected'], reworded)
    design = [p for p in rows if p['kind'] == 'design_boundary']
    check('I4_reworded_design_still_pass',
          all(p['pass'] for p in design),
          [(p['sentence_id'], p['clauses_lost']) for p in design
           if not p['pass']])

    # ---- I5 分句粒度：删哪条报哪条
    print('\n--- I5 分句粒度定位 ---')
    for frag, label in (
        ('未采集合并用药的完整记录。', 'medication'),
        ('随访仅 24 周，长期结局未观察；', 'followup'),
        ('样本量估算仅针对主要终点的主效应，未对亚组交互作用设定功效；', 'power'),
    ):
        cut = good2.replace(frag, '')
        rows = vr.protected_still_present(scan2['protected'], cut)
        lost = [c for p in rows for c in p['clauses'] if not c['pass']]
        hit = any(frag.strip('；。').split('，')[0][:6] in c['clause']
                  for c in lost)
        check('I5_%s_located' % label, hit,
              [c['clause'] for c in lost])

    # ---- I6 数值锚定材料而非原稿计数
    print('\n--- I6 数值锚定材料 ---')
    repeat = good2 + '\n本研究随访 24 周。'
    fab = good2 + '\n补充分析显示效应量达到 0.85。'
    for txt, label, want_flag in ((repeat, 'repeat_grounded', False),
                                  (fab, 'fabricated', True)):
        added = []
        import fidelity_check as fc
        f1 = fc.f1_numbers(or2, txt)
        for v in f1.get('added_values', []):
            if not ei.lookup(idx2, 'num:' + str(v)):
                added.append(v)
        check('I6_%s' % label, bool(added) == want_flag, added)

    # ---- I7 跨种子（同目录 + 重置输入）
    print('\n--- I7 跨种子字节一致 ---')
    import subprocess
    S = os.path.join(ROOT, 'scripts')
    out = os.path.join(work, 'seed')
    hs = []
    for seed in ('1', '999'):
        if os.path.isdir(out):
            shutil.rmtree(out)
        env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONPATH=S)
        subprocess.run([sys.executable, os.path.join(S, 'prepare_edit.py'),
                        '--case', os.path.join(demo, 'cases', 'C03',
                                               'case.json'),
                        '--out', out], env=env, cwd=S,
                       capture_output=True)
        shutil.copy(os.path.join(demo, 'revisions', 'good_C03.txt'),
                    os.path.join(out, 'revision.txt'))
        subprocess.run([sys.executable, os.path.join(S, 'verify_revision.py'),
                        '--out', out], env=env, cwd=S, capture_output=True)
        blob = ''.join(open(os.path.join(out, n), encoding='utf-8').read()
                       for n in ('result.json', 'defense_scan.json'))
        hs.append(ei.hashlib.sha256(blob.encode()).hexdigest())
    check('I7_cross_seed_identical', hs[0] == hs[1], hs)

    # ---- I8 输入只读
    print('\n--- I8 输入只读 ---')
    paths = [os.path.join(demo, 'cases', c, 'materials', f)
             for c in ('C01', 'C02', 'C03')
             for f in ('evidence.md', 'original.txt')]
    before = {p: ei.hashlib.sha256(open(p, 'rb').read()).hexdigest()
              for p in paths}
    for c in ('C01', 'C02', 'C03'):
        o = os.path.join(work, 'ro_' + c)
        env = dict(os.environ, PYTHONPATH=S)
        subprocess.run([sys.executable, os.path.join(S, 'prepare_edit.py'),
                        '--case', os.path.join(demo, 'cases', c, 'case.json'),
                        '--out', o], env=env, cwd=S, capture_output=True)
        shutil.copy(os.path.join(demo, 'revisions', 'good_%s.txt' % c),
                    os.path.join(o, 'revision.txt'))
        subprocess.run([sys.executable, os.path.join(S, 'verify_revision.py'),
                        '--out', o], env=env, cwd=S, capture_output=True)
    after = {p: ei.hashlib.sha256(open(p, 'rb').read()).hexdigest()
             for p in paths}
    check('I8_inputs_untouched', before == after)

    bad = [x for x in R if not x[1]]
    print('\n==== %d/%d PASS ====' % (len(R) - len(bad), len(R)))
    for n, _, d in bad:
        print('  FAIL %s %s' % (n, d))
    shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())