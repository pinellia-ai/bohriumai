#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""apply_rewrites.py 专项实测：改写稿确定性写回。

为什么单独测这一步：它是 Agent 与核验器之间**唯一的写入通道**。
写错键名、覆盖整包、静默丢弃未知编号、拿原文冒充改写 ——
任何一种都会让下游核验器"核验了一份假东西"，比核验失败更危险。

期望值写死在表里，不采信脚本自报。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def _find(name):
    for c in (os.path.join(HERE, name),
              os.path.join(HERE, '..', 'scripts', name),
              os.path.join(HERE, '..', name)):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)


sys.path.insert(0, HERE)
from make_demo import PAIRS        # noqa: E402

EXTRACT = _find('extract_targets.py')
APPLY = _find('apply_rewrites.py')
VERIFY = _find('verify_rewrite.py')


def run(script, args, cwd):
    return subprocess.run([sys.executable, script] + args,
                          capture_output=True, text=True, cwd=cwd)


def good_map():
    """每个目标取它的 good 变体（无 good 则取第一个 True 变体）。"""
    m = {}
    for tid, _orig, variants in PAIRS:
        pick = None
        for name, text, expect in variants:
            if expect and (name.startswith('good')):
                pick = text
                break
        if pick is None:
            for name, text, expect in variants:
                if expect:
                    pick = text
                    break
        if pick:
            m[tid] = pick
    return m


