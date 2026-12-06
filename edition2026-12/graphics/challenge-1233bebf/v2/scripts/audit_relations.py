#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G02 独立审计器：不信脚本自报，重新对账输入与真实产物。

用法：audit_relations.py <relations.json> <输出目录> [--json 报告路径]
退出码：0 全部一致 / 1 有不一致 / 2 输入不可用

审计码：
  B0 缺 relations_check.json     B1 结构缺字段
  B2 all_pass 与逐项矛盾          B3 pass=true 但 measured=null（虚假通过）
  B4 契约必需文件缺失             B5 PNG 不可读/空白/尺寸过小
  B6 节点丢失或被删               B7 边丢失或方向被改
  B8 标签文字被删改               B9 节点框重叠
  B10 箭头端点错位                B11 朝向不符
  B12 SVG 与 layout 几何不一致    B13 越界诚实性声明
"""
import json
import os
import re
import sys


def audit(rel_path, out_dir):
    f = []
    rc_path = os.path.join(out_dir, 'relations_check.json')
    if not os.path.isfile(rc_path):
        return False, ['B0 缺 relations_check.json']
    try:
        rc = json.load(open(rc_path, encoding='utf-8'))
    except Exception as e:
        return False, ['B0 relations_check.json 非法 JSON: %s' % str(e)[:120]]
    checks = {c.get('check'): c for c in rc.get('checks', [])}

    # B1 结构
    for c in rc.get('checks', []):
        for k in ('required', 'measured', 'pass'):
            if k not in c:
                f.append('B1 check %s 缺 %s' % (c.get('check'), k))
    if 'all_pass' not in rc:
        f.append('B1 缺 all_pass')

    # B2 汇总一致
    failed = [k for k, c in checks.items() if c.get('pass') is False]
    passed = [k for k, c in checks.items() if c.get('pass') is True]
    want = (not failed) and bool(passed)
    if rc.get('all_pass') is not want:
        f.append('B2 all_pass=%s 但逐项应为 %s（failed=%s）'
                 % (rc.get('all_pass'), want, failed))

    # B3 虚假通过
    for k, c in checks.items():
        if c.get('pass') is True and c.get('measured') is None:
            f.append('B3 %s pass=true 但 measured=null' % k)

    # B4 契约文件
    res_path = os.path.join(out_dir, 'result.json')
    res = {}
    if os.path.isfile(res_path):
        try:
            res = json.load(open(res_path, encoding='utf-8'))
        except Exception:
            f.append('B4 result.json 非法 JSON')
    required = res.get('contract_required') or ['figure.png', 'changes.md']
    for fn in required:
        if not os.path.isfile(os.path.join(out_dir, os.path.basename(fn))):
            f.append('B4 契约必需文件缺失: %s' % fn)

    blocked = (rc.get('status') == 'blocked')
    lay_path = os.path.join(out_dir, 'layout.json')
    if blocked:
        return (not f), f
    if not os.path.isfile(lay_path):
        return False, f + ['B4 缺 layout.json']
    lay = json.load(open(lay_path, encoding='utf-8'))

    # B5 PNG 第三方重测
    png = os.path.join(out_dir, 'figure.png')
    real_size = None
    if os.path.isfile(png):
        try:
            from PIL import Image
            im = Image.open(png)
            im.load()
            real_size = list(im.size)
            g = im.convert('L')
            g.thumbnail((400, 400))
            px = list(g.getdata())
            nw = sum(1 for v in px if v < 250) / float(len(px) or 1)
            if nw <= 0.002:
                f.append('B5 PNG 近乎空白 nonwhite=%.6f' % nw)
            rgb = im.convert('RGB')
            rgb.thumbnail((200, 200))
            if len(set(rgb.getdata())) < 12:
                f.append('B5 PNG 颜色数过少（疑似假图）')
            im.close()
            pv = rc.get('png_verification') or {}
            if pv.get('size') and real_size and pv['size'] != real_size:
                f.append('B5 PNG 尺寸自报 %s vs 实际 %s' % (pv['size'], real_size))
            if pv.get('nonwhite_ratio') is not None and abs(pv['nonwhite_ratio'] - nw) > 0.01:
                f.append('B5 nonwhite 自报 %.6f vs 实测 %.6f' % (pv['nonwhite_ratio'], nw))
        except ImportError:
            pass
        except Exception as e:
            f.append('B5 PNG 不可读: %s' % str(e)[:120])

    # 与输入对账
    if not os.path.isfile(rel_path):
        return False, f + ['B0 输入 relations.json 不存在']
    raw = json.load(open(rel_path, encoding='utf-8'))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fix_relations import parse_relations
    nodes, edges, _ = parse_relations(raw, [])
    boxes = lay.get('nodes') or {}

    # B6 节点
    if len(boxes) != len(nodes):
        f.append('B6 节点数 %d vs 输入 %d（禁止删节点腾空间）' % (len(boxes), len(nodes)))
    for n in nodes:
        if n['id'] not in boxes:
            f.append('B6 节点丢失: %s' % n['id'])

    # B7 边与方向
    want_pairs = sorted((e['source'], e['target']) for e in edges)
    got_pairs = sorted((e['source'], e['target']) for e in lay.get('edges', []))
    if want_pairs != got_pairs:
        f.append('B7 边集合/方向与输入不一致')
    if len(lay.get('edges', [])) != len(edges):
        f.append('B7 边数 %d vs 输入 %d' % (len(lay.get('edges', [])), len(edges)))

    # B8 标签逐字
    for n in nodes:
        b = boxes.get(n['id'])
        if not b:
            continue
        got = re.sub(r'\s+', '', ''.join(b.get('lines') or []))
        want_s = re.sub(r'\s+', '', str(n['label']))
        if got != want_s:
            f.append('B8 节点 %s 标签被删改: %r vs %r' % (n['id'], got, want_s))

    # B9 重叠
    ids = sorted(boxes)
    nov = 0
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = boxes[ids[i]], boxes[ids[j]]
            ix = min(a['x'] + a['w'], b['x'] + b['w']) - max(a['x'], b['x'])
            iy = min(a['y'] + a['h'], b['y'] + b['h']) - max(a['y'], b['y'])
            if ix > 0.5 and iy > 0.5:
                nov += 1
    if nov:
        f.append('B9 节点框重叠 %d 对' % nov)
    c = checks.get('no_node_overlap')
    if c and isinstance(c.get('measured'), int) and c['measured'] != nov:
        f.append('B9 重叠数自报 %s vs 实算 %s' % (c['measured'], nov))

    # B10 端点
    nbad = 0
    for e in lay.get('edges', []):
        s, t = boxes.get(e['source']), boxes.get(e['target'])
        if s is None or t is None:
            nbad += 1
            continue
        pts = e.get('points') or []
        if len(pts) < 2:
            nbad += 1
            continue
        (x0, y0), (x1, y1) = pts[0], pts[-1]

        def on_rect(x, y, b):
            return (b['x'] - 1.5 <= x <= b['x'] + b['w'] + 1.5
                    and b['y'] - 1.5 <= y <= b['y'] + b['h'] + 1.5)
        if not (on_rect(x0, y0, s) and on_rect(x1, y1, t)):
            nbad += 1
    if nbad:
        f.append('B10 箭头端点错位 %d 条' % nbad)

    # B11 朝向（用真实 PNG 尺寸，不信自报）
    nlayer = len({v['layer'] for v in boxes.values()})
    orient = lay.get('orientation')
    if real_size and nlayer >= 2:
        W, H = real_size
        ok = (H > W) if orient == 'portrait' else (W > H)
        if not ok:
            f.append('B11 朝向不符: %s 但 %dx%d' % (orient, W, H))
        cw, ch = lay.get('canvas_px') or [None, None]
        if cw and (cw, ch) != tuple(real_size):
            f.append('B11 canvas_px 自报 %sx%s vs PNG %sx%s' % (cw, ch, W, H))

    # B12 SVG 与 layout 一致（SVG 里节点框数与坐标）
    svg = os.path.join(out_dir, 'figure.svg')
    if os.path.isfile(svg):
        blob = open(svg, encoding='utf-8').read()
        rects = re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" '
                           r'height="([\d.]+)" rx="9"', blob)
        if len(rects) != len(boxes):
            f.append('B12 SVG 节点框数 %d vs layout %d' % (len(rects), len(boxes)))
        arrows = blob.count('marker-end="url(#ah)"')
        if arrows != len(lay.get('edges', [])):
            f.append('B12 SVG 箭头数 %d vs layout %d' % (arrows, len(lay.get('edges', []))))
        # SVG 画布尺寸
        m = re.search(r'width="(\d+)" height="(\d+)"', blob)
        if m and real_size:
            sw, sh = int(m.group(1)), int(m.group(2))
            if (sw, sh) != tuple(real_size):
                f.append('B12 SVG 画布 %dx%d vs PNG %dx%d' % (sw, sh, real_size[0], real_size[1]))

    # B13 诚实性
    hon = rc.get('honesty') or {}
    if hon.get('external_software_verified') is not False:
        f.append('B13 声称已验证外部软件')
    if hon.get('scientific_relations_invented') is not False:
        f.append('B13 声称自行判断了科学关系')
    for k in ('nodes_deleted', 'edges_deleted'):
        if hon.get(k) not in (0, None):
            f.append('B13 %s=%s 非 0' % (k, hon.get(k)))
    blob_all = json.dumps(rc, ensure_ascii=False)
    for word in ('已验证Illustrator', '已验证 Illustrator', '已验证 Inkscape'):
        if word in blob_all:
            f.append('B13 越界声明: %s' % word)
    return (not f), f


def main():
    if len(sys.argv) < 3:
        print('用法: audit_relations.py <relations.json> <输出目录> [--json 报告路径]')
        return 2
    rel, out = sys.argv[1], sys.argv[2]
    if not os.path.isdir(out):
        print('BLOCKED: 输出目录不存在')
        return 2
    try:
        ok, findings = audit(rel, out)
    except (ValueError, json.JSONDecodeError) as e:
        ok, findings = False, ['B0 JSON 解析失败: %s' % str(e)[:160]]
    rep = {'source': 'audit_relations', 'all_pass': ok,
           'status': 'ok' if ok else 'issues',
           'findings_count': len(findings), 'findings': findings,
           'method': 'independent_recheck_against_input',
           'note': '不读脚本自报，重新解析输入并与真实产物逐项对账'}
    if '--json' in sys.argv:
        p = sys.argv[sys.argv.index('--json') + 1]
        json.dump(rep, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    for x in findings:
        print('  %s' % x)
    print('AUDIT %s (%d findings)' % ('PASS' if ok else 'FAIL', len(findings)))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())