#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口：`audit_digitize.py <输出目录> [--meta meta.json] [--truth truth.json]`。

实现只有一份（scripts/audit_digitize.py），本文件仅做路径转发。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from audit_digitize import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())