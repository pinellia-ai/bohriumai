#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归测试：四步实测法 —— 正例零误报 / 坏例全检出 / 边界退出码 / 跨种子一致。

运行：python3 selftest/regression_test.py
所有断言失败即退出码 1，并打印失败项明细。
"""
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
import defense_scan as ds                           # noqa: E402
import evidence_index as ei                         # noqa: E402
import verify_revision as vr                        # noqa: E402

RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                       ('  <<< ' + str(detail)) if not cond else ''))


def run(script, *args, **kw):
    env = dict(os.environ)
    env['PYTHONPATH'] = SCRIPTS
    env.update(kw.get('env', {}))
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)]
                       + list(args), capture_output=True, text=True, env=env,
                       cwd=kw.get('cwd', SCRIPTS))
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def prepare(demo, cid, out):
    return run('prepare_edit.py', '--case',
               os.path.join(demo, 'cases', cid, 'case.json'), '--out', out)


def verify(out):
    return run('verify_revision.py', '--out', out)


def main():
    work = tempfile.mkdtemp(prefix='d44_reg_')
    demo = os.path.join(work, 'demo')
    make_demo.build(demo)

    # =============================================== A 候选发现（16 项）
    print('\n--- A 候选发现与必保识别 ---')
    for cid in ('C01', 'C02', 'C03'):
        idx = ei.build_index(ei.read_text(
            os.path.join(demo, 'cases', cid, 'materials', 'evidence.md')))
        orig = ei.read_text(
            os.path.join(demo, 'cases', cid, 'materials', 'original.txt'))
        r = ds.scan(orig, idx)
        kinds = {c['kind'] for c in r['candidates']}
        check('A_%s_D1_detected' % cid, 'D1_ungrounded_doubt' in kinds, kinds)
        check('A_%s_D2_detected' % cid, 'D2_set_up_then_disavow' in kinds, kinds)
        check('A_%s_D3_detected' % cid, 'D3_vague_walkback' in kinds, kinds)
        check('A_%s_protected_nonempty' % cid, r['counts']['protected'] > 0)
        check('A_%s_facts_indexed' % cid, idx['fact_count'] >= 10,
              idx['fact_count'])
    # D1 不得误伤记录明确写出的限制
    idx2 = ei.build_index(ei.read_text(
        os.path.join(demo, 'cases', 'C02', 'materials', 'evidence.md')))
    r2 = ds.scan(ei.read_text(
        os.path.join(demo, 'cases', 'C02', 'materials', 'original.txt')), idx2)
    d1_texts = [c['text'] for c in r2['candidates']
                if c['kind'] == 'D1_ungrounded_doubt']
    check('A_D1_not_flag_reported_bias',
          not any('适应证偏倚' in t for t in d1_texts), d1_texts)
    check('A_D2_cross_sentence_pairing',
          any('+' in c['sentence_id'] for c in r2['candidates']
              if c['kind'] == 'D2_set_up_then_disavow'))

    # =============================================== B 正例零误报（3 项）
    print('\n--- B 正例零误报 ---')
    for cid in ('C01', 'C02', 'C03'):
        out = os.path.join(work, 'good_' + cid)
        rc, so, se = prepare(demo, cid, out)
        check('B_%s_prepare_rc0' % cid, rc == 0, se or so)
        shutil.copy(os.path.join(demo, 'revisions', 'good_%s.txt' % cid),
                    os.path.join(out, 'revision.txt'))
        rc, so, se = verify(out)
        res = load(os.path.join(out, 'result.json'))
        hard = [i for i in res.get('issues', [])
                if i['severity'] in ('critical', 'major')]
        check('B_%s_success' % cid, res['status']['code'] == 'success',
              res['status'])
        check('B_%s_no_hard_issue' % cid, not hard, hard)
        check('B_%s_protected_all_pass' % cid,
              all(p['pass'] for p in res['result']['protected_check']))
        check('B_%s_redundancy_all_removed' % cid,
              all(x['state'] != 'retained'
                  for x in res['result']['redundancy_check']))
        check('B_%s_contract_fields' % cid,
              all(k in res for k in ('case_id', 'result', 'evidence',
                                     'changes', 'status', 'uncertainties')))
        check('B_%s_evidence_nonempty' % cid, len(res['evidence']) > 0)
        check('B_%s_changes_nonempty' % cid, len(res['changes']) > 0)
        check('B_%s_text_nonempty' % cid, len(res['result']['text']) > 100)

    # =============================================== C 坏例全检出（16 项）
    print('\n--- C 坏例全检出 ---')
    # 每个坏例**必须**触发其对应的错误码，不是只看 status 非 success
    EXPECT = {
        'bad_design_deleted': ('C02', 'protected_limitation_deleted'),
        'bad_negative_deleted': ('C02', 'protected_limitation_deleted'),
        'bad_limit_deleted': ('C02', 'protected_limitation_deleted'),
        'bad_power_scope_deleted': ('C02', 'protected_limitation_deleted'),
        'bad_ci_lost': ('C02', 'protected_limitation_deleted'),
        'bad_number_changed': ('C02', 'numbers_added_ungrounded'),
        'bad_number_added': ('C02', 'numbers_added_ungrounded'),
        'bad_unit_changed': ('C02', 'protected_limitation_deleted'),
        'bad_plan_as_done': ('C02', 'major_fidelity_error'),
        'bad_claim_stronger': ('C02', 'fidelity_risk'),
        'bad_design_deleted_c03': ('C03', 'protected_limitation_deleted'),
        'bad_limit_deleted_c03': ('C03', 'protected_limitation_deleted'),
        'bad_negative_deleted_c03': ('C03', 'protected_limitation_deleted'),
        'bad_power_scope_deleted_c03': ('C03', 'protected_limitation_deleted'),
        'bad_unit_changed_c03': ('C03', 'major_fidelity_error'),
    }
    for name, (cid, want) in sorted(EXPECT.items()):
        out = os.path.join(work, name)
        prepare(demo, cid, out)
        shutil.copy(os.path.join(demo, 'revisions', name + '.txt'),
                    os.path.join(out, 'revision.txt'))
        verify(out)
        res = load(os.path.join(out, 'result.json'))
        codes = {i['code'] for i in res.get('issues', [])}
        check('C_%s_detected' % name, want in codes,
              'want=%s got=%s' % (want, sorted(codes)))
        check('C_%s_not_success' % name, res['status']['code'] != 'success',
              res['status'])

    # =============================================== D 边界退出码（8 项）
    print('\n--- D 边界与退出码 ---')
    for name, want_rc in (('empty_original', 2), ('empty_evidence', 2),
                          ('both_empty', 2), ('missing_materials', 2)):
        out = os.path.join(work, 'edge_' + name)
        rc, so, se = run('prepare_edit.py', '--case',
                         os.path.join(demo, 'edge', name, 'case.json'),
                         '--out', out)
        check('D_%s_rc%d' % (name, want_rc), rc == want_rc, (rc, so, se))
        if os.path.isfile(os.path.join(out, 'result.json')):
            res = load(os.path.join(out, 'result.json'))
            check('D_%s_contract_intact' % name,
                  all(k in res for k in ('case_id', 'result', 'evidence',
                                         'changes', 'status',
                                         'uncertainties')))
    out = os.path.join(work, 'edge_broken')
    rc, so, se = run('prepare_edit.py', '--case',
                     os.path.join(demo, 'edge', 'broken_json', 'case.json'),
                     '--out', out)
    check('D_broken_json_no_crash', rc in (0, 2), (rc, se))
    # 无修订稿
    out = os.path.join(work, 'norev')
    rc0, so0, se0 = prepare(demo, 'C01', out)
    check('D_norev_prepare_ok', rc0 == 0, (rc0, so0, se0))
    rc, so, se = verify(out)
    res = load(os.path.join(out, 'result.json'))
    check('D_no_revision_rc1', rc == 1, rc)
    check('D_no_revision_code', res['status']['reason'] == 'no_revision_input',
          res['status'])
    # 空修订稿
    open(os.path.join(out, 'revision.txt'), 'w').close()
    rc, so, se = verify(out)
    res = load(os.path.join(out, 'result.json'))
    check('D_empty_revision_code', res['status']['reason'] == 'empty_revision',
          res['status'])
    # 无编辑包
    out = os.path.join(work, 'nopkg')
    os.makedirs(out, exist_ok=True)
    rc, so, se = verify(out)
    check('D_no_package_rc2', rc == 2, rc)

    # =============================================== E 只读与幂等（4 项）
    print('\n--- E 只读保护与幂等 ---')
    out = os.path.join(work, 'idem')
    prepare(demo, 'C02', out)
    ev_p = os.path.join(demo, 'cases', 'C02', 'materials', 'evidence.md')
    or_p = os.path.join(demo, 'cases', 'C02', 'materials', 'original.txt')
    h_before = (ei.hashlib.sha256(open(ev_p, 'rb').read()).hexdigest(),
                ei.hashlib.sha256(open(or_p, 'rb').read()).hexdigest())
    shutil.copy(os.path.join(demo, 'revisions', 'good_C02.txt'),
                os.path.join(out, 'revision.txt'))
    verify(out)
    r1 = open(os.path.join(out, 'result.json'), encoding='utf-8').read()
    verify(out)
    r2 = open(os.path.join(out, 'result.json'), encoding='utf-8').read()
    h_after = (ei.hashlib.sha256(open(ev_p, 'rb').read()).hexdigest(),
               ei.hashlib.sha256(open(or_p, 'rb').read()).hexdigest())
    check('E_inputs_untouched', h_before == h_after)
    check('E_idempotent_result', r1 == r2)
    pkg = load(os.path.join(out, 'edit_package.json'))
    check('E_original_preserved_in_pkg',
          pkg['original_text'].strip() == ei.read_text(or_p).strip())
    check('E_scan_deterministic',
          pkg['scan_counts'] == load(
              os.path.join(out, 'defense_scan.json'))['counts'])

    # =============================================== F 跨种子一致（3 项）
    print('\n--- F 跨种子字节一致 ---')
    # **同一输出目录 + 重置输入**，只让 PYTHONHASHSEED 变。
    # 用两个不同临时目录比哈希必然不等（包里含绝对路径），那是路径差异。
    out = os.path.join(work, 'seed')
    hashes = []
    for seed in ('1', '999'):
        if os.path.isdir(out):
            shutil.rmtree(out)
        rc, so, se = run('prepare_edit.py', '--case',
                         os.path.join(demo, 'cases', 'C03', 'case.json'),
                         '--out', out, env={'PYTHONHASHSEED': seed})
        shutil.copy(os.path.join(demo, 'revisions', 'good_C03.txt'),
                    os.path.join(out, 'revision.txt'))
        run('verify_revision.py', '--out', out,
            env={'PYTHONHASHSEED': seed})
        blob = ''.join(open(os.path.join(out, n), encoding='utf-8').read()
                       for n in ('result.json', 'defense_scan.json',
                                 'evidence_index.json'))
        hashes.append(ei.hashlib.sha256(blob.encode('utf-8')).hexdigest())
    check('F_cross_seed_identical', hashes[0] == hashes[1], hashes)

    # =============================================== G 接口一致（3 项）
    print('\n--- G 脚本接口一致 ---')
    for alias in ('--out', '--out-dir'):
        out = os.path.join(work, 'alias' + alias.replace('-', ''))
        rc, so, se = run('prepare_edit.py', '--case',
                         os.path.join(demo, 'cases', 'C01', 'case.json'),
                         alias, out)
        check('G_prepare_%s' % alias, rc == 0 and os.path.isfile(
            os.path.join(out, 'edit_package.json')), (rc, se))
        shutil.copy(os.path.join(demo, 'revisions', 'good_C01.txt'),
                    os.path.join(out, 'revision.txt'))
        rc2, _, se2 = run('verify_revision.py', alias, out)
        check('G_verify_%s' % alias, rc2 == 0, (rc2, se2))
    out = os.path.join(work, 'positional')
    rc, so, se = run('prepare_edit.py', '--case',
                     os.path.join(demo, 'cases', 'C01', 'case.json'), out)
    check('G_prepare_positional', rc == 0, (rc, se))

    # =============================================== 汇总
    bad = [r for r in RESULTS if not r[1]]
    print('\n==== %d/%d PASS ====' % (len(RESULTS) - len(bad), len(RESULTS)))
    for n, _, d in bad:
        print('  FAIL %s  %s' % (n, d))
    shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())