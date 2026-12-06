#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G01 独立审计器：**不采信 result.json 自报**，重新解析真实 SVG 核验。

接口：audit_series.py <输出目录> [--source 原图目录] [--style style.json]
                     [--assets-map P] [--terms P]
      零参数亦可：从 result.json 取输入线索后**独立重算**。

审计码：
  E0  输入/产物不可用（含崩栈兜底）
  E1  产物 SVG 缺失或无法解析
  E2  PNG 预览缺失 / 不是真实 PNG / 尺寸为零
  E3  PNG 预览与 SVG 内容不符（渲染的不是这张图）
  E4  output_contract 必需字段缺失或指向不存在的文件
  E5  节点数被改变（未做素材替换却变了）
  E6  几何坐标被改动（版面被挪动）
  E7  科学文字被篡改（terms 授权外）
  E8  版面朝向被改变
  E9  画布尺寸/viewBox 被改变
  E10 跨图字体集合不一致 / 未统一到目标字体
  E11 跨图线宽集合不一致 / 未统一到目标线宽
  E12 仍有彩色不在目标调色板内
  E13 素材组结构与输入素材不符（疑似捏造）
  E14 素材数量与要求不符
  E15 可复用配置缺失 / 为空 / 不可解析
  E16 复用不幂等（拿产出配置再跑仍有改动）
  E17 result.json 自报 all_pass=true 但独立核验有失败（自报不实）
  E18 PNG 是占位图（纯色/极低信息量，非真实渲染）

退出码：0 全通过 / 1 有失败 / 2 输入不可用。
"""
import json
import os
import re
import sys
import traceback

EXIT_OK, EXIT_FAIL, EXIT_UNUSABLE = 0, 1, 2


def load(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def is_png(p):
    try:
        with open(p, 'rb') as f:
            return f.read(8) == b'\x89PNG\r\n\x1a\n'
    except OSError:
        return False


def _import_u():
    """复用执行器的解析函数，但**核验逻辑独立重写**（不复用其判定）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (here, os.path.join(here, 'scripts'), os.path.join(here, '..')):
        if os.path.isfile(os.path.join(c, 'unify_series.py')):
            sys.path.insert(0, c)
            import unify_series as U
            return U
    return None


