#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口：`quality_report_reconcile_audit.py` —— 转发到 scripts/quality_report_reconcile_audit.py（实现单一，本文件零业务逻辑）。

评测机把 Skill 装到独立目录，agent 工作目录通常不是包目录，
直接 `python3 scripts/quality_report_reconcile_audit.py` 会 FileNotFound。本入口保证：
    python3 <包目录>/quality_report_reconcile_audit.py ...
    python3 <包目录>/scripts/quality_report_reconcile_audit.py ...
两种调用等价。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from quality_report_reconcile_audit import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
