#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G01 自造演示材料：真实风格系列 SVG（风格故意不一致）+ 素材 + 映射 + 术语。

对应官方四个 case 形态：
  01-01  series_a/b + style.json                （2 图，纯风格统一）
  01-02  series_a/b/c + style.json              （3 图）
  01-03  + assets_map.json + 三个素材 SVG        （素材复用 + 数量）
  01-04  + terms.csv                            （授权术语统一）

为什么手写 SVG 而不用 matplotlib 导出：本题输入就是 SVG，
必须能精确控制「同类对象画法不同、配色不统一、字体不一致」这些真实缺陷，
并且几何坐标已知，便于做逐节点指纹对账。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

STYLE = {
    'palette': {'control': '#1f77b4', 'treated': '#d62728',
                'reference': '#2ca02c', 'axis': '#333333',
                'grid': '#cccccc'},
    'font_family': 'Helvetica',
    'font_size': 12,
    'stroke_width': 1.5,
}


def series_svg(name, palette, font, size, sw, orient='landscape', extra_obj=None):
    """一张真实结构的科研流程图：3 个阶段框 + 箭头 + 标签 + 坐标轴风格底纹。"""
    W, H = (640, 360) if orient == 'landscape' else (360, 640)
    c1, c2, c3 = palette
    L = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<svg xmlns="http://www.w3.org/2000/svg" '
         'xmlns:xlink="http://www.w3.org/1999/xlink" '
         'width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H),
         '<style>.lbl{font-family:%s;font-size:%s;fill:#222222}'
         '.box{stroke-width:%s}</style>' % (font, size, sw),
         '<rect x="0" y="0" width="%d" height="%d" fill="#ffffff"/>' % (W, H)]
    if orient == 'landscape':
        boxes = [(40, 120, 140, 90), (250, 120, 140, 90), (460, 120, 140, 90)]
        arrows = [(180, 165, 250, 165), (390, 165, 460, 165)]
        labels = [(50, 100, 'T065 control'), (260, 100, 'T065 treated'),
                  (470, 100, 'T065 reference')]
    else:
        boxes = [(110, 40, 140, 90), (110, 250, 140, 90), (110, 460, 140, 90)]
        arrows = [(180, 130, 180, 250), (180, 340, 180, 460)]
        labels = [(110, 30, 'T065 control'), (110, 240, 'T065 treated'),
                  (110, 450, 'T065 reference')]
    for i, ((x, y, w, h), col) in enumerate(zip(boxes, (c1, c2, c3))):
        L.append('<rect class="box" id="stage%d" x="%d" y="%d" width="%d" '
                 'height="%d" fill="%s" stroke="#444444" stroke-width="%s"/>'
                 % (i + 1, x, y, w, h, col, sw))
    for (x1, y1, x2, y2) in arrows:
        L.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" '
                 'stroke-width="%s"/>' % (x1, y1, x2, y2, c1, sw))
    for (x, y, t) in labels:
        L.append('<text class="lbl" x="%d" y="%d" font-family="%s" '
                 'font-size="%s">%s</text>' % (x, y, font, size, t))
    L.append('<text class="lbl" x="%d" y="%d" font-family="%s" font-size="%s">'
             'n = 3, mean +/- SD</text>' % (40, H - 20, font, size))
    # 待替换对象（素材场景用）：id 与对象名精确对应
    if extra_obj:
        for i, obj in enumerate(extra_obj):
            x = 60 + i * 180
            L.append('<circle id="%s" data-object="%s" cx="%d" cy="%d" r="16" '
                     'fill="%s" stroke="#333333" stroke-width="%s"/>'
                     % (obj, obj, x, H - 70, c2, sw))
    L.append('</svg>')
    return '\n'.join(L) + '\n'


