#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S06 四步实测批量 runner。

纪律：
  - 不丢弃 stderr，失败时原样打印
  - 退出码用真实 $?（不经管道），正例必须 rc=0
  - 校 preflight.json 的 required/measured/pass/all_pass 结构完整性
  - **用 PIL / pypdfium2 作第三方裁判独立复核 measured**，不信脚本自报
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, '..', 'scripts', 'export_artwork.py'))

# 坏例的预期 reason（early_blocked）或预期不通过项
BAD_EXPECT = {
    'bad_no_filename': ('blocked', 'file_name_missing'),
    'bad_format_unsupported': ('blocked', 'format_unresolved'),
    'bad_no_make_figure': ('blocked', 'make_figure_unavailable'),
    'bad_plot_raises': ('blocked', 'make_figure_raised'),
    'bad_not_figure': ('blocked', 'make_figure_not_figure'),
    'bad_tiff_vector_required': ('issues', None),
    'bad_eps_transparency_required': ('issues', None),
    'bad_size_limit_exceeded': ('issues', None),
    'bad_req_file_missing': ('blocked', 'requirements_unusable'),
    'bad_script_missing': ('blocked', 'make_figure_unavailable'),
    'bad_req_not_json': ('blocked', 'requirements_unusable'),
}


def run(case_dir, out_dir, seed=None):
    env = dict(os.environ)
    if seed is not None:
        env['PYTHONHASHSEED'] = str(seed)
    req = os.path.join(case_dir, 'requirements.json')
    scr = os.path.join(case_dir, 'make_figure.py')
    os.makedirs(out_dir, exist_ok=True)
    p = subprocess.run([sys.executable, SCRIPT, req, scr, out_dir],
                       capture_output=True, text=True, env=env)
    return p


def jload(p):
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return None


def third_party_check(out_dir, pre):
    """用 PIL / pypdfium2 独立复核实测值。返回 (ok, notes)。"""
    notes = []
    fn = pre.get('file') or pre.get('output_file') or pre.get('file_name')
    if not fn:
        return False, ['无法从 preflight 定位输出文件名']
    path = fn if os.path.isabs(fn) else os.path.join(out_dir, os.path.basename(fn))
    if not os.path.isfile(path):
        return False, ['输出文件不存在: %s' % path]
    ext = os.path.splitext(path)[1].lower()
    measured = {c.get('check'): c.get('measured') for c in pre.get('checks', [])}
    if ext in ('.tif', '.tiff'):
        try:
            from PIL import Image
            im = Image.open(path)
            dpi = im.info.get('dpi')
            pd = measured.get('pixel_dimensions') or {}
            if isinstance(pd, dict):
                if pd.get('width') is not None and im.size[0] != pd['width']:
                    notes.append('pixel_width 自报 %s vs PIL %s' % (pd['width'], im.size[0]))
                if pd.get('height') is not None and im.size[1] != pd['height']:
                    notes.append('pixel_height 自报 %s vs PIL %s' % (pd['height'], im.size[1]))
            rd = measured.get('resolution_dpi') or {}
            if dpi and isinstance(rd, dict) and rd.get('x') is not None:
                if abs(float(dpi[0]) - float(rd['x'])) > 0.51:
                    notes.append('dpi_x 自报 %s vs PIL %s' % (rd['x'], dpi[0]))
            im.close()
        except ImportError:
            notes.append('PIL 不可用，跳过 TIFF 第三方复核')
    elif ext == '.pdf':
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(path)
            n = len(doc)
            if n < 1:
                notes.append('PDF 页数为 0')
            w, h = doc[0].get_size()
            if measured.get('physical_width_inch') is not None:
                if abs(w / 72.0 - float(measured['physical_width_inch'])) > 0.02:
                    notes.append('width_inch 自报 %s vs pdfium %.4f'
                                 % (measured['physical_width_inch'], w / 72.0))
            doc.close()
        except ImportError:
            notes.append('pypdfium2 不可用，跳过 PDF 第三方复核')
    # 文件大小硬核对（所有格式）
    real = os.path.getsize(path)
    if measured.get('file_size_bytes') is not None and measured['file_size_bytes'] != real:
        notes.append('file_size_bytes 自报 %s vs 实际 %s' % (measured['file_size_bytes'], real))
    return (not notes), notes


