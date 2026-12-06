#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 不变量测试：全部用**第三方独立核验**，不采信脚本自报的 pass 字段。

A 保护区逐像素：拿 base 与 figure 直接比，目标区外必须零改动。
B 版本陷阱探针（本题命门）：
    - 正解（base=v2）产物必须保住 v2 的已确认修改（panel A 绿）；
    - 故意误用 current.png 跑同一 edit，产物 panel A 必须退回蓝
      → 证明"选错底图会丢改动"这一判据**不是空转**；
    - 且脚本在指定 v2 时确实读了 v2 的文件哈希。
C 跨种子字节一致：PYTHONHASHSEED 不同，四件产物哈希必须全等。
D 素材替换真实性：产物目标区必须与输入素材缩放后逐像素接近（未捏造）。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
def _find(name):
    """三级探测：同目录 > ../scripts > 开发期 outputs 路径。
    包内 selftest 与 scripts 是平级目录，复制出去也能跑。"""
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (os.path.join(here, name),
              os.path.join(here, '..', 'scripts', name),
              os.path.join(here, '..', name),
              os.path.abspath(os.path.join(here, '..', '..', 'outputs',
                                           'challenge-0000dcf9', 'scripts', name))):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)
SCRIPT = _find('edit_region.py')
PANEL_A = (60, 60, 470, 620)
PATCH = [(790, 130, 830, 158), (790, 180, 830, 208), (790, 230, 830, 258)]


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def arr(p):
    return np.asarray(Image.open(p).convert('RGB'), dtype=np.int16)


def run(scen, out, env=None, edit='edit.json'):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run([sys.executable, SCRIPT, os.path.join(scen, edit), out,
                           '--versions', os.path.join(scen, 'versions.json')],
                          capture_output=True, text=True, cwd=scen, env=e)


def mean_rgb(a, bb):
    x0, y0, x1, y1 = bb
    s = a[y0:y1, x0:x1]
    return [float(s[:, :, k].mean()) for k in range(3)]


def greenness(a, bb):
    """panel A 的绿优势度：G 通道相对 R/B 的超出量。真实像素统计。"""
    m = mean_rgb(a, bb)
    return m[1] - (m[0] + m[2]) / 2.0