def asset_svg(kind):
    if kind == 'sample_tube':
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" '
                'viewBox="0 0 32 32">'
                '<rect x="10" y="4" width="12" height="24" rx="5" fill="#7fb3d5" '
                'stroke="#1b4f72" stroke-width="1.2"/>'
                '<rect x="10" y="16" width="12" height="12" rx="4" fill="#1f77b4"/>'
                '</svg>\n')
    if kind == 'incubator':
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" '
                'viewBox="0 0 32 32">'
                '<rect x="3" y="6" width="26" height="22" rx="2" fill="#f5cba7" '
                'stroke="#935116" stroke-width="1.2"/>'
                '<line x1="3" y1="17" x2="29" y2="17" stroke="#935116" '
                'stroke-width="1.2"/>'
                '<circle cx="24" cy="11" r="2" fill="#d62728"/>'
                '</svg>\n')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" '
            'viewBox="0 0 32 32">'
            '<rect x="4" y="8" width="24" height="18" rx="2" fill="#d5d8dc" '
            'stroke="#2c3e50" stroke-width="1.2"/>'
            '<rect x="8" y="12" width="16" height="6" fill="#2ca02c"/>'
            '<circle cx="10" cy="22" r="1.6" fill="#2c3e50"/>'
            '<circle cx="16" cy="22" r="1.6" fill="#2c3e50"/>'
            '</svg>\n')


def write_case(name, files, style=None, contract=None):
    d = os.path.join(ROOT, name)
    os.makedirs(d, exist_ok=True)
    for fn, content in files.items():
        p = os.path.join(d, fn)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f:
            f.write(content)
    sj = style if style is not None else STYLE
    with open(os.path.join(d, 'style.json'), 'w', encoding='utf-8') as f:
        json.dump(sj, f, ensure_ascii=False, indent=1)
    if contract is not None:
        with open(os.path.join(d, 'case.json'), 'w', encoding='utf-8') as f:
            json.dump(contract, f, ensure_ascii=False, indent=1)
    return d


