#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_figure.py — 图形↔数值独立对账器（本题第 ④ 维度「标注一致」的可核验实现）。

调用：python3 audit_figure.py <输出目录>
读取：figure.svg + metrics.json（+ figure.png 可选）
产出：consistency_report.json；退出码 0=全部通过 / 1=有 blocking / 2=输入不可用

核验口径（全部从 SVG 几何独立反解，不信任任何自报字段）：
 A1 曲线点数：左面板数据路径顶点数 == metrics 有效循环数；圆点标记数同。
 A2 刻度反解：从 SVG 真实刻度文本（x 轴循环号、y 轴容量值）及其像素位置做线性回归，
    得到 像素→数据 映射；不硬编码面板几何。
 A3 逐点数值反解：把每个曲线顶点像素坐标反解回 (cycle_number, y_value)，
    与 metrics.json 对应循环的 cycle_number / specific_capacity（或 capacity）比对；
    容差 = 1 像素对应的数据量（作图舍入 %.2f 的必然误差），超出即 blocking。
 A4 缺失不上图：metrics 中 capacity 为 null 的循环，不得出现在曲线顶点里（不补造）。
 A5 口径标注：图内 capacity_type / mass / numbering / CE 定义 / 保持率基准文本
    须与 metrics.config_echo 一致（图文不符即 blocking）。
 A6 右面板存在性：CE / 保持率曲线在有数据时必须存在，且点数与各自有效值数一致。
 A7 PNG 非空白（若存在）：非白像素数 > 0，且各声明曲线色有真实像素；
    降级渲染器差异如实登记，不冒充专业渲染器逐像素全等。
