#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S05 独立审计器：不复用 digitize.py 的任何计算，从产物反向核验四评分维度。

用法：
    audit_digitize.py <输出目录> [--meta meta.json] [--truth truth.json]

判据（对应题面四问）：
  A1 SVG 真正可编辑：无 <image>/base64 位图嵌入；文字为 <text>；数据对象为
     <polyline>/<rect> 真矢量；无 <path> 描字。
  A2 坐标标定：从 SVG 刻度标签回归 像素→数值 映射，残差与轴范围核对。
  A3 数据反解对账：由 SVG 几何反解数据点，与 data.csv 逐点比对。
  A4 图形对应：轴范围/刻度/轴名/系列颜色/图例与 meta 一致。
  A5 系列区分：系列集合一致、各系列有点、无交叉污染、折线 x 单调。
  A6 竖棒真矢量：rect 数量与 data.csv 棒记录一致，几何有效。
  A7 data.csv 契约：表头恰为 series,x,y；数值有限且在轴范围内。
  A0 独立真值复核（可选 --truth）：恢复值与已知真值在容差内。

退出码：0=全部通过；1=有 FAIL；2=产物缺失/不可解析。
"""
import csv
import json
import math
import os
import re
import sys

EXIT_OK, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 2

REL_TOL = 2e-3          # 反解相对容差（SVG 坐标 3 位小数 + 刻度舍入）
FIT_RESID_PX = 0.6      # 刻度回归最大残差（像素）
TRUTH_REL_TOL = 0.02    # 真值复核相对容差（1px 量化 + 抗锯齿）
TRUTH_ABS_TOL = 0.5     # 真值复核绝对容差（小量程时兜底）


# ------------------------------------------------------------------ 工具

def parse_color(s):
    if s is None:
        return None
    t = str(s).strip()
    if t.startswith('#'):
        t = t[1:]
        if len(t) == 3:
            t = ''.join(c * 2 for c in t)
        if len(t) != 6:
            return None
        try:
            return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return None
    m = re.match(r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', t)
    if m:
        return tuple(int(g) for g in m.groups())
    return None


def norm_key(s):
    return re.sub(r'[\s_\-]+', '', str(s or '')).lower()


def pick(d, *names, **kw):
    if not isinstance(d, dict):
        return kw.get('default')
    low = {norm_key(k): v for k, v in d.items()}
    for n in names:
        k = norm_key(n)
        if k in low:
            return low[k]
    return kw.get('default')


def to_float(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


TAG_RE = re.compile(r'<(\w+)((?:\s+[\w:.-]+\s*=\s*"[^"]*")*)\s*(/?)>', re.S)
ATTR_RE = re.compile(r'([\w:.-]+)\s*=\s*"([^"]*)"')
TEXT_RE = re.compile(r'<text\b([^>]*)>(.*?)</text>', re.S)


def parse_svg(path):
    """返回 dict: texts / polylines / rects / lines / images / raw。"""
    raw = open(path, 'r', encoding='utf-8', errors='replace').read()
    out = {'raw': raw, 'texts': [], 'polylines': [], 'rects': [],
           'lines': [], 'images': [], 'paths': []}
    for m in TEXT_RE.finditer(raw):
        a = dict(ATTR_RE.findall(m.group(1)))
        body = re.sub(r'<[^>]+>', '', m.group(2))
        body = (body.replace('&amp;', '&').replace('&lt;', '<')
                .replace('&gt;', '>').replace('&quot;', '"'))
        fs = to_float(a.get('font-size')) or 12.0
        yy = to_float(a.get('y'))
        out['texts'].append({
            'text': body.strip(), 'x': to_float(a.get('x')), 'y': yy,
            'fs': fs, 'yc': (yy - 0.35 * fs) if yy is not None else None,
            'class': a.get('class', ''), 'id': a.get('id', ''),
            'anchor': a.get('text-anchor', ''), 'fill': a.get('fill', ''),
            'transform': a.get('transform', ''),
            'family': a.get('font-family', ''),
        })
    for m in TAG_RE.finditer(raw):
        tag = m.group(1)
        if tag == 'text':
            continue
        a = dict(ATTR_RE.findall(m.group(2)))
        if tag == 'polyline':
            pts = []
            for tok in (a.get('points') or '').replace(',', ' ').split():
                v = to_float(tok)
                if v is not None:
                    pts.append(v)
            pairs = list(zip(pts[0::2], pts[1::2]))
            out['polylines'].append({'attrs': a, 'pts': pairs,
                                     'class': a.get('class', ''),
                                     'series': a.get('data-series', ''),
                                     'stroke': a.get('stroke', '')})
        elif tag == 'rect':
            out['rects'].append({
                'attrs': a, 'class': a.get('class', ''),
                'series': a.get('data-series', ''),
                'x': to_float(a.get('x')), 'y': to_float(a.get('y')),
                'w': to_float(a.get('width')), 'h': to_float(a.get('height')),
                'fill': a.get('fill', '')})
        elif tag == 'line':
            out['lines'].append({'attrs': a, 'class': a.get('class', ''),
                                 'stroke': a.get('stroke', ''),
                                 'x1': to_float(a.get('x1')),
                                 'y1': to_float(a.get('y1')),
                                 'x2': to_float(a.get('x2')),
                                 'y2': to_float(a.get('y2'))})
        elif tag == 'image':
            out['images'].append(a)
        elif tag == 'path':
            out['paths'].append(a)
    return out


def lin_fit(pairs):
    """最小二乘 y = a*x + b，返回 (a, b, max_resid)。"""
    n = len(pairs)
    if n < 2:
        return None
    sx = sum(p[0] for p in pairs)
    sy = sum(p[1] for p in pairs)
    sxx = sum(p[0] * p[0] for p in pairs)
    sxy = sum(p[0] * p[1] for p in pairs)
    den = n * sxx - sx * sx
    if abs(den) < 1e-12:
        return None
    a = (n * sxy - sx * sy) / den
    b = (sy - a * sx) / n
    resid = max(abs(a * p[0] + b - p[1]) for p in pairs)
    return a, b, resid


def parse_tick(s, logmode):
    t = s.strip()
    m = re.match(r'^10\^(-?\d+(?:\.\d+)?)$', t)
    if m:
        k = float(m.group(1))
        return k if logmode else 10.0 ** k
    m = re.match(r'^1e([+-]?\d+)$', t, re.I)
    if m:
        k = float(m.group(1))
        return k if logmode else 10.0 ** k
    v = to_float(t.replace(',', ''))
    if v is None:
        return None
    if logmode and v > 0:
        return math.log10(v)
    return v


# ------------------------------------------------------------------ 审计

class Report:
    def __init__(self):
        self.items = []

    def add(self, code, ok, detail=''):
        self.items.append({'code': code, 'ok': bool(ok), 'detail': detail})

    @property
    def fails(self):
        return [i for i in self.items if not i['ok']]

    def dump(self):
        return {'total': len(self.items), 'passed': len(self.items) - len(self.fails),
                'failed': len(self.fails), 'items': self.items}


def audit(out_dir, meta_path=None, truth_path=None):
    rep = Report()
    svg_p = os.path.join(out_dir, 'figure.svg')
    csv_p = os.path.join(out_dir, 'data.csv')
    res_p = os.path.join(out_dir, 'result.json')
    missing = [p for p in (svg_p, csv_p, res_p) if not os.path.isfile(p)]
    if missing:
        rep.add('A_artifacts_present', False, 'missing: %s' % missing)
        return rep, EXIT_BLOCKED
    rep.add('A_artifacts_present', True, 'figure.svg/data.csv/result.json')

    svg = parse_svg(svg_p)
    raw = svg['raw']

    # ---------------- A1 真矢量可编辑 ----------------
    rep.add('A1_no_image_tag', not svg['images'],
            'image elements=%d' % len(svg['images']))
    bad_embed = ('base64' in raw.lower() or 'data:image' in raw.lower()
                 or '<foreignObject' in raw)
    rep.add('A1_no_bitmap_embed', not bad_embed,
            'base64/data:image/foreignObject present=%s' % bad_embed)
    rep.add('A1_text_is_text', len(svg['texts']) >= 3,
            'text elements=%d' % len(svg['texts']))
    no_family = [t['text'] for t in svg['texts'] if not t['family']]
    rep.add('A1_text_font_declared', not no_family,
            'texts without font-family=%s' % no_family[:5])
    data_objs = [p for p in svg['polylines'] if 'data-line' in p['class']] + \
                [r for r in svg['rects'] if 'data-bar' in r['class']]
    rep.add('A1_data_objects_vector', len(data_objs) > 0,
            'data polylines+rects=%d' % len(data_objs))

    # ---------------- meta ----------------
    meta = {}
    if meta_path and os.path.isfile(meta_path):
        meta = json.load(open(meta_path, encoding='utf-8'))
    else:
        # 无 --meta 时回退读 metrics.json 的 calibration（digitize 真实落盘的
        # 标定参数）。否则轴范围未知 → 归一化 span=1 → A3 相对误差放大 100 倍
        # 误判 FAIL（实测 worst_rel 0.0105 vs 真实 0.000105）。
        mp = os.path.join(out_dir, 'metrics.json')
        if os.path.isfile(mp):
            try:
                mm = json.load(open(mp, encoding='utf-8'))
                cal = mm.get('calibration') or {}
                meta = {'x_axis': {'min': cal.get('x_min'),
                                   'max': cal.get('x_max')},
                        'y_axis': {'min': cal.get('y_min'),
                                   'max': cal.get('y_max'),
                                   'type': cal.get('y_type')},
                        'series': [{'name': x.get('name'),
                                    'color': x.get('color'),
                                    'type': x.get('type')}
                                   for x in (mm.get('series') or [])]}
            except (OSError, ValueError):
                pass
    xax = pick(meta, 'x_axis', 'xaxis', 'x', default={}) or {}
    yax = pick(meta, 'y_axis', 'yaxis', 'y', default={}) or {}
    yt = norm_key(pick(yax, 'type', 'scale', default='linear'))
    logmode = yt in ('log', 'log10', 'logarithmic')
    fraction = yt in ('fraction', 'ratio', 'proportion', 'heightfraction',
                      'framefraction', 'relative')
    xmin = to_float(pick(xax, 'min', 'lower', 'start'))
    xmax = to_float(pick(xax, 'max', 'upper', 'end'))
    ymin = to_float(pick(yax, 'min', 'lower', 'start'))
    ymax = to_float(pick(yax, 'max', 'upper', 'end'))
    mseries = pick(meta, 'series', 'data_series', 'curves', default=[]) or []
    mnames = [str(pick(s, 'name', 'label', 'id', default='')) for s in mseries
              if isinstance(s, dict)]
    mcolors = {}
    mtypes = {}
    for s in mseries:
        if not isinstance(s, dict):
            continue
        nm = str(pick(s, 'name', 'label', 'id', default=''))
        mcolors[nm] = parse_color(pick(s, 'color', 'colour', 'hex', 'rgb'))
        k = norm_key(pick(s, 'type', 'kind', 'chart_type', default='line'))
        mtypes[nm] = 'bar' if k in ('bar', 'column', 'verticalbar') else 'line'

    # ---------------- A7 data.csv 契约 ----------------
    with open(csv_p, 'r', encoding='utf-8-sig', newline='') as f:
        rdr = csv.reader(f)
        rows = list(rdr)
    header = rows[0] if rows else []
    rep.add('A7_header_exact', header == ['series', 'x', 'y'],
            'header=%s' % header)
    recs = []
    bad_num = []
    for r in rows[1:]:
        if len(r) != 3:
            bad_num.append(r)
            continue
        xv, yv = to_float(r[1]), to_float(r[2])
        if xv is None or yv is None:
            bad_num.append(r)
            continue
        recs.append({'series': r[0], 'x': xv, 'y': yv})
    rep.add('A7_all_numeric', not bad_num and len(recs) > 0,
            'bad rows=%d, good=%d' % (len(bad_num), len(recs)))
    by = {}
    for r in recs:
        by.setdefault(r['series'], []).append(r)

    if None not in (xmin, xmax):
        outx = [r for r in recs if not (xmin - 1e-6 <= r['x'] <= xmax + 1e-6)]
        rep.add('A7_x_in_range', not outx, 'out-of-range x=%d' % len(outx))
    if None not in (ymin, ymax) and not fraction:
        tol = (ymax - ymin) * 0.02 + 1e-9
        outy = [r for r in recs
                if not (ymin - tol <= r['y'] <= ymax + tol)]
        rep.add('A7_y_in_range', not outy, 'out-of-range y=%d' % len(outy))
    if logmode:
        nonpos = [r for r in recs if r['y'] <= 0]
        rep.add('A7_log_positive', not nonpos, 'nonpositive y=%d' % len(nonpos))

    # ---------------- A5 系列区分 ----------------
    if mnames:
        rep.add('A5_series_set', sorted(by) == sorted(mnames),
                'csv=%s meta=%s' % (sorted(by), sorted(mnames)))
    empty = [n for n, v in by.items() if not v]
    rep.add('A5_series_nonempty', not empty, 'empty series=%s' % empty)
    for p in svg['polylines']:
        if 'data-line' not in p['class']:
            continue
        nm = p['series']
        ok = nm in by and len(p['pts']) == len(by[nm])
        rep.add('A5_polyline_matches_csv[%s]' % nm, ok,
                'svg pts=%d csv=%d' % (len(p['pts']), len(by.get(nm, []))))
    nonmono = []
    for nm, v in by.items():
        if mtypes.get(nm, 'line') != 'line':
            continue
        xs = [r['x'] for r in v]
        if any(xs[i + 1] < xs[i] - 1e-9 for i in range(len(xs) - 1)):
            nonmono.append(nm)
    rep.add('A5_line_x_monotonic', not nonmono, 'non-monotonic=%s' % nonmono)

    # ---------------- A2 刻度回归 ----------------
    xt = [(t['x'], parse_tick(t['text'], False)) for t in svg['texts']
          if 'ticklabel-x' in t['class'] and t['x'] is not None]
    xt = [(px, v) for px, v in xt if v is not None]
    # y 标签：text 的 y 是基线，视觉中心 = y - 0.35*font-size
    ytl = [(t['yc'], parse_tick(t['text'], logmode)) for t in svg['texts']
           if 'ticklabel-y' in t['class'] and t['yc'] is not None]
    ytl = [(py, v) for py, v in ytl if v is not None]
    fx = lin_fit([(v, px) for px, v in xt]) if len(xt) >= 2 else None
    fy = lin_fit([(v, py) for py, v in ytl]) if len(ytl) >= 2 else None
    rep.add('A2_x_tick_fit', fx is not None and fx[2] < FIT_RESID_PX,
            'n=%d fit=%s' % (len(xt), None if fx is None else
                             ('a=%.6g b=%.6g resid=%.4f' % fx)))
    rep.add('A2_y_tick_fit', fy is not None and fy[2] < FIT_RESID_PX,
            'n=%d fit=%s' % (len(ytl), None if fy is None else
                             ('a=%.6g b=%.6g resid=%.4f' % fy)))
    if fx and None not in (xmin, xmax) and abs(fx[0]) > 1e-12:
        gx0 = (0 - fx[1]) / fx[0]
        # 由回归反推 xmin/xmax 处的像素，再与轴线端点比对
        ax = [l for l in svg['lines'] if l['attrs'].get('id') == 'axis-x']
        if ax:
            l = ax[0]
            px_at_xmin = fx[0] * xmin + fx[1]
            px_at_xmax = fx[0] * xmax + fx[1]
            d0 = abs(px_at_xmin - min(l['x1'], l['x2']))
            d1 = abs(px_at_xmax - max(l['x1'], l['x2']))
            rep.add('A2_x_axis_span', max(d0, d1) < 1.5,
                    'axis端点偏差=%.3f/%.3f px' % (d0, d1))
        del gx0
    if fy and None not in (ymin, ymax):
        svmin = math.log10(ymin) if logmode else ymin
        svmax = math.log10(ymax) if logmode else ymax
        ay = [l for l in svg['lines'] if l['attrs'].get('id') == 'axis-y']
        if ay and abs(fy[0]) > 1e-12:
            l = ay[0]
            pmin = fy[0] * svmin + fy[1]
            pmax = fy[0] * svmax + fy[1]
            d0 = abs(pmin - max(l['y1'], l['y2']))
            d1 = abs(pmax - min(l['y1'], l['y2']))
            rep.add('A2_y_axis_span', max(d0, d1) < 1.5,
                    'axis端点偏差=%.3f/%.3f px' % (d0, d1))

    # 刻度值集合与 meta 一致
    def tickset(ax):
        tv = pick(ax, 'ticks', 'tick_values', 'tickvalues')
        out = []
        if isinstance(tv, list):
            for t in tv:
                v = to_float(pick(t, 'value', 'v') if isinstance(t, dict) else t)
                if v is not None:
                    out.append(v)
        return sorted(set(out))

    for side, ax, labs in (('x', xax, xt), ('y', yax, ytl)):
        want = tickset(ax)
        if not want:
            continue
        got = sorted(set(v for _, v in labs))
        if side == 'y' and logmode:
            want = sorted(set(math.log10(v) for v in want if v > 0))
        ok = len(got) == len(want) and all(
            abs(a - b) <= max(1e-6, abs(b) * 1e-6) for a, b in zip(got, want))
        rep.add('A2_%s_ticks_match_meta' % side, ok,
                'svg=%s meta=%s' % (got[:8], want[:8]))

    # ---------------- A3 数据反解对账 ----------------
    def inv_x(px):
        return (px - fx[1]) / fx[0]

    def inv_y(py):
        v = (py - fy[1]) / fy[0]
        return 10.0 ** v if logmode else v

    if fx and fy and abs(fx[0]) > 1e-12 and abs(fy[0]) > 1e-12:
        worst = 0.0
        nbad = 0
        nchk = 0
        for p in svg['polylines']:
            if 'data-line' not in p['class']:
                continue
            v = by.get(p['series'], [])
            if len(v) != len(p['pts']):
                continue
            for (px, py), r in zip(p['pts'], v):
                gx, gy = inv_x(px), inv_y(py)
                ex = abs(gx - r['x']) / max(1e-9, abs(xmax - xmin) if
                                            None not in (xmin, xmax) else 1.0)
                span = abs(ymax - ymin) if None not in (ymin, ymax) else 1.0
                if logmode:
                    ey = abs(math.log10(max(gy, 1e-300)) -
                             math.log10(max(r['y'], 1e-300))) / max(
                                 1e-9, abs(math.log10(ymax) - math.log10(ymin))
                                 if None not in (ymin, ymax) and ymin > 0 else 1.0)
                else:
                    ey = abs(gy - r['y']) / max(1e-9, span)
                worst = max(worst, ex, ey)
                nchk += 1
                if max(ex, ey) > REL_TOL:
                    nbad += 1
        # 纯竖棒图没有折线，本项不适用（不能因 checked=0 判 FAIL）
        has_lines = any('data-line' in p['class'] for p in svg['polylines'])
        if has_lines:
            rep.add('A3_polyline_vs_csv', nchk > 0 and nbad == 0,
                    'checked=%d bad=%d worst_rel=%.3g' % (nchk, nbad, worst))
        else:
            rep.add('A3_polyline_na', True, '无折线系列，本项不适用')
        # 竖棒
        bars = [r for r in svg['rects'] if 'data-bar' in r['class']]
        bnbad = 0
        bnchk = 0
        bworst = 0.0
        for b in bars:
            v = by.get(b['series'], [])
            if not v or None in (b['x'], b['y'], b['w'], b['h']):
                continue
            cx = b['x'] + b['w'] / 2.0
            top = b['y']
            gx, gy = inv_x(cx), inv_y(top)
            cand = min(v, key=lambda r: abs(r['x'] - gx))
            span_x = abs(xmax - xmin) if None not in (xmin, xmax) else 1.0
            span_y = abs(ymax - ymin) if None not in (ymin, ymax) else 1.0
            ex = abs(gx - cand['x']) / max(1e-9, span_x)
            ey = abs(gy - cand['y']) / max(1e-9, span_y)
            bworst = max(bworst, ex, ey)
            bnchk += 1
            if max(ex, ey) > 0.02:
                bnbad += 1
        if bars:
            rep.add('A3_bar_vs_csv', bnchk > 0 and bnbad == 0,
                    'checked=%d bad=%d worst_rel=%.3g' % (bnchk, bnbad, bworst))
    else:
        rep.add('A3_polyline_vs_csv', False, '刻度回归不可用，无法反解')

    # ---------------- A4 图形对应 ----------------
    alltext = ' | '.join(t['text'] for t in svg['texts'])
    xlab = pick(xax, 'label', 'name', 'title')
    ylab = pick(yax, 'label', 'name', 'title')
    if xlab:
        rep.add('A4_x_label', str(xlab) in alltext, 'want=%r' % xlab)
    if ylab:
        rep.add('A4_y_label', str(ylab) in alltext, 'want=%r' % ylab)
    legend = [t['text'] for t in svg['texts'] if 'legend-label' in t['class']]
    if mnames:
        rep.add('A4_legend_names', sorted(legend) == sorted(mnames),
                'legend=%s meta=%s' % (sorted(legend), sorted(mnames)))
    for nm, col in mcolors.items():
        if col is None:
            continue
        want = '#%02X%02X%02X' % col
        objs = [p['stroke'] for p in svg['polylines']
                if p['series'] == nm and 'data-line' in p['class']]
        objs += [r['fill'] for r in svg['rects']
                 if r['series'] == nm and 'data-bar' in r['class']]
        ok = bool(objs) and all(
            parse_color(o) is not None and
            max(abs(a - b) for a, b in zip(parse_color(o), col)) <= 2
            for o in objs)
        rep.add('A4_color[%s]' % nm, ok, 'want=%s got=%s' % (want, objs[:3]))

    # ---------------- A6 竖棒真矢量 ----------------
    bar_series = [n for n, k in mtypes.items() if k == 'bar']
    if bar_series:
        for nm in bar_series:
            rects = [r for r in svg['rects']
                     if 'data-bar' in r['class'] and r['series'] == nm]
            nrows = len(by.get(nm, []))
            geom_ok = all(r['w'] is not None and r['w'] > 0 and
                          r['h'] is not None and r['h'] >= 0 for r in rects)
            rep.add('A6_bar_vector[%s]' % nm,
                    len(rects) == nrows and nrows > 0 and geom_ok,
                    'rects=%d csv=%d geom_ok=%s' % (len(rects), nrows, geom_ok))

    # ---------------- result.json 自洽 ----------------
    try:
        res = json.load(open(res_p, encoding='utf-8'))
    except (ValueError, OSError) as e:
        res = {}
        rep.add('A_result_readable', False, str(e)[:120])
    if res:
        rep.add('A_result_readable', True, 'status=%s' % res.get('status'))
        pcs = res.get('points_by_series') or {}
        ok = all(int(pcs.get(n, -1)) == len(v) for n, v in by.items())
        rep.add('A_result_counts', ok, 'result=%s csv=%s' %
                (pcs, {n: len(v) for n, v in by.items()}))

    # ---------------- A0 独立真值复核 ----------------
    if truth_path and os.path.isfile(truth_path):
        truth = json.load(open(truth_path, encoding='utf-8'))
        worst = 0.0
        nbad = 0
        nchk = 0
        miss = []
        span_x = abs(xmax - xmin) if None not in (xmin, xmax) else 1.0
        for nm, pts in truth.items():
            v = by.get(nm, [])
            if not v:
                miss.append(nm)
                continue
            isbar = mtypes.get(nm) == 'bar'
            for tp in pts:
                tx, ty = float(tp[0]), float(tp[1])
                if isbar:
                    cand = min(v, key=lambda r: abs(r['x'] - tx))
                    gy = cand['y']
                    ex = abs(cand['x'] - tx) / max(1e-9, span_x)
                else:
                    near = [r['y'] for r in v if abs(r['x'] - tx) <=
                            max(0.02 * span_x / 10.0, 1e-9)]
                    if not near:
                        nbad += 1
                        nchk += 1
                        continue
                    gy = sum(near) / len(near)
                    ex = 0.0
                if logmode and ty > 0 and gy > 0:
                    ey = abs(math.log10(gy) - math.log10(ty))
                    scale = abs(math.log10(ymax) - math.log10(ymin)) \
                        if None not in (ymin, ymax) and ymin > 0 else 1.0
                    rel = ey / max(1e-9, scale)
                else:
                    span_y = abs(ymax - ymin) if None not in (ymin, ymax) else 1.0
                    rel = abs(gy - ty) / max(1e-9, span_y)
                worst = max(worst, rel, ex)
                nchk += 1
                if rel > TRUTH_REL_TOL and abs(gy - ty) > TRUTH_ABS_TOL:
                    nbad += 1
        rep.add('A0_truth_series_present', not miss, 'missing=%s' % miss)
        rep.add('A0_truth_values', nchk > 0 and nbad == 0,
                'checked=%d bad=%d worst_rel=%.4g (tol=%.3g)' %
                (nchk, nbad, worst, TRUTH_REL_TOL))

    return rep, (EXIT_FAIL if rep.fails else EXIT_OK)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print('usage: audit_digitize.py <out_dir> [--meta m.json] [--truth t.json]')
        return EXIT_BLOCKED
    out_dir = argv[0]
    meta = truth = None
    i = 1
    while i < len(argv):
        if argv[i] == '--meta' and i + 1 < len(argv):
            meta = argv[i + 1]
            i += 2
        elif argv[i] == '--truth' and i + 1 < len(argv):
            truth = argv[i + 1]
            i += 2
        else:
            i += 1
    rep, code = audit(out_dir, meta, truth)
    for it in rep.items:
        print('%s %-34s %s' % ('PASS' if it['ok'] else 'FAIL',
                               it['code'], it['detail']))
    d = rep.dump()
    # 审计报告落盘 + 写进 result.json.verification（平台统一约定：可核验记录）
    import json as _json
    d['source'] = 'audit_digitize'
    d['exit_code'] = code
    with open(os.path.join(out_dir, 'audit_report.json'), 'w',
              encoding='utf-8') as fh:
        _json.dump(d, fh, ensure_ascii=False, indent=1, sort_keys=True)
    rp = os.path.join(out_dir, 'result.json')
    if os.path.isfile(rp):
        try:
            with open(rp, encoding='utf-8') as fh:
                res = _json.load(fh)
            res['verification'] = {'audit_report': 'audit_report.json',
                                   'passed': d['passed'], 'total': d['total'],
                                   'failed': d['failed'],
                                   'all_pass': d['failed'] == 0}
            with open(rp, 'w', encoding='utf-8') as fh:
                _json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)
        except (OSError, ValueError):
            pass
    print('audit: %d/%d passed, %d failed -> exit %d' %
          (d['passed'], d['total'], d['failed'], code))
    return code


if __name__ == '__main__':
    sys.exit(main())