def main():
    fails, n = [], 0

    def check(name, ok, extra=''):
        nonlocal n
        n += 1
        print('%-4s %-36s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append(name + ' ' + extra)

    work = tempfile.mkdtemp(prefix='b4_apply_')
    docx = os.path.join(HERE, 'manuscript.docx')
    if not os.path.isfile(docx):
        print('SKIP: 缺材料，请先跑 make_demo.py')
        return 0

    gm = good_map()
    ids = [t for t, _, _ in PAIRS]

    def fresh(tag):
        """每个场景一个干净输出目录 + 新编辑包（互不污染）。"""
        out = os.path.join(work, tag)
        os.makedirs(out, exist_ok=True)
        r = run(EXTRACT, ['--docx', docx, '--out', out], work)
        pkg = os.path.join(out, 'rewrite_package.json')
        if not os.path.isfile(pkg):
            raise SystemExit('extract 失败: %s' % r.stdout[-400:] + r.stderr[-400:])
        return out, pkg

    # ---------- A 三种输入形态都能写回 ----------
    forms = {
        'delimited': ('rewrites.txt',
                      '\n'.join('=== %s ===\n%s' % (k, gm[k]) for k in ids)),
        'hash_head': ('rewrites.txt',
                      '\n'.join('## %s\n%s' % (k, gm[k]) for k in ids)),
        'colon_head': ('rewrites.txt',
                       '\n'.join('%s: %s' % (k, gm[k]) for k in ids)),
        'map_json': ('rewrites.json', json.dumps(gm, ensure_ascii=False)),
        'list_json': ('rewrites.json', json.dumps(
            [{'target_id': k, 'rewrite': gm[k]} for k in ids],
            ensure_ascii=False)),
        'package_json': ('rewrites.json', json.dumps(
            {'targets': [{'target_id': k, 'rewrite': gm[k]} for k in ids]},
            ensure_ascii=False)),
    }
    for tag, (fn, content) in forms.items():
        out, pkg = fresh('A_' + tag)
        open(os.path.join(out, fn), 'w', encoding='utf-8').write(content)
        r = run(APPLY, ['--out', out], work)
        p = json.load(open(pkg, encoding='utf-8'))
        filled = [t['target_id'] for t in p['targets']
                  if t.get('rewrite') and str(t['rewrite']).strip()]
        check('A_form_' + tag, r.returncode == 0 and len(filled) == len(ids),
              'rc=%d filled=%d/%d' % (r.returncode, len(filled), len(ids)))

    # ---------- B 只动 rewrite / rewrite_status，别的字段一个不动 ----------
    out, pkg = fresh('B_immutable')
    before = json.load(open(pkg, encoding='utf-8'))
    open(os.path.join(out, 'rewrites.txt'), 'w', encoding='utf-8').write(
        '\n'.join('=== %s ===\n%s' % (k, gm[k]) for k in ids))
    run(APPLY, ['--out', out], work)
    after = json.load(open(pkg, encoding='utf-8'))
    drift = []
    for tb, ta in zip(before['targets'], after['targets']):
        for k in tb:
            if k in ('rewrite', 'rewrite_status'):
                continue
            if json.dumps(tb[k], ensure_ascii=False, sort_keys=True) != \
               json.dumps(ta.get(k), ensure_ascii=False, sort_keys=True):
                drift.append('%s.%s' % (tb['target_id'], k))
    top_drift = [k for k in before
                 if k not in ('targets', 'apply')
                 and json.dumps(before[k], ensure_ascii=False, sort_keys=True)
                 != json.dumps(after.get(k), ensure_ascii=False, sort_keys=True)]
    check('B_only_rewrite_keys_touched', not drift and not top_drift,
          'drift=%s top=%s' % (drift[:4], top_drift[:4]))
    # 范围外段落必须原样
    check('B_out_of_scope_intact',
          before['out_of_scope_paras'] == after['out_of_scope_paras'],
          '%d paras' % len(after['out_of_scope_paras']))
    check('B_backup_created',
          os.path.isfile(os.path.join(out, 'rewrite_package.orig.json')))

    # ---------- C 未知编号必须显式拒绝，不静默丢弃也不新建目标 ----------
    out, pkg = fresh('C_unknown')
    bad = dict(gm)
    bad['E99'] = 'E99 这是一段不该存在的改写。'
    open(os.path.join(out, 'rewrites.json'), 'w', encoding='utf-8').write(
        json.dumps(bad, ensure_ascii=False))
    r = run(APPLY, ['--out', out], work)
    p = json.load(open(pkg, encoding='utf-8'))
    rep = json.load(open(os.path.join(out, 'apply_report.json'), encoding='utf-8'))
    has_code = any(i['code'] == 'unknown_target_id' for i in rep['issues'])
    check('C_unknown_id_rejected',
          r.returncode == 1 and has_code and
          'E99' not in [t['target_id'] for t in p['targets']],
          'rc=%d unknown=%s' % (r.returncode, rep['unknown_rejected']))
    # 已知编号仍须写回（不因一个坏编号丢掉全部）
    nfilled = len([t for t in p['targets'] if t.get('rewrite')])
    check('C_known_still_filled', nfilled == len(ids),
          'filled=%d/%d' % (nfilled, len(ids)))

    # ---------- D 缺改写如实登记，绝不拿原文冒充 ----------
    out, pkg = fresh('D_missing')
    partial = {k: gm[k] for k in ids[:5]}
    open(os.path.join(out, 'rewrites.json'), 'w', encoding='utf-8').write(
        json.dumps(partial, ensure_ascii=False))
    r = run(APPLY, ['--out', out], work)
    p = json.load(open(pkg, encoding='utf-8'))
    rep = json.load(open(os.path.join(out, 'apply_report.json'), encoding='utf-8'))
    miss = [t['target_id'] for t in p['targets'] if not t.get('rewrite')]
    check('D_missing_reported',
          r.returncode == 1 and len(miss) == len(ids) - 5 and
          sorted(rep['missing']) == sorted(miss),
          'rc=%d missing=%s' % (r.returncode, miss))
    # **不能拿原文冒充改写** —— 但 E01 是题面明文的保留例外
    # （「已清楚时可原样保留并说明理由」），它的 good_keep 本就等于原文。
    # 早先把 E01 一起断言，于是合法保留被误判成造假（测试构造错误，非代码缺陷）。
    impersonated = [t['target_id'] for t in p['targets']
                    if t.get('rewrite') and t['target_id'] != 'E01'
                    and str(t['rewrite']).strip() == t['original_text'].strip()]
    check('D_no_original_as_rewrite', not impersonated,
          '冒充=%s（E01 保留例外不计）' % (impersonated or 'none'))

    # ---------- E 空正文不算已提供 ----------
    out, pkg = fresh('E_blank')
    blank = dict(gm)
    blank[ids[0]] = '   \n\t  '
    open(os.path.join(out, 'rewrites.json'), 'w', encoding='utf-8').write(
        json.dumps(blank, ensure_ascii=False))
    r = run(APPLY, ['--out', out], work)
    p = json.load(open(pkg, encoding='utf-8'))
    t0 = [t for t in p['targets'] if t['target_id'] == ids[0]][0]
    check('E_blank_not_accepted', r.returncode == 1 and not t0.get('rewrite'),
          'rc=%d' % r.returncode)

    # ---------- F 完全没有输入 → 显式 issue，不是静默 success ----------
    out, pkg = fresh('F_none')
    r = run(APPLY, ['--out', out], work)
    rep = json.load(open(os.path.join(out, 'apply_report.json'), encoding='utf-8'))
    check('F_no_input_flagged',
          r.returncode == 1 and
          any(i['code'] == 'no_rewrites_input' for i in rep['issues']),
          'rc=%d' % r.returncode)

    # ---------- G 无编辑包 → blocked rc=2，且落报告 ----------
    empty = os.path.join(work, 'G_nopkg')
    os.makedirs(empty, exist_ok=True)
    r = run(APPLY, ['--out', empty], work)
    check('G_no_package_blocked',
          r.returncode == 2 and
          os.path.isfile(os.path.join(empty, 'apply_report.json')),
          'rc=%d' % r.returncode)

    # ---------- H 坏 JSON 不静默当成空 ----------
    out, pkg = fresh('H_badjson')
    open(os.path.join(out, 'rewrites.json'), 'w', encoding='utf-8').write(
        '{"E01": "断了的 json",')
    r = run(APPLY, ['--out', out], work)
    rep = json.load(open(os.path.join(out, 'apply_report.json'), encoding='utf-8'))
    check('H_bad_input_flagged',
          r.returncode == 1 and any(i['code'] in ('rewrites_unparsable',
                                                 'no_rewrites_input',
                                                 'rewrite_missing')
                                    for i in rep['issues']),
          'rc=%d' % r.returncode)

    # ---------- I 幂等：第二次 apply 不重复备份、内容不变 ----------
    out, pkg = fresh('I_idempotent')
    open(os.path.join(out, 'rewrites.txt'), 'w', encoding='utf-8').write(
        '\n'.join('=== %s ===\n%s' % (k, gm[k]) for k in ids))
    run(APPLY, ['--out', out], work)
    b1 = open(os.path.join(out, 'rewrite_package.orig.json'),
              encoding='utf-8').read()
    p1 = open(pkg, encoding='utf-8').read()
    r = run(APPLY, ['--out', out], work)
    b2 = open(os.path.join(out, 'rewrite_package.orig.json'),
              encoding='utf-8').read()
    p2 = open(pkg, encoding='utf-8').read()
    check('I_idempotent', r.returncode == 0 and b1 == b2 and p1 == p2,
          'backup_stable=%s pkg_stable=%s' % (b1 == b2, p1 == p2))

    # ---------- J 端到端：extract → apply → verify 三命令跑通 ----------
    out, pkg = fresh('J_e2e')
    open(os.path.join(out, 'rewrites.txt'), 'w', encoding='utf-8').write(
        '\n'.join('=== %s ===\n%s' % (k, gm[k]) for k in ids))
    ra = run(APPLY, ['--out', out], work)
    rv = run(VERIFY, ['--out', out], work)
    res = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
    ok_fields = all(k in res for k in
                    ('case_id', 'result', 'evidence', 'status', 'uncertainties'))
    rr = res['result'] or {}
    check('J_e2e_all_good_zero_false_alarm',
          ra.returncode == 0 and rv.returncode == 0 and
          res['status'] == 'success' and not rr.get('major_error_targets'),
          'apply=%d verify=%d status=%s' % (ra.returncode, rv.returncode,
                                           res['status']))
    check('J_e2e_contract_fields', ok_fields)
    check('J_e2e_replacements_and_checklist',
          len(rr.get('replacements') or []) == len(ids) and
          len(rr.get('fidelity_checklist') or []) == len(ids),
          'rep=%d chk=%d' % (len(rr.get('replacements') or []),
                             len(rr.get('fidelity_checklist') or [])))
    for fn in ('replacements.md', 'fidelity_checklist.md', 'verify_report.json'):
        check('J_artifact_' + fn,
              os.path.isfile(os.path.join(out, fn)), fn)

    # ---------- K 端到端坏例：写回坏改写必须被 verify 抓到 ----------
    out, pkg = fresh('K_e2e_bad')
    badmap = dict(gm)
    for tid, _o, variants in PAIRS:
        for name, text, expect in variants:
            if not expect:
                badmap[tid] = text
                break
    open(os.path.join(out, 'rewrites.json'), 'w', encoding='utf-8').write(
        json.dumps(badmap, ensure_ascii=False))
    run(APPLY, ['--out', out], work)
    rv = run(VERIFY, ['--out', out], work)
    res = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
    rr = res['result'] or {}
    check('K_e2e_bad_detected',
          rv.returncode == 1 and bool(rr.get('major_error_targets')),
          'rc=%d majors=%s' % (rv.returncode, rr.get('major_error_targets')))

    # ---------- L 跨种子字节一致 ----------
    # **两次必须写同一个输出目录**：包里含 source_docx / apply.source 等
    # 绝对路径，用两个不同临时目录比哈希必然不等（那是路径差异不是随机性）。
    # 早先各建一个目录，测的是路径而非确定性（测试构造错误）。
    # 做法：同一目录跑两次，中间把包恢复到 apply 前的状态。
    import hashlib
    out, pkg = fresh('L_seed')
    open(os.path.join(out, 'rewrites.txt'), 'w', encoding='utf-8').write(
        '\n'.join('=== %s ===\n%s' % (k, gm[k]) for k in ids))
    pristine = open(pkg, encoding='utf-8').read()
    hashes = []
    for seed in ('1', '999'):
        open(pkg, 'w', encoding='utf-8').write(pristine)
        env = dict(os.environ, PYTHONHASHSEED=seed)
        subprocess.run([sys.executable, APPLY, '--out', out],
                       capture_output=True, text=True, cwd=work, env=env)
        hashes.append(hashlib.sha256(
            open(pkg, 'rb').read()).hexdigest())
    check('L_cross_seed_identical', hashes[0] == hashes[1], hashes[0][:16])

    # ---------- M 三脚本 --out / --out-dir / 位置参数接口一致 ----------
    # 接口不一致会让链在评测机上静默断掉（extract 曾只认位置参数）。
    for flag in ('--out', '--out-dir', 'POS'):
        d = os.path.join(work, 'M_' + flag.strip('-'))
        os.makedirs(d, exist_ok=True)
        args = ([d] if flag == 'POS' else [flag, d])
        r = run(EXTRACT, ['--docx', docx] + args, work)
        ok = os.path.isfile(os.path.join(d, 'rewrite_package.json'))
        check('M_extract_iface_' + flag.strip('-'), ok, 'rc=%d' % r.returncode)
        if ok:
            open(os.path.join(d, 'rewrites.txt'), 'w', encoding='utf-8').write(
                '\n'.join('=== %s ===\n%s' % (k, gm[k]) for k in ids))
            va = ([d] if flag == 'POS' else [flag, d])
            run(APPLY, va, work)
            # verify 位置参数形式是 [package, out]
            vv = ([os.path.join(d, 'rewrite_package.json'), d]
                  if flag == 'POS' else [flag, d])
            run(VERIFY, vv, work)
            check('M_chain_iface_' + flag.strip('-'),
                  os.path.isfile(os.path.join(d, 'result.json')), flag)

    print('\n%d/%d PASS' % (n - len(fails), n))
    print('工作区：%s' % work)
    if fails:
        print('APPLY TEST FAIL:')
        for f in fails:
            print('  ' + f)
        return 1
    print('APPLY TEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())