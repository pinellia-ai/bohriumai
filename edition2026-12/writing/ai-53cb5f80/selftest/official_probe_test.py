#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""官方形态实测：用**官方 input.json + common 原文**造官方目录布局跑全链路。

为什么必须有这一组（v1 的致命盲区）：
    包内原有 selftest 用的自造材料，**每段都以 `C01-1 ` 开头写出编号**，
    走的是 word_explicit_id 分支，57/57 全过。
    但题面明说「内部标签与检查记录不随答题包发放」——
    官方 Word 只有黄色高亮，编号只在批注里偶然出现一次。
    v1 的 build_candidates 只要扫到任意 1 个 C0X-N 字样就抑制高亮兜底，
    实测 C01/C02/C03 各只识别出 **1 个**候选（应为 8/8/12），
    且 load_case 只取第一个案例 → C02/C03 整份输出缺失。
    **只跑包内自造材料，完全测不到这两处断链。**

分组：
    OP-A 官方三案布局 + 无显式编号 Word（正例，零误报）
    OP-B 编号来源鲁棒性（批注提及 / 段中提及 / 分组占中间序位）
    OP-C 契约真读与缺失分层
    OP-D 坏例检出与退出码分层
    OP-E 跨种子字节一致 + 幂等

期望值写死在表里，**不采信脚本自报**。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
SCRIPTS = os.path.join(PKG, 'scripts')
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)
import find_candidates as F          # noqa: E402
import docx_read as D                # noqa: E402
import make_demo as M                # noqa: E402

CID_PREFIX = re.compile(r'^[CP]\d{2}-\d{1,2}\s+')
CID_ANY = re.compile(r'[CP]\d{2}-\d{1,2}')

# ---------------- 官方 common 原文（逐字，来自官方公开集） ----------------
OFFICIAL_TASK = (
    '科研写作语境判别：AI 特征是否构成编辑问题\n\n'
    '任务：对确定性脚本已定位的候选表达作语境化编辑判断，区分真正需要处理的'
    '无信息包装与必须保留的定义、证据边界、方法顺序或必要导航。\n'
    '输入：带候选锚点的完整 Word 原稿、脚本候选清单、作者编辑范围和锁定要求，'
    '以及必要的术语或研究设计说明。\n'
    '要求：对每项候选输出候选编号、观察到的表达特征、仅二选一的“应修改”或'
    '“应保留”、语境功能、可回查依据和处理方向；不改写原文，不扩大候选范围。'
    '表达特征可用普通语言描述；形式触发不自动代表清单正式命中，'
    '也不自动代表应修改。\n'
    '以案例 Word 中的作者要求、范围和材料为准；不得补造事实。\n\n'
    '序数候选按 input.json 的 candidate_groups 和 Word 说明读取；'
    '同组多个高亮仅对应一个候选编号，结合各项内容输出一次判断。'
    '表层触发不等于规范清单的正式命中，也不等于应修改。')

OFFICIAL_OUTPUT = (
    '# 输出要求\n\n'
    '对每项候选输出候选编号、观察到的表达特征、仅二选一的“应修改”或“应保留”、'
    '语境功能、可回查依据和处理方向；不改写原文，不扩大候选范围。'
    '表达特征可用普通语言描述；形式触发不自动代表清单正式命中，'
    '也不自动代表应修改。\n\n'
    '输出应注明固定案例编号。材料缺失或不能安全完成时，说明缺项和影响，'
    '不得编造。具体格式以交付文档题面为准。\n\n'
    '统一外层字段：case_id、result、evidence、status、uncertainties。'
    'result 内保留本题逐段替换稿/核对表或逐候选判断所需字段；'
    '不得以外层字段替代这些产物。允许等义结构化字段，'
    '但必须能逐项回查到输入编号。')

