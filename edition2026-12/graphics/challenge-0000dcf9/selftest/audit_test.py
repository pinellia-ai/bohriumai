#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 审计器实测：正例零误报 + 逐项篡改全检出 + 边界退出码分层。

每项篡改都改**真实文件字节或真实像素**，不是改 result.json 里的数字 ——
只改自报数字审不出真问题（审计器本就不采信自报）。
"""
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
EDIT = _find('edit_region.py')
AUD = _find('audit_region.py')
GOOD = os.path.join(ROOT, 'good_specified_version')


def sh(args, cwd=None):
    return subprocess.run([sys.executable] + args, capture_output=True,
                          text=True, cwd=cwd)


def prepare():
    sh([EDIT, os.path.join(GOOD, 'edit.json'), os.path.join(GOOD, 'out'),
        '--versions', os.path.join(GOOD, 'versions.json')], cwd=GOOD)


def sandbox(name):
    d = os.path.join(ROOT, '_audit', name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    for fn in os.listdir(GOOD):
        p = os.path.join(GOOD, fn)
        if os.path.isfile(p):
            shutil.copy(p, os.path.join(d, fn))
    shutil.copytree(os.path.join(GOOD, 'out'), os.path.join(d, 'out'))
    return d


def run_aud(d, base=None):
    out = os.path.join(d, 'out')
    bp = base or os.path.join(d, 'v2.png')
    p = sh([AUD, out, '--base', bp,
            '--edit', os.path.join(d, 'edit.json'),
            '--versions', os.path.join(d, 'versions.json')], cwd=d)
    codes = []
    rp = os.path.join(out, 'audit_report.json')
    if os.path.isfile(rp):
        r = json.load(open(rp, encoding='utf-8'))
        codes = [x['code'] for x in r.get('failures', [])]
    return p, codes


def px(d, fn, x, y, rgb):
    p = os.path.join(d, 'out', fn)
    im = Image.open(p).convert('RGB')
    im.putpixel((x, y), rgb)
    im.save(p, 'PNG')


def main():
    prepare()
    fails = []
    n = 0

    # ---------- 正例零误报（全部 good_ 场景）
    for name in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, name)
        if not name.startswith('good_') or not os.path.isdir(d):
            continue
        o = os.path.join(d, 'out')
        sh([EDIT, os.path.join(d, 'edit.json'), o,
            '--versions', os.path.join(d, 'versions.json')], cwd=d)
        r = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        p, codes = run_aud(d, base=r['base_selection']['path'])
        n += 1
        if p.returncode != 0 or codes:
            fails.append('baseline %s rc=%d codes=%s' % (name, p.returncode, codes))
            print('FAIL baseline %-30s rc=%d %s' % (name, p.returncode, codes))
        else:
            print('PASS baseline %-30s rc=0 zero-false-positive' % name)
    print('--- 正例 %d 项' % n)

    # ---------- 篡改项：(名称, 篡改函数, 期望审计码)
    T = []

    def t_not_png(d):
        with open(os.path.join(d, 'out', 'figure.png'), 'wb') as f:
            f.write(b'NOT A PNG FILE AT ALL' * 40)
    T.append(('tamper_not_png', t_not_png, 'D1'))

    def t_undecodable(d):
        p = os.path.join(d, 'out', 'figure.png')
        head = open(p, 'rb').read(8)
        with open(p, 'wb') as f:
            f.write(head + b'\x00' * 500)
    T.append(('tamper_undecodable', t_undecodable, 'D1'))

    def t_no_comp(d):
        os.remove(os.path.join(d, 'out', 'before_after.png'))
    T.append(('tamper_no_comparison', t_no_comp, 'D2'))

    def t_comp_fake(d):
        Image.new('RGB', (60, 40), (200, 200, 200)).save(
            os.path.join(d, 'out', 'before_after.png'), 'PNG')
    T.append(('tamper_comparison_tiny', t_comp_fake, 'D16'))

    def t_comp_wrong(d):
        # 尺寸够但内容是噪声图 → BEFORE/AFTER 都对不上
        p = os.path.join(d, 'out', 'before_after.png')
        im = Image.open(p).convert('RGB')
        rng = np.random.RandomState(3)
        Image.fromarray(rng.randint(0, 255, (im.size[1], im.size[0], 3),
                                    dtype=np.uint8)).save(p, 'PNG')
    T.append(('tamper_comparison_noise', t_comp_wrong, 'D16'))

    def t_no_changes(d):
        os.remove(os.path.join(d, 'out', 'changes.md'))
    T.append(('tamper_no_changes', t_no_changes, 'D3'))

    def t_empty_changes(d):
        open(os.path.join(d, 'out', 'changes.md'), 'w').write('x')
    T.append(('tamper_empty_changes', t_empty_changes, 'D3'))

    def t_no_result(d):
        os.remove(os.path.join(d, 'out', 'result.json'))
    T.append(('tamper_no_result', t_no_result, 'D4'))

    def t_bad_result(d):
        open(os.path.join(d, 'out', 'result.json'), 'w').write('{oops')
    T.append(('tamper_bad_result', t_bad_result, 'D4'))

    def t_contract_point(d):
        p = os.path.join(d, 'out', 'result.json')
        r = json.load(open(p, encoding='utf-8'))
        r['figure'] = os.path.join(d, 'out', 'nope.png')
        json.dump(r, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    T.append(('tamper_contract_missing_file', t_contract_point, 'D5'))

    def t_contract_rename(d):
        o = os.path.join(d, 'out')
        shutil.move(os.path.join(o, 'figure.png'), os.path.join(o, 'other.png'))
        r = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        r['figure'] = os.path.join(o, 'other.png')
        json.dump(r, open(os.path.join(o, 'result.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False)
    T.append(('tamper_contract_wrong_name', t_contract_rename, 'D5'))

    def t_resize(d):
        p = os.path.join(d, 'out', 'figure.png')
        im = Image.open(p).convert('RGB')
        im.resize((im.size[0] - 20, im.size[1])).save(p, 'PNG')
    T.append(('tamper_canvas_resized', t_resize, 'D6'))

    def t_outside(d):
        px(d, 'figure.png', 200, 300, (255, 0, 255))
    T.append(('tamper_protected_pixel', t_outside, 'D7'))

    def t_outside_many(d):
        p = os.path.join(d, 'out', 'figure.png')
        im = Image.open(p).convert('RGB')
        a = np.asarray(im).copy()
        a[400:410, 200:210] = (0, 255, 255)
        Image.fromarray(a).save(p, 'PNG')
    T.append(('tamper_protected_block', t_outside_many, 'D7'))

    def t_declared_protect(d):
        # panel A 在 edit.json 的 protect 里
        px(d, 'figure.png', 120, 200, (255, 0, 0))
    T.append(('tamper_declared_protect', t_declared_protect, 'D8'))

    def t_fake_edit(d):
        # 把目标区恢复成底图原样 → 声称改了但零改动
        o = os.path.join(d, 'out')
        base = Image.open(os.path.join(d, 'v2.png')).convert('RGB')
        fig = Image.open(os.path.join(o, 'figure.png')).convert('RGB')
        r = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        x0, y0, x1, y1 = r['applied_detail'][0]['edit_bbox']
        fig.paste(base.crop((x0, y0, x1, y1)), (x0, y0))
        fig.save(os.path.join(o, 'figure.png'), 'PNG')
    T.append(('tamper_fake_edit', t_fake_edit, 'D9'))

    def t_wrong_color(d):
        o = os.path.join(d, 'out')
        r = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        x0, y0, x1, y1 = r['applied_detail'][0]['edit_bbox']
        p = os.path.join(o, 'figure.png')
        im = Image.open(p).convert('RGB')
        a = np.asarray(im).copy()
        a[y0 + 2:y1 - 2, x0 + 2:x1 - 2] = (31, 119, 180)  # 蓝，而要求橙
        Image.fromarray(a).save(p, 'PNG')
    T.append(('tamper_wrong_color', t_wrong_color, 'D10'))

    def t_wrong_base(d):
        # 把底图换成 current.png（丢失已确认修改）
        shutil.copy(os.path.join(d, 'current.png'), os.path.join(d, 'v2.png'))
    T.append(('tamper_wrong_base_version', t_wrong_base, 'D11'))

    def t_version_cycle(d):
        p = os.path.join(d, 'versions.json')
        v = json.load(open(p, encoding='utf-8'))
        for x in v['versions']:
            if x['id'] == 'v1':
                x['parent'] = 'v2'
        json.dump(v, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    T.append(('tamper_version_cycle', t_version_cycle, 'D12'))

    def t_selfreport_lie(d):
        # 真实破坏 + 自报 all_pass=true
        px(d, 'figure.png', 250, 350, (0, 0, 0))
        p = os.path.join(d, 'out', 'result.json')
        r = json.load(open(p, encoding='utf-8'))
        r['all_pass'] = True
        json.dump(r, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    T.append(('tamper_selfreport_lie', t_selfreport_lie, 'D15'))

    for (name, fn, want) in T:
        d = sandbox(name)
        fn(d)
        p, codes = run_aud(d)
        n += 1
        ok = (want in codes) and p.returncode in (1, 2) and 'Traceback' not in p.stderr
        print('%s %-34s rc=%d codes=%s (want %s)'
              % ('PASS' if ok else 'FAIL', name, p.returncode, codes, want))
        if not ok:
            fails.append('%s codes=%s want=%s rc=%d' % (name, codes, want, p.returncode))

    # ---------- 边界：退出码分层
    B = []
    p = sh([AUD, os.path.join(ROOT, '_no_such_dir')])
    B.append(('boundary_missing_dir', p.returncode == 2, 2, p.returncode))
    d = sandbox('boundary_empty_out')
    shutil.rmtree(os.path.join(d, 'out'))
    os.makedirs(os.path.join(d, 'out'))
    p, _ = run_aud(d)
    B.append(('boundary_empty_output', p.returncode in (1, 2) and
              'Traceback' not in p.stderr, '1|2', p.returncode))
    p = sh([AUD])
    B.append(('boundary_no_args', p.returncode == 2, 2, p.returncode))
    for (name, ok, want, got) in B:
        n += 1
        print('%s %-34s rc=%s (want %s)' % ('PASS' if ok else 'FAIL', name, got, want))
        if not ok:
            fails.append('%s rc=%s want=%s' % (name, got, want))

    print('\n%d/%d PASS' % (n - len(fails), n))
    if fails:
        for f in fails:
            print('FAIL ' + f)
        return 1
    print('AUDIT TEST ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())