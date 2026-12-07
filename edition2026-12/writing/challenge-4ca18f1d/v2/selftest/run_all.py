#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次跑完回归 + 不变量。随提交包分发，供评审零参数复跑。"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    rc = 0
    for f in ('regression_test.py', 'invariance_test.py',
              'contract_provenance_test.py'):
        print('=' * 20, f)
        r = subprocess.run([sys.executable, os.path.join(HERE, f)])
        rc |= r.returncode
    print('\nALL PASS' if rc == 0 else '\nSOME FAILED')
    return rc


if __name__ == '__main__':
    sys.exit(main())