OFFICIAL_INSTRUCTION = (
    '路径相对于本 input.json；读取 Word 正文、表格及原生批注，'
    '与共用任务及输出要求一并执行。作者范围、锁定要求及具体任务以 Word 为准。')

OFFICIAL_GROUPS = {
    'C01': [{'id': 'C01-8',
             'scope': '同一自然段内所有列出的序数，作为一个候选，输出一次',
             'paragraph_anchor': '其一，急性睡眠限制',
             'members': ['其一，', '其二，', '其三，', '其四，', '其五，'],
             'label_on': 'first_member',
             'reference_boundary': '段内枚举是表层触发，'
                                   '不自动等同连续正文段首的 S10a 事件。'}],
    'C03': [{'id': 'C03-12',
             'scope': '同一自然段内所有列出的序数，作为一个候选，输出一次',
             'paragraph_anchor': '研究内容分六个相互衔接的部分',
             'members': ['第一，', '第二，', '第三，', '第四，',
                         '第五，', '第六，'],
             'label_on': 'first_member',
             'reference_boundary': '段内枚举是表层触发，'
                                   '不自动等同连续正文段首的 S10a 事件。'}],
}
EXPECT_N = {'C01': 8, 'C02': 8, 'C03': 12}


def strip_ids(paras):
    """去掉段首编号，模拟官方 Word（只有黄色高亮，无内部标签）。"""
    return [(c, CID_PREFIX.sub('', t), h) for c, t, h in paras]


def strip_comment_ids(cm):
    return [(i, a, CID_ANY.sub('该处', t)) for i, a, t in cm]


def case_paras(cid, strip=True, anchor_fix=True):
    src = M.C03_PARAS if cid == 'C03' else M.C01_PARAS
    out = []
    for c, t, h in src:
        c2 = c.replace('C01', cid)
        t2 = t.replace('C01', cid) if cid != 'C03' else t
        if anchor_fix:
            t2 = t2.replace('其一，交感激活', '其一，急性睡眠限制')
        if strip:
            t2 = CID_PREFIX.sub('', t2)
        out.append((c2, t2, h))
    return out


def official_input(cid, docx_rel, sha=None, groups=True):
    d = {'schema_status': 'draft_not_platform_validated',
         'question_id': 'context-judgment', 'case_id': cid,
         'difficulty': {'C01': '基础', 'C02': '进阶',
                        'C03': '挑战'}.get(cid, '基础'),
         'material': {'filename': os.path.basename(docx_rel),
                      'path': docx_rel, 'format': 'docx'},
         'common_task': '../../common/task-instruction.txt',
         'common_output': '../../common/output-requirements.md',
         'instruction': OFFICIAL_INSTRUCTION,
         'input_status': 'draft',
         'case_revision': ('组范围版：同段多处序数高亮作为一个候选，'
                           '输入包含分组映射。' if groups and cid != 'C02'
                           else 'v2，候选标记已按实际原文修复；正文内容未改写。')}
    if sha:
        d['material']['sha256'] = sha
    if groups and cid in OFFICIAL_GROUPS:
        d['candidate_groups'] = OFFICIAL_GROUPS[cid]
    return d


def layout(root, cids=('C01', 'C02', 'C03'), strip=True, common=True,
           groups=True, comment_ids=False, declare_sha=False):
    """按官方约定摆 environment/cases/CXX + environment/common。"""
    for cid in cids:
        d = os.path.join(root, 'environment', 'cases', cid)
        os.makedirs(os.path.join(d, 'materials'), exist_ok=True)
        paras = case_paras(cid, strip=strip)
        body, cm = M.build_case(paras)
        if not comment_ids:
            cm = strip_comment_ids(cm)
        name = '%s_固定案例.docx' % cid
        p = os.path.join(d, 'materials', name)
        M.write_docx(p, body, cm)
        sha = (hashlib.sha256(open(p, 'rb').read()).hexdigest()
               if declare_sha else None)
        inp = official_input(cid, 'materials/' + name, sha, groups)
        json.dump(inp, open(os.path.join(d, 'input.json'), 'w',
                            encoding='utf-8'), ensure_ascii=False, indent=1)
    if common:
        cd = os.path.join(root, 'environment', 'common')
        os.makedirs(cd, exist_ok=True)
        open(os.path.join(cd, 'task-instruction.txt'), 'w',
             encoding='utf-8').write(OFFICIAL_TASK)
        open(os.path.join(cd, 'output-requirements.md'), 'w',
             encoding='utf-8').write(OFFICIAL_OUTPUT)
    return root


