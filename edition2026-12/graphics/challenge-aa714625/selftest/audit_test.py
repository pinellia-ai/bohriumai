#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 独立审计器实测：能否抓出被篡改的 preflight.json。

对应题面第 4 评分维度「预检报告是否真实准确」。
审计器**不读脚本自报**，只重新打开真实文件用第三方工具测量，逐项对账。
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, SCRIPTS)


def audit(out_dir, verbose=False):
    """返回 (ok, findings)。findings 为真实不一致项。"""
    f = []
    pf_path = os.path.join(out_dir, 'preflight.json')
    if not os.path.isfile(pf_path):
        return False, ['A0 缺 preflight.json']
    pre = json.load(open(pf_path, encoding='utf-8'))
    checks = {c['check']: c for c in pre.get('checks', [])}

    # A1 结构：每项必须有 required/measured/pass
    for c in pre.get('checks', []):
        for k in ('required', 'measured', 'pass'):
            if k not in c:
                f.append('A1 check %s 缺 %s' % (c.get('check'), k))
    if 'all_pass' not in pre:
        f.append('A1 缺 all_pass')

    # A2 all_pass 与逐项一致（不得谎报汇总）
    failed = [k for k, c in checks.items() if c.get('pass') is False]
    passed = [k for k, c in checks.items() if c.get('pass') is True]
    want = (not failed) and bool(passed)
    if pre.get('all_pass') is not want:
        f.append('A2 all_pass=%s 但逐项应为 %s（failed=%s）'
                 % (pre.get('all_pass'), want, failed))

    # A3 pass=true 却 measured=null（虚假通过）
    for k, c in checks.items():
        if c.get('pass') is True and c.get('measured') is None:
            f.append('A3 %s pass=true 但 measured=null' % k)

    fn = pre.get('file')
    if not fn:
        if pre.get('status') == 'blocked':
            return (not f), f
        return False, f + ['A4 缺 file 字段且非 blocked']
    path = os.path.join(out_dir, fn)
    if not os.path.isfile(path):
        return False, f + ['A4 声称的输出文件不存在: %s' % fn]

    ext = os.path.splitext(fn)[1].lower()
    props = pre.get('measured_file_properties') or {}

    # A5 文件大小对账（所有格式）
    real_bytes = os.path.getsize(path)
    if props.get('bytes') is not None and props['bytes'] != real_bytes:
        f.append('A5 bytes 自报 %s vs 实际 %s' % (props['bytes'], real_bytes))
    c = checks.get('file_size_bytes')
    if c and isinstance(c.get('measured'), int) and c['measured'] != real_bytes:
        f.append('A5 file_size_bytes.measured %s vs 实际 %s' % (c['measured'], real_bytes))

    # A6 格式与真实文件头一致（不信扩展名）
    head = open(path, 'rb').read(8)
    real_fmt = ('tiff' if head[:2] in (b'II', b'MM') else
                'pdf' if head[:5] == b'%PDF-' else
                'eps' if head[:4] == b'%!PS' else
                'png' if head[:8] == b'\x89PNG\r\n\x1a\n' else 'unknown')
    # probe 返回大写规范名（TIFF/PDF/EPS），文件头判定是小写；比对前统一小写
    if props.get('format') and str(props['format']).lower() != real_fmt:
        f.append('A6 format 自报 %s vs 文件头 %s' % (props['format'], real_fmt))

    if ext in ('.tif', '.tiff'):
        from PIL import Image
        im = Image.open(path)
        dpi = im.info.get('dpi')
        # A7 像素尺寸
        pd = (checks.get('pixel_dimensions') or {}).get('measured') or {}
        if isinstance(pd, dict):
            if pd.get('width') is not None and pd['width'] != im.size[0]:
                f.append('A7 pixel width %s vs PIL %s' % (pd['width'], im.size[0]))
            if pd.get('height') is not None and pd['height'] != im.size[1]:
                f.append('A7 pixel height %s vs PIL %s' % (pd['height'], im.size[1]))
        # A8 dpi
        rd = (checks.get('resolution_dpi') or {}).get('measured') or {}
        if dpi and isinstance(rd, dict) and rd.get('x') is not None:
            if abs(float(dpi[0]) - float(rd['x'])) > 0.51:
                f.append('A8 dpi_x %s vs PIL %s' % (rd['x'], dpi[0]))
        # A9 压缩标签（PIL tag_v2[259]）
        comp = (checks.get('compression') or {}).get('measured')
        tag = getattr(im, 'tag_v2', {}) or {}
        code = tag.get(259)
        cmap = {1: 'none', 5: 'lzw', 8: 'deflate', 32946: 'deflate_old',
                32773: 'packbits', 7: 'jpeg'}
        if comp and code is not None:
            real = cmap.get(int(code), 'code_%s' % code)
            if comp != real:
                f.append('A9 compression %s vs PIL tag259=%s(%s)' % (comp, code, real))
        # A10 色彩模式
        cm = (checks.get('color_mode') or {}).get('measured')
        if cm and props.get('color_mode') and cm != props['color_mode']:
            f.append('A10 color_mode check=%s vs props=%s' % (cm, props['color_mode']))
        im.close()
    elif ext == '.pdf':
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(path)
        pw, ph = doc[0].get_size()
        for key, real, div in (('physical_width_inch', pw, 72.0),
                               ('physical_height_inch', ph, 72.0)):
            c = checks.get(key)
            if c and c.get('measured') is not None:
                if abs(float(c['measured']) - real / div) > 0.02:
                    f.append('A11 %s %s vs pdfium %.4f' % (key, c['measured'], real / div))
        n = len(doc)
        doc.close()
        if props.get('pages') is not None and props['pages'] != n:
            f.append('A11 pages %s vs pdfium %s' % (props['pages'], n))
    elif ext == '.eps':
        blob = open(path, 'rb').read()
        m = re.search(rb'%%BoundingBox:\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)', blob)
        if m:
            x0, y0, x1, y1 = (int(v) for v in m.groups())
            for key, real in (('physical_width_inch', (x1 - x0) / 72.0),
                              ('physical_height_inch', (y1 - y0) / 72.0)):
                c = checks.get(key)
                if c and c.get('measured') is not None:
                    if abs(float(c['measured']) - real) > 0.02:
                        f.append('A12 %s %s vs BoundingBox %.4f'
                                 % (key, c['measured'], real))
        rv = pre.get('render_verification') or {}
        if rv.get('renderer') == 'stdlib_postscript_operator_scan':
            real_stroke = len(re.findall(rb'\bstroke\b', blob))
            if rv.get('stroke_ops') != real_stroke:
                f.append('A13 stroke_ops %s vs 实际 %s'
                         % (rv.get('stroke_ops'), real_stroke))
            if rv.get('rendered') is True:
                f.append('A13 算子扫描却声称 rendered=True（冒充像素渲染）')

    # A14 诚实性声明
    hon = pre.get('honesty') or {}
    if hon.get('external_software_verified') is not False:
        f.append('A14 声称已验证外部软件兼容')
    for k in ('dpi_tag_forged', 'upscaled_interpolation'):
        if hon.get(k) is not False:
            f.append('A14 %s 非 False' % k)
    blob_all = json.dumps(pre, ensure_ascii=False)
    for word in ('已验证Illustrator', '已验证 Illustrator', 'Photoshop 兼容已验证',
                 '恢复原生高分辨率'):
        if word in blob_all:
            f.append('A14 出现越界声明: %s' % word)

    if verbose:
        for x in f:
            print('   %s' % x)
    return (not f), f


