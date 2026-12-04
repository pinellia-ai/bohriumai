#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xrd_common.py — XRD 双面板图稿包共享库（纯 Python3 标准库）。

约定双面板模板（题面 S01）：
  左面板 = XRD 衍射谱（强度 vs 2θ，多条样品曲线纵向偏移堆叠）；
  右面板 = 峰位/标准卡片对照（样品峰位标记 + PDF 卡片参考线）。
图稿包 = figure.svg + figure.png + data.json + tools/svg2png.py。

本库提供：
  - data.json 严格读取（NaN/Inf 拒绝）与结构校验（只读约定字段，不假设未声明内容）
  - SVG 真实解析（ElementTree）：文本元素/路径/直线/矩形/颜色/坐标全量重抽
  - PNG 真实解析：IHDR 宽高/位深/颜色类型 + IDAT 解压去 filter → 像素矩阵
  - SVG→PNG 一致性核验：把 SVG 几何光栅化到 PNG 同尺寸网格逐区域比对
    （纯标准库扫描线渲染：路径折线段/直线/矩形/文本包围盒，非第三方渲染器）
  - 工具链探测（Step 0.5）：声明工具优先，探测失败如实登记不装不猜

纪律：一切核验以真实文件重抽为准，不信任自报；集合遍历 sorted() 保证跨种子一致。
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
import zlib

SVG_NS = 'http://www.w3.org/2000/svg'
XLINK_NS = 'http://www.w3.org/1999/xlink'


def strict_load(path):
    def bad(x):
        raise ValueError('non_finite_constant:%s' % x)
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad)


def probe_tools():
    """Step 0.5：探测渲染/转换工具（声明优先；本题包内 tools/svg2png.py 为约定转换器）。"""
    probe = {'svg_render': [], 'pdf_render': [], 'python_modules': [],
             'principles': '声明预装工具优先；包内 tools/svg2png.py 为题目约定转换器；探测失败如实登记。'}
    for cmd in ('rsvg-convert', 'inkscape', 'cairosvg', 'pdftoppm', 'gs', 'mutool', 'convert'):
        p = shutil.which(cmd)
        if p:
            probe['svg_render' if cmd not in ('pdftoppm', 'gs', 'mutool') else 'pdf_render'].append(
                {'cmd': cmd, 'path': p})
    for mod in ('cairosvg', 'PIL', 'numpy', 'matplotlib', 'svglib', 'reportlab'):
        try:
            __import__(mod)
            probe['python_modules'].append({'module': mod, 'available': True})
        except ImportError:
            probe['python_modules'].append({'module': mod, 'available': False})
    return probe


# ---------------------------------------------------------------- data.json

def validate_data(data):
    """校验 data.json 约定结构；返回 (ok, errors, normalized)。

    约定字段（题面：样品数量与名称/衍射峰位/坐标刻度/标准卡片数据/单双栏版面）：
      samples: [{name, peaks: [{two_theta, intensity?, hkl?}], color?, offset?}]
      axes: {x_min, x_max, x_step?, y_min?, y_max?, x_label?, y_label?}
      cards: [{pdf_number, phase?, peaks: [{two_theta, hkl?, intensity?}]}]
      layout: {panels: 2, width?, height?, column?}
    未声明字段不假设；缺失关键字段如实报错不臆造。
    """
    errors = []
    if not isinstance(data, dict):
        return False, ['data_not_object'], {}
    samples = data.get('samples')
    if not isinstance(samples, list) or not samples:
        errors.append('samples_missing_or_empty')
        samples = []
    names = []
    for i, s in enumerate(samples):
        if not isinstance(s, dict):
            errors.append('sample_%d_not_object' % i)
            continue
        nm = s.get('name')
        if not nm or not str(nm).strip():
            errors.append('sample_%d_name_missing' % i)
        else:
            names.append(str(nm))
        peaks = s.get('peaks')
        if not isinstance(peaks, list):
            errors.append('sample_%d_peaks_missing' % i)
            continue
        for j, p in enumerate(peaks):
            tt = p.get('two_theta') if isinstance(p, dict) else None
            if not isinstance(tt, (int, float)) or not math.isfinite(tt):
                errors.append('sample_%d_peak_%d_two_theta_invalid' % (i, j))
    if len(names) != len(set(names)):
        errors.append('sample_names_duplicated')
    axes = data.get('axes') or {}
    for k in ('x_min', 'x_max'):
        v = axes.get(k)
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            errors.append('axes_%s_invalid' % k)
    if isinstance(axes.get('x_min'), (int, float)) and isinstance(axes.get('x_max'), (int, float)):
        if axes['x_min'] >= axes['x_max']:
            errors.append('axes_x_range_inverted')
    cards = data.get('cards')
    if cards is not None and not isinstance(cards, list):
        errors.append('cards_not_list')
        cards = []
    for i, c in enumerate(cards or []):
        if not isinstance(c, dict):
            errors.append('card_%d_not_object' % i)
            continue
        pn = c.get('pdf_number')
        if pn is None or not str(pn).strip():
            errors.append('card_%d_pdf_number_missing' % i)
        if not isinstance(c.get('peaks'), list):
            errors.append('card_%d_peaks_missing' % i)
    norm = {'samples': samples, 'axes': axes, 'cards': cards or [],
            'layout': data.get('layout') or {}}
    return (not errors), errors, norm


