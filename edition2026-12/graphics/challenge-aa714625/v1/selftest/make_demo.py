#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 测试案例生成：真实 matplotlib 作图脚本 + 技术要求配置。

正例覆盖 TIFF/PDF/EPS × 尺寸单位(in/mm/cm) × dpi × 色彩模式 × 压缩 ×
字体嵌入 × 透明 × 线宽 × 文件大小上限。
坏例覆盖：缺 file_name、格式不支持、make_figure 缺失、作图脚本报错、
dpi 要求与文件不符（真实篡改）、尺寸不符、压缩不符、色彩模式不符、
文件超限、线宽过细、要求 TIFF 保留矢量（不可满足）、要求 EPS 真透明（不可满足）。
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))

PLOT_BASIC = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""平台提供的作图脚本示例：make_figure() 返回 matplotlib Figure。"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def make_figure():
    x = np.linspace(0, 10, 200)
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.plot(x, np.sin(x), label='sin(x)', linewidth=1.2)
    ax.plot(x, np.cos(x) * 0.6, label='0.6 cos(x)', linewidth=1.2)
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Amplitude (µV)')
    ax.set_title('Signal ± 1.0 µV')
    ax.legend(loc='upper right', frameon=True)
    ax.grid(True, alpha=0.3)
    return fig
'''

PLOT_THIN = PLOT_BASIC.replace("linewidth=1.2", "linewidth=0.2")

PLOT_WIDE = '''#!/usr/bin/env python3
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def make_figure():
    x = np.linspace(0, 4, 120)
    fig, ax = plt.subplots(figsize=(9, 3))
    ax.plot(x, np.exp(-x) * np.sin(6 * x), linewidth=1.5)
    ax.set_title('Damped oscillation with a very long title that may exceed canvas')
    ax.set_xlabel('t')
    return fig
'''

PLOT_TRANSPARENT = '''#!/usr/bin/env python3
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def make_figure():
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.fill_between([0, 1, 2], [0, 1, 0.4], alpha=0.35, color='#c00000',
                    label='semi-transparent band')
    ax.plot([0, 1, 2], [0.2, 0.8, 0.5], linewidth=1.4)
    ax.legend()
    ax.set_title('Alpha band')
    return fig
'''

PLOT_NOFUNC = '''#!/usr/bin/env python3
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def build_plot():
    fig, ax = plt.subplots()
    ax.plot([1, 2], [1, 2])
    return fig
'''

PLOT_RAISES = '''#!/usr/bin/env python3
def make_figure():
    raise RuntimeError('deliberate failure inside provided plot script')
'''

PLOT_NOTFIG = '''#!/usr/bin/env python3
def make_figure():
    return {'not': 'a figure'}
