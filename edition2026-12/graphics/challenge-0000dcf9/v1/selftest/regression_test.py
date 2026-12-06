#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 全场景回归：正例零误报 / 坏例全检出 / 退出码分层。

期望值写死在表里，不由脚本自报推断 —— 否则脚本说自己对就算对。
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
def _find(name):
    """三级探测：同目录 > ../scripts > 开发期 outputs 路径。
    包内 selftest 与 scripts 是平级目录，复制出去也能跑。"""
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (os.path.join(here, name),
              os.path.join(here, '..', 'scripts', name),
              os.path.join(here, '..', name),
              os.path.abspath(os.path.join(here, '..', '..', 'outputs',
                                           'challenge-0000dcf9', 'scripts', name))):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)
SCRIPT = _find('edit_region.py')

# (场景, 期望rc, 期望status, 期望必须出现的 issue code 或 reason)
CASES = [
    ('good_specified_version', 0, 'ok', None),
    ('good_asset_replace', 0, 'ok', None),
    ('good_reshape_circle', 0, 'ok', None),
    ('good_multi_ratio', 0, 'ok', None),
    ('good_xywh_item_protect', 0, 'ok', None),
    ('good_dict_ltrb', 0, 'ok', None),
    ('good_default_latest_confirmed', 0, 'ok', 'base_version_defaulted'),
    ('good_base_path', 0, 'ok', None),
    ('bad_version_not_found', 2, 'blocked', 'base_image_unresolved'),
    ('bad_asset_missing', 1, 'partial', 'asset_not_found'),
    ('bad_kind_unsupported', 1, 'partial', 'edit_kind_unsupported'),
    ('bad_no_target', 2, 'blocked', 'no_edits_parsed'),
    ('bad_empty_edits', 2, 'blocked', 'no_edits_parsed'),
    ('bad_protect_overlap', 1, 'partial', 'target_overlaps_protected'),
]


def run(name):
    d = os.path.join(ROOT, name)
    out = os.path.join(d, 'out')
    p = subprocess.run([sys.executable, SCRIPT,
                        os.path.join(d, 'edit.json'), out,
                        '--versions', os.path.join(d, 'versions.json')],
                       capture_output=True, text=True, cwd=d)
    rj = os.path.join(out, 'result.json')
    res = json.load(open(rj, encoding='utf-8')) if os.path.isfile(rj) else {}
    return p, res, out


def main():
    fails = []
    for (name, rc_want, st_want, code_want) in CASES:
        p, res, out = run(name)
        got_st = res.get('status')
        codes = [i.get('code') for i in (res.get('issues') or [])]
        codes.append(res.get('reason'))
        errs = []
        if p.returncode != rc_want:
            errs.append('rc=%d want %d' % (p.returncode, rc_want))
        if got_st != st_want:
            errs.append('status=%s want %s' % (got_st, st_want))
        if code_want and code_want not in codes:
            errs.append('missing code %s (got %s)' % (code_want, codes))
        # 契约必需产物必须齐全（含 blocked 降级）
        for k in ('figure', 'comparison', 'changes'):
            v = res.get(k)
            if not v or not os.path.isfile(v):
                errs.append('contract %s missing' % k)
        if not res.get('contract_satisfied'):
            errs.append('contract_satisfied != True')
        # 崩栈检测
        if 'Traceback' in (p.stderr or ''):
            errs.append('stderr traceback')
        tag = 'PASS' if not errs else 'FAIL'
        print('%-4s %-32s rc=%d %-8s %s'
              % (tag, name, p.returncode, got_st, '; '.join(errs)))
        if errs:
            fails.append((name, errs))
    print('\n%d/%d PASS' % (len(CASES) - len(fails), len(CASES)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())