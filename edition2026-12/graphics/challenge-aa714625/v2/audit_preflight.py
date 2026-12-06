#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口转发壳：audit_preflight.py <输出目录> [--json 报告路径]。"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from audit_preflight import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())