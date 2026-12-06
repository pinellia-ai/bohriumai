#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 审计器实测：正例零误报 + 篡改全检出 + 边界退出码分层。

每项篡改都改**真实文件字节/像素**，不是改自报字段就了事。
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, '..'))
AUDIT = os.path.join(PKG, 'scripts', 'audit_labels.py')
BASE = os.path.join(HERE, '_runs', 'good_ratio_bbox')
SRC = os.path.join(HERE, 'good_ratio_bbox')
WORK = os.path.join(HERE, '_audit')


def fresh():
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    shutil.copytree(BASE, WORK)
    return WORK


def run(d, orig=True, edits=True):
    cmd = [sys.executable, AUDIT, d]
    if orig:
        cmd += ['--original', os.path.join(SRC, 'original.png')]
    if edits:
        cmd += ['--edits', os.path.join(SRC, 'edits.json')]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout


def jedit(d, fn, mut):
    p = os.path.join(d, fn)
    j = json.load(open(p, encoding='utf-8'))
    mut(j)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(j, f, ensure_ascii=False, indent=1, sort_keys=True)


def main():
    results = []

    def check(name, expect_rc, expect_code, fn):
        d = fresh()
        fn(d)
        rc, out = run(d)
        ok = (rc == expect_rc) and (expect_code is None or expect_code in out)
        results.append((name, ok, rc, expect_rc, expect_code))
        print('%s %-32s rc=%d 期望=%d %s'
              % ('PASS' if ok else 'FAIL', name, rc, expect_rc,
                 '' if ok else out[:300]))

    # 0 正例基线
    d = fresh()
    rc, out = run(d)
    ok = rc == 0
    results.append(('baseline_clean', ok, rc, 0, None))
    print('%s %-32s rc=%d' % ('PASS' if ok else 'FAIL', 'baseline_clean', rc))

    # 1 真实改保护区像素（画布角落，远离任何目标区）
    def t_outside(d):
        from PIL import Image
        p = os.path.join(d, 'figure.png')
        im = Image.open(p).convert('RGB')
        px = im.load()
        for y in range(5, 25):
            for x in range(5, 25):
                px[x, y] = (200, 30, 30)
        im.save(p, 'PNG')
    check('tamper_protected_pixels', 1, 'C3', t_outside)

    # 2 改画布尺寸
    def t_resize(d):
        from PIL import Image
        p = os.path.join(d, 'figure.png')
        im = Image.open(p).convert('RGB')
        im.resize((im.size[0] - 40, im.size[1] - 30)).save(p, 'PNG')
    check('tamper_canvas_size', 1, 'C2', t_resize)

    # 3 假修改：把产物还原成原图，但报告仍称已应用
    def t_fake(d):
        shutil.copy(os.path.join(SRC, 'original.png'), os.path.join(d, 'figure.png'))
    check('tamper_fake_apply', 1, 'C5', t_fake)

    # 4 删标签记录（少报）
    def t_droplabel(d):
        jedit(d, 'labels_check.json', lambda j: j['labels'].pop())
    check('tamper_drop_label', 1, None, t_droplabel)

    # 5 篡改 erase_bbox 缩到极小（真实改动落到声明区外）
    def t_bbox(d):
        def m(j):
            for l in j['labels']:
                if l.get('erase_bbox'):
                    x0, y0, _, _ = l['erase_bbox']
                    l['erase_bbox'] = [x0, y0, x0 + 2, y0 + 2]
        jedit(d, 'labels_check.json', m)
    check('tamper_shrink_bbox', 1, 'C3', t_bbox)

    # 6 谎报 all_pass
    def t_allpass(d):
        from PIL import Image
        p = os.path.join(d, 'figure.png')
        im = Image.open(p).convert('RGB')
        px = im.load()
        for y in range(5, 20):
            for x in range(5, 20):
                px[x, y] = (10, 10, 200)
        im.save(p, 'PNG')
    check('tamper_lie_all_pass', 1, 'C10', t_allpass)

    # 7 文字被删限定语（lines 改成短词）
    def t_verbatim(d):
        jedit(d, 'labels_check.json',
              lambda j: j['labels'][0].update({'lines': ['MM'], 'new': 'MMPs'}))
    check('tamper_text_truncated', 1, 'C6', t_verbatim)

    # 8 字号低于下限
    def t_font(d):
        def m(j):
            j.setdefault('font_rules', {})['min_size_px'] = 60
        jedit(d, 'labels_check.json', m)
    check('tamper_font_below_min', 1, 'C7', t_font)

    # 9 语言版本不符（声称 zh 但实际英文）
    def t_lang(d):
        jedit(d, 'labels_check.json', lambda j: j.update({'language': 'zh'}))
    check('tamper_lang_mismatch', 1, 'C8', t_lang)

    # 10 自报改动数与实测不符
    def t_selfreport(d):
        jedit(d, 'labels_check.json',
              lambda j: j['pixel_guard'].update({'changed_pixels_total': 1}))
    check('tamper_selfreport_count', 1, 'C9', t_selfreport)

    # 11 checks 缺结构化字段
    def t_checks(d):
        jedit(d, 'labels_check.json',
              lambda j: j['checks'][0].pop('measured', None))
    check('tamper_check_fields', 1, 'C11', t_checks)

    # 12 契约缺项
    def t_contract(d):
        jedit(d, 'result.json', lambda j: j.pop('labels_check', None))
    check('tamper_contract_missing', 1, 'C12', t_contract)

    # 13 honesty 缺失
    def t_honesty(d):
        jedit(d, 'labels_check.json', lambda j: j.pop('honesty', None))
    check('tamper_honesty_missing', 1, 'C13', t_honesty)

    # 14 声称自行翻译术语
    def t_selftrans(d):
        jedit(d, 'labels_check.json',
              lambda j: j['honesty'].update({'scientific_terms_translated_by_self': True}))
    check('tamper_self_translate', 1, 'C15', t_selftrans)

    # 15 声称整图重绘
    def t_redraw(d):
        jedit(d, 'labels_check.json',
              lambda j: j['honesty'].update({'full_figure_redrawn': True}))
    check('tamper_claim_redraw', 1, 'C13', t_redraw)

    # 16 figure 不是真 PNG
    def t_notpng(d):
        with open(os.path.join(d, 'figure.png'), 'wb') as f:
            f.write(b'not a png at all' * 40)
    check('tamper_not_png', 1, 'C1', t_notpng)

    # 17 非文字图元被改动（改箭头像素质）
    def t_arrow(d):
        from PIL import Image
        p = os.path.join(d, 'figure.png')
        im = Image.open(p).convert('RGB')
        px = im.load()
        for y in range(187, 191):
            for x in range(300, 311):
                px[x, y] = (255, 255, 255)
        im.save(p, 'PNG')
        # 把箭头坐标登记为受保护图元，审计应检出
        def m(j):
            j['labels_detail'] = [{'id': 'MAPs',
                                   'erase_bbox': [86, 150, 311, 230],
                                   'protected_ink_cells': [[x, y] for y in range(187, 191)
                                                           for x in range(300, 311)]}]
        jedit(d, 'result.json', m)
    check('tamper_arrow_pixels', 1, 'C4', t_arrow)

    # ---- 边界 ----
    print('\n-- 边界退出码分层 --')
    empty = os.path.join(HERE, '_audit_empty')
    os.makedirs(empty, exist_ok=True)
    for fn in os.listdir(empty):
        os.remove(os.path.join(empty, fn))
    r = subprocess.run([sys.executable, AUDIT, empty], capture_output=True, text=True)
    ok = r.returncode == 1
    results.append(('boundary_empty_dir', ok, r.returncode, 1, None))
    print('%s %-32s rc=%d' % ('PASS' if ok else 'FAIL', 'boundary_empty_dir', r.returncode))

    nodir = os.path.join(HERE, '_audit_nonexistent_xyz')
    r = subprocess.run([sys.executable, AUDIT, nodir], capture_output=True, text=True)
    ok = r.returncode == 2
    results.append(('boundary_no_dir', ok, r.returncode, 2, None))
    print('%s %-32s rc=%d' % ('PASS' if ok else 'FAIL', 'boundary_no_dir', r.returncode))

    badjson = fresh()
    with open(os.path.join(badjson, 'labels_check.json'), 'w') as f:
        f.write('{ broken json')
    r = subprocess.run([sys.executable, AUDIT, badjson], capture_output=True, text=True)
    ok = r.returncode == 1
    results.append(('boundary_bad_json', ok, r.returncode, 1, None))
    print('%s %-32s rc=%d' % ('PASS' if ok else 'FAIL', 'boundary_bad_json', r.returncode))

    npass = sum(1 for x in results if x[1])
    print('\n==== 审计器实测：%d PASS / %d FAIL（共 %d）===='
          % (npass, len(results) - npass, len(results)))
    for name, ok, rc, exp, code in results:
        if not ok:
            print(' - %s rc=%d 期望=%d code=%s' % (name, rc, exp, code))
    return 0 if npass == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())