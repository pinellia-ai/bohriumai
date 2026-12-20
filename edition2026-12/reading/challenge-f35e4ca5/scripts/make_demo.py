#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""demo_f35e4ca5 — 合成演示（非正式案例答案）：科研图表解析三器实测。

生成：
  good/fig1.png        真实 PNG（纯标准库 zlib+struct 手写，640x480，双 panel：
                       左线性轴动力学曲线 + 右对数轴光谱）
  good/table1.csv      原表 1（CSV，5 行 4 列）
  good/table2.md       原表 2（Markdown 管道表，4 行 3 列）
  good/caption.json    图注（含单位词面/领域标签更正素材）
  good/workorder.json  必做对象：1 图 + 全部原表；图注引用 Fig. 2b/Fig. 3 未给像素
  good/reading.json    读数自报（锚点/系列/reading_path/三级结论）——映射由脚本生成
  good/data.csv        提取数据（与 reading_path 同口径）
  good/extracted.json  原表提取自报（行列数/单元格值从真实源文件截取）
  good/image_meta.json 由 image_meta.py 真实探测产出
  bad/                 坏例（隔离埋点，避免判据分支互相掩盖）

所有数值由映射公式真实计算，assert 自检；不预造正式案例答案。
"""
import csv
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
# SELFTEST_OUT 纪律：演示产物（含 PNG）绝不落包内，一律写临时/外部目录
OUT_ROOT = os.environ.get('SELFTEST_OUT') or tempfile.mkdtemp(prefix='rd_f35_demo_')
GOOD = os.path.join(OUT_ROOT, 'good')
BAD = os.path.join(OUT_ROOT, 'bad')
SCRIPTS = os.path.dirname(os.path.abspath(__file__))   # 包内 scripts/ 自身

W, H = 640, 480


def make_png(path, width, height, draw):
    """纯标准库手写真实 PNG：RGB 8-bit，逐行 filter 0。draw(x,y)->(r,g,b)。"""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(draw(x, y))

    def chunk(typ, data):
        c = struct.pack('>I', len(data)) + typ + data
        return c + struct.pack('>I', zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    blob = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))
    with open(path, 'wb') as fh:
        fh.write(blob)
    return blob


# ---- 轴锚点定义（左 panel 线性；右 panel x 对数） ----
# 左 panel：x 像素 80→300 对应 0→50 s；y 像素 400→100 对应 0→100 mV
LX = (80, 0.0, 300, 50.0)
LY = (400, 0.0, 100, 100.0)
# 右 panel：x 像素 380→600 对应 1→1000 nm（log10 0→3）；y 像素 400→100 对应 0→1.0 a.u.
RX = (380, 1.0, 600, 1000.0)
RY = (400, 0.0, 100, 1.0)


def lin_map(p, p0, v0, p1, v1):
    return v0 + (p - p0) / (p1 - p0) * (v1 - v0)


def log_map(p, p0, v0, p1, v1):
    f = (p - p0) / (p1 - p0)
    return 10 ** (math.log10(v0) + f * (math.log10(v1) - math.log10(v0)))


def main():
    for d in (GOOD, BAD):
        if os.path.isdir(d):
            shutil.rmtree(d)  # 仅限本脚本自建演示目录
        os.makedirs(d)

    # ---- 真实 PNG：白底 + 坐标轴线 + 数据点标记（左蓝右红） ----
    left_pts_px = [(100, 370), (140, 331), (180, 289), (220, 250), (260, 211), (290, 178)]
    right_pts_px = [(380, 370), (453, 310), (527, 250), (600, 190)]

    def draw(x, y):
        # 坐标轴（左 panel x 轴 y=400, y 轴 x=80；右 panel x 轴 y=400, y 轴 x=380）
        if y == 400 and (80 <= x <= 300 or 380 <= x <= 600):
            return (0, 0, 0)
        if x == 80 and 100 <= y <= 400:
            return (0, 0, 0)
        if x == 380 and 100 <= y <= 400:
            return (0, 0, 0)
        for px, py in left_pts_px:
            if abs(x - px) <= 2 and abs(y - py) <= 2:
                return (31, 78, 121)
        for px, py in right_pts_px:
            if abs(x - px) <= 2 and abs(y - py) <= 2:
                return (192, 0, 0)
        return (255, 255, 255)

    png_blob = make_png(os.path.join(GOOD, 'fig1.png'), W, H, draw)

    # ---- 原表（真实文件） ----
    t1 = [['sample', 'time_s', 'signal_mV', 'sd_mV'],
          ['S1', '4.5', '10.0', '0.8'],
          ['S2', '13.6', '23.0', '1.1'],
          ['S3', '22.7', '37.0', '1.4'],
          ['S4', '31.8', '50.0', '1.2']]
    with open(os.path.join(GOOD, 'table1.csv'), 'w', newline='', encoding='utf-8') as fh:
        csv.writer(fh).writerows(t1)
    t2 = [['peak', 'wavelength_nm', 'intensity_au'],
          ['P1', '1.0', '0.10'],
          ['P2', '10.0', '0.30'],
          ['P3', '100.0', '0.50']]
    with open(os.path.join(GOOD, 'table2.md'), 'w', encoding='utf-8') as fh:
        fh.write('| ' + ' | '.join(t2[0]) + ' |\n')
        fh.write('|---|---|---|\n')
        for row in t2[1:]:
            fh.write('| ' + ' | '.join(row) + ' |\n')

    # ---- 图注与工单 ----
    caption = {
        'caption_text': ('Figure 1. (a) Kinetics of signal rise over time (s), signal in mV, '
                         'error bars denote ±SD. (b) Emission spectrum, wavelength in nm '
                         '(log scale), intensity in a.u. See also Fig. 2b and Fig. 3 for '
                         'control experiments.'),
        'domain_label': 'electrochemistry',
        'figure_type_label': 'bar_chart',
        'material_domain': 'photocatalysis',
        'material_figure_type': 'line_and_spectrum',
        'label_corrected': True,
    }
    json.dump(caption, open(os.path.join(GOOD, 'caption.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    workorder = {
        'case_id': 'demo-f35e4ca5',
        'required_image': 'fig1.png',
        'required_tables': [
            {'table_id': 'Table 1', 'file': 'table1.csv'},
            {'table_id': 'Table 2', 'file': 'table2.md'},
        ],
        'caption_figure_refs': ['Fig. 1', 'Fig. 2b', 'Fig. 3'],
        'provided_images': ['fig1.png'],
        'provided_figure_refs': ['Fig. 1'],
    }
    json.dump(workorder, open(os.path.join(GOOD, 'workorder.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---- reading.json：映射由脚本真实计算 ----
    def series_points(name, pts_px, xmap, ymap, xaxis, yaxis):
        pts = []
        for px, py in pts_px:
            xv = xmap(px)
            yv = ymap(py)
            pts.append({'pixel': {'x': px, 'y': py},
                        'result': {'x': round(xv, 6), 'y': round(yv, 6)}})
        return pts

    lx = lambda p: lin_map(p, *LX)
    ly = lambda p: lin_map(p, *LY)
    rx = lambda p: log_map(p, *RX)
    ry = lambda p: lin_map(p, *RY)
    s1 = series_points('kinetics', left_pts_px, lx, ly, 'x', 'y')
    s2 = series_points('spectrum', right_pts_px, rx, ry, 'x2', 'y2')

    reading_path = []
    data_rows = []
    for sname, pts in (('kinetics', s1), ('spectrum', s2)):
        for i, p in enumerate(pts):
            reading_path.append({
                'item': '%s#%d' % (sname, i), 'series': sname, 'point_index': i,
                'pixel': p['pixel'], 'result': p['result'], 'region': 'data',
                'how': '两端刻度锚点标定后按轴类型映射复算',
            })
            data_rows.append({'series': sname, 'x': p['result']['x'], 'y': p['result']['y']})

    reading = {
        'case_id': 'demo-f35e4ca5',
        'figure': {'file': 'fig1.png', 'width': W, 'height': H},
        'axes': [
            {'axis': 'x', 'name': 'Time', 'type': 'linear', 'unit': 's',
             'ticks': {'start': 0, 'step': 10, 'values': [0, 10, 20, 30, 40, 50]},
             'anchors': [{'pixel': LX[0], 'value': LX[1]}, {'pixel': LX[2], 'value': LX[3]}]},
            {'axis': 'y', 'name': 'Signal', 'type': 'linear', 'unit': 'mV',
             'ticks': {'start': 0, 'step': 20, 'values': [0, 20, 40, 60, 80, 100]},
             'anchors': [{'pixel': LY[0], 'value': LY[1]}, {'pixel': LY[2], 'value': LY[3]}]},
            {'axis': 'x2', 'name': 'Wavelength', 'type': 'log', 'unit': 'nm',
             'ticks': {'values': [1, 10, 100, 1000]},
             'anchors': [{'pixel': RX[0], 'value': RX[1]}, {'pixel': RX[2], 'value': RX[3]}]},
            {'axis': 'y2', 'name': 'Intensity', 'type': 'linear', 'unit': 'a.u.',
             'ticks': {'start': 0, 'step': 0.25, 'values': [0, 0.25, 0.5, 0.75, 1.0]},
             'anchors': [{'pixel': RY[0], 'value': RY[1]}, {'pixel': RY[2], 'value': RY[3]}]},
        ],
        'series': [
            {'name': 'kinetics', 'x_axis': 'x', 'y_axis': 'y',
             'points_extracted': len(s1), 'source_region': 'data',
             'precision_note': '像素分辨率约 0.23 s / 0.33 mV'},
            {'name': 'spectrum', 'x_axis': 'x2', 'y_axis': 'y2',
             'points_extracted': len(s2), 'source_region': 'data',
             'precision_note': '对数轴，像素分辨率约 0.013 decade'},
        ],
        'reading_path': reading_path,
        'trend_conclusions': [
            {'text': '信号随时间单调上升', 'grade': 'direct',
             'evidence': '左 panel 数据点 y 随 x 递增（6 点）'},
            {'text': '光谱强度随波长增加而增强，近似幂律', 'grade': 'inference',
             'evidence': '右 panel 4 点在 log 轴上近似等间隔上升',
             'inference_chain': 'log-x 下等像素间隔≈等比波长，y 线性上升→log-log 线性→幂律'},
            {'text': 'Fig. 2b 对照实验结果无法判断', 'grade': 'undetermined',
             'reason': '未提供像素，仅图注引用'},
        ],
    }
    # 自检：映射复算与自报一致
    for rp in reading_path:
        sdef = next(s for s in reading['series'] if s['name'] == rp['series'])
        xax = next(a for a in reading['axes'] if a['axis'] == sdef['x_axis'])
        yax = next(a for a in reading['axes'] if a['axis'] == sdef['y_axis'])
        for coord, ax in (('x', xax), ('y', yax)):
            an = ax['anchors']
            f = lin_map if ax['type'] == 'linear' else log_map
            cv = f(rp['pixel'][coord], an[0]['pixel'], an[0]['value'],
                   an[1]['pixel'], an[1]['value'])
            assert abs(cv - rp['result'][coord]) <= max(abs(cv), 1e-9) * 1e-3, (rp, coord, cv)
    json.dump(reading, open(os.path.join(GOOD, 'reading.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    with open(os.path.join(GOOD, 'data.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['series', 'x', 'y'])
        w.writeheader()
        w.writerows(data_rows)

    # ---- extracted.json：单元格值从真实源文件截取（值在源自检） ----
    cells1 = []
    for r in range(1, len(t1) + 1):
        for c in range(1, len(t1[0]) + 1):
            cells1.append({'r': r, 'c': c, 'value': t1[r - 1][c - 1]})
    cells2 = []
    for r in range(1, len(t2) + 1):
        for c in range(1, len(t2[0]) + 1):
            cells2.append({'r': r, 'c': c, 'value': t2[r - 1][c - 1]})
    extracted = {
        'tables': [
            {'table_id': 'Table 1', 'file': 'table1.csv',
             'rows_extracted': len(t1), 'cols_extracted': len(t1[0]), 'cells': cells1},
            {'table_id': 'Table 2', 'file': 'table2.md',
             'rows_extracted': len(t2), 'cols_extracted': len(t2[0]), 'cells': cells2},
        ],
        'image_series': [{'name': 'kinetics', 'figure_ref': 'Fig. 1'},
                         {'name': 'spectrum', 'figure_ref': 'Fig. 1'}],
        'gaps': [
            {'figure_ref': 'Fig. 2b', 'reason': 'pixels_not_provided', 'constructed': False,
             'note': '图注引用但未提供像素，无法解析，非本任务隐藏要求，不构造数据'},
            {'figure_ref': 'Fig. 3', 'reason': 'pixels_not_provided', 'constructed': False,
             'note': '图注引用但未提供像素，无法解析，非本任务隐藏要求，不构造数据'},
        ],
    }
    json.dump(extracted, open(os.path.join(GOOD, 'extracted.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---- image_meta.py 真实探测 ----
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'image_meta.py'),
                        '--image', os.path.join(GOOD, 'fig1.png'), '--out', GOOD],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    meta = json.load(open(os.path.join(GOOD, 'image_meta.json'), encoding='utf-8'))
    assert meta['images'][0]['width'] == W and meta['images'][0]['height'] == H
    assert meta['images'][0]['sha256'] == hashlib.sha256(png_blob).hexdigest()

    # ---- 坏例（隔离埋点） ----
    # R 坏例：用 good 的 meta/caption/csv，只改 reading（映射错/单位错/像素越界/结论缺证据）
    bad_reading = json.loads(json.dumps(reading))
    bad_reading['reading_path'][0]['result']['x'] = 99.9          # 映射复算不符
    bad_reading['axes'][0]['unit'] = 'ms'                          # 单位量级错（图注是 s）
    bad_reading['reading_path'][1]['pixel']['x'] = 900             # 像素越界 >640
    bad_reading['trend_conclusions'][0]['evidence'] = ''           # direct 无证据
    bad_reading['axes'][2]['type'] = 'linear'                      # 对数轴当线性
    json.dump(bad_reading, open(os.path.join(BAD, 'reading.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for f in ('image_meta.json', 'caption.json', 'data.csv'):
        shutil.copy2(os.path.join(GOOD, f), os.path.join(BAD, f))
    # T/G 坏例：用 good 的 workorder/meta，改 extracted（行数错/单元格改值/缺口构造/漏表）
    bad_ext = json.loads(json.dumps(extracted))
    bad_ext['tables'][0]['rows_extracted'] = 9                     # 行数自报≠重抽
    bad_ext['tables'][0]['cells'][6]['value'] = '999.9'            # 单元格值不在源
    bad_ext['gaps'][0]['constructed'] = True                       # 缺口构造
    bad_ext['gaps'][0]['data_csv'] = 'fabricated.csv'
    bad_ext['image_series'].append({'name': 'ghost', 'figure_ref': 'Fig. 2b'})  # 缺口混入系列
    bad_ext['tables'] = bad_ext['tables'][:1]                      # 漏 Table 2
    json.dump(bad_ext, open(os.path.join(BAD, 'extracted.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for f in ('workorder.json', 'image_meta.json'):
        shutil.copy2(os.path.join(GOOD, f), os.path.join(BAD, f))
    os.makedirs(os.path.join(BAD, 'tables'), exist_ok=True)
    for f in ('table1.csv', 'table2.md'):
        shutil.copy2(os.path.join(GOOD, f), os.path.join(BAD, 'tables', f))
    os.makedirs(os.path.join(GOOD, 'tables'), exist_ok=True)
    for f in ('table1.csv', 'table2.md'):
        shutil.copy2(os.path.join(GOOD, f), os.path.join(GOOD, 'tables', f))

    print('demo built: png=%dx%d bytes=%d tables=2 gaps=2 reading_paths=%d' % (
        W, H, len(png_blob), len(reading_path)))


if __name__ == '__main__':
    main()