#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键跑全部自测：回归 + 不变量。任一失败即退出码 1。

回归证明「正例零误报 / 坏例全检出 / 边界退出码分层」；
不变量证明「判据真的在工作」—— 同句在不同材料下判定相反、
同词在否定/肯定语境下判定相反、删哪条必保项报哪条。
两者缺一，都可能交付一个恒真或恒假的摆设判据。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    rc = 0
    for name in ('regression_test.py', 'invariance_test.py'):
        print('\n' + '=' * 60)
        print('RUN %s' % name)
        print('=' * 60)
        p = subprocess.run([sys.executable, os.path.join(HERE, name)])
        if p.returncode != 0:
            rc = 1
            print('!! %s FAILED (rc=%d)' % (name, p.returncode))
    print('\n%s' % ('ALL SELFTESTS PASSED' if rc == 0
                    else 'SELFTESTS FAILED'))
    return rc


if __name__ == '__main__':
    sys.exit(main())