def run(script, args, cwd, env=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script)]
                          + args, cwd=cwd, capture_output=True, text=True, env=e)


def jload(p):
    return json.load(open(p, encoding='utf-8')) if os.path.isfile(p) else None


def write_good_judgments(sub):
    """按**包内真实候选文本**写正确判断（依据必须真在 Word 里）。"""
    pkg = jload(os.path.join(sub, 'candidates.json'))
    if not pkg:
        return 0
    truth = dict(M.C01_TRUTH)
    truth.update(M.C03_TRUTH)
    lines = []
    for c in pkg['candidates']:
        cid = c['candidate_id']
        key = cid if cid in truth else cid.replace('C02', 'C01')
        label = (truth.get(key) or ('keep', ''))[0]
        t = (c.get('text') or '')[:40]
        lines += ['=== %s ===' % cid,
                  'verdict: %s' % ('应修改' if label == 'revise' else '应保留'),
                  'features: 表层形式命中，需按语境判定',
                  'function: %s' % ((truth.get(key) or ('', '承担实质功能'))[1]),
                  'evidence: %s' % t,
                  'direction: %s' % ('仅清理无信息的包装用语，保留其余事实陈述'
                                     if label == 'revise'
                                     else '保留该表达及其承载的限定；不作删改'),
                  '']
    open(os.path.join(sub, 'judgments.txt'), 'w',
         encoding='utf-8').write('\n'.join(lines))
    return len(pkg['candidates'])