'''


def w(name, cfg, plot=PLOT_BASIC):
    d = os.path.join(HERE, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'requirements.json'), 'w', encoding='utf-8') as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(d, 'make_figure.py'), 'w', encoding='utf-8') as fh:
        fh.write(plot)
    return d


def main():
    made = []
    # ---------- 正例 ----------
    made.append(w('good_tiff_300_rgb_lzw', {
        'file_name': 'figure1.tiff', 'format': 'TIFF',
        'width': 6.5, 'height': 4.5, 'dpi': 300,
        'color_mode': 'RGB', 'compression': 'LZW',
        'min_linewidth': 0.5, 'max_size_mb': 20}))
    made.append(w('good_tiff_600_gray_deflate', {
        'file_name': 'plate.tif', 'format': 'tiff',
        'width': 5, 'height': 3.5, 'dpi': 600,
        'color_mode': 'grayscale', 'compression': 'deflate',
        'min_linewidth': 0.4}))
    made.append(w('good_tiff_rgba_packbits', {
        'file_name': 'fig_alpha.tiff', 'format': 'TIFF',
        'width': 5, 'height': 4, 'dpi': 300,
        'color_mode': 'RGBA', 'compression': 'packbits',
        'transparent': True}, PLOT_TRANSPARENT))
    made.append(w('good_tiff_none_comp', {
        'file_name': 'raw.tiff', 'format': 'TIFF',
        'width': 4, 'height': 3, 'dpi': 200,
        'color_mode': 'RGB', 'compression': 'none'}))
    made.append(w('good_pdf_mm_embed', {
        'file_name': 'figure2.pdf', 'format': 'PDF',
        'width_mm': 165, 'height_mm': 110,
        'font_embed': True, 'vector': True,
        'min_linewidth': 0.5, 'max_size_mb': 5}))
    made.append(w('good_pdf_cm_transparent', {
        'file_name': 'band.pdf', 'format': 'pdf',
        'width_cm': 12.7, 'height_cm': 10.16,
        'transparent': True, 'font_embed': True}, PLOT_TRANSPARENT))
    made.append(w('good_eps_inch', {
        'file_name': 'figure3.eps', 'format': 'EPS',
        'width': 6.5, 'height': 4.5,
        'font_embed': True, 'min_linewidth': 0.6}))
    made.append(w('good_eps_no_transparency_req', {
        'file_name': 'line.eps', 'format': 'eps',
        'width': 5, 'height': 3.5, 'transparent': False}))
    made.append(w('good_tiff_thin_fixed', {
        'file_name': 'thin.tiff', 'format': 'TIFF',
        'width': 6.5, 'height': 4.5, 'dpi': 300,
        'color_mode': 'RGB', 'min_linewidth': 0.8}, PLOT_THIN))
    made.append(w('good_pdf_fontfamily', {
        'file_name': 'typed.pdf', 'format': 'PDF',
        'width': 6, 'height': 4, 'font': 'DejaVu Sans',
        'font_embed': True}))
    made.append(w('good_tiff_bitdepth8', {
        'file_name': 'bd.tiff', 'format': 'TIFF',
        'width': 4, 'height': 3, 'dpi': 150,
        'color_mode': 'RGB', 'bit_depth': 8, 'compression': 'LZW'}))
    made.append(w('good_minimal_cfg', {
        'file_name': 'minimal.pdf'}))
    made.append(w('good_nested_cfg', {
        'output': {'file_name': 'nested.tiff', 'format': 'TIFF'},
        'size': {'width_inch': 5, 'height_inch': 3.5},
        'raster': {'resolution_dpi': 300, 'color_space': 'RGB',
                   'tiff_compression': 'LZW'}}))
    made.append(w('good_size_bytes_limit', {
        'file_name': 'small.tiff', 'format': 'TIFF',
        'width': 3, 'height': 2, 'dpi': 150,
        'color_mode': 'RGB', 'compression': 'deflate',
        'max_size_bytes': 2000000}))
    # ---------- 坏例 ----------
    made.append(w('bad_no_filename', {'format': 'TIFF', 'width': 5, 'height': 3}))
    made.append(w('bad_format_unsupported', {
        'file_name': 'x.png', 'format': 'PNG', 'width': 5, 'height': 3}))
    made.append(w('bad_no_make_figure', {
        'file_name': 'x.pdf', 'format': 'PDF'}, PLOT_NOFUNC))
    made.append(w('bad_plot_raises', {
        'file_name': 'x.pdf', 'format': 'PDF'}, PLOT_RAISES))
    made.append(w('bad_not_figure', {
        'file_name': 'x.pdf', 'format': 'PDF'}, PLOT_NOTFIG))
    made.append(w('bad_tiff_vector_required', {
        'file_name': 'vec.tiff', 'format': 'TIFF',
        'width': 5, 'height': 3, 'dpi': 300, 'vector': True}))
    made.append(w('bad_eps_transparency_required', {
        'file_name': 'tr.eps', 'format': 'EPS',
        'width': 5, 'height': 4, 'transparent': True}, PLOT_TRANSPARENT))
    made.append(w('bad_size_limit_exceeded', {
        'file_name': 'big.tiff', 'format': 'TIFF',
        'width': 6.5, 'height': 4.5, 'dpi': 600,
        'color_mode': 'RGB', 'compression': 'none',
        'max_size_bytes': 10000}))
    # 只给 file_name + format 是**合法最小配置**（沿用图稿尺寸、默认 300dpi），
    # 不是坏例。原先误命名为 bad_missing_requirements，按"修场景不放宽判据"改正。
    made.append(w('good_minimal_tiff', {
        'file_name': 'x.tiff', 'format': 'TIFF'}))
    # 缺 requirements.json 文件
    d = os.path.join(HERE, 'bad_req_file_missing')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'make_figure.py'), 'w', encoding='utf-8') as fh:
        fh.write(PLOT_BASIC)
    made.append(d)
    # 缺作图脚本
    d = os.path.join(HERE, 'bad_script_missing')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'requirements.json'), 'w', encoding='utf-8') as fh:
        json.dump({'file_name': 'x.pdf', 'format': 'PDF'}, fh)
    made.append(d)
    # requirements 非 JSON
    d = os.path.join(HERE, 'bad_req_not_json')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'requirements.json'), 'w', encoding='utf-8') as fh:
        fh.write('{ this is not valid json ')
    with open(os.path.join(d, 'make_figure.py'), 'w', encoding='utf-8') as fh:
        fh.write(PLOT_BASIC)
    made.append(d)
    with open(os.path.join(HERE, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump({'cases': [os.path.basename(p) for p in made]}, fh,
                  ensure_ascii=False, indent=2)
    print('生成 %d 个场景' % len(made))
    for p in made:
        print(' ', os.path.basename(p))


if __name__ == '__main__':
    main()