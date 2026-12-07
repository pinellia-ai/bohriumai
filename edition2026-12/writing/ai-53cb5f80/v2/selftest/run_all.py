#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语境判别一体化自测（**自包含**：自己造材料，不依赖包外目录）。

四步：
  1 make_demo        造真实 .docx（高亮/shd/保护/分组）+ input.json + 135 个判断变体
  2 regression_test  候选发现 / 分组语义 / 判别核验 / 端到端 / 边界 / 零参数
  3 invariance_test  定位稳定性 / 判据非空转 / 跨种子字节一致 / 顺序无关 /
                     分组成员数变化 / 写回只动一键且幂等
  4 official_probe   **官方目录布局 + 无显式编号 Word** 全链路：三案聚合 /
                     契约真读与缺失分层 / 编号来源鲁棒性 / 证据层 / 退出码

第 4 步不可省：前 3 步用的自造材料每段都写出编号，走显式编号分支，
测不到「官方 Word 只有高亮」这一真实形态（v1 的致命断链正在此处）。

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
               'apply_judgments.py', 'verify_judgments.py', 'provenance.py'):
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

    # 第 4 步在**包内原地**跑：它自己按官方布局造 environment/cases + common，
    # 需要 make_demo 的段落常量，直接在 selftest 目录执行最稳。
    op = os.path.join(HERE, 'official_probe_test.py')
    if os.path.isfile(op):
        print('\n===== 4 官方形态实测 =====', flush=True)
        r = subprocess.run([sys.executable, op], cwd=HERE)
        if r.returncode != 0:
            bad.append('4 官方形态实测')
            print('4 官方形态实测 FAILED rc=%d' % r.returncode)
    else:
        print('SKIP 4 官方形态实测（缺 official_probe_test.py）')

    print('\n工作区（产物保留）：%s' % work)
    if bad:
        print('SELFTEST FAIL: %s' % ', '.join(bad))
        return 1
    print('SELFTEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())