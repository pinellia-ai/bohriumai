#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""input_manifest 层专项实测（按官方真实案例形态造材料）。

为什么单独造这套：官方公开集只发 input_manifest.json（实测下载确认），
四个案例 01-01..01-04 的文件清单与 exception 字段都是真实拿到的。
现有 selftest 的 demo 没有 manifest，测不出这一层。

四步实测：
  A 正例：四案各自的 manifest 被读到，case_id 以官方为准，声明文件全处理
  B 坏例：声明文件缺失 / 声明 SVG 未被处理 → 必须报对应码（判据非恒真）
  C 保留例外：terms.csv 要求改 T065，但 manifest 声明 T065 须保留
              → 必须跳过替换，且图里 T065 原样还在（反例对照：无 manifest 时会改）
  D 边界：无 manifest → 记 N/A 不假装；坏 JSON → 不崩；blocked 也带证据
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)  # 包内 selftest/ 的上一级就是包根
SCRIPT = os.path.join(PKG, 'scripts', 'unify_series.py')

PASS = FAIL = 0


def check(name, cond, extra=''):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('PASS %s' % name)
    else:
        FAIL += 1
        print('FAIL %s %s' % (name, extra))


A = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" width="320" height="200">
<rect x="10" y="10" width="300" height="180" fill="#ffffff" stroke="#333333" stroke-width="1"/>
<text x="20" y="30" font-family="Arial" font-size="12" fill="#111111">Sample T065</text>
<text x="20" y="50" font-family="Arial" font-size="11" fill="#c0392b">mean +/- SD</text>
<circle cx="80" cy="120" r="22" fill="#e74c3c" stroke="#2c3e50" stroke-width="2"/>
<g id="tube" data-object="tube" transform="translate(210,96)">
<rect x="0" y="0" width="16" height="34" fill="#ecf0f1" stroke="#2c3e50" stroke-width="2"/>
</g>
<rect x="140" y="100" width="60" height="40" fill="#27ae60" stroke="#2c3e50" stroke-width="2"/>
<line x1="20" y1="170" x2="300" y2="170" stroke="#7f8c8d" stroke-width="1"/>
<text x="20" y="188" font-family="Arial" font-size="10" fill="#555555">time (h)</text>
</svg>'''

B = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 320" width="200" height="320">
<rect x="8" y="8" width="184" height="304" fill="#ffffff" stroke="#444444" stroke-width="1"/>
<text x="16" y="28" font-family="Helvetica" font-size="13" fill="#000000">T065 replicate</text>
<text x="16" y="48" font-family="Helvetica" font-size="10" fill="#8e44ad">n = 3</text>
<polygon points="40,90 90,90 65,140" fill="#2980b9" stroke="#34495e" stroke-width="3"/>
<circle cx="140" cy="180" r="18" fill="#f39c12" stroke="#34495e" stroke-width="3"/>
<line x1="16" y1="280" x2="184" y2="280" stroke="#95a5a6" stroke-width="2"/>
<text x="16" y="300" font-family="Helvetica" font-size="9" fill="#666666">dose</text>
</svg>'''

C = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" width="300" height="200">
<rect x="5" y="5" width="290" height="190" fill="#ffffff" stroke="#222222" stroke-width="1"/>
<text x="14" y="26" font-family="Times New Roman" font-size="12" fill="#222222">T065 batch 2</text>
<ellipse cx="90" cy="110" rx="30" ry="20" fill="#16a085" stroke="#2c3e50" stroke-width="1.5"/>
<rect x="160" y="90" width="70" height="46" fill="#d35400" stroke="#2c3e50" stroke-width="1.5"/>
<text x="14" y="180" font-family="Times New Roman" font-size="10" fill="#777777">readout</text>
</svg>'''

TUBE = '''<svg xmlns="http://www.w3.org/2000/svg" width="24" height="40">
<rect x="6" y="4" width="12" height="32" fill="#bdc3c7" stroke="#2c3e50" stroke-width="1"/>
</svg>'''

STYLE = {'palette': {'primary': '#1f77b4', 'accent': '#ff7f0e',
                     'neutral': '#7f7f7f', 'bg': '#ffffff'},
         'font_family': 'DejaVu Sans', 'font_size': 11, 'stroke_width': 1.5}

EXC = '11-xx data.csv contains retained user-supplied T065 estimates'


def mkd(p):
    if not os.path.isdir(p):
        os.makedirs(p)
    return p


def build_case(root, cid, files, with_manifest=True, manifest_override=None,
               drop_files=(), extra_declare=()):
    """files: {相对 inputs/series 的名字: 内容}"""
    sdir = mkd(os.path.join(root, 'inputs', 'series'))
    for name, body in files.items():
        if name in drop_files:
            continue
        with open(os.path.join(sdir, name), 'w', encoding='utf-8') as f:
            f.write(body)
    declared = ['inputs/series/' + n for n in sorted(files)] + list(extra_declare)
    if with_manifest:
        man = {'case_id': cid, 'files': declared, 'turns': 1,
               'synthetic_fixture': True, 'exception': EXC}
        if manifest_override is not None:
            man = manifest_override
        with open(os.path.join(root, 'input_manifest.json'), 'w',
                  encoding='utf-8') as f:
            json.dump(man, f, ensure_ascii=False, indent=1)
    return sdir


def run(cwd, out, extra=()):
    cmd = [sys.executable, SCRIPT, '--no-png'] + list(extra)
    env = dict(os.environ, OUTPUT_DIR=out, PYTHONHASHSEED='1')
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    rj = os.path.join(out, 'result.json')
    res = {}
    if os.path.isfile(rj):
        try:
            res = json.load(open(rj, encoding='utf-8'))
        except Exception:
            pass
    return p.returncode, res, p.stdout + p.stderr


def codes(res):
    return {i.get('code') for i in (res.get('issues') or [])}


def chk(res, name):
    for c in (res.get('checks') or []):
        if c.get('name') == name:
            return c
    return {}


def main():
    tmp = tempfile.mkdtemp(prefix='c601man_')
    print('workdir', tmp)

    base = {'series_a.svg': A, 'series_b.svg': B,
            'style.json': json.dumps(STYLE, ensure_ascii=False)}

    # ---------------- A 正例：官方四案形态 ----------------
    print('\n--- A 正例：官方四案 manifest ---')
    cases = [
        ('01-01', dict(base)),
        ('01-02', dict(base, **{'series_c.svg': C})),
        ('01-03', dict(base, **{
            'assets_map.json': json.dumps({'mappings': [
                {'object': 'tube', 'asset': 'sample_tube.svg'}]}),
            'sample_tube.svg': TUBE, 'incubator.svg': TUBE,
            'plate_reader.svg': TUBE})),
        ('01-04', dict(base, **{'terms.csv': 'old,new\nmean +/- SD,mean ± SD\n'})),
    ]
    for cid, files in cases:
        root = mkd(os.path.join(tmp, 'A_' + cid))
        build_case(root, cid, files)
        out = os.path.join(root, 'out')
        rc, res, log = run(root, out)
        im = res.get('input_manifest') or {}
        check('A_%s_manifest_read' % cid, im.get('available') is True, log[-300:])
        check('A_%s_case_id_official' % cid, res.get('case_id') == cid,
              str(res.get('case_id')))
        check('A_%s_case_id_source' % cid,
              res.get('case_id_source') == 'input_manifest.json')
        check('A_%s_all_declared_processed' % cid,
              im.get('all_declared_processed') is True,
              json.dumps(im, ensure_ascii=False)[:300])
        check('A_%s_check_pass' % cid,
              chk(res, 'official_manifest_reconciled').get('pass') is True)
        check('A_%s_retention_tokens' % cid,
              'T065' in ((res.get('retention_exception') or {}).get('tokens') or []),
              json.dumps(res.get('retention_exception'), ensure_ascii=False))
        check('A_%s_rc_ok' % cid, rc == 0, 'rc=%s %s' % (rc, log[-200:]))

    # ---------------- B 坏例：判据必须真检出 ----------------
    print('\n--- B 坏例：声明与实物不符 ---')
    # B1 声明的文件磁盘上没有
    root = mkd(os.path.join(tmp, 'B1_missing'))
    build_case(root, '01-01', dict(base),
               extra_declare=['inputs/series/series_ghost.svg'])
    rc, res, log = run(root, os.path.join(root, 'out'))
    check('B1_missing_detected', 'manifest_file_missing' in codes(res),
          str(codes(res)))
    check('B1_all_processed_false',
          (res.get('input_manifest') or {}).get('all_declared_processed') is False)
    check('B1_check_not_pass',
          chk(res, 'official_manifest_reconciled').get('pass') is not True)

    # B2 声明的 SVG 存在但被判成素材漏处理（用一张无 viewBox 少图元的图，
    #    但文件名不含 series/fig → 会进 assets；assets 也算已处理，
    #    所以这里改用"声明了但被输出目录排除"不好造。
    #    真造法：声明一个 SVG，实物是坏 XML 且名字不含线索 → 被 continue 丢弃）
    root = mkd(os.path.join(tmp, 'B2_unprocessed'))
    files = dict(base)
    files['zzz_broken.svg'] = '<svg><unclosed>'
    build_case(root, '01-01', files)
    rc, res, log = run(root, os.path.join(root, 'out'))
    check('B2_unprocessed_detected',
          'manifest_file_unprocessed' in codes(res), str(codes(res)))
    check('B2_verdict_differs_from_A',
          (res.get('input_manifest') or {}).get('all_declared_processed') is False)

    # ---------------- C 保留例外 vs terms 授权（核心反例对照）----------------
    print('\n--- C 保留例外优先于 terms ---')
    conflict = dict(base, **{'terms.csv': 'old,new\nT065,TP-065\n'})
    # C1 有 manifest（声明 T065 保留）→ 必须不改
    root = mkd(os.path.join(tmp, 'C1_with_manifest'))
    build_case(root, '01-04', conflict)
    out = os.path.join(root, 'out')
    rc, res, log = run(root, out)
    check('C1_conflict_flagged', 'term_conflicts_retention' in codes(res),
          str(codes(res)))
    check('C1_protected_recorded',
          len(res.get('retention_protected_terms') or []) == 1,
          json.dumps(res.get('retention_protected_terms'), ensure_ascii=False))
    svgs = []
    fd = os.path.join(out, 'figures')
    if os.path.isdir(fd):
        svgs = [os.path.join(fd, f) for f in sorted(os.listdir(fd))
                if f.endswith('.svg')]
    bodies = [open(p, encoding='utf-8').read() for p in svgs]
    check('C1_T065_kept', bool(bodies) and all('T065' in b for b in bodies))
    check('C1_TP065_absent', bool(bodies) and all('TP-065' not in b for b in bodies))
    check('C1_retention_check_pass',
          chk(res, 'case_retention_exception_honored').get('pass') is True)

    # C2 无 manifest → 同一份 terms 会被执行（证明 C1 的保留不是恒真）
    root = mkd(os.path.join(tmp, 'C2_no_manifest'))
    build_case(root, '01-04', conflict, with_manifest=False)
    out2 = os.path.join(root, 'out')
    rc2, res2, log2 = run(root, out2)
    fd2 = os.path.join(out2, 'figures')
    bodies2 = []
    if os.path.isdir(fd2):
        bodies2 = [open(os.path.join(fd2, f), encoding='utf-8').read()
                   for f in sorted(os.listdir(fd2)) if f.endswith('.svg')]
    check('C2_term_applied_without_manifest',
          bool(bodies2) and any('TP-065' in b for b in bodies2),
          '对照失败：无 manifest 时也没替换，说明 C1 不能证明保留生效')
    check('C2_verdict_really_differs',
          any('TP-065' in b for b in bodies2)
          and all('TP-065' not in b for b in bodies))
    check('C2_manifest_na',
          (res2.get('input_manifest') or {}).get('available') is False)
    check('C2_check_is_na',
          chk(res2, 'official_manifest_reconciled').get('pass') is None)

    # ---------------- D 边界 ----------------
    print('\n--- D 边界与诚实性 ---')
    # D1 坏 manifest JSON → 不崩、记不可用
    root = mkd(os.path.join(tmp, 'D1_bad_json'))
    build_case(root, '01-01', dict(base), with_manifest=False)
    with open(os.path.join(root, 'input_manifest.json'), 'w') as f:
        f.write('{not json')
    rc, res, log = run(root, os.path.join(root, 'out'))
    check('D1_no_crash', rc in (0, 1), 'rc=%s' % rc)
    check('D1_manifest_unavailable',
          (res.get('input_manifest') or {}).get('available') is False)

    # D2 exception 非空但提不出标识 → needs_review，不假装读懂
    root = mkd(os.path.join(tmp, 'D2_vague_exc'))
    build_case(root, '01-01', dict(base), manifest_override={
        'case_id': '01-01',
        'files': ['inputs/series/' + n for n in sorted(base)],
        'exception': 'some values should be kept as is'})
    rc, res, log = run(root, os.path.join(root, 'out'))
    ret = res.get('retention_exception') or {}
    check('D2_needs_review', ret.get('needs_review') is True,
          json.dumps(ret, ensure_ascii=False))
    check('D2_no_fake_tokens', not ret.get('tokens'))
    check('D2_check_na_not_pass',
          chk(res, 'case_retention_exception_honored').get('pass') is None)

    # D3 blocked（无样式）也要带官方案例号
    root = mkd(os.path.join(tmp, 'D3_blocked'))
    build_case(root, '01-02', {'series_a.svg': A, 'series_b.svg': B})
    rc, res, log = run(root, os.path.join(root, 'out'))
    check('D3_blocked_rc', rc == 2, 'rc=%s' % rc)
    check('D3_blocked_case_id', res.get('case_id') == '01-02',
          str(res.get('case_id')))
    check('D3_blocked_manifest_present',
          (res.get('input_manifest') or {}).get('available') is True)
    check('D3_blocked_not_claim_processed',
          (res.get('input_manifest') or {}).get('all_declared_processed') is False)
    check('D3_blocked_contract_intact',
          all(k in res for k in ('figures', 'previews', 'assets_map', 'style')),
          str(sorted(res.keys()))[:300])

    # D4 跨种子字节一致（同输入两次跑，比产物结构哈希）
    print('\n--- D4 跨种子 ---')
    root = mkd(os.path.join(tmp, 'D4_seed'))
    build_case(root, '01-03', cases[2][1])
    hashes = []
    for seed in ('1', '999'):
        out = os.path.join(root, 'out' + seed)
        env = dict(os.environ, OUTPUT_DIR=out, PYTHONHASHSEED=seed)
        subprocess.run([sys.executable, SCRIPT, '--no-png'], cwd=root,
                       env=env, capture_output=True, text=True)
        fd = os.path.join(out, 'figures')
        h = hashlib.sha256()
        if os.path.isdir(fd):
            for f in sorted(os.listdir(fd)):
                if f.endswith('.svg'):
                    h.update(open(os.path.join(fd, f), 'rb').read())
        hashes.append(h.hexdigest())
    check('D4_cross_seed_identical', hashes[0] == hashes[1],
          '%s vs %s' % (hashes[0][:12], hashes[1][:12]))

    print('\n==== %d/%d PASS ====' % (PASS, PASS + FAIL))
    if FAIL:
        print('FAILED %d' % FAIL)
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())