def check_preflight_structure(pre):
    bad = []
    if not isinstance(pre, dict):
        return ['preflight 不是 dict']
    if 'all_pass' not in pre:
        bad.append('缺 all_pass')
    checks = pre.get('checks')
    if not isinstance(checks, list) or not checks:
        bad.append('缺 checks 列表')
        return bad
    for c in checks:
        for k in ('check', 'required', 'measured', 'pass'):
            if k not in c:
                bad.append('check %s 缺 %s' % (c.get('check'), k))
    return bad


def main():
    cases = sorted(d for d in os.listdir(HERE)
                   if os.path.isdir(os.path.join(HERE, d))
                   and (d.startswith('good_') or d.startswith('bad_')))
    root = os.path.join(HERE, '_runs')
    os.makedirs(root, exist_ok=True)
    npass = nfail = 0
    fails = []
    for name in cases:
        cd = os.path.join(HERE, name)
        od = os.path.join(root, name)
        p = run(cd, od)
        pre = jload(os.path.join(od, 'preflight.json'))
        res = jload(os.path.join(od, 'result.json'))
        problems = []
        if name.startswith('good_'):
            if p.returncode != 0:
                problems.append('rc=%d 期望 0' % p.returncode)
            sb = check_preflight_structure(pre)
            problems += sb
            if pre is not None and pre.get('all_pass') is not True:
                bad_items = [c['check'] for c in pre.get('checks', [])
                             if c.get('pass') is False]
                problems.append('all_pass=%s 未通过项=%s' % (pre.get('all_pass'), bad_items))
            if pre is not None:
                ok, notes = third_party_check(od, pre)
                if not ok:
                    problems.append('第三方裁判不一致: ' + '; '.join(notes))
        else:
            kind, reason = BAD_EXPECT.get(name, ('issues', None))
            want_rc = 2 if kind == 'blocked' else 1
            if p.returncode != want_rc:
                problems.append('rc=%d 期望 %d' % (p.returncode, want_rc))
            if pre is None:
                problems.append('无 preflight.json（blocked 也必须落诚实报告）')
            else:
                problems += check_preflight_structure(pre)
                if pre.get('all_pass') is not False:
                    problems.append('坏例 all_pass=%s 期望 False' % pre.get('all_pass'))
            if reason:
                got = ((res or {}).get('blocked_reason')
                       or (pre or {}).get('blocked_reason')
                       or ((res or {}).get('status_detail') or ''))
                blob = json.dumps({'r': res, 'p': pre}, ensure_ascii=False)
                if reason not in blob:
                    problems.append('未检出预期 reason=%s' % reason)
        if res is None:
            problems.append('无 result.json')
        else:
            for k in ('sources', 'uncertainty', 'changes'):
                if k not in res:
                    problems.append('result 缺 %s' % k)
        if problems:
            nfail += 1
            fails.append((name, problems))
            print('FAIL %-34s rc=%d' % (name, p.returncode))
            for x in problems:
                print('       - %s' % x)
            if p.returncode not in (0,) or name.startswith('bad_'):
                tail = (p.stderr or '').strip().splitlines()[-4:]
                for t in tail:
                    print('       stderr| %s' % t)
        else:
            npass += 1
            ap = (pre or {}).get('all_pass')
            print('PASS %-34s rc=%d all_pass=%s' % (name, p.returncode, ap))
    print('\n==== %d PASS / %d FAIL （共 %d）====' % (npass, nfail, len(cases)))
    return 1 if nfail else 0


if __name__ == '__main__':
    sys.exit(main())