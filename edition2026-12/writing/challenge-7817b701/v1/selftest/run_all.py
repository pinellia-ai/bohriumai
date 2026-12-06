#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑全部自测：回归 + 不变量反例对照。

用法：python3 selftest/run_all.py
退出码：0 全过 / 1 有失败项。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    rc_all = 0
    for name in ('regression_test.py', 'invariance_test.py'):
        print('\n' + '=' * 60)
        print('== %s' % name)
        print('=' * 60)
        p = subprocess.run([sys.executable, os.path.join(HERE, name)],
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        rc_all = rc_all or p.returncode
    print('\n%s' % ('ALL PASS' if rc_all == 0 else 'SOME TESTS FAILED'))
    return rc_all


if __name__ == '__main__':
    sys.exit(main())