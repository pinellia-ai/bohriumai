#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包根入口转发壳：题面接口 export_artwork.py <要求.json> <作图脚本.py> <输出目录>。

评测机可能从包根调用（而非 scripts/），故包根必须有同名可执行入口。
本壳只做路径转发，全部逻辑在 scripts/export_artwork.py，避免两份实现漂移。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from export_artwork import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())