def main():
    made = []
    A = series_svg('a', ('#1f77b4', '#d62728', '#2ca02c'), 'Helvetica', 12, 1.5)
    # b 故意不一致：配色不同、字体不同、字号不同、线宽不同
    B = series_svg('b', ('#3b7dd8', '#e04b3f', '#43a047'), 'Times New Roman', 15, 2.4)
    C = series_svg('c', ('#0f5fa8', '#c0392b', '#27ae60'), 'Arial', 10, 0.8,
                   orient='portrait')

    # 正例 1：两图纯风格统一（对应 01-01）
    made.append(write_case('good_two_figures', {'series_a.svg': A, 'series_b.svg': B}))
    # 正例 2：三图 + 含竖版（对应 01-02，朝向必须各自保留）
    made.append(write_case('good_three_figures',
                           {'series_a.svg': A, 'series_b.svg': B, 'series_c.svg': C}))
    # 正例 3：素材复用 + 数量（对应 01-03）
    objs = ['sample_tube', 'incubator', 'plate_reader']
    A3 = series_svg('a', ('#1f77b4', '#d62728', '#2ca02c'), 'Helvetica', 12, 1.5,
                    extra_obj=objs)
    B3 = series_svg('b', ('#3b7dd8', '#e04b3f', '#43a047'), 'Times New Roman', 15, 2.4,
                    extra_obj=objs)
    amap = {'mappings': [
        {'object': 'sample_tube', 'asset': 'sample_tube.svg', 'count': 1},
        {'object': 'incubator', 'asset': 'incubator.svg', 'count': 1},
        {'object': 'plate_reader', 'asset': 'plate_reader.svg', 'count': 1}]}
    made.append(write_case('good_assets_reuse', {
        'series_a.svg': A3, 'series_b.svg': B3,
        'assets_map.json': json.dumps(amap, ensure_ascii=False, indent=1),
        'sample_tube.svg': asset_svg('sample_tube'),
        'incubator.svg': asset_svg('incubator'),
        'plate_reader.svg': asset_svg('plate_reader')}))
    # 正例 4：术语统一（对应 01-04）
    terms = 'old,new\nT065,TP-065\nmean +/- SD,mean ± SD\n'
    made.append(write_case('good_terms_authorized', {
        'series_a.svg': A, 'series_b.svg': B, 'terms.csv': terms}))
    # 正例 5：调色板用 list 形态 + rgb() 写法
    made.append(write_case('good_palette_list', {
        'series_a.svg': A, 'series_b.svg': B},
        style={'colors': ['rgb(31,119,180)', '#d62728', '#2ca02c', '#333'],
               'font': 'Helvetica', 'strokeWidth': 1.5}))
    # 正例 6：内联 style 属性形态（不是 presentation attribute）
    inline = A.replace('fill="#1f77b4"', 'style="fill:#1f77b4;stroke:#444444"')
    made.append(write_case('good_inline_style', {
        'series_a.svg': inline, 'series_b.svg': B}))
    # 正例 7：显式 case.json 契约（自定义文件名，必须原样落实）
    made.append(write_case('good_custom_contract', {
        'series_a.svg': A, 'series_b.svg': B},
        contract={'case_id': '01-CUSTOM', 'topic_id': 'G01',
                  'output_root': os.path.join(ROOT, 'good_custom_contract', 'out'),
                  'output_contract': {
                      'figures': {'type': 'path_list', 'required': True,
                                  'value': 'figures/'},
                      'style': {'type': 'path', 'required': True,
                                'value': 'style.json'},
                      'assets_map': {'type': 'path', 'required': True,
                                     'value': 'assets_map.json'}}}))
    # 正例 8：映射用 {对象名: 文件名} 简写形态
    A8 = series_svg('a', ('#1f77b4', '#d62728', '#2ca02c'), 'Helvetica', 12, 1.5,
                    extra_obj=['sample_tube'])
    made.append(write_case('good_map_shorthand', {
        'series_a.svg': A8, 'series_b.svg': B,
        'assets_map.json': json.dumps({'sample_tube': 'sample_tube.svg'}),
        'sample_tube.svg': asset_svg('sample_tube')}))

    # 坏例 1：样式无任何规则
    made.append(write_case('bad_style_empty', {'series_a.svg': A, 'series_b.svg': B},
                           style={'note': 'make it look nice'}))
    # 坏例 2：素材文件缺失
    made.append(write_case('bad_asset_missing', {
        'series_a.svg': A3, 'series_b.svg': B3,
        'assets_map.json': json.dumps({'mappings': [
            {'object': 'sample_tube', 'asset': 'no_such.svg', 'count': 1}]})}))
    # 坏例 3：数量不符（要求 3 个，图里只有 1 个）
    made.append(write_case('bad_count_mismatch', {
        'series_a.svg': A3, 'series_b.svg': B3,
        'assets_map.json': json.dumps({'mappings': [
            {'object': 'sample_tube', 'asset': 'sample_tube.svg', 'count': 3}]}),
        'sample_tube.svg': asset_svg('sample_tube')}))
    # 坏例 4：对象不存在
    made.append(write_case('bad_object_not_found', {
        'series_a.svg': A, 'series_b.svg': B,
        'assets_map.json': json.dumps({'mappings': [
            {'object': 'centrifuge', 'asset': 'sample_tube.svg', 'count': 1}]}),
        'sample_tube.svg': asset_svg('sample_tube')}))
    # 坏例 5：无系列图（只有素材）
    made.append(write_case('bad_no_series', {
        'sample_tube.svg': asset_svg('sample_tube')}))
    # 坏例 6：坏 SVG
    made.append(write_case('bad_svg_broken', {
        'series_a.svg': '<svg><rect', 'series_b.svg': B}))

    print('made %d scenarios' % len(made))
    for d in made:
        print('  ' + os.path.basename(d))
    return 0


if __name__ == '__main__':
    sys.exit(main())