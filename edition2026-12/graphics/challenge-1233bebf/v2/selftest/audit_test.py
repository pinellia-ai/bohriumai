#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G02 审计器实测：正例零误报 + 篡改全检出 + 边界。"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, SCRIPTS)
from audit_relations import audit  # noqa: E402

ROOT = os.path.join(HERE, '_runs')


def main():
    goods = sorted(d for d in os.listdir(ROOT) if d.startswith('good_'))
    print('== 正例审计（必须零误报）==')
    nfp = 0
    for g in goods:
        ok, f = audit(os.path.join(HERE, g, 'relations.json'), os.path.join(ROOT, g))
        if ok:
            print('  PASS %s' % g)
        else:
            nfp += 1
            print('  FAIL %s（误报）: %s' % (g, f))

    print('\n== 篡改审计（必须全部检出）==')
    SRC = 'good_portrait_standard'
    TAMPER = [
        ('all_pass_lie', 'B2'), ('fake_pass_null', 'B3'),
        ('delete_node', 'B6'), ('reverse_edge', 'B7'),
        ('delete_edge', 'B7'), ('truncate_label', 'B8'),
        ('overlap_nodes', 'B9'), ('move_endpoint', 'B10'),
        ('flip_orientation', 'B11'), ('svg_missing_arrow', 'B12'),
        ('claim_external_sw', 'B13'), ('claim_invented', 'B13'),
        ('delete_png', 'B4'), ('blank_png', 'B5'),
    ]
    tmp = tempfile.mkdtemp(prefix='g02_tamper_')
    ndet = nmiss = 0
    for name, want in TAMPER:
        d = os.path.join(tmp, name)
        shutil.copytree(os.path.join(ROOT, SRC), d)
        rp = os.path.join(d, 'relations_check.json')
        lp = os.path.join(d, 'layout.json')
        rc = json.load(open(rp, encoding='utf-8'))
        lay = json.load(open(lp, encoding='utf-8'))
        ck = {c['check']: c for c in rc['checks']}
        if name == 'all_pass_lie':
            ck['no_node_overlap']['pass'] = False
            rc['all_pass'] = True
        elif name == 'fake_pass_null':
            ck['node_count']['measured'] = None
            ck['node_count']['pass'] = True
        elif name == 'delete_node':
            k = sorted(lay['nodes'])[0]
            lay['nodes'].pop(k)
        elif name == 'reverse_edge':
            e = lay['edges'][0]
            e['source'], e['target'] = e['target'], e['source']
        elif name == 'delete_edge':
            lay['edges'].pop()
        elif name == 'truncate_label':
            k = sorted(lay['nodes'])[0]
            lay['nodes'][k]['lines'] = [lay['nodes'][k]['lines'][0][:2]]
        elif name == 'overlap_nodes':
            ids = sorted(lay['nodes'])
            lay['nodes'][ids[1]]['x'] = lay['nodes'][ids[0]]['x']
            lay['nodes'][ids[1]]['y'] = lay['nodes'][ids[0]]['y']
        elif name == 'move_endpoint':
            lay['edges'][0]['points'][0] = [5.0, 5.0]
        elif name == 'flip_orientation':
            lay['orientation'] = ('landscape' if lay['orientation'] == 'portrait'
                                  else 'portrait')
        elif name == 'svg_missing_arrow':
            p = os.path.join(d, 'figure.svg')
            s = open(p, encoding='utf-8').read()
            s = s.replace('marker-end="url(#ah)"', '', 1)
            open(p, 'w', encoding='utf-8').write(s)
        elif name == 'claim_external_sw':
            rc['honesty']['external_software_verified'] = True
        elif name == 'claim_invented':
            rc['honesty']['scientific_relations_invented'] = True
        elif name == 'delete_png':
            os.remove(os.path.join(d, 'figure.png'))
        elif name == 'blank_png':
            from PIL import Image
            Image.new('RGB', (600, 800), 'white').save(os.path.join(d, 'figure.png'))
        json.dump(rc, open(rp, 'w', encoding='utf-8'), ensure_ascii=False)
        json.dump(lay, open(lp, 'w', encoding='utf-8'), ensure_ascii=False)
        ok, f = audit(os.path.join(HERE, SRC, 'relations.json'), d)
        hit = any(x.startswith(want) for x in f)
        if not ok and hit:
            ndet += 1
            print('  PASS %-22s %s' % (name, [x for x in f if x.startswith(want)][0][:66]))
        else:
            nmiss += 1
            print('  FAIL %-22s 未检出 %s（findings=%s）' % (name, want, f))
    shutil.rmtree(tmp, ignore_errors=True)

    print('\n== 边界 ==')
    nb = 0
    t2 = tempfile.mkdtemp(prefix='g02_edge_')
    ok, f = audit(os.path.join(HERE, SRC, 'relations.json'), t2)
    if not ok and any(x.startswith('B0') for x in f):
        nb += 1
        print('  PASS 空目录 → B0')
    else:
        print('  FAIL 空目录: %s' % f)
    open(os.path.join(t2, 'relations_check.json'), 'w').write('{ bad json')
    ok, f = audit(os.path.join(HERE, SRC, 'relations.json'), t2)
    if not ok and any(x.startswith('B0') for x in f):
        nb += 1
        print('  PASS 坏 JSON → B0')
    else:
        print('  FAIL 坏 JSON: %s' % f)
    shutil.rmtree(t2, ignore_errors=True)

    print('\n==== 误报 %d / 篡改 %d/%d / 边界 %d/2 ====' % (nfp, ndet, len(TAMPER), nb))
    good = (nfp == 0 and nmiss == 0 and nb == 2)
    print('==== %s ====' % ('ALL PASS' if good else 'HAS FAILURES'))
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())