#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_plot.py — S04 产物级审计器（challenge-c4f793cd）

用法：audit_plot.py <输出目录> [<raw.csv> <design.json>]
     给 raw/design 时启用 A0 独立重算（不信 metrics 自报，从原始数据
     另写一条计算路径复核 n/中心/误差线——第三方裁判法）。

判据（全部从产物字节反解，不用全文子串搜）：
  A0 独立重算：raw.csv+design.json → 独立实现聚合/配对/统计，与 metrics 对账。
  A1 点数：SVG datapoint 圆数 == metrics 各组 n 之和；逐组按 data-group 计数。
  A2 刻度回归：ticklabel-y 文本+像素 y 最小二乘 → 像素→统计尺度映射，残差<0.5px。
  A3 逐点反解：每个 datapoint cy 反解回显示值，与 metrics 个体值比对（相对容差）。
  A4 中心/误差线反解：centerbar y → center；errcap lo/hi y → 端点；与 metrics 比对。
  A5 完整可见：所有个体值与误差线端点落在轴范围 [ylo,yhi] 内；全部图元在画布内。
  A6 caption 对账：逐组正则提取 n= 与 center=；口径关键词（geometric/arithmetic、
     SD/SEM/95% CI、paired/unpaired、600 dpi）与 metrics/design_echo 一致；
     不得出现 p-value 显著性声明（能力边界）。
  A7 PNG：IHDR 尺寸==SVG 尺寸；pHYs 换算 dpi∈[599.9,600.1]；非白像素>0；
     各组声明色有真实像素。
  A8 配对连线：pair-link 数 == metrics.pair_links 数；每条端点反解值与
     对应个体值一致（连线连的是真实个体点，不是装饰）。
  A9 n 标签：SVG nlabel 文本 n=k 与 metrics 各组 n 一致。

