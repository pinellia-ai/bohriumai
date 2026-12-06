#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口：题面接口 `audit_figure.py ...`。

评测机把 Skill 包解到任意目录，agent 在工作目录按题面原文调用脚本名。
脚本实体在 scripts/ 下，故包根提供同名转发入口，保证以下调用全部可用：
    python3 <包目录>/audit_figure.py ...
    python3 <包目录>/scripts/audit_figure.py ...
    cd <包目录> && python3 audit_figure.py ...
实现只有一份（scripts/audit_figure.py），本文件不含任何业务逻辑。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from audit_figure import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
