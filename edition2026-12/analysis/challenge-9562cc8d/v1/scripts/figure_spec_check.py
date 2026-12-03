#!/usr/bin/env python3
"""图表规格与编码合规审计（本题「编码防夸大 + 可读性 + 发表级导出」的量化门槛）。

用法:
    python3 figure_spec_check.py spec.json [--images fig1.png fig2.pdf ...]

spec.json（每个图一条）:
    {"figures":[{
      "id":"fig1","file":"fig1.png","data_type":"continuous|categorical|timeseries|multivariate|grouped",
      "purpose":"distribution|comparison|correlation|trend|composition",
      "chart":"bar|line|scatter|box|violin|heatmap|pie|stacked_bar|radar",
      "encoding":{"y_axis_starts_at_zero":true,"uses_area_for_magnitude":false,
                  "dual_axis":false,"log_scale":false,"n_categories":6},
      "labels":{"x_label":"Time","x_unit":"h","y_label":"Yield","y_unit":"%",
                "legend":true,"error_bar_defined":"SD, n=3","n_reported":3,
                "stat_method":"one-way ANOVA","caption_standalone":true},
      "style":{"min_font_pt":7,"palette":"colorblind_safe","grayscale_distinguishable":true,
               "panel_labels":true},
      "export":{"format":"png","dpi":300,"width_mm":85,"target":"single_column"}
    }]}

审计规则（每条给 PASS/WARN/FAIL + 依据）:
  R1 图型适配   pie/radar 用于 comparison/trend -> FAIL（角度/面积夸大差异）
  R2 零基线     bar 且 y 轴非零起点 -> FAIL（长度编码夸大）
  R3 面积编码   用面积表达数值大小 -> WARN（需改长度/位置编码）
  R4 双轴       dual_axis -> WARN（需说明两轴口径或拆分面板）
  R5 类别数     n_categories > 8 且用颜色区分 -> WARN（改分面或合并）
  R6 标注完整   轴标目/单位/图例/误差线定义/n/统计方法/独立图注 缺项逐条 FAIL
  R7 可读性     min_font_pt < 7 -> FAIL；非色盲友好或灰度不可辨 -> FAIL
  R8 导出规格   位图 dpi < 300 -> FAIL；单栏宽度 > 90mm 或双栏 > 190mm -> WARN
                矢量格式(pdf/svg/eps) 免 dpi 检查但需字体嵌入声明
若给了 --images，对真实位图读取像素尺寸与 DPI 元数据交叉核对（PNG 解析，无需第三方库）。

产物: figure_audit.csv（逐规则）、figure_summary.json（PASS/WARN/FAIL 计数与阻断项）、counts.json
存在 FAIL 时退出码 1（不得宣称发表级）。
"""
import argparse
import csv
import json
import os
import struct
import sys
from collections import Counter

COL_MAX = {'single_column': 90, 'double_column': 190, 'full_page': 190}


def png_info(path):
    """读 PNG 宽高与 pHYs DPI，纯标准库。非 PNG 返回 None。"""
    try:
        with open(path, 'rb') as f:
            head = f.read(8)
            if head != b'\x89PNG\r\n\x1a\n':
                return None
            w = h = None
            dpi = None
            while True:
                chunk = f.read(8)
                if len(chunk) < 8:
                    break
                ln, typ = struct.unpack('>I4s', chunk)
                data = f.read(ln)
                f.read(4)
                if typ == b'IHDR':
                    w, h = struct.unpack('>II', data[:8])
                elif typ == b'pHYs':
                    px, py, unit = struct.unpack('>IIB', data)
                    if unit == 1:
                        dpi = round(px * 0.0254, 1)
                elif typ == b'IEND':
                    break
            return {'width_px': w, 'height_px': h, 'dpi_meta': dpi}
    except OSError:
        return None


