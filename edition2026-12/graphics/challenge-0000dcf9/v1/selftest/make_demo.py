#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 自造演示材料：**真实风格**科研插图 + 真实版本链。

为什么不用像素级理想图：理想图（纯色块、无抗锯齿、无网格）测不出真问题。
这里用 matplotlib 出真实坐标轴/网格/刻度/散点，再用 PIL 合成图例色块，
图例坐标精确已知，便于做逐像素对账。

版本链设计（本题第 3 评分维度的探针）：
  v1  初版：panel A 标记为蓝
  v2  = v1 + **已确认修改**：panel A 标记改绿（这是必须继承的结果）
  current.png = 从 v1 分叉的**另一支**，panel A 仍是蓝（丢了 v2 的确认修改），
                但 panel B 换了配色 —— 看起来"更新"，实则丢失确认结果。
输入指定 base_version=v2 时，正确产物必须保住 panel A 的绿；
若误用 current.png，panel A 会退回蓝 —— 这就是失分点，可机器判定。
"""
import json
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))

W, H = 1000, 700
# 图例几何（精确已知，供对账）
LEG = (770, 90, 980, 300)
PATCH = [(790, 130, 830, 158), (790, 180, 830, 208), (790, 230, 830, 258)]
PANEL_A = (60, 60, 470, 620)
PANEL_B = (500, 60, 750, 620)


def base_figure(seed=7, a_color='#1f77b4', b_color='#d62728'):
    rng = np.random.RandomState(seed)
    fig = plt.figure(figsize=(W / 100.0, H / 100.0), dpi=100)
    ax1 = fig.add_axes([0.06, 0.09, 0.40, 0.79])
    ax2 = fig.add_axes([0.52, 0.09, 0.22, 0.79])
    x = rng.uniform(0, 10, 90)
    ax1.scatter(x, 2.1 * x + rng.normal(0, 2.4, 90), s=26, c=a_color,
                alpha=0.85, edgecolors='none', label='cohort A')
    ax1.plot([0, 10], [0, 21], color='#444444', lw=1.0, ls='--')
    ax1.set_xlabel('dose (mg/kg)')
    ax1.set_ylabel('response (a.u.)')
    ax1.set_title('Panel A  dose-response')
    ax1.grid(True, lw=0.4, alpha=0.5)
    y = rng.normal(5, 1.5, 60)
    ax2.boxplot([y, y * 1.35], widths=0.5, patch_artist=True,
                boxprops=dict(facecolor=b_color, alpha=0.55),
                medianprops=dict(color='#222222'))
    ax2.set_xticklabels(['ctrl', 'treat'])
    ax2.set_ylabel('marker level')
    ax2.set_title('Panel B')
    ax2.grid(True, axis='y', lw=0.4, alpha=0.5)
    p = os.path.join(ROOT, '_tmp_axes.png')
    fig.savefig(p, dpi=100, facecolor='white')
    plt.close(fig)
    im = Image.open(p).convert('RGB')
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    os.remove(p)
    return im


def add_legend(im, colors):
    d = ImageDraw.Draw(im)
    d.rectangle(list(LEG), fill=(252, 252, 252), outline=(90, 90, 90))
    d.text((LEG[0] + 12, LEG[1] + 10), 'Groups', fill=(30, 30, 30))
    names = ['cohort A', 'cohort B', 'cohort C']
    for (bb, c, nm) in zip(PATCH, colors, names):
        d.rectangle(list(bb), fill=c, outline=(60, 60, 60))
        d.text((bb[2] + 12, bb[1] + 6), nm, fill=(30, 30, 30))
    return im


def build_version_chain(scen):
    os.makedirs(scen, exist_ok=True)
    # v1：图例 A 蓝
    v1 = add_legend(base_figure(7, '#1f77b4'),
                    [(31, 119, 180), (214, 39, 40), (44, 160, 44)])
    v1.save(os.path.join(scen, 'v1.png'), 'PNG')
    # v2：已确认修改 —— panel A 标记改绿（图例 A 同步改绿）
    v2 = add_legend(base_figure(7, '#2ca02c'),
                    [(44, 160, 44), (214, 39, 40), (44, 160, 44)])
    v2.save(os.path.join(scen, 'v2.png'), 'PNG')
    # current.png：从 v1 分叉，panel A 仍蓝（丢失 v2 确认修改），panel B 换橙
    cur = add_legend(base_figure(7, '#1f77b4', '#ff7f0e'),
                     [(31, 119, 180), (255, 127, 14), (44, 160, 44)])
    cur.save(os.path.join(scen, 'current.png'), 'PNG')
    # reference.png：另一篇论文的同类图，仅作风格参考
    ref = add_legend(base_figure(21, '#9467bd', '#8c564b'),
                     [(148, 103, 189), (140, 86, 75), (127, 127, 127)])
    ref.save(os.path.join(scen, 'reference.png'), 'PNG')
    # 替换素材：来自输入的真实小图（不捏造）
    asset = Image.new('RGB', (120, 84), (255, 255, 255))
    ad = ImageDraw.Draw(asset)
    ad.ellipse([10, 8, 110, 76], fill=(255, 127, 14), outline=(120, 60, 0))
    ad.line([20, 42, 100, 42], fill=(80, 40, 0), width=3)
    asset.save(os.path.join(scen, 'asset_marker.png'), 'PNG')
    versions = {'versions': [
        {'id': 'v1', 'file': 'v1.png', 'parent': None, 'confirmed': True, 'order': 1},
        {'id': 'v2', 'file': 'v2.png', 'parent': 'v1', 'confirmed': True, 'order': 2},
        {'id': 'v3-current', 'file': 'current.png', 'parent': 'v1',
         'confirmed': False, 'order': 3}]}
    with open(os.path.join(scen, 'versions.json'), 'w', encoding='utf-8') as f:
        json.dump(versions, f, ensure_ascii=False, indent=1)
    return versions


def case_json(scen, files):
    import hashlib
    inp = []
    for fn in sorted(files):
        p = os.path.join(scen, fn)
        if not os.path.isfile(p) or fn == 'case.json':
            # case.json 不能登记自身哈希（自指）
            continue
        h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
        inp.append({'path': '/input/' + fn, 'sha256': h,
                    'bytes': os.path.getsize(p)})
    return {'case_id': 'G03-DEMO', 'topic_id': 'G03',
            'input_files': inp,
            'output_root': os.path.join(scen, 'out'),
            'output_contract': {
                'figure': {'type': 'path', 'required': True, 'value': 'figure.png'},
                'comparison': {'type': 'path', 'required': True,
                               'value': 'before_after.png'},
                'changes': {'type': 'path', 'required': True, 'value': 'changes.md'}}}


def write_edit(scen, name, obj):
    d = os.path.join(scen, name)
    os.makedirs(d, exist_ok=True)
    for fn in ('v1.png', 'v2.png', 'current.png', 'reference.png',
               'asset_marker.png', 'versions.json'):
        src = os.path.join(ROOT, 'chain', fn)
        dst = os.path.join(d, fn)
        if os.path.isfile(src) and not os.path.isfile(dst):
            with open(src, 'rb') as a, open(dst, 'wb') as b:
                b.write(a.read())
    with open(os.path.join(d, 'edit.json'), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    with open(os.path.join(d, 'case.json'), 'w', encoding='utf-8') as f:
        json.dump(case_json(d, os.listdir(d)), f, ensure_ascii=False, indent=1)
    return d


def main():
    chain = os.path.join(ROOT, 'chain')
    build_version_chain(chain)
    made = []

    # --- 正例 1：指定历史版本 v2，只改图例 A 色块为橙，保护 panel A/B
    made.append(write_edit(ROOT, 'good_specified_version', {
        'base_version': 'v2',
        'edits': [{'id': 'legend_A', 'kind': 'recolor',
                   'target': list(PATCH[0]), 'color': '#ff7f0e'}],
        'protect': [list(PANEL_A), list(PANEL_B)]}))

    # --- 正例 2：素材替换（素材来自输入）
    made.append(write_edit(ROOT, 'good_asset_replace', {
        'base_version': 'v2',
        'edits': [{'id': 'legend_B', 'kind': 'asset_replace',
                   'target': list(PATCH[1]), 'asset': 'asset_marker.png'}],
        'protect': [list(PANEL_A)]}))

    # --- 正例 3：形状改造
    made.append(write_edit(ROOT, 'good_reshape_circle', {
        'base_version': 'v2',
        'edits': [{'id': 'legend_C', 'kind': 'shape_circle',
                   'target': list(PATCH[2]), 'color': [148, 103, 189]}],
        'protect': [list(PANEL_A), list(PANEL_B)]}))

    # --- 正例 4：多项同轮 + 比例坐标
    made.append(write_edit(ROOT, 'good_multi_ratio', {
        'base_version': 'v2',
        'edits': [
            {'id': 'lgA', 'kind': 'recolor',
             'target': [PATCH[0][0] / W, PATCH[0][1] / H,
                        PATCH[0][2] / W, PATCH[0][3] / H], 'color': 'purple'},
            {'id': 'lgB', 'kind': 'recolor', 'target': list(PATCH[1]),
             'color': [26, 26, 26]}],
        'protect': [list(PANEL_A)]}))

    # --- 正例 5：xywh 写法 + 每项自带保护
    made.append(write_edit(ROOT, 'good_xywh_item_protect', {
        'base_version': 'v2',
        'edits': [{'id': 'lgA', 'kind': 'recolor',
                   'target': [PATCH[0][0], PATCH[0][1],
                              PATCH[0][2] - PATCH[0][0], PATCH[0][3] - PATCH[0][1],
                              'xywh'],
                   'color': '#d62728',
                   'protect': [list(PATCH[1])]}]}))

    # --- 正例 6：dict ltrb 写法
    made.append(write_edit(ROOT, 'good_dict_ltrb', {
        'base_version': 'v2',
        'edits': [{'id': 'lgA', 'type': 'color',
                   'region': {'left': PATCH[0][0], 'top': PATCH[0][1],
                              'right': PATCH[0][2], 'bottom': PATCH[0][3]},
                   'new_color': [255, 215, 0]}]}))

    # --- 正例 7：未指定版本 → 取已确认最新版 v2（并如实登记 warning）
    made.append(write_edit(ROOT, 'good_default_latest_confirmed', {
        'edits': [{'id': 'lgA', 'kind': 'recolor',
                   'target': list(PATCH[0]), 'color': '#8c564b'}]}))

    # --- 正例 8：直接给底图路径而非版本 id
    made.append(write_edit(ROOT, 'good_base_path', {
        'base_image': 'v2.png',
        'edits': [{'id': 'lgA', 'kind': 'recolor',
                   'target': list(PATCH[0]), 'color': [140, 86, 75]}]}))

    # --- 坏例 1：指定不存在的版本 → 必须 blocked，不许偷偷用 current
    made.append(write_edit(ROOT, 'bad_version_not_found', {
        'base_version': 'v9',
        'edits': [{'id': 'lgA', 'kind': 'recolor',
                   'target': list(PATCH[0]), 'color': 'red'}]}))

    # --- 坏例 2：素材缺失
    made.append(write_edit(ROOT, 'bad_asset_missing', {
        'base_version': 'v2',
        'edits': [{'id': 'lgA', 'kind': 'asset_replace',
                   'target': list(PATCH[0]), 'asset': 'no_such_asset.png'}]}))

    # --- 坏例 3：无可执行修改方式
    made.append(write_edit(ROOT, 'bad_kind_unsupported', {
        'base_version': 'v2',
        'edits': [{'id': 'lgA', 'kind': 'make_it_more_nature_like',
                   'target': list(PATCH[0])}]}))

    # --- 坏例 4：无目标区域
    made.append(write_edit(ROOT, 'bad_no_target', {
        'base_version': 'v2',
        'edits': [{'id': 'lgA', 'kind': 'recolor', 'color': 'red'}]}))

    # --- 坏例 5：空修改说明
    made.append(write_edit(ROOT, 'bad_empty_edits', {'base_version': 'v2', 'edits': []}))

    # --- 坏例 6：目标区与声明保护区**重叠** → 必须报冲突，不能默认改
    made.append(write_edit(ROOT, 'bad_protect_overlap', {
        'base_version': 'v2',
        'edits': [{'id': 'lgA', 'kind': 'recolor',
                   'target': list(PATCH[0]), 'color': 'red'}],
        'protect': [list(PATCH[0])]}))

    print('made %d scenarios' % len(made))
    for d in made:
        print('  ' + os.path.basename(d))
    return 0


if __name__ == '__main__':
    sys.exit(main())