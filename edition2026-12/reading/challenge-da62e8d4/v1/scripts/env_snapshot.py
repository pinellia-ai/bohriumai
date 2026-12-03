#!/usr/bin/env python3
"""真实环境快照（本期要求：核对实际环境，不手写版本号）。

用法:
    python3 env_snapshot.py [输入目录 ...]

真实采集: python 版本、平台、可执行路径、关键科学库 __version__（import 失败如实记 absent）、
输入文件的 SHA256 与大小。输出 env_snapshot.json。
不做任何联网，不猜测未安装库的版本。
"""
import hashlib
import json
import os
import platform
import sys

LIBS = ['numpy', 'scipy', 'pandas', 'sklearn', 'torch', 'sympy', 'matplotlib',
        'pmlb', 'fitz', 'docx', 'pptx']


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    dirs = sys.argv[1:] or ['/input']
    libs = {}
    for name in LIBS:
        try:
            mod = __import__(name)
            libs[name] = getattr(mod, '__version__', 'installed_version_unknown')
        except Exception as e:
            libs[name] = 'absent (%s)' % type(e).__name__
    files = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for root, _, fs in os.walk(d):
            for fn in sorted(fs):
                p = os.path.join(root, fn)
                try:
                    files.append({'path': p, 'bytes': os.path.getsize(p), 'sha256': sha256(p)})
                except OSError as e:
                    files.append({'path': p, 'error': str(e)})
    snap = {'python': sys.version.split()[0], 'python_full': sys.version,
            'executable': sys.executable, 'platform': platform.platform(),
            'machine': platform.machine(), 'libraries': libs,
            'input_files': files, 'input_file_count': len(files)}
    json.dump(snap, open('env_snapshot.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('env_snapshot.json: python=%s platform=%s files=%d'
          % (snap['python'], snap['machine'], len(files)))
    print('  libs: %s' % {k: v for k, v in libs.items() if not v.startswith('absent')})


if __name__ == '__main__':
    main()