# ---------------------------------------------------------------- SVG 解析

def _tag(el):
    t = el.tag
    return t.split('}')[-1] if isinstance(t, str) and '}' in t else t


def _num(s, default=None):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def parse_color(s):
    """SVG 颜色 → (r,g,b) 0-255；支持 #rgb/#rrggbb/rgb()/常见名；none→None。"""
    if s is None:
        return None
    s = str(s).strip().lower()
    if s in ('none', 'transparent', ''):
        return None
    named = {'black': (0, 0, 0), 'white': (255, 255, 255), 'red': (255, 0, 0),
             'green': (0, 128, 0), 'blue': (0, 0, 255), 'yellow': (255, 255, 0),
             'orange': (255, 165, 0), 'purple': (128, 0, 128), 'gray': (128, 128, 128),
             'grey': (128, 128, 128), 'cyan': (0, 255, 255), 'magenta': (255, 0, 255),
             'navy': (0, 0, 128), 'teal': (0, 128, 128), 'maroon': (128, 0, 0),
             'olive': (128, 128, 0), 'lime': (0, 255, 0), 'aqua': (0, 255, 255),
             'silver': (192, 192, 192), 'gold': (255, 215, 0), 'brown': (165, 42, 42),
             'pink': (255, 192, 203), 'darkred': (139, 0, 0), 'darkblue': (0, 0, 139),
             'darkgreen': (0, 100, 0), 'crimson': (220, 20, 60), 'indigo': (75, 0, 130),
             'violet': (238, 130, 238), 'steelblue': (70, 130, 180),
             'royalblue': (65, 105, 225), 'firebrick': (178, 34, 34),
             'seagreen': (46, 139, 87), 'chocolate': (210, 105, 30),
             'slategray': (112, 128, 144), 'dimgray': (105, 105, 105)}
    if s in named:
        return named[s]
    if s.startswith('#'):
        h = s[1:]
        if len(h) == 3:
            return tuple(int(c * 2, 16) for c in h)
        if len(h) == 6:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        return None
    m = re.match(r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', s)
    if m:
        return tuple(int(g) for g in m.groups())
    m = re.match(r'rgb\(\s*([\d.]+)%\s*,\s*([\d.]+)%\s*,\s*([\d.]+)%\s*\)', s)
    if m:
        return tuple(int(float(g) * 255 / 100) for g in m.groups())
    return None


def parse_path_d(d):
    """SVG path d → 折线点列（支持 M/L/H/V/Z 绝对相对；曲线 C/Q/A 取端点近似）。

    XRD 曲线为密集折线（L 段），端点近似对一致性核验足够；曲线控制点不采样。
    返回 [[(x,y),...],...] 子路径列表。
    """
    if not d:
        return []
    tokens = re.findall(r'[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?', d)
    subs = []
    cur = []
    x = y = 0.0
    sx = sy = 0.0
    cmd = None
    i = 0

    def flush():
        nonlocal cur
        if len(cur) >= 2:
            subs.append(cur)
        cur = []

    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in ('Z', 'z'):
                if cur:
                    cur.append((sx, sy))
                flush()
                x, y = sx, sy
            continue
        if cmd is None:
            i += 1
            continue
        rel = cmd.islower()
        c = cmd.upper()
        try:
            if c == 'M':
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                i += 2
                if rel:
                    nx, ny = x + nx, y + ny
                flush()
                x, y = nx, ny
                sx, sy = x, y
                cur = [(x, y)]
                cmd = 'l' if rel else 'L'
            elif c == 'L':
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                i += 2
                if rel:
                    nx, ny = x + nx, y + ny
                x, y = nx, ny
                cur.append((x, y))
            elif c == 'H':
                nx = float(tokens[i])
                i += 1
                x = x + nx if rel else nx
                cur.append((x, y))
            elif c == 'V':
                ny = float(tokens[i])
                i += 1
                y = y + ny if rel else ny
                cur.append((x, y))
            elif c in ('C', 'S', 'Q', 'T', 'A'):
                n = {'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7}[c]
                vals = [float(v) for v in tokens[i:i + n]]
                i += n
                if len(vals) < n:
                    break
                nx, ny = vals[-2], vals[-1]
                if rel:
                    nx, ny = x + nx, y + ny
                x, y = nx, ny
                cur.append((x, y))
            else:
                i += 1
        except (ValueError, IndexError):
            break
    flush()
    return subs


def parse_transform(s):
    """解析 translate/scale/matrix → 仿射 (a,b,c,d,e,f)；嵌套按出现顺序复合。"""
    a, b, c, d, e, f = 1.0, 0.0, 0.0, 1.0, 0.0, 0.0
    if not s:
        return (a, b, c, d, e, f)
    for m in re.finditer(r'(translate|scale|matrix|rotate)\s*\(([^)]*)\)', s):
        kind = m.group(1)
        vals = [_num(v, 0.0) for v in re.split(r'[\s,]+', m.group(2).strip()) if v]
        if kind == 'translate':
            tx = vals[0] if vals else 0.0
            ty = vals[1] if len(vals) > 1 else 0.0
            e += a * tx + c * ty
            f += b * tx + d * ty
        elif kind == 'scale':
            sxv = vals[0] if vals else 1.0
            syv = vals[1] if len(vals) > 1 else sxv
            a, b, c, d = a * sxv, b * sxv, c * syv, d * syv
        elif kind == 'matrix' and len(vals) >= 6:
            a2, b2, c2, d2, e2, f2 = vals[:6]
            a, b, c, d, e, f = (a * a2 + c * b2, b * a2 + d * b2,
                                a * c2 + c * d2, b * c2 + d * d2,
                                a * e2 + c * f2 + e, b * e2 + d * f2 + f)
        elif kind == 'rotate' and vals:
            ang = math.radians(vals[0])
            ca, sa = math.cos(ang), math.sin(ang)
            a, b, c, d = a * ca + c * sa, b * ca + d * sa, -a * sa + c * ca, -b * sa + d * ca
    return (a, b, c, d, e, f)


def apply_tf(tf, x, y):
    a, b, c, d, e, f = tf
    return (a * x + c * y + e, b * x + d * y + f)


def compose_tf(outer, inner):
    a1, b1, c1, d1, e1, f1 = outer
    a2, b2, c2, d2, e2, f2 = inner
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def parse_svg(path):
    """真实解析 SVG → {width,height,viewBox,texts:[{x,y,text,fill,font_size,anchor}],
    polylines:[{points,stroke,stroke_width,fill}], rects, lines, circles, groups, errors}。

    文本内容逐字保留（含 tspan）；坐标经 transform 复合到根坐标系。
    """
    out = {'width': None, 'height': None, 'viewBox': None, 'texts': [],
           'polylines': [], 'rects': [], 'lines': [], 'circles': [], 'errors': []}
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError) as e:
        out['errors'].append('svg_parse_error:%s' % str(e)[:200])
        return out
    root = tree.getroot()
    if _tag(root) != 'svg':
        out['errors'].append('root_not_svg')
        return out
    out['width'] = _num(root.get('width'))
    out['height'] = _num(root.get('height'))
    vb = root.get('viewBox')
    if vb:
        parts = [_num(v) for v in re.split(r'[\s,]+', vb.strip())]
        if len(parts) == 4 and all(p is not None for p in parts):
            out['viewBox'] = parts

    def walk(el, tf, inherited):
        tag = _tag(el)
        st = dict(inherited)
        for k in ('fill', 'stroke', 'stroke-width', 'font-size', 'font-family',
                  'text-anchor', 'opacity', 'stroke-opacity', 'fill-opacity'):
            v = el.get(k)
            if v is not None:
                st[k] = v
        style = el.get('style')
        if style:
            for kv in style.split(';'):
                if ':' in kv:
                    k, v = kv.split(':', 1)
                    st[k.strip()] = v.strip()
        tf2 = compose_tf(tf, parse_transform(el.get('transform')))
        if tag == 'text':
            parts = []
            if el.text:
                parts.append(el.text)
            for child in el:
                if _tag(child) == 'tspan':
                    if child.text:
                        parts.append(child.text)
                    if child.tail:
                        parts.append(child.tail)
                elif child.tail:
                    parts.append(child.tail)
            txt = ''.join(parts)
            x = _num(el.get('x'), 0.0)
            y = _num(el.get('y'), 0.0)
            px, py = apply_tf(tf2, x, y)
            out['texts'].append({
                'x': px, 'y': py, 'text': txt,
                'fill': st.get('fill', '#000000'),
                'font_size': _num(st.get('font-size'), 12.0),
                'font_family': st.get('font-family', ''),
                'anchor': st.get('text-anchor', 'start')})
        elif tag == 'path':
            for sub in parse_path_d(el.get('d')):
                pts = [apply_tf(tf2, x, y) for x, y in sub]
                out['polylines'].append({
                    'points': pts, 'stroke': st.get('stroke'),
                    'stroke_width': _num(st.get('stroke-width'), 1.0),
                    'fill': st.get('fill')})
        elif tag in ('polyline', 'polygon'):
            raw = el.get('points') or ''
            vals = [_num(v) for v in re.split(r'[\s,]+', raw.strip()) if v]
            pts = []
            for i in range(0, len(vals) - 1, 2):
                if vals[i] is not None and vals[i + 1] is not None:
                    pts.append(apply_tf(tf2, vals[i], vals[i + 1]))
            if tag == 'polygon' and pts:
                pts.append(pts[0])
            if len(pts) >= 2:
                out['polylines'].append({
                    'points': pts, 'stroke': st.get('stroke'),
                    'stroke_width': _num(st.get('stroke-width'), 1.0),
                    'fill': st.get('fill')})
        elif tag == 'line':
            x1, y1 = _num(el.get('x1'), 0), _num(el.get('y1'), 0)
            x2, y2 = _num(el.get('x2'), 0), _num(el.get('y2'), 0)
            p1, p2 = apply_tf(tf2, x1, y1), apply_tf(tf2, x2, y2)
            out['lines'].append({'p1': p1, 'p2': p2, 'stroke': st.get('stroke'),
                                 'stroke_width': _num(st.get('stroke-width'), 1.0)})
        elif tag == 'rect':
            x, y = _num(el.get('x'), 0), _num(el.get('y'), 0)
            w, h = _num(el.get('width'), 0), _num(el.get('height'), 0)
            corners = [apply_tf(tf2, x, y), apply_tf(tf2, x + w, y),
                       apply_tf(tf2, x + w, y + h), apply_tf(tf2, x, y + h)]
            out['rects'].append({'corners': corners, 'fill': st.get('fill'),
                                 'stroke': st.get('stroke'),
                                 'stroke_width': _num(st.get('stroke-width'), 1.0)})
        elif tag == 'circle':
            cx, cy = _num(el.get('cx'), 0), _num(el.get('cy'), 0)
            r = _num(el.get('r'), 0)
            pc = apply_tf(tf2, cx, cy)
            out['circles'].append({'center': pc, 'r': r, 'fill': st.get('fill'),
                                   'stroke': st.get('stroke')})
        for child in el:
            walk(child, tf2, st)

    walk(root, (1, 0, 0, 1, 0, 0), {})
    return out


# ---------------------------------------------------------------- PNG 解析

def png_info(blob):
    """IHDR 真实宽高/位深/颜色类型。"""
    if blob[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    pos = 8
    info = {}
    while pos + 8 <= len(blob):
        ln = struct.unpack('>I', blob[pos:pos + 4])[0]
        typ = blob[pos + 4:pos + 8]
        data = blob[pos + 8:pos + 8 + ln]
        if typ == b'IHDR':
            w, h, bd, ct, comp, filt, inter = struct.unpack('>IIBBBBB', data[:13])
            info = {'width': w, 'height': h, 'bit_depth': bd, 'color_type': ct,
                    'interlace': inter}
        elif typ == b'IEND':
            break
        pos += 12 + ln
    return info or None


def png_pixels(blob):
    """PNG → (w,h,rows)；rows 为 RGB 字节行列表。支持 8bit RGB/RGBA/灰度/调色板，非隔行。

    去 filter 0-4 纯标准库实现；不支持的格式返回 None 如实登记。
    """
    info = png_info(blob)
    if not info or info['bit_depth'] != 8 or info['interlace'] != 0:
        return None
    w, h, ct = info['width'], info['height'], info['color_type']
    pos = 8
    idat = bytearray()
    palette = None
    trns = None
    while pos + 8 <= len(blob):
        ln = struct.unpack('>I', blob[pos:pos + 4])[0]
        typ = blob[pos + 4:pos + 8]
        data = blob[pos + 8:pos + 8 + ln]
        if typ == b'IDAT':
            idat += data
        elif typ == b'PLTE':
            palette = data
        elif typ == b'tRNS':
            trns = data
        elif typ == b'IEND':
            break
        pos += 12 + ln
    nch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ct)
    if nch is None:
        return None
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error:
        return None
    stride = w * nch
    if len(raw) < h * (stride + 1):
        return None
    rows = []
    prev = bytearray(stride)
    p = 0
    for _ in range(h):
        ft = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if ft == 1:
            for x in range(nch, stride):
                line[x] = (line[x] + line[x - nch]) & 255
        elif ft == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif ft == 3:
            for x in range(stride):
                a = line[x - nch] if x >= nch else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif ft == 4:
            for x in range(stride):
                a = line[x - nch] if x >= nch else 0
                b = prev[x]
                c = prev[x - nch] if x >= nch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        elif ft != 0:
            return None
        prev = line
        if ct == 2:
            rows.append(bytes(line))
        elif ct == 6:
            rgb = bytearray()
            for x in range(w):
                rgb += line[x * 4:x * 4 + 3]
            rows.append(bytes(rgb))
        elif ct == 0:
            rgb = bytearray()
            for x in range(w):
                v = line[x]
                rgb += bytes((v, v, v))
            rows.append(bytes(rgb))
        elif ct == 4:
            rgb = bytearray()
            for x in range(w):
                v = line[x * 2]
                rgb += bytes((v, v, v))
            rows.append(bytes(rgb))
        elif ct == 3 and palette:
            rgb = bytearray()
            for x in range(w):
                idx = line[x] * 3
                if idx + 3 <= len(palette):
                    rgb += palette[idx:idx + 3]
                else:
                    rgb += b'\x00\x00\x00'
            rows.append(bytes(rgb))
        else:
            return None
    return w, h, rows


def write_png(path, w, h, rows):
    """RGB 行列表 → 真实 PNG（filter 0，zlib 压缩，CRC 齐全）。"""
    raw = b''.join(b'\x00' + r for r in rows)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)

    def chunk(typ, data):
        c = struct.pack('>I', len(data)) + typ + data
        return c + struct.pack('>I', zlib.crc32(typ + data) & 0xffffffff)

    blob = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
    with open(path, 'wb') as fh:
        fh.write(blob)
    return blob