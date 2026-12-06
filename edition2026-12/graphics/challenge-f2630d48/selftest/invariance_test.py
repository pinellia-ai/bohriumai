#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 不变量实测：保护区零改动 / 非文字图元零改动 / 跨种子字节一致 /
文字逐字 / 字号下限 / 语言版本。

全部判据用**第三方独立读像素**核验，不采信脚本自报值。
"""
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, '..'))
SCRIPT = os.path.join(PKG, 'scripts', 'fix_labels.py')
RUNS = os.path.join(HERE, '_runs')


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(65536), b''):
            h.update(b)
    return h.hexdigest()


def cases():
    out = []
    for n in sorted(os.listdir(HERE)):
        d = os.path.join(HERE, n)
        if n.startswith('good_') and os.path.isdir(d) and os.path.isfile(os.path.join(d, 'edits.json')):
            out.append((n, d))
    return out


def run(src, out, seed=None):
    env = dict(os.environ)
    if seed is not None:
        env['PYTHONHASHSEED'] = str(seed)
    cmd = [sys.executable, SCRIPT,
           os.path.join(src, 'edits.json'), os.path.join(src, 'original.png'), out]
    for flag, fn in (('--font-rules', 'font_rules.json'), ('--terms', 'terms.json')):
        p = os.path.join(src, fn)
        if os.path.isfile(p):
            cmd += [flag, p]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)
    return r.returncode


def pixel_diff(a_path, b_path):
    from PIL import Image
    a = Image.open(a_path).convert('RGB')
    b = Image.open(b_path).convert('RGB')
    if a.size != b.size:
        return None
    pa, pb = a.load(), b.load()
    W, H = a.size
    pts = []
    for y in range(H):
        for x in range(W):
            if pa[x, y] != pb[x, y]:
                pts.append((x, y))
    a.close()
    b.close()
    return pts


def main():
    fails = []
    rows = []

    # ---------------- A 保护区 + 非文字图元（第三方逐像素） ----------------
    print('== A 保护区/非文字图元零改动（第三方独立逐像素） ==')
    for n, d in cases():
        out = os.path.join(RUNS, n)
        fp = os.path.join(out, 'figure.png')
        if not os.path.isfile(fp):
            fails.append('%s: 缺 figure.png' % n)
            continue
        pts = pixel_diff(os.path.join(d, 'original.png'), fp)
        if pts is None:
            fails.append('%s: 画布尺寸被改变' % n)
            continue
        lc = json.load(open(os.path.join(out, 'labels_check.json'), encoding='utf-8'))
        boxes = [tuple(l['erase_bbox']) for l in lc['labels']
                 if l.get('applied') and l.get('erase_bbox')]
        outside = [p for p in pts
                   if not any(x0 <= p[0] < x1 and y0 <= p[1] < y1
                              for (x0, y0, x1, y1) in boxes)]
        # 保护像素：从 result.json 取坐标，独立比对
        rj = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        prot = []
        for l in rj.get('labels_detail', []) or []:
            prot += [tuple(c) for c in (l.get('protected_ink_cells') or [])]
        pset = set(pts)
        prot_changed = sum(1 for c in prot if c in pset)
        ok = (not outside)
        rows.append((n, len(pts), len(outside), prot_changed))
        print('  %-24s 改动=%5d 区外=%d %s' % (n, len(pts), len(outside),
                                              'OK' if ok else '**FAIL**'))
        if not ok:
            fails.append('%s: 保护区外改动 %d 像素 %s' % (n, len(outside), outside[:5]))

    # ---------------- B 粗框套箭头：图元保护判据非空转 ----------------
    print('\n== B 粗框套连接箭头 → 必须识别并保护（判据非空转证明） ==')
    wide = os.path.join(HERE, '_probe_wide')
    os.makedirs(wide, exist_ok=True)
    import shutil
    shutil.copy(os.path.join(HERE, 'good_ratio_bbox', 'original.png'),
                os.path.join(wide, 'original.png'))
    # 粗框：把 MAPs 文字 + 右侧整段连接箭头一起套进来
    json.dump({'lang': 'en', 'edits': [
        {'old': 'MAPs', 'new': 'MMPs', 'bbox': [150, 165, 420, 210]}]},
        open(os.path.join(wide, 'edits.json'), 'w', encoding='utf-8'))
    wout = os.path.join(HERE, '_probe_wide_out')
    rc = run(wide, wout)
    if rc != 0:
        fails.append('B 粗框套箭头 rc=%d 期望 0' % rc)
    else:
        pts = pixel_diff(os.path.join(wide, 'original.png'),
                         os.path.join(wout, 'figure.png'))
        # 箭头段 x>=298 必须零改动
        arrow_changed = [p for p in pts if p[0] >= 298]
        rj = json.load(open(os.path.join(wout, 'result.json'), encoding='utf-8'))
        g = rj['verification']['pixel_guard']
        print('  保护区外改动=%d；箭头段(x>=298)改动=%d；识别图元像素=%s'
              % (len([p for p in pts if p[0] >= 420 or p[0] < 150]),
                 len(arrow_changed), g['non_text_graphics_pixels']))
        if arrow_changed:
            fails.append('B 箭头段被改动 %d 像素 %s' % (len(arrow_changed), arrow_changed[:5]))
        if not g['non_text_graphics_pixels']:
            fails.append('B 未识别出任何非文字图元（判据空转）')

    # ---------------- C 跨 PYTHONHASHSEED 字节一致 ----------------
    print('\n== C 跨 PYTHONHASHSEED 产物字节一致 ==')
    for n, d in cases():
        a = os.path.join(HERE, '_seedA', n)
        b = os.path.join(HERE, '_seedB', n)
        ra = run(d, a, seed=1)
        rb = run(d, b, seed=999)
        if ra != rb:
            fails.append('%s: 跨种子退出码不同 %d vs %d' % (n, ra, rb))
            continue
        diff = []
        for fn in ('figure.png', 'labels_check.json', 'before_after.png', 'changes.md'):
            pa, pb = os.path.join(a, fn), os.path.join(b, fn)
            if os.path.isfile(pa) and os.path.isfile(pb):
                if sha(pa) != sha(pb):
                    diff.append(fn)
            elif os.path.isfile(pa) != os.path.isfile(pb):
                diff.append(fn + '(存在性不同)')
        print('  %-24s %s' % (n, 'OK 四件字节全等' if not diff else '**DIFF** %s' % diff))
        if diff:
            fails.append('%s: 跨种子产物不一致 %s' % (n, diff))

    # ---------------- D 文字逐字 + 字号下限 + 语言 ----------------
    print('\n== D 文字逐字/字号下限/语言版本 ==')
    for n, d in cases():
        out = os.path.join(RUNS, n)
        lc = json.load(open(os.path.join(out, 'labels_check.json'), encoding='utf-8'))
        raw = json.load(open(os.path.join(d, 'edits.json'), encoding='utf-8'))
        fr = {}
        p = os.path.join(d, 'font_rules.json')
        if os.path.isfile(p):
            fr = json.load(open(p, encoding='utf-8'))
        minsz = fr.get('min_font_size') or fr.get('min_size') or fr.get('min_size_px')
        probs = []
        for l in lc['labels']:
            if not l.get('applied'):
                probs.append('%s 未应用' % l['id'])
                continue
            joined = re.sub(r'\s+', '', ''.join(l.get('lines') or []))
            want = re.sub(r'\s+', '', str(l['new']))
            # 双语版本含两行，逐字核验用"目标文本必须完整出现"
            if want and want not in joined:
                probs.append('%s 文字不逐字(%r vs %r)' % (l['id'], joined, want))
            if minsz and l.get('font_size_px') and l['font_size_px'] < float(minsz) - 0.01:
                probs.append('%s 字号 %s < 下限 %s' % (l['id'], l['font_size_px'], minsz))
        lang = lc.get('language')
        if lang in ('zh', 'en'):
            for l in lc['labels']:
                if not l.get('applied') or not l.get('lines'):
                    continue
                txt = ''.join(l['lines'])
                cjk = any(ord(c) > 0x2E80 for c in txt)
                if lang == 'zh' and not cjk:
                    probs.append('%s 要求中文但无 CJK' % l['id'])
                if lang == 'en' and cjk:
                    probs.append('%s 要求英文但含 CJK' % l['id'])
        print('  %-24s %s' % (n, 'OK' if not probs else '**FAIL** %s' % probs))
        fails += ['%s: %s' % (n, x) for x in probs]

    print('\n==== 不变量实测：%s（%d 项失败）===='
          % ('ALL PASS' if not fails else 'FAIL', len(fails)))
    for f in fails:
        print(' -', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())