#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实风格测试图生成器（matplotlib 渲染，抗锯齿/网格/图例/刻度外置）。

目的：检验 digitize.py 在**真实科研图**上的鲁棒性。
本地 demo 图是像素级理想图（无抗锯齿、无网格、无图例），
平台隐藏案例必然是真实绘图库渲染 —— 这是 graphics 全 0 的头号怀疑点。

产出每个案例：plot.png + meta.json（无 plot_frame，逼脚本自动检测）+ truth.json
"""
import json
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
COLORS = ['#d62728', '#1f77b4', '#2ca02c', '#ff7f0e']


def save(case, fig, meta, truth):
    d = os.path.join(HERE, case)
    os.makedirs(d, exist_ok=True)
    fig.savefig(os.path.join(d, 'plot.png'), dpi=100)
    plt.close(fig)
    json.dump(meta, open(os.path.join(d, 'meta.json'), 'w'),
              ensure_ascii=False, indent=1)
    json.dump(truth, open(os.path.join(d, 'truth.json'), 'w'),
              ensure_ascii=False, indent=1)
    print('built', case)


def case_linear_grid():
    """线性双系列 + 网格 + 图例（图例色块会污染颜色聚类）。"""
    x = np.linspace(0, 10, 60)
    y1 = 20 + 6 * x + 5 * np.sin(x)
    y2 = 80 - 3 * x
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.plot(x, y1, color=COLORS[0], lw=2, label='S1')
    ax.plot(x, y2, color=COLORS[1], lw=2, label='S2')
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 100)
    ax.set_xlabel('Time (h)')
    ax.set_ylabel('Signal (a.u.)')
    ax.grid(True, ls='--', alpha=0.5)
    ax.legend(loc='upper right')
    meta = {
        'title': 'real linear with grid and legend',
        'x_axis': {'label': 'Time (h)', 'type': 'linear', 'min': 0.0,
                   'max': 10.0, 'ticks': [0, 2, 4, 6, 8, 10]},
        'y_axis': {'label': 'Signal (a.u.)', 'type': 'linear', 'min': 0.0,
                   'max': 100.0, 'ticks': [0, 20, 40, 60, 80, 100]},
        'series': [{'name': 'S1', 'color': COLORS[0], 'type': 'line'},
                   {'name': 'S2', 'color': COLORS[1], 'type': 'line'}],
    }
    truth = {'S1': [[float(a), float(b)] for a, b in zip(x, y1)],
             'S2': [[float(a), float(b)] for a, b in zip(x, y2)]}
    save('real_linear_grid', fig, meta, truth)


def case_log():
    """对数纵轴 + 网格（含次刻度线）。"""
    x = np.linspace(1, 100, 50)
    y1 = 1e-3 * x ** 2
    y2 = 5e-2 * x
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.plot(x, y1, color=COLORS[0], lw=2, label='S1')
    ax.plot(x, y2, color=COLORS[1], lw=2, label='S2')
    ax.set_yscale('log')
    ax.set_xlim(0, 100)
    ax.set_ylim(1e-3, 1e2)
    ax.set_xlabel('Dose')
    ax.set_ylabel('Response')
    ax.grid(True, which='both', ls=':', alpha=0.4)
    ax.legend()
    meta = {
        'title': 'real log y',
        'x_axis': {'label': 'Dose', 'type': 'linear', 'min': 0.0,
                   'max': 100.0, 'ticks': [0, 20, 40, 60, 80, 100]},
        'y_axis': {'label': 'Response', 'type': 'log10', 'min': 1e-3,
                   'max': 1e2, 'ticks': [1e-3, 1e-2, 1e-1, 1, 10, 100]},
        'series': [{'name': 'S1', 'color': COLORS[0], 'type': 'line'},
                   {'name': 'S2', 'color': COLORS[1], 'type': 'line'}],
    }
    truth = {'S1': [[float(a), float(b)] for a, b in zip(x, y1)],
             'S2': [[float(a), float(b)] for a, b in zip(x, y2)]}
    save('real_log_grid', fig, meta, truth)


def case_bars():
    """分组竖棒 + 网格 + 图例。"""
    labels = [0, 1, 2, 3]
    a = [12.0, 25.0, 31.0, 18.0]
    b = [20.0, 15.0, 28.0, 35.0]
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    w = 0.35
    ax.bar([i - w / 2 for i in labels], a, width=w, color=COLORS[0], label='A')
    ax.bar([i + w / 2 for i in labels], b, width=w, color=COLORS[1], label='B')
    ax.set_xlim(-0.6, 3.6)
    ax.set_ylim(0, 40)
    ax.set_xlabel('Group')
    ax.set_ylabel('Count')
    ax.grid(True, axis='y', ls='--', alpha=0.5)
    ax.legend()
    meta = {
        'title': 'real grouped bars',
        'x_axis': {'label': 'Group', 'type': 'linear', 'min': -0.6,
                   'max': 3.6, 'ticks': [0, 1, 2, 3]},
        'y_axis': {'label': 'Count', 'type': 'linear', 'min': 0.0,
                   'max': 40.0, 'ticks': [0, 10, 20, 30, 40]},
        'series': [{'name': 'A', 'color': COLORS[0], 'type': 'bar'},
                   {'name': 'B', 'color': COLORS[1], 'type': 'bar'}],
    }
    truth = {'A': [[float(i - w / 2), v] for i, v in zip(labels, a)],
             'B': [[float(i + w / 2), v] for i, v in zip(labels, b)]}
    save('real_bars_grid', fig, meta, truth)


def case_fraction():
    """纵轴按坐标框高度比例（0-1 归一化，无真实单位）。"""
    x = np.linspace(0, 1, 40)
    y1 = 0.2 + 0.6 * x
    y2 = 0.8 - 0.5 * x ** 2
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.plot(x, y1, color=COLORS[0], lw=2, label='S1')
    ax.plot(x, y2, color=COLORS[2], lw=2, label='S2')
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel('Normalized position')
    ax.set_ylabel('Fraction of frame height')
    ax.grid(True, alpha=0.4)
    ax.legend()
    meta = {
        'title': 'real fraction y',
        'x_axis': {'label': 'Normalized position', 'type': 'linear',
                   'min': 0.0, 'max': 1.0, 'ticks': [0, 0.25, 0.5, 0.75, 1]},
        'y_axis': {'label': 'Fraction of frame height', 'type': 'fraction',
                   'min': 0.0, 'max': 1.0, 'ticks': [0, 0.25, 0.5, 0.75, 1]},
        'series': [{'name': 'S1', 'color': COLORS[0], 'type': 'line'},
                   {'name': 'S2', 'color': COLORS[2], 'type': 'line'}],
    }
    truth = {'S1': [[float(a), float(b)] for a, b in zip(x, y1)],
             'S2': [[float(a), float(b)] for a, b in zip(x, y2)]}
    save('real_fraction', fig, meta, truth)


def case_no_spines():
    """去掉上/右边框（seaborn 风格）——坐标框检测只有两条边。"""
    x = np.linspace(0, 5, 40)
    y = 3 * x + 2
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.plot(x, y, color=COLORS[1], lw=2.5, label='S1')
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 20)
    ax.set_xlabel('X')
    ax.set_ylabel('Y')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    meta = {
        'title': 'real open spines',
        'x_axis': {'label': 'X', 'type': 'linear', 'min': 0.0, 'max': 5.0,
                   'ticks': [0, 1, 2, 3, 4, 5]},
        'y_axis': {'label': 'Y', 'type': 'linear', 'min': 0.0, 'max': 20.0,
                   'ticks': [0, 5, 10, 15, 20]},
        'series': [{'name': 'S1', 'color': COLORS[1], 'type': 'line'}],
    }
    truth = {'S1': [[float(a), float(b)] for a, b in zip(x, y)]}
    save('real_open_spines', fig, meta, truth)


def case_jpg():
    """真实 JPEG 压缩（抗锯齿 + 压缩伪影双重考验）。"""
    x = np.linspace(0, 10, 50)
    y1 = 10 + 8 * x
    y2 = 90 - 6 * x
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.plot(x, y1, color=COLORS[0], lw=2, label='S1')
    ax.plot(x, y2, color=COLORS[1], lw=2, label='S2')
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 100)
    ax.set_xlabel('Time')
    ax.set_ylabel('Value')
    ax.grid(True, alpha=0.4)
    ax.legend()
    d = os.path.join(HERE, 'real_jpg')
    os.makedirs(d, exist_ok=True)
    png_tmp = os.path.join(d, '_tmp.png')
    fig.savefig(png_tmp, dpi=100)
    plt.close(fig)
    from PIL import Image
    Image.open(png_tmp).convert('RGB').save(
        os.path.join(d, 'plot.jpg'), quality=90)
    os.remove(png_tmp)
    meta = {
        'title': 'real jpeg',
        'x_axis': {'label': 'Time', 'type': 'linear', 'min': 0.0, 'max': 10.0,
                   'ticks': [0, 2, 4, 6, 8, 10]},
        'y_axis': {'label': 'Value', 'type': 'linear', 'min': 0.0,
                   'max': 100.0, 'ticks': [0, 20, 40, 60, 80, 100]},
        'series': [{'name': 'S1', 'color': COLORS[0], 'type': 'line'},
                   {'name': 'S2', 'color': COLORS[1], 'type': 'line'}],
    }
    json.dump(meta, open(os.path.join(d, 'meta.json'), 'w'), indent=1)
    json.dump({'S1': [[float(a), float(b)] for a, b in zip(x, y1)],
               'S2': [[float(a), float(b)] for a, b in zip(x, y2)]},
              open(os.path.join(d, 'truth.json'), 'w'), indent=1)
    print('built real_jpg')


if __name__ == '__main__':
    case_linear_grid()
    case_log()
    case_bars()
    case_fraction()
    case_no_spines()
    case_jpg()
    print('ALL BUILT')