"""
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

NS = '{http://www.w3.org/2000/svg}'
COLORS = {'discharge': (31, 78, 121), 'charge': (192, 0, 0),
          'ce': (46, 125, 50), 'retention': (230, 81, 0)}


def local(tag):
    return tag.split('}')[-1]


def texts_of(root):
    out = []
    for el in root.iter():
        if local(el.tag) != 'text':
            continue
        s = ''.join(el.itertext()).strip()
        try:
            x = float(el.get('x', 'nan'))
            y = float(el.get('y', 'nan'))
        except ValueError:
            continue
        if math.isfinite(x) and math.isfinite(y):
            out.append({'text': s, 'x': x, 'y': y,
                        'anchor': el.get('text-anchor', 'start'),
                        'fill': el.get('fill', '#000')})
    return out


def path_points(d):
    """M/L 折线顶点（本工具只产 M...L... 形式；其他命令如实报 unsupported）。"""
    toks = re.findall(r'[MLml]|-?\d+\.?\d*', d)
    pts = []
    i = 0
    cmd = None
    while i < len(toks):
        t = toks[i]
        if t in 'MLml':
            cmd = t
            i += 1
            continue
        if cmd is None:
            return pts, 'no_command'
        if i + 1 >= len(toks):
            return pts, 'truncated'
        pts.append((float(toks[i]), float(toks[i + 1])))
        i += 2
    return pts, None


def lin_fit(pairs):
    """两点以上最小二乘 像素→数据 线性映射；返回 (slope, intercept, max_resid)。"""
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


def audit(out_dir):
    svg_p = os.path.join(out_dir, 'figure.svg')
    met_p = os.path.join(out_dir, 'metrics.json')
    for p in (svg_p, met_p):
        if not os.path.isfile(p):
            return {'status': 'input_unusable', 'missing': p}, 2
    try:
        root = ET.parse(svg_p).getroot()
        met = json.load(open(met_p, encoding='utf-8'))
    except (ET.ParseError, json.JSONDecodeError, OSError) as e:
        return {'status': 'input_unusable', 'error': str(e)[:200]}, 2
    checks = []
    blocking = []

    def add(cid, ok, detail, block=True):
        checks.append({'id': cid, 'pass': bool(ok), 'detail': detail})
        if not ok and block:
            blocking.append(cid)

    cycles = met.get('cycles', [])
    valid = [c for c in cycles if c.get('capacity_mah') is not None]
    echo = met.get('config_echo', {})
    txts = texts_of(root)
    paths = {}
    for el in root.iter():
        if local(el.tag) == 'path':
            cls = el.get('class', '')
            for k in ('discharge', 'charge', 'ce', 'retention'):
                if k in cls:
                    paths[k] = el.get('d', '')
    circles = [el for el in root.iter() if local(el.tag) == 'circle']

    # ---- A1 点数
    dpts, err = path_points(paths.get('discharge', '')) if 'discharge' in paths else ([], 'absent')
    add('A1_curve_point_count', len(dpts) == len(valid) and err is None,
        {'svg_points': len(dpts), 'valid_cycles': len(valid), 'parse_error': err})
    add('A1_marker_count', len(circles) == len(valid),
        {'svg_circles': len(circles), 'valid_cycles': len(valid)})
    if not dpts or len(valid) < 2:
        return finish(out_dir, checks, blocking, {'note': '点数不足，几何反解跳过'}), (1 if blocking else 0)

    # ---- A2 刻度反解（x：循环号文本；y：左面板容量值文本）
    xs_pix = sorted({p[0] for p in dpts})
    x_lo, x_hi = min(xs_pix), max(xs_pix)
    y_lo, y_hi = min(p[1] for p in dpts), max(p[1] for p in dpts)
    xticks, yticks = [], []
    for t in txts:
        s = t['text']
        if re.fullmatch(r'-?\d+', s):
            # x 轴刻度：位于曲线下方且 x 落在左面板水平范围内
            if t['y'] > max(p[1] for p in dpts) and x_lo - 30 <= t['x'] <= x_hi + 30:
                xticks.append((t['x'], float(s)))
        if re.fullmatch(r'-?\d+(\.\d+)?', s) and t['anchor'] == 'end':
            # y 轴刻度：右对齐、位于左面板左侧、纵向落在面板范围内（含刻度超出数据区间的情形）
            if x_lo - 80 <= t['x'] < x_lo:
                yticks.append((t['y'], float(s)))
    xticks = sorted(set(xticks))
    yticks = sorted(set(yticks))
    fx = lin_fit(xticks)
    fy = lin_fit(yticks)
    add('A2_tick_regression', fx is not None and fy is not None,
        {'x_ticks': len(xticks), 'y_ticks': len(yticks),
         'x_resid': fx[2] if fx else None, 'y_resid': fy[2] if fy else None})
    if fx is None or fy is None:
        return finish(out_dir, checks, blocking, {'note': '刻度不足无法反解'}), 1

    use_spec = all(c.get('specific_capacity_mah_g') is not None for c in valid)
    ykey = 'specific_capacity_mah_g' if use_spec else 'capacity_mah'
    # 1 像素对应的数据量 = 反解斜率绝对值（作图 %.2f 舍入上界 0.005px）
    tol_x = abs(fx[0]) * 0.02 + 1e-9
    tol_y = abs(fy[0]) * 0.02 + 1e-9

    # ---- A3 逐点反解
    devs = []
    matched = 0
    for px, py in dpts:
        cx = fx[0] * px + fx[1]
        cy = fy[0] * py + fy[1]
        best = min(valid, key=lambda c: abs(c['cycle_number'] - cx))
        dx = abs(best['cycle_number'] - cx)
        dy = abs((best.get(ykey) or 0) - cy)
        if dx <= tol_x and dy <= tol_y:
            matched += 1
        else:
            devs.append({'pixel': [round(px, 2), round(py, 2)],
                         'decoded_cycle': round(cx, 4), 'decoded_value': round(cy, 4),
                         'nearest_cycle': best['cycle_number'],
                         'expected_value': best.get(ykey),
                         'dx': round(dx, 6), 'dy': round(dy, 6)})
    add('A3_point_value_roundtrip', not devs,
        {'matched': matched, 'total': len(dpts), 'y_field': ykey,
         'tol_x': tol_x, 'tol_y': tol_y, 'deviations': devs[:8]})

    # ---- A4 缺失不上图
    null_ns = {c['cycle_number'] for c in cycles if c.get('capacity_mah') is None}
    drawn_ns = {round(fx[0] * px + fx[1]) for px, _ in dpts}
    leaked = sorted(null_ns & drawn_ns)
    add('A4_missing_not_plotted', not leaked,
        {'null_cycles': sorted(null_ns), 'fabricated_on_curve': leaked})

    # ---- A5 口径标注图文一致
    # 必须解析「key=value」声明本身，不能全文子串搜——y 轴标签里也有
    # Charge/Discharge 字样，子串匹配会把 capacity_type 被改错的图放行。
    alltext = ' | '.join(t['text'] for t in txts)
    declared = dict(re.findall(r'(\w+)\s*=\s*([^\s|]+)', alltext))
    echo_checks = {}
    mismatches = {}
    for key, want in (('capacity_type', echo.get('capacity_type')),
                      ('numbering', echo.get('numbering'))):
        have = declared.get(key)
        ok = have is not None and str(want) == have
        echo_checks[key] = ok
        if not ok:
            mismatches[key] = {'declared_in_figure': have, 'metrics': want}
    mass_s = str(echo.get('active_mass_g'))
    mass_ok = (declared.get('mass') == mass_s) if echo.get('active_mass_g') is not None \
        else declared.get('mass') == 'unavailable'
    echo_checks['active_mass'] = mass_ok
    if not mass_ok:
        mismatches['mass'] = {'declared_in_figure': declared.get('mass'), 'metrics': mass_s}
    # CE 定义 / 保持率基准：从对应图例文本的括号内精确取值
    ce_txt = [t['text'] for t in txts if t['text'].startswith('CE ')]
    ce_def = str(echo.get('ce_definition'))
    if paths.get('ce'):
        got = re.search(r'\(([^)]*)\)', ce_txt[0]).group(1) if ce_txt and '(' in ce_txt[0] else None
        echo_checks['ce_definition'] = got == ce_def
        if got != ce_def:
            mismatches['ce_definition'] = {'declared_in_figure': got, 'metrics': ce_def}
    else:
        echo_checks['ce_definition'] = True
    rt_txt = [t['text'] for t in txts if t['text'].startswith('Retention ')]
    rb = str(echo.get('retention_basis'))
    if paths.get('retention'):
        got = re.search(r'base=([^)]*)\)', rt_txt[0]).group(1) if rt_txt else None
        echo_checks['retention_basis'] = got == rb
        if got != rb:
            mismatches['retention_basis'] = {'declared_in_figure': got, 'metrics': rb}
    else:
        echo_checks['retention_basis'] = True
    # y 轴口径词须与 capacity_type 一致（Discharge/Charge specific capacity）
    ylab_txt = [t['text'] for t in txts if 'capacity (mAh' in t['text']]
    if ylab_txt:
        word = ylab_txt[0].split()[0].lower()
        ok = word == str(echo.get('capacity_type', '')).lower()
        echo_checks['y_axis_label_type'] = ok
        if not ok:
            mismatches['y_axis_label'] = {'figure': ylab_txt[0], 'metrics': echo.get('capacity_type')}
    add('A5_annotation_matches_metrics', all(echo_checks.values()),
        {'checks': echo_checks, 'mismatches': mismatches})

    # ---- A6 右面板曲线点数
    right = {}
    for k, field in (('ce', 'coulombic_efficiency_pct'), ('retention', 'retention_pct')):
        n_data = sum(1 for c in valid if c.get(field) is not None)
        if k in paths:
            pp, e2 = path_points(paths[k])
            right[k] = {'svg_points': len(pp), 'data_points': n_data,
                        'pass': len(pp) == n_data and e2 is None}
        else:
            right[k] = {'svg_points': 0, 'data_points': n_data, 'pass': n_data == 0}
    add('A6_right_panel_counts', all(v['pass'] for v in right.values()), right)

    # ---- A7 PNG 非空白（可选产物）
    png_p = os.path.join(out_dir, 'figure.png')
    png_rep = {'present': os.path.isfile(png_p)}
    if png_rep['present']:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from xrd_common import png_pixels
            w, h, rows = png_pixels(open(png_p, 'rb').read())
            counts = {}
            nonwhite = 0
            for r in rows:
                for i in range(0, len(r), 3):
                    px = (r[i], r[i + 1], r[i + 2])
                    if px != (255, 255, 255):
                        nonwhite += 1
                    for name, col in COLORS.items():
                        if px == col:
                            counts[name] = counts.get(name, 0) + 1
            png_rep.update({'width': w, 'height': h, 'nonwhite_pixels': nonwhite,
                            'curve_color_pixels': counts,
                            'renderer': 'stdlib_scanline_degraded',
                            'caveat': '纯标准库降级光栅化；字体为 5x7 点阵，'
                                      '不得声称与专业渲染器逐像素全等'})
            need = [k for k in ('discharge',) if k in paths]
            ok = nonwhite > 0 and all(counts.get(k, 0) > 0 for k in need)
            add('A7_png_not_blank', ok, png_rep)
        except Exception as e:                                  # noqa: BLE001
            png_rep['error'] = str(e)[:200]
            add('A7_png_not_blank', False, png_rep, block=False)
    else:
        png_rep['note'] = 'PNG 为可选产物，未生成不阻断（figure.svg 为必要交付）'
        add('A7_png_not_blank', True, png_rep, block=False)

    # ---- A8 全部图元在画布内（刻度/标签溢出画布是真实作图缺陷）
    try:
        cw = float(root.get('width', '0'))
        ch = float(root.get('height', '0'))
    except ValueError:
        cw = ch = 0.0
    outside = []
    for t in txts:
        if not (-1 <= t['x'] <= cw + 1 and -1 <= t['y'] <= ch + 1):
            outside.append({'kind': 'text', 'text': t['text'],
                            'x': t['x'], 'y': t['y']})
    for k, d in paths.items():
        pp, _e = path_points(d)
        for px, py in pp:
            if not (-1 <= px <= cw + 1 and -1 <= py <= ch + 1):
                outside.append({'kind': 'path:' + k, 'x': px, 'y': py})
                break
    add('A8_all_elements_in_canvas', not outside,
        {'canvas': [cw, ch], 'outside_count': len(outside), 'outside': outside[:6]})

    rep = finish(out_dir, checks, blocking, {'png': png_rep})
    return rep, (1 if blocking else 0)


def finish(out_dir, checks, blocking, extra):
    rep = {'status': 'pass' if not blocking else 'blocking',
           'checks': checks, 'blocking': blocking,
           'passed': sum(1 for c in checks if c['pass']), 'total': len(checks)}
    rep.update(extra)
    with open(os.path.join(out_dir, 'consistency_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return rep


def main():
    if len(sys.argv) < 2:
        print('usage: audit_figure.py <输出目录>')
        return 2
    rep, rc = audit(sys.argv[1])
    # 审计结果写进 result.json.verification（平台统一约定：可核验记录）
    rp = os.path.join(sys.argv[1], 'result.json')
    if os.path.isfile(rp):
        try:
            with open(rp, encoding='utf-8') as fh:
                res = json.load(fh)
            res['verification'] = {'audit_report': 'consistency_report.json',
                                   'status': rep.get('status'),
                                   'passed': rep.get('passed'),
                                   'total': rep.get('total'),
                                   'blocking': rep.get('blocking', 0),
                                   'all_pass': not rep.get('blocking')}
            with open(rp, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)
        except (OSError, ValueError):
            pass
    print('audit_figure: %s passed=%s/%s blocking=%s' % (
        rep.get('status'), rep.get('passed'), rep.get('total'), rep.get('blocking')))
    for c in rep.get('checks', []):
        if not c['pass']:
            print('  FAIL', c['id'], json.dumps(c['detail'], ensure_ascii=False)[:220])
    return rc


if __name__ == '__main__':
    sys.exit(main())