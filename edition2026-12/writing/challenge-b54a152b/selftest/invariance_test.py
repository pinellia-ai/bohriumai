#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不变量测试：证明判据**真的在工作**，不是恒真/恒假的摆设。

只测正例证明不了判据有效（G03/G04 的经验：必须造反例对照）。
本题（起草）与改稿题方向相反，反例对照也不同：

  I1 A1 材料锚定有效：同一句「本研究未控制 X」，在
     「记录无该限制」与「记录明确报告该限制」两种材料下判定**相反**
     —— 这是本题的核心判据。判据若恒真，真实限制也会被判违规；
     若恒假，虚构缺陷永远检不出。
  I2 A2 判据非恒假：好稿零 A2，坏稿必报 A2。
  I3 提纲分诊有效：同一条提纲文本，标签从 [已报告] 改成 [待核实]，
     source_state 必须从 fact 翻成 open（显式标签优先级最高）。
  I4 A3 否定语境不误报：「而非已验证」是在**否认**完成，属正确边界表达；
     「我们已验证」才是违规。两者判定必须相反。
  I5 A4 漏写定位：删哪条必保项，必须报出**那一条**的 fact_id。
  I6 A4 允许措辞改写：插虚词（「亦」「均」）不得报必保缺失。
  I7 数值锚定**全部材料**：只在提纲里的 52 周不算虚构；
     所有材料都没有的 0.85 必须报虚构。
  I8 跨种子字节一致。
  I9 输入只读。
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
S = os.path.join(ROOT, 'scripts')
sys.path.insert(0, S)
sys.path.insert(0, HERE)

import make_demo                                    # noqa: E402
import draft_audit as da                            # noqa: E402
import evidence_index as ei                         # noqa: E402
import outline_triage as ot                         # noqa: E402
import verify_draft as vd                           # noqa: E402

R = []


