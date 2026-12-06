#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_real_svg.py — 用 matplotlib 真实导出 SVG 造 XRD 图稿包（交叉验证用）。

为什么需要它：原 demo 的 figure.svg 是手写理想模板（无 style / 无 transform /
无 defs / 无 clip-path / 无 use）。真实平台图稿包的 SVG 由绘图库导出，结构复杂度
远高于手写模板。本脚本用 matplotlib 真实 savefig(format='svg') 产出，覆盖：

  real_none_good / real_none_bad   svg.fonttype='none'（真 <text>，坐标带 transform）
  real_path_good / real_path_bad   svg.fonttype='path'（文字转字形 <use>，无 <text>）
  real_css_good  / real_css_bad    额外注入 <defs><style> CSS 类着色（Illustrator/Inkscape 风格）

bad 包埋与原 demo 同类的 4 类错误（X1 样品名错拼 / X2 峰位标签错 /
X3 PDF 卡片号错 / X4 图例色块与声明色不符），曲线数据 good/bad 完全一致（X6 保护）。
"""
import json
import os
import shutil
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, '..', '..', 'outputs', 'xrd-60bd1981', 'scripts')
sys.path.insert(0, SCRIPTS)
from svg_raster import svg_to_png  # noqa: E402

DATA = {
    'samples': [
        {'name': 'LiFePO4', 'color': '#1f4e79',
         'peaks': [{'two_theta': 20.8, 'hkl': '101'}, {'two_theta': 25.6, 'hkl': '200'},
                   {'two_theta': 29.7, 'hkl': '211'}, {'two_theta': 35.6, 'hkl': '301'},
                   {'two_theta': 36.5, 'hkl': '112'}]},
        {'name': 'FePO4', 'color': '#c00000',
         'peaks': [{'two_theta': 21.5, 'hkl': '110'}, {'two_theta': 26.4, 'hkl': '201'},
                   {'two_theta': 30.2, 'hkl': '211'}, {'two_theta': 34.8, 'hkl': '220'}]},
        {'name': 'LiFePO4-C', 'color': '#2e7d32',
         'peaks': [{'two_theta': 20.9, 'hkl': '101'}, {'two_theta': 25.7, 'hkl': '200'},
                   {'two_theta': 29.8, 'hkl': '211'}, {'two_theta': 35.7, 'hkl': '301'}]},
    ],
    'axes': {'x_min': 15, 'x_max': 45, 'x_step': 5, 'x_label': '2theta (deg)',
             'y_label': 'Intensity (a.u.)'},
    'cards': [{'pdf_number': '40-1499', 'phase': 'LiFePO4',
               'peaks': [{'two_theta': 20.8, 'hkl': '101'}, {'two_theta': 25.6, 'hkl': '200'},
                         {'two_theta': 29.7, 'hkl': '211'}, {'two_theta': 35.6, 'hkl': '301'}]},
              {'pdf_number': '33-0667', 'phase': 'FePO4',
               'peaks': [{'two_theta': 21.5, 'hkl': '110'}, {'two_theta': 26.4, 'hkl': '201'},
                         {'two_theta': 30.2, 'hkl': '211'}]}],
    'layout': {'panels': 2, 'width': 1000, 'height': 500, 'column': 'double'},
}


def lorentz(tt, center, width=0.18):
    return width * width / ((tt - center) ** 2 + width * width)


def build_svg(fonttype, bad, css=False):
    """matplotlib 真实导出双面板 SVG。曲线由 data.json 峰位真实生成。"""
    plt.rcParams['svg.fonttype'] = fonttype
    plt.rcParams['font.family'] = 'DejaVu Sans'
    fig = plt.figure(figsize=(10, 5), dpi=100)
    axL = fig.add_axes([0.07, 0.14, 0.40, 0.74])
    axR = fig.add_axes([0.56, 0.14, 0.40, 0.74])
    ax = DATA['axes']
    tt = np.linspace(ax['x_min'], ax['x_max'], 301)

    for i, sm in enumerate(DATA['samples']):
        inten = sum(lorentz(tt, p['two_theta']) for p in sm['peaks'])
        y = inten + i * 1.25           # 纵向堆叠偏移
        name = sm['name']
        if bad and i == 0:
            name = 'LiFePO3'          # X1 样品名错拼
        axL.plot(tt, y, color=sm['color'], lw=1.5, label=name)
        # 峰位标签（第 4 个峰上方）
        pk = sm['peaks'][3] if len(sm['peaks']) > 3 else sm['peaks'][0]
        label = '%g' % pk['two_theta']
        if bad and i == 0:
            label = '35.9'            # X2 峰位标签错（真值 35.6，容差内唯一可裁定）
        axL.text(pk['two_theta'], i * 1.25 + 1.12, label,
                 ha='center', fontsize=8, color=sm['color'])

    axL.set_xlim(ax['x_min'], ax['x_max'])
    axL.set_xticks(list(range(15, 46, 5)))
    axL.set_xlabel(ax['x_label'])
    axL.set_ylabel(ax['y_label'])
    axL.set_yticks([])
    leg = axL.legend(loc='upper right', fontsize=8, frameon=True)
    if bad:
        # X4 图例色块与声明色不符（FePO4 图例画成橙，声明红）
        from matplotlib.colors import to_rgb
        for lh in leg.legend_handles:
            if abs(to_rgb(lh.get_color())[0] - to_rgb('#c00000')[0]) < 0.02:
                lh.set_color('#ff8c00')

    # 右面板：PDF 卡片对照
    axR.set_xlim(0, 10)
    axR.set_ylim(0, 10)
    axR.set_xticks([])
    axR.set_yticks([])
    axR.set_title('PDF card reference', fontsize=11)
    for ci, card in enumerate(DATA['cards']):
        cy = 8.4 - ci * 4.6
        num = card['pdf_number']
        if bad and ci == 0:
            num = '40-1498'           # X3 卡片号错
        axR.text(0.3, cy, 'PDF#%s (%s)' % (num, card['phase']), fontsize=9, va='center')
        for pi, p in enumerate(card['peaks']):
            px = 1.0 + pi * 2.2
            axR.plot([px, px], [cy - 0.7, cy - 2.4], color='#666666', lw=1)
            axR.text(px, cy - 2.9, '%g' % p['two_theta'], ha='center', fontsize=7)
            axR.text(px, cy - 3.5, p['hkl'], ha='center', fontsize=6, color='#666666')

    import io
    buf = io.StringIO()
    fig.savefig(buf, format='svg')
    plt.close(fig)
    svg = buf.getvalue()
    if css:
        # Illustrator/Inkscape 常见：颜色写在 <defs><style> 的 CSS 类里而非属性
        svg = svg.replace('<defs>', '<defs>\n<style type="text/css">'
                          '.xrd-s0{stroke:#1f4e79;} .xrd-s1{stroke:#c00000;}'
                          '</style>', 1)
    return svg


CONVERTER = '''#!/usr/bin/env python3
"""tools/svg2png.py — 题目约定转换器（演示版：调用 Skill 捆绑光栅化器）。"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'outputs', 'xrd-60bd1981', 'scripts'))
from svg_raster import svg_to_png
ok, info = svg_to_png(sys.argv[1], sys.argv[2])
print('svg2png:', ok, info)
sys.exit(0 if ok else 2)
'''


def make_pkg(name, fonttype, bad, css=False):
    root = os.path.join(HERE, name)
    os.makedirs(os.path.join(root, 'tools'), exist_ok=True)
    with open(os.path.join(root, 'data.json'), 'w', encoding='utf-8') as fh:
        json.dump(DATA, fh, ensure_ascii=False, indent=1, sort_keys=True)
    svg = build_svg(fonttype, bad, css)
    with open(os.path.join(root, 'figure.svg'), 'w', encoding='utf-8') as fh:
        fh.write(svg)
    ok, info = svg_to_png(os.path.join(root, 'figure.svg'), os.path.join(root, 'figure.png'))
    with open(os.path.join(root, 'tools', 'svg2png.py'), 'w', encoding='utf-8') as fh:
        fh.write(CONVERTER)
    ntext = svg.count('<text')
    print('%-18s fonttype=%-5s bad=%-5s svg=%6dB text_tags=%3d raster_ok=%s' %
          (name, fonttype, bad, len(svg), ntext, ok))
    return root


def main():
    cases = [('real_none_good', 'none', False, False),
             ('real_none_bad', 'none', True, False),
             ('real_path_good', 'path', False, False),
             ('real_path_bad', 'path', True, False),
             ('real_css_good', 'none', False, True),
             ('real_css_bad', 'none', True, True)]
    for name, ft, bad, css in cases:
        make_pkg(name, ft, bad, css)


if __name__ == '__main__':
    main()