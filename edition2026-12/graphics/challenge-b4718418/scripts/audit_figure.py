#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S03 产物级审计器：从真实 SVG / PNG / PDF 反解，与 figure_info.json 逐项对账。

不信任 result.json 的自述，只信产物字节。八条判据：
  A1 SVG 结构：image 数 = 行×列；每个 image 有 base64 PNG；文字为 <text> 非路径
  A2 位图保真：SVG 内嵌 PNG 解码后与 figure_info 记录的通道显示范围一致
                （逐面板反解 min/max 灰度 → 与声明范围线性映射核对）
  A3 纵横比：每面板 width/height 与样品原图 aspect_ratio 一致（禁非等比拉伸）
  A4 完整视野：内嵌 PNG 的宽高比 == 原图宽高比，且面板缩放为整数倍关系无裁剪
  A5 比例尺：从 SVG <rect> 实测宽度反解 µm，与 scale_bar.length_um 及物理尺寸对账
  A6 PNG 导出：figure.png 尺寸 == figure_info.figure；pHYs == 声明 dpi；非空白
  A7 PDF 结构：对象数/xref/trailer 完整；MediaBox 与 dpi 换算一致；含可编辑文本 Tj
  A8 图稿-记录一致：SVG 页脚文本中的显示范围/像素尺寸/位深与 figure_info 逐字相符

