#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语境判别一体化自测（**自包含**：自己造材料，不依赖包外目录）。

三步：
  1 make_demo        造真实 .docx（高亮/shd/保护/分组）+ input.json + 135 个判断变体
  2 regression_test  候选发现 / 分组语义 / 判别核验 / 端到端 / 边界 / 零参数
  3 invariance_test  定位稳定性 / 判据非空转 / 跨种子字节一致 / 顺序无关 /
                     分组成员数变化 / 写回只动一键且幂等

用法：python3 selftest/run_all.py [--workdir DIR]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def find_script(name):
    for c in (os.path.join(HERE, name),
              os.path.join(HERE, '..', 'scripts', name),
              os.path.join(HERE, '..', name)):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workdir')
    a = ap.parse_args()
    work = a.workdir or tempfile.mkdtemp(prefix='b4ctx_selftest_')
    os.makedirs(work, exist_ok=True)

    for fn in ('make_demo.py', 'regression_test.py', 'invariance_test.py'):
        src = os.path.join(HERE, fn)
        if os.path.isfile(src):
            shutil.copy(src, os.path.join(work, fn))
    for fn in ('docx_read.py', 'judgment_check.py', 'find_candidates.py',
               'apply_judgments.py', 'verify_judgments.py'):
        shutil.copy(find_script(fn), os.path.join(work, fn))

    steps = [('1 造材料', 'make_demo.py'),
             ('2 全场景回归', 'regression_test.py'),
             ('3 不变量', 'invariance_test.py')]
    bad = []
    for label, fn in steps:
        p = os.path.join(work, fn)
        if not os.path.isfile(p):
            print('SKIP %s（缺 %s）' % (label, fn))
            continue
        print('\n===== %s =====' % label, flush=True)
        r = subprocess.run([sys.executable, p], cwd=work)
        if r.returncode != 0:
            bad.append(label)
            print('%s FAILED rc=%d' % (label, r.returncode))

    print('\n工作区（产物保留）：%s' % work)
    if bad:
        print('SELFTEST FAIL: %s' % ', '.join(bad))
        return 1
    print('SELFTEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())