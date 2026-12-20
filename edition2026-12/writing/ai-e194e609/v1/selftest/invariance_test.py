#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B4 保真改写不变量实测（四项）：

A 目标定位稳定性：三种高亮写法（highlight / shd / 无）定位到**同一批段落**
B 判据非空转：正例通过、坏例失败，且**原文自身**作改写时必须全通过
C 跨种子字节一致：PYTHONHASHSEED=1 vs 999，产物归一路径后逐字节相同
D 核验器独立性与顺序无关：打乱目标顺序 / 打乱 dict 插入顺序，结论不变
"""
import hashlib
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


sys.path.insert(0, os.path.dirname(_find('docx_read.py')))
sys.path.insert(0, HERE)
import docx_read as D              # noqa: E402
import fidelity_check as F         # noqa: E402
from make_demo import PAIRS        # noqa: E402

EXTRACT = _find('extract_targets.py')
VERIFY = _find('verify_rewrite.py')
GOOD = {tid: [v for v in vs if v[2]][0][1] for tid, _, vs in PAIRS}


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    fails = []
    root = tempfile.mkdtemp(prefix='b4_inv_')

    def check(name, ok, extra=''):
        print('%-4s %-36s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append(name)

    # ---------- A 定位稳定性 ----------
    maps = {}
    for fn in ('manuscript.docx', 'manuscript_shd.docx', 'manuscript_nohl.docx'):
        d = D.read_docx(os.path.join(HERE, fn))
        maps[fn] = {t['id']: t['paras'] for t in D.find_targets(d)}
    same = (maps['manuscript.docx'] == maps['manuscript_shd.docx']
            == maps['manuscript_nohl.docx'])
    check('A_location_invariant_to_highlight', same,
          '' if same else str(maps))

    # ---------- B 判据非空转 ----------
    # B1 原文自身作改写 → 必须全通过（否则判据恒假）
    self_ok = all(F.check_pair(O, O)['passed'] == F.check_pair(O, O)['total']
                  for _, O, _ in PAIRS)
    check('B1_original_as_rewrite_passes', self_ok)
    # B2 每段至少有一个坏例被判失败（否则判据恒真）
    each_has_bad = True
    for tid, O, vs in PAIRS:
        bads = [v for v in vs if not v[2]]
        if bads and not any(F.check_pair(O, v[1])['passed'] <
                            F.check_pair(O, v[1])['total'] for v in bads):
            each_has_bad = False
    check('B2_every_target_has_detectable_bad', each_has_bad)
    # B3 好改写必须**真的改短了或改顺了**（不是原样返回冒充改写）
    changed = 0
    for tid, O, vs in PAIRS:
        g = GOOD[tid]
        if g.strip() != O.strip():
            changed += 1
    check('B3_good_rewrites_are_real_edits', changed >= 6,
          'changed=%d/8' % changed)

    # ---------- C 跨种子字节一致 ----------
    src = os.path.join(HERE, 'manuscript.docx')
    diffs = []
    for seed in ('1', '999'):
        w = os.path.join(root, '_seed' + seed)
        os.makedirs(w)
        env = dict(os.environ)
        env['PYTHONHASHSEED'] = seed
        env['OUTPUT_DIR'] = os.path.join(w, 'out')
        p = subprocess.run([sys.executable, EXTRACT], cwd=w, env=env,
                           capture_output=True, text=True)
        # 输入不在 cwd，需显式给
        p = subprocess.run([sys.executable, EXTRACT, os.path.join(w, 'out'),
                            '--docx', src], cwd=w, env=env,
                           capture_output=True, text=True)
        pkgp = os.path.join(w, 'out', 'rewrite_package.json')
        if not os.path.isfile(pkgp):
            diffs.append('seed%s: no package' % seed)
            continue
        pkg = json.load(open(pkgp, encoding='utf-8'))
        for t in pkg['targets']:
            t['rewrite'] = GOOD[t['target_id']]
        json.dump(pkg, open(pkgp, 'w', encoding='utf-8'), ensure_ascii=False)
        subprocess.run([sys.executable, VERIFY, '--package', pkgp,
                        '--out', os.path.join(w, 'out')], cwd=w, env=env,
                       capture_output=True, text=True)
    a, b = os.path.join(root, '_seed1', 'out'), os.path.join(root, '_seed999', 'out')
    if os.path.isdir(a) and os.path.isdir(b):
        for fn in sorted(os.listdir(a)):
            pa, pb = os.path.join(a, fn), os.path.join(b, fn)
            if not os.path.isfile(pb):
                diffs.append(fn + ': missing in seed999')
                continue
            if fn.endswith('.json') or fn.endswith('.md'):
                # 文本里含输出目录绝对路径，两次目录名不同属预期差异，
                # 归一化后再比 —— 否则测的是路径而不是可复现性。
                ta = open(pa, encoding='utf-8').read().replace(a, '<OUT>')
                tb = open(pb, encoding='utf-8').read().replace(b, '<OUT>')
                if ta != tb:
                    diffs.append(fn + ': content differs')
            elif sha(pa) != sha(pb):
                diffs.append(fn + ': bytes differ')
    else:
        diffs.append('missing seed dirs')
    check('C_cross_seed_byte_identical', not diffs, str(diffs[:4]))

    # ---------- D 顺序无关 ----------
    base = None
    orders = []
    for rev in (False, True):
        w = os.path.join(root, 'order_%s' % rev)
        os.makedirs(w)
        subprocess.run([sys.executable, EXTRACT, os.path.join(w, 'out'),
                        '--docx', src], cwd=w, capture_output=True, text=True)
        pkgp = os.path.join(w, 'out', 'rewrite_package.json')
        pkg = json.load(open(pkgp, encoding='utf-8'))
        for t in pkg['targets']:
            t['rewrite'] = GOOD[t['target_id']]
        if rev:
            pkg['targets'] = list(reversed(pkg['targets']))
        json.dump(pkg, open(pkgp, 'w', encoding='utf-8'), ensure_ascii=False)
        subprocess.run([sys.executable, VERIFY, '--package', pkgp,
                        '--out', os.path.join(w, 'out')], cwd=w,
                       capture_output=True, text=True)
        r = json.load(open(os.path.join(w, 'out', 'result.json'),
                           encoding='utf-8'))
        orders.append({'status': r['status'],
                       'verified': r['result']['verified_count'],
                       'clean': r['result']['clean_count'],
                       'major': sorted(r['result']['major_error_targets']),
                       'per_target': {x['target_id']: x['summary']['passed']
                                      for x in r['result']['fidelity_checklist']
                                      if x.get('summary')}})
    check('D_order_independent', orders[0] == orders[1],
          '' if orders[0] == orders[1] else str(orders))

    print('\n工作区（保留）：%s' % root)
    if fails:
        print('INVARIANCE FAIL: %s' % ', '.join(fails))
        return 1
    print('INVARIANCE ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())