def audit(out_dir, source_dir=None, style_path=None, amap_path=None, terms_path=None):
    U = _import_u()
    F, W = [], []

    def fail(c, m):
        F.append({'code': c, 'detail': m})

    def warn(c, m):
        W.append({'code': c, 'detail': m})

    if U is None:
        fail('E0', '找不到 unify_series.py，无法解析 SVG')
        return {'status': 'fail', 'failures': F, 'warnings': W, 'verified': False}

    res = load(os.path.join(out_dir, 'result.json'))
    if res is None:
        fail('E0', 'result.json 缺失或不可解析')
        return {'status': 'fail', 'failures': F, 'warnings': W, 'verified': False}

    detail = res.get('figures_detail') or []
    if not detail:
        fail('E1', 'result.json 未登记任何图稿')
        return {'status': 'fail', 'failures': F, 'warnings': W, 'verified': False}

    # --- E4 契约（独立读 case.json，不硬编码文件名）
    case = None
    for d in (os.path.dirname(str(style_path or '')) or '.', source_dir or '.', '.'):
        c = load(os.path.join(d, 'case.json'))
        if isinstance(c, dict):
            case = c
            break
    oc = (case or {}).get('output_contract') or {}
    if not oc:
        oc = {'figures': {'type': 'path_list', 'required': True, 'value': 'figures/'},
              'previews': {'type': 'path_list', 'required': True, 'value': 'previews/'},
              'assets_map': {'type': 'path', 'required': True, 'value': 'assets_map.json'},
              'style': {'type': 'path', 'required': True, 'value': 'style.json'}}
    for k in sorted(oc.keys()):
        spec = oc[k] or {}
        val = spec.get('value') if isinstance(spec, dict) else spec
        typ = spec.get('type') if isinstance(spec, dict) else None
        if not isinstance(val, str):
            continue
        if typ in ('path_list', 'list', 'paths') or val.endswith('/'):
            got = res.get(k)
            if not isinstance(got, list) or not got:
                fail('E4', '契约字段 %s 为空或缺失' % k)
            else:
                for p in got:
                    # 重锚到被审目录：只认文件名，不信绝对路径
                    local_p = os.path.join(out_dir, val, os.path.basename(str(p)))
                    if not os.path.isfile(local_p) and not os.path.isfile(str(p)):
                        fail('E4', '契约字段 %s 指向不存在的文件 %s' % (k, p))
                    elif not os.path.isfile(local_p):
                        fail('E4', '契约字段 %s 的文件不在被审目录内：%s'
                             % (k, os.path.basename(str(p))))
        else:
            p = os.path.join(out_dir, val)
            if not os.path.isfile(p):
                fail('E4', '契约要求的文件 %s 不在输出目录' % val)
            elif not res.get(k):
                fail('E4', 'result.json 缺契约字段 %s' % k)

    # --- 输入线索独立解析
    sraw = load(style_path) if style_path else None
    if sraw is None and res.get('style_path'):
        sraw = load(res['style_path'])
    if sraw is None:
        fail('E0', '找不到输入样式配置，无法核验统一性')
        return {'status': 'fail', 'failures': F, 'warnings': W, 'verified': False}
    st = U.parse_style(sraw, [])
    terms = U.parse_terms(terms_path or res.get('terms_input'), [])
    tm = {t['old']: t['new'] for t in terms}
    amap = load(amap_path) if amap_path else None
    if amap is None and res.get('assets_map_input'):
        amap = load(res['assets_map_input'])
    mappings = U.parse_assets_map(amap, []) if amap else []

    # --- 逐图独立核验
    usages = []
    n_checked = 0
    for f in detail:
        name = f.get('name')
        # **以被审目录里的真实文件为准**，绝不直接用 result.json 记的路径：
        # 那个路径可能指向别处（另一份未篡改的产物），
        # 信它就等于"审了别的文件"，篡改完全查不出来（实测踩过的坑）。
        dst = os.path.join(out_dir, 'figures', str(name))
        if not os.path.isfile(dst):
            # 被审目录里没这张图 → 直接报 E1（产物缺失），
            # 不要退回 result.json 记的别处路径继续核验（那是审了别的文件），
            # 也不要让笼统的 E4 盖掉更具体的诊断。
            fail('E1', '%s 产物 SVG 在被审目录中缺失' % name)
            pv0 = os.path.join(out_dir, 'previews',
                               os.path.splitext(str(name))[0] + '.png')
            if not os.path.isfile(pv0):
                fail('E2', '%s PNG 预览在被审目录中缺失' % name)
            continue
        src = f.get('source')
        if source_dir:
            cand = os.path.join(source_dir, str(name))
            if os.path.isfile(cand):
                src = cand
        if not dst or not os.path.isfile(str(dst)):
            fail('E1', '%s 产物 SVG 缺失' % name)
            continue
        try:
            fb = U.fingerprint(dst)
        except Exception as e:
            fail('E1', '%s 产物 SVG 无法解析: %s' % (name, str(e)[:120]))
            continue
        if not src or not os.path.isfile(str(src)):
            warn('E1', '%s 原图不可用，内容保留无法核验' % name)
            continue
        try:
            fa = U.fingerprint(src)
        except Exception as e:
            fail('E1', '%s 原图无法解析: %s' % (name, str(e)[:120]))
            continue
        n_checked += 1
        if fa['orientation'] != fb['orientation']:
            fail('E8', '%s 朝向 %s → %s' % (name, fa['orientation'], fb['orientation']))
        if (fa['width'], fa['height'], fa['viewBox']) != \
                (fb['width'], fb['height'], fb['viewBox']):
            fail('E9', '%s 画布/viewBox 被改变' % name)
        replaced = f.get('assets_replaced', 0) or 0
        # 素材替换数**独立重数**，不信自报
        import xml.etree.ElementTree as ET
        try:
            root = ET.parse(dst).getroot()
            grps = [e for e in root.iter() if e.get('data-asset')]
        except Exception:
            grps = []
        if len(grps) != replaced:
            warn('E13', '%s 自报素材替换 %d，实测素材组 %d'
                 % (name, replaced, len(grps)))
        real_replaced = len(grps)
        if real_replaced == 0:
            if fa['counts'] != fb['counts']:
                fail('E5', '%s 未做素材替换却节点数变了 %s → %s'
                     % (name, fa['counts'], fb['counts']))
            if fa['geometry'] != fb['geometry']:
                d = [g for g in fa['geometry'] if g not in fb['geometry']]
                fail('E6', '%s 几何被改动，样本 %s' % (name, d[:5]))
            want = list(fa['texts'])
            for i, s in enumerate(want):
                for a in sorted(tm, key=lambda x: (-len(x), x)):
                    s = s.replace(a, tm[a])
                want[i] = s
            if want != fb['texts']:
                miss = [t for t in want if t not in fb['texts']]
                extra = [t for t in fb['texts'] if t not in want]
                fail('E7', '%s 科学文字被篡改，丢失 %s 多出 %s'
                     % (name, miss[:3], extra[:3]))
        else:
            for s in fa['texts']:
                for a in sorted(tm, key=lambda x: (-len(x), x)):
                    s = s.replace(a, tm[a])
                if s not in fb['texts']:
                    fail('E7', '%s 素材替换后丢失科学文字 %r' % (name, s))
            # E13 素材结构独立核验
            for g in grps:
                an = g.get('data-asset')
                ap = None
                for dd in (source_dir, os.path.dirname(str(src)), '.'):
                    if dd and os.path.isfile(os.path.join(dd, str(an))):
                        ap = os.path.join(dd, str(an))
                        break
                if not ap:
                    fail('E13', '%s 素材 %s 找不到，无法核验是否捏造' % (name, an))
                    continue
                try:
                    asrc = ET.parse(ap).getroot()
                except Exception:
                    fail('E13', '%s 素材 %s 无法解析' % (name, an))
                    continue
                want_t = sorted(U.local(c.tag) for c in asrc)
                got_t = sorted(U.local(c.tag) for c in g)
                if want_t != got_t:
                    fail('E13', '%s/%s 素材结构不符 %s vs %s'
                         % (name, an, want_t, got_t))
                if not g.get('transform'):
                    fail('E13', '%s/%s 素材组缺 transform，版面未保持' % (name, an))
        u = U.collect_style_usage(dst)
        u['figure'] = name
        usages.append(u)

        # --- E2/E3/E18 PNG 预览
        pv = os.path.join(out_dir, 'previews',
                          os.path.splitext(str(name))[0] + '.png')
        # 同样**不回退**到 result.json 记的别处路径
        if not pv or not os.path.isfile(str(pv)):
            fail('E2', '%s PNG 预览缺失' % name)
        elif not is_png(pv):
            fail('E2', '%s PNG 预览不是真实 PNG' % name)
        else:
            try:
                from PIL import Image
                import numpy as np
                im = Image.open(pv).convert('RGB')
                a = np.asarray(im)
                if im.size[0] < 8 or im.size[1] < 8:
                    fail('E2', '%s PNG 尺寸过小 %s' % (name, im.size))
                uniq = len(np.unique(a.reshape(-1, 3), axis=0))
                if uniq < 4:
                    fail('E18', '%s PNG 仅 %d 种颜色，疑似占位图而非真实渲染'
                         % (name, uniq))
                # E3 预览必须与 SVG 尺寸成比例（渲染的是这张图）
                sw, sh = U._svg_size(ET.parse(dst).getroot())
                if sw and sh:
                    r_svg = sw / float(sh)
                    r_png = im.size[0] / float(im.size[1])
                    if abs(r_svg - r_png) > 0.05 * max(r_svg, r_png):
                        fail('E3', '%s PNG 宽高比 %.3f 与 SVG %.3f 不符'
                             % (name, r_png, r_svg))
                im.close()
            except Exception as e:
                fail('E2', '%s PNG 无法解码: %s' % (name, str(e)[:120]))

    # --- E10/E11/E12 统一性（独立重算集合）
    if usages:
        fonts = [tuple(u['font_families']) for u in usages]
        widths = [tuple(u['stroke_widths']) for u in usages]
        if len(set(fonts)) > 1:
            fail('E10', '跨图字体集合不一致 %s' % fonts)
        if st.get('font_family'):
            bad = [u['figure'] for u in usages
                   if u['font_families']
                   and any(x != st['font_family'] for x in u['font_families'])]
            if bad:
                fail('E10', '未统一到目标字体 %s：%s' % (st['font_family'], bad))
        if len(set(widths)) > 1:
            fail('E11', '跨图线宽集合不一致 %s' % widths)
        if st.get('stroke_width') is not None:
            want = U._fmt_num(st['stroke_width'])
            bad = [u['figure'] for u in usages
                   if u['stroke_widths'] and any(x != want for x in u['stroke_widths'])]
            if bad:
                fail('E11', '未统一到目标线宽 %s：%s' % (want, bad))
        pal = st.get('palette') or {}
        target = {pal[k] for k in sorted(pal)} | set(st.get('color_list') or [])
        if target:
            off = {}
            for u in usages:
                bad = [c for c in u['colors']
                       if c not in target and U._is_chromatic(c)]
                if bad:
                    off[u['figure']] = bad
            if off:
                fail('E12', '仍有彩色不在目标调色板内 %s'
                     % json.dumps(off, ensure_ascii=False)[:200])

    # --- E14 素材数量（独立重数，按对象跨图累计）
    for m in mappings:
        if m.get('count') is None:
            continue
        obj = m.get('object')
        total = 0
        seen_any = False
        for f in detail:
            dst = os.path.join(out_dir, 'figures', str(f.get('name')))
            if not os.path.isfile(dst):
                continue
            try:
                import xml.etree.ElementTree as ET
                root = ET.parse(dst).getroot()
                n = sum(1 for e in root.iter() if e.get('data-object') == str(obj))
                total += n
                if n:
                    seen_any = True
            except Exception:
                pass
        if seen_any and m.get('stages') is None:
            # 未限定 stages 时每图都应有 count 个
            nfig = len([f for f in detail
                        if os.path.isfile(os.path.join(out_dir, 'figures',
                                                       str(f.get('name'))))])
            if total != m['count'] * nfig:
                fail('E14', '对象 %s 要求每图 %d 个，%d 图实测共 %d 个'
                     % (obj, m['count'], nfig, total))

    # --- E15 可复用配置
    sp = os.path.join(out_dir, 'style.json')
    ap2 = os.path.join(out_dir, 'assets_map.json')
    sconf = load(sp)
    aconf = load(ap2)
    if not isinstance(sconf, dict) or not sconf.get('color_mapping'):
        if st.get('palette') or st.get('color_list'):
            fail('E15', '可复用样式配置缺失或无颜色映射表')
    if not isinstance(aconf, dict) or 'mappings' not in aconf:
        fail('E15', '可复用素材映射缺失或结构不合法')
    elif mappings and not aconf['mappings']:
        fail('E15', '输入有 %d 条映射但产出配置为空' % len(mappings))

    # --- E16 复用幂等（真实再跑一轮）
    e16 = _idempotence(out_dir, sp, U)
    if e16 is not None:
        if e16 > 0:
            fail('E16', '拿产出配置再跑一轮仍有 %d 处改动（不幂等，配置不可靠复用）' % e16)
        elif e16 == -1:
            warn('E16', '幂等复跑未能执行（缺执行器或输入）')

    # --- E17 自报不实
    if res.get('all_pass') is True and F:
        fail('E17', 'result.json 自报 all_pass=true，但独立核验有 %d 项失败' % len(F))

    return {'status': 'fail' if F else 'pass', 'failures': F, 'warnings': W,
            'verified': True,
            'measured': {'figures_checked': n_checked,
                         'font_sets': [list(x) for x in
                                       {tuple(u['font_families']) for u in usages}],
                         'stroke_sets': [list(x) for x in
                                         {tuple(u['stroke_widths']) for u in usages}],
                         'idempotence_changes': e16}}


