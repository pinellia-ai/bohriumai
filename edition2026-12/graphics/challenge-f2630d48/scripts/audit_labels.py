#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G04 独立审计器：不采信 fix_labels 的自报值，重开真实文件重新核验。

用法：audit_labels.py <输出目录> [--original 原图.png] [--edits edits.json]
                      [--json 报告路径]
退出码：0 全部通过 / 1 有审计失败 / 2 输入不可用

审计码：
  C0  产物缺失/不可读        C1  figure.png 不是真实 PNG
  C2  画布尺寸被改变         C3  保护区外有像素改动（第4维度硬判据）
  C4  非文字图元被改动       C5  声称已应用但像素零改动（假修改）
  C6  文字不逐字（删限定语） C7  字号低于要求下限
  C8  语言版本不符           C9  labels_check 自报与实测不符
  C10 all_pass 谎报          C11 checks 缺结构化字段
  C12 result.json 契约缺项   C13 honesty 块缺失/自相矛盾
  C14 对照图缺失或未标目标区 C15 声称自行翻译术语
"""
import json
import os
import re
import sys

EXIT_OK, EXIT_FAIL, EXIT_BAD = 0, 1, 2


def jload(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def is_png(p):
    try:
        with open(p, 'rb') as f:
            return f.read(8) == b'\x89PNG\r\n\x1a\n'
    except OSError:
        return False


def audit(out_dir, orig=None, edits_path=None):
    F, W = [], []

    def fail(code, msg):
        F.append({'code': code, 'detail': msg})

    def warn(code, msg):
        W.append({'code': code, 'detail': msg})

    if not os.path.isdir(out_dir):
        return {'status': 'input_unusable', 'failures': [
            {'code': 'C0', 'detail': '输出目录不存在: %s' % out_dir}], 'warnings': []}

    need = ('figure.png', 'labels_check.json', 'result.json')
    for fn in need:
        if not os.path.isfile(os.path.join(out_dir, fn)):
            fail('C0', '缺产物 %s' % fn)
    if F:
        return {'status': 'fail', 'failures': F, 'warnings': W}

    fig = os.path.join(out_dir, 'figure.png')
    if not is_png(fig):
        fail('C1', 'figure.png 文件头不是 PNG')
        # 不是真实 PNG 就无法做任何像素核验，必须在此返回。
        # 继续往下会让 PIL 抛 UnidentifiedImageError 崩栈——那样退出码 1
        # 是"程序异常"而非"审计判定失败"，等于没有审计结论。
        return {'status': 'fail', 'failures': F, 'warnings': W,
                'pixel_verified': False}

    try:
        lc = jload(os.path.join(out_dir, 'labels_check.json'))
        rj = jload(os.path.join(out_dir, 'result.json'))
    except Exception as e:
        fail('C0', 'JSON 不可解析: %s' % str(e)[:160])
        return {'status': 'fail', 'failures': F, 'warnings': W}

    labels = lc.get('labels') or []
    checks = lc.get('checks') or []

    # ---- C11 checks 结构化 ----
    for c in checks:
        for k in ('check', 'required', 'measured', 'pass'):
            if k not in c:
                fail('C11', 'check 缺字段 %s: %s' % (k, json.dumps(c, ensure_ascii=False)[:120]))
                break
        if 'pass' in c and c['pass'] not in (True, False, None):
            fail('C11', 'pass 值非布尔/null: %r' % c['pass'])

    # ---- 定位原图 ----
    if orig is None:
        for s in (rj.get('sources', {}) or {}).get('inputs', []) or []:
            if s.get('role') in ('original', 'original_png', 'image') and s.get('path'):
                if os.path.isfile(s['path']):
                    orig = s['path']
                    break
    if orig is None or not os.path.isfile(orig):
        warn('C0', '未找到原图，跳过逐像素核验（不声称已核验）')
        pixel_verified = False
    else:
        pixel_verified = True

    guard = lc.get('pixel_guard') or {}
    if pixel_verified:
        from PIL import Image
        try:
            a = Image.open(orig).convert('RGB')
            b = Image.open(fig).convert('RGB')
        except Exception as e:
            fail('C1', '图像无法解码，无法核验像素: %s' % str(e)[:160])
            return {'status': 'fail', 'failures': F, 'warnings': W,
                    'pixel_verified': False}
        if a.size != b.size:
            fail('C2', '画布尺寸 %s → %s' % (a.size, b.size))
        else:
            pa, pb = a.load(), b.load()
            Wd, Hd = a.size
            boxes = [tuple(l['erase_bbox']) for l in labels
                     if l.get('applied') and l.get('erase_bbox')]
            pts = []
            for y in range(Hd):
                for x in range(Wd):
                    if pa[x, y] != pb[x, y]:
                        pts.append((x, y))
            outside = [p for p in pts
                       if not any(x0 <= p[0] < x1 and y0 <= p[1] < y1
                                  for (x0, y0, x1, y1) in boxes)]
            if outside:
                fail('C3', '保护区外 %d 像素被改动，样例 %s'
                     % (len(outside), outside[:6]))
            # C9 自报对账
            rep_out = guard.get('changed_pixels_outside_targets')
            if rep_out is not None and int(rep_out) != len(outside):
                fail('C9', '自报区外改动 %s vs 实测 %d' % (rep_out, len(outside)))
            rep_tot = guard.get('changed_pixels_total')
            if rep_tot is not None and int(rep_tot) != len(pts):
                fail('C9', '自报总改动 %s vs 实测 %d' % (rep_tot, len(pts)))
            # C4 非文字图元
            pset = set(pts)
            prot = []
            for l in (rj.get('labels_detail') or []):
                prot += [tuple(c) for c in (l.get('protected_ink_cells') or [])]
            pc = sum(1 for c in prot if c in pset)
            if pc:
                fail('C4', '%d 个非文字图元像素被改动（指示关系未保持）' % pc)
            rep_pc = guard.get('non_text_graphics_changed')
            if rep_pc is not None and prot and int(rep_pc) != pc:
                fail('C9', '自报图元改动 %s vs 实测 %d' % (rep_pc, pc))
            # C5 假修改
            for l in labels:
                if not l.get('applied') or not l.get('erase_bbox'):
                    continue
                x0, y0, x1, y1 = l['erase_bbox']
                n = sum(1 for (px, py) in pts
                        if x0 <= px < x1 and y0 <= py < y1)
                if n == 0:
                    fail('C5', '标签 %s 声称已应用但该区像素零改动' % l.get('id'))
        a.close()
        b.close()

    # ---- C6 文字逐字 ----
    want_map = {}
    if edits_path and os.path.isfile(edits_path):
        try:
            raw = jload(edits_path)
            items = raw.get('edits') if isinstance(raw, dict) else raw
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict):
                        o = it.get('old') or it.get('from')
                        n = it.get('new') or it.get('to')
                        if o and n:
                            want_map[str(o)] = str(n)
        except Exception:
            pass
    for l in labels:
        if not l.get('applied'):
            continue
        joined = re.sub(r'\s+', '', ''.join(l.get('lines') or []))
        tgt = re.sub(r'\s+', '', str(l.get('new') or ''))
        if l.get('mode') == 'delete':
            continue
        if tgt and tgt not in joined:
            fail('C6', '标签 %s 实际文字 %r 未完整包含目标 %r'
                 % (l.get('id'), joined, tgt))
        if l.get('old') in want_map:
            exp = re.sub(r'\s+', '', want_map[l['old']])
            if exp not in joined:
                fail('C6', '标签 %s 与输入 edits 给定文本不符（期望含 %r）'
                     % (l.get('id'), exp))

    # ---- C7 字号下限 ----
    fr = lc.get('font_rules') or {}
    ms = fr.get('min_size_px') or fr.get('min_font_size')
    try:
        ms = float(ms) if ms else None
    except (TypeError, ValueError):
        ms = None
    if ms:
        for l in labels:
            if l.get('applied') and l.get('font_size_px'):
                if float(l['font_size_px']) < ms - 0.01:
                    fail('C7', '标签 %s 字号 %s < 下限 %s'
                         % (l.get('id'), l['font_size_px'], ms))

    # ---- C8 语言 ----
    lang = lc.get('language')
    if lang in ('zh', 'en'):
        for l in labels:
            if not l.get('applied') or not l.get('lines'):
                continue
            txt = ''.join(l['lines'])
            cjk = any(ord(c) > 0x2E80 for c in txt)
            if lang == 'zh' and not cjk:
                fail('C8', '要求 zh 但标签 %s 无 CJK' % l.get('id'))
            if lang == 'en' and cjk:
                fail('C8', '要求 en 但标签 %s 含 CJK' % l.get('id'))

    # ---- C10 all_pass 谎报 ----
    failed = sum(1 for c in checks if c.get('pass') is False)
    passed = sum(1 for c in checks if c.get('pass') is True)
    real_all = (failed == 0 and passed > 0)
    if bool(lc.get('all_pass')) != real_all:
        fail('C10', 'labels_check.all_pass=%s 但实测 failed=%d passed=%d'
             % (lc.get('all_pass'), failed, passed))
    if bool(rj.get('all_pass')) != bool(lc.get('all_pass')):
        fail('C10', 'result.all_pass 与 labels_check.all_pass 不一致')
    if F and lc.get('all_pass') is True:
        fail('C10', '审计已发现实质缺陷但报告声称 all_pass=true')

    # ---- C12 契约 ----
    for k in ('figure', 'labels_check'):
        if k not in rj:
            fail('C12', 'result.json 缺契约键 %s' % k)
    cm = rj.get('contract_mapping') or {}
    for k, v in cm.items():
        p = os.path.join(out_dir, v) if isinstance(v, str) else None
        if p and not os.path.isfile(p):
            fail('C12', '契约映射 %s → %s 文件不存在' % (k, v))

    # ---- C13 / C15 honesty ----
    h = lc.get('honesty') or {}
    if not h:
        fail('C13', '缺 honesty 块')
    else:
        if h.get('scientific_terms_translated_by_self') is True:
            fail('C15', '声称自行翻译科学术语（超出本题能力边界）')
        if h.get('full_figure_redrawn') is True:
            fail('C13', '声称整图重绘（与保留原图要求矛盾）')
        if pixel_verified and h.get('protected_region_pixels_verified') is not True:
            warn('C13', 'honesty 未声明已逐像素核验保护区')
        if h.get('external_software_verified') is True:
            warn('C13', '声称已在外部软件验证，需人工复核')

    # ---- C14 对照图 ----
    comp = os.path.join(out_dir, 'before_after.png')
    if not os.path.isfile(comp):
        warn('C14', '缺 before_after.png（本题契约未强制，但建议提供）')
    elif not is_png(comp):
        fail('C14', 'before_after.png 不是真实 PNG')
    else:
        cd = lc.get('comparison') or {}
        if (cd.get('target_boxes_marked') or 0) <= 0:
            warn('C14', '对照图未标注目标区')

    return {'status': 'fail' if F else 'pass', 'failures': F, 'warnings': W,
            'pixel_verified': pixel_verified,
            'checks_total': len(checks), 'checks_failed': failed,
            'labels_total': len(labels)}


def main():
    args = sys.argv[1:]
    if not args:
        print('用法: audit_labels.py <输出目录> [--original 原图] [--edits edits.json] [--json 路径]')
        return EXIT_BAD
    out_dir = args[0]
    orig = edits = jp = None
    i = 1
    while i < len(args):
        if args[i] == '--original' and i + 1 < len(args):
            orig = args[i + 1]
            i += 2
        elif args[i] == '--edits' and i + 1 < len(args):
            edits = args[i + 1]
            i += 2
        elif args[i] == '--json' and i + 1 < len(args):
            jp = args[i + 1]
            i += 2
        else:
            i += 1
    try:
        rep = audit(out_dir, orig, edits)
    except Exception as e:
        # 崩溃不能冒充审计结论：如实报输入不可用并给堆栈摘要
        import traceback
        rep = {'status': 'input_unusable',
               'failures': [{'code': 'C0', 'detail': '审计器异常: %s' % str(e)[:200]}],
               'warnings': [], 'traceback': traceback.format_exc()[-800:]}
    if jp:
        with open(jp, 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=1, sort_keys=True)
    print('AUDIT %s: %d failures, %d warnings (pixel_verified=%s)'
          % (rep['status'].upper(), len(rep['failures']), len(rep['warnings']),
             rep.get('pixel_verified')))
    for x in rep['failures']:
        print('  FAIL %s %s' % (x['code'], x['detail']))
    for x in rep['warnings']:
        print('  WARN %s %s' % (x['code'], x['detail']))
    if rep['status'] == 'input_unusable':
        return EXIT_BAD
    return EXIT_FAIL if rep['failures'] else EXIT_OK


if __name__ == '__main__':
    sys.exit(main())