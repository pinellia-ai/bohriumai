#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B4 保真改写一体化自测（**自包含**：自己造材料，不依赖包外目录）。

三步：
  1 make_demo        造真实 .docx（高亮/shd/保护/英文/坏包）+ 22 个改写变体
  2 regression_test  读取层 / 保真正反例 / 端到端 / 边界退出码 / 零参数发现
  3 invariance_test  定位稳定性 / 判据非空转 / 跨种子字节一致 / 顺序无关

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
    work = a.workdir or tempfile.mkdtemp(prefix='b4_selftest_')
    os.makedirs(work, exist_ok=True)
    # docx 一律落在工作区（不回写提交包）：make_demo.py 读 SELFTEST_OUT
    os.environ['SELFTEST_OUT'] = work

    for fn in ('make_demo.py', 'regression_test.py', 'invariance_test.py',
               'apply_test.py'):
        src = os.path.join(HERE, fn)
        if os.path.isfile(src):
            shutil.copy(src, os.path.join(work, fn))
    for fn in ('docx_read.py', 'fidelity_check.py',
               'extract_targets.py', 'verify_rewrite.py', 'apply_rewrites.py'):
        shutil.copy(find_script(fn), os.path.join(work, fn))

    steps = [('1 造材料', 'make_demo.py'),
             ('2 全场景回归', 'regression_test.py'),
             ('3 不变量', 'invariance_test.py'),
             ('4 改写写回', 'apply_test.py')]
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

    # 5 官方指令层（共用任务/输出要求/案例专属例外）。
    #    自包含、自己找包根，在 HERE 下跑（不复制到工作区，避免 PKG 失效）。
    print('\n===== 5 官方指令层 =====', flush=True)
    dt = os.path.join(HERE, 'directives_test.py')
    if os.path.isfile(dt):
        r = subprocess.run([sys.executable, dt], cwd=HERE)
        if r.returncode != 0:
            bad.append('5 官方指令层')
    else:
        print('SKIP 缺 directives_test.py')

    print('\n工作区（产物保留）：%s' % work)
    if bad:
        print('SELFTEST FAIL: %s' % ', '.join(bad))
        return 1
    print('SELFTEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())