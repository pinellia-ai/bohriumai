#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 独立审计器：**不采信 result.json 的自报结论**，重新读真实文件核验。

接口：audit_region.py <输出目录> [--base 底图.png] [--edit edit.json]
                     [--versions versions.json]
      零参数亦可：从输出目录/result.json 里取输入线索，再独立复核。

审计码：
  D0  输入/产物不可用（含崩栈兜底，退出码必须表达审计判定而非程序异常）
  D1  figure.png 不是真实 PNG 或无法解码
  D2  before_after.png 缺失或不是真实 PNG
  D3  changes.md 缺失或为空
  D4  result.json 缺失/不可解析
  D5  output_contract 必需字段缺失或指向不存在的文件
  D6  画布尺寸与底图不一致
  D7  目标区外有像素被改动（保护区被破坏）
  D8  输入声明保护区被改动
  D9  声称已应用但目标区零改动（假修改）
  D10 颜色类修改实测色相与要求不符
  D11 底图不是输入指定的版本（本题第 3 维度）
  D12 已确认祖先链断裂/成环
  D13 目标区与声明保护区重叠却仍被改动
  D14 素材替换区与输入素材不符（疑似捏造）
  D15 result.json 自报 all_pass=true 但独立核验存在失败项（自报不实）
  D16 对照图不是真实前后并排（尺寸/内容核验）