def audit(fig, images):
    out = []
    fid = fig.get('id', '?')
    chart = (fig.get('chart') or '').lower()
    purpose = (fig.get('purpose') or '').lower()
    enc = fig.get('encoding', {}) or {}
    lab = fig.get('labels', {}) or {}
    sty = fig.get('style', {}) or {}
    exp = fig.get('export', {}) or {}

    def add(rid, name, ok, note):
        out.append([fid, rid, name, ok, note])

    bad = chart in ('pie', 'radar') and purpose in ('comparison', 'trend')
    add('R1', 'chart_fit', 'FAIL' if bad else 'PASS',
        '%s 用于 %s 会以角度/面积夸大差异，改 bar/line/box' % (chart, purpose) if bad
        else '%s 适配 %s' % (chart, purpose))

    if chart in ('bar', 'stacked_bar'):
        z = enc.get('y_axis_starts_at_zero')
        add('R2', 'zero_baseline', 'PASS' if z else 'FAIL',
            '柱状图 y 轴必须零起点' if not z else 'y 轴零起点')
    else:
        add('R2', 'zero_baseline', 'PASS', '非长度编码图型，零基线不强制')

    add('R3', 'area_encoding', 'WARN' if enc.get('uses_area_for_magnitude') else 'PASS',
        '用面积表达数值大小易夸大，建议改长度/位置编码'
        if enc.get('uses_area_for_magnitude') else '未用面积编码数值')

    add('R4', 'dual_axis', 'WARN' if enc.get('dual_axis') else 'PASS',
        '双轴需说明两轴口径或拆分面板' if enc.get('dual_axis') else '单轴')

    nc = enc.get('n_categories') or 0
    add('R5', 'category_count', 'WARN' if nc > 8 else 'PASS',
        '类别数 %d > 8，颜色难辨，建议分面或合并' % nc if nc > 8 else '类别数 %d' % nc)

    need = [('x_label', 'x 轴标目'), ('x_unit', 'x 轴单位'), ('y_label', 'y 轴标目'),
            ('y_unit', 'y 轴单位'), ('error_bar_defined', '误差线定义'),
            ('n_reported', '样本量'), ('stat_method', '统计方法')]
    missing = [zh for k, zh in need if not lab.get(k)]
    if not lab.get('legend'):
        missing.append('图例')
    if not lab.get('caption_standalone'):
        missing.append('独立可读图注')
    add('R6', 'labels_complete', 'FAIL' if missing else 'PASS',
        '缺: ' + ', '.join(missing) if missing else '标注齐全')

    fp = sty.get('min_font_pt') or 0
    st = []
    if fp < 7:
        st.append('最小字号 %spt < 7pt' % fp)
    if sty.get('palette') != 'colorblind_safe':
        st.append('配色非色盲友好')
    if not sty.get('grayscale_distinguishable'):
        st.append('灰度不可辨')
    add('R7', 'readability', 'FAIL' if st else 'PASS', '; '.join(st) or '可读性达标')

    fmt = (exp.get('format') or '').lower()
    dpi = exp.get('dpi') or 0
    wmm = exp.get('width_mm') or 0
    target = exp.get('target') or 'single_column'
    ex = []
    if fmt in ('pdf', 'svg', 'eps'):
        if not exp.get('fonts_embedded'):
            ex.append('矢量格式需声明字体嵌入')
    elif dpi < 300:
        ex.append('位图 dpi=%s < 300' % dpi)
    lim = COL_MAX.get(target, 90)
    width_note = ''
    if wmm and wmm > lim:
        width_note = '宽度 %smm 超 %s 上限 %smm' % (wmm, target, lim)
    add('R8', 'export_spec', 'FAIL' if ex else 'PASS', '; '.join(ex) or '导出规格达标')
    add('R9', 'canvas_width', 'WARN' if width_note else 'PASS', width_note or '画布宽度匹配栏宽')

    if images:
        base = os.path.basename(fig.get('file') or '')
        match = [p for p in images if os.path.basename(p) == base]
        if match:
            info = png_info(match[0])
            if info:
                real = info.get('dpi_meta')
                ok = real is not None and real >= 300
                add('R10', 'actual_image_dpi', 'PASS' if ok else 'FAIL',
                    '实测 %sx%s px, DPI元数据=%s' % (info['width_px'], info['height_px'], real))
                if wmm and info.get('width_px'):
                    eff = round(info['width_px'] / (wmm / 25.4), 1)
                    add('R11', 'effective_dpi_at_width', 'PASS' if eff >= 300 else 'FAIL',
                        '按 %smm 实际输出宽度计算有效 dpi=%s' % (wmm, eff))
            else:
                add('R10', 'actual_image_dpi', 'WARN', '非 PNG 或无法读取元数据，需人工核验')
        else:
            add('R10', 'actual_image_dpi', 'WARN', '未提供对应图像文件，仅审计声明值')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('--images', nargs='*', default=[])
    a = ap.parse_args()
    figs = json.load(open(a.spec, encoding='utf-8')).get('figures', [])
    rows = []
    for f in figs:
        rows += audit(f, a.images)
    with open('figure_audit.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['figure_id', 'rule', 'check', 'result', 'note'])
        w.writerows(rows)
    c = Counter(r[3] for r in rows)
    blockers = [[r[0], r[1], r[4]] for r in rows if r[3] == 'FAIL']
    summary = {'figures': len(figs), 'checks': len(rows), 'counts': dict(c),
               'blocking_failures': blockers,
               'publication_ready': not blockers}
    json.dump(summary, open('figure_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump({'total': len(rows), 'parts': dict(c)},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('figure_audit.csv: %d figures, %d checks, %s' % (len(figs), len(rows), dict(c)))
    for b in blockers:
        print('  BLOCK %s %s: %s' % tuple(b))
    sys.exit(1 if blockers else 0)


if __name__ == '__main__':
    main()