def main():
    import shutil
    import tempfile
    ROOT = os.path.join(HERE, '_runs')
    goods = sorted(d for d in os.listdir(ROOT) if d.startswith('good_'))
    print('== 正例审计（必须零误报）==')
    nfp = 0
    for g in goods:
        ok, f = audit(os.path.join(ROOT, g))
        if ok:
            print('  PASS %s' % g)
        else:
            nfp += 1
            print('  FAIL %s（误报）' % g)
            for x in f:
                print('       %s' % x)

    print('\n== 篡改审计（必须全部检出）==')
    # 每项篡改单独构造，验证对应审计码命中
    TAMPER = [
        ('all_pass_lie', 'good_tiff_300_rgb_lzw',
         lambda p: p.update(all_pass=True) if False else None, 'A2'),
        ('bytes_lie', 'good_tiff_300_rgb_lzw', None, 'A5'),
        ('dpi_lie', 'good_tiff_300_rgb_lzw', None, 'A8'),
        ('compression_lie', 'good_tiff_300_rgb_lzw', None, 'A9'),
        ('pixel_lie', 'good_tiff_300_rgb_lzw', None, 'A7'),
        ('fake_pass_null', 'good_tiff_300_rgb_lzw', None, 'A3'),
        ('missing_file', 'good_tiff_300_rgb_lzw', None, 'A4'),
        ('format_lie', 'good_tiff_300_rgb_lzw', None, 'A6'),
        ('pdf_size_lie', 'good_pdf_mm_embed', None, 'A11'),
        ('eps_bbox_lie', 'good_eps_inch', None, 'A12'),
        ('eps_fake_render', 'good_eps_inch', None, 'A13'),
        ('claim_external_sw', 'good_tiff_300_rgb_lzw', None, 'A14'),
        ('claim_dpi_forged', 'good_tiff_300_rgb_lzw', None, 'A14'),
    ]
    tmp = tempfile.mkdtemp(prefix='s06_tamper_')
    ndet = 0
    nmiss = 0
    for name, src, _, want in TAMPER:
        d = os.path.join(tmp, name)
        shutil.copytree(os.path.join(ROOT, src), d)
        pp = os.path.join(d, 'preflight.json')
        pre = json.load(open(pp, encoding='utf-8'))
        ck = {c['check']: c for c in pre['checks']}
        if name == 'all_pass_lie':
            # 制造一项失败但汇总仍 true
            ck['compression']['pass'] = False
            pre['all_pass'] = True
        elif name == 'bytes_lie':
            pre['measured_file_properties']['bytes'] += 12345
        elif name == 'dpi_lie':
            ck['resolution_dpi']['measured']['x'] = 999.0
        elif name == 'compression_lie':
            ck['compression']['measured'] = 'deflate'
        elif name == 'pixel_lie':
            ck['pixel_dimensions']['measured']['width'] += 500
        elif name == 'fake_pass_null':
            ck['resolution_dpi']['measured'] = None
            ck['resolution_dpi']['pass'] = True
        elif name == 'missing_file':
            os.remove(os.path.join(d, pre['file']))
        elif name == 'format_lie':
            pre['measured_file_properties']['format'] = 'pdf'
        elif name == 'pdf_size_lie':
            ck['physical_width_inch']['measured'] = 12.0
        elif name == 'eps_bbox_lie':
            ck['physical_width_inch']['measured'] = 12.0
        elif name == 'eps_fake_render':
            pre['render_verification']['rendered'] = True
        elif name == 'claim_external_sw':
            pre['honesty']['external_software_verified'] = True
        elif name == 'claim_dpi_forged':
            pre['honesty']['dpi_tag_forged'] = True
        json.dump(pre, open(pp, 'w', encoding='utf-8'), ensure_ascii=False)
        ok, f = audit(d)
        hit = any(x.startswith(want) for x in f)
        if not ok and hit:
            ndet += 1
            print('  PASS %-22s 检出 %s' % (name, [x for x in f if x.startswith(want)][0][:70]))
        else:
            nmiss += 1
            print('  FAIL %-22s 未检出 %s（findings=%s）' % (name, want, f))
    shutil.rmtree(tmp, ignore_errors=True)

    print('\n== 空目录 / 坏 JSON 边界 ==')
    nb = 0
    tmp2 = tempfile.mkdtemp(prefix='s06_edge_')
    ok, f = audit(tmp2)
    if not ok and any(x.startswith('A0') for x in f):
        nb += 1
        print('  PASS 空目录 → A0 检出')
    else:
        print('  FAIL 空目录未检出: %s' % f)
    bad = os.path.join(tmp2, 'preflight.json')
    open(bad, 'w').write('{ not json')
    try:
        audit(tmp2)
        print('  FAIL 坏 JSON 未抛错')
    except Exception:
        nb += 1
        print('  PASS 坏 JSON → 抛错（调用方需捕获，不静默通过）')
    shutil.rmtree(tmp2, ignore_errors=True)

    print('\n==== 误报 %d / 篡改检出 %d/%d / 边界 %d/2 ===='
          % (nfp, ndet, len(TAMPER), nb))
    good = (nfp == 0 and nmiss == 0 and nb == 2)
    print('==== %s ====' % ('ALL PASS' if good else 'HAS FAILURES'))
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())