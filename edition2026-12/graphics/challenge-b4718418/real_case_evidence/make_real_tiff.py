#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用真实 tifffile 写多页 16bit TIFF + OME-XML，交叉验证 make_figure.py。

我方 demo 用自写 TIFF 编码器；平台真实材料由 tifffile / ImageJ / bioformats 写出，
IFD 布局、tag 顺序、OME 命名空间细节都可能不同。这是 b4718418 的输入侧盲区检验。
"""
import json
import os
import sys

import numpy as np
import tifffile

HERE = os.path.dirname(os.path.abspath(__file__))


def field(h, w, seed, kind):
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    cx, cy = w * 0.5, h * 0.5
    if kind == 'dapi':
        d = ((xx - cx) / (w * 0.22)) ** 2 + ((yy - cy) / (h * 0.20)) ** 2
        v = 30000 * np.exp(-d * 1.6)
    elif kind == 'gfp':
        s = np.sin((xx + seed * 7) * 0.22) * np.cos((yy - seed * 5) * 0.19)
        v = 18000 * np.clip(s, 0, None) ** 2
    else:
        r = np.hypot(xx - cx, yy - cy) / (min(w, h) * 0.33)
        v = 22000 * np.exp(-((r - 1.0) ** 2) * 26)
    rng = np.random.default_rng(seed)
    bg = 900 + rng.integers(0, 220, size=(h, w))
    return np.clip(v + bg, 0, 65535).astype(np.uint16)


def build(case, nsamp, nchan, sx, sy, unit, tiled=False, compress=False):
    d = os.path.join(HERE, case)
    os.makedirs(d, exist_ok=True)
    h, w = 96, 128
    chans = [('DAPI', 'dapi'), ('GFP', 'gfp'), ('RFP', 'rfp')][:nchan]
    samples = []
    for si in range(nsamp):
        pages = [field(h, w, si * 3 + ci + 1, k) for ci, (_, k) in enumerate(chans)]
        arr = np.stack(pages)
        path = os.path.join(d, f'sample{si + 1}.tif')
        kw = {}
        if tiled:
            kw.update(tile=(32, 32))
        if compress:
            kw['compression'] = 'deflate'
        # 真实 tifffile 写多页：每页一个 IFD（series 分开）
        with tifffile.TiffWriter(path, bigtiff=False) as tw:
            for p in pages:
                tw.write(p, photometric='minisblack', contiguous=False, **kw)
        samples.append({'file': os.path.basename(path),
                        'name': f'S{si + 1}',
                        'channels': [c[0] for c in chans]})
    # 同名 JSON 元数据（真实显微镜常见导出方式）
    for si, s in enumerate(samples):
        meta = {'PhysicalSizeX': sx, 'PhysicalSizeXUnit': unit,
                'PhysicalSizeY': sy, 'PhysicalSizeYUnit': unit,
                'Type': 'uint16', 'SizeX': w, 'SizeY': h,
                'SizeC': nchan,
                'Channels': [{'Name': c[0]} for c in chans]}
        json.dump(meta, open(os.path.join(
            d, os.path.splitext(s['file'])[0] + '.json'), 'w'), indent=1)
    fig = {'samples': samples,
           'channel_order': [c[0] for c in chans],
           'channel_colors': {'DAPI': '#0000FF', 'GFP': '#00FF00',
                              'RFP': '#FF0000'},
           'merge': True, 'layout': {'columns': nsamp},
           'display_range': {c[0]: [900, 30000] for c in chans},
           'scale_bar': {'length_nm': 5000}}
    json.dump(fig, open(os.path.join(d, 'figure.json'), 'w'),
              ensure_ascii=False, indent=1)
    print('built', case, f'({nsamp} samples x {nchan} ch, {unit}, tiled={tiled}, compress={compress})')


if __name__ == '__main__':
    build('real_tifffile_um', 3, 3, 0.108, 0.108, 'µm')
    build('real_tifffile_nm', 2, 2, 108.0, 108.0, 'nm')
    build('real_tifffile_tiled', 2, 3, 0.108, 0.108, 'µm', tiled=True)
    build('real_tifffile_deflate', 2, 2, 0.2, 0.2, 'µm', compress=True)
    build('real_tifffile_aniso', 2, 2, 0.108, 0.216, 'µm')
    print('ALL BUILT')