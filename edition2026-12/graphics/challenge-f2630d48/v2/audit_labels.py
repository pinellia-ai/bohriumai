#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口转发壳：audit_labels.py。

评测机可能从包根调用，故包根必须有同名入口。逻辑全在 scripts/，避免两份实现漂移。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from audit_labels import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