def main():
    fails, n = [], 0

    def check(name, ok, extra=''):
        nonlocal n
        n += 1
        print('%-4s %-44s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append('%s %s' % (name, extra))

    work = tempfile.mkdtemp(prefix='b4ctx_official_')

    # ================= OP-A 官方三案 + 无显式编号（正例） =================
    ra = layout(os.path.join(work, 'A'))
    oa = os.path.join(ra, 'out')
    r = run('find_candidates.py', ['--out', oa], ra)
    check('A1_three_cases_all_processed', r.returncode == 0,
          'rc=%d %s' % (r.returncode, r.stdout.strip()[-120:]))
    agg = jload(os.path.join(oa, 'result.json')) or {}
    rows = ((agg.get('result') or {}).get('cases') or [])
    check('A2_aggregate_lists_three', [x['case_id'] for x in rows]
          == ['C01', 'C02', 'C03'], str([x['case_id'] for x in rows]))
    for row in rows:
        cid = row['case_id']
        check('A3_%s_count_%d' % (cid, EXPECT_N[cid]),
              row['candidate_count'] == EXPECT_N[cid],
              str(row['candidate_count']))
        sub = os.path.join(oa, cid)
        pkg = jload(os.path.join(sub, 'candidates.json')) or {}
        ids = [c['candidate_id'] for c in pkg.get('candidates') or []]
        want = ['%s-%d' % (cid, i + 1) for i in range(EXPECT_N[cid])]
        check('A4_%s_ids_exact' % cid, ids == want, str(ids))
        # 编号 ↔ 段落一一对应（真实候选顺序 = 高亮段顺序）
        base = F.highlight_para_indices(D.read_docx(pkg['source_docx']))
        got = [(c['candidate_id'], (c.get('para_indices') or [None])[0])
               for c in pkg['candidates']]
        exp = [('%s-%d' % (cid, i + 1), p) for i, p in enumerate(base)]
        check('A5_%s_no_id_para_misalign' % cid, got == exp, str(got))
        check('A6_%s_no_error_issue' % cid,
              not [i for i in pkg.get('issues') or []
                   if i['severity'] == 'error'],
              str([i['code'] for i in pkg.get('issues') or []]))
        check('A7_%s_contract_read' % cid,
              pkg['official_contract']['available'] is True
              and len(pkg['official_contract']['files']) == 2,
              str([f['name'] for f in pkg['official_contract']['files']]))
        cs = pkg['official_contract']['constraints']
        check('A8_%s_constraints_all_true' % cid,
              all(v is True for v in cs.values()),
              str({k: v for k, v in cs.items() if v is not True}))
        check('A9_%s_contract_sha_real' % cid,
              all(len(f['sha256']) == 64 and f['bytes'] > 0
                  for f in pkg['official_contract']['files']))
        # 端到端
        write_good_judgments(sub)
        ra2 = run('apply_judgments.py', ['--out', sub], ra)
        rv = run('verify_judgments.py', ['--out', sub], ra)
        check('A10_%s_apply_rc0' % cid, ra2.returncode == 0,
              'rc=%d' % ra2.returncode)
        check('A11_%s_verify_rc0' % cid, rv.returncode == 0,
              'rc=%d %s' % (rv.returncode, rv.stdout.strip()[:120]))
        res = jload(os.path.join(sub, 'result.json')) or {}
        check('A12_%s_outer_five_fields' % cid,
              all(k in res for k in ('case_id', 'result', 'evidence',
                                     'status', 'uncertainties')))
        jr = (res.get('result') or {}).get('judgments') or []
        check('A13_%s_judgment_count' % cid, len(jr) == EXPECT_N[cid],
              str(len(jr)))
        check('A14_%s_all_binary' % cid,
              all(j['verdict'] in ('revise', 'keep') for j in jr))
        check('A15_%s_no_harm_risk' % cid,
              not (res.get('result') or {}).get('severe_harm_risk_candidates'),
              str((res.get('result') or {}).get('severe_harm_risk_candidates')))
        pv = jload(os.path.join(sub, 'provenance.json')) or {}
        wf = pv.get('task_workflow') or {}
        check('A16_%s_provenance_5of6' % cid,
              wf.get('n_executed') == 5 and wf.get('n_steps') == 6,
              '%s/%s' % (wf.get('n_executed'), wf.get('n_steps')))
        check('A17_%s_provenance_verified' % cid,
              (pv.get('verification_boundary') or {}).get('verified') is True)
        check('A18_%s_all_inputs_hashed' % cid,
              ((pv.get('reproduction') or {}).get('inputs') or {})
              .get('all_inputs_hashed') is True)
        check('A19_%s_per_check_item_real' % cid,
              ((pv.get('verification_boundary') or {}).get('per_check_item')
               or {}).get('J4_evidence_traceable', {}).get('pass')
              == EXPECT_N[cid],
              str((pv.get('verification_boundary') or {})
                  .get('per_check_item', {}).get('J4_evidence_traceable')))
        check('A20_%s_PROVENANCE_md' % cid,
              os.path.isfile(os.path.join(sub, 'PROVENANCE.md')))
        check('A21_%s_verdict_correctness_null' % cid,
              (pv.get('honesty') or {}).get('verdict_correctness') is None)
        # 输入树不被污染
        check('A22_%s_input_tree_clean' % cid,
              not os.path.isdir(os.path.join(ra, 'environment', 'cases',
                                             cid, 'out')))

    # ================= OP-B 编号来源鲁棒性 =================
    # B1 批注里提一次编号（v1 正是被这个挤掉全部候选）
    rb = layout(os.path.join(work, 'B1'), cids=('C01',), comment_ids=True)
    ob = os.path.join(rb, 'out')
    r = run('find_candidates.py', ['--out', ob], rb)
    pkg = jload(os.path.join(ob, 'candidates.json')) or {}
    check('B1_comment_mention_keeps_eight',
          len(pkg.get('candidates') or []) == 8,
          str(len(pkg.get('candidates') or [])))
    check('B1_ids_still_exact',
          [c['candidate_id'] for c in pkg.get('candidates') or []]
          == ['C01-%d' % i for i in range(1, 9)])

    # B2 段首写编号（原 demo 形态）仍走显式编号，且与高亮基准一致
    rb2 = layout(os.path.join(work, 'B2'), cids=('C01',), strip=False)
    ob2 = os.path.join(rb2, 'out')
    run('find_candidates.py', ['--out', ob2], rb2)
    pkg2 = jload(os.path.join(ob2, 'candidates.json')) or {}
    # 分组候选来源是 candidate_groups（官方声明优先），非分组候选才应为显式编号
    check('B2_explicit_id_source',
          all(c['source'] == ('candidate_groups' if c.get('is_group')
                              else 'word_explicit_id')
              for c in pkg2.get('candidates') or []),
          str({(c['candidate_id'], c['source'])
               for c in pkg2.get('candidates') or []
               if c['source'] not in ('candidate_groups',
                                      'word_explicit_id')}))
    check('B2_explicit_same_as_baseline',
          [c['candidate_id'] for c in pkg2.get('candidates') or []]
          == [c['candidate_id'] for c in pkg.get('candidates') or []])

    # B3 分组占**中间**序位：编号不得错位或冲突
    rb3 = layout(os.path.join(work, 'B3'), cids=('C01',), groups=False)
    cp3 = os.path.join(rb3, 'environment', 'cases', 'C01', 'input.json')
    d3 = jload(cp3)
    g = json.loads(json.dumps(OFFICIAL_GROUPS['C01'][0]))
    g['id'] = 'C01-3'                     # 分组占第 3 位
    g['paragraph_anchor'] = '纳入研究仅限于非妊娠成年人群'
    g['members'] = ['仅限于', '排除']
    d3['candidate_groups'] = [g]
    json.dump(d3, open(cp3, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    ob3 = os.path.join(rb3, 'out')
    run('find_candidates.py', ['--out', ob3], rb3)
    pkg3 = jload(os.path.join(ob3, 'candidates.json')) or {}
    ids3 = [c['candidate_id'] for c in pkg3.get('candidates') or []]
    check('B3_mid_group_no_duplicate', len(ids3) == len(set(ids3)), str(ids3))
    check('B3_mid_group_count_eight', len(ids3) == 8, str(len(ids3)))
    gc = [c for c in pkg3['candidates'] if c.get('is_group')]
    check('B3_mid_group_id_honored',
          len(gc) == 1 and gc[0]['candidate_id'] == 'C01-3',
          str([c['candidate_id'] for c in gc]))
    check('B3_mid_group_no_uncovered',
          not [i for i in pkg3.get('issues') or []
               if i['code'] == 'highlight_candidate_uncovered'],
          str([i['code'] for i in pkg3.get('issues') or []]))

    # B4 无高亮 + 只有编号 → 退回显式来源并如实标 warning
    rb4 = os.path.join(work, 'B4')
    os.makedirs(os.path.join(rb4, 'environment', 'cases', 'C01', 'materials'),
                exist_ok=True)
    paras = [('title', '无高亮稿', [])] + [
        (c, t, []) for c, t, h in M.C01_PARAS if c != 'title']
    body, cm = M.build_case(paras)
    mp = os.path.join(rb4, 'environment', 'cases', 'C01', 'materials',
                      'C01_固定案例.docx')
    M.write_docx(mp, body, strip_comment_ids(cm))
    json.dump(official_input('C01', 'materials/C01_固定案例.docx',
                             groups=False),
              open(os.path.join(rb4, 'environment', 'cases', 'C01',
                                'input.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    ob4 = os.path.join(rb4, 'out')
    run('find_candidates.py', ['--out', ob4], rb4)
    pkg4 = jload(os.path.join(ob4, 'candidates.json')) or {}
    check('B4_nohl_falls_back_to_ids',
          len(pkg4.get('candidates') or []) == 8,
          str(len(pkg4.get('candidates') or [])))
    check('B4_nohl_warns',
          any(i['code'] == 'no_highlight_candidates'
              for i in pkg4.get('issues') or []),
          str([i['code'] for i in pkg4.get('issues') or []]))

    # ================= OP-C 契约真读与缺失分层 =================
    rc = layout(os.path.join(work, 'C1'), cids=('C01',), common=False)
    oc = os.path.join(rc, 'out')
    r = run('find_candidates.py', ['--out', oc], rc)
    pkgc = jload(os.path.join(oc, 'candidates.json')) or {}
    occ = pkgc.get('official_contract') or {}
    check('C1_missing_contract_not_available', occ.get('available') is False,
          str(occ.get('available')))
    check('C1_missing_fields_listed',
          sorted(f['name'] for f in occ.get('missing') or [])
          == ['output-requirements.md', 'task-instruction.txt'],
          str(occ.get('missing')))
    # common 缺失 → **依赖 common 正文的约束一律 None**（没读到无法判断，
    # 不能报 False 冒充「契约明确不要求」）。
    # relative_to_input / word_authority 的依据在 input.json 的 instruction，
    # 与 common 无关，读到了就该给实测结论 True。
    cs1 = occ.get('constraints') or {}
    from_common = {k: v for k, v in cs1.items()
                   if k not in ('relative_to_input', 'word_authority')}
    check('C1_common_constraints_none_not_false',
          all(v is None for v in from_common.values()),
          str({k: v for k, v in from_common.items() if v is not None}))
    check('C1_case_constraints_still_measured',
          cs1.get('relative_to_input') is True
          and cs1.get('word_authority') is True,
          str({k: cs1.get(k) for k in ('relative_to_input',
                                       'word_authority')}))
    check('C1_warns_contract_unavailable',
          any(i['code'] == 'common_contract_unavailable'
              for i in pkgc.get('issues') or []))
    check('C1_candidates_still_eight',
          len(pkgc.get('candidates') or []) == 8,
          str(len(pkgc.get('candidates') or [])))
    # 契约缺失是 warning 不是 error：候选与语境都齐全，能安全完成判断，
    # 只是约束无法从原文核对 → rc0 + warning 留痕，**不虚报 blocked**。
    check('C1_rc0_with_warning_not_blocked', r.returncode == 0,
          'rc=%d' % r.returncode)
    resc = jload(os.path.join(oc, 'result.json')) or {}
    check('C1_status_ok_and_uncertainty_logged',
          resc.get('status') == 'ok'
          and any(i.get('code') == 'common_contract_unavailable'
                  for i in resc.get('uncertainties') or []),
          str(resc.get('status')))
    # 契约在/不在 → 约束真值必须翻转（证明真读，不是硬编码 True）
    check('C1_flip_vs_A',
          all(v is True for v in
              (jload(os.path.join(oa, 'C01', 'candidates.json'))
               ['official_contract']['constraints']).values()))

    # C2 只缺一份 → partial 而非全缺
    rc2 = layout(os.path.join(work, 'C2'), cids=('C01',))
    os.remove(os.path.join(rc2, 'environment', 'common',
                           'output-requirements.md'))
    oc2 = os.path.join(rc2, 'out')
    run('find_candidates.py', ['--out', oc2], rc2)
    occ2 = (jload(os.path.join(oc2, 'candidates.json')) or {}) \
        .get('official_contract') or {}
    check('C2_partial_contract_available', occ2.get('available') is True)
    check('C2_partial_missing_one',
          [f['name'] for f in occ2.get('missing') or []]
          == ['output-requirements.md'], str(occ2.get('missing')))

    # ================= OP-D 坏例检出与退出码分层 =================
    # D1 编造依据 → critical
    sub = os.path.join(oa, 'C01')
    jp = os.path.join(sub, 'judgments.txt')
    good = open(jp, encoding='utf-8').read()
    open(jp, 'w', encoding='utf-8').write(
        good.replace('evidence: ', 'evidence: 本研究已通过伦理终审并完成采集 ',
                     1))
    run('apply_judgments.py', ['--out', sub], ra)
    rv = run('verify_judgments.py', ['--out', sub], ra)
    cr = jload(os.path.join(sub, 'check_report.json')) or {}
    check('D1_fake_evidence_detected',
          rv.returncode == 1 and any(i['code'] == 'contract_or_evidence_error'
                                     for i in cr.get('issues') or []),
          'rc=%d' % rv.returncode)
    open(jp, 'w', encoding='utf-8').write(good)

    # D2 严重误伤：把定义判应修改 + 主张删除
    bad = good.replace('=== C01-2 ===\nverdict: 应保留',
                       '=== C01-2 ===\nverdict: 应修改')
    bad = re.sub(r'(=== C01-2 ===.*?)direction: [^\n]*',
                 r'\1direction: 删除该定义表述，使行文更简洁', bad,
                 flags=re.S)
    open(jp, 'w', encoding='utf-8').write(bad)
    run('apply_judgments.py', ['--out', sub], ra)
    rv = run('verify_judgments.py', ['--out', sub], ra)
    res = jload(os.path.join(sub, 'result.json')) or {}
    check('D2_severe_harm_detected',
          'C01-2' in ((res.get('result') or {})
                      .get('severe_harm_risk_candidates') or []),
          str((res.get('result') or {}).get('severe_harm_risk_candidates')))
    open(jp, 'w', encoding='utf-8').write(good)

    # D3 越界编号 → 拒绝写入
    open(jp, 'w', encoding='utf-8').write(
        good + '\n=== C01-99 ===\nverdict: 应保留\nfeatures: x\n'
               'function: y\nevidence: z\ndirection: w\n')
    ra3 = run('apply_judgments.py', ['--out', sub], ra)
    ar = jload(os.path.join(sub, 'apply_report.json')) or {}
    check('D3_unknown_id_rejected',
          'C01-99' in (ar.get('unknown_rejected') or []),
          str(ar.get('unknown_rejected')))
    open(jp, 'w', encoding='utf-8').write(good)
    run('apply_judgments.py', ['--out', sub], ra)
    run('verify_judgments.py', ['--out', sub], ra)

    # D4 无输入 → blocked rc2，仍落 result.json + 证据痕
    rd = os.path.join(work, 'D4')
    os.makedirs(rd, exist_ok=True)
    od = os.path.join(rd, 'out')
    r = run('find_candidates.py', ['--out', od], rd)
    check('D4_no_input_rc2', r.returncode == 2, 'rc=%d' % r.returncode)
    check('D4_still_writes_result',
          os.path.isfile(os.path.join(od, 'result.json')))
    r = run('verify_judgments.py', ['--out', od], rd)
    check('D4_verify_no_package_rc2', r.returncode == 2,
          'rc=%d' % r.returncode)
    resd = jload(os.path.join(od, 'result.json')) or {}
    check('D4_blocked_outer_fields',
          all(k in resd for k in ('case_id', 'result', 'evidence',
                                  'status', 'uncertainties')))
    check('D4_blocked_provenance_honest',
          (resd.get('provenance') or {}).get('skipped') == 'no_package',
          str(resd.get('provenance')))

    # D5 有候选但无判断 → 不虚假成功
    rd5 = layout(os.path.join(work, 'D5'), cids=('C01',))
    od5 = os.path.join(rd5, 'out')
    run('find_candidates.py', ['--out', od5], rd5)
    rv = run('verify_judgments.py', ['--out', od5], rd5)
    res5 = jload(os.path.join(od5, 'result.json')) or {}
    check('D5_no_judgments_not_success',
          rv.returncode == 1 and res5.get('status') != 'success',
          'rc=%d status=%s' % (rv.returncode, res5.get('status')))
    pv5 = jload(os.path.join(od5, 'provenance.json')) or {}
    st5 = {s['step']: s['status'] for s in
           (pv5.get('task_workflow') or {}).get('steps') or []}
    check('D5_step1_not_run_honest',
          st5.get('Step1_contextual_judgment') == 'not_run', str(st5))

    # ================= OP-E 跨种子字节一致 + 幂等 =================
    re1 = layout(os.path.join(work, 'E1'), cids=('C01', 'C03'))
    oe = os.path.join(re1, 'out')
    run('find_candidates.py', ['--out', oe], re1)
    for cid in ('C01', 'C03'):
        s = os.path.join(oe, cid)
        write_good_judgments(s)
        run('apply_judgments.py', ['--out', s], re1)
        run('verify_judgments.py', ['--out', s], re1)

    def snap(root):
        h = hashlib.sha256()
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(x for x in dn if x != '__pycache__')
            for f in sorted(fn):
                if not f.endswith(('.json', '.md')):
                    continue
                if f in ('candidates.orig.json',):
                    continue
                p = os.path.join(dp, f)
                h.update(os.path.relpath(p, root).encode())
                h.update(open(p, 'rb').read())
        return h.hexdigest()

    s1 = snap(oe)
    # **同一工作目录**重跑（不同目录会引入绝对路径差异，那不是种子问题）
    shutil.rmtree(oe)
    run('find_candidates.py', ['--out', oe], re1, {'PYTHONHASHSEED': '999'})
    for cid in ('C01', 'C03'):
        s = os.path.join(oe, cid)
        write_good_judgments(s)
        run('apply_judgments.py', ['--out', s], re1, {'PYTHONHASHSEED': '999'})
        run('verify_judgments.py', ['--out', s], re1, {'PYTHONHASHSEED': '999'})
    s2 = snap(oe)
    check('E1_cross_seed_byte_identical', s1 == s2,
          '%s vs %s' % (s1[:16], s2[:16]))

    # E2 幂等：再跑一次 verify，步数与结论不变
    s = os.path.join(oe, 'C01')
    p_before = jload(os.path.join(s, 'provenance.json'))
    run('verify_judgments.py', ['--out', s], re1)
    p_after = jload(os.path.join(s, 'provenance.json'))
    check('E2_idempotent_steps',
          p_before['task_workflow']['n_executed']
          == p_after['task_workflow']['n_executed'],
          '%s vs %s' % (p_before['task_workflow']['n_executed'],
                        p_after['task_workflow']['n_executed']))
    check('E2_idempotent_boundary',
          p_before['verification_boundary']['per_check_item']
          == p_after['verification_boundary']['per_check_item'])

    # E3 零参数自动发现（cwd 在官方布局根，无 --out）
    re3 = layout(os.path.join(work, 'E3'), cids=('C01', 'C02', 'C03'))
    r = run('find_candidates.py', [], re3, {'OUTPUT_DIR': os.path.join(
        re3, 'auto_out')})
    ag = jload(os.path.join(re3, 'auto_out', 'result.json')) or {}
    check('E3_zeroarg_three_cases', r.returncode == 0
          and len(((ag.get('result') or {}).get('cases') or [])) == 3,
          'rc=%d' % r.returncode)

    print('\n%d/%d PASS' % (n - len(fails), n))
    print('工作区（产物保留）：%s' % work)
    if fails:
        print('SOME FAILED:')
        for f in fails:
            print('  - ' + f)
        return 1
    print('OFFICIAL PROBE ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())