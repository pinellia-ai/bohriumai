#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 统一自测入口：一条命令跑完四步实测。

用法：python3 selftest/selftest.py [--work 工作目录]

四步：
  1 生成 24 个场景（17 正例 + 7 坏例），原图用 matplotlib 造真实风格科研图
  2 批量跑 + 退出码分层 + 契约 + 第三方逐像素复核（run_all.py）
  3 保护区/非文字图元 + 粗框套箭头探针 + 跨种子 + 文字逐字（invariance_test.py）
  4 独立审计器：正例零误报 + 18 项篡改全检出 + 边界（audit_test.py）
  5 零参数自动发现 + 绝对路径 + 空输入分层（autodiscover_test.py）

注意：场景与产物默认生成在**包外临时目录**，不污染提交包
（提交包只收文本文件，不得含 png/pdf）。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    work = None
    if '--work' in sys.argv:
        work = sys.argv[sys.argv.index('--work') + 1]
        os.makedirs(work, exist_ok=True)
    tmp = work or tempfile.mkdtemp(prefix='g04_selftest_')
    for f in ('make_demo.py', 'run_all.py', 'invariance_test.py', 'audit_test.py',
              'autodiscover_test.py'):
        shutil.copy(os.path.join(HERE, f), os.path.join(tmp, f))
    # 脚本被复制到包外后 HERE 变了，需把包根定位改写成真实包根绝对路径。
    # 通用替换：任何 os.path.join(HERE, '..'[, 'scripts'[, 'xxx.py']]) 都重定向。
    pkg = os.path.abspath(os.path.join(HERE, '..'))

    def _fix(m):
        tail = [x for x in (m.group(1), m.group(2)) if x]
        return repr(os.path.join(pkg, *tail))

    pat = (r"os\.path\.join\(HERE, '\.\.'(?:, '([^']+)')?(?:, '([^']+)')?\)")
    for f in ('run_all.py', 'invariance_test.py', 'audit_test.py',
              'autodiscover_test.py'):
        p = os.path.join(tmp, f)
        s = open(p, encoding='utf-8').read()
        s = re.sub(pat, _fix, s)
        open(p, 'w', encoding='utf-8').write(s)

    steps = [('生成场景', 'make_demo.py'),
             ('批量跑 + 退出码 + 契约 + 第三方逐像素复核', 'run_all.py'),
             ('保护区/图元 + 箭头探针 + 跨种子 + 文字逐字', 'invariance_test.py'),
             ('独立审计器 + 篡改检出 + 边界', 'audit_test.py'),
             ('零参数自动发现 + 绝对路径 + 空输入分层', 'autodiscover_test.py')]
    failed = []
    for title, script in steps:
        print('\n===== %s =====' % title)
        p = subprocess.run([sys.executable, os.path.join(tmp, script)],
                           capture_output=True, text=True)
        out = (p.stdout or '') + (p.stderr or '')
        lines = [l for l in out.splitlines()
                 if ('PASS' in l or 'FAIL' in l or '====' in l or l.startswith(' -'))]
        for l in lines[-45:]:
            print(l)
        if p.returncode != 0:
            failed.append(title)
            print('  (rc=%d)' % p.returncode)
            for l in out.splitlines()[-12:]:
                print('  |', l)
    if not work:
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print('\n产物保留在: %s' % tmp)
    print('\n==== SELFTEST %s ====' % ('ALL PASS' if not failed else 'FAILED: %s' % failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())