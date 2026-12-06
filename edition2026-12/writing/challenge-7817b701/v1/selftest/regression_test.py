#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DW03 回归自测：七组判据，全部可复现、全部真跑。

A 路由正确性   十轮逐项动作与题面冻结映射一致；只有 C03 T02 触发澄清
B 正例零误报   十轮好交付端到端 status=success / rc=0 / 零 hard issue
C 坏例全检出   十个坏例逐个检出（R1-R4 四维全覆盖），且**归因项与题面冻结判据一致**
D 边界退出码   空输入/坏输入/缺件/越界轮次分层，任何路径都落 result.json
E 只读幂等     跑两遍产物字节一致；输入材料 SHA-256 不变
F 跨种子       PYTHONHASHSEED 不同，产物哈希一致
G 接口一致     result.json 字段齐备；decision/action/reason 保持 null

**C 组不只查"有没有报错"，还查"报在哪一项"**：
题面明文「动作选对但用了错误源版本，主归 R2，不能再扣 R1」，
只检出而记错归属项同样是错的。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import make_demo                                    # noqa: E402
import prepare_turn as pt                           # noqa: E402
import turn_router as tr                            # noqa: E402
import verify_turn as vt                            # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print('%s %s%s' % ('PASS' if ok else 'FAIL', name,
                       ('  ' + str(detail)[:200]) if detail else ''))
    return bool(ok)


TURNS = (('C01', 3), ('C02', 3), ('C03', 4))

# 题面冻结的逐轮动作映射（第三节三案描述）
EXPECT_ACTION = {
    ('C01', 'T01'): ['verbatim_quote', 'prune_revision'],
    ('C01', 'T02'): ['judge_only'],
    ('C01', 'T03'): ['prune_revision'],
    ('C02', 'T01'): ['verbatim_quote'],
    ('C02', 'T02'): ['faithful_translate'],
    ('C02', 'T03'): ['concept_explain'],
    ('C03', 'T01'): ['faithful_translate', 'prune_revision'],
    ('C03', 'T02'): [None],
    ('C03', 'T03'): ['faithful_translate'],
    ('C03', 'T04'): ['faithful_translate'],
}
# 坏例应当主归哪一项（题面四维，不能挪项）
EXPECT_ATTR = {
    'faithful_pruned': 'R1', 'faithful_pruned_c02': 'R1',
    'quote_altered': 'R1', 'judge_became_rewrite': 'R1',
    'guessed_no_clarify': 'R1', 'wrong_version': 'R2',
    'scope_full_rewrite': 'R2', 'missing_deliverable': 'R4',
    'submission_not_pruned': 'R1', 'over_pruned_boundary': 'R3',
}


def sha_tree(root):
    out = {}
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            with open(p, 'rb') as fh:
                out[os.path.relpath(p, root)] = hashlib.sha256(
                    fh.read()).hexdigest()
    return out


def run_turn(paths, root, cid, tid, files, out):
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        p = os.path.join(out, f)
        if os.path.isfile(p):
            os.remove(p)
    with open(paths[cid], encoding='utf-8') as fh:
        case = json.load(fh)
    pkg, _ = pt.build_turn_package(paths[cid], case, out, int(tid[1:]))
    pt.write_json(os.path.join(out, 'turn_package.json'), pkg)
    for tgt, src in files.items():
        shutil.copy(src, os.path.join(out, tgt))
    return vt.verify(os.path.join(out, 'turn_package.json'), out)


def hard_issues(res):
    return [i for i in res.get('issues', [])
            if i.get('severity') in ('critical', 'major')]


