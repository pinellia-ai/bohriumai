#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 零参数自动发现实测（自包含，自己造最小输入）。

为什么必须测这个：S06 拿 0 分的直接原因是公开集不含 case.json，
Skill 只写占位符导致 AI 不知道往哪写产物。本题必须证明
**没有 case.json、文件名无线索、输入嵌套**时也能跑通并落到默认目录。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'edit_region.py')
if not os.path.isfile(SCRIPT):
    SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'edit_region.py'))

W, H = 400, 300
PATCH = (300, 60, 340, 88)


def make_inputs(d, nested=False, plain_names=False):
    """造真实风格最小输入：坐标轴 + 网格 + 图例色块 + 版本链。"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    rng = np.random.RandomState(5)
    fig = plt.figure(figsize=(W / 100.0, H / 100.0), dpi=100)
    ax = fig.add_axes([0.14, 0.16, 0.55, 0.72])
    x = rng.uniform(0, 5, 40)
    ax.scatter(x, 1.7 * x + rng.normal(0, 1.1, 40), s=18, c='#2ca02c',
               edgecolors='none')
    ax.grid(True, lw=0.4, alpha=0.5)
    ax.set_xlabel('x'); ax.set_ylabel('y')
    tmp = os.path.join(d, '_ax.png')
    fig.savefig(tmp, dpi=100, facecolor='white')
    plt.close(fig)
    im = Image.open(tmp).convert('RGB').resize((W, H), Image.LANCZOS)
    os.remove(tmp)
    dr = ImageDraw.Draw(im)
    dr.rectangle([290, 40, 390, 120], fill=(252, 252, 252), outline=(90, 90, 90))
    dr.rectangle(list(PATCH), fill=(44, 160, 44), outline=(60, 60, 60))
    dr.text((300, 96), 'grp A', fill=(30, 30, 30))
    sub = os.path.join(d, 'assets', 'round2') if nested else d
    os.makedirs(sub, exist_ok=True)
    n_v1 = 'img_a.png' if plain_names else 'v1.png'
    n_v2 = 'img_b.png' if plain_names else 'v2.png'
    n_cur = 'img_c.png' if plain_names else 'current.png'
    im.save(os.path.join(sub, n_v2), 'PNG')
    im.save(os.path.join(sub, n_cur), 'PNG')
    im.save(os.path.join(sub, n_v1), 'PNG')
    vers = {'versions': [
        {'id': 'v1', 'file': n_v1, 'confirmed': True, 'order': 1},
        {'id': 'v2', 'file': n_v2, 'parent': 'v1', 'confirmed': True, 'order': 2},
        {'id': 'cur', 'file': n_cur, 'parent': 'v1', 'confirmed': False, 'order': 3}]}
    vn = 'hist.json' if plain_names else 'versions.json'
    json.dump(vers, open(os.path.join(sub, vn), 'w', encoding='utf-8'),
              ensure_ascii=False)
    ed = {'base_version': 'v2',
          'edits': [{'id': 'lg', 'kind': 'recolor',
                     'target': list(PATCH), 'color': '#ff7f0e'}],
          'protect': [[20, 20, 270, 280]]}
    en = 'req.json' if plain_names else 'edit.json'
    json.dump(ed, open(os.path.join(sub, en), 'w', encoding='utf-8'),
              ensure_ascii=False)
    return sub, en, vn


def run(cwd, args, out_env=None):
    e = dict(os.environ)
    e.pop('OUTPUT_DIR', None)
    if out_env:
        e['OUTPUT_DIR'] = out_env
    return subprocess.run([sys.executable, SCRIPT] + args,
                          capture_output=True, text=True, cwd=cwd, env=e)


def main():
    if not os.path.isfile(SCRIPT):
        print('SKIP 找不到 edit_region.py')
        return 1
    fails = []
    n = 0
    root = tempfile.mkdtemp(prefix='g03_auto_')

    def check(name, ok, extra=''):
        nonlocal n
        n += 1
        print('%s %-34s %s' % ('PASS' if ok else 'FAIL', name, extra))
        if not ok:
            fails.append(name + ' ' + extra)

    # 1 平铺 + 有 case.json + 零参数
    d = os.path.join(root, 't1'); os.makedirs(d)
    make_inputs(d)
    out = os.path.join(d, 'out')
    json.dump({'case_id': 'T1', 'output_root': out,
               'output_contract': {
                   'figure': {'type': 'path', 'required': True, 'value': 'figure.png'},
                   'comparison': {'type': 'path', 'required': True,
                                  'value': 'before_after.png'},
                   'changes': {'type': 'path', 'required': True,
                               'value': 'changes.md'}}},
              open(os.path.join(d, 'case.json'), 'w', encoding='utf-8'))
    p = run(d, [])
    ok = p.returncode == 0 and os.path.isfile(os.path.join(out, 'result.json'))
    check('flat_with_case_zeroarg', ok, 'rc=%d' % p.returncode)

    # 2 **无 case.json** → 必须落 OUTPUT_DIR 且契约齐全
    d = os.path.join(root, 't2'); os.makedirs(d)
    make_inputs(d)
    out = os.path.join(d, 'output')
    p = run(d, [], out_env=out)
    rj = os.path.join(out, 'result.json')
    ok = p.returncode == 0 and os.path.isfile(rj)
    if ok:
        r = json.load(open(rj, encoding='utf-8'))
        ok = all(os.path.isfile(str(r.get(k) or '')) for k in
                 ('figure', 'comparison', 'changes'))
    check('no_case_json_env_outdir', ok, 'rc=%d' % p.returncode)

    # 3 嵌套目录
    d = os.path.join(root, 't3'); os.makedirs(d)
    make_inputs(d, nested=True)
    out = os.path.join(d, 'output')
    p = run(d, [], out_env=out)
    check('nested_inputs', p.returncode == 0 and
          os.path.isfile(os.path.join(out, 'figure.png')), 'rc=%d' % p.returncode)

    # 4 文件名无线索（img_a/hist.json/req.json）
    d = os.path.join(root, 't4'); os.makedirs(d)
    make_inputs(d, plain_names=True)
    out = os.path.join(d, 'output')
    p = run(d, [], out_env=out)
    ok = p.returncode == 0
    if ok:
        r = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        ok = (r.get('base_selection') or {}).get('chosen') == 'v2'
    check('opaque_filenames', ok, 'rc=%d' % p.returncode)

    # 5 显式两参数
    d = os.path.join(root, 't5'); os.makedirs(d)
    sub, en, vn = make_inputs(d)
    out = os.path.join(d, 'o5')
    p = run(d, [os.path.join(sub, en), out, '--versions', os.path.join(sub, vn)])
    check('explicit_two_args', p.returncode == 0 and
          os.path.isfile(os.path.join(out, 'figure.png')), 'rc=%d' % p.returncode)

    # 6 显式参数 + flags 顺序打乱
    p = run(d, ['--versions', os.path.join(sub, vn),
                os.path.join(sub, en), out])
    check('flags_before_positional', p.returncode == 0, 'rc=%d' % p.returncode)

    # 7 空输入 → blocked 且退出码 2，不崩栈
    d = os.path.join(root, 't7'); os.makedirs(d)
    out = os.path.join(d, 'output')
    p = run(d, [], out_env=out)
    rj = os.path.join(out, 'result.json')
    ok = p.returncode == 2 and os.path.isfile(rj) and 'Traceback' not in p.stderr
    if ok:
        ok = json.load(open(rj, encoding='utf-8')).get('reason') == 'inputs_not_discovered'
    check('empty_input_blocked', ok, 'rc=%d' % p.returncode)

    # 8 只有图片没有修改说明 → blocked，不许瞎改
    d = os.path.join(root, 't8'); os.makedirs(d)
    Image.new('RGB', (W, H), (255, 255, 255)).save(os.path.join(d, 'v1.png'))
    out = os.path.join(d, 'output')
    p = run(d, [], out_env=out)
    check('images_only_blocked', p.returncode == 2 and
          'Traceback' not in p.stderr, 'rc=%d' % p.returncode)

    # 9 修改说明坏 JSON → blocked
    d = os.path.join(root, 't9'); os.makedirs(d)
    make_inputs(d)
    open(os.path.join(d, 'edit.json'), 'w').write('{broken')
    out = os.path.join(d, 'output')
    p = run(d, [os.path.join(d, 'edit.json'), out])
    ok = p.returncode == 2 and 'Traceback' not in p.stderr
    check('broken_edit_json_blocked', ok, 'rc=%d' % p.returncode)

    # 10 自动发现选对指定版本（不是 current）
    d = os.path.join(root, 't10'); os.makedirs(d)
    make_inputs(d)
    out = os.path.join(d, 'output')
    p = run(d, [], out_env=out)
    ok = p.returncode == 0
    if ok:
        r = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        ok = (r['inheritance'].get('base_matches_requested') is True
              and r['inheritance'].get('chosen_version') == 'v2')
    check('auto_chooses_specified_version', ok, 'rc=%d' % p.returncode)

    shutil.rmtree(root, ignore_errors=True)
    print('\n%d/%d PASS' % (n - len(fails), n))
    if fails:
        for f in fails:
            print('FAIL ' + f)
        return 1
    print('AUTODISCOVER ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())