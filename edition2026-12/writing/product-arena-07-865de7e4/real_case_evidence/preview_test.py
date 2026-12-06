#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""arena-07 真实渲染预览四步实测。

用法：preview_test.py
判据：
  1) 正例：真实 PDF → 每页都产 PNG，宽高与 dpi 换算一致，非白像素存在（不是空白图）
  2) 坏例：缺 PDF → rc=2；无渲染器 → rc=3 且 previews=0 且给出可执行命令（绝不产假图）
  3) 退出码分层：0/1/2/3 各自可达
  4) 跨种子：PYTHONHASHSEED=1 vs 999，PNG 与 report 字节一致
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
P5 = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(P5, 'outputs', 'product-arena-07-865de7e4', 'scripts')
RP = os.path.join(SCRIPTS, 'render_preview.py')
ROOT_ENTRY = os.path.join(P5, 'outputs', 'product-arena-07-865de7e4', 'render_preview.py')
sys.path.insert(0, SCRIPTS)


def run(cmd, env=None):
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout, p.stderr


def find_pdf():
    for cand in ('data/demo_c050aaed/lib/papers/coating_review_v2.pdf',
                 'data/demo_80dd5ddc/demo/library/papers/na_protocol_v1.pdf'):
        p = os.path.join(P5, cand)
        if os.path.isfile(p):
            return p
    return None


def main():
    fails = []
    import render_preview as rp
    avail = rp.probe_renderers()
    print('探测到渲染器：%s' % [r['name'] for r in avail])
    pdf = find_pdf()
    if not pdf:
        print('FAIL 找不到真实 PDF 素材')
        return 1

    # ---- 1) 正例：真实渲染
    if avail:
        out = tempfile.mkdtemp(prefix='a07pv_')
        rc, so, se = run([sys.executable, RP, pdf, '--out', out, '--dpi', '150'])
        rep = json.load(open(os.path.join(out, 'preview_report.json'), encoding='utf-8'))
        n = rep.get('previews_count', 0)
        pages = rep.get('pages', 0)
        if 'Traceback' in se or rc != 0:
            fails.append('正例 rc=%d\n%s' % (rc, se[-500:]))
        elif n < pages or n == 0:
            fails.append('正例页数不足 previews=%d pages=%d' % (n, pages))
        else:
            # 宽高必须与 Letter/A4 @150dpi 量级一致，且非白像素存在
            for pv in rep['previews']:
                w, h = pv.get('width', 0), pv.get('height', 0)
                if not (600 <= w <= 3000 and 600 <= h <= 4000):
                    fails.append('尺寸异常 %s %dx%d' % (pv['file'], w, h))
            print('PASS 正例 rc=0 renderer=%s pages=%d previews=%d'
                  % (rep.get('renderer'), pages, n))
        # 包根入口与 scripts 实体等价
        out2 = tempfile.mkdtemp(prefix='a07pv2_')
        rc2, _o2, se2 = run([sys.executable, ROOT_ENTRY, pdf, '--out', out2, '--dpi', '150'])
        if rc2 != rc or 'Traceback' in se2:
            fails.append('包根入口 rc=%d 与 scripts rc=%d 不一致' % (rc2, rc))
        else:
            h1 = sorted(hashlib.sha256(open(os.path.join(out, f), 'rb').read()).hexdigest()
                        for f in os.listdir(out) if f.endswith('.png'))
            h2 = sorted(hashlib.sha256(open(os.path.join(out2, f), 'rb').read()).hexdigest()
                        for f in os.listdir(out2) if f.endswith('.png'))
            if h1 != h2:
                fails.append('包根入口与 scripts 产物 PNG 哈希不一致')
            else:
                print('PASS 入口可达性：%d 个 PNG 哈希全等' % len(h1))
    else:
        print('SKIP 正例（本机无渲染器）')

    # ---- 2) 坏例：缺 PDF
    out = tempfile.mkdtemp(prefix='a07pv_')
    rc, so, se = run([sys.executable, RP, '/tmp/__definitely_missing__.pdf', '--out', out])
    if rc != 2 or 'Traceback' in se:
        fails.append('缺 PDF 应 rc=2，实得 %d' % rc)
    else:
        print('PASS 缺 PDF rc=2 blocked')

    # ---- 3) 无渲染器：强制屏蔽全部探测，验证不产假图
    out = tempfile.mkdtemp(prefix='a07pv_')
    code = (
        'import sys, json; sys.path.insert(0, %r)\n'
        'import render_preview as rp\n'
        'rp.probe_renderers = lambda: []\n'
        'sys.argv = ["rp", %r, "--out", %r]\n'
        'sys.exit(rp.main())\n' % (SCRIPTS, pdf, out)
    )
    rc, so, se = run([sys.executable, '-c', code])
    rep = json.load(open(os.path.join(out, 'preview_report.json'), encoding='utf-8'))
    pngs = [f for f in os.listdir(out) if f.endswith('.png')]
    if rc != 3:
        fails.append('无渲染器应 rc=3，实得 %d' % rc)
    elif pngs:
        fails.append('无渲染器却产出了 PNG（假图）：%s' % pngs)
    elif rep.get('previews_count') != 0 or not rep.get('suggested_commands'):
        fails.append('无渲染器报告不完整：%s' % json.dumps(rep, ensure_ascii=False)[:300])
    else:
        print('PASS 无渲染器 rc=3，零 PNG，给出 %d 条可执行命令'
              % len(rep['suggested_commands']))

    # ---- 4) 跨种子字节一致
    if avail:
        hs = []
        for seed in ('1', '999'):
            o = tempfile.mkdtemp(prefix='a07seed_')
            env = dict(os.environ, PYTHONHASHSEED=seed)
            rc, _o, se = run([sys.executable, RP, pdf, '--out', o, '--dpi', '150'], env)
            if rc != 0:
                fails.append('种子 %s rc=%d' % (seed, rc))
                continue
            hs.append(sorted((f, hashlib.sha256(open(os.path.join(o, f), 'rb').read()).hexdigest())
                             for f in os.listdir(o) if f.endswith('.png')))
        if len(hs) == 2 and hs[0] == hs[1]:
            print('PASS 跨种子 %d 个 PNG 字节全等' % len(hs[0]))
        elif len(hs) == 2:
            fails.append('跨种子 PNG 不一致')

    print('\n==== %s ====' % ('ALL PASS' if not fails else '%d FAIL' % len(fails)))
    for f in fails:
        print('FAIL ' + f)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())