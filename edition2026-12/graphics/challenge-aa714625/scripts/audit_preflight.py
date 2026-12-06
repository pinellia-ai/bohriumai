#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 预检报告独立审计器：只用第三方工具重测真实文件，逐项对账 preflight.json。

用法：audit_preflight.py <输出目录> [--json 报告路径]
退出码：0 全部一致 / 1 有不一致（报告不可信）/ 2 输入不可用

为什么必须独立于 export_artwork：题面第 4 评分维度是"预检报告是否真实准确"。
自报通过不算证据。本审计器**完全不读脚本的导出参数**，只重新打开落盘文件，
用 PIL / pypdfium2 / 正则读真实字节，与报告里的 measured 逐项比对。

审计码：
  A0 缺 preflight.json          A1 结构缺字段        A2 all_pass 与逐项矛盾
  A3 pass=true 但 measured=null A4 输出文件不存在    A5 文件大小不符
  A6 格式与文件头不符            A7 像素尺寸不符      A8 dpi 不符
  A9 压缩标签不符                A10 色彩模式自相矛盾  A11 PDF 尺寸/页数不符
  A12 EPS BoundingBox 不符      A13 EPS 算子数不符/冒充渲染
  A14 越界诚实性声明
"""
import json
import os
import re
import sys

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
    if len(sys.argv) < 2:
        print('用法: audit_preflight.py <输出目录> [--json 报告路径]')
        return 2
    out_dir = sys.argv[1]
    if not os.path.isdir(out_dir):
        print('BLOCKED: 输出目录不存在: %s' % out_dir)
        return 2
    try:
        ok, findings = audit(out_dir)
    except (ValueError, json.JSONDecodeError) as e:
        rep = {'all_pass': False, 'status': 'blocked',
               'findings': ['A0 preflight.json 不是合法 JSON: %s' % str(e)[:200]]}
        if '--json' in sys.argv:
            p = sys.argv[sys.argv.index('--json') + 1]
            json.dump(rep, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print('BLOCKED: preflight.json 解析失败')
        return 2
    rep = {'source': 'audit_preflight', 'all_pass': ok,
           'status': 'ok' if ok else 'issues',
           'findings_count': len(findings), 'findings': findings,
           'method': 'third_party_remeasurement',
           'tools': ['PIL', 'pypdfium2', 'stdlib_regex'],
           'note': '不读导出参数，只重测真实落盘文件'}
    if '--json' in sys.argv:
        p = sys.argv[sys.argv.index('--json') + 1]
        json.dump(rep, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    for x in findings:
        print('  %s' % x)
    print('AUDIT %s (%d findings)' % ('PASS' if ok else 'FAIL', len(findings)))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