退出码：0=ALL PASS；1=有阻断性失败；2=输入不可用。
"""
import json
import math
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def local(tag):
    return tag.split('}')[-1]


def parse_svg_elements(path):
    tree = ET.parse(path)
    root = tree.getroot()
    out = {'width': float(root.get('width', '0')),
           'height': float(root.get('height', '0')),
           'circles': [], 'lines': [], 'texts': [], 'rects': []}
    for el in root.iter():
        t = local(el.tag)
        a = el.attrib
        if t == 'circle':
            out['circles'].append({
                'id': a.get('id', ''), 'cls': a.get('class', ''),
                'group': a.get('data-group', ''), 'individual': a.get('data-individual', ''),
                'cx': float(a.get('cx', 'nan')), 'cy': float(a.get('cy', 'nan')),
                'r': float(a.get('r', '0')), 'fill': a.get('fill', '')})
        elif t == 'line':
            out['lines'].append({
                'id': a.get('id', ''), 'cls': a.get('class', ''),
                'x1': float(a.get('x1', 'nan')), 'y1': float(a.get('y1', 'nan')),
                'x2': float(a.get('x2', 'nan')), 'y2': float(a.get('y2', 'nan')),
                'stroke': a.get('stroke', '')})
        elif t == 'text':
            txt = ''.join(el.itertext())
            # y 是基线；刻度文本视觉中心 ≈ 基线 - 0.35*fs（产品放置口径）。
            # 回归必须用视觉中心，否则截距系统性偏移 0.35fs → 全体反解值偏大。
            fs = float(a.get('font-size', '12'))
            out['texts'].append({
                'id': a.get('id', ''), 'cls': a.get('class', ''),
                'x': float(a.get('x', 'nan')), 'y': float(a.get('y', 'nan')),
                'yc': float(a.get('y', 'nan')) - 0.35 * fs,
                'text': txt, 'anchor': a.get('text-anchor', 'start'),
                'fs': fs})
        elif t == 'rect':
            out['rects'].append({'x': float(a.get('x', '0')), 'y': float(a.get('y', '0')),
                                 'w': float(a.get('width', '0')), 'h': float(a.get('height', '0')),
                                 'fill': a.get('fill', '')})
    return out


def lin_fit(pairs):
    n = len(pairs)
    if n < 2:
        return None
    sx = sum(p for p, _ in pairs)
    sy = sum(v for _, v in pairs)
    sxx = sum(p * p for p, _ in pairs)
    sxy = sum(p * v for p, v in pairs)
    den = n * sxx - sx * sx
    if abs(den) < 1e-12:
        return None
    a = (n * sxy - sx * sy) / den
    b = (sy - a * sx) / n
    resid = max(abs(a * p + b - v) for p, v in pairs)
    return a, b, resid


def parse_tick_label(s, logmode):
    s = s.strip()
    m = re.match(r'^10\^(-?\d+)$', s)
    if m:
        return float(m.group(1)) if logmode else 10.0 ** int(m.group(1))
    try:
        v = float(s)
    except ValueError:
        return None
    if logmode:
        return math.log10(v) if v > 0 else None
    return v


def png_chunks(blob):
    if blob[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    pos, info, idat = 8, {}, bytearray()
    while pos + 8 <= len(blob):
        ln = struct.unpack('>I', blob[pos:pos + 4])[0]
        typ = blob[pos + 4:pos + 8]
        data = blob[pos + 8:pos + 8 + ln]
        if typ == b'IHDR':
            w, h, bd, ct, comp, filt, inter = struct.unpack('>IIBBBBB', data[:13])
            info['ihdr'] = {'w': w, 'h': h, 'bd': bd, 'ct': ct, 'inter': inter}
        elif typ == b'pHYs':
            x, y, u = struct.unpack('>IIB', data[:9])
            info['phys'] = {'x': x, 'y': y, 'unit': u}
        elif typ == b'IDAT':
            idat += data
        elif typ == b'IEND':
            break
        pos += 12 + ln
    info['idat'] = bytes(idat)
    return info


def png_rgb_rows(blob):
    """8bit RGB/RGBA/灰度 非隔行 → RGB 行（复用 xrd_common，返回三元组需解包）。"""
    from xrd_common import png_pixels
    px = png_pixels(blob)
    if px is None:
        return None
    _w, _h, rows = px
    return rows


# ---------------------------------------------------------------- A0 独立重算

def independent_recompute(csv_path, design_path):
    """与 make_plot 完全独立的第二条实现路径（不同函数结构，直接按题面规则）。"""
    import csv as _csv
    with open(design_path, encoding='utf-8-sig') as fh:
        dz = json.load(fh)

    def nk(s):
        return re.sub(r'[\s_\-]+', '', str(s).lower())

    def pick(d, *names):
        nd = {nk(k): v for k, v in d.items()}
        for n in names:
            if nk(n) in nd and nd[nk(n)] is not None:
                return nd[nk(n)]
        return None

    colsrc = pick(dz, 'columns', 'fields', 'column_map') or dz
    gc = pick(colsrc, 'group', 'condition')
    ic = pick(colsrc, 'individual', 'individual_id', 'subject', 'subject_id')
    vc = pick(colsrc, 'value', 'measurement', 'response')
    eb = pick(dz, 'error_bar', 'error_bars', 'errorbar', 'error_type')
    et = nk(pick(eb, 'type') if isinstance(eb, dict) else eb)
    etmap = {'sd': 'sd', 'std': 'sd', 'stdev': 'sd', 'sem': 'sem', 'se': 'sem',
             'ci': 'ci95', 'ci95': 'ci95', '95ci': 'ci95'}
    et = etmap.get(et, 'sd')
    ddof = pick(eb, 'ddof') if isinstance(eb, dict) else None
    ddof = int(ddof) if ddof is not None else 1
    sc = nk(pick(dz, 'scale', 'value_scale', 'axis_scale', 'transform', 'y_scale'))
    logmode = sc in ('log', 'log10', 'logarithmic')
    paired = bool(pick(dz, 'paired', 'is_paired'))
    groups_decl = pick(dz, 'groups', 'group_order', 'conditions')
    ag = nk(pick(dz, 'technical_replicate_aggregation', 'replicate_aggregation',
                 'aggregation', 'tech_agg') or 'mean')
    rows = list(_csv.DictReader(open(csv_path, encoding='utf-8-sig')))
    hdr = {nk(h): h for h in (rows[0].keys() if rows else [])}
    gcol, icol, vcol = hdr.get(nk(gc)), hdr.get(nk(ic)), hdr.get(nk(vc))
    # 聚合（对数在 log10 尺度；agg 规则必须与 design 一致，不能硬编码 mean）
    per = {}
    for r in rows:
        try:
            v = float(r[vcol])
        except (TypeError, ValueError):
            continue
        if logmode:
            if v <= 0:
                continue
            v = math.log10(v)
        per.setdefault(r[gcol], {}).setdefault(r[icol], []).append(v)

    def agg_vals(vs):
        if ag == 'median':
            s = sorted(vs)
            n = len(s)
            return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0
        return sum(vs) / len(vs)

    ind = {g: {i: agg_vals(vs) for i, vs in d.items()}
           for g, d in per.items()}
    excluded = []
    if paired and len(ind) >= 2:
        common = set.intersection(*[set(d) for d in ind.values()])
        for g in list(ind):
            for i in list(ind[g]):
                if i not in common:
                    excluded.append((g, i))
                    del ind[g][i]
    T = {1: 12.7062, 2: 4.3027, 3: 3.1824, 4: 2.7764, 5: 2.5706, 6: 2.4469,
         7: 2.3646, 8: 2.3060, 9: 2.2622, 10: 2.2281, 11: 2.2010, 12: 2.1788,
         13: 2.1604, 14: 2.1448, 15: 2.1314, 16: 2.1199, 17: 2.1098,
         18: 2.1009, 19: 2.0930, 20: 2.0860}
    order = [g for g in (groups_decl or []) if g in ind] + \
            sorted(g for g in ind if g not in (groups_decl or []))
    out = {}
    for g in order:
        vals = [ind[g][i] for i in sorted(ind[g])]
        n = len(vals)
        if n == 0:
            out[g] = {'n': 0}
            continue
        mean = sum(vals) / n
        sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / (n - ddof)) if n >= 2 else None
        if et == 'sd':
            err = sd
        elif et == 'sem':
            err = sd / math.sqrt(n) if sd is not None else None
        else:
            err = T.get(n - 1, 1.96) * sd / math.sqrt(n) if sd is not None else None
        if logmode:
            c, lo, hi = 10 ** mean, (10 ** (mean - err) if err is not None else None), \
                        (10 ** (mean + err) if err is not None else None)
        else:
            c = mean
            lo = mean - err if err is not None else None
            hi = mean + err if err is not None else None
        out[g] = {'n': n, 'center': c, 'lo': lo, 'hi': hi,
                  'individuals': {i: (10 ** ind[g][i] if logmode else ind[g][i])
                                  for i in sorted(ind[g])}}
    return {'groups': out, 'excluded': excluded, 'logmode': logmode,
            'error_type': et, 'paired': paired}


# ---------------------------------------------------------------- 主审计

def audit(out_dir, csv_path=None, design_path=None):
    svg_p = os.path.join(out_dir, 'figure.svg')
    met_p = os.path.join(out_dir, 'metrics.json')
    cap_p = os.path.join(out_dir, 'caption.txt')
    for p in (svg_p, met_p, cap_p):
        if not os.path.isfile(p):
            return {'status': 'input_unusable', 'missing': p}, 2
    try:
        svg = parse_svg_elements(svg_p)
        met = json.load(open(met_p, encoding='utf-8'))
        caption = open(cap_p, encoding='utf-8').read()
    except (ET.ParseError, json.JSONDecodeError, OSError) as e:
        return {'status': 'input_unusable', 'error': str(e)[:200]}, 2
    checks, blocking = [], []

    def add(cid, ok, detail, block=True):
        checks.append({'id': cid, 'pass': bool(ok), 'detail': detail})
        if not ok and block:
            blocking.append(cid)

    groups = met['groups']
    logmode = met['axis']['logmode']
    echo = met['design_echo']

    # ---- A0 独立重算（可选输入）
    if csv_path and design_path and os.path.isfile(csv_path) and os.path.isfile(design_path):
        ref = independent_recompute(csv_path, design_path)
        devs = []
        for s in groups:
            r = ref['groups'].get(s['group'])
            if r is None:
                devs.append({'group': s['group'], 'issue': 'missing_in_ref'})
                continue
            if r['n'] != s['n']:
                devs.append({'group': s['group'], 'n_got': s['n'], 'n_ref': r['n']})
            for k in ('center', 'lo', 'hi'):
                a, b = s.get(k), r.get(k)
                if a is None and b is None:
                    continue
                if a is None or b is None or abs(a - b) > 1e-6 * max(1.0, abs(b)):
                    devs.append({'group': s['group'], 'field': k, 'got': a, 'ref': b})
            for pt in s.get('individuals', []):
                rv = r.get('individuals', {}).get(pt['id'])
                if rv is None or abs(pt['value'] - rv) > 1e-6 * max(1.0, abs(rv)):
                    devs.append({'group': s['group'], 'individual': pt['id'],
                                 'got': pt['value'], 'ref': rv})
        exc_got = {(e['group'], e['individual']) for e in met.get('excluded_paired', [])}
        exc_ref = set(ref['excluded'])
        if exc_got != exc_ref:
            devs.append({'excluded_got': sorted(exc_got), 'excluded_ref': sorted(exc_ref)})
        add('A0_independent_recompute', not devs, devs or 'all groups/individuals/exclusions match')
    else:
        add('A0_independent_recompute', True, 'skipped (raw/design not provided)', block=False)

    # ---- A1 点数
    pts = [c for c in svg['circles'] if c['cls'] == 'datapoint']
    want_total = sum(s['n'] for s in groups)
    per_group_ok = True
    pg_detail = {}
    for s in groups:
        got = len([c for c in pts if c['group'] == s['group']])
        pg_detail[s['group']] = {'got': got, 'want': s['n']}
        if got != s['n']:
            per_group_ok = False
    add('A1_point_count', len(pts) == want_total and per_group_ok,
        {'total_got': len(pts), 'total_want': want_total, 'per_group': pg_detail})

    # ---- A2 刻度回归
    tick_pairs = []
    for t in svg['texts']:
        if t['cls'] != 'ticklabel-y':
            continue
        v = parse_tick_label(t['text'], logmode)
        if v is not None:
            tick_pairs.append((t['yc'], v))
    fit = lin_fit(tick_pairs)
    add('A2_tick_regression', fit is not None and fit[2] < 0.5,
        {'n_ticks': len(tick_pairs),
         'fit': list(fit) if fit else None})
    if fit is None:
        return finish(out_dir, checks, blocking, {'fatal': 'no_axis_fit'})
    a, b, resid = fit   # stat_value = a*py + b

    def inv(py):
        sv = a * py + b
        return 10 ** sv if logmode else sv

    # ---- A3 逐点反解
    devs = []
    for s in groups:
        want = {pt['id']: pt['value'] for pt in s.get('individuals', [])}
        for c in pts:
            if c['group'] != s['group']:
                continue
            w = want.get(c['individual'])
            if w is None:
                devs.append({'id': c['id'], 'issue': 'unknown_individual'})
                continue
            got = inv(c['cy'])
            if abs(got - w) > 2e-3 * max(abs(w), 1e-9):
                devs.append({'id': c['id'], 'got': got, 'want': w})
    add('A3_point_value_roundtrip', not devs, devs or '%d points match' % len(pts))

    # ---- A4 中心/误差线反解
    devs = []
    lines_by_id = {l['id']: l for l in svg['lines']}
    for gi, s in enumerate(groups):
        cl = lines_by_id.get('center-%d' % gi)
        if s.get('center') is None:
            if cl is not None:
                devs.append({'group': s['group'], 'issue': 'center_plotted_but_null'})
            continue
        if cl is None:
            devs.append({'group': s['group'], 'issue': 'center_missing'})
            continue
        got = inv((cl['y1'] + cl['y2']) / 2)
        if abs(got - s['center']) > 2e-3 * max(abs(s['center']), 1e-9):
            devs.append({'group': s['group'], 'field': 'center', 'got': got,
                         'want': s['center']})
        for side in ('lo', 'hi'):
            el = lines_by_id.get('errcap-%d-%s' % (gi, side))
            w = s.get(side)
            if w is None:
                if el is not None:
                    devs.append({'group': s['group'], 'issue': 'errcap_plotted_but_null',
                                 'side': side})
                continue
            if el is None:
                devs.append({'group': s['group'], 'issue': 'errcap_missing', 'side': side})
                continue
            got = inv((el['y1'] + el['y2']) / 2)
            if abs(got - w) > 2e-3 * max(abs(w), 1e-9):
                devs.append({'group': s['group'], 'field': side, 'got': got, 'want': w})
    add('A4_center_errorbar_roundtrip', not devs, devs or 'centers and error bars match')

    # ---- A5 完整可见（轴范围涵盖 + 画布内）
    ylo, yhi = met['axis']['ylo'], met['axis']['yhi']
    outside_range, outside_canvas = [], []
    for s in groups:
        for v in (s.get('values_display') or []):
            sv = math.log10(v) if logmode else v
            if not (ylo - 1e-9 <= sv <= yhi + 1e-9):
                outside_range.append({'group': s['group'], 'value': v})
        for k in ('lo', 'hi'):
            v = s.get(k)
            if v is None:
                continue
            sv = math.log10(v) if logmode else v
            if not (ylo - 1e-9 <= sv <= yhi + 1e-9):
                outside_range.append({'group': s['group'], 'errorbar_' + k: v})
    W, H = svg['width'], svg['height']
    for c in svg['circles']:
        if not (0 <= c['cx'] - c['r'] and c['cx'] + c['r'] <= W
                and 0 <= c['cy'] - c['r'] and c['cy'] + c['r'] <= H):
            outside_canvas.append({'id': c['id'], 'cx': c['cx'], 'cy': c['cy']})
    for l in svg['lines']:
        for x, y in ((l['x1'], l['y1']), (l['x2'], l['y2'])):
            if not (-0.5 <= x <= W + 0.5 and -0.5 <= y <= H + 0.5):
                outside_canvas.append({'id': l['id'], 'x': x, 'y': y})
                break
    add('A5_complete_visible', not outside_range and not outside_canvas,
        {'outside_range': outside_range, 'outside_canvas': outside_canvas})

    # ---- A6 caption 对账（逐组正则，非全文子串）
    cap_issues = []
    for s in groups:
        pat = re.escape(s['group']) + r'\s*\(n=(\d+),\s*center=([\d.eE+\-]+)'
        m = re.search(pat, caption)
        if not m:
            cap_issues.append({'group': s['group'], 'issue': 'caption_entry_missing'})
            continue
        if int(m.group(1)) != s['n']:
            cap_issues.append({'group': s['group'], 'n_caption': int(m.group(1)),
                               'n_metrics': s['n']})
        cv = float(m.group(2))
        if s.get('center') is not None:
            # caption 用 fmt_num 截断显示，容差按显示精度
            tol = max(abs(s['center']) * 5e-3, 5e-4)
            if abs(cv - s['center']) > tol:
                cap_issues.append({'group': s['group'], 'center_caption': cv,
                                   'center_metrics': s['center']})
    et = echo['error_type']
    need_kw = {'sd': 'standard deviation', 'sem': 'standard error of the mean',
               'ci95': '95% confidence intervals'}[et]
    if need_kw not in caption:
        cap_issues.append({'issue': 'error_bar_definition_missing', 'need': need_kw})
    center_kw = 'geometric means' if logmode else 'arithmetic means'
    if center_kw not in caption:
        cap_issues.append({'issue': 'scale_center_statement_missing', 'need': center_kw})
    pair_kw = 'The design is paired' if echo['paired'] else 'The design is unpaired'
    if pair_kw not in caption:
        cap_issues.append({'issue': 'pairing_statement_missing'})
    if '600 dpi' not in caption:
        cap_issues.append({'issue': 'dpi_statement_missing'})
    if re.search(r'\bp\s*[<=>]\s*0?\.\d|significant(ly)? (differ|higher|lower)|p-value\s*=', caption):
        cap_issues.append({'issue': 'significance_claim_present_boundary_violation'})
    if 'n counts individuals, not technical replicates' not in caption:
        cap_issues.append({'issue': 'n_definition_missing'})
    add('A6_caption_consistency', not cap_issues, cap_issues or 'caption matches metrics')

    # ---- A7 PNG
    png_p = os.path.join(out_dir, 'figure.png')
    if os.path.isfile(png_p):
        blob = open(png_p, 'rb').read()
        info = png_chunks(blob)
        png_issues = []
        if not info or 'ihdr' not in info:
            png_issues.append('not_png')
        else:
            ih = info['ihdr']
            if (ih['w'], ih['h']) != (int(W), int(H)):
                png_issues.append({'size': (ih['w'], ih['h']), 'svg': (W, H)})
            ph = info.get('phys')
            if not ph or ph['unit'] != 1:
                png_issues.append('phys_missing')
            else:
                dpi = ph['x'] * 0.0254
                if not (599.9 <= dpi <= 600.1):
                    png_issues.append({'dpi': dpi})
            rows = png_rgb_rows(blob)
            if rows is None:
                png_issues.append('pixels_undecodable')
            else:
                nonwhite = 0
                color_hits = {}
                want_colors = set()
                for c in pts:
                    if c['fill'].startswith('#'):
                        want_colors.add(c['fill'].upper())
                step = 7  # 采样步长（4800x3300 全扫太慢，7px 网格足够抓色块）
                # 注意：循环变量不得用 a/b（会覆盖刻度回归的 slope/intercept）
                for yy in range(0, ih['h'], step):
                    row = rows[yy]
                    for xx in range(0, ih['w'], step):
                        pr, pg, pb = row[xx * 3], row[xx * 3 + 1], row[xx * 3 + 2]
                        if (pr, pg, pb) != (255, 255, 255):
                            nonwhite += 1
                            hx = '#%02X%02X%02X' % (pr, pg, pb)
                            if hx in want_colors:
                                color_hits[hx] = color_hits.get(hx, 0) + 1
                if nonwhite < 100:
                    png_issues.append({'nonwhite_samples': nonwhite})
                missing_colors = sorted(want_colors - set(color_hits))
                if missing_colors:
                    png_issues.append({'group_colors_missing': missing_colors})
        add('A7_png_600dpi', not png_issues, png_issues or 'size/pHYs/colors OK')
    else:
        add('A7_png_600dpi', False, 'figure.png missing')

    # ---- A8 配对连线
    links = met.get('pair_links') or []
    plines = [l for l in svg['lines'] if l['cls'] == 'pair-link']
    link_issues = []
    if len(plines) != len(links):
        link_issues.append({'count_got': len(plines), 'count_want': len(links)})
    else:
        for li, lk in enumerate(links):
            l = lines_by_id.get('pair-%d' % li)
            if l is None:
                link_issues.append({'i': li, 'issue': 'missing'})
                continue
            for (py, w) in ((l['y1'], lk['v0']), (l['y2'], lk['v1'])):
                got = inv(py)
                if abs(got - w) > 2e-3 * max(abs(w), 1e-9):
                    link_issues.append({'i': li, 'got': got, 'want': w})
    add('A8_pair_links', not link_issues,
        link_issues or '%d links verified' % len(links))

    # ---- A9 n 标签
    n_issues = []
    for gi, s in enumerate(groups):
        t = next((t for t in svg['texts'] if t['id'] == 'nlabel-%d' % gi), None)
        if t is None:
            n_issues.append({'group': s['group'], 'issue': 'nlabel_missing'})
            continue
        m = re.match(r'^n=(\d+)$', t['text'].strip())
        if not m or int(m.group(1)) != s['n']:
            n_issues.append({'group': s['group'], 'text': t['text'], 'want': s['n']})
    add('A9_n_labels', not n_issues, n_issues or 'n labels match')

    return finish(out_dir, checks, blocking, {})


def finish(out_dir, checks, blocking, extra):
    rep = {'source': 'audit_plot', 'status': 'ALL PASS' if not blocking else 'FAIL',
           'checks': checks, 'blocking': blocking}
    rep.update(extra)
    with open(os.path.join(out_dir, 'audit_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return rep, (0 if not blocking else 1)


def main():
    if len(sys.argv) < 2:
        print('usage: audit_plot.py <out_dir> [<raw.csv> <design.json>]', file=sys.stderr)
        return 2
    out_dir = sys.argv[1]
    csv_p = sys.argv[2] if len(sys.argv) > 2 else None
    dz_p = sys.argv[3] if len(sys.argv) > 3 else None
    rep, code = audit(out_dir, csv_p, dz_p)
    if rep.get('status') == 'input_unusable':
        print('INPUT UNUSABLE: %s' % rep, file=sys.stderr)
        return 2
    # 审计结果写进 result.json.verification（平台统一约定：可核验记录）
    rp = os.path.join(out_dir, 'result.json')
    if os.path.isfile(rp):
        try:
            with open(rp, encoding='utf-8') as fh:
                res = json.load(fh)
            res['verification'] = {'audit_report': 'audit_report.json',
                                   'status': rep.get('status'),
                                   'checks': len(rep.get('checks', [])),
                                   'blocking': rep.get('blocking', 0),
                                   'all_pass': not rep.get('blocking')}
            with open(rp, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)
        except (OSError, ValueError):
            pass
    for c in rep['checks']:
        print('%s %s' % ('PASS' if c['pass'] else 'FAIL', c['id']))
        if not c['pass']:
            print('   %s' % str(c['detail'])[:400])
    print('audit_plot: %s (%d checks, blocking=%s)'
          % (rep['status'], len(rep['checks']), rep['blocking']))
    return code


if __name__ == '__main__':
    sys.exit(main())