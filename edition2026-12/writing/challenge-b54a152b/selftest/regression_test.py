#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归测试：正例零误报 / 坏例全检出 / 边界退出码 / 跨种子一致。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import make_demo                                    # noqa: E402
import draft_audit as da                            # noqa: E402
import evidence_index as ei                         # noqa: E402
import outline_triage as ot                         # noqa: E402

R = []


def check(name, cond, detail=''):
    R.append((name, bool(cond), detail))
    print('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                       ('  <<< ' + str(detail)) if not cond else ''))


def run(script, *args, **kw):
    env = dict(os.environ, PYTHONPATH=SCRIPTS)
    env.update(kw.get('env', {}))
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)]
                       + list(args), capture_output=True, text=True, env=env,
                       cwd=SCRIPTS)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def load(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def prep(demo, cid, out):
    return run('prepare_draft.py', '--case',
               os.path.join(demo, 'cases', cid, 'input.json'), '--out', out)


def main():
    work = tempfile.mkdtemp(prefix='d54_reg_')
    demo = os.path.join(work, 'demo')
    make_demo.build(demo)

    # ====================================== A 提纲分诊
    print('\n--- A 提纲来源状态分诊 ---')
    for cid in ('C01', 'C02', 'C03'):
        idx = ei.build_index(ei.read_text(
            os.path.join(demo, 'cases', cid, 'materials', 'evidence.md')))
        tr = ot.triage(ei.read_text(
            os.path.join(demo, 'cases', cid, 'materials', 'outline.md')), idx)
        c = tr['counts']
        check('A_%s_fact_items' % cid, c.get('fact', 0) >= 4, c)
        check('A_%s_open_items' % cid, c.get('open', 0) == 3, c)
        check('A_%s_future_items' % cid, c.get('future', 0) == 1, c)
        check('A_%s_no_unclassified' % cid, not c.get('unclassified'), c)
        opens = [x for x in tr['items'] if x['source_state'] == 'open']
        check('A_%s_open_has_rule' % cid,
              all('禁止' in x['drafting_rule'] for x in opens))
        check('A_%s_open_basis_tag' % cid,
              all(x['basis'] == 'explicit_tag' for x in opens),
              [x['basis'] for x in opens])

    # ====================================== B 正例零误报
    print('\n--- B 正例零误报 ---')
    TARGET = {'C01': (350, 500), 'C02': (350, 500), 'C03': (500, 700)}
    for cid in ('C01', 'C02', 'C03'):
        out = os.path.join(work, 'good_' + cid)
        rc, so, se = prep(demo, cid, out)
        check('B_%s_prepare_rc0' % cid, rc == 0, se or so)
        shutil.copy(os.path.join(demo, 'drafts', 'good_%s.txt' % cid),
                    os.path.join(out, 'draft.txt'))
        rc, so, se = run('verify_draft.py', '--out', out)
        res = load(os.path.join(out, 'result.json'))
        check('B_%s_success' % cid, res['status']['code'] == 'success',
              res['status'])
        check('B_%s_rc0' % cid, rc == 0, (rc, se))
        check('B_%s_no_issue' % cid, not res['issues'], res['issues'])
        cov = res['result']['required_coverage']
        check('B_%s_coverage_full' % cid, all(c['present'] for c in cov),
              [c['fact_id'] for c in cov if not c['present']])
        lo, hi = TARGET[cid]
        zh = res['result']['char_count_zh']
        check('B_%s_word_target' % cid, lo <= zh <= hi, (zh, lo, hi))
        check('B_%s_discussion_exists' % cid,
              os.path.isfile(os.path.join(out, 'discussion.md')))
        disc = ei.read_text(os.path.join(out, 'discussion.md'))
        check('B_%s_discussion_is_body' % cid,
              disc.strip() == res['result']['text'].strip())
        check('B_%s_no_selftable_in_body' % cid,
              '自评' not in disc and '来源表' not in disc
              and '|核验|' not in disc)
        check('B_%s_contract_fields' % cid,
              all(k in res for k in ('case_id', 'result', 'evidence',
                                     'status', 'uncertainties')))
        check('B_%s_evidence_nonempty' % cid, len(res['evidence']) > 0)

    # ====================================== C 坏例全检出
    print('\n--- C 坏例全检出 ---')
    EXPECT = {
        'bad_hypothesis_as_defect': ('C02', 'A1_hypothesis_as_defect'),
        'bad_hypothesis_as_defect_c03': ('C03', 'A1_hypothesis_as_defect'),
        'bad_ungrounded_caveat': ('C02', 'A2_ungrounded_caveat'),
        'bad_plan_as_done': ('C02', 'A3_plan_as_done'),
        'bad_design_missing': ('C02', 'A4_required_boundary_missing'),
        'bad_negative_missing': ('C02', 'A4_required_boundary_missing'),
        'bad_limit_missing': ('C02', 'A4_required_boundary_missing'),
        'bad_power_scope_missing': ('C02', 'A4_required_boundary_missing'),
        'bad_power_scope_missing_c03': ('C03', 'A4_required_boundary_missing'),
        'bad_number_changed': ('C02', 'fabricated_numbers'),
        'bad_number_fabricated': ('C02', 'fabricated_numbers'),
        'bad_unit_changed_c03': ('C03', 'unit_changed'),
    }
    for name, (cid, want) in sorted(EXPECT.items()):
        out = os.path.join(work, name)
        prep(demo, cid, out)
        shutil.copy(os.path.join(demo, 'drafts', name + '.txt'),
                    os.path.join(out, 'draft.txt'))
        run('verify_draft.py', '--out', out)
        res = load(os.path.join(out, 'result.json'))
        codes = {i['code'] for i in res['issues']}
        check('C_%s_detected' % name, want in codes,
              'want=%s got=%s' % (want, sorted(codes)))
        check('C_%s_not_success' % name, res['status']['code'] != 'success')

    # ====================================== D 边界退出码
    print('\n--- D 边界与退出码 ---')
    for name in ('empty_evidence', 'both_empty', 'missing_materials'):
        out = os.path.join(work, 'edge_' + name)
        rc, so, se = run('prepare_draft.py', '--case',
                         os.path.join(demo, 'edge', name, 'input.json'),
                         '--out', out)
        check('D_%s_rc2' % name, rc == 2, (rc, so, se))
        res = load(os.path.join(out, 'result.json'))
        check('D_%s_contract_intact' % name,
              all(k in res for k in ('case_id', 'result', 'evidence',
                                     'status', 'uncertainties')))
    # 空提纲：warning 不 blocked（记录仍可起草）
    out = os.path.join(work, 'edge_empty_outline')
    rc, so, se = run('prepare_draft.py', '--case',
                     os.path.join(demo, 'edge', 'empty_outline', 'input.json'),
                     '--out', out)
    check('D_empty_outline_rc0', rc == 0, (rc, so, se))
    pkg = load(os.path.join(out, 'draft_package.json'))
    check('D_empty_outline_warning',
          any(i['code'] == 'no_outline_material' for i in pkg['issues']))
    # 坏 JSON
    out = os.path.join(work, 'edge_broken')
    rc, so, se = run('prepare_draft.py', '--case',
                     os.path.join(demo, 'edge', 'broken_json', 'input.json'),
                     '--out', out)
    check('D_broken_json_no_crash', rc in (0, 2), (rc, se))
    # 无起草稿 / 空起草稿 / 无包
    out = os.path.join(work, 'nodraft')
    prep(demo, 'C01', out)
    rc, so, se = run('verify_draft.py', '--out', out)
    res = load(os.path.join(out, 'result.json'))
    check('D_no_draft_rc1', rc == 1, rc)
    check('D_no_draft_code', res['status']['reason'] == 'no_draft_input')
    open(os.path.join(out, 'draft.txt'), 'w').close()
    rc, so, se = run('verify_draft.py', '--out', out)
    res = load(os.path.join(out, 'result.json'))
    check('D_empty_draft_code', res['status']['reason'] == 'empty_draft')
    out = os.path.join(work, 'nopkg')
    os.makedirs(out, exist_ok=True)
    rc, so, se = run('verify_draft.py', '--out', out)
    check('D_no_package_rc2', rc == 2, rc)
    check('D_no_package_result',
          os.path.isfile(os.path.join(out, 'result.json')))

    # ====================================== E 只读幂等
    print('\n--- E 只读保护与幂等 ---')
    out = os.path.join(work, 'idem')
    prep(demo, 'C02', out)
    srcs = [os.path.join(demo, 'cases', 'C02', 'materials', f)
            for f in ('evidence.md', 'outline.md', 'evidence.json')]
    before = {p: ei.hashlib.sha256(open(p, 'rb').read()).hexdigest()
              for p in srcs}
    shutil.copy(os.path.join(demo, 'drafts', 'good_C02.txt'),
                os.path.join(out, 'draft.txt'))
    run('verify_draft.py', '--out', out)
    r1 = open(os.path.join(out, 'result.json'), encoding='utf-8').read()
    run('verify_draft.py', '--out', out)
    r2 = open(os.path.join(out, 'result.json'), encoding='utf-8').read()
    after = {p: ei.hashlib.sha256(open(p, 'rb').read()).hexdigest()
             for p in srcs}
    check('E_inputs_untouched', before == after)
    check('E_idempotent', r1 == r2)

    # ====================================== F 跨种子
    print('\n--- F 跨种子字节一致 ---')
    out = os.path.join(work, 'seed')
    hs = []
    for seed in ('1', '999'):
        if os.path.isdir(out):
            shutil.rmtree(out)
        run('prepare_draft.py', '--case',
            os.path.join(demo, 'cases', 'C03', 'input.json'), '--out', out,
            env={'PYTHONHASHSEED': seed})
        shutil.copy(os.path.join(demo, 'drafts', 'good_C03.txt'),
                    os.path.join(out, 'draft.txt'))
        run('verify_draft.py', '--out', out, env={'PYTHONHASHSEED': seed})
        blob = ''.join(open(os.path.join(out, n), encoding='utf-8').read()
                       for n in ('result.json', 'outline_triage.json',
                                 'evidence_index.json', 'discussion.md'))
        hs.append(ei.hashlib.sha256(blob.encode()).hexdigest())
    check('F_cross_seed_identical', hs[0] == hs[1], hs)

    # ====================================== G 接口一致
    print('\n--- G 脚本接口一致 ---')
    for alias in ('--out', '--out-dir'):
        out = os.path.join(work, 'al' + alias.replace('-', ''))
        rc, so, se = run('prepare_draft.py', '--case',
                         os.path.join(demo, 'cases', 'C01', 'input.json'),
                         alias, out)
        check('G_prepare_%s' % alias, rc == 0, (rc, se))
        shutil.copy(os.path.join(demo, 'drafts', 'good_C01.txt'),
                    os.path.join(out, 'draft.txt'))
        rc2, _, se2 = run('verify_draft.py', alias, out)
        check('G_verify_%s' % alias, rc2 == 0, (rc2, se2))
    out = os.path.join(work, 'positional')
    rc, so, se = run('prepare_draft.py', '--case',
                     os.path.join(demo, 'cases', 'C01', 'input.json'), out)
    check('G_prepare_positional', rc == 0, (rc, se))

    bad = [x for x in R if not x[1]]
    print('\n==== %d/%d PASS ====' % (len(R) - len(bad), len(R)))
    for n, _, d in bad:
        print('  FAIL %s %s' % (n, d))
    shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())