def main():
    fails = []
    good = os.path.join(ROOT, 'good_specified_version')
    out = os.path.join(good, 'out')
    run(good, out)
    res = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))

    # ---------------- A 保护区逐像素（第三方）
    nA = 0
    for name in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, name)
        if not name.startswith('good_') or not os.path.isdir(d):
            continue
        o = os.path.join(d, 'out')
        run(d, o)
        r = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        bp = r['base_selection']['path']
        A, B = arr(bp), arr(os.path.join(o, 'figure.png'))
        if A.shape != B.shape:
            fails.append('A %s 画布尺寸变了' % name)
            nA += 1
            continue
        diff = (A != B).any(axis=2)
        inside = np.zeros(diff.shape, dtype=bool)
        for bb in (r['pixel_guard'].get('target_boxes') or []):
            x0, y0, x1, y1 = bb
            inside[y0:y1, x0:x1] = True
        nout = int((diff & ~inside).sum())
        if nout:
            fails.append('A %s 目标区外改动 %d 像素' % (name, nout))
        else:
            nA += 1
    print('A 保护区逐像素：%d 场景零改动' % nA)

    # ---------------- B 版本陷阱探针
    v2 = arr(os.path.join(good, 'v2.png'))
    cur = arr(os.path.join(good, 'current.png'))
    fig = arr(os.path.join(out, 'figure.png'))
    g_v2, g_cur, g_fig = (greenness(v2, PANEL_A), greenness(cur, PANEL_A),
                          greenness(fig, PANEL_A))
    print('B panel A 绿优势度：v2=%.2f current=%.2f figure=%.2f'
          % (g_v2, g_cur, g_fig))
    if not (g_v2 > 1.0 and g_cur < 0.5):
        fails.append('B 探针材料无效：v2/current 的 panel A 差异不够显著')
    if abs(g_fig - g_v2) > 0.01:
        fails.append('B 正解未继承 v2 的已确认修改（panel A 绿优势度 %.2f != %.2f）'
                     % (g_fig, g_v2))
    # panel A 必须逐像素等于 v2（本轮只改图例）
    x0, y0, x1, y1 = PANEL_A
    if not np.array_equal(v2[y0:y1, x0:x1], fig[y0:y1, x0:x1]):
        fails.append('B panel A 未逐像素继承 v2')
    # 故意误用 current：必须丢改动（证明判据非空转）
    trap = os.path.join(ROOT, '_trap_current')
    os.makedirs(trap, exist_ok=True)
    for fn in os.listdir(good):
        if fn.endswith('.png') or fn == 'versions.json':
            shutil.copy(os.path.join(good, fn), os.path.join(trap, fn))
    ej = json.load(open(os.path.join(good, 'edit.json'), encoding='utf-8'))
    ej['base_version'] = 'v3-current'
    json.dump(ej, open(os.path.join(trap, 'edit.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    run(trap, os.path.join(trap, 'out'))
    tfig = arr(os.path.join(trap, 'out', 'figure.png'))
    g_trap = greenness(tfig, PANEL_A)
    print('B 误用 current 的产物 panel A 绿优势度=%.2f（应≈current %.2f）'
          % (g_trap, g_cur))
    if g_trap > 0.5:
        fails.append('B 判据空转：误用 current 竟然也保住了绿（探针失效）')
    if abs(g_trap - g_cur) > 0.01:
        fails.append('B 误用 current 的产物与 current 不一致，探针对照不成立')
    # 指定 v2 时哈希对账
    if res['inheritance'].get('base_sha256') != sha(os.path.join(good, 'v2.png')):
        fails.append('B 底图哈希 != v2.png')
    if res['inheritance'].get('requested_file_sha256') != sha(os.path.join(good, 'v2.png')):
        fails.append('B 指定版本文件哈希对账失败')

    # ---------------- C 跨种子字节一致
    files = ('figure.png', 'before_after.png', 'changes.md', 'result.json')
    nC = 0
    for name in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, name)
        if not name.startswith('good_') or not os.path.isdir(d):
            continue
        hs = []
        for seed in ('1', '999'):
            o = os.path.join(d, '_seed' + seed)
            p = run(d, o, {'PYTHONHASHSEED': seed})
            if p.returncode not in (0, 1):
                fails.append('C %s seed=%s rc=%d' % (name, seed, p.returncode))
            row = []
            for f in files:
                fp = os.path.join(o, f)
                if not os.path.isfile(fp):
                    row.append(None)
                elif f.endswith('.png'):
                    # 图像比**原始字节**，一个像素都不许差
                    row.append(sha(fp))
                else:
                    # 文本里含输出目录绝对路径，两次跑的目录名不同属预期差异，
                    # 归一化后再比 —— 否则测的是路径而不是可复现性。
                    t = open(fp, encoding='utf-8').read().replace(o, '<OUT>')
                    row.append(hashlib.sha256(t.encode('utf-8')).hexdigest())
            hs.append(tuple(row))
        if hs[0] != hs[1]:
            bad = [files[i] for i in range(len(files)) if hs[0][i] != hs[1][i]]
            fails.append('C %s 跨种子不一致: %s' % (name, bad))
        else:
            nC += 1
    print('C 跨种子字节一致：%d 场景四件全等' % nC)

    # ---------------- D 素材替换真实性
    ad = os.path.join(ROOT, 'good_asset_replace')
    run(ad, os.path.join(ad, 'out'))
    ar = json.load(open(os.path.join(ad, 'out', 'result.json'), encoding='utf-8'))
    bb = ar['pixel_guard']['target_boxes'][0]
    x0, y0, x1, y1 = bb
    asset = Image.open(os.path.join(ad, 'asset_marker.png')).convert('RGB')
    asset = asset.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    want = np.asarray(asset, dtype=np.int16)
    got = arr(os.path.join(ad, 'out', 'figure.png'))[y0:y1, x0:x1]
    err = float(np.abs(want - got).max())
    print('D 素材替换目标区与输入素材最大通道差=%.1f' % err)
    if err > 2:
        fails.append('D 目标区与输入素材不一致（可能捏造），max_err=%.1f' % err)

    print('')
    if fails:
        for f in fails:
            print('FAIL ' + f)
        print('\nINVARIANCE FAIL (%d)' % len(fails))
        return 1
    print('INVARIANCE ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())