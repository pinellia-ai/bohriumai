#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 统一自测入口：一条命令跑完四步实测。

用法：python3 selftest/selftest.py [--work 工作目录]

四步：
  1 生成 26 个场景（15 正例 + 11 坏例）
  2 批量跑 + 退出码分层 + 第三方裁判复核（run_all.py）
  3 物理尺寸不变量 + 跨 PYTHONHASHSEED 字节一致（invariance_test.py）
  4 独立审计器：正例零误报 + 13 项篡改全检出 + 边界（audit_test.py）

注意：场景与产物默认生成在**包外临时目录**，不污染提交包
（提交包只收文本文件，不得含 tiff/pdf/png）。
"""
import os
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
    tmp = work or tempfile.mkdtemp(prefix='s06_selftest_')
    # 把自测脚本复制到工作目录，让 HERE 指向包外（产物不落进包）
    for f in ('make_demo.py', 'run_all.py', 'invariance_test.py', 'audit_test.py',
              'autodiscover_test.py'):
        shutil.copy(os.path.join(HERE, f), os.path.join(tmp, f))
    # 修正脚本内的 SCRIPT/SCRIPTS 指向真实包根
    pkg = os.path.abspath(os.path.join(HERE, '..'))
    for f in ('run_all.py', 'invariance_test.py', 'audit_test.py',
              'autodiscover_test.py'):
        p = os.path.join(tmp, f)
        s = open(p, encoding='utf-8').read()
        s = s.replace("os.path.join(HERE, '..', 'scripts', 'export_artwork.py')",
                      "%r" % os.path.join(pkg, 'scripts', 'export_artwork.py'))
        s = s.replace("os.path.join(HERE, '..', 'scripts')",
                      "%r" % os.path.join(pkg, 'scripts'))
        open(p, 'w', encoding='utf-8').write(s)

    steps = [('生成场景', 'make_demo.py'),
             ('批量跑 + 退出码 + 第三方复核', 'run_all.py'),
             ('物理尺寸不变量 + 跨种子字节一致', 'invariance_test.py'),
             ('独立审计器 + 篡改检出 + 边界', 'audit_test.py'),
             ('零参数自动发现 + 绝对路径 + 空输入分层', 'autodiscover_test.py')]
    failed = []
    for title, script in steps:
        print('\n===== %s =====' % title)
        p = subprocess.run([sys.executable, os.path.join(tmp, script)],
                           capture_output=True, text=True)
        out = (p.stdout or '') + (p.stderr or '')
        # 只打印结论行与失败行，避免刷屏
        lines = [l for l in out.splitlines()
                 if ('PASS' in l or 'FAIL' in l or '====' in l or l.startswith('  -'))]
        for l in lines[-40:]:
            print(l)
        if p.returncode != 0:
            failed.append(title)
            print('  (rc=%d)' % p.returncode)
    if not work:
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print('\n产物保留在: %s' % tmp)
    print('\n==== SELFTEST %s ====' % ('ALL PASS' if not failed else 'FAILED: %s' % failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())