退出码：0 全部通过；1 存在审计失败；2 输入不可用无法审计。
"""
import json
import os
import sys
import traceback

EXIT_OK, EXIT_FAIL, EXIT_UNUSABLE = 0, 1, 2


def is_png(p):
    try:
        with open(p, 'rb') as f:
            return f.read(8) == b'\x89PNG\r\n\x1a\n'
    except OSError:
        return False


def load(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def audit(out_dir, base=None, edit_path=None, versions_path=None):
    import numpy as np
    from PIL import Image
    F, W = [], []

    def fail(code, msg):
        F.append({'code': code, 'detail': msg})

    def warn(code, msg):
        W.append({'code': code, 'detail': msg})

    res = load(os.path.join(out_dir, 'result.json'))
    if res is None:
        fail('D4', 'result.json 缺失或不可解析')
        return {'status': 'fail', 'failures': F, 'warnings': W,
                'pixel_verified': False}

    # --- 先读 case.json 拿真实契约文件名（不硬编码 figure.png）
    case = None
    for d in (os.path.dirname(edit_path or '') or '.', '.', out_dir):
        c = load(os.path.join(d, 'case.json'))
        if isinstance(c, dict):
            case = c
            break
    oc = (case or {}).get('output_contract') or {}
    if not oc:
        oc = {'figure': {'value': 'figure.png', 'required': True},
              'comparison': {'value': 'before_after.png', 'required': True},
              'changes': {'value': 'changes.md', 'required': True}}

    def cpath(k, default):
        spec = oc.get(k) or {}
        v = spec.get('value') if isinstance(spec, dict) else spec
        return os.path.join(out_dir, v if isinstance(v, str) else default)

    fig = cpath('figure', 'figure.png')
    comp = cpath('comparison', 'before_after.png')
    chg = cpath('changes', 'changes.md')

    # --- D5 契约字段独立核验（**必须在 D1 之前**：产物被改名时
    #     真正的问题是契约不合规，而不是"figure.png 不是 PNG"）
    for k in sorted(oc.keys()):
        spec = oc[k] or {}
        val = spec.get('value') if isinstance(spec, dict) else spec
        if not isinstance(val, str):
            continue
        v = res.get(k)
        if not v or not os.path.isfile(str(v)):
            fail('D5', '契约字段 %s 缺失或指向不存在的文件（%s）' % (k, val))
        elif os.path.basename(str(v)) != val:
            fail('D5', '契约字段 %s 文件名与契约不符：%s != %s'
                 % (k, os.path.basename(str(v)), val))
        elif not os.path.isfile(os.path.join(out_dir, val)):
            fail('D5', '契约要求的文件 %s 不在输出目录中（产物被改名）' % val)

    # --- 产物存在性与真实性
    if not is_png(fig):
        fail('D1', '%s 文件头不是 PNG' % os.path.basename(fig))
        # 不是真实 PNG 就无法做任何像素核验，必须在此返回。
        # 继续会让 PIL 抛异常崩栈 —— 那时退出码表达的是"程序挂了"
        # 而不是"审计判定失败"，等于没有审计结论。
        return {'status': 'fail', 'failures': F, 'warnings': W,
                'pixel_verified': False}
    if not is_png(comp):
        fail('D2', 'before_after.png 缺失或不是真实 PNG')
    if not os.path.isfile(chg) or os.path.getsize(chg) < 20:
        fail('D3', 'changes.md 缺失或内容过短')

    # --- 底图解析
    bp = base or (res.get('base_selection') or {}).get('path')
    # 底图**独立解析**：优先从 edit.json 指定的版本 + versions.json 找文件，
    # 而不是无条件采信 result.json/命令行给的路径 —— 否则底图被替换时
    # 审计器拿被篡改的同一文件当参照，等于自证（实测踩过的坑）。
    indep_base, indep_note = None, None
    raw0 = load(edit_path) if edit_path else None
    if raw0 is None and res.get('edit_path'):
        raw0 = load(res['edit_path'])
    vraw = load(versions_path) if versions_path else None
    if vraw is None and res.get('versions_path'):
        vraw = load(res['versions_path'])
    vitems = (vraw.get('versions') if isinstance(vraw, dict) else vraw) or []
    if isinstance(raw0, dict) and isinstance(vitems, list):
        wv = None
        for k in ('base_version', 'base', 'from_version', 'source_version',
                  'base_image', 'version', 'use_version', 'start_from'):
            if raw0.get(k) is not None:
                wv = str(raw0[k])
                break
        if wv is not None:
            stem = os.path.splitext(os.path.basename(wv))[0]
            hit = None
            for x in vitems:
                if not isinstance(x, dict):
                    continue
                if str(x.get('id')) in (wv, stem) or (
                        x.get('file') and os.path.basename(str(x['file']))
                        == os.path.basename(wv)):
                    hit = x
                    break
            if hit and hit.get('file'):
                dirs = [os.path.dirname(str(edit_path or '')),
                        os.path.dirname(str(bp or '')), '.']
                for dd in dirs:
                    c = os.path.join(dd, str(hit['file']))
                    if os.path.isfile(c) and is_png(c):
                        indep_base = os.path.abspath(c)
                        break
                if indep_base is None:
                    indep_note = '指定版本 %s 的文件在输入目录中找不到' % wv
    if indep_base and bp and os.path.abspath(str(bp)) != indep_base:
        # 两个来源指向不同文件 → 以独立解析的为准做像素核验，并记警
        warn('D11', '命令行/result 给的底图与版本清单解析结果不同，'
                    '改用独立解析的 %s' % indep_base)
        bp = indep_base
    elif indep_base and not bp:
        bp = indep_base
    if indep_note:
        warn('D11', indep_note)
    if not bp or not is_png(str(bp)):
        fail('D0', '底图不可用，无法做像素核验')
        return {'status': 'fail', 'failures': F, 'warnings': W,
                'pixel_verified': False}
    try:
        a = Image.open(bp).convert('RGB')
        b = Image.open(fig).convert('RGB')
    except Exception as e:
        fail('D1', '图像无法解码，无法核验像素: %s' % str(e)[:160])
        return {'status': 'fail', 'failures': F, 'warnings': W,
                'pixel_verified': False}

    if a.size != b.size:
        fail('D6', '画布尺寸 %s → %s' % (a.size, b.size))
        a.close(); b.close()
        return {'status': 'fail', 'failures': F, 'warnings': W,
                'pixel_verified': False}

    A = np.asarray(a, dtype=np.int16)
    B = np.asarray(b, dtype=np.int16)
    diff = (A != B).any(axis=2)
    detail = res.get('applied_detail') or []
    boxes = [tuple(r['edit_bbox']) for r in detail
             if r.get('applied') and r.get('edit_bbox')]
    inside = np.zeros(diff.shape, dtype=bool)
    for (x0, y0, x1, y1) in boxes:
        inside[y0:y1, x0:x1] = True
    nout = int((diff & ~inside).sum())
    if nout:
        ys, xs = np.nonzero(diff & ~inside)
        fail('D7', '目标区外 %d 像素被改动，样本 %s'
             % (nout, [[int(xs[i]), int(ys[i])] for i in range(min(5, len(xs)))]))

    # --- 输入声明保护区（从 edit.json 独立重读，不用 result 里的清单）
    raw = load(edit_path) if edit_path else None
    if raw is None:
        ep = res.get('edit_path')
        raw = load(ep) if ep else None
    Hh, Ww = diff.shape
    prot = []
    if isinstance(raw, dict):
        for k in ('protect', 'protected', 'protected_regions', 'keep',
                  'preserve', 'do_not_change', 'protected_areas'):
            v = raw.get(k)
            if isinstance(v, list):
                for it in v:
                    if isinstance(it, list) and len(it) >= 4:
                        prot.append(tuple(int(x) for x in it[:4]))
    pm = np.zeros(diff.shape, dtype=bool)
    for (x0, y0, x1, y1) in prot:
        pm[max(0, y0):min(Hh, y1), max(0, x0):min(Ww, x1)] = True
    nprot = int((diff & pm).sum())
    if nprot:
        fail('D8', '输入声明保护区 %d 像素被改动' % nprot)
    # D13 重叠仍改
    for (x0, y0, x1, y1) in boxes:
        sub = pm[y0:y1, x0:x1]
        if sub.any() and diff[y0:y1, x0:x1][sub].any():
            fail('D13', '目标区 %s 与声明保护区重叠且仍被改动' % [(x0, y0, x1, y1)])
            break

    # --- D9 假修改
    n_fake = 0
    for r in detail:
        if not r.get('applied') or not r.get('edit_bbox'):
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        if not diff[y0:y1, x0:x1].any():
            n_fake += 1
            fail('D9', '%s 声称已应用但目标区零改动' % r.get('id'))

    # --- D10 颜色核验（独立重算，不信 color_match）
    for r in detail:
        if not r.get('applied') or r.get('mode') != 'recolor':
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        sub = B[y0:y1, x0:x1].astype(np.float64)
        bg = np.array(r.get('bg_color') or [255, 255, 255], dtype=np.float64)
        obj = np.abs(sub - bg[None, None, :]).max(axis=2) > 26
        if not obj.any():
            obj = np.ones(sub.shape[:2], dtype=bool)
        mean = sub[obj].mean(axis=0)
        want = np.array(r.get('target_color') or [0, 0, 0], dtype=np.float64)
        mn = mean / max(1.0, mean.max())
        wn = want / max(1.0, want.max())
        err = float(np.abs(mn - wn).max() * 255)
        if err > 34:
            fail('D10', '%s 实测色相偏差 %.1f > 34（实测 %s 要求 %s）'
                 % (r.get('id'), err, [round(float(v), 1) for v in mean],
                    r.get('target_color')))

    # --- D14 素材真实性
    for r in detail:
        if not r.get('applied') or r.get('mode') != 'asset_replace':
            continue
        ap = r.get('asset_path')
        if not ap or not is_png(str(ap)):
            fail('D14', '%s 替换素材不可用，无法核验是否捏造' % r.get('id'))
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        want = np.asarray(Image.open(ap).convert('RGB').resize(
            (max(1, x1 - x0), max(1, y1 - y0)), Image.LANCZOS), dtype=np.int16)
        got = B[y0:y1, x0:x1]
        if want.shape == got.shape:
            e = int(np.abs(want.astype(np.int32) - got.astype(np.int32)).max())
            if e > 2:
                fail('D14', '%s 目标区与输入素材最大通道差 %d（疑似捏造）'
                     % (r.get('id'), e))

    # --- D11/D12 版本核验（独立重算哈希）
    import hashlib

    def sha(p):
        if not p or not os.path.isfile(str(p)):
            return None
        h = hashlib.sha256()
        with open(str(p), 'rb') as f:
            for blk in iter(lambda: f.read(65536), b''):
                h.update(blk)
        return h.hexdigest()

    vers = load(versions_path) if versions_path else None
    if vers is None:
        vp = res.get('versions_path')
        vers = load(vp) if vp else None
    vlist = []
    if isinstance(vers, dict):
        vlist = vers.get('versions') or []
    elif isinstance(vers, list):
        vlist = vers
    by_id = {}
    for v in vlist:
        if isinstance(v, dict) and v.get('id') is not None:
            by_id[str(v['id'])] = v
    want_ver = None
    if isinstance(raw, dict):
        for k in ('base_version', 'base', 'from_version', 'source_version',
                  'base_image', 'version', 'use_version', 'start_from'):
            if raw.get(k) is not None:
                want_ver = str(raw[k])
                break
    base_sha = sha(bp)
    # --- 输入完整性：case.json 的 input_files 带 sha256（官方格式）。
    #     这是检测"底图被替换/输入被篡改"的最硬证据：即便指定版本的文件
    #     本身被改写，哈希对账也能查出来。
    tampered_inputs = []
    for it in ((case or {}).get('input_files') or []):
        if not isinstance(it, dict) or not it.get('sha256'):
            continue
        nm = os.path.basename(str(it.get('path') or ''))
        if not nm or nm == 'case.json':
            # case.json 无法包含自身哈希（自指），跳过而非误报
            continue
        if it['sha256'] == hashlib.sha256(b'').hexdigest():
            # 空内容占位哈希，不是真实登记值
            continue
        for dd in (os.path.dirname(str(edit_path or '')),
                   os.path.dirname(str(bp or ''))):
            c = os.path.join(dd, nm)
            if os.path.isfile(c):
                got = sha(c)
                if got != it['sha256']:
                    tampered_inputs.append(nm)
                    fail('D11', '输入文件 %s 的 sha256 与 case.json 登记不符'
                                '（输入/底图被替换，版本继承无法成立）' % nm)
                break
    if want_ver is not None:
        v = by_id.get(want_ver)
        if v is None:
            stem = os.path.splitext(os.path.basename(want_ver))[0]
            v = by_id.get(stem)
        if v is None and os.path.basename(want_ver).endswith('.png'):
            cand = [x for x in by_id.values()
                    if x.get('file') and os.path.basename(x['file'])
                    == os.path.basename(want_ver)]
            v = cand[0] if cand else None
        if v is not None:
            wf = v.get('file')
            cands = [wf, os.path.join(os.path.dirname(str(bp)), str(wf)),
                     os.path.join(os.path.dirname(str(edit_path or '')), str(wf))]
            wp = next((c for c in cands if c and os.path.isfile(str(c))), None)
            ws = sha(wp)
            if ws and ws != base_sha:
                fail('D11', '底图哈希与输入指定版本 %s 不一致（选错底图，'
                            '会丢失已确认修改）' % want_ver)
            elif ws is None:
                warn('D11', '指定版本 %s 的文件无法定位，版本对账未能完成' % want_ver)
        else:
            fail('D11', '输入指定版本 %s 不在版本清单中' % want_ver)
        # 祖先链
        cur = v
        seen = []
        while cur is not None:
            cid = str(cur.get('id'))
            if cid in seen:
                fail('D12', '版本祖先链成环：%s' % seen)
                break
            seen.append(cid)
            par = cur.get('parent')
            cur = by_id.get(str(par)) if par else None
    else:
        warn('D11', '输入未指定底图版本，无法做版本对账')

    # --- D16 对照图真实性
    if is_png(comp):
        try:
            c = Image.open(comp).convert('RGB')
            cw, ch = c.size
            aw, ah = a.size
            if cw < aw * 2 or ch < ah:
                fail('D16', '对照图尺寸 %s 不足以容纳前后并排（底图 %s）'
                     % (c.size, a.size))
            else:
                CA = np.asarray(c, dtype=np.int16)
                # 对照图上会画目标标注框，所以 BEFORE 区块不可能与底图
                # **完全**逐像素相同。精确判据：差异像素必须**全部落在
                # 标注框轮廓带内**，带外一个像素都不许差。
                # 这比"允许若干比例差异"更严 —— 不是放宽而是精确化。
                band = np.zeros((ah, aw), dtype=bool)
                for (x0, y0, x1, y1) in boxes:
                    for (bx0, by0, bx1, by1) in (
                            (x0 - 4, y0 - 4, x1 + 4, y0 + 4),
                            (x0 - 4, y1 - 4, x1 + 4, y1 + 4),
                            (x0 - 4, y0 - 4, x0 + 4, y1 + 4),
                            (x1 - 4, y0 - 4, x1 + 4, y1 + 4)):
                        band[max(0, by0):min(ah, by1),
                             max(0, bx0):min(aw, bx1)] = True
                    # id 文字标在框上方
                    band[max(0, y0 - 16):min(ah, y0),
                         max(0, x0):min(aw, x0 + 160)] = True
                # 定位偏移：先用**小特征块**粗定位，再全图核一次。
                # 直接对 80x80 个偏移做全图比对实测要 53 秒，
                # 评测总预算只有 900 秒，必须避免这种烧法。
                fs = 48
                fx0, fy0 = aw // 2 - fs // 2, ah - fs - 2
                feat = A[fy0:fy0 + fs, fx0:fx0 + fs]
                cands = []
                for oy in range(0, min(96, ch - ah + 1)):
                    for ox in range(0, min(96, cw - aw + 1)):
                        if np.array_equal(
                                CA[oy + fy0:oy + fy0 + fs,
                                   ox + fx0:ox + fx0 + fs], feat):
                            cands.append((ox, oy))
                best = None
                for (ox, oy) in cands:
                    blk = CA[oy:oy + ah, ox:ox + aw]
                    n = int(((blk != A).any(axis=2) & ~band).sum())
                    if best is None or n < best[0]:
                        best = (n, ox, oy)
                    if n == 0:
                        break
                if best is None:
                    # 特征块可能被标注覆盖 → 退回少量偏移的全图扫描
                    for oy in range(0, min(48, ch - ah + 1), 2):
                        for ox in range(0, min(48, cw - aw + 1), 2):
                            blk = CA[oy:oy + ah, ox:ox + aw]
                            n = int(((blk != A).any(axis=2) & ~band).sum())
                            if best is None or n < best[0]:
                                best = (n, ox, oy)
                        if best and best[0] == 0:
                            break
                if best is None or best[0] > 0:
                    fail('D16', '对照图 BEFORE 区块在标注带外仍有 %s 像素与底图不符'
                         % (best[0] if best else 'N/A'))
                else:
                    # 再核 AFTER 区块：必须与 figure 在带外一致
                    ox, oy = best[1], best[2]
                    ok_after = False
                    for ax in range(ox + aw, cw - aw + 1):
                        blk = CA[oy:oy + ah, ax:ax + aw]
                        if int(((blk != B).any(axis=2) & ~band).sum()) == 0:
                            ok_after = True
                            break
                    if not ok_after:
                        fail('D16', '对照图 AFTER 区块与 figure.png 不符')
            c.close()
        except Exception as e:
            fail('D16', '对照图无法解码: %s' % str(e)[:120])

    # --- D15 自报不实
    if res.get('all_pass') is True and F:
        fail('D15', 'result.json 自报 all_pass=true，但独立核验有 %d 项失败' % len(F))

    a.close(); b.close()
    return {'status': 'fail' if F else 'pass', 'failures': F, 'warnings': W,
            'pixel_verified': True,
            'measured': {'changed_pixels_total': int(diff.sum()),
                         'changed_outside_targets': nout,
                         'declared_protect_changed': nprot,
                         'fake_edits': n_fake,
                         'base_sha256': base_sha,
                         'requested_version': want_ver}}


def main(argv):
    flags = ('--base', '--edit', '--versions')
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
        print('usage: audit_region.py <输出目录> [--base P] [--edit P] [--versions P]')
        return EXIT_UNUSABLE
    out_dir = os.path.abspath(pos[0])
    if not os.path.isdir(out_dir):
        print('UNUSABLE 输出目录不存在: %s' % out_dir)
        return EXIT_UNUSABLE
    try:
        rep = audit(out_dir, opts.get('base'), opts.get('edit'), opts.get('versions'))
    except Exception as e:
        rep = {'status': 'input_unusable',
               'failures': [{'code': 'D0', 'detail': '审计器异常: %s' % str(e)[:200]}],
               'warnings': [], 'pixel_verified': False,
               'traceback': traceback.format_exc()[-800:]}
    rp = os.path.join(out_dir, 'audit_report.json')
    try:
        with open(rp, 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=1, sort_keys=True)
    except OSError:
        pass
    st = rep['status']
    print('AUDIT %s | failures=%d warnings=%d pixel_verified=%s'
          % (st.upper(), len(rep['failures']), len(rep['warnings']),
             rep.get('pixel_verified')))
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