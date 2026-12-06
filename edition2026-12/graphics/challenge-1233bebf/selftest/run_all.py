#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G02 四步实测 runner：退出码 + 契约 + 第三方复核（PIL 重开 PNG）。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'fix_relations.py'))

BAD_EXPECT = {
    'bad_relations_missing': (2, 'relations_missing'),
    'bad_relations_not_json': (2, 'relations_unusable'),
    'bad_no_nodes': (2, 'no_nodes_parsed'),
    'bad_edge_unparsable': (2, 'edge_endpoints_unparsed'),
}
# 契约必需文件（照抄官方 case.json）
CONTRACT = ('figure.png', 'changes.md')


def jl(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def run(case, out):
    os.makedirs(out, exist_ok=True)
    d = os.path.join(HERE, case)
    # 把 case.json 放进 cwd 以便脚本读到契约
    return subprocess.run(
        [sys.executable, SCRIPT, os.path.join(d, 'relations.json'),
         os.path.join(d, 'original.png'), out],
        capture_output=True, text=True, cwd=d)


def png_check(out):
    """第三方裁判：PIL 重开真实 PNG，验尺寸/非白/颜色数。"""
    p = os.path.join(out, 'figure.png')
    if not os.path.isfile(p):
        return ['figure.png 不存在']
    try:
        from PIL import Image
        im = Image.open(p)
        im.load()
        g = im.convert('L')
        g.thumbnail((400, 400))
        px = list(g.getdata())
        nw = sum(1 for v in px if v < 250) / float(len(px) or 1)
        rgb = im.convert('RGB')
        rgb.thumbnail((200, 200))
        ncol = len(set(rgb.getdata()))
        probs = []
        if nw <= 0.002:
            probs.append('PNG 近乎空白 nonwhite=%.6f' % nw)
        if ncol < 12:
            probs.append('PNG 颜色数过少 %d（疑似假图）' % ncol)
        if im.size[0] < 200 or im.size[1] < 200:
            probs.append('PNG 尺寸过小 %s' % (im.size,))
        im.close()
        return probs
    except ImportError:
        return []
    except Exception as e:
        return ['PIL 无法打开 PNG: %s' % str(e)[:120]]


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
        rc_chk = jl(os.path.join(out, 'relations_check.json'))
        res = jl(os.path.join(out, 'result.json'))
        probs = []
        if name.startswith('good_'):
            if p.returncode != 0:
                probs.append('rc=%d 期望 0' % p.returncode)
            if rc_chk is None:
                probs.append('缺 relations_check.json')
            else:
                if rc_chk.get('all_pass') is not True:
                    bad = [c['check'] for c in rc_chk.get('checks', [])
                           if c.get('pass') is False]
                    probs.append('all_pass=%s 未通过=%s' % (rc_chk.get('all_pass'), bad))
                for c in rc_chk.get('checks', []):
                    for k in ('required', 'measured', 'pass'):
                        if k not in c:
                            probs.append('check %s 缺 %s' % (c.get('check'), k))
                    if c.get('pass') is True and c.get('measured') is None:
                        probs.append('%s 虚假通过' % c['check'])
            probs += png_check(out)
            for f in CONTRACT:
                if not os.path.isfile(os.path.join(out, f)):
                    probs.append('契约缺文件 %s' % f)
            if res and res.get('contract_missing'):
                probs.append('契约缺字段 %s' % res['contract_missing'])
        else:
            want_rc, reason = BAD_EXPECT[name]
            if p.returncode != want_rc:
                probs.append('rc=%d 期望 %d' % (p.returncode, want_rc))
            blob = json.dumps({'r': res, 'c': rc_chk}, ensure_ascii=False)
            if reason not in blob:
                probs.append('未检出预期 reason=%s' % reason)
            if rc_chk is None:
                probs.append('blocked 也必须落 relations_check.json')
            elif rc_chk.get('all_pass') is not False:
                probs.append('坏例 all_pass 应为 False')
        if res is None:
            probs.append('缺 result.json')
        else:
            for k in ('sources', 'uncertainty', 'changes'):
                if k not in res:
                    probs.append('result 缺 %s' % k)
        if probs:
            nfail += 1
            print('FAIL %-30s rc=%d' % (name, p.returncode))
            for x in probs:
                print('       - %s' % x)
            for t in (p.stderr or '').strip().splitlines()[-3:]:
                print('       stderr| %s' % t)
        else:
            npass += 1
            print('PASS %-30s rc=%d all_pass=%s' % (name, p.returncode,
                                                   (rc_chk or {}).get('all_pass')))
    print('\n==== %d PASS / %d FAIL （共 %d）====' % (npass, nfail, len(cases)))
    return 1 if nfail else 0


if __name__ == '__main__':
    sys.exit(main())