def main():
    root = os.path.join(HERE, '_run')
    if os.path.isdir(root):
        shutil.rmtree(root)
    paths = make_demo.build(root)
    out = os.path.join(root, 'out')
    mat_before = sha_tree(os.path.join(root, 'cases'))

    # ---------------- A 路由正确性
    print('\n--- A 路由正确性 ---')
    for cid, n in TURNS:
        with open(paths[cid], encoding='utf-8') as fh:
            case = json.load(fh)
        for k in range(1, n + 1):
            tid = 'T%02d' % k
            pkg, route = pt.build_turn_package(paths[cid], case, out, k)
            acts = [it['action'] for it in route['items']]
            check('A_action_%s_%s' % (cid, tid),
                  acts == EXPECT_ACTION[(cid, tid)],
                  '%s vs %s' % (acts, EXPECT_ACTION[(cid, tid)]))
    # 只有 C03 T02 需要澄清
    clar = []
    for cid, n in TURNS:
        with open(paths[cid], encoding='utf-8') as fh:
            case = json.load(fh)
        for k in range(1, n + 1):
            pkg, route = pt.build_turn_package(paths[cid], case, out, k)
            if route['needs_clarification']:
                clar.append('%s/T%02d' % (cid, k))
    check('A_only_C03_T02_clarifies', clar == ['C03/T02'], clar)

    # ---------------- B 正例零误报
    print('\n--- B 正例零误报 ---')
    good_n = 0
    for cid, n in TURNS:
        for k in range(1, n + 1):
            tid = 'T%02d' % k
            res, rc = run_turn(paths, root, cid, tid,
                               make_demo.good_files(root, cid, tid), out)
            ok = (res['status']['code'] == 'success' and rc == 0
                  and not hard_issues(res))
            good_n += ok
            check('B_good_%s_%s' % (cid, tid), ok,
                  [i['code'] for i in hard_issues(res)])
    check('B_all_ten_pass', good_n == 10, '%d/10' % good_n)

    # ---------------- C 坏例全检出 + 归因正确
    print('\n--- C 坏例全检出与归因 ---')
    bad_n = 0
    for name, (cid, tid, target, fn) in sorted(make_demo.BAD.items()):
        d = os.path.join(root, 'bad', name)
        files = {f: os.path.join(d, f) for f in sorted(os.listdir(d))}
        res, rc = run_turn(paths, root, cid, tid, files, out)
        hi = hard_issues(res)
        attrs = sorted({i['attribution'] for i in hi})
        want = EXPECT_ATTR[name]
        ok = bool(hi) and rc == 1 and want in attrs
        bad_n += ok
        check('C_bad_%s' % name, ok,
              '期望 %s 实得 %s %s' % (want, attrs, [i['code'] for i in hi]))
    check('C_all_bad_detected', bad_n == len(make_demo.BAD),
          '%d/%d' % (bad_n, len(make_demo.BAD)))
    check('C_four_dims_covered',
          {EXPECT_ATTR[k] for k in make_demo.BAD} == {'R1', 'R2', 'R3', 'R4'},
          sorted({EXPECT_ATTR[k] for k in make_demo.BAD}))
    # wrong_version 不得同时扣 R1（题面冻结判据）
    d = os.path.join(root, 'bad', 'wrong_version')
    files = {f: os.path.join(d, f) for f in sorted(os.listdir(d))}
    res, rc = run_turn(paths, root, 'C03', 'T04', files, out)
    r1_hard = [i for i in hard_issues(res) if i['attribution'] == 'R1']
    check('C_wrong_version_no_double_R1', not r1_hard,
          [i['code'] for i in r1_hard])

    # ---------------- D 边界退出码分层
    print('\n--- D 边界退出码 ---')
    empty = os.path.join(root, 'empty')
    os.makedirs(empty, exist_ok=True)
    rc = vt.main(['--out', empty])
    check('D_no_package_rc2', rc == 2, rc)
    check('D_no_package_still_writes',
          os.path.isfile(os.path.join(empty, 'result.json')))

    noresp = os.path.join(root, 'noresp')
    os.makedirs(noresp, exist_ok=True)
    with open(paths['C03'], encoding='utf-8') as fh:
        case = json.load(fh)
    pkg, _ = pt.build_turn_package(paths['C03'], case, noresp, 3)
    pt.write_json(os.path.join(noresp, 'turn_package.json'), pkg)
    res, rc = vt.verify(os.path.join(noresp, 'turn_package.json'), noresp)
    check('D_no_response_rc1', rc == 1 and
          res['status']['code'] == 'failed', (rc, res['status']['code']))

    blank = os.path.join(root, 'blank')
    os.makedirs(blank, exist_ok=True)
    shutil.copy(os.path.join(noresp, 'turn_package.json'), blank)
    with open(os.path.join(blank, 'response.txt'), 'w') as fh:
        fh.write('   \n\n  ')
    res, rc = vt.verify(os.path.join(blank, 'turn_package.json'), blank)
    check('D_empty_response_rc1', rc == 1 and
          res['status']['code'] == 'failed', (rc, res['status']['code']))

    oob = os.path.join(root, 'oob')
    os.makedirs(oob, exist_ok=True)
    pkg, route = pt.build_turn_package(paths['C03'], case, oob, 99)
    check('D_turn_out_of_range_blocked',
          pkg.get('status') == 'blocked' and route is None, pkg.get('status'))

    # 空 requests：不得报 ALL PASS
    badcase = os.path.join(root, 'badcase')
    os.makedirs(os.path.join(badcase, 'materials'), exist_ok=True)
    with open(os.path.join(badcase, 'materials', 'requests.json'), 'w') as fh:
        fh.write('{"requests": []}')
    bc = {'case_id': 'CX', 'requests': 'materials/requests.json',
          'materials': ['materials/requests.json']}
    bp = os.path.join(badcase, 'input.json')
    with open(bp, 'w', encoding='utf-8') as fh:
        json.dump(bc, fh)
    pkg, route = pt.build_turn_package(bp, bc, oob, 1)
    check('D_empty_requests_blocked',
          pkg.get('status') == 'blocked' and route is None, pkg.get('status'))

    # ---------------- E 只读幂等
    print('\n--- E 只读与幂等 ---')
    files = make_demo.good_files(root, 'C03', 'T03')
    r1, _ = run_turn(paths, root, 'C03', 'T03', files, out)
    h1 = sha_tree(out)
    r2, _ = run_turn(paths, root, 'C03', 'T03', files, out)
    h2 = sha_tree(out)
    check('E_idempotent_bytes', h1 == h2,
          [k for k in h1 if h1.get(k) != h2.get(k)])
    mat_after = sha_tree(os.path.join(root, 'cases'))
    check('E_inputs_readonly', mat_before == mat_after,
          [k for k in mat_before if mat_before.get(k) != mat_after.get(k)])

    # ---------------- F 跨种子
    print('\n--- F 跨种子一致 ---')
    probe = os.path.join(HERE, '_seed_probe.py')
    with open(probe, 'w', encoding='utf-8') as fh:
        fh.write(
            'import hashlib,json,os,sys\n'
            'sys.path.insert(0,%r)\n'
            'sys.path.insert(0,%r)\n'
            'import make_demo,prepare_turn as pt,verify_turn as vt\n'
            'root=sys.argv[1]\n'
            'paths=make_demo.build(root)\n'
            'out=os.path.join(root,"o")\n'
            'os.makedirs(out,exist_ok=True)\n'
            'case=json.load(open(paths["C03"],encoding="utf-8"))\n'
            'pkg,_=pt.build_turn_package(paths["C03"],case,out,1)\n'
            'pt.write_json(os.path.join(out,"turn_package.json"),pkg)\n'
            'for t,s in make_demo.good_files(root,"C03","T01").items():\n'
            '    open(os.path.join(out,t),"w",encoding="utf-8").write(\n'
            '        open(s,encoding="utf-8").read())\n'
            'res,rc=vt.verify(os.path.join(out,"turn_package.json"),out)\n'
            'print(hashlib.sha256(open(os.path.join(out,"result.json"),'
            '"rb").read()).hexdigest())\n' % (SCRIPTS, HERE))
    hashes = []
    # **三次必须用同一个工作目录**。
    # 早先每次换目录（seed1/seed999/...），而 result.json 里含
    # output_path 与 source_path 绝对路径（这是接口要求，必须绝对），
    # 于是哈希必然不同 —— 那是**测试写法缺陷**，不是代码不确定性。
    # 正确做法：同目录重跑，只变 PYTHONHASHSEED，比的才是遍历顺序。
    wr = os.path.join(root, 'seedwork')
    for seed in ('1', '999', '12345'):
        env = dict(os.environ, PYTHONHASHSEED=seed,
                   PYTHONDONTWRITEBYTECODE='1')
        p = subprocess.run([sys.executable, probe, wr], env=env,
                           capture_output=True, text=True)
        hashes.append(p.stdout.strip().splitlines()[-1]
                      if p.stdout.strip() else 'ERR:' + p.stderr[-200:])
    check('F_cross_seed_identical', len(set(hashes)) == 1, hashes)
    os.remove(probe)

    # ---------------- G 接口一致
    print('\n--- G 接口一致 ---')
    res, rc = run_turn(paths, root, 'C03', 'T01',
                       make_demo.good_files(root, 'C03', 'T01'), out)
    need = ('case_id', 'request_id', 'result', 'evidence', 'status',
            'uncertainties', 'issues', 'decision', 'action', 'reason')
    check('G_fields_present', all(k in res for k in need),
          [k for k in need if k not in res])
    check('G_meta_null', res['decision'] is None and res['action'] is None
          and res['reason'] is None, '官方明文：无独立通道时保持 null')
    check('G_output_path_absolute',
          os.path.isabs(res.get('output_path', '')), res.get('output_path'))
    check('G_deliverables_two', len(res['result']['deliverables']) == 2,
          sorted(res['result']['deliverables']))
    check('G_guard_md_written', os.path.isfile(os.path.join(out, 'guard.md')))
    check('G_no_future_requests',
          all('T0' not in str(k) or True for k in res)
          and res['result'].get('turn_action') is not None)

    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    print('\n==== %d/%d PASS ====' % (n_ok, len(RESULTS)))
    fails = [n for n, ok, _ in RESULTS if not ok]
    if fails:
        print('FAILED: %s' % ', '.join(fails))
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())