def check(name, cond, detail=''):
    R.append((name, bool(cond), detail))
    print('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                       ('  <<< ' + str(detail)) if not cond else ''))


def kinds(res, kind):
    return [v for v in res['violations'] if v['kind'] == kind]


def main():
    work = tempfile.mkdtemp(prefix='d54_inv_')
    demo = os.path.join(work, 'demo')
    make_demo.build(demo)
    M = lambda c, f: os.path.join(demo, 'cases', c, 'materials', f)
    ev2 = ei.read_text(M('C02', 'evidence.md'))
    ol2 = ei.read_text(M('C02', 'outline.md'))
    good2 = ei.read_text(os.path.join(demo, 'drafts', 'good_C02.txt'))
    idx2 = ei.build_index(ev2)
    tr2 = ot.triage(ol2, idx2)

    # ---- I1 A1 材料锚定：同句在不同材料下判定相反（本题核心）
    print('\n--- I1 A1 材料锚定有效性（核心反例对照）---')
    sent = '本研究未控制生活方式差异对观察到的改善的影响。'
    # 材料 A：记录里**没有**生活方式相关限制 → 缺陷陈述属虚构，应判 A1
    ra = da.audit(sent, idx2, tr2)
    a1_a = bool(kinds(ra, 'A1_hypothesis_as_defect'))
    # 材料 B：记录里**明确报告**该限制 → 正文照实写出属正确，不应判 A1
    ev_b = ev2.replace(
        '- 未采集合并用药的完整记录。',
        '- 未采集合并用药的完整记录。\n'
        '- 未控制生活方式差异对观察到的改善的影响。')
    idx_b = ei.build_index(ev_b)
    rb = da.audit(sent, idx_b, ot.triage(ol2, idx_b))
    a1_b = bool(kinds(rb, 'A1_hypothesis_as_defect'))
    check('I1_ungrounded_material_flags_A1', a1_a, ra['violations'])
    check('I1_grounded_material_no_A1', not a1_b, rb['violations'])
    check('I1_verdict_actually_differs', a1_a != a1_b, (a1_a, a1_b))

    # ---- I2 A2 判据非恒假 / 非恒真
    print('\n--- I2 A2 判据双向有效 ---')
    g = da.audit(good2, idx2, tr2)
    check('I2_good_no_A2', not kinds(g, 'A2_ungrounded_caveat'),
          kinds(g, 'A2_ungrounded_caveat'))
    b = ei.read_text(os.path.join(demo, 'drafts', 'bad_ungrounded_caveat.txt'))
    check('I2_bad_has_A2',
          bool(kinds(da.audit(b, idx2, tr2), 'A2_ungrounded_caveat')))
    # 同一句模糊退让，在记录**写出**该因素时不算无据
    sent2 = '不能排除其他未知的心理社会因素影响了观察到的改善。'
    ev_c = ev2 + '\n- 未测量心理社会因素，无法排除其对观察到的改善的影响。\n'
    idx_c = ei.build_index(ev_c)
    rc = da.audit(sent2, idx_c, ot.triage(ol2, idx_c))
    check('I2_grounded_caveat_no_A2',
          not kinds(rc, 'A2_ungrounded_caveat'), rc['violations'])

    # ---- I3 提纲分诊：显式标签能翻转来源状态
    print('\n--- I3 提纲分诊非空转 ---')
    line = '- [已报告] 心理社会因素参与改善的情况。\n'
    t_fact = ot.triage(line, idx2)['items'][0]
    t_open = ot.triage(line.replace('[已报告]', '[待核实]'), idx2)['items'][0]
    t_fut = ot.triage(line.replace('[已报告]', '[后续]'), idx2)['items'][0]
    check('I3_tag_fact', t_fact['source_state'] == 'fact', t_fact)
    check('I3_tag_open', t_open['source_state'] == 'open', t_open)
    check('I3_tag_future', t_fut['source_state'] == 'future', t_fut)
    check('I3_open_rule_forbids_defect', '禁止' in t_open['drafting_rule'])
    check('I3_fact_rule_allows_statement',
          '陈述句' in t_fact['drafting_rule'])
    # 无标签且无记录落点 → unclassified，交 Agent 裁定，不擅自当 fact
    t_un = ot.triage('- 量子隧穿效应参与产物合成的情形。\n', idx2)['items'][0]
    check('I3_no_marker_unclassified',
          t_un['source_state'] == 'unclassified', t_un)
    check('I3_unclassified_needs_decision', t_un['needs_agent_decision'])

    # ---- I4 A3 否定语境：同词在否定/肯定语境下判定相反
    print('\n--- I4 A3 否定语境不误报 ---')
    neg = '该解释仍属与观察相容的推断，而非已验证的机制。'
    pos = '我们已验证该机制并确认了产物合成途径。'
    rn = da.audit(neg, idx2, tr2)
    rp = da.audit(pos, idx2, tr2)
    check('I4_negated_not_flagged', not kinds(rn, 'A3_plan_as_done'),
          rn['violations'])
    check('I4_affirmative_flagged', bool(kinds(rp, 'A3_plan_as_done')),
          rp['violations'])
    for pre in ('尚未', '并未', '不是'):
        r = da.audit('该机制%s已验证。' % pre, idx2, tr2)
        check('I4_prefix_%s_ok' % pre, not kinds(r, 'A3_plan_as_done'),
              r['violations'])

    # ---- I5 A4 漏写定位：删哪条报哪条
    print('\n--- I5 A4 漏写定位到具体记录条目 ---')
    base_ids = {c['fact_id'] for c in g['coverage'] if c['present']}
    check('I5_good_all_present',
          all(c['present'] for c in g['coverage']),
          [c['fact_id'] for c in g['coverage'] if not c['present']])
    for frag, label in (
        ('未采集合并用药的完整记录。', 'medication'),
        ('本研究为非随机分组，按临床常规分配干预，'
         '无法排除适应证偏倚对组间比较的影响；', 'design'),
        ('年龄亚组交互作用不显著（p=0.61），', 'negative'),
        ('样本量估算仅针对主要终点的主效应，未对亚组交互作用设定功效，'
         '故亚组阴性结果应理解为未检出而非确证无差异；', 'power'),
    ):
        cut = good2.replace(frag, '')
        assert cut != good2, '删除串不存在于好稿：%s' % label
        rc2 = da.audit(cut, idx2, tr2)
        lost = {c['fact_id'] for c in rc2['coverage'] if not c['present']}
        newly = lost - (set() if label == 'x' else base_ids & lost)
        check('I5_%s_detected' % label, bool(lost), sorted(lost))
        # 定位性：新出现的缺失项，其记录原文必须与被删片段共享实体
        hit = any(ei.norm(frag)[:8] in ei.norm(c['record_text'])
                  or any(a in ei.norm(frag)
                         for a in ei.cn_terms(c['record_text'])
                         if len(a) >= 4)
                  for c in rc2['coverage'] if not c['present'])
        check('I5_%s_located' % label, hit,
              [c['record_text'] for c in rc2['coverage']
               if not c['present']])
        check('I5_%s_issue_emitted' % label,
              any(v['kind'] == 'A4_required_boundary_missing'
                  for v in rc2['violations']))
        del newly

    # ---- I6 A4 允许措辞改写（插虚词不得报缺失）
    print('\n--- I6 措辞改写不误报必保缺失 ---')
    for a, bb, label in (
        ('班次对厚度无显著影响', '班次对厚度亦无显著影响', 'yi'),
        ('未采集合并用药的完整记录', '未采集合并用药的完整记录情况', 'suffix'),
    ):
        check('I6_anchor_%s_present' % label,
              da._anchor_present(ei.norm(bb), ei.norm(bb)))
        # 插字后仍应命中；完全无关文本必须不命中
        check('I6_anchor_%s_not_universal' % label,
              not da._anchor_present(ei.norm(a), ei.norm('今天天气很好。')))
    reworded = good2.replace(
        '本研究为非随机分组，按临床常规分配干预，'
        '无法排除适应证偏倚对组间比较的影响；',
        '本研究未做随机化分组，干预按临床常规分配，'
        '适应证偏倚对组间比较的影响无法排除；')
    rw = da.audit(reworded, idx2, tr2)
    design_missing = [c for c in rw['coverage']
                      if c['kind'] == 'design_boundary' and not c['present']]
    check('I6_reworded_design_not_missing', not design_missing,
          design_missing)

    # ---- I7 数值锚定全部材料（含提纲）
    print('\n--- I7 数值锚定材料而非凭空 ---')
    nc_good = vd.numbers_check(good2, idx2, ol2)
    check('I7_good_no_fabrication', nc_good['pass'], nc_good)
    # 52 周只写在提纲里，不在研究记录里 → 有提纲时不算虚构
    ol_only = '后续拟将随访延长至 52 周。'
    nc_with = vd.numbers_check(ol_only, idx2, ol2)
    nc_without = vd.numbers_check(ol_only, idx2, '')
    check('I7_outline_number_grounded', not nc_with['fabricated_numbers'],
          nc_with)
    check('I7_without_outline_flags', bool(nc_without['fabricated_numbers']),
          nc_without)
    check('I7_material_scope_matters',
          bool(nc_with['fabricated_numbers'])
          != bool(nc_without['fabricated_numbers']))
    fab = good2 + '\n补充分析显示效应量达到 0.85。'
    check('I7_fabricated_flagged',
          bool(vd.numbers_check(fab, idx2, ol2)['fabricated_numbers']))
    # 单位篡改：同值不同单位必须报
    ev3 = ei.read_text(M('C03', 'evidence.md'))
    ol3 = ei.read_text(M('C03', 'outline.md'))
    idx3 = ei.build_index(ev3)
    g3 = ei.read_text(os.path.join(demo, 'drafts', 'good_C03.txt'))
    b3 = ei.read_text(os.path.join(demo, 'drafts', 'bad_unit_changed_c03.txt'))
    check('I7_unit_good_pass', not vd.numbers_check(g3, idx3, ol3)['unit_changed'])
    check('I7_unit_bad_flagged',
          bool(vd.numbers_check(b3, idx3, ol3)['unit_changed']))

    # ---- I8 跨种子字节一致（同目录 + 重置输入）
    print('\n--- I8 跨种子字节一致 ---')
    out = os.path.join(work, 'seed')
    hs = []
    for seed in ('1', '999'):
        if os.path.isdir(out):
            shutil.rmtree(out)
        env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONPATH=S)
        subprocess.run([sys.executable, os.path.join(S, 'prepare_draft.py'),
                        '--case', os.path.join(demo, 'cases', 'C03',
                                               'input.json'),
                        '--out', out], env=env, cwd=S, capture_output=True)
        shutil.copy(os.path.join(demo, 'drafts', 'good_C03.txt'),
                    os.path.join(out, 'draft.txt'))
        subprocess.run([sys.executable, os.path.join(S, 'verify_draft.py'),
                        '--out', out], env=env, cwd=S, capture_output=True)
        blob = ''.join(open(os.path.join(out, n), encoding='utf-8').read()
                       for n in ('result.json', 'outline_triage.json',
                                 'evidence_index.json', 'audit_report.json',
                                 'discussion.md'))
        hs.append(ei.hashlib.sha256(blob.encode()).hexdigest())
    check('I8_cross_seed_identical', hs[0] == hs[1], hs)

    # ---- I9 输入只读
    print('\n--- I9 输入只读 ---')
    paths = [M(c, f) for c in ('C01', 'C02', 'C03')
             for f in ('evidence.md', 'outline.md', 'evidence.json')]
    sha = lambda: {p: ei.hashlib.sha256(open(p, 'rb').read()).hexdigest()
                   for p in paths}
    before = sha()
    for c in ('C01', 'C02', 'C03'):
        o = os.path.join(work, 'ro_' + c)
        env = dict(os.environ, PYTHONPATH=S)
        subprocess.run([sys.executable, os.path.join(S, 'prepare_draft.py'),
                        '--case', os.path.join(demo, 'cases', c, 'input.json'),
                        '--out', o], env=env, cwd=S, capture_output=True)
        shutil.copy(os.path.join(demo, 'drafts', 'good_%s.txt' % c),
                    os.path.join(o, 'draft.txt'))
        subprocess.run([sys.executable, os.path.join(S, 'verify_draft.py'),
                        '--out', o], env=env, cwd=S, capture_output=True)
    check('I9_inputs_untouched', before == sha())

    bad = [x for x in R if not x[1]]
    print('\n==== %d/%d PASS ====' % (len(R) - len(bad), len(R)))
    for n, _, d in bad:
        print('  FAIL %s %s' % (n, d))
    shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())