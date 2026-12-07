#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""官方接口契约 + 证据层测试（v2 新增）。

为什么需要这一套（实测驱动）：
  v1 的 selftest 全部用**包内冻结材料**造环境，测不到官方真实接口形态。
  用官方实物（playground data pull 取得的 cases/C0X/input.json + common/）
  做探针时发现三处真问题：
    ① SKILL.md 承诺「读 output_requirements 指向的官方文件」，脚本零实现；
    ② 官方案例输入存在但 materials/ 未随包分发 → v1 直接 blocked 零实质产物；
    ③ 产物写回输入目录树，评测机按 /app/output 定位不到。
  本套件按**官方实物字段**造环境，把这三处的修复固化成可重跑断言。

A 官方形态正例（三案 × 契约真读/回落诚实/落盘确定性/证据层）
B 坏例（缺契约不伪造 / 缺材料且无回落 → blocked 诚实空表 / 空输入不虚假成功）
C 反例对照（同一判据条件翻转结论翻转：回落 vs 真材料 / 契约在 vs 不在）
D 边界与幂等（blocked 证据不谎报 / 重跑步骤数不变 / 跨种子字节一致）

本文件随提交包分发，供评审零参数复跑。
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

import make_demo                       # noqa: E402
import prepare_terms as pt             # noqa: E402

RESULTS = []
SEVEN = ('terms.json', 'pending.json', 'sources.json', 'evidence.json',
         'changes.json', 'run-log.json', 'summary.md')

# 官方实物原文（playground data pull --dataset paper2arm-task-challenge-4ca18f1d
# 取得，与 p5/data/4ca_real 逐字一致；此处内联保证测试自包含）
OFFICIAL_TASK_INSTRUCTION = (
    '写作25｜专业领域中英术语库建设\n\n'
    '目的：积累可靠的专业中英术语表，并交付能持续搜集、核验、扩充和维护术语库的 Skill。\n\n'
    '读取所选案例的 input.json，按其中领域、范围、模式和网络条件完成任务。'
    '模式 build 表示建新表，audit 表示核对旧表，maintain 表示执行公开变更请求。'
    '输入路径相对 input.json 所在目录。\n\n'
    '为每条术语确定中英文表达、含义、语境及边界，保留可回查的文献、必要原文短引文和具体位置。'
    '合理归并单复数、缩写和同义表达，不把不同概念强行合并。仅出现关键词不代表定义已核实。'
    '证据不足或有争议的条目放入待补证表。\n\n'
    '参考材料套件为材料领域的公开样例，建表目标 6 条，维护案例可增加到 7 条；'
    '以各 input.json 为准。允许说明原因后少于目标，不得编造凑数。'
    '正式参赛按作品申报领域提前公开并冻结任务；不会临时加入未申报领域的隐藏题。'
    '领域型与通用型分别按申报范围评审。\n\n'
    '必须提交 Skill 本体、实际术语表、证据记录、公开任务配置、运行记录与使用说明。'
    '使用已有词库须声明来源和版本。允许人工复核，但须保存自动原始输出和单独修订记录。'
    '选手收录状态不等于第三方评审结果。\n\n'
    '参照 output-requirements.md 输出可编辑文件。评分维度见 scoring-overview.md。'
    '平台白板仅作进度辅助；最终以落盘文件和实际运行评审。\n')

OFFICIAL_OUTPUT_REQUIREMENTS = (
    '# 输出要求\n\n'
    '每个案例输出到独立目录，不覆盖原始材料。推荐 JSON，文件使用 UTF-8；'
    'CSV/XLSX 替代格式需保留同等字段和关联关系。\n\n'
    '| 文件 | 内容 |\n|---|---|\n'
    '| terms.json | library_version 与 terms |\n'
    '| pending.json | terms；status=pending |\n'
    '| sources.json | sources |\n'
    '| evidence.json | evidence |\n'
    '| changes.json | changes |\n'
    '| run-log.json | 实际模型、工具、模式、网络使用、开始结束时间、人工改动与已知限制 |\n'
    '| summary.md | 完成情况 |\n\n'
    '`status=collected` 表示整理者收录，`pending` 表示需补证。'
    '不要把编者转述放入 quote。若只读摘要或关键词，准确写明该范围。\n\n'
    '旧表的 term_id 尽量保留。合并要记录旧 ID 的去向，修正要保存 before 和 after。'
    '原始输出存 raw/；人工修订写明 actor=human。没有待补证或变更也保留空数组文件。\n')

