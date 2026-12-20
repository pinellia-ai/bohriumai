#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口：`feasibility_premise.py` —— 转发到 scripts/feasibility_premise.py（实现单一，本文件零业务逻辑）。

评测机把 Skill 装到独立目录，agent 工作目录通常不是包目录，
直接 `python3 scripts/feasibility_premise.py` 会 FileNotFound。本入口保证：
    python3 <包目录>/feasibility_premise.py ...
    python3 <包目录>/scripts/feasibility_premise.py ...
两种调用等价。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from feasibility_premise import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
