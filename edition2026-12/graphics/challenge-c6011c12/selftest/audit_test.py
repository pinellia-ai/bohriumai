#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G01 审计器实测：正例零误报 + 逐项篡改全检出 + 边界退出码分层。

每项篡改改**真实 SVG 文本 / 真实 PNG 字节 / 真实配置文件**，
不是改 result.json 里的数字（审计器本就不采信自报）。
"""
import json
import os
import re
import shutil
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
AUD = _find('audit_series.py')
GOOD = os.path.join(ROOT, 'good_three_figures')
GASSET = os.path.join(ROOT, 'good_assets_reuse')


def sh(args, cwd=None):
    return subprocess.run([sys.executable] + args, capture_output=True,
                          text=True, cwd=cwd)


def build(d):
    out = os.path.join(d, 'out')
    args = [SCRIPT, os.path.join(d, 'style.json'), out, '--series', d]
    am = os.path.join(d, 'assets_map.json')
    if os.path.isfile(am):
        args += ['--assets-map', am, '--assets', d]
    tm = os.path.join(d, 'terms.csv')
    if os.path.isfile(tm):
        args += ['--terms', tm]
    return sh(args, cwd=d)


def sandbox(name, src=None):
    src = src or GOOD
    d = os.path.join(ROOT, '_audit', name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    for fn in os.listdir(src):
        p = os.path.join(src, fn)
        if os.path.isfile(p):
            shutil.copy(p, os.path.join(d, fn))
    shutil.copytree(os.path.join(src, 'out'), os.path.join(d, 'out'))
    return d


def run_aud(d):
    out = os.path.join(d, 'out')
    args = [AUD, out, '--source', d, '--style', os.path.join(d, 'style.json')]
    am = os.path.join(d, 'assets_map.json')
    if os.path.isfile(am):
        args += ['--assets-map', am]
    tm = os.path.join(d, 'terms.csv')
    if os.path.isfile(tm):
        args += ['--terms', tm]
    p = sh(args, cwd=d)
    codes = []
    rp = os.path.join(out, 'audit_report.json')
    if os.path.isfile(rp):
        codes = [x['code'] for x in json.load(open(rp, encoding='utf-8')).get('failures', [])]
    return p, codes


def edit_svg(d, fn, old, new, count=1):
    p = os.path.join(d, 'out', 'figures', fn)
    s = open(p, encoding='utf-8').read()
    assert old in s, '篡改目标不存在: %s' % old[:60]
    s = s.replace(old, new, count)
    open(p, 'w', encoding='utf-8').write(s)


def main():
    build(GOOD)
    build(GASSET)
    fails = []
    n = 0

    # ---------- 正例零误报
    for name in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, name)
        if not name.startswith('good_') or not os.path.isdir(d):
            continue
        build(d)
        p, codes = run_aud(d)
        n += 1
        ok = p.returncode == 0 and not codes and 'Traceback' not in p.stderr
        print('%s baseline %-26s rc=%d %s'
              % ('PASS' if ok else 'FAIL', name, p.returncode, codes))
        if not ok:
            fails.append('baseline %s codes=%s' % (name, codes))

    T = []

    def t_svg_broken(d):
        p = os.path.join(d, 'out', 'figures', 'series_a.svg')
        open(p, 'w', encoding='utf-8').write('<svg><rect')
    T.append(('tamper_svg_broken', t_svg_broken, 'E1', None))

    def t_svg_missing(d):
        os.remove(os.path.join(d, 'out', 'figures', 'series_a.svg'))
    T.append(('tamper_svg_missing', t_svg_missing, 'E1', None))

    def t_png_missing(d):
        os.remove(os.path.join(d, 'out', 'previews', 'series_a.png'))
    T.append(('tamper_png_missing', t_png_missing, 'E2', None))

    def t_png_not_png(d):
        p = os.path.join(d, 'out', 'previews', 'series_a.png')
        open(p, 'wb').write(b'NOT PNG' * 100)
    T.append(('tamper_png_not_png', t_png_not_png, 'E2', None))

    def t_png_placeholder(d):
        from PIL import Image
        p = os.path.join(d, 'out', 'previews', 'series_a.png')
        Image.new('RGB', (640, 360), (255, 255, 255)).save(p, 'PNG')
    T.append(('tamper_png_placeholder', t_png_placeholder, 'E18', None))

    def t_png_wrong_ratio(d):
        from PIL import Image
        import numpy as np
        p = os.path.join(d, 'out', 'previews', 'series_a.png')
        rng = np.random.RandomState(1)
        Image.fromarray(rng.randint(0, 255, (360, 360, 3), dtype=np.uint8)).save(p, 'PNG')
    T.append(('tamper_png_wrong_ratio', t_png_wrong_ratio, 'E3', None))

    def t_contract_missing(d):
        os.remove(os.path.join(d, 'out', 'assets_map.json'))
    T.append(('tamper_contract_missing', t_contract_missing, 'E4', None))

    def t_contract_empty_list(d):
        p = os.path.join(d, 'out', 'result.json')
        r = json.load(open(p, encoding='utf-8'))
        r['figures'] = []
        json.dump(r, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    T.append(('tamper_contract_empty_list', t_contract_empty_list, 'E4', None))

    def t_node_added(d):
        edit_svg(d, 'series_a.svg', '</svg>',
                 '<rect x="1" y="1" width="5" height="5" fill="#333333"/></svg>')
    T.append(('tamper_node_added', t_node_added, 'E5', None))

    def t_node_removed(d):
        p = os.path.join(d, 'out', 'figures', 'series_a.svg')
        s = open(p, encoding='utf-8').read()
        s = re.sub(r'<line[^>]*/>', '', s, count=1)
        open(p, 'w', encoding='utf-8').write(s)
    T.append(('tamper_node_removed', t_node_removed, 'E5', None))

    def t_geometry(d):
        edit_svg(d, 'series_a.svg', 'id="stage1" x="40"', 'id="stage1" x="55"')
    T.append(('tamper_geometry_moved', t_geometry, 'E6', None))

    def t_text_tampered(d):
        edit_svg(d, 'series_a.svg', 'T065 control', 'T066 control')
    T.append(('tamper_scientific_text', t_text_tampered, 'E7', None))

    def t_text_deleted(d):
        edit_svg(d, 'series_a.svg', 'n = 3, mean +/- SD', 'n = 5')
    T.append(('tamper_text_value', t_text_deleted, 'E7', None))

    def t_orientation(d):
        p = os.path.join(d, 'out', 'figures', 'series_c.svg')
        s = open(p, encoding='utf-8').read()
        s = s.replace('width="360" height="640"', 'width="640" height="360"', 1)
        open(p, 'w', encoding='utf-8').write(s)
    T.append(('tamper_orientation', t_orientation, 'E8', None))

    def t_canvas(d):
        edit_svg(d, 'series_a.svg', 'viewBox="0 0 640 360"', 'viewBox="0 0 800 360"')
    T.append(('tamper_canvas_viewbox', t_canvas, 'E9', None))

    def t_font_off(d):
        edit_svg(d, 'series_a.svg', 'font-family="Helvetica"',
                 'font-family="Comic Sans MS"', count=1)
    T.append(('tamper_font_not_unified', t_font_off, 'E10', None))

    def t_stroke_off(d):
        edit_svg(d, 'series_a.svg', 'stroke-width="1.5"', 'stroke-width="3.7"', count=1)
    T.append(('tamper_stroke_not_unified', t_stroke_off, 'E11', None))

    def t_color_off(d):
        edit_svg(d, 'series_a.svg', 'fill="#1f77b4"', 'fill="#ff00ff"', count=1)
    T.append(('tamper_color_off_palette', t_color_off, 'E12', None))

    def t_style_conf_empty(d):
        p = os.path.join(d, 'out', 'style.json')
        c = json.load(open(p, encoding='utf-8'))
        c['color_mapping'] = {}
        json.dump(c, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    T.append(('tamper_reusable_style_empty', t_style_conf_empty, 'E15', None))

    def t_assets_conf_broken(d):
        open(os.path.join(d, 'out', 'assets_map.json'), 'w').write('{oops')
    T.append(('tamper_reusable_map_broken', t_assets_conf_broken, 'E15', None))

    def t_selfreport(d):
        edit_svg(d, 'series_a.svg', 'T065 control', 'T999 control')
        p = os.path.join(d, 'out', 'result.json')
        r = json.load(open(p, encoding='utf-8'))
        r['all_pass'] = True
        json.dump(r, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    T.append(('tamper_selfreport_lie', t_selfreport, 'E17', None))

    for (name, fn, want, src) in T:
        d = sandbox(name, src)
        fn(d)
        p, codes = run_aud(d)
        n += 1
        ok = want in codes and p.returncode in (1, 2) and 'Traceback' not in p.stderr
        print('%s %-32s rc=%d codes=%s (want %s)'
              % ('PASS' if ok else 'FAIL', name, p.returncode, codes, want))
        if not ok:
            fails.append('%s codes=%s want=%s' % (name, codes, want))

    # ---------- 素材类篡改（用 good_assets_reuse 做沙箱）
    TA = []

    def t_asset_struct(d):
        p = os.path.join(d, 'out', 'figures', 'series_a.svg')
        s = open(p, encoding='utf-8').read()
        # 在素材组里塞一个输入素材没有的图元
        s = s.replace('data-asset="sample_tube.svg"',
                      'data-asset="sample_tube.svg"', 1)
        i = s.find('data-asset="sample_tube.svg"')
        j = s.find('>', i) + 1
        s = s[:j] + '<circle cx="1" cy="1" r="1" fill="#333333"/>' + s[j:]
        open(p, 'w', encoding='utf-8').write(s)
    TA.append(('tamper_asset_fabricated', t_asset_struct, 'E13'))

    def t_asset_no_transform(d):
        p = os.path.join(d, 'out', 'figures', 'series_a.svg')
        s = open(p, encoding='utf-8').read()
        s = re.sub(r'(data-asset="sample_tube\.svg")\s+transform="[^"]*"', r'\1', s, count=1)
        open(p, 'w', encoding='utf-8').write(s)
    TA.append(('tamper_asset_no_transform', t_asset_no_transform, 'E13'))

    for (name, fn, want) in TA:
        d = sandbox(name, GASSET)
        fn(d)
        p, codes = run_aud(d)
        n += 1
        ok = want in codes and p.returncode in (1, 2)
        print('%s %-32s rc=%d codes=%s (want %s)'
              % ('PASS' if ok else 'FAIL', name, p.returncode, codes, want))
        if not ok:
            fails.append('%s codes=%s want=%s' % (name, codes, want))

    # ---------- 边界
    B = []
    p = sh([AUD, os.path.join(ROOT, '_no_such_dir')])
    B.append(('boundary_missing_dir', p.returncode == 2, 2, p.returncode))
    d = sandbox('boundary_empty_out')
    shutil.rmtree(os.path.join(d, 'out'))
    os.makedirs(os.path.join(d, 'out'))
    p, _ = run_aud(d)
    B.append(('boundary_empty_output', p.returncode in (1, 2)
              and 'Traceback' not in p.stderr, '1|2', p.returncode))
    p = sh([AUD])
    B.append(('boundary_no_args', p.returncode == 2, 2, p.returncode))
    for (name, ok, want, got) in B:
        n += 1
        print('%s %-32s rc=%s (want %s)' % ('PASS' if ok else 'FAIL', name, got, want))
        if not ok:
            fails.append('%s rc=%s want=%s' % (name, got, want))

    print('\n%d/%d PASS' % (n - len(fails), n))
    if fails:
        for f in fails:
            print('FAIL ' + f)
        return 1
    print('AUDIT TEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())