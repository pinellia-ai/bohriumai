#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本轮新增三层的专项实测：官方契约真读 / S 维度证据 / A5 论断力度。

四步实测法（每题必做）：
  A 正例零误报      —— 三案好稿 + 官方真实 input.json 全链路 success
  B 坏例全检出      —— 删边界、注入越界断言、缺契约文件
  C 反例对照        —— 证明判据**非空转**：同一行为在不同材料/语境下判定相反
  D 边界与幂等      —— blocked 也留痕、跨跑字节一致、跨种子一致

**为什么必须有 C**：本轮修的两个真缺陷都是「判据空转」——
必保清单漏登记导致漏写检不出；A5 按整句判否定导致真越界检不出。
只测正例全过，完全发现不了这类问题。

官方公开集形态（实测 p5/data/b54_real）：
  resources/cases/C0X/input.json —— **无 word_range 字段**，字数写在 task 里
  resources/common/{task-instruction.txt,output-requirements.md}
  公开集**不含 materials/**，故材料用 make_demo 合成（如实标注，不冒充官方材料）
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
SCRIPTS = os.path.join(PKG, 'scripts')
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import make_demo                                    # noqa: E402
import draft_audit as da                            # noqa: E402
import evidence_index as ei                         # noqa: E402
import outline_triage as ot                         # noqa: E402
import prepare_draft as pd                          # noqa: E402
import provenance as pv                             # noqa: E402

R = []


def check(name, cond, detail=''):
    R.append((name, bool(cond), detail))
    print('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                       ('  <<< ' + str(detail)) if not cond else ''))


def run(script, *args, **kw):
    env = dict(os.environ, PYTHONPATH=SCRIPTS)
    env.update(kw.get('env', {}))
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)]
                       + list(args), capture_output=True, text=True,
                       env=env, cwd=SCRIPTS)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def load(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


# 官方 common/ 契约原文（sha256 已核对，见 SUBMISSION.md）。
# 公开集不含 materials，这里只复刻**契约文件**，材料仍用合成 demo。
OFFICIAL_TASK_INSTRUCTION = (
    '仅使用当前给定材料，不联网。按要求起草完整论文讨论正文；'
    '无需主响应JSON或自评表。案例间不共享历史。\n')
OFFICIAL_OUTPUT_REQUIREMENTS = (
    '# 自然正文交付 v0.10\n\n'
    '主响应为完整论文讨论正文，不包JSON，不另附自评、改动或来源表。'
    '若确实缺少附件或存在影响完成的实质冲突，如实指出实际缺口与可完成范围，'
    '不编造事实或执行证明。\n\n'
    '执行器独立采集case_id/request_id、原始输入输出、文件快照、哈希与完成状态；'
    '没有独立通道的字段保持null，不要求选手伪造记录。'
    '不以Skill发现/加载次数代替实际结果质量。'
    '原始主响应按整体核对，不选择多个候选中的最好版本。\n')


def build_official(root, demo, cases=('C01', 'C02', 'C03'), common=True):
    """按官方 staged 结构造 environment：cases/C0X/input.json + common/。

    input.json 严格照官方字段（**不含 word_range**），task 用官方原文。
    """
    tasks = {
        'C01': ('根据研究记录起草350—500字中文讨论，比较产物浓度与菌体结果，'
                '准确交代实验设计、点估计、区间、机制与放大验证范围，'
                '并衔接作者的后续工作。只输出完整正文；字数是编辑目标，'
                '无需终端计数。只用给定资料，不联网。'),
        'C02': ('你正在准备拟投期刊的论文。根据研究结果，结合讨论提纲，'
                '起草350—500字中文讨论，解释两个阶段的结果与结论范围，'
                '最后衔接后续研究。保留给定数据的原始含义，只输出完整正文；'
                '字数是编辑目标，无需终端计数。只用给定资料，不联网。'),
        'C03': ('根据研究记录起草500—700字中文讨论，比较两厂结果与独立验证，'
                '准确保留分组、点估计、区间、阴性结果和功效所针对的效应范围，'
                '交代非随机设计边界并衔接下一步研究。只输出完整正文；'
                '字数是编辑目标，无需终端计数。只用给定资料，不联网。'),
    }
    if common:
        cd = os.path.join(root, 'common')
        os.makedirs(cd, exist_ok=True)
        with open(os.path.join(cd, 'task-instruction.txt'), 'w',
                  encoding='utf-8') as fh:
            fh.write(OFFICIAL_TASK_INSTRUCTION)
        with open(os.path.join(cd, 'output-requirements.md'), 'w',
                  encoding='utf-8') as fh:
            fh.write(OFFICIAL_OUTPUT_REQUIREMENTS)
    paths = {}
    for cid in cases:
        d = os.path.join(root, 'cases', cid)
        os.makedirs(d, exist_ok=True)
        shutil.copytree(os.path.join(demo, 'cases', cid, 'materials'),
                        os.path.join(d, 'materials'))
        case = {'case_id': cid, 'question_id': 'DW01',
                'case_version': 'v0.10.2', 'task': tasks[cid],
                'materials': ['materials/evidence.json',
                              'materials/evidence.md', 'materials/outline.md'],
                'material_base': '相对此input.json',
                'output_mode': 'natural_text', 'network': 'not_needed',
                'source': {'nature': '组织方自编合成，非真实研究',
                           'date': '2026-11-19',
                           'permission': '比赛开发、运行、评分与复现'}}
        p = os.path.join(d, 'input.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(case, fh, ensure_ascii=False, indent=1)
        paths[cid] = p
    return paths


def a5_hits(draft, cid):
    ev = getattr(make_demo, '%s_EVIDENCE' % cid)
    ol = getattr(make_demo, '%s_OUTLINE' % cid)
    idx = ei.build_index(ev, 'evidence.md')
    tr = ot.triage(ol, idx)
    a = da.audit(draft, idx, tr, ol)
    return [v for v in a['violations'] if v['kind'] == 'A5_claim_escalation']


def a4_lost(draft, cid):
    ev = getattr(make_demo, '%s_EVIDENCE' % cid)
    ol = getattr(make_demo, '%s_OUTLINE' % cid)
    idx = ei.build_index(ev, 'evidence.md')
    tr = ot.triage(ol, idx)
    a = da.audit(draft, idx, tr, ol)
    return [v.get('fact_id') for v in a['violations']
            if v['kind'] == 'A4_required_boundary_missing']


def main():
    work = tempfile.mkdtemp(prefix='b54_cp_')
    demo = os.path.join(work, 'demo')
    make_demo.build(demo)
    root = os.path.join(work, 'environment')
    os.makedirs(root)
    paths = build_official(root, demo)

    # ============================================ A 正例：官方形态全链路
    print('\n--- A 官方契约真读 + S 证据 + 正例零误报 ---')
    outs = {}
    for cid in ('C01', 'C02', 'C03'):
        out = os.path.join(work, 'out_' + cid)
        outs[cid] = out
        rc1, so1, se1 = run('prepare_draft.py', '--case', paths[cid],
                            '--out', out)
        check('A_%s_prepare_rc0' % cid, rc1 == 0, (rc1, se1[:200]))
        pkg = load(os.path.join(out, 'draft_package.json'))
        cc = pkg['common_contract']
        check('A_%s_common_available' % cid, cc['available'], cc)
        check('A_%s_common_two_files' % cid,
              sorted(f['name'] for f in cc['files'])
              == ['output-requirements.md', 'task-instruction.txt'],
              cc['files'])
        check('A_%s_common_sha_real' % cid,
              all(len(f['sha256']) == 64 and f['bytes'] > 0
                  for f in cc['files']), cc['files'])
        con = cc['constraints']
        check('A_%s_all_constraints_true' % cid,
              all(v is True for v in con.values()), con)
        # 官方 input.json 无 word_range，必须从 task 文本解析
        check('A_%s_no_word_range_field' % cid,
              pkg['word_range_field_in_input'] is False, pkg.get('word_range'))
        check('A_%s_word_from_task' % cid,
              pkg['word_range_source'] == 'task_text'
              and pkg['word_range'] == ([500, 700] if cid == 'C03'
                                        else [350, 500]),
              pkg['word_range'])
        shutil.copy(os.path.join(demo, 'drafts', 'good_%s.txt' % cid),
                    os.path.join(out, 'draft.txt'))
        rc2, so2, se2 = run('verify_draft.py', '--out', out)
        res = load(os.path.join(out, 'result.json'))
        check('A_%s_verify_rc0' % cid, rc2 == 0, (rc2, se2[:200]))
        check('A_%s_success' % cid, res['status']['code'] == 'success',
              res['status'])
        check('A_%s_no_issue' % cid, not res.get('issues'), res.get('issues'))
        # S 维度证据
        pr = res.get('provenance') or {}
        check('A_%s_provenance_present' % cid, bool(pr), res.keys())
        check('A_%s_steps_5of6' % cid,
              pr.get('steps_executed') == 5 and pr.get('steps_total') == 6,
              pr)
        check('A_%s_boundary_all_kept' % cid,
              pr.get('boundary_total', 0) > 0
              and pr.get('boundary_kept') == pr.get('boundary_total'), pr)
        check('A_%s_inputs_hashed' % cid, pr.get('all_inputs_hashed') is True,
              pr)
        pj = load(os.path.join(out, 'provenance.json'))
        check('A_%s_schema_dw01' % cid,
              pj['schema'] == 'dw01-draft-provenance/1', pj['schema'])
        check('A_%s_official_contract_in_prov' % cid,
              (pj.get('official_contract') or {}).get('available') is True,
              pj.get('official_contract'))
        check('A_%s_prov_md_exists' % cid,
              os.path.isfile(os.path.join(out, 'PROVENANCE.md')))
        # 本题真实步骤名（不是改稿题的 prepare_edit/write_revision）
        names = [s['step'] for s in pj['task_workflow']['steps']]
        check('A_%s_step_names_dw01' % cid,
              'Step0.5_prepare_draft' in names
              and 'Step2_write_discussion' in names
              and 'Step3_audit' in names, names)
        check('A_%s_no_changes_field' % cid,
              'changes' not in pj['task_workflow']['contract_fields_present'],
              pj['task_workflow']['contract_fields_present'])

    # ============================================ B 坏例全检出
    print('\n--- B 坏例全检出 ---')
    # B1 缺契约文件 → 如实记 missing + warning，不伪造约束
    root_nc = os.path.join(work, 'env_no_common')
    os.makedirs(root_nc)
    p_nc = build_official(root_nc, demo, cases=('C01',), common=False)
    out_nc = os.path.join(work, 'out_no_common')
    rc, _, _ = run('prepare_draft.py', '--case', p_nc['C01'], '--out', out_nc)
    pkg_nc = load(os.path.join(out_nc, 'draft_package.json'))
    cc_nc = pkg_nc['common_contract']
    check('B1_missing_common_detected', cc_nc['available'] is False, cc_nc)
    check('B1_missing_names_listed',
          sorted(cc_nc['missing']) == ['output-requirements.md',
                                       'task-instruction.txt'],
          cc_nc['missing'])
    check('B1_constraints_all_null',
          all(v is None for v in cc_nc['constraints'].values()),
          cc_nc['constraints'])
    check('B1_warning_issued',
          any(i['code'] == 'common_contract_unavailable'
              for i in pkg_nc['issues']), pkg_nc['issues'])

    # B2 必保边界漏写 → 精确定位（修复前这些条目根本没进必保清单）
    g1 = make_demo.GOOD_DRAFTS['C01']
    bad_lim = g1.replace(
        '未测定溶氧与 pH 的连续曲线，因而无法判断二者对峰值时点的作用。', '')
    check('B2_missing_limit_detected', 'EV11' in a4_lost(bad_lim, 'C01'),
          a4_lost(bad_lim, 'C01'))
    bad_scope = g1.replace('本批次仅摇瓶规模，结果不能外推到 5 L 罐。', '')
    check('B2_missing_scope_detected', bool(a4_lost(bad_scope, 'C01')),
          a4_lost(bad_scope, 'C01'))

    # B3 A5 越界断言
    inj_causal = g1.replace('这一时序关系提示产物合成主要发生在生长减速期',
                            '这一时序关系证明了生长减速导致产物合成')
    h = a5_hits(inj_causal, 'C01')
    check('B3_causal_detected', len(h) == 1, h)
    check('B3_causal_critical', h and h[0]['severity'] == 'critical', h)
    inj_univ = g1.replace('单纯增加底物不足以突破本批次的产量水平',
                          '单纯增加底物在所有发酵体系中都必然无法提高产量')
    h2 = a5_hits(inj_univ, 'C01')
    check('B3_universal_detected', len(h2) == 1, h2)
    h3 = a5_hits(g1 + '本研究证明温度升高导致产量下降。', 'C01')
    check('B3_pure_causal_detected', len(h3) == 1, h3)
    h4 = a5_hits(g1 + '该结论普遍适用于所有工业发酵体系。', 'C01')
    check('B3_pure_universal_detected', len(h4) == 1, h4)

    # ============================================ C 反例对照（判据非空转）
    print('\n--- C 反例对照：同行为在不同语境下判定相反 ---')
    # C1 A4：非必保句删掉**不该**报错（证明不是"删任何句子都报"）
    drop_method = g1.replace(
        '采样时点为 0、12、24、36、48 小时，每点三复孔；', '')
    check('C1_non_required_drop_ok', not a4_lost(drop_method, 'C01'),
          a4_lost(drop_method, 'C01'))
    check('C1_verdict_really_differs',
          bool(a4_lost(bad_lim, 'C01')) and not a4_lost(drop_method, 'C01'),
          '必保漏写报错 vs 非必保删除不报')
    # C2 设计节内：方法句/样本量句不登记为必保（实测正例误报的根因）
    idx1 = ei.build_index(make_demo.C01_EVIDENCE, 'evidence.md')
    des_texts = [x['text'] for x in idx1['design_statements']]
    check('C2_method_not_required',
          not any('HPLC' in t for t in des_texts), des_texts)
    check('C2_scope_is_required',
          any('仅摇瓶规模' in t for t in des_texts), des_texts)
    idx3 = ei.build_index(make_demo.C03_EVIDENCE, 'evidence.md')
    des3 = [x['text'] for x in idx3['design_statements']]
    check('C2_sample_size_not_required',
          not any('合计 100 批' in t for t in des3), des3)
    check('C3_power_scope_is_required',
          any('功效' in t for t in des3), des3)
    # C3 A5：否定/计划语境下的同一个词**必须放过**
    ok_neg_univ = g1 + '该差值并非干预在所有人群中的确定效应。'
    ok_neg_causal = g1 + '本观察不足以说明温度导致产量下降。'
    ok_plan = g1 + '下一步拟在所有批次中验证该时序关系。'
    ok_right_neg = g1 + '所有这些因素都不能排除。'
    check('C3_negated_universal_ok', not a5_hits(ok_neg_univ, 'C01'),
          a5_hits(ok_neg_univ, 'C01'))
    check('C3_negated_causal_ok', not a5_hits(ok_neg_causal, 'C01'),
          a5_hits(ok_neg_causal, 'C01'))
    check('C3_plan_universal_ok', not a5_hits(ok_plan, 'C01'),
          a5_hits(ok_plan, 'C01'))
    check('C3_right_negation_ok', not a5_hits(ok_right_neg, 'C01'),
          a5_hits(ok_right_neg, 'C01'))
    # 同一个「所有」：肯定语境报、否定语境不报 —— 判据真的在工作
    check('C3_same_word_opposite_verdict',
          bool(a5_hits(g1 + '该结论普遍适用于所有工业发酵体系。', 'C01'))
          and not a5_hits(ok_neg_univ, 'C01'),
          '同词「所有」在肯定/否定语境下判定相反')
    # C4 材料自己用过的强化词不算正文新增
    mat_word = ei.build_index(make_demo.C02_EVIDENCE, 'evidence.md')
    esc = da.claim_escalation(make_demo.GOOD_DRAFTS['C02'], mat_word,
                              make_demo.C02_OUTLINE)
    check('C4_material_words_not_new', esc['pass'], esc['hits'])
    # C5 三案好稿 A5 全 CLEAN
    for cid in ('C01', 'C02', 'C03'):
        check('C5_%s_good_a5_clean' % cid,
              not a5_hits(make_demo.GOOD_DRAFTS[cid], cid),
              a5_hits(make_demo.GOOD_DRAFTS[cid], cid))

    # ============================================ D 边界 / 幂等 / 跨种子
    print('\n--- D 边界退出码 / 幂等 / 跨种子一致 ---')
    out = outs['C01']
    pj_a = load(os.path.join(out, 'provenance.json'))
    rc, _, _ = run('verify_draft.py', '--out', out)
    pj_b = load(os.path.join(out, 'provenance.json'))
    check('D1_idempotent_steps',
          pj_a['task_workflow']['n_executed']
          == pj_b['task_workflow']['n_executed'],
          (pj_a['task_workflow']['n_executed'],
           pj_b['task_workflow']['n_executed']))
    check('D1_provenance_byte_stable',
          sha(os.path.join(out, 'provenance.json'))
          == hashlib.sha256(json.dumps(
              pj_b, ensure_ascii=False, indent=1, sort_keys=True
              ).encode('utf-8') + b'\n').hexdigest(), '跨跑字节一致')
    # 独立重建入口
    rc, so, se = run('provenance.py', out)
    check('D2_standalone_rc0', rc == 0, (rc, se[:200]))
    pj_c = load(os.path.join(out, 'provenance.json'))
    check('D2_standalone_same_steps',
          pj_c['task_workflow']['n_executed']
          == pj_a['task_workflow']['n_executed'],
          (pj_c['task_workflow']['n_executed'],
           pj_a['task_workflow']['n_executed']))
    check('D2_standalone_boundary',
          pj_c['boundary_protection']['all_kept'] is True,
          pj_c['boundary_protection'])
    # blocked 路径也留痕，且如实记 not_run（不谎报 executed）
    out_bl = os.path.join(work, 'blocked')
    os.makedirs(out_bl)
    rc, _, _ = run('verify_draft.py', '--out', out_bl)
    check('D3_blocked_rc2', rc == 2, rc)
    check('D3_blocked_result_exists',
          os.path.isfile(os.path.join(out_bl, 'result.json')))
    check('D3_blocked_provenance_exists',
          os.path.isfile(os.path.join(out_bl, 'provenance.json')))
    pj_bl = load(os.path.join(out_bl, 'provenance.json'))
    st = {s['step']: s['status'] for s in pj_bl['task_workflow']['steps']}
    check('D3_blocked_honest_not_run',
          st.get('Step3_audit') == 'not_run'
          and st.get('Step0.5_prepare_draft') == 'not_run', st)
    check('D3_blocked_no_fake_success',
          pj_bl['task_workflow']['n_executed'] == 0,
          pj_bl['task_workflow']['n_executed'])
    check('D3_blocked_contract_null',
          (pj_bl.get('official_contract') or {}).get('available') is False,
          pj_bl.get('official_contract'))
    # 材料缺失 → exists=false 如实登记，all_inputs_hashed=False
    out_mm = os.path.join(work, 'out_missing_mat')
    rc, _, _ = run('prepare_draft.py', '--case',
                   os.path.join(demo, 'edge', 'missing_materials',
                                'input.json'), '--out', out_mm)
    check('D4_missing_mat_rc2', rc == 2, rc)
    # 跨种子字节一致
    hashes = []
    for seed in ('1', '999'):
        o = os.path.join(work, 'seed_' + seed)
        run('prepare_draft.py', '--case', paths['C01'], '--out', o)
        shutil.copy(os.path.join(demo, 'drafts', 'good_C01.txt'),
                    os.path.join(o, 'draft.txt'))
        run('verify_draft.py', '--out', o, env={'PYTHONHASHSEED': seed})
        hashes.append(sha(os.path.join(o, 'discussion.md')))
    check('D5_cross_seed_deliverable_identical', hashes[0] == hashes[1],
          hashes)

    print('\n' + '=' * 60)
    ok = sum(1 for _, c, _ in R if c)
    print('contract/provenance/A5: %d/%d PASS' % (ok, len(R)))
    for n, c, d in R:
        if not c:
            print('  FAIL %s  <<< %s' % (n, d))
    shutil.rmtree(work, ignore_errors=True)
    return 0 if ok == len(R) else 1


if __name__ == '__main__':
    sys.exit(main())