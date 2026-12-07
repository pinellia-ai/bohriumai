#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G01 一体化自测编排器（**自包含**：自己造材料，不依赖包外目录）。

六步：
  1 make_demo        造真实风格系列 SVG + 素材 + 映射 + 14 个场景
  2 regression_test  正例零误报 / 坏例全检出 / 退出码分层
  3 invariance_test  科学内容保留 / 统一性探针 / 跨种子一致 / 素材真实性 / 复用幂等
  4 audit_test       审计器正例零误报 + 23 项篡改检出 + 边界退出码
  5 autodiscover_test 零参数自动发现（含无 case.json）
  6 manifest_test    官方 input_manifest 四案 + 文件对账 + 保留例外优先（53 项）

用法：python3 selftest/run_all.py [--workdir DIR]
默认在系统临时目录建工作区，跑完保留产物路径供查看（不删）。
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
    work = a.workdir or tempfile.mkdtemp(prefix='g01_selftest_')
    os.makedirs(work, exist_ok=True)

    # 把造材料与测试脚本复制到工作区，使它们的 ROOT 指向工作区
    for fn in ('make_demo.py', 'regression_test.py', 'invariance_test.py',
               'audit_test.py'):
        src = os.path.join(HERE, fn)
        if os.path.isfile(src):
            shutil.copy(src, os.path.join(work, fn))
    # 被测脚本也放工作区，测试脚本的 _find 同目录优先命中
    for fn in ('unify_series.py', 'audit_series.py'):
        shutil.copy(find_script(fn), os.path.join(work, fn))

    steps = [('1 造材料', 'make_demo.py'),
             ('2 全场景回归', 'regression_test.py'),
             ('3 不变量', 'invariance_test.py'),
             ('4 审计器实测', 'audit_test.py')]
    bad = []
    for (label, fn) in steps:
        p = os.path.join(work, fn)
        if not os.path.isfile(p):
            print('SKIP %s（缺 %s）' % (label, fn))
            continue
        print('\n===== %s =====' % label, flush=True)
        r = subprocess.run([sys.executable, p], cwd=work)
        if r.returncode != 0:
            bad.append(label)
            print('%s FAILED rc=%d' % (label, r.returncode))

    print('\n===== 5 零参数自动发现 =====', flush=True)
    ad = os.path.join(HERE, 'autodiscover_test.py')
    if os.path.isfile(ad):
        # 让它优先用工作区里的被测脚本
        shutil.copy(ad, os.path.join(work, 'autodiscover_test.py'))
        r = subprocess.run([sys.executable, os.path.join(work, 'autodiscover_test.py')],
                           cwd=work)
        if r.returncode != 0:
            bad.append('5 自动发现')
    else:
        print('SKIP 缺 autodiscover_test.py')

    # 6 官方 input_manifest 层（按真实公开集形态造材料：四案 + exception 保留例外）
    #    这一套自包含、自己找包根，不复制到工作区（避免 PKG 路径失效）。
    print('\n===== 6 官方 input_manifest 层 =====', flush=True)
    mt = os.path.join(HERE, 'manifest_test.py')
    if os.path.isfile(mt):
        r = subprocess.run([sys.executable, mt], cwd=HERE)
        if r.returncode != 0:
            bad.append('6 manifest 层')
    else:
        print('SKIP 缺 manifest_test.py')

    print('\n工作区（产物保留）：%s' % work)
    if bad:
        print('SELFTEST FAIL: %s' % ', '.join(bad))
        return 1
    print('SELFTEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())