def _idempotence(out_dir, style_conf, U):
    """拿产出的 style.json 处理产物 SVG，看还有没有改动。"""
    import shutil
    import subprocess
    import tempfile
    here = os.path.dirname(os.path.abspath(__file__))
    script = None
    for c in (os.path.join(here, 'unify_series.py'),
              os.path.join(here, 'scripts', 'unify_series.py')):
        if os.path.isfile(c):
            script = c
            break
    fd = os.path.join(out_dir, 'figures')
    if not script or not os.path.isdir(fd) or not os.path.isfile(style_conf):
        return -1
    svgs = [f for f in sorted(os.listdir(fd)) if f.endswith('.svg')]
    if not svgs:
        return -1
    work = tempfile.mkdtemp(prefix='g01_idem_')
    try:
        for f in svgs:
            shutil.copy(os.path.join(fd, f), os.path.join(work, f))
        shutil.copy(style_conf, os.path.join(work, 'style.json'))
        out2 = os.path.join(work, 'out')
        p = subprocess.run([sys.executable, script,
                            os.path.join(work, 'style.json'), out2,
                            '--series', work, '--no-png'],
                           capture_output=True, text=True, timeout=180)
        r = load(os.path.join(out2, 'result.json'))
        if not isinstance(r, dict):
            return -1
        return sum(sum((f.get('style_changed') or {}).values())
                   for f in (r.get('figures_detail') or []))
    except Exception:
        return -1
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv):
    flags = ('--source', '--style', '--assets-map', '--terms')
    pos, opts = [], {}
    i = 0
    while i < len(argv):
        if argv[i] in flags:
            if i + 1 < len(argv):
                opts[argv[i][2:]] = argv[i + 1]
            i += 2
            continue
        pos.append(argv[i]); i += 1
    if not pos:
        print('usage: audit_series.py <输出目录> [--source D] [--style P] '
              '[--assets-map P] [--terms P]')
        return EXIT_UNUSABLE
    out_dir = os.path.abspath(pos[0])
    if not os.path.isdir(out_dir):
        print('UNUSABLE 输出目录不存在: %s' % out_dir)
        return EXIT_UNUSABLE
    try:
        rep = audit(out_dir, opts.get('source'), opts.get('style'),
                    opts.get('assets-map'), opts.get('terms'))
    except Exception as e:
        rep = {'status': 'input_unusable',
               'failures': [{'code': 'E0', 'detail': '审计器异常: %s' % str(e)[:200]}],
               'warnings': [], 'verified': False,
               'traceback': traceback.format_exc()[-800:]}
    try:
        with open(os.path.join(out_dir, 'audit_report.json'), 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=1, sort_keys=True)
    except OSError:
        pass
    st = rep['status']
    print('AUDIT %s | failures=%d warnings=%d verified=%s'
          % (st.upper(), len(rep['failures']), len(rep['warnings']), rep.get('verified')))
    for x in rep['failures']:
        print('  FAIL %s %s' % (x['code'], x['detail']))
    for x in rep['warnings']:
        print('  WARN %s %s' % (x['code'], x['detail']))
    if st == 'pass':
        return EXIT_OK
    if st == 'input_unusable':
        return EXIT_UNUSABLE
    return EXIT_FAIL


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))