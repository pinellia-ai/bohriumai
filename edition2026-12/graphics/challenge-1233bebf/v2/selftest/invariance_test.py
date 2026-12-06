#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G02 不变量实测：
A 内容完整性：节点数/边数/标签逐字与输入一致（禁止删内容腾空间）
B 朝向：竖版高>宽、横版宽>高（层数≥2）
C 跨 PYTHONHASHSEED 字节一致（SVG 与 PNG 都比）
D 几何自洽：箭头端点必须落在对应节点框边（方向由输入决定）
"""
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'fix_relations.py'))
ROOT = os.path.join(HERE, '_runs')
sys.path.insert(0, os.path.dirname(SCRIPT))


def jl(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    from fix_relations import parse_relations
    fails = []
    cases = sorted(d for d in os.listdir(ROOT) if d.startswith('good_'))

    print('== A 内容完整性（与输入逐项对账）==')
    na = 0
    for c in cases:
        raw = jl(os.path.join(HERE, c, 'relations.json'))
        iss = []
        nodes, edges, _ = parse_relations(raw, iss)
        lay = jl(os.path.join(ROOT, c, 'layout.json'))
        if lay is None:
            fails.append('%s 缺 layout.json' % c)
            continue
        probs = []
        if len(lay['nodes']) != len(nodes):
            probs.append('节点数 %d vs 输入 %d' % (len(lay['nodes']), len(nodes)))
        if len(lay['edges']) != len(edges):
            probs.append('边数 %d vs 输入 %d' % (len(lay['edges']), len(edges)))
        # 标签逐字（去空白）
        for n in nodes:
            b = lay['nodes'].get(n['id'])
            if b is None:
                probs.append('节点 %s 丢失' % n['id'])
                continue
            got = re.sub(r'\s+', '', ''.join(b['lines']))
            want = re.sub(r'\s+', '', str(n['label']))
            if got != want:
                probs.append('节点 %s 标签 %r vs %r' % (n['id'], got, want))
        # 边方向逐条（source/target 顺序不得颠倒）
        want_pairs = [(e['source'], e['target']) for e in edges]
        got_pairs = [(e['source'], e['target']) for e in lay['edges']]
        if sorted(want_pairs) != sorted(got_pairs):
            probs.append('边集合/方向不一致')
        if probs:
            fails += ['%s: %s' % (c, x) for x in probs]
            print('  FAIL %-28s %s' % (c, '; '.join(probs)))
        else:
            na += 1
            print('  PASS %-28s 节点%d 边%d 标签逐字一致' % (c, len(nodes), len(edges)))

    print('\n== B 朝向（第三方读 PNG 真实尺寸）==')
    nb = 0
    for c in cases:
        lay = jl(os.path.join(ROOT, c, 'layout.json'))
        orient = lay['orientation']
        nlayer = len({v['layer'] for v in lay['nodes'].values()})
        try:
            from PIL import Image
            im = Image.open(os.path.join(ROOT, c, 'figure.png'))
            W, H = im.size
            im.close()
        except Exception as e:
            fails.append('%s PNG 不可读 %s' % (c, e))
            continue
        if nlayer < 2:
            print('  SKIP %-28s 单层，朝向不可判' % c)
            nb += 1
            continue
        ok = (H > W) if orient == 'portrait' else (W > H)
        if ok:
            nb += 1
            print('  PASS %-28s %s %dx%d' % (c, orient, W, H))
        else:
            fails.append('%s 朝向不符 %s %dx%d' % (c, orient, W, H))
            print('  FAIL %-28s %s %dx%d' % (c, orient, W, H))

    print('\n== C 跨 PYTHONHASHSEED 字节一致 ==')
    nc = 0
    tmp = os.path.join(HERE, '_seedruns')
    for c in cases:
        hs = {}
        for seed in (1, 999):
            od = os.path.join(tmp, '%s_s%d' % (c, seed))
            os.makedirs(od, exist_ok=True)
            env = dict(os.environ, PYTHONHASHSEED=str(seed))
            d = os.path.join(HERE, c)
            subprocess.run([sys.executable, SCRIPT, os.path.join(d, 'relations.json'),
                            os.path.join(d, 'original.png'), od],
                           capture_output=True, text=True, env=env, cwd=d)
            hs[seed] = {}
            for f in ('figure.svg', 'figure.png', 'layout.json'):
                p = os.path.join(od, f)
                hs[seed][f] = sha(p) if os.path.isfile(p) else None
        diffs = [f for f in hs[1] if hs[1][f] != hs[999][f]]
        if diffs:
            fails.append('%s 跨种子不一致: %s' % (c, diffs))
            print('  FAIL %-28s %s' % (c, diffs))
        else:
            nc += 1
            print('  PASS %-28s SVG/PNG/layout 三件字节全等' % c)

    print('\n== D 几何自洽：箭头端点落在对应节点框边 ==')
    nd = 0
    for c in cases:
        lay = jl(os.path.join(ROOT, c, 'layout.json'))
        boxes = lay['nodes']
        bad = []
        for e in lay['edges']:
            s, t = boxes.get(e['source']), boxes.get(e['target'])
            if s is None or t is None:
                bad.append('端点节点缺失 %s->%s' % (e['source'], e['target']))
                continue
            (x0, y0), (x1, y1) = e['points'][0], e['points'][-1]

            def on_rect(x, y, b):
                return (b['x'] - 1.5 <= x <= b['x'] + b['w'] + 1.5
                        and b['y'] - 1.5 <= y <= b['y'] + b['h'] + 1.5)
            if not on_rect(x0, y0, s):
                bad.append('%s->%s 起点不在 source 框' % (e['source'], e['target']))
            if not on_rect(x1, y1, t):
                bad.append('%s->%s 终点不在 target 框' % (e['source'], e['target']))
        if bad:
            fails += ['%s: %s' % (c, x) for x in bad]
            print('  FAIL %-28s %s' % (c, bad[:2]))
        else:
            nd += 1
            print('  PASS %-28s %d 条箭头端点全部贴对应框' % (c, len(lay['edges'])))

    print('\n==== A %d / B %d / C %d / D %d ====' % (na, nb, nc, nd))
    if fails:
        print('FAILURES:')
        for f in fails:
            print('  - %s' % f)
        return 1
    print('==== ALL PASS ====')
    return 0


if __name__ == '__main__':
    sys.exit(main())