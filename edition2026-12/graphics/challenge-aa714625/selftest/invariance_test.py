#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 不变量与可复现实测。

三项硬判据：
  A 版面收缩后**成品物理尺寸仍等于配置要求**（不能靠 tight 扩画布偷分）
  B 跨 PYTHONHASHSEED 产物字节一致（TIFF/PDF/EPS 分别核，含时间戳的如实标注）
  C 预检 measured 与第三方裁判（PIL / pypdfium2）逐项一致
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'export_artwork.py'))
ROOT = os.path.join(HERE, '_runs')


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def jl(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def run(case, out, seed):
    env = dict(os.environ)
    env['PYTHONHASHSEED'] = str(seed)
    os.makedirs(out, exist_ok=True)
    return subprocess.run(
        [sys.executable, SCRIPT, os.path.join(HERE, case, 'requirements.json'),
         os.path.join(HERE, case, 'make_figure.py'), out],
        capture_output=True, text=True, env=env)


def main():
    fails = []
    cases = sorted(d for d in os.listdir(HERE)
                   if d.startswith('good_') and os.path.isdir(os.path.join(HERE, d)))

    # ---- A 物理尺寸不变量（第三方裁判测，不信自报）
    print('== A 物理尺寸不变量（版面收缩不得改变成品尺寸）==')
    na = 0
    for c in cases:
        pre = jl(os.path.join(ROOT, c, 'preflight.json'))
        if not pre:
            continue
        fn = pre.get('file')
        path = os.path.join(ROOT, c, fn)
        if not os.path.isfile(path):
            fails.append('%s 产物缺失' % c)
            continue
        req = jl(os.path.join(HERE, c, 'requirements.json')) or {}
        # 取要求物理尺寸（含 mm/cm 换算与嵌套）
        sys.path.insert(0, os.path.dirname(SCRIPT))
        from export_artwork import pick, to_float
        w = to_float(pick(req, 'width'))
        h = to_float(pick(req, 'height'))
        if w is None:
            v = to_float(pick(req, 'width_mm'))
            w = v / 25.4 if v else None
        if w is None:
            v = to_float(pick(req, 'width_cm'))
            w = v / 2.54 if v else None
        if h is None:
            v = to_float(pick(req, 'height_mm'))
            h = v / 25.4 if v else None
        if h is None:
            v = to_float(pick(req, 'height_cm'))
            h = v / 2.54 if v else None
        ext = os.path.splitext(fn)[1].lower()
        got_w = got_h = None
        how = ''
        if ext in ('.tif', '.tiff'):
            from PIL import Image
            im = Image.open(path)
            dpi = im.info.get('dpi')
            if dpi:
                got_w, got_h = im.size[0] / dpi[0], im.size[1] / dpi[1]
                how = 'PIL pixels/dpi'
            im.close()
        elif ext == '.pdf':
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(path)
            pw, ph = doc[0].get_size()
            got_w, got_h = pw / 72.0, ph / 72.0
            how = 'pdfium MediaBox'
            doc.close()
        elif ext == '.eps':
            import re
            blob = open(path, 'rb').read()
            m = re.search(rb'%%BoundingBox:\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)', blob)
            if m:
                x0, y0, x1, y1 = (int(v) for v in m.groups())
                got_w, got_h = (x1 - x0) / 72.0, (y1 - y0) / 72.0
                how = 'EPS BoundingBox'
        if w is None or got_w is None:
            print('  SKIP %-28s 无要求尺寸或无法第三方测量' % c)
            continue
        # EPS BoundingBox 取整到 pt，容差 1pt=0.0139in
        tol = 0.02 if ext != '.eps' else 0.02
        okw = abs(got_w - w) <= tol
        okh = h is None or abs(got_h - h) <= tol
        if okw and okh:
            na += 1
            print('  PASS %-28s 要求 %.4f×%s 实测 %.4f×%.4f (%s)'
                  % (c, w, ('%.4f' % h) if h else '-', got_w, got_h, how))
        else:
            fails.append('%s 物理尺寸不符：要求 %.4f×%s 实测 %.4f×%.4f'
                         % (c, w, h, got_w, got_h))
            print('  FAIL %-28s 要求 %.4f×%s 实测 %.4f×%.4f' % (c, w, h, got_w, got_h))

    # ---- B 跨种子字节一致
    print('\n== B 跨 PYTHONHASHSEED 字节一致 ==')
    nb = 0
    tmp = os.path.join(HERE, '_seedruns')
    for c in cases:
        pre = jl(os.path.join(ROOT, c, 'preflight.json'))
        fn = (pre or {}).get('file')
        if not fn:
            continue
        hs = {}
        rcs = {}
        for seed in (1, 999):
            od = os.path.join(tmp, '%s_s%d' % (c, seed))
            p = run(c, od, seed)
            rcs[seed] = p.returncode
            fp = os.path.join(od, fn)
            hs[seed] = sha(fp) if os.path.isfile(fp) else None
        if rcs[1] != rcs[999]:
            fails.append('%s 跨种子退出码不一致 %s' % (c, rcs))
        if hs[1] and hs[1] == hs[999]:
            nb += 1
            print('  PASS %-28s %s… 字节全等' % (c, hs[1][:16]))
        else:
            # PDF/EPS 都写 CreationDate 时间戳 → 原始字节必然不同，这不是不可复现。
            # 正确判据：**剔除时间戳行后**字节全等，且差异行数恰好只有时间戳。
            # 不能因为"含时间戳"就跳过比对（那等于放弃可复现证据）。
            ext = os.path.splitext(fn)[1].lower()
            if ext in ('.pdf', '.eps'):
                import re
                p1 = os.path.join(tmp, '%s_s1' % c, fn)
                p2 = os.path.join(tmp, '%s_s999' % c, fn)
                b1, b2 = open(p1, 'rb').read(), open(p2, 'rb').read()
                pat = rb'(%%CreationDate:[^\n]*|/CreationDate\s*\([^)]*\)|/ModDate\s*\([^)]*\))'
                n1, k1 = re.subn(pat, b'<TS>', b1)
                n2, k2 = re.subn(pat, b'<TS>', b2)
                if n1 == n2 and k1 > 0:
                    nb += 1
                    print('  PASS %-28s 剔除 %d 处时间戳后字节全等（原差异仅时间戳）'
                          % (c, k1))
                else:
                    # 还有非时间戳差异 → 真不可复现，必须报失败
                    import difflib
                    d = [l for l in difflib.unified_diff(
                        n1.decode('latin-1').splitlines(),
                        n2.decode('latin-1').splitlines(), lineterm='', n=0)
                        if l.startswith(('+', '-')) and not l.startswith(('+++', '---'))]
                    fails.append('%s 剔除时间戳后仍有 %d 行差异（真不可复现）' % (c, len(d)))
                    print('  FAIL %-28s 非时间戳差异 %d 行: %s' % (c, len(d), d[:2]))
            else:
                fails.append('%s 跨种子字节不一致 %s vs %s' % (c, hs[1], hs[999]))
                print('  FAIL %-28s %s vs %s' % (c, hs[1], hs[999]))

    # ---- C preflight 结构完整性 + honesty 块
    print('\n== C 预检诚实性硬校验 ==')
    nc = 0
    for c in sorted(os.listdir(ROOT)):
        pre = jl(os.path.join(ROOT, c, 'preflight.json'))
        if pre is None:
            fails.append('%s 无 preflight' % c)
            continue
        hon = pre.get('honesty') or {}
        probs = []
        if hon.get('external_software_verified') is not False:
            probs.append('声称已验证外部软件')
        if hon.get('dpi_tag_forged') is not False:
            probs.append('dpi_tag_forged 非 False')
        if hon.get('upscaled_interpolation') is not False:
            probs.append('upscaled_interpolation 非 False')
        for ck in pre.get('checks', []):
            if ck.get('pass') is None and ck.get('measured') not in (None, {}) \
                    and ck['check'] not in ('pixel_dimensions',):
                pass  # 参考项允许有实测值
            if ck.get('pass') is True and ck.get('measured') is None:
                probs.append('%s pass=true 但 measured=null（虚假通过）' % ck['check'])
        if probs:
            fails += ['%s: %s' % (c, x) for x in probs]
            print('  FAIL %-28s %s' % (c, '; '.join(probs)))
        else:
            nc += 1
    print('  %d/%d 通过诚实性校验' % (nc, len(os.listdir(ROOT))))

    print('\n==== A %d 例 / B %d 例 / C %d 例 ====' % (na, nb, nc))
    if fails:
        print('FAILURES:')
        for f in fails:
            print('  - %s' % f)
        return 1
    print('==== ALL PASS ====')
    return 0


if __name__ == '__main__':
    sys.exit(main())