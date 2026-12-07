#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G01 全场景回归：期望 rc / status / issue code 写死在表里，不采信脚本自报。"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def _find(name):
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (os.path.join(here, name),
              os.path.join(here, '..', 'scripts', name),
              os.path.join(here, '..', name),
              os.path.abspath(os.path.join(here, '..', '..', 'outputs',
                                           'challenge-c6011c12', 'scripts', name))):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)


SCRIPT = _find('unify_series.py')

CASES = [
    ('good_two_figures', 0, 'ok', None),
    ('good_three_figures', 0, 'ok', None),
    ('good_assets_reuse', 0, 'ok', None),
    ('good_terms_authorized', 0, 'ok', None),
    ('good_palette_list', 0, 'ok', None),
    ('good_inline_style', 0, 'ok', None),
    ('good_custom_contract', 0, 'ok', None),
    ('good_map_shorthand', 0, 'ok', None),
    ('bad_style_empty', 2, 'blocked', 'style_rules_empty'),
    ('bad_asset_missing', 1, 'partial', 'asset_not_found'),
    ('bad_count_mismatch', 1, 'partial', 'asset_count_mismatch'),
    ('bad_object_not_found', 1, 'partial', 'object_not_found'),
    ('bad_no_series', 2, 'blocked', 'no_series_figures'),
    ('bad_svg_broken', 1, 'partial', 'svg_unparsable'),
]


def main():
    fails = []
    for (name, rc_want, st_want, code_want) in CASES:
        d = os.path.join(ROOT, name)
        out = os.path.join(d, 'out')
        args = [sys.executable, SCRIPT, os.path.join(d, 'style.json'), out,
                '--series', d]
        am = os.path.join(d, 'assets_map.json')
        if os.path.isfile(am):
            args += ['--assets-map', am, '--assets', d]
        tm = os.path.join(d, 'terms.csv')
        if os.path.isfile(tm):
            args += ['--terms', tm]
        p = subprocess.run(args, capture_output=True, text=True, cwd=d)
        rj = os.path.join(out, 'result.json')
        res = json.load(open(rj, encoding='utf-8')) if os.path.isfile(rj) else {}
        codes = [i.get('code') for i in (res.get('issues') or [])] + [res.get('reason')]
        errs = []
        if p.returncode != rc_want:
            errs.append('rc=%d want %d' % (p.returncode, rc_want))
        if res.get('status') != st_want:
            errs.append('status=%s want %s' % (res.get('status'), st_want))
        if code_want and code_want not in codes:
            errs.append('missing %s (got %s)' % (code_want, codes))
        if st_want == 'blocked':
            # blocked 时无图可交付，契约不可能满足；但**字段必须存在**
            # 且可复用配置必须是合法空占位（下游能读结构）
            for k in ('style_config_path', 'assets_map_path'):
                v = res.get(k)
                if not v or not os.path.isfile(v):
                    errs.append('blocked %s missing' % k)
            for k in ('figures', 'previews'):
                if k not in res:
                    errs.append('blocked contract field %s absent' % k)
        elif not res.get('contract_satisfied'):
            errs.append('contract not satisfied: %s'
                        % res.get('contract_missing_fields'))
        if 'Traceback' in (p.stderr or ''):
            errs.append('traceback')
        # 可复用配置必须真实存在（第 4 维度）
        if st_want != 'blocked':
            for k in ('style_config_path', 'assets_map_path'):
                v = res.get(k)
                if not v or not os.path.isfile(v):
                    errs.append('%s missing' % k)
        print('%-4s %-26s rc=%d %-8s %s'
              % ('PASS' if not errs else 'FAIL', name, p.returncode,
                 res.get('status'), '; '.join(errs)))
        if errs:
            fails.append((name, errs))
    print('\n%d/%d PASS' % (len(CASES) - len(fails), len(CASES)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())