OFFICIAL_SCORING_OVERVIEW = (
    '# 公开评分概要\n\n总分 100。\n\n'
    '主张质量或效率增益，须提交同输入、模型、工具、预算下的基础 Agent 对照及实际记录。'
    '没有对照不认定增益；作品本身仍按其他维度评价。'
    '未经核查的条目不自动视为已经通过评审。\n')

OFFICIAL_BINDING = ('这是材料领域的公开参考样例。正式参赛按申报领域提前冻结同结构公开任务；'
                    '不得临时换成未申报领域。')


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print('%s %s%s' % ('OK  ' if cond else 'FAIL', name,
                       ('  ' + str(detail)[:120]) if not cond else ''))


def run(script, *args, **kw):
    e = dict(os.environ)
    e.update(kw.get('env') or {})
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)]
                       + list(args), capture_output=True, text=True, env=e)
    return r.returncode, r.stdout, r.stderr


def load(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def build_official(root, demo, cases=('C01', 'C02', 'C03'), common=True):
    """按**官方实物字段**造环境：input.json 含 instructions/output_requirements/
    submission_binding/run_profile.kind=reference_fixture，材料路径官方形态
    （materials/...，相对 input.json），common/ 三文件。

    materials 实物**默认不放置**（官方公开集真实形态：全文未随包分发），
    由被测 Skill 的回落链处理；with_materials=True 时放置 demo 材料
    用于反例对照（真材料优先于回落）。
    """
    paths = {}
    cdir = os.path.join(root, 'cases')
    for cid in cases:
        d = os.path.join(cdir, cid)
        os.makedirs(d, exist_ok=True)
        demo_case = load(os.path.join(demo, 'cases', cid, 'input.json'))
        case = {
            'schema_version': 'writing25-input@1.0',
            'case_id': cid,
            'title': demo_case.get('title', cid),
            'mode': demo_case['mode'],
            'visibility': 'public',
            'domain': demo_case.get('domain', '材料科学'),
            'subfield': demo_case.get('subfield', ''),
            'skill_type': 'domain_or_general',
            'scope': demo_case.get('scope', []),
            'target_term_count': demo_case.get('target_term_count', 6),
            'quantity_policy': '目标为范围控制，不得为凑数编造；允许不足并说明原因。',
            'network_policy': 'offline_materials_only',
            'source_index': 'materials/sources.json',
            'instructions': '../../common/task-instruction.txt',
            'output_requirements': '../../common/output-requirements.md',
            'output_directory': 'outputs/%s' % cid,
            'existing_library': ('materials/existing-library.json'
                                 if cid != 'C02' else None),
            'evidence_file': ('materials/existing-evidence.json'
                              if cid != 'C02' else None),
            'change_requests': ('materials/change-requests.json'
                                if cid == 'C03' else None),
            'run_profile': {'kind': 'reference_fixture', 'network': False,
                            'max_agent_steps': 40, 'max_wall_minutes': 20,
                            'model': '记录实际运行模型与版本，不预设',
                            'human_revision': '自动原始输出另存；人工修订记录单独提交'},
            'submission_binding': OFFICIAL_BINDING,
            'material_version': '1.0.0',
            'case_material_nature': '主办方自编业务情景，配真实文献的有限摘录',
        }
        p = os.path.join(d, 'input.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(case, fh, ensure_ascii=False, indent=1)
        paths[cid] = p
    if common:
        cm = os.path.join(root, 'common')
        os.makedirs(cm, exist_ok=True)
        for name, txt in (('task-instruction.txt', OFFICIAL_TASK_INSTRUCTION),
                          ('output-requirements.md',
                           OFFICIAL_OUTPUT_REQUIREMENTS),
                          ('scoring-overview.md', OFFICIAL_SCORING_OVERVIEW)):
            with open(os.path.join(cm, name), 'w', encoding='utf-8') as fh:
                fh.write(txt)
    return paths


def place_materials(root, demo, cid='C01'):
    """把 demo 材料放到官方案例目录旁（materials/ 相对 input.json）。

    make_demo 的布局是 cases/C0X/materials/（每案自带），
    官方 input.json 的 materials/... 相对案例目录解析，直接复制即可。
    """
    src = os.path.join(demo, 'cases', cid, 'materials')
    dst = os.path.join(root, 'cases', cid, 'materials')
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def main():
    work = tempfile.mkdtemp(prefix='w25_cp_')
    demo = os.path.join(work, 'demo')
    make_demo.build(demo)
    root = os.path.join(work, 'environment')
    os.makedirs(root)
    paths = build_official(root, demo)

    # ============================================ A 官方形态正例
    print('\n--- A 官方契约真读 + 回落诚实 + 落盘确定性 + 证据层 ---')
    outs = {}
    for cid in ('C01', 'C02', 'C03'):
        out = os.path.join(work, 'out_' + cid)
        outs[cid] = out
        rc, so, se = run('emit_terms.py', '--case', paths[cid], '--out', out)
        check('A_%s_emit_rc0' % cid, rc == 0, (rc, se[:200]))
        res = load(os.path.join(out, 'result.json'))
        c0 = res['cases'][0]
        check('A_%s_success' % cid, res['status']['code'] == 'success',
              res['status'])
        # ① 契约真读
        pkg = load(os.path.join(out, cid, 'term_package.json'))
        oc = pkg['official_contract']
        check('A_%s_contract_available' % cid, oc['available'], oc)
        check('A_%s_contract_three_files' % cid,
              sorted(f['name'] for f in oc['files'])
              == ['output-requirements.md', 'scoring-overview.md',
                  'task-instruction.txt'], [f['name'] for f in oc['files']])
        check('A_%s_contract_sha_real' % cid,
              all(len(f['sha256']) == 64 and f['bytes'] > 0
                  for f in oc['files']))
        check('A_%s_constraints_all_true' % cid,
              all(v is True for v in oc['constraints'].values()),
              {k: v for k, v in oc['constraints'].items() if v is not True})
        check('A_%s_binding_carried' % cid,
              pkg.get('submission_binding') == OFFICIAL_BINDING)
        check('A_%s_run_profile_fixture' % cid,
              (pkg.get('run_profile') or {}).get('kind') == 'reference_fixture')
        # ② 回落诚实（官方形态 materials 未放置 → 必须回落且标注）
        check('A_%s_fallback_origin' % cid,
              c0['material_origin'] == 'case_with_frozen_fallback',
              c0['material_origin'])
        check('A_%s_substantive_output' % cid,
              c0['collected'] > 0 and c0['evidence'] > 0, c0)
        # ③ 落盘确定性（产物在输出根，不写回输入树）
        check('A_%s_out_at_root' % cid,
              c0['output_dir'] == os.path.join(out, cid), c0['output_dir'])
        check('A_%s_input_tree_clean' % cid,
              not os.path.isdir(os.path.join(root, 'cases', cid, 'outputs')))
        miss = [f for f in SEVEN
                if not os.path.isfile(os.path.join(out, cid, f))]
        check('A_%s_seven_files' % cid, not miss, miss)
        # ④ 证据层
        pv = c0.get('provenance') or {}
        check('A_%s_provenance_present' % cid, bool(pv) and not pv.get('error'),
              pv)
        check('A_%s_steps_5of6' % cid,
              pv.get('steps_executed') == 5 and pv.get('steps_total') == 6, pv)
        check('A_%s_verify_pass' % cid, pv.get('verify_pass') is True, pv)
        pj = load(os.path.join(out, cid, 'provenance.json'))
        check('A_%s_schema_w25' % cid, pj['schema'] == 'w25-term-provenance/1',
              pj['schema'])
        names = [s['step'] for s in pj['task_workflow']['steps']]
        check('A_%s_step_names_w25' % cid,
              'Step0.5_prepare_terms' in names
              and 'Step1_regrade_evidence' in names
              and 'Step3_independent_verify' in names, names)
        check('A_%s_prov_md' % cid,
              os.path.isfile(os.path.join(out, cid, 'PROVENANCE.md')))
        check('A_%s_verify_report' % cid,
              os.path.isfile(os.path.join(out, cid, 'verify_report.json')))
        # 独立核验器复核（不采信 emit 自报）
        rc2, so2, _ = run('verify_terms.py', '--case', paths[cid],
                          '--out', os.path.join(out, cid))
        check('A_%s_verify_rc0' % cid, rc2 == 0, (rc2, so2[:150]))

    # ============================================ B 坏例
    print('\n--- B 坏例全检出 ---')
    # B1 缺契约 → 如实记 missing，不伪造约束（回落仍工作）
    root_nc = os.path.join(work, 'env_no_common')
    os.makedirs(root_nc)
    p_nc = build_official(root_nc, demo, cases=('C01',), common=False)
    out_nc = os.path.join(work, 'out_no_common')
    rc, _, _ = run('emit_terms.py', '--case', p_nc['C01'], '--out', out_nc)
    pkg_nc = load(os.path.join(out_nc, 'C01', 'term_package.json'))
    oc_nc = pkg_nc['official_contract']
    check('B1_missing_contract_detected', oc_nc['available'] is False, oc_nc)
    check('B1_missing_fields_listed',
          sorted(m['field'] for m in oc_nc['missing'])
          == ['instructions', 'output_requirements'], oc_nc['missing'])
    # 契约文本全缺时，只有 network_policy 来自 input.json 字段可为 True，
    # 其余必须 None（不伪造）
    con_nc = oc_nc['constraints']
    check('B1_text_constraints_null',
          all(v is None for k, v in con_nc.items()
              if k != 'offline_materials_only'), con_nc)
    check('B1_warning_issued',
          any(i['code'] == 'common_contract_unavailable'
              for i in pkg_nc['issues']), pkg_nc['issues'])

    # B2 缺材料且冻结回落不可用 → blocked + 诚实空表 + 空输入不虚假成功
    orig = pt.frozen_materials_map
    pt.frozen_materials_map = lambda: {}
    try:
        pkg_b, _ = pt.build_package(p_nc['C01'], load(p_nc['C01']),
                                    os.path.join(work, 'out_blk'))
        check('B2_blocked_without_fallback', pkg_b['status'] == 'blocked',
              pkg_b['status'])
    finally:
        pt.frozen_materials_map = orig
    out_blk = os.path.join(work, 'out_blk_run')
    # 用 monkeypatch 后的子进程不可行，改走真实路径：把 source_index 指向不存在
    # 且临时移走冻结材料目录不可取（污染包）。用 verify 直接测空表判据：
    import emit_terms as et
    import verify_terms as vt
    d_blk = os.path.join(work, 'blk_case')
    pkg_b2 = {'case_id': 'CX', 'mode': 'audit', 'status': 'blocked',
              'case_path': p_nc['C01'],
              'issues': [{'code': 'source_index_missing',
                          'severity': 'blocked', 'detail': 'x'}],
              'sources': {'sources': []}, 'source_cards': {}, 'scope': [],
              'materials': {}, 'materials_missing': ['source_index'],
              'official_contract': {'available': False, 'files': [],
                                    'missing': [], 'constraints': {}},
              'target_term_count': 6,
              'network_policy': 'offline_materials_only',
              'domain': 'd', 'subfield': 's'}
    et.emit(pkg_b2, et.empty_result(pkg_b2), d_blk, ['test'], 0.0)
    vr = vt.verify(pkg_b2, d_blk)
    check('B2_empty_input_hint', vr['status_hint'] == 'empty_input',
          vr['status_hint'])
    check('B2_empty_code_present',
          any(i['code'] == 'V00_empty_input_blocked' for i in vr['issues']))
    pj_b = load(os.path.join(d_blk, 'provenance.json'))
    steps_b = {s['step']: s['status'] for s in pj_b['task_workflow']['steps']}
    check('B2_blocked_steps_honest',
          steps_b['Step1_regrade_evidence'] == 'blocked'
          and steps_b['Step2_mode_execute'] == 'blocked', steps_b)
    check('B2_inputs_missing_registered',
          pj_b['reproduction']['inputs']['n_missing'] >= 1
          and pj_b['reproduction']['inputs']['all_inputs_hashed'] is False)
    check('B2_empty_input_flag',
          pj_b['verification_boundary']['empty_input'] is True)
    # 空表核验 CLI 退出码不得为 0（虚假成功）。
    # 构造与 d_blk 同形态的阻塞案例输入（材料缺失），让 CLI 自己重建 pkg。
    cp_blk = os.path.join(work, 'blk_input.json')
    with open(cp_blk, 'w', encoding='utf-8') as fh:
        json.dump({'case_id': 'CX', 'mode': 'audit',
                   'source_index': 'materials/sources.json',
                   'network_policy': 'offline_materials_only',
                   'target_term_count': 6, 'scope': []}, fh)
    rc_b, so_b, _ = run('verify_terms.py', '--case', cp_blk, '--out', d_blk)
    check('B2_empty_verify_rc3', rc_b == 3, (rc_b, so_b[:200]))

    # ============================================ C 反例对照
    print('\n--- C 反例对照（条件翻转结论翻转） ---')
    # C1 真材料存在 → origin=case_provided（不回落）；缺失 → 回落。
    root_m = os.path.join(work, 'env_with_materials')
    os.makedirs(root_m)
    p_m = build_official(root_m, demo, cases=('C01',))
    place_materials(root_m, demo)
    out_m = os.path.join(work, 'out_with_materials')
    rc, _, se = run('emit_terms.py', '--case', p_m['C01'], '--out', out_m)
    check('C1_real_materials_rc0', rc == 0, se[:200])
    res_m = load(os.path.join(out_m, 'result.json'))
    check('C1_origin_case_provided',
          res_m['cases'][0]['material_origin'] == 'case_provided',
          res_m['cases'][0]['material_origin'])
    check('C1_origin_flips',
          res_m['cases'][0]['material_origin']
          != load(os.path.join(outs['C01'], 'result.json'))
          ['cases'][0]['material_origin'])
    # C2 契约在 vs 不在 → constraints 真值 vs None（B1 已测 None 侧）
    check('C2_constraints_flip',
          all(v is True for v in
              load(os.path.join(outs['C01'], 'C01', 'term_package.json'))
              ['official_contract']['constraints'].values())
          and any(v is None for v in con_nc.values()))
    # C3 回落材料被篡改 quote → 核验器仍拒绝（不采信自报，回查真实材料）
    out_t = os.path.join(work, 'out_tamper')
    shutil.copytree(os.path.join(outs['C01'], 'C01'),
                    os.path.join(out_t, 'C01'))
    evp = os.path.join(out_t, 'C01', 'evidence.json')
    ev = load(evp)
    ev['evidence'][0]['quote'] = '该文献指出微孔是指孔径小于两纳米的孔道。'
    with open(evp, 'w', encoding='utf-8') as fh:
        json.dump(ev, fh, ensure_ascii=False)
    rc_t, so_t, _ = run('verify_terms.py', '--case', paths['C01'],
                        '--out', os.path.join(out_t, 'C01'))
    check('C3_tamper_detected', rc_t == 1
          and 'V02_quote_not_verbatim' in so_t, (rc_t, so_t[:150]))

    # ============================================ D 边界与幂等
    print('\n--- D 边界 / 幂等 / 跨种子 ---')
    # D1 重跑：步骤数不变（幂等）
    out_r = os.path.join(work, 'out_rerun')
    run('emit_terms.py', '--case', paths['C01'], '--out', out_r)
    pj1 = load(os.path.join(out_r, 'C01', 'provenance.json'))
    run('emit_terms.py', '--case', paths['C01'], '--out', out_r)
    pj2 = load(os.path.join(out_r, 'C01', 'provenance.json'))
    check('D1_rerun_steps_stable',
          pj1['task_workflow']['n_executed']
          == pj2['task_workflow']['n_executed'],
          (pj1['task_workflow']['n_executed'],
           pj2['task_workflow']['n_executed']))
    # D2 跨种子：**同一工作目录**重跑（与回归 E 组同法），只变 PYTHONHASHSEED。
    # 不同目录会引入绝对路径差异（output_root/rerun_command），那不是哈希种子问题。
    sd = os.path.join(work, 'seedwork')
    hashes = []
    for seed in ('1', '999'):
        shutil.rmtree(sd, ignore_errors=True)
        rc, _, se = run('emit_terms.py', '--case', paths['C01'], '--out', sd,
                        env={'PYTHONHASHSEED': seed})
        if rc != 0:
            check('D2_seed_%s_run' % seed, False, se[:200])
            continue
        h = hashlib.sha256()
        for dp, dns, fns in os.walk(sd):
            dns.sort()
            for f in sorted(fns):
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, sd)
                if f in ('run-log.json',):
                    o = load(p)
                    for k in ('started_at', 'ended_at', 'wall_seconds'):
                        o.pop(k, None)
                    b = json.dumps(o, ensure_ascii=False,
                                   sort_keys=True).encode('utf-8')
                else:
                    b = open(p, 'rb').read()
                h.update(rel.encode('utf-8'))
                h.update(b)
        hashes.append(h.hexdigest())
    check('D2_cross_seed_identical', len(hashes) == 2
          and len(set(hashes)) == 1, hashes)
    # D3 无参数且无案例 → 冻结任务自证（不得零产物）
    out_z = os.path.join(work, 'out_zeroarg')
    rc, _, _ = run('emit_terms.py', '--out', out_z)
    check('D3_zeroarg_rc0', rc == 0, rc)
    res_z = load(os.path.join(out_z, 'result.json'))
    check('D3_zeroarg_three_cases', len(res_z['cases']) == 3,
          [c['case_id'] for c in res_z['cases']])

    shutil.rmtree(work, ignore_errors=True)
    bad = [n for n, ok, _ in RESULTS if not ok]
    print('\nCONTRACT+PROVENANCE %d/%d PASS'
          % (len(RESULTS) - len(bad), len(RESULTS)))
    if bad:
        print('FAILED: ' + ', '.join(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())