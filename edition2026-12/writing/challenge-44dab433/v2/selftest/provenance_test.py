#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S 维度证据层专项实测：证明它记的是**实测事实**，不是空转的自报。

四步实测法：
  A 正例零误报 —— 好修订稿：流程全执行、必保全保住、输入全哈希
  B 坏例全检出 —— 删设计边界 / 篡改材料 / 缺材料 / 无修订稿，证据必须如实反映
  C 边界退出码 —— blocked 也落证据，且如实记 not_run
  D 跨种子一致 —— PYTHONHASHSEED 不同，证据块字节相同

关键反例对照（证明判据非恒真）：
  B1 删掉必保设计边界 → boundary_protection.all_kept 必须由 True 翻 False
  B2 篡改研究记录字节 → inputs 里的 sha256 必须真的变
  B3 不写 revision.txt → Step2 必须记 not_run，不能记 executed
"""
import hashlib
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

import make_demo  # noqa: E402

RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                       ('  <<< ' + str(detail)[:160]) if not cond else ''))


def run(script, args, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args,
                          capture_output=True, text=True, env=e)


def prepare(case, out):
    return run('prepare_edit.py', ['--case', case, '--out', out])


def verify(out, env=None):
    return run('verify_revision.py', ['--out', out], env=env)


def load(out, name):
    p = os.path.join(out, name)
    if not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def main():
    demo = os.path.join(HERE, 'demo')
    if not os.path.isdir(demo):
        make_demo.main() if hasattr(make_demo, 'main') else None
    if not os.path.isdir(demo):
        subprocess.run([sys.executable, os.path.join(HERE, 'make_demo.py')],
                       check=True)
    tmp = tempfile.mkdtemp(prefix='prov-test-')

    def case(c):
        return os.path.join(demo, 'cases', c, 'case.json')

    def good(c):
        return os.path.join(demo, 'revisions', 'good_%s.txt' % c)

    def bad(name, c='C02'):
        # demo 的命名约定：C02 坏例无后缀，C03 坏例带 _c03
        suffix = '_c03' if c == 'C03' else ''
        return os.path.join(demo, 'revisions', '%s%s.txt' % (name, suffix))

    # ---------------- A 正例 ----------------
    print('\n--- A 正例：好修订稿 ---')
    a = os.path.join(tmp, 'A')
    prepare(case('C02'), a)
    shutil.copy(good('C02'), os.path.join(a, 'revision.txt'))
    p = verify(a)
    res = load(a, 'result.json')
    prov = load(a, 'provenance.json')
    check('A_provenance_exists', prov is not None)
    check('A_result_has_provenance', 'provenance' in (res or {}))
    check('A_schema', (prov or {}).get('schema') == 'dw02-provenance/1')
    wf = prov['task_workflow']
    bp = prov['boundary_protection']
    rp = prov['reproduction']
    check('A_all_steps_executed', wf['n_executed'] == 5,
          '%d/%d' % (wf['n_executed'], wf['n_steps']))
    check('A_contract_fields_complete',
          len(wf['contract_fields_present']) == 6, wf['contract_fields_present'])
    check('A_boundary_all_kept', bp['all_kept'] and bp['n_lost'] == 0, bp)
    check('A_boundary_nonempty', bp['n_protected'] > 0)
    check('A_inputs_all_hashed', rp['inputs']['all_inputs_hashed'])
    check('A_no_missing_inputs', rp['inputs']['n_missing'] == 0)
    check('A_scripts_hashed',
          len(rp['scripts']) >= 6 and all(s['sha256'] for s in rp['scripts']))
    check('A_no_third_party', rp['third_party_deps'] == [])
    check('A_semantic_null', prov['honesty']['semantic_verdicts'] is None)
    check('A_provenance_md', os.path.isfile(os.path.join(a, 'PROVENANCE.md')))
    check('A_rerun_command_present',
          'prepare_edit.py' in prov['input_reuse']['rerun_command']
          and 'verify_revision.py' in prov['input_reuse']['rerun_command'])

    # ---------------- B 坏例 ----------------
    print('\n--- B 坏例：证据必须如实反映 ---')
    # B1 删设计边界 → all_kept 必须翻 False
    b1 = os.path.join(tmp, 'B1')
    prepare(case('C02'), b1)
    shutil.copy(bad('bad_design_deleted', 'C02'), os.path.join(b1, 'revision.txt'))
    verify(b1)
    pb1 = load(b1, 'provenance.json')
    check('B1_boundary_flips_false', not pb1['boundary_protection']['all_kept'],
          pb1['boundary_protection'])
    check('B1_red_line_triggered', pb1['boundary_protection']['red_line_triggered'])
    check('B1_lost_detail_nonempty',
          len(pb1['boundary_protection']['lost_detail']) > 0)
    check('B1_verdict_actually_differs',
          bp['all_kept'] != pb1['boundary_protection']['all_kept'])

    # B2 篡改研究记录 → 哈希必须真变（证明不是抄包里的值）
    b2 = os.path.join(tmp, 'B2')
    shutil.copytree(os.path.join(demo, 'cases', 'C02'), os.path.join(b2, 'case'))
    prepare(os.path.join(b2, 'case', 'case.json'), b2)
    prov_before = load(b2, 'provenance.json')
    ev = os.path.join(b2, 'case', 'materials', 'evidence.md')
    with open(ev, 'rb') as fh:
        raw = fh.read()
    h_before = hashlib.sha256(raw).hexdigest()
    with open(ev, 'ab') as fh:
        fh.write('\n<!-- tampered -->\n'.encode('utf-8'))
    shutil.copy(good('C02'), os.path.join(b2, 'revision.txt'))
    verify(b2)
    pb2 = load(b2, 'provenance.json')
    ev_rows = [r for r in pb2['reproduction']['inputs']['files']
               if r['role'].endswith('evidence.md')]
    check('B2_hash_actually_changed',
          ev_rows and ev_rows[0]['sha256'] != h_before,
          ev_rows[0]['sha256'] if ev_rows else None)
    check('B2_hash_matches_real_file',
          ev_rows and ev_rows[0]['sha256'] == hashlib.sha256(
              open(ev, 'rb').read()).hexdigest())

    # B3 无修订稿 → Step2 必须 not_run
    b3 = os.path.join(tmp, 'B3')
    prepare(case('C01'), b3)
    verify(b3)
    pb3 = load(b3, 'provenance.json')
    s2 = [s for s in pb3['task_workflow']['steps']
          if s['step'] == 'Step2_write_revision'][0]
    check('B3_step2_not_run', s2['status'] == 'not_run', s2)
    check('B3_fewer_steps_executed',
          pb3['task_workflow']['n_executed'] < wf['n_executed'],
          pb3['task_workflow']['n_executed'])
    r3 = load(b3, 'result.json')
    check('B3_status_failed', r3['status']['code'] == 'failed', r3['status'])
    check('B3_provenance_still_written', pb3 is not None)

    # B4 材料缺失 → inputs 如实记 exists=false
    b4 = os.path.join(tmp, 'B4')
    shutil.copytree(os.path.join(demo, 'cases', 'C01'), os.path.join(b4, 'case'))
    os.remove(os.path.join(b4, 'case', 'materials', 'evidence.md'))
    prepare(os.path.join(b4, 'case', 'case.json'), b4)
    verify(b4)
    pb4 = load(b4, 'provenance.json')
    check('B4_missing_recorded', pb4['reproduction']['inputs']['n_missing'] >= 1,
          pb4['reproduction']['inputs'])
    check('B4_not_all_hashed',
          not pb4['reproduction']['inputs']['all_inputs_hashed'])
    missing_rows = [r for r in pb4['reproduction']['inputs']['files']
                    if not r['exists']]
    check('B4_missing_sha_null',
          missing_rows and all(r['sha256'] is None for r in missing_rows))

    # ---------------- C 边界 ----------------
    print('\n--- C 边界：blocked 也落证据 ---')
    c1 = os.path.join(tmp, 'C1')
    os.makedirs(c1)
    pc = verify(c1)
    check('C_blocked_rc2', pc.returncode == 2, pc.returncode)
    check('C_blocked_provenance', os.path.isfile(os.path.join(c1, 'provenance.json')))
    pcc = load(c1, 'provenance.json')
    check('C_blocked_zero_executed', pcc['task_workflow']['n_executed'] == 0,
          pcc['task_workflow'])
    check('C_blocked_contract_intact',
          len(pcc['task_workflow']['contract_fields_present']) == 6)
    rc1 = load(c1, 'result.json')
    check('C_blocked_has_provenance_key', 'provenance' in rc1)

    # ---------------- D 跨种子 ----------------
    print('\n--- D 跨种子字节一致 ---')
    hashes = []
    for seed in ('1', '999', '12345'):
        d = os.path.join(tmp, 'D' + seed)
        prepare(case('C03'), d)
        shutil.copy(good('C03'), os.path.join(d, 'revision.txt'))
        verify(d, env={'PYTHONHASHSEED': seed})
        raw = open(os.path.join(d, 'provenance.json'), 'rb').read()
        # 路径含 seed 不同，只比结构与非路径字段
        obj = json.loads(raw)
        obj['reproduction']['inputs']['files'] = [
            {k: v for k, v in r.items() if k != 'path'}
            for r in obj['reproduction']['inputs']['files']]
        for s in obj['task_workflow']['steps']:
            s['outputs'] = [os.path.basename(x) for x in s['outputs']]
        obj['input_reuse']['case_path_from_input'] = None
        obj['input_reuse']['rerun_command'] = None
        hashes.append(hashlib.sha256(
            json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest())
    check('D_cross_seed_identical', len(set(hashes)) == 1, hashes)

    # ---------------- E 幂等 ----------------
    print('\n--- E 幂等（本次修复的缺陷）---')
    e1 = os.path.join(tmp, 'E')
    prepare(case('C02'), e1)
    shutil.copy(good('C02'), os.path.join(e1, 'revision.txt'))
    verify(e1)
    r1 = open(os.path.join(e1, 'result.json'), encoding='utf-8').read()
    verify(e1)
    r2 = open(os.path.join(e1, 'result.json'), encoding='utf-8').read()
    check('E_idempotent_with_provenance', r1 == r2)

    shutil.rmtree(tmp, ignore_errors=True)
    npass = sum(1 for _n, ok, _d in RESULTS if ok)
    print('\n==== %d/%d PASS ====' % (npass, len(RESULTS)))
    fails = [n for n, ok, _d in RESULTS if not ok]
    if fails:
        print('  FAIL: ' + ', '.join(fails))
    return 0 if npass == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())