用法：audit_figure.py <输出目录>   退出码 0 全通过 / 1 有失配 / 2 产物缺失
"""
import base64
import json
import math
import os
import re
import struct
import sys
import zlib
import xml.etree.ElementTree as ET

NS = '{http://www.w3.org/2000/svg}'
XLINK = '{http://www.w3.org/1999/xlink}'


def png_decode(blob):
    """解 8bit RGB 无交错 PNG → (w,h,rows[list[bytes]],dpi)。"""
    if not blob.startswith(b'\x89PNG'):
        raise ValueError('非 PNG')
    i = 8
    w = h = None
    ctype = None
    idat = bytearray()
    dpi = None
    while i + 8 <= len(blob):
        ln = struct.unpack('>I', blob[i:i + 4])[0]
        typ = blob[i + 4:i + 8]
        data = blob[i + 8:i + 8 + ln]
        if typ == b'IHDR':
            w, h, depth, ctype, _c, _f, inter = struct.unpack('>IIBBBBB', data)
            if depth != 8 or ctype != 2 or inter != 0:
                raise ValueError('只支持 8bit RGB 无交错（depth=%d ctype=%d inter=%d）'
                                 % (depth, ctype, inter))
        elif typ == b'pHYs':
            x, y, unit = struct.unpack('>IIB', data)
            if unit == 1:
                dpi = (x * 0.0254, y * 0.0254)
        elif typ == b'IDAT':
            idat += data
        elif typ == b'IEND':
            break
        i += 12 + ln
    raw = zlib.decompress(bytes(idat))
    stride = w * 3
    rows = []
    prev = bytearray(stride)
    pos = 0
    for _y in range(h):
        f = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if f == 0:
            pass
        elif f == 1:
            for k in range(3, stride):
                line[k] = (line[k] + line[k - 3]) & 0xFF
        elif f == 2:
            for k in range(stride):
                line[k] = (line[k] + prev[k]) & 0xFF
        elif f == 3:
            for k in range(stride):
                a = line[k - 3] if k >= 3 else 0
                line[k] = (line[k] + ((a + prev[k]) >> 1)) & 0xFF
        elif f == 4:
            for k in range(stride):
                a = line[k - 3] if k >= 3 else 0
                b = prev[k]
                c = prev[k - 3] if k >= 3 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[k] = (line[k] + pr) & 0xFF
        else:
            raise ValueError('未知 PNG filter %d' % f)
        rows.append(bytes(line))
        prev = line
    return w, h, rows, dpi


def rgb_of(rows):
    out = []
    for r in rows:
        for k in range(0, len(r), 3):
            out.append((r[k], r[k + 1], r[k + 2]))
    return out


def hex_rgb(s):
    t = str(s).strip().lstrip('#')
    if len(t) == 3:
        t = ''.join(c * 2 for c in t)
    return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))


def texts_of(root):
    out = []
    for el in root.iter():
        if el.tag == NS + 'text' or el.tag == 'text':
            out.append({'text': ''.join(el.itertext()).strip(),
                        'x': float(el.get('x', 0)), 'y': float(el.get('y', 0)),
                        'anchor': el.get('text-anchor', 'start'),
                        'fill': el.get('fill')})
    return out


def audit(out_dir):
    fails = []
    checks = []

    def ck(cond, tag, msg):
        checks.append(tag)
        if not cond:
            fails.append('%s %s' % (tag, msg))
        return cond

    info_p = os.path.join(out_dir, 'figure_info.json')
    svg_p = os.path.join(out_dir, 'figure.svg')
    png_p = os.path.join(out_dir, 'figure.png')
    pdf_p = os.path.join(out_dir, 'figure.pdf')
    for p in (info_p, svg_p, png_p, pdf_p):
        if not os.path.isfile(p):
            return ['产物缺失：%s' % os.path.basename(p)], ['A0']
    with open(info_p, encoding='utf-8') as fh:
        info = json.load(fh)
    with open(svg_p, encoding='utf-8') as fh:
        svg_txt = fh.read()
    root = ET.fromstring(svg_txt)
    txts = texts_of(root)
    alltext = ' | '.join(t['text'] for t in txts)
    images = [el for el in root.iter() if el.tag in (NS + 'image', 'image')]
    rects = [el for el in root.iter() if el.tag in (NS + 'rect', 'rect')]
    fig = info['figure']
    samples = info['samples']
    n_rows, n_cols = fig['rows'], fig['cols']

    # ---- A1 SVG 结构
    ck(len(images) == n_rows * n_cols, 'A1',
       'SVG image 数 %d != 行×列 %d' % (len(images), n_rows * n_cols))
    ck(len(txts) >= n_cols + n_rows, 'A1',
       'SVG 可编辑文本数 %d 少于列标题+行标题 %d' % (len(txts), n_cols + n_rows))
    ck('<path' not in svg_txt or 'd=' not in svg_txt, 'A1',
       'SVG 出现 path（文字应为可编辑 text，不得转曲）')
    panels = []
    for el in images:
        href = el.get(XLINK + 'href') or el.get('href') or ''
        if not href.startswith('data:image/png;base64,'):
            fails.append('A1 image 非 base64 PNG 内嵌（显微图像必须保留位图）')
            continue
        blob = base64.b64decode(href.split(',', 1)[1])
        w, h, rows, _dpi = png_decode(blob)
        panels.append({'x': float(el.get('x')), 'y': float(el.get('y')),
                       'w': float(el.get('width')), 'h': float(el.get('height')),
                       'iw': w, 'ih': h, 'rgb': rgb_of(rows)})
    ck(len(panels) == len(images), 'A1', '有 image 无法解码')

    # ---- A3/A4 纵横比与完整视野（按 x,y 排序复原行列）
    panels.sort(key=lambda p: (round(p['y'], 3), round(p['x'], 3)))
    for idx, p in enumerate(panels):
        ri = idx // n_cols
        if ri >= len(samples):
            break
        s = samples[ri]
        ar_img = s['width_px'] / float(s['height_px'])
        ar_panel = p['w'] / p['h']
        ck(abs(ar_panel - ar_img) <= 0.02, 'A3',
           '面板%d(%s) 纵横比 %.4f 与原图 %.4f 不符（非等比拉伸）'
           % (idx, s['name'], ar_panel, ar_img))
        ar_embed = p['iw'] / float(p['ih'])
        ck(abs(ar_embed - ar_img) <= 1e-6, 'A4',
           '面板%d 内嵌位图纵横比 %.6f 与原图 %.6f 不符（视野被裁剪）'
           % (idx, ar_embed, ar_img))
        # 放大判据：原图小于版面格子时允许**整数倍最近邻块复制**（不产生新灰度值，
        # 不伪造细节）；只有非整数倍或出现原图不存在的灰度值才判插值伪造。
        # v4 教训：原来一律禁止放大，导致真实小尺寸显微图（128x96）正例被误报 FAIL。
        if p['iw'] > s['width_px'] or p['ih'] > s['height_px']:
            fx = p['iw'] / float(s['width_px'])
            fy = p['ih'] / float(s['height_px'])
            integral = (abs(fx - round(fx)) < 1e-9
                        and abs(fy - round(fy)) < 1e-9
                        and abs(fx - fy) < 1e-9 and round(fx) >= 2)
            ck(integral, 'A4',
               '面板%d 内嵌位图 %dx%d 相对原图 %dx%d 为非整数倍放大'
               '（疑似插值伪造细节）'
               % (idx, p['iw'], p['ih'], s['width_px'], s['height_px']))
            if integral:
                k = int(round(fx))
                block_ok = True
                for by in range(0, p['ih'], k):
                    for bx in range(0, p['iw'], k):
                        c0 = p['rgb'][by * p['iw'] + bx]
                        for dy in range(min(k, p['ih'] - by)):
                            for dx in range(min(k, p['iw'] - bx)):
                                if p['rgb'][(by + dy) * p['iw'] + bx + dx] != c0:
                                    block_ok = False
                                    break
                            if not block_ok:
                                break
                        if not block_ok:
                            break
                    if not block_ok:
                        break
                ck(block_ok, 'A4',
                   '面板%d 放大 %dx 但块内像素不一致（插值伪造细节，非最近邻复制）'
                   % (idx, k))
        ck(abs(p['w'] - s['panel_width_px']) < 1.5
           and abs(p['h'] - s['panel_height_px']) < 1.5, 'A3',
           '面板%d SVG 尺寸 %gx%g 与记录 %sx%s 不符'
           % (idx, p['w'], p['h'], s['panel_width_px'], s['panel_height_px']))

    # ---- A2 位图保真：逐面板反解灰度范围
    # 面板列序 = 通道序 + Merge。用通道色反解 t = 通道值 / 255。
    col_titles = []
    for t in txts:
        if t['anchor'] == 'middle' and t['y'] < min(p['y'] for p in panels):
            col_titles.append(t)
    col_titles.sort(key=lambda t: t['x'])
    chan_names = [t['text'] for t in col_titles]
    ck(len(chan_names) == n_cols, 'A2',
       '列标题数 %d != 列数 %d' % (len(chan_names), n_cols))
    for idx, p in enumerate(panels):
        ri, ci = idx // n_cols, idx % n_cols
        if ri >= len(samples) or ci >= len(chan_names):
            continue
        nm = chan_names[ci]
        s = samples[ri]
        if nm == 'Merge':
            # Merge 应为各通道加性合成：逐像素等于各通道面板之和（截断 255）
            layers = []
            for cj in range(len(s['channel_order_effective'])):
                q = panels[ri * n_cols + cj]
                if (q['iw'], q['ih']) == (p['iw'], p['ih']):
                    layers.append(q['rgb'])
            if ck(len(layers) >= 2, 'A2', 'Merge 面板缺少可叠加的通道层'):
                bad = 0
                for k in range(len(p['rgb'])):
                    exp = tuple(min(255, sum(l[k][c] for l in layers)) for c in range(3))
                    if p['rgb'][k] != exp:
                        bad += 1
                ck(bad == 0, 'A2', 'Merge 面板 %d 有 %d 像素不等于通道加性合成'
                   % (idx, bad))
            continue
        ch = info['channels'].get(nm)
        if not ck(ch is not None, 'A2', '列标题 %s 不在 figure_info.channels' % nm):
            continue
        col = hex_rgb(ch['color'])
        lo, hi = ch['display_min'], ch['display_max']
        # 反解：取该通道非零分量的最大值 → t_max；与实测 max 映射值比对
        dom = max(range(3), key=lambda c: col[c])
        if col[dom] == 0:
            continue
        vals = [px[dom] for px in p['rgb']]
        tmax = max(vals)
        meas = s['per_channel_measured'].get(nm)
        if not meas:
            fails.append('A2 样品 %s 无通道 %s 实测记录' % (s['name'], nm))
            continue
        raw_max = max(r['max'] for r in meas)
        raw_min = min(r['min'] for r in meas)
        span = hi - lo
        exp_tmax = max(0.0, min(255.0, (raw_max - lo) * 255.0 / span)) if span > 0 else 0
        exp_col_max = exp_tmax * col[dom] / 255.0
        ck(abs(tmax - exp_col_max) <= 2.0, 'A2',
           '面板%d(%s/%s) 通道峰值 %d 与按声明范围映射的 %.2f 不符'
           '（范围[%g,%g] 实测max=%g 色%s）'
           % (idx, s['name'], nm, tmax, exp_col_max, lo, hi, raw_max, ch['color']))
        # 谷值侧：max-pool 降采样按亮度选点，源最小值可能被跳过，
        # 故实测谷值只应 **不低于** 映射下界（可抬升，不可压低）。
        # 若低于下界，说明用了错误的显示范围（如各自拉伸）或造了暗值。
        exp_tmin = max(0.0, min(255.0, (raw_min - lo) * 255.0 / span)) if span > 0 else 0
        tmin = min(vals)
        exp_col_min = exp_tmin * col[dom] / 255.0
        ck(tmin >= exp_col_min - 2.0, 'A2',
           '面板%d(%s/%s) 通道谷值 %d 低于按声明范围映射的下界 %.2f'
           '（范围[%g,%g] 实测min=%g）：疑似各样品独立拉伸或造值'
           % (idx, s['name'], nm, tmin, exp_col_min, lo, hi, raw_min))
        # 上界不得超出映射上限（防造亮值）
        ck(tmax <= exp_col_max + 2.0, 'A2',
           '面板%d(%s/%s) 通道峰值 %d 超出映射上限 %.2f（造亮值）'
           % (idx, s['name'], nm, tmax, exp_col_max))

    # ---- A2b 跨样品同标尺强判据（峰值判据的补强）
    # 若各样品各自拉伸到满量程，则每个样品该通道峰值都会 ≈ 通道色满值；
    # 只有当样品实测 max 确实等于并集 max 时才允许如此。
    for nm, ch in sorted(info['channels'].items()):
        col = hex_rgb(ch['color'])
        dom = max(range(3), key=lambda c: col[c])
        if col[dom] == 0:
            continue
        lo, hi = ch['display_min'], ch['display_max']
        span = hi - lo
        if span <= 0:
            continue
        ci = chan_names.index(nm) if nm in chan_names else None
        if ci is None:
            continue
        for ri, s in enumerate(samples):
            meas = s['per_channel_measured'].get(nm)
            if not meas:
                continue
            raw_max = max(r['max'] for r in meas)
            p = panels[ri * n_cols + ci]
            got = max(px[dom] for px in p['rgb'])
            # 该样品自身实测峰值经**统一范围**映射后的应得值
            want = max(0.0, min(255.0, (raw_max - lo) * 255.0 / span)) * col[dom] / 255.0
            # 若被独立拉伸，got 会接近 col[dom] 而 want 明显更小 → 判失配
            ck(abs(got - want) <= 2.5, 'A2b',
               '通道 %s 样品 %s 峰值 %d 与统一范围应得 %.2f 不符'
               '（实测max=%g，统一范围[%g,%g]）：疑似 per-sample 独立拉伸'
               % (nm, s['name'], got, want, raw_max, lo, hi))

    # ---- A5 比例尺：从 SVG rect 实测宽度反解 µm
    bar_rects = [r for r in rects
                 if float(r.get('width', 0)) < float(root.get('width'))
                 and float(r.get('height', 0)) <= 20
                 and float(r.get('y', 0)) > 0]
    n_expected_bars = sum(1 for s in samples
                          if s['scale_bar'].get('length_px_panel')
                          and s['scale_bar'].get('status') not in
                          ('blocked_no_physical_size', 'invalid_length',
                           'exceeds_field_of_view'))
    ck(len(bar_rects) >= n_expected_bars, 'A5',
       'SVG 比例尺 rect 数 %d 少于应绘制数 %d' % (len(bar_rects), n_expected_bars))
    for s in samples:
        sb = s['scale_bar']
        if not sb.get('length_px_panel') or sb.get('status') in (
                'blocked_no_physical_size', 'invalid_length', 'exceeds_field_of_view'):
            continue
        phys = s['physical_size_x_um']
        want_panel = sb['length_px_panel']
        # 必须按**位置**把 rect 绑定到该样品的面板，不能"找宽度最接近的"——
        # 后者在某个标尺被改错时会匹配到别的样品的正确标尺，从而放行篡改。
        ri = samples.index(s)
        own = [p for idx2, p in enumerate(panels) if idx2 // n_cols == ri]
        cands = []
        for r in bar_rects:
            rx, ry = float(r.get('x')), float(r.get('y'))
            for p in own:
                if p['x'] - 0.5 <= rx <= p['x'] + p['w'] + 0.5 \
                        and p['y'] - 0.5 <= ry <= p['y'] + p['h'] + 0.5:
                    cands.append(r)
                    break
        if not ck(len(cands) >= 1, 'A5',
                  '样品 %s 各面板内找不到比例尺 rect' % s['name']):
            continue
        # 该样品每个面板的标尺都必须正确（逐个核对，不做"择一最优"）
        bad_w = []
        for r in cands:
            gw = float(r.get('width'))
            if abs(gw - want_panel) > 1.0:
                bad_w.append(gw)
        ck(not bad_w, 'A5',
           '样品 %s 有 %d 个比例尺 SVG 宽 %s 与记录面板长 %.3f 不符'
           % (s['name'], len(bad_w), bad_w, want_panel))
        ck(len(cands) == len(own), 'A5',
           '样品 %s 标尺数 %d 少于面板数 %d' % (s['name'], len(cands), len(own)))
        best = cands[0]
        got_w = float(best.get('width'))
        ck(abs(got_w - want_panel) <= 1.0, 'A5',
           '样品 %s 比例尺 SVG 宽 %g 与记录面板长 %.3f 不符'
           % (s['name'], got_w, want_panel))
        # 反解物理长度：rect 宽 / 面板宽 * 原图宽 * 物理像素尺寸
        back_um = got_w / s['panel_width_px'] * s['width_px'] * phys
        ck(abs(back_um - sb['length_um']) <= max(0.35, sb['length_um'] * 0.03), 'A5',
           '样品 %s 比例尺反解 %.3f µm 与标称 %g µm 不符（phys=%g）'
           % (s['name'], back_um, sb['length_um'], phys))
        # 标签文本必须存在且数值相符
        lab = [t for t in txts if re.match(r'^%g\s*um$' % sb['length_um'], t['text'])]
        ck(bool(lab), 'A5', '样品 %s 缺 %g um 比例尺标签文本' % (s['name'], sb['length_um']))

    # ---- A6 PNG 导出
    with open(png_p, 'rb') as fh:
        blob = fh.read()
    pw, ph, prows, pdpi = png_decode(blob)
    ck(pw == fig['width_px'] and ph == fig['height_px'], 'A6',
       'figure.png 尺寸 %dx%d 与记录 %dx%d 不符'
       % (pw, ph, fig['width_px'], fig['height_px']))
    ck(pdpi is not None, 'A6', 'figure.png 缺 pHYs（无法证明 dpi）')
    if pdpi:
        ck(abs(pdpi[0] - fig['dpi']) < 0.05 and abs(pdpi[1] - fig['dpi']) < 0.05, 'A6',
           'figure.png pHYs dpi %s 与记录 %d 不符' % (pdpi, fig['dpi']))
    prgb = rgb_of(prows)
    nonbg = sum(1 for px in prgb if px != (0, 0, 0))
    ck(nonbg > len(prgb) * 0.02, 'A6',
       'figure.png 非背景像素仅 %d/%d（疑似空白图）' % (nonbg, len(prgb)))
    # PNG 与 SVG 面板像素一致性（同位置采样）。
    # 比例尺在最终 PNG 稿上叠加、不烧进内嵌位图，故采样须避开标尺矩形，
    # 否则会把"正确的矢量叠加"误判为像素不一致。
    bar_zones = []
    for r in bar_rects:
        bar_zones.append((float(r.get('x')), float(r.get('y')),
                          float(r.get('width')), float(r.get('height'))))
    mism = 0
    for p in panels:
        x0, y0 = int(round(p['x'])), int(round(p['y']))
        for yy in range(0, p['ih'], max(1, p['ih'] // 8)):
            for xx in range(0, p['iw'], max(1, p['iw'] // 8)):
                gy, gx = y0 + yy, x0 + xx
                if gy >= ph or gx >= pw:
                    continue
                if any(bx - 1 <= gx <= bx + bw + 1 and by - 1 <= gy <= by + bh + 1
                       for bx, by, bw, bh in bar_zones):
                    continue
                if prgb[gy * pw + gx] != p['rgb'][yy * p['iw'] + xx]:
                    mism += 1
    ck(mism == 0, 'A6', 'figure.png 与 SVG 内嵌位图有 %d 处采样像素不一致' % mism)
    # 标尺必须真的出现在最终 PNG 上（不能只存在于 SVG）
    for bx, by, bw, bh in bar_zones:
        ix, iy = int(round(bx + bw / 2)), int(round(by + bh / 2))
        if 0 <= iy < ph and 0 <= ix < pw:
            ck(prgb[iy * pw + ix] != (0, 0, 0), 'A6',
               '最终 PNG 在标尺位置 (%d,%d) 仍为背景色（标尺未合成到导出位图）' % (ix, iy))

    # ---- A7 PDF 结构
    with open(pdf_p, 'rb') as fh:
        pdf = fh.read()
    ck(pdf.startswith(b'%PDF-'), 'A7', 'PDF 头缺失')
    ck(b'%%EOF' in pdf[-32:], 'A7', 'PDF 缺 %%EOF')
    ck(b'/Type /Catalog' in pdf and b'/Type /Pages' in pdf and b'/Type /Page ' in pdf,
       'A7', 'PDF 缺 Catalog/Pages/Page 对象')
    ck(b'startxref' in pdf and b'trailer' in pdf, 'A7', 'PDF 缺 xref/trailer')
    m = re.search(rb'/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]', pdf)
    if ck(m is not None, 'A7', 'PDF 缺 MediaBox'):
        mw, mh = float(m.group(1)), float(m.group(2))
        ew = fig['width_px'] * 72.0 / fig['dpi']
        eh = fig['height_px'] * 72.0 / fig['dpi']
        ck(abs(mw - ew) < 0.05 and abs(mh - eh) < 0.05, 'A7',
           'PDF MediaBox %.3fx%.3f 与按 dpi 换算的 %.3fx%.3f 不符' % (mw, mh, ew, eh))
        ck(abs(mw - fig['width_pt']) < 0.05, 'A7',
           'PDF MediaBox 宽 %.3f 与 figure_info.width_pt %.3f 不符' % (mw, fig['width_pt']))
    n_img = len(re.findall(rb'/Subtype /Image', pdf))
    ck(n_img == n_rows * n_cols, 'A7',
       'PDF 位图 XObject 数 %d != 面板数 %d' % (n_img, n_rows * n_cols))
    # 文本在 FlateDecode 内容流内，必须先解压再统计（直接搜原始字节会漏判）
    streams = []
    for sm in re.finditer(rb'<< /Length (\d+) /Filter /FlateDecode >>\s*stream\r?\n', pdf):
        ln = int(sm.group(1))
        st = sm.end()
        try:
            streams.append(zlib.decompress(pdf[st:st + ln]))
        except zlib.error:
            continue
    content = b'\n'.join(s for s in streams if b'Tj' in s or b' re f' in s)
    n_tj = len(re.findall(rb'\) Tj', content))
    ck(n_tj >= n_cols + n_rows, 'A7',
       'PDF 可编辑文本 Tj 数 %d 少于标题数 %d（文字被转成图形）' % (n_tj, n_cols + n_rows))
    ck(b'/BaseFont /Helvetica' in pdf and b'/Font' in pdf, 'A7',
       'PDF 缺字体资源（文本无法可编辑呈现）')
    # xref 偏移真实性抽查
    xm = re.search(rb'startxref\s+(\d+)', pdf)
    if ck(xm is not None, 'A7', 'PDF 缺 startxref 值'):
        xoff = int(xm.group(1))
        ck(pdf[xoff:xoff + 4] == b'xref', 'A7',
           'PDF startxref 偏移 %d 处不是 xref' % xoff)

    # ---- A8 图稿-记录一致（精确解析，不用全文子串搜）
    # 页脚可能换行：以 'display range' 起首行，其后不含 'pixel=' 的续行同属范围声明
    dr = []
    for i, t in enumerate(txts):
        if t['text'].startswith('display range'):
            dr.append(t['text'])
            for u in txts[i + 1:]:
                if 'pixel=' in u['text'] or u['text'].startswith('display range'):
                    break
                dr.append(u['text'])
            break
    if ck(bool(dr), 'A8', 'SVG 页脚缺显示范围声明文本'):
        joined = ' '.join(dr)
        declared = dict((m.group(1), (float(m.group(2)), float(m.group(3))))
                        for m in re.finditer(r'([A-Za-z0-9_\-]+) \[([-\d.eE+]+), '
                                             r'([-\d.eE+]+)\]', joined))
        ck(set(declared) == set(info['channels']), 'A8',
           'SVG 声明通道集合 %s 与记录 %s 不符'
           % (sorted(declared), sorted(info['channels'])))
        for nm, (lo, hi) in sorted(declared.items()):
            ch = info['channels'].get(nm)
            if ch:
                ck(abs(lo - ch['display_min']) < 1e-9
                   and abs(hi - ch['display_max']) < 1e-9, 'A8',
                   '通道 %s SVG 范围 [%g,%g] 与记录 [%g,%g] 不符'
                   % (nm, lo, hi, ch['display_min'], ch['display_max']))
    px_lines = [t for t in txts if 'pixel=' in t['text']]
    n_phys = sum(1 for s in samples if s['physical_size_x_um'])
    if n_phys:
        if ck(bool(px_lines), 'A8', 'SVG 缺像素尺寸/位深声明文本'):
            # 按 ';' 切分逐段精确解析（样品名可能含空格，贪婪正则会跨段吞并）
            decl = {}
            for seg in ';'.join(t['text'] for t in px_lines).split(';'):
                sm = re.match(r'^\s*(.+?)\s+pixel=([\d.eE+\-]+)\s+um\s+bits=([\d/]+)\s*$',
                              seg)
                if sm:
                    decl[sm.group(1)] = (float(sm.group(2)), sm.group(3))
            for s in samples:
                if not s['physical_size_x_um']:
                    continue
                got = decl.get(s['name'])
                if not ck(got is not None, 'A8',
                          'SVG 未声明样品 %s 的像素尺寸' % s['name']):
                    continue
                ck(abs(got[0] - s['physical_size_x_um']) < 1e-9, 'A8',
                   '样品 %s SVG 像素尺寸 %g 与记录 %g 不符'
                   % (s['name'], got[0], s['physical_size_x_um']))
                want_bits = '/'.join(str(b) for b in s['bits_measured'])
                ck(got[1] == want_bits, 'A8',
                   '样品 %s SVG 位深 %s 与实测 %s 不符' % (s['name'], got[1], want_bits))
    # 通道顺序标题必须与生效顺序一致（不得沿用被纠正前的声明顺序）
    eff = samples[0]['channel_order_effective'] if samples else []
    want_titles = list(eff) + (['Merge'] if fig['include_merge'] else [])
    ck(chan_names == want_titles, 'A8',
       'SVG 列标题 %s 与生效通道顺序 %s 不符' % (chan_names, want_titles))
    # 行标题必须与样品名一致
    row_txts = [t['text'] for t in txts if t['anchor'] == 'end'
                and not re.match(r'^[\d.]+ um$', t['text'])]
    for s in samples:
        ck(s['name'] in row_txts, 'A8', 'SVG 缺样品行标题 %s' % s['name'])

    # ---- A9 文本不越界（含估算字宽；窄画布上长页脚必须已换行）
    cw = float(root.get('width'))
    chh = float(root.get('height'))
    for t in txts:
        fs = 10.0
        m = re.search(r'font-size="([\d.]+)"', ET.tostring(
            next((e for e in root.iter()
                  if e.tag in (NS + 'text', 'text')
                  and ''.join(e.itertext()).strip() == t['text']),
                 ET.Element('x'))).decode('utf-8', 'replace'))
        if m:
            fs = float(m.group(1))
        est = len(t['text']) * fs * 0.60
        if t['anchor'] == 'end':
            x0, x1 = t['x'] - est, t['x']
        elif t['anchor'] == 'middle':
            x0, x1 = t['x'] - est / 2, t['x'] + est / 2
        else:
            x0, x1 = t['x'], t['x'] + est
        ck(x0 >= -1 and x1 <= cw + 1, 'A9',
           '文本 "%s" 估算横向范围 [%.1f, %.1f] 超出画布宽 %g'
           % (t['text'][:50], x0, x1, cw))
        ck(0 <= t['y'] <= chh, 'A9',
           '文本 "%s" y=%g 超出画布高 %g' % (t['text'][:40], t['y'], chh))

    return fails, checks


def main():
    if len(sys.argv) < 2:
        print('用法：audit_figure.py <输出目录>')
        return 2
    out_dir = sys.argv[1]
    fails, checks = audit(out_dir)
    uniq = sorted(set(checks))
    # 审计报告落盘 + 写进 result.json.verification（平台统一约定）
    import json as _json
    rep = {'source': 'audit_figure', 'passed': len(checks) - len(fails),
           'total': len(checks), 'failed': len(fails),
           'fails': fails[:50], 'checks': uniq,
           'all_pass': not fails}
    with open(os.path.join(out_dir, 'audit_report.json'), 'w',
              encoding='utf-8') as fh:
        _json.dump(rep, fh, ensure_ascii=False, indent=1, sort_keys=True)
    rp = os.path.join(out_dir, 'result.json')
    if os.path.isfile(rp):
        try:
            with open(rp, encoding='utf-8') as fh:
                res = _json.load(fh)
            res['verification'] = {'audit_report': 'audit_report.json',
                                   'passed': rep['passed'], 'total': rep['total'],
                                   'failed': rep['failed'], 'all_pass': rep['all_pass']}
            with open(rp, 'w', encoding='utf-8') as fh:
                _json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)
        except (OSError, ValueError):
            pass
    if fails:
        print('AUDIT FAIL %d (checks %s)' % (len(fails), ','.join(uniq)))
        for f in fails[:30]:
            print('  -', f)
        return 1
    print('AUDIT PASS (%s)' % ','.join(uniq))
    return 0


if __name__ == '__main__':
    sys.exit(main())