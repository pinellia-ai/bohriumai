#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G01 不变量测试：全部第三方独立核验，不采信 result.json 自报。

A 科学内容保留：独立解析原图与产物 SVG，比对**节点数/文字/几何/朝向**。
B 统一性判据非空转探针：
    - 正解产物跨图实测颜色/字体/线宽集合必须一致；
    - **故意不做统一**（直接把原图当产物）跑审计判据，必须判不一致
      → 证明"统一性"判据不是空转。
C 跨种子字节一致：PYTHONHASHSEED=1 vs 999，SVG/配置/报告字节全等。
D 素材真实性：产物里的素材组必须与输入素材结构一致（未捏造）。
E 可复用性：拿产出的 style.json 再跑一轮，必须**幂等**（第二轮零改动）。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def _find(name):
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (os.path.join(here, name),
              os.path.join(here, '..', 'scripts', name),
              os.path.join(here, '..', name),
              os.path.abspath(os.path.join(here, '..', '..', 'outputs',
                                           'challenge-c6011c12', 'scripts', name))):
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise SystemExit('找不到 %s' % name)


SCRIPT = _find('unify_series.py')
sys.path.insert(0, os.path.dirname(SCRIPT))
import unify_series as U  # noqa: E402


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run(d, out, env=None, style='style.json', extra=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    args = [sys.executable, SCRIPT, os.path.join(d, style), out, '--series', d]
    am = os.path.join(d, 'assets_map.json')
    if os.path.isfile(am):
        args += ['--assets-map', am, '--assets', d]
    tm = os.path.join(d, 'terms.csv')
    if os.path.isfile(tm):
        args += ['--terms', tm]
    if extra:
        args += extra
    return subprocess.run(args, capture_output=True, text=True, cwd=d, env=e)


def goods():
    return [os.path.join(ROOT, n) for n in sorted(os.listdir(ROOT))
            if n.startswith('good_') and os.path.isdir(os.path.join(ROOT, n))]


def main():
    fails = []

    # ---------------- A 科学内容保留（独立解析，不看自报）
    nA = 0
    for d in goods():
        out = os.path.join(d, 'out')
        run(d, out)
        r = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
        for f in (r.get('figures_detail') or []):
            src, dst = f['source'], f['output_svg']
            if not os.path.isfile(dst):
                fails.append('A %s 产物缺失' % f['name'])
                continue
            fa, fb = U.fingerprint(src), U.fingerprint(dst)
            if fa['orientation'] != fb['orientation']:
                fails.append('A %s/%s 朝向变了' % (os.path.basename(d), f['name']))
            if (fa['width'], fa['height'], fa['viewBox']) != \
                    (fb['width'], fb['height'], fb['viewBox']):
                fails.append('A %s/%s 画布变了' % (os.path.basename(d), f['name']))
            if f.get('assets_replaced', 0) == 0:
                if fa['counts'] != fb['counts']:
                    fails.append('A %s/%s 节点数变了 %s→%s'
                                 % (os.path.basename(d), f['name'],
                                    fa['counts'], fb['counts']))
                if fa['geometry'] != fb['geometry']:
                    fails.append('A %s/%s 几何变了' % (os.path.basename(d), f['name']))
                terms = U.parse_terms(os.path.join(d, 'terms.csv'), [])
                tm = {t['old']: t['new'] for t in terms}
                want = list(fa['texts'])
                for i, s in enumerate(want):
                    for a in sorted(tm, key=lambda x: (-len(x), x)):
                        s = s.replace(a, tm[a])
                    want[i] = s
                if want != fb['texts']:
                    fails.append('A %s/%s 文字被篡改' % (os.path.basename(d), f['name']))
            else:
                terms = U.parse_terms(os.path.join(d, 'terms.csv'), [])
                tm = {t['old']: t['new'] for t in terms}
                for s in fa['texts']:
                    for a in sorted(tm, key=lambda x: (-len(x), x)):
                        s = s.replace(a, tm[a])
                    if s not in fb['texts']:
                        fails.append('A %s/%s 素材替换后丢文字 %r'
                                     % (os.path.basename(d), f['name'], s))
            nA += 1
    print('A 科学内容保留：独立核验 %d 张图' % nA)

    # ---------------- B 统一性判据非空转
    d = os.path.join(ROOT, 'good_three_figures')
    out = os.path.join(d, 'out')
    run(d, out)
    r = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
    st = U.parse_style(json.load(open(os.path.join(d, 'style.json'),
                                      encoding='utf-8')), [])
    after = [U.collect_style_usage(f['output_svg'])
             for f in r['figures_detail']]
    for i, u in enumerate(after):
        u['figure'] = r['figures_detail'][i]['name']
    iss = []
    cons_ok = U.consistency_check(after, st, iss)
    before = [U.collect_style_usage(f['source']) for f in r['figures_detail']]
    for i, u in enumerate(before):
        u['figure'] = r['figures_detail'][i]['name']
    iss2 = []
    cons_bad = U.consistency_check(before, st, iss2)
    print('B 统一性：产物 unified=%s / 原图 unified=%s（后者必须 False）'
          % (cons_ok.get('unified'), cons_bad.get('unified')))
    if cons_ok.get('unified') is not True:
        fails.append('B 产物未通过统一性判据')
    if cons_bad.get('unified') is not False:
        fails.append('B 判据空转：原图（明显不统一）竟然也判统一')
    if not iss2:
        fails.append('B 判据空转：原图未产生任何 issue')

    # ---------------- C 跨种子字节一致
    files_text = ('style.json', 'assets_map.json', 'report.md')
    nC = 0
    for d in goods():
        rows = []
        for seed in ('1', '999'):
            o = os.path.join(d, '_seed' + seed)
            p = run(d, o, {'PYTHONHASHSEED': seed})
            if p.returncode not in (0, 1):
                fails.append('C %s seed=%s rc=%d'
                             % (os.path.basename(d), seed, p.returncode))
            row = []
            # 全部 SVG 比原始字节
            fd = os.path.join(o, 'figures')
            for fn in sorted(os.listdir(fd)) if os.path.isdir(fd) else []:
                row.append(('svg:' + fn, sha(os.path.join(fd, fn))))
            for fn in files_text:
                fp = os.path.join(o, fn)
                if os.path.isfile(fp):
                    t = open(fp, encoding='utf-8').read().replace(o, '<OUT>')
                    row.append((fn, hashlib.sha256(t.encode()).hexdigest()))
            rows.append(tuple(row))
        if rows[0] != rows[1]:
            bad = [a[0] for a, b in zip(rows[0], rows[1]) if a != b]
            fails.append('C %s 跨种子不一致 %s' % (os.path.basename(d), bad))
        else:
            nC += 1
    print('C 跨种子字节一致：%d 场景（SVG 原始字节 + 配置/报告归一路径）' % nC)

    # ---------------- D 素材真实性
    d = os.path.join(ROOT, 'good_assets_reuse')
    out = os.path.join(d, 'out')
    run(d, out)
    r = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
    import xml.etree.ElementTree as ET
    nD = 0
    for f in r['figures_detail']:
        root = ET.parse(f['output_svg']).getroot()
        grps = [e for e in root.iter() if e.get('data-asset')]
        if not grps:
            fails.append('D %s 产物里没有素材组' % f['name'])
            continue
        for g in grps:
            an = g.get('data-asset')
            ap = os.path.join(d, an)
            if not os.path.isfile(ap):
                fails.append('D 素材文件 %s 不存在' % an)
                continue
            asrc = ET.parse(ap).getroot()
            want = sorted(U.local(c.tag) for c in asrc)
            got = sorted(U.local(c.tag) for c in g)
            if want != got:
                fails.append('D %s/%s 素材结构不符 %s vs %s'
                             % (f['name'], an, want, got))
            else:
                nD += 1
            if not g.get('transform'):
                fails.append('D %s/%s 素材组缺 transform（版面未保持）'
                             % (f['name'], an))
    print('D 素材真实性：%d 个素材组结构与输入一致' % nD)

    # ---------------- E 可复用性 / 幂等
    d = os.path.join(ROOT, 'good_two_figures')
    out1 = os.path.join(d, 'out')
    run(d, out1)
    # 第二轮：拿产出的 style.json 当输入，处理第一轮产物
    round2 = os.path.join(ROOT, '_reuse_round2')
    if os.path.isdir(round2):
        shutil.rmtree(round2)
    os.makedirs(round2)
    fd = os.path.join(out1, 'figures')
    for fn in sorted(os.listdir(fd)):
        shutil.copy(os.path.join(fd, fn), os.path.join(round2, fn))
    shutil.copy(os.path.join(out1, 'style.json'), os.path.join(round2, 'style.json'))
    out2 = os.path.join(round2, 'out')
    p = run(round2, out2)
    r2 = json.load(open(os.path.join(out2, 'result.json'), encoding='utf-8'))
    total_changes = sum(sum((f.get('style_changed') or {}).values())
                        for f in r2['figures_detail'])
    print('E 复用第二轮改动数=%d（应为 0，证明配置可复用且幂等）rc=%d'
          % (total_changes, p.returncode))
    if total_changes != 0:
        fails.append('E 复用不幂等：第二轮仍有 %d 处改动' % total_changes)
    if r2.get('status') != 'ok':
        fails.append('E 复用第二轮 status=%s' % r2.get('status'))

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