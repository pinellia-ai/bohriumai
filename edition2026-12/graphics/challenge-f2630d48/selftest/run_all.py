#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 四步实测 runner：退出码 + 契约 + **第三方逐像素保护区核验**。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'fix_labels.py'))

BAD_EXPECT = {
    'bad_original_missing': (2, 'original_missing'),
    'bad_edits_missing': (2, 'edits_missing'),
    'bad_edits_not_json': (2, 'edits_unusable'),
    'bad_no_edits': (2, 'no_edits_parsed'),
    'bad_new_text_missing': (2, 'edit_new_text_missing'),
    'bad_not_locatable': (2, 'no_label_located'),
    'bad_lang_mismatch': (1, 'language_version'),
}
CONTRACT = ('figure.png', 'labels_check.json')


def jl(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def run(case, out):
    d = os.path.join(HERE, case)
    os.makedirs(out, exist_ok=True)
    cmd = [sys.executable, SCRIPT, os.path.join(d, 'edits.json'),
           os.path.join(d, 'original.png'), out,
           '--font-rules', os.path.join(d, 'font_rules.json')]
    t = os.path.join(d, 'terms.json')
    if os.path.isfile(t):
        cmd += ['--terms', t]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=d)


def independent_guard(case, out):
    """第三方裁判：自己逐像素比对原图与产物，不信脚本自报。"""
    lc = jl(os.path.join(out, 'labels_check.json'))
    if lc is None:
        return ['缺 labels_check.json']
    orig = os.path.join(HERE, case, 'original.png')
    new = os.path.join(out, 'figure.png')
    if not os.path.isfile(new):
        return ['figure.png 不存在']
    try:
        from PIL import Image
    except ImportError:
        return []
    a = Image.open(orig).convert('RGB')
    b = Image.open(new).convert('RGB')
    probs = []
    if a.size != b.size:
        probs.append('画布尺寸变了 %s→%s' % (a.size, b.size))
        a.close()
        b.close()
        return probs
    boxes = [tuple(r['erase_bbox']) for r in lc.get('labels', [])
             if r.get('applied') and r.get('erase_bbox')]
    pa, pb = a.load(), b.load()
    W, H = a.size
    outside = 0
    total = 0
    for y in range(H):
        for x in range(W):
            if pa[x, y] == pb[x, y]:
                continue
            total += 1
            if not any(x0 <= x < x1 and y0 <= y < y1 for (x0, y0, x1, y1) in boxes):
                outside += 1
    if outside:
        probs.append('保护区外改动 %d 像素（独立实测）' % outside)
    g = lc.get('pixel_guard') or {}
    if g.get('changed_pixels_outside_targets') != outside:
        probs.append('自报 outside=%s vs 独立实测 %s'
                     % (g.get('changed_pixels_outside_targets'), outside))
    if g.get('changed_pixels_total') != total:
        probs.append('自报 total=%s vs 独立实测 %s'
                     % (g.get('changed_pixels_total'), total))
    if total == 0 and any(r.get('applied') for r in lc.get('labels', [])):
        probs.append('声称已应用但像素零改动（假修改）')
    a.close()
    b.close()
    return probs


def main():
    cases = sorted(d for d in os.listdir(HERE)
                   if os.path.isdir(os.path.join(HERE, d))
                   and (d.startswith('good_') or d.startswith('bad_')))
    root = os.path.join(HERE, '_runs')
    os.makedirs(root, exist_ok=True)
    npass = nfail = 0
    for name in cases:
        out = os.path.join(root, name)
        p = run(name, out)
        lc = jl(os.path.join(out, 'labels_check.json'))
        res = jl(os.path.join(out, 'result.json'))
        probs = []
        if name.startswith('good_'):
            if p.returncode != 0:
                probs.append('rc=%d 期望 0' % p.returncode)
            if lc is None:
                probs.append('缺 labels_check.json')
            else:
                if lc.get('all_pass') is not True:
                    bad = [c['check'] for c in lc.get('checks', [])
                           if c.get('pass') is False]
                    probs.append('all_pass=%s 未通过=%s' % (lc.get('all_pass'), bad))
                for c in lc.get('checks', []):
                    for k in ('required', 'measured', 'pass'):
                        if k not in c:
                            probs.append('check %s 缺 %s' % (c.get('check'), k))
                    if c.get('pass') is True and c.get('measured') is None:
                        probs.append('%s 虚假通过' % c['check'])
            for f in CONTRACT:
                if not os.path.isfile(os.path.join(out, f)):
                    probs.append('契约缺文件 %s' % f)
            probs += independent_guard(name, out)
            if res and res.get('contract_missing'):
                probs.append('契约缺字段 %s' % res['contract_missing'])
        else:
            want_rc, reason = BAD_EXPECT[name]
            if p.returncode != want_rc:
                probs.append('rc=%d 期望 %d' % (p.returncode, want_rc))
            blob = json.dumps({'r': res, 'c': lc}, ensure_ascii=False)
            if reason not in blob:
                probs.append('未检出预期 reason/check=%s' % reason)
            if lc is None:
                probs.append('必须落 labels_check.json')
            elif lc.get('all_pass') is not False:
                probs.append('坏例 all_pass 应为 False')
        if res is None:
            probs.append('缺 result.json')
        else:
            for k in ('sources', 'uncertainty', 'changes'):
                if k not in res:
                    probs.append('result 缺 %s' % k)
        if probs:
            nfail += 1
            print('FAIL %-28s rc=%d' % (name, p.returncode))
            for x in probs:
                print('       - %s' % x)
            for t in (p.stderr or '').strip().splitlines()[-3:]:
                print('       stderr| %s' % t)
        else:
            npass += 1
            g = (lc or {}).get('pixel_guard') or {}
            print('PASS %-28s rc=%d outside=%s total=%s'
                  % (name, p.returncode, g.get('changed_pixels_outside_targets'),
                     g.get('changed_pixels_total')))
    print('\n==== %d PASS / %d FAIL （共 %d）====' % (npass, nfail, len(cases)))
    return 1 if nfail else 0


if __name__ == '__main__':
    sys.exit(main())