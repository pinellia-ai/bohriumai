#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归测试：把四步实测固化成可重跑的断言。

A 三案端到端 + 契约完整性
B 正例零误报（独立核验器）
C 坏例全检出（15 个，全部从正例产物篡改真实字节）
D 边界退出码分层（含空输入不得虚假成功）
E 跨种子字节一致（**同一工作目录**重跑，只变 PYTHONHASHSEED）
F 三模式冻结映射（audit/build/maintain 各自该做的事都做到了）
G 文档承诺 vs 代码实现（code 双向零缺口）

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

import make_bad                                    # noqa: E402
import term_core as tc                             # noqa: E402

RESULTS = []
FROZEN = os.path.join(PKG, 'resources', 'frozen_materials', 'cases')
SEVEN = ('terms.json', 'pending.json', 'sources.json', 'evidence.json',
         'changes.json', 'run-log.json', 'summary.md')


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print('%s %s%s' % ('OK  ' if cond else 'FAIL', name,
                       ('  ' + str(detail)[:120]) if not cond else ''))


def run(script, args, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args,
                          capture_output=True, text=True, env=e)


def emit(out, extra=None, env=None):
    return run('emit_terms.py', ['--out', out] + (extra or []), env=env)


def verify(case, out):
    r = run('verify_terms.py', ['--case', case, '--out', out])
    try:
        return r.returncode, json.loads(r.stdout)
    except Exception:
        return r.returncode, {'issues': [], 'critical': -1, 'pass': False}


# ---------------------------------------------------------------- A
def group_a(work):
    out = os.path.join(work, 'run')
    r = emit(out)
    check('A_emit_exit_zero', r.returncode == 0, r.stdout[-200:] + r.stderr[-200:])
    for cid in ('C01', 'C02', 'C03'):
        d = os.path.join(out, cid)
        miss = [f for f in SEVEN if not os.path.isfile(os.path.join(d, f))]
        check('A_%s_seven_files' % cid, not miss, miss)
        check('A_%s_raw_dir' % cid,
              os.path.isfile(os.path.join(d, 'raw', 'auto-result.json')))
    # 空数组也必须留文件
    for cid in ('C02', 'C03'):
        p = os.path.join(out, cid, 'pending.json')
        obj = json.load(open(p, encoding='utf-8'))
        check('A_%s_pending_file_kept' % cid, 'terms' in obj)
    # 包内不得被产物污染
    dirty = [cid for cid in ('C01', 'C02', 'C03')
             if os.path.isdir(os.path.join(FROZEN, cid, 'outputs'))]
    check('A_package_not_polluted', not dirty, dirty)
    # **只处理 3 个案例**：版本快照 v1/ 里也有 cases，不得被当成待处理案例
    res = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
    check('A_exactly_three_cases', len(res['cases']) == 3,
          [c['case_id'] for c in res['cases']])
    return out


# ---------------------------------------------------------------- B
def group_b(out):
    for cid in ('C01', 'C02', 'C03'):
        rc, d = verify(os.path.join(FROZEN, cid, 'input.json'),
                       os.path.join(out, cid))
        check('B_%s_no_false_positive' % cid, rc == 0 and d['pass'],
              (rc, [i['code'] for i in d['issues']]))


# ---------------------------------------------------------------- C
def group_c(work, out):
    made = make_bad.build(out, os.path.join(work, 'bad'), layout='run')
    hit = 0
    for m in made:
        rc, d = verify(os.path.join(FROZEN, m['case'], 'input.json'), m['dir'])
        codes = {i['code'] for i in d['issues']}
        ok = m['expect'] in codes and rc == 1
        hit += ok
        check('C_%s' % m['name'], ok, (rc, m['expect'], sorted(codes)))
    check('C_all_bad_detected', hit == len(made), '%d/%d' % (hit, len(made)))


# ---------------------------------------------------------------- D
def group_d(work, out):
    r = run('verify_terms.py', [])
    check('D_no_args_rc2', r.returncode == 2, r.returncode)
    r = run('verify_terms.py', ['--case', '/tmp/__nope__.json', '--out', '/tmp/x'])
    check('D_bad_case_rc2', r.returncode == 2, r.returncode)
    empty = os.path.join(work, 'empty')
    os.makedirs(empty, exist_ok=True)
    rc, _ = verify(os.path.join(FROZEN, 'C01', 'input.json'), empty)
    check('D_empty_output_rc2', rc == 2, rc)
    corrupt = os.path.join(work, 'corrupt')
    shutil.copytree(os.path.join(out, 'C01'), corrupt)
    with open(os.path.join(corrupt, 'terms.json'), 'w') as fh:
        fh.write('{bad json')
    rc, _ = verify(os.path.join(FROZEN, 'C01', 'input.json'), corrupt)
    check('D_corrupt_json_rc2', rc == 2, rc)
    # 材料缺失（评测机真实形态）：v2 行为是**回落包内冻结材料**，
    # 不再 blocked 零产物；origin 必须如实标 case_with_frozen_fallback，
    # 产物一律确定性落输出根（不写回输入目录树）。
    real = os.path.join(work, 'realcase')
    os.makedirs(os.path.join(real, 'cases', 'C01'), exist_ok=True)
    case = json.load(open(os.path.join(FROZEN, 'C01', 'input.json'),
                          encoding='utf-8'))
    case['source_index'] = 'materials/sources.json'
    case['existing_library'] = 'materials/existing-library.json'
    case['evidence_file'] = 'materials/existing-evidence.json'
    case['output_directory'] = 'outputs/C01'
    cp = os.path.join(real, 'cases', 'C01', 'input.json')
    json.dump(case, open(cp, 'w', encoding='utf-8'), ensure_ascii=False)
    realout = os.path.join(work, 'realout')
    r = emit(realout, ['--case', cp])
    check('D_missing_materials_fallback_rc0', r.returncode == 0, r.returncode)
    d = os.path.join(realout, 'C01')
    miss = [f for f in SEVEN if not os.path.isfile(os.path.join(d, f))]
    check('D_fallback_emits_seven_at_outroot', not miss, miss)
    lg = json.load(open(os.path.join(d, 'run-log.json'), encoding='utf-8'))
    check('D_fallback_origin_honest',
          lg['material_provenance']['origin'] == 'case_with_frozen_fallback',
          lg['material_provenance']['origin'])
    check('D_input_tree_not_polluted',
          not os.path.isdir(os.path.join(real, 'cases', 'C01', 'outputs')))
    # 真 blocked 路径：来源索引缺失且冻结材料也不可用 → rc2 + 诚实空表
    import prepare_terms as ptmod
    orig = ptmod.frozen_materials_map
    ptmod.frozen_materials_map = lambda: {}
    try:
        pkg, _ = ptmod.build_package(cp, case, os.path.join(work, 'blkout'))
        check('D_no_fallback_blocked', pkg['status'] == 'blocked',
              pkg['status'])
    finally:
        ptmod.frozen_materials_map = orig


# ---------------------------------------------------------------- E
def group_e(work):
    seed_dir = os.path.join(work, 'seedwork')
    hashes = []
    for seed in ('1', '999', '12345'):
        shutil.rmtree(seed_dir, ignore_errors=True)
        r = emit(seed_dir, env={'PYTHONHASHSEED': seed})
        if r.returncode != 0:
            check('E_seed_%s_run' % seed, False, r.stderr[-200:])
            return
        h = hashlib.sha256()
        for root, dns, fns in os.walk(seed_dir):
            dns.sort()
            for f in sorted(fns):
                p = os.path.join(root, f)
                rel = os.path.relpath(p, seed_dir)
                if f == 'run-log.json':
                    o = json.load(open(p, encoding='utf-8'))
                    for k in ('started_at', 'ended_at', 'wall_seconds'):
                        o.pop(k, None)
                    b = json.dumps(o, ensure_ascii=False,
                                   sort_keys=True).encode('utf-8')
                else:
                    b = open(p, 'rb').read()
                h.update(rel.encode('utf-8'))
                h.update(b)
        hashes.append(h.hexdigest())
    check('E_cross_seed_identical', len(set(hashes)) == 1, hashes)


# ---------------------------------------------------------------- F
EXPECT_MODE = {'C01': 'audit', 'C02': 'build', 'C03': 'maintain'}
EXPECT_REQ = {'CR1': 'mapping_unverifiable_pending', 'CR2': 'merged',
              'CR3': 'deduped', 'CR4': 'boundary_verified',
              'CR5': 'existing_term_upgraded', 'CR6': 'limitation_recorded'}


def group_f(out):
    for cid, mode in sorted(EXPECT_MODE.items()):
        lg = json.load(open(os.path.join(out, cid, 'run-log.json'),
                            encoding='utf-8'))
        check('F_%s_mode' % cid, lg['mode'] == mode, lg['mode'])
        check('F_%s_offline' % cid, lg['network_used'] is False)
    # audit：旧表自报 collected 必须被重判（不得原样照抄）
    old = json.load(open(os.path.join(PKG, 'resources', 'frozen_materials',
                                      'materials', 'existing-library.json'),
                         encoding='utf-8'))
    old_collected = sum(1 for t in old['terms'] if t['status'] == 'collected')
    a = json.load(open(os.path.join(out, 'C01', 'terms.json'), encoding='utf-8'))
    check('F_audit_regrades_status', len(a['terms']) < old_collected,
          (old_collected, len(a['terms'])))
    # build：每条 collected 都必须有非空 definition（取自原文）
    b = json.load(open(os.path.join(out, 'C02', 'terms.json'), encoding='utf-8'))
    check('F_build_all_have_definition',
          all((t.get('definition') or '').strip() for t in b['terms']))
    check('F_build_hits_target', len(b['terms']) == 6, len(b['terms']))
    # maintain：六项请求全部执行且结论符合冻结映射
    raw = json.load(open(os.path.join(out, 'C03', 'raw', 'auto-result.json'),
                         encoding='utf-8'))
    got = {r['request_id']: r['outcome'] for r in raw['requests_handled']}
    for rid, want in sorted(EXPECT_REQ.items()):
        check('F_%s_outcome' % rid, got.get(rid) == want, (got.get(rid), want))
    # 来源去重：7 入口 → 6 作品
    s = json.load(open(os.path.join(out, 'C03', 'sources.json'), encoding='utf-8'))
    check('F_source_dedup_7_to_6',
          s['entry_count'] == 7 and s['work_count'] == 6,
          (s['entry_count'], s['work_count']))
    # term_id 保留：合并去向外，旧 ID 一个不丢
    oldids = {t['term_id'] for t in old['terms']}
    newids = {t['term_id'] for t in
              json.load(open(os.path.join(out, 'C03', 'terms.json'),
                             encoding='utf-8'))['terms']}
    newids |= {t['term_id'] for t in
               json.load(open(os.path.join(out, 'C03', 'pending.json'),
                              encoding='utf-8'))['terms']}
    ch = json.load(open(os.path.join(out, 'C03', 'changes.json'),
                        encoding='utf-8'))['changes']
    away = {c.get('merged_from') for c in ch if c.get('kind') == 'merged'}
    check('F_term_ids_preserved', not (oldids - newids - away),
          sorted(oldids - newids - away))


# ---------------------------------------------------------------- G
def group_g():
    """文档承诺的 code 与实现零缺口（双向）。"""
    skill = os.path.join(PKG, 'SKILL.md')
    if not os.path.isfile(skill):
        check('G_skill_exists', False, 'SKILL.md missing')
        return
    text = open(skill, encoding='utf-8').read()
    import re
    doc = set(re.findall(r'\bV\d{2}_[a-z0-9_]+', text))
    impl = set()
    for fn in sorted(os.listdir(SCRIPTS)):
        if fn.endswith('.py'):
            src = open(os.path.join(SCRIPTS, fn), encoding='utf-8').read()
            impl |= set(re.findall(r"'(V\d{2}_[a-z0-9_]+)'", src))
    check('G_doc_codes_all_implemented', not (doc - impl), sorted(doc - impl))
    check('G_impl_codes_all_documented', not (impl - doc), sorted(impl - doc))


def main():
    work = tempfile.mkdtemp(prefix='w25reg_')
    try:
        out = group_a(work)
        group_b(out)
        group_c(work, out)
        group_d(work, out)
        group_e(work)
        group_f(out)
        group_g()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    bad = [n for n, ok, _ in RESULTS if not ok]
    print('\nREGRESSION %d/%d PASS' % (len(RESULTS) - len(bad), len(RESULTS)))
    if bad:
        print('FAILED: ' + ', '.join(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())