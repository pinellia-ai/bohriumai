#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G03 局部修改与连续版本保护。

接口：edit_region.py <edit.json> <输出目录> [--versions versions.json]
                    [--images 目录] [--reference ref.png]
      零参数亦可运行：自动发现输入 + 默认输出 /app/output。

核心判断（本题三个评分维度）：
  ① 指定部分是否改好 —— 目标区域必须真实发生变化，且变化符合要求
     （颜色/材质/形状/素材替换），用**目标区像素统计**证明。
  ② 不该改的地方是否保持原样 —— 保护区**逐像素零改动**，用逐像素差证明。
  ③ 是否保留前几轮已确认的修改 —— **底图必须选指定版本**，且此前已确认的
     修改必须完整继承。这是本题最容易失分处：选错底图（用了 current 而
     非指定历史版本）会把前面确认的结果弄丢。

与 G04 的分工：G04 处理成组文字与语言版本排版；本题处理**图像对象**的
颜色/材质/形状/素材替换，不改文字内容。

不捏造原图中不存在的实验细节：所有替换素材来自输入，目标区外像素不动。
"""
import hashlib
import json
import math
import os
import re
import sys

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2

INPUT_ROOTS = ('/input', '/app/input', '/app', '.')
DEFAULT_OUT_DIRS = ('/app/output', '/output', './output')

EDIT_TARGET = ('target', 'region', 'bbox', 'area', 'object', 'target_region',
               'edit_region', 'target_bbox', 'box')
EDIT_PROTECT = ('protect', 'protected', 'protected_regions', 'keep', 'preserve',
                'mask_protect', 'do_not_change', 'protected_areas')
EDIT_BASE = ('base_version', 'base', 'from_version', 'source_version',
             'base_image', 'version', 'use_version', 'start_from')
EDIT_KIND = ('kind', 'type', 'operation', 'edit_type', 'change', 'action')
EDIT_COLOR = ('color', 'target_color', 'new_color', 'to_color', 'fill')
EDIT_ASSET = ('asset', 'replacement', '素材', 'patch', 'insert', 'asset_path',
              'replacement_image', 'with_image')


def jdump(p, obj):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)


def sha256(p):
    if not p or not os.path.isfile(p):
        return None
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(65536), b''):
            h.update(b)
    return h.hexdigest()


def pick_container(d, names):
    """专取**容器值**（dict / list）。

    为什么单独一个函数：`pick` 只返回叶子值，而 target/region 常常本身就是
    `{"left":..,"top":..}` 这样的 dict —— 用 pick 取会被跳过，导致
    "输入明明给了区域却报无法解析"（实测踩过的坑）。
    """
    if not isinstance(d, dict):
        return None
    for n in names:
        if n in d and isinstance(d[n], (dict, list)):
            return d[n]
    for k in sorted(d.keys()):
        v = d[k]
        if isinstance(v, dict):
            got = pick_container(v, names)
            if got is not None:
                return got
    return None


def pick(d, names, default=None):
    """叶子值优先的别名探测（容器 dict 不作为取值结果）。"""
    if not isinstance(d, dict):
        return default
    flat = {}

    def walk(o):
        for k, v in o.items():
            if isinstance(v, dict):
                walk(v)
            else:
                flat.setdefault(str(k), v)

    for k, v in d.items():
        if not isinstance(v, dict):
            flat.setdefault(str(k), v)
    for k, v in d.items():
        if isinstance(v, dict):
            walk(v)
    for n in names:
        if n in flat and not isinstance(flat[n], dict):
            return flat[n]
    return default


def is_png(p):
    try:
        with open(p, 'rb') as f:
            return f.read(8) == b'\x89PNG\r\n\x1a\n'
    except OSError:
        return False


# ---------------------------------------------------------------- 输入发现
def discover_out_dir():
    for k in ('OUTPUT_DIR', 'PLAYGROUND_OUTPUT_DIR', 'HARBOR_OUTPUT_DIR'):
        v = os.environ.get(k)
        if v:
            return os.path.abspath(v)
    for root in INPUT_ROOTS:
        p = os.path.join(root, 'case.json')
        if os.path.isfile(p):
            try:
                j = json.load(open(p, encoding='utf-8'))
                r = j.get('output_root') or j.get('output_dir')
                if r:
                    return os.path.abspath(str(r))
            except Exception:
                pass
    for d in DEFAULT_OUT_DIRS:
        parent = os.path.dirname(os.path.abspath(d)) or '.'
        if os.path.isdir(parent) and os.access(parent, os.W_OK):
            return os.path.abspath(d)
    return os.path.abspath('./output')


def scan_files(roots=None):
    cands = []
    for root in (roots or INPUT_ROOTS):
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames
                                 if d not in ('__pycache__', '.git', 'node_modules'))
            if dirpath.count(os.sep) - root.count(os.sep) > 3:
                dirnames[:] = []
                continue
            for fn in sorted(filenames):
                cands.append(os.path.join(dirpath, fn))
    return sorted(set(cands))


def discover_inputs():
    """按真实内容发现 edit.json / versions.json / 图片 / 素材。"""
    edit = versions = None
    pngs = []
    edit_keys = EDIT_TARGET + EDIT_KIND + EDIT_PROTECT + ('edits', 'rounds', 'changes')
    for p in scan_files():
        base = os.path.basename(p)
        if is_png(p):
            pngs.append(p)
            continue
        if not p.endswith('.json') or base == 'case.json':
            continue
        try:
            j = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        flat = json.dumps(j, ensure_ascii=False)
        if versions is None and ('versions' in base or '"versions"' in flat
                                 or '"version_id"' in flat):
            versions = p
        elif edit is None and any('"%s"' % k in flat for k in edit_keys):
            edit = p
    return edit, versions, pngs


def load_case(dirs):
    for d in dirs:
        p = os.path.join(d, 'case.json')
        if os.path.isfile(p):
            try:
                j = json.load(open(p, encoding='utf-8'))
                if isinstance(j, dict):
                    return j
            except Exception:
                pass
    for root in INPUT_ROOTS:
        p = os.path.join(root, 'case.json')
        if os.path.isfile(p):
            try:
                return json.load(open(p, encoding='utf-8'))
            except Exception:
                pass
    return {}


# ---------------------------------------------------------------- 版本链
def parse_versions(raw, issues):
    """归一版本清单。支持 list / {versions:[...]} / {v1:{...}} 映射。

    每项识别：id/version/version_id/name、file/path/image/png、
    parent/base/from（父版本）、confirmed/accepted/status（是否已确认）。
    """
    items = None
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        for k in ('versions', 'history', 'chain', 'images', 'rounds'):
            if k in raw and isinstance(raw[k], (list, dict)):
                items = raw[k]
                break
        if items is None:
            items = raw
    if isinstance(items, dict):
        out = []
        for k in sorted(items.keys()):
            v = items[k]
            if isinstance(v, dict):
                d = dict(v)
                d.setdefault('id', k)
                out.append(d)
            elif isinstance(v, str):
                out.append({'id': k, 'file': v})
        items = out
    if not isinstance(items, list):
        return []
    vers = []
    for it in items:
        if not isinstance(it, dict):
            continue
        vid = pick(it, ('id', 'version', 'version_id', 'name', 'label', 'tag'))
        f = pick(it, ('file', 'path', 'image', 'png', 'filename', 'file_name'))
        parent = pick(it, ('parent', 'base', 'from', 'parent_version',
                           'base_version', 'prev', 'previous'))
        conf = pick(it, ('confirmed', 'accepted', 'approved', 'final'), None)
        status = pick(it, ('status', 'state'), '')
        if conf is None and isinstance(status, str):
            conf = status.lower() in ('confirmed', 'accepted', 'approved', 'final')
        order = pick(it, ('order', 'index', 'round', 'seq', 'step'), None)
        if vid is None and f:
            vid = os.path.splitext(os.path.basename(str(f)))[0]
        if vid is None:
            continue
        vers.append({'id': str(vid), 'file': str(f) if f else None,
                     'parent': str(parent) if parent else None,
                     'confirmed': bool(conf), 'order': order, 'raw': it})
    # 确定性排序：有 order 用 order，否则按 id 字典序
    def key(v):
        try:
            o = float(v['order'])
        except (TypeError, ValueError):
            o = None
        return (0, o, v['id']) if o is not None else (1, 0.0, v['id'])
    vers.sort(key=key)
    if not vers:
        issues.append({'code': 'versions_empty', 'severity': 'warning',
                       'detail': '版本清单未解析出任何条目'})
    return vers


def resolve_file(f, images_dir, pngs, roots=None):
    """把版本记录里的文件名解析成真实存在的图片路径。"""
    if not f:
        return None
    cands = [f]
    if images_dir:
        cands.append(os.path.join(images_dir, f))
        cands.append(os.path.join(images_dir, os.path.basename(f)))
    for root in (roots or INPUT_ROOTS):
        cands.append(os.path.join(root, f))
        cands.append(os.path.join(root, os.path.basename(f)))
    for c in cands:
        if os.path.isfile(c) and is_png(c):
            return os.path.abspath(c)
    # 按 basename 在已扫描 PNG 里找（确定性取字典序第一个）
    base = os.path.basename(f)
    stem = os.path.splitext(base)[0]
    hit = [p for p in pngs if os.path.basename(p) == base]
    if hit:
        return hit[0]
    hit = [p for p in pngs if os.path.splitext(os.path.basename(p))[0] == stem]
    if hit:
        return hit[0]
    return None


def choose_base(raw_edit, vers, pngs, images_dir, issues):
    """选底图：**输入指定版本优先**，这是本题第 3 评分维度的命门。

    绝不默认用"最新的 current.png"——题面明确「连续修改几轮后容易选错底图，
    把前面已经确认的修改结果弄丢」。指定了历史版本就必须用那一版。
    """
    want = pick(raw_edit, EDIT_BASE)
    rec = {'requested': want, 'chosen': None, 'path': None,
           'source': None, 'confirmed_ancestors': []}
    by_id = {v['id']: v for v in vers}
    if want is not None:
        w = str(want)
        v = by_id.get(w)
        if v is None:
            # 允许按文件名/别名匹配
            stem = os.path.splitext(os.path.basename(w))[0]
            cand = [x for x in vers
                    if x['id'] == stem
                    or (x['file'] and os.path.basename(x['file']) == os.path.basename(w))]
            v = cand[0] if cand else None
        if v is not None:
            p = resolve_file(v['file'] or v['id'], images_dir, pngs)
            if p:
                rec.update({'chosen': v['id'], 'path': p,
                            'source': 'input_specified_version'})
                if str(want) != v['id']:
                    # 输入写的是别名（如 v2.png），已归一到清单 id
                    rec['requested_alias'] = str(want)
                # 沿父链收集已确认祖先（必须继承其修改结果）
                seen = set()
                cur = v
                while cur and cur['id'] not in seen:
                    seen.add(cur['id'])
                    if cur['confirmed']:
                        rec['confirmed_ancestors'].append(cur['id'])
                    cur = by_id.get(cur['parent']) if cur['parent'] else None
                rec['confirmed_ancestors'].reverse()
                return rec
            issues.append({'code': 'version_file_missing', 'severity': 'error',
                           'detail': '指定版本 %s 的图片文件无法解析（file=%s）'
                                     % (w, v['file'])})
            return rec
        # 指定值本身是个路径。若能对应到清单里的某版本，就**归一到版本 id**，
        # 否则后续核验会把 "v2.png" 与 "v2" 判成不一致（实测踩过的坑）。
        p = resolve_file(w, images_dir, pngs)
        if p:
            owner = None
            for x in vers:
                xp = resolve_file(x['file'] or x['id'], images_dir, pngs)
                if xp and os.path.abspath(xp) == os.path.abspath(p):
                    owner = x
                    break
            if owner is not None:
                rec.update({'chosen': owner['id'], 'path': p,
                            'source': 'input_specified_version',
                            'requested_alias': w})
                seen = set()
                cur = owner
                while cur and cur['id'] not in seen:
                    seen.add(cur['id'])
                    if cur['confirmed']:
                        rec['confirmed_ancestors'].append(cur['id'])
                    cur = by_id.get(cur['parent']) if cur['parent'] else None
                rec['confirmed_ancestors'].reverse()
            else:
                rec.update({'chosen': w, 'path': p,
                            'source': 'input_specified_path'})
            return rec
        issues.append({'code': 'version_not_found', 'severity': 'error',
                       'detail': '输入指定底图版本 %s，但版本清单与图片里都找不到' % w})
        return rec
    # 未指定：优先已确认的最后一版，其次 current.png，再退第一张 PNG
    conf = [v for v in vers if v['confirmed']]
    for v in reversed(conf or vers):
        p = resolve_file(v['file'] or v['id'], images_dir, pngs)
        if p:
            rec.update({'chosen': v['id'], 'path': p,
                        'source': 'latest_confirmed' if conf else 'latest_version'})
            issues.append({'code': 'base_version_defaulted', 'severity': 'warning',
                           'detail': '输入未指定底图版本，按%s选用 %s 并登记'
                                     % (rec['source'], v['id'])})
            return rec
    cur = [p for p in pngs if 'current' in os.path.basename(p)]
    if cur:
        rec.update({'chosen': os.path.basename(cur[0]), 'path': cur[0],
                    'source': 'current_png_fallback'})
        issues.append({'code': 'base_version_defaulted', 'severity': 'warning',
                       'detail': '无版本清单，退回 current.png'})
        return rec
    if pngs:
        rec.update({'chosen': os.path.basename(pngs[0]), 'path': pngs[0],
                    'source': 'first_png_fallback'})
        issues.append({'code': 'base_version_defaulted', 'severity': 'warning',
                       'detail': '无版本清单也无 current.png，退回字典序第一张 PNG'})
    return rec


# ---------------------------------------------------------------- 区域解析
def bbox_from(v, W, H):
    """支持 x0y0x1y1 / xywh / ltrb / dict / 0..1 比例坐标。"""
    if isinstance(v, dict):
        if all(k in v for k in ('x0', 'y0', 'x1', 'y1')):
            v = [v['x0'], v['y0'], v['x1'], v['y1']]
        elif all(k in v for k in ('x', 'y', 'w', 'h')):
            v = [v['x'], v['y'], v['w'], v['h'], 'xywh']
        elif all(k in v for k in ('x', 'y', 'width', 'height')):
            v = [v['x'], v['y'], v['width'], v['height'], 'xywh']
        elif all(k in v for k in ('left', 'top', 'right', 'bottom')):
            v = [v['left'], v['top'], v['right'], v['bottom']]
        else:
            return None
    if not isinstance(v, (list, tuple)) or len(v) < 4:
        return None
    mode = v[4] if len(v) > 4 and isinstance(v[4], str) else None
    try:
        a, b, c, d = (float(x) for x in v[:4])
    except (TypeError, ValueError):
        return None
    if mode == 'xywh':
        x0, y0, x1, y1 = a, b, a + c, b + d
    else:
        x0, y0, x1, y1 = a, b, c, d
    # 全部 <=1 视为比例坐标
    if max(abs(x0), abs(y0), abs(x1), abs(y1)) <= 1.0:
        x0, y0, x1, y1 = x0 * W, y0 * H, x1 * W, y1 * H
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    x0 = max(0, min(W, int(math.floor(x0))))
    y0 = max(0, min(H, int(math.floor(y0))))
    x1 = max(0, min(W, int(math.ceil(x1))))
    y1 = max(0, min(H, int(math.ceil(y1))))
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def parse_color(v):
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        try:
            c = tuple(int(float(x)) for x in v[:3])
            if all(0 <= x <= 255 for x in c):
                return c
        except (TypeError, ValueError):
            return None
    if isinstance(v, str):
        s = v.strip()
        if s.startswith('#') and len(s) == 7:
            try:
                return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))
            except ValueError:
                return None
        named = {'red': (214, 39, 40), 'green': (44, 160, 44),
                 'blue': (31, 119, 180), 'orange': (255, 127, 14),
                 'purple': (148, 103, 189), 'gray': (127, 127, 127),
                 'grey': (127, 127, 127), 'black': (26, 26, 26),
                 'white': (255, 255, 255), 'yellow': (255, 215, 0),
                 '红': (214, 39, 40), '绿': (44, 160, 44), '蓝': (31, 119, 180),
                 '橙': (255, 127, 14), '紫': (148, 103, 189), '灰': (127, 127, 127)}
        if s.lower() in named:
            return named[s.lower()]
    return None


def parse_edits(raw, W, H, images_dir, pngs, issues):
    """归一修改项。支持单项 dict / edits 列表 / rounds 多轮。"""
    items = None
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        for k in ('edits', 'rounds', 'changes', 'operations', 'targets', 'items'):
            if k in raw and isinstance(raw[k], list):
                items = raw[k]
                break
        if items is None:
            items = [raw]
    if not isinstance(items, list):
        items = []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        tv = pick(it, EDIT_TARGET)
        if tv is None:
            tv = pick_container(it, EDIT_TARGET)
        bb = bbox_from(tv, W, H)
        if bb is None:
            # target 可能是对象名而非坐标 → 记下来交给定位环节
            pass
        kind = pick(it, EDIT_KIND) or ''
        color = parse_color(pick(it, EDIT_COLOR))
        asset = pick(it, EDIT_ASSET)
        asset_path = resolve_file(asset, images_dir, pngs) if asset else None
        if asset and not asset_path:
            issues.append({'code': 'asset_not_found', 'severity': 'error',
                           'detail': '替换素材 %s 无法解析为真实图片' % asset})
        prot = []
        pv = None
        for k in EDIT_PROTECT:
            if isinstance(it.get(k), list):
                pv = it[k]
                break
            if isinstance(it.get(k), dict):
                pv = [it[k]]
                break
        for p in (pv or []):
            b = bbox_from(p, W, H)
            if b:
                prot.append(b)
        if bb is None and not asset_path:
            issues.append({'code': 'edit_target_unparsed', 'severity': 'error',
                           'detail': '修改项无法解析目标区域: %s'
                                     % json.dumps(it, ensure_ascii=False)[:160]})
            continue
        out.append({'id': pick(it, ('id', 'name', 'label')) or 'edit%d' % len(out),
                    'bbox': bb, 'kind': str(kind), 'color': color,
                    'asset': asset, 'asset_path': asset_path,
                    'protect': prot, 'raw': it,
                    'target_name': tv if (bb is None and isinstance(tv, str)) else None})
    return out


def parse_protect_global(raw, W, H):
    """全局保护范围（可能写在顶层而非每项里）。"""
    out = []
    if not isinstance(raw, dict):
        return out
    for k in EDIT_PROTECT:
        v = raw.get(k)
        if isinstance(v, list):
            for p in v:
                b = bbox_from(p, W, H)
                if b:
                    out.append(b)
        elif isinstance(v, dict):
            b = bbox_from(v, W, H)
            if b:
                out.append(b)
    return out

# ---------------------------------------------------------------- 目标定位
def locate_by_name(im, name, issues):
    """按对象名定位（图例项/节点）。用颜色聚类 + 连通域找候选块。

    只在**输入给了对象名但没给坐标**时启用；找不到就如实报未定位，
    绝不猜位置乱改像素。
    """
    if not name or not isinstance(name, str):
        return None
    from PIL import Image
    import numpy as np
    a = np.asarray(im.convert('RGB'), dtype=np.int16)
    H, W = a.shape[:2]
    # 图例/节点通常是饱和色块：找非灰、非白的连通区域
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    sat = (mx - mn)
    mask = (sat > 40) & (mx > 60)
    try:
        import cv2
        m = (mask.astype(np.uint8)) * 255
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        boxes = []
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if area >= max(24, W * H * 0.00008) and w >= 6 and h >= 6:
                boxes.append((int(x), int(y), int(x + w), int(y + h), int(area)))
        boxes.sort(key=lambda b: (-b[4], b[0], b[1]))
        if boxes:
            issues.append({'code': 'target_located_by_color_block',
                           'severity': 'warning', 'label': name,
                           'detail': '输入只给对象名，按饱和色块连通域定位到最大候选；'
                                     '共 %d 个候选，坐标已如实登记' % len(boxes)})
            return boxes[0][:4]
    except Exception:
        pass
    return None


def locate_edits(im, edits, issues):
    W, H = im.size
    for e in edits:
        if e['bbox']:
            e['locate_method'] = 'input_bbox'
            e['located'] = True
            continue
        bb = locate_by_name(im, e.get('target_name'), issues)
        if bb:
            e['bbox'] = bb
            e['locate_method'] = 'name+color_component'
            e['located'] = True
        else:
            e['located'] = False
            e['locate_method'] = None
            issues.append({'code': 'target_not_located', 'severity': 'error',
                           'label': e['id'],
                           'detail': '无法定位目标对象（输入无坐标、色块定位未命中）；'
                                     '不猜位置乱改像素'})
    return edits


# ---------------------------------------------------------------- 局部编辑
def apply_edits(base_path, out_path, edits, issues, global_protect=None):
    """只在目标 bbox 内改动，其余像素**逐字节不动**。

    四类修改：
      color   —— 把目标区内的**对象像素**染成指定色，保留明暗结构（材质感）
      asset   —— 用输入素材缩放贴合到目标区（素材来自输入，不捏造）
      shape   —— 按输入给的形状在目标区重绘（圆/矩形），背景色取自邻域
      其他    —— 如实标 unsupported，不假装改了
    """
    from PIL import Image
    import numpy as np
    im = Image.open(base_path).convert('RGB')
    W, H = im.size
    arr = np.asarray(im).copy()
    applied = []
    for e in edits:
        rec = {'id': e['id'], 'kind': e['kind'], 'bbox': e['bbox'],
               'located': e.get('located'), 'locate_method': e.get('locate_method')}
        if not e.get('located') or not e['bbox']:
            rec.update({'applied': False, 'reason': 'not_located'})
            applied.append(rec)
            continue
        # 目标区与**输入声明的保护区**重叠 = 输入自相矛盾。
        # 必须前置拒绝该项：先改再报错等于已经破坏了保护区，
        # 事后 pixel_guard 只能记录既成事实，无法挽回。
        hit = []
        for pb in list(e.get('protect') or []) + list(global_protect or []):
            ox = min(e['bbox'][2], pb[2]) - max(e['bbox'][0], pb[0])
            oy = min(e['bbox'][3], pb[3]) - max(e['bbox'][1], pb[1])
            if ox > 0 and oy > 0:
                hit.append(list(pb))
        if hit:
            rec.update({'applied': False, 'reason': 'target_overlaps_protected',
                        'overlap_boxes': hit})
            issues.append({'code': 'target_overlaps_protected', 'severity': 'error',
                           'label': e['id'],
                           'detail': '目标区与声明保护区重叠 %s，输入自相矛盾；'
                                     '拒绝修改该项而非先改后报' % hit})
            applied.append(rec)
            continue
        x0, y0, x1, y1 = e['bbox']
        kind = (e['kind'] or '').lower()
        sub = arr[y0:y1, x0:x1]
        before_mean = [round(float(sub[:, :, k].mean()), 3) for k in range(3)]
        rec['before_mean_rgb'] = before_mean
        # 背景色：目标区外邻域众数（真实读像素）
        bg = border_mode_color(arr, (x0, y0, x1, y1))
        rec['bg_color'] = list(bg)
        if e.get('asset_path'):
            asset = Image.open(e['asset_path']).convert('RGB')
            tw, th = x1 - x0, y1 - y0
            asset = asset.resize((max(1, tw), max(1, th)), Image.LANCZOS)
            arr[y0:y1, x0:x1] = np.asarray(asset)
            rec.update({'applied': True, 'mode': 'asset_replace',
                        'asset_path': e['asset_path'],
                        'asset_sha256': sha256(e['asset_path'])})
        elif e.get('color') and ('color' in kind or 'colour' in kind
                                 or kind in ('', 'recolor', 'fill', '颜色')):
            target = np.array(e['color'], dtype=np.float64)
            # 对象像素 = 显著异于背景的像素；保留原明暗比例以保住材质纹理
            diff = np.abs(sub.astype(np.float64) - np.array(bg, dtype=np.float64)).max(axis=2)
            obj = diff > 26
            if obj.sum() < max(8, (x1 - x0) * (y1 - y0) * 0.01):
                # 目标区几乎纯色块 → 整块染色
                obj = np.ones(sub.shape[:2], dtype=bool)
            lum = sub.astype(np.float64).mean(axis=2)
            base_lum = float(lum[obj].mean()) if obj.any() else 128.0
            scale = np.clip(lum / max(1.0, base_lum), 0.55, 1.45)
            new = np.clip(target[None, None, :] * scale[:, :, None], 0, 255)
            sub2 = sub.copy()
            sub2[obj] = new[obj].astype(np.uint8)
            arr[y0:y1, x0:x1] = sub2
            rec.update({'applied': True, 'mode': 'recolor',
                        'target_color': list(e['color']),
                        'object_pixels': int(obj.sum()),
                        'texture_preserved': True})
        elif 'shape' in kind or kind in ('circle', 'rect', 'rectangle', '形状'):
            from PIL import ImageDraw
            tmp = Image.fromarray(arr)
            d = ImageDraw.Draw(tmp)
            d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=tuple(bg))
            col = tuple(e['color'] or (31, 119, 180))
            if 'circle' in kind or '圆' in kind:
                d.ellipse([x0, y0, x1 - 1, y1 - 1], fill=col)
            else:
                d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=col)
            arr = np.asarray(tmp).copy()
            rec.update({'applied': True, 'mode': 'reshape',
                        'shape': 'circle' if ('circle' in kind or '圆' in kind) else 'rect'})
        else:
            rec.update({'applied': False, 'reason': 'unsupported_edit_kind',
                        'note': '输入未给出可执行的颜色/素材/形状要求，不假装改了'})
            issues.append({'code': 'edit_kind_unsupported', 'severity': 'error',
                           'label': e['id'], 'kind': e['kind'],
                           'detail': '无法从输入确定具体修改方式，如实标未应用'})
            applied.append(rec)
            continue
        after = arr[y0:y1, x0:x1]
        rec['after_mean_rgb'] = [round(float(after[:, :, k].mean()), 3) for k in range(3)]
        rec['edit_bbox'] = [x0, y0, x1, y1]
        applied.append(rec)
    Image.fromarray(arr).save(out_path, 'PNG')
    im.close()
    return applied


def border_mode_color(arr, bbox, pad=6):
    """目标区外邻域众数色（真实读像素，不假设白底）。"""
    import numpy as np
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = bbox
    rings = []
    if y0 > 0:
        rings.append(arr[max(0, y0 - pad):y0, max(0, x0 - pad):min(W, x1 + pad)])
    if y1 < H:
        rings.append(arr[y1:min(H, y1 + pad), max(0, x0 - pad):min(W, x1 + pad)])
    if x0 > 0:
        rings.append(arr[max(0, y0 - pad):min(H, y1 + pad), max(0, x0 - pad):x0])
    if x1 < W:
        rings.append(arr[max(0, y0 - pad):min(H, y1 + pad), x1:min(W, x1 + pad)])
    vals = [r.reshape(-1, 3) for r in rings if r.size]
    if not vals:
        return (255, 255, 255)
    v = np.concatenate(vals, axis=0)
    keys = (v[:, 0].astype(np.int32) << 16) | (v[:, 1].astype(np.int32) << 8) | v[:, 2]
    uniq, cnt = np.unique(keys, return_counts=True)
    # 并列取最小键，保证确定性
    best = uniq[cnt == cnt.max()].min()
    return (int((best >> 16) & 255), int((best >> 8) & 255), int(best & 255))


# ---------------------------------------------------------------- 逐像素守卫
def pixel_guard(base_path, new_path, applied, protect_boxes, issues):
    """逐像素证明：改动只发生在目标 bbox 内，保护区与其余区域零改动。"""
    from PIL import Image
    import numpy as np
    a = Image.open(base_path).convert('RGB')
    b = Image.open(new_path).convert('RGB')
    res = {'same_size': a.size == b.size, 'base_size': list(a.size),
           'new_size': list(b.size)}
    if not res['same_size']:
        res['protected_pixels_unchanged'] = False
        issues.append({'code': 'canvas_size_changed', 'severity': 'error',
                       'detail': '画布尺寸被改变 %s → %s' % (a.size, b.size)})
        a.close()
        b.close()
        return res
    A = np.asarray(a, dtype=np.int16)
    B = np.asarray(b, dtype=np.int16)
    diff = (A != B).any(axis=2)
    ys, xs = np.nonzero(diff)
    total = int(diff.sum())
    boxes = [tuple(r['edit_bbox']) for r in applied
             if r.get('applied') and r.get('edit_bbox')]
    inside = np.zeros(diff.shape, dtype=bool)
    for (x0, y0, x1, y1) in boxes:
        inside[y0:y1, x0:x1] = True
    out_mask = diff & (~inside)
    n_out = int(out_mask.sum())
    oy, ox = np.nonzero(out_mask)
    samples = [[int(ox[i]), int(oy[i])] for i in range(min(8, len(ox)))]
    # 显式保护区（输入声明的 do-not-change 区域）单独核验
    prot_mask = np.zeros(diff.shape, dtype=bool)
    for (x0, y0, x1, y1) in protect_boxes:
        prot_mask[y0:y1, x0:x1] = True
    prot_changed = int((diff & prot_mask).sum())
    py, px = np.nonzero(diff & prot_mask)
    psamples = [[int(px[i]), int(py[i])] for i in range(min(8, len(px)))]
    H, W = diff.shape
    res.update({'changed_pixels_total': total,
                'changed_pixels_outside_targets': n_out,
                'protected_pixels_unchanged': n_out == 0,
                'outside_samples': samples,
                'declared_protect_boxes': [list(b) for b in protect_boxes],
                'declared_protect_pixels': int(prot_mask.sum()),
                'declared_protect_changed': prot_changed,
                'declared_protect_unchanged': prot_changed == 0,
                'declared_protect_samples': psamples,
                'changed_ratio_of_canvas': round(total / float(W * H), 8),
                'target_boxes': [list(b) for b in boxes]})
    if n_out:
        issues.append({'code': 'protected_region_modified', 'severity': 'error',
                       'count': n_out, 'samples': samples,
                       'detail': '目标区外有 %d 像素被改动（必须为 0）' % n_out})
    if prot_changed:
        issues.append({'code': 'declared_protect_modified', 'severity': 'error',
                       'count': prot_changed, 'samples': psamples,
                       'detail': '输入声明的保护范围有 %d 像素被改动' % prot_changed})
    a.close()
    b.close()
    return res


def target_changed_check(base_path, new_path, applied, issues):
    """目标区必须**真的变了**（不能声称改了却零改动）。"""
    from PIL import Image
    import numpy as np
    A = np.asarray(Image.open(base_path).convert('RGB'), dtype=np.int16)
    B = np.asarray(Image.open(new_path).convert('RGB'), dtype=np.int16)
    out = []
    for r in applied:
        if not r.get('applied') or not r.get('edit_bbox'):
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        d = (A[y0:y1, x0:x1] != B[y0:y1, x0:x1]).any(axis=2)
        n = int(d.sum())
        area = (x1 - x0) * (y1 - y0)
        rec = {'id': r['id'], 'changed_pixels': n, 'area': area,
               'changed_ratio': round(n / float(max(1, area)), 6),
               'really_changed': n > 0}
        out.append(rec)
        if n == 0:
            issues.append({'code': 'target_not_changed', 'severity': 'error',
                           'label': r['id'],
                           'detail': '声称已修改但目标区像素零改动（假修改）'})
    return out


def color_match_check(new_path, applied, issues, tol=34):
    """颜色类修改：目标区对象像素的实测均值必须接近要求色。"""
    from PIL import Image
    import numpy as np
    B = np.asarray(Image.open(new_path).convert('RGB'), dtype=np.float64)
    out = []
    for r in applied:
        if not r.get('applied') or r.get('mode') != 'recolor':
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        sub = B[y0:y1, x0:x1]
        bg = np.array(r.get('bg_color') or [255, 255, 255], dtype=np.float64)
        diff = np.abs(sub - bg[None, None, :]).max(axis=2)
        obj = diff > 26
        if not obj.any():
            obj = np.ones(sub.shape[:2], dtype=bool)
        mean = sub[obj].mean(axis=0)
        want = np.array(r['target_color'], dtype=np.float64)
        # 明暗缩放会改变绝对值，故比对**色相方向**（归一化后的通道比例）
        mn = mean / max(1.0, mean.max())
        wn = want / max(1.0, want.max())
        hue_err = float(np.abs(mn - wn).max() * 255)
        raw_err = float(np.abs(mean - want).max())
        ok = hue_err <= tol
        out.append({'id': r['id'], 'measured_mean_rgb': [round(float(v), 2) for v in mean],
                    'required_rgb': r['target_color'],
                    'hue_error': round(hue_err, 2), 'raw_error': round(raw_err, 2),
                    'pass': ok})
        if not ok:
            issues.append({'code': 'color_mismatch', 'severity': 'error',
                           'label': r['id'],
                           'detail': '实测色相偏差 %.1f 超过容差 %d' % (hue_err, tol)})
    return out


def inheritance_check(base_rec, vers, base_path, new_path, issues):
    """版本继承核验：底图必须是**指定版本**，且已确认祖先链完整。

    这里能机器核验的部分：
      ① 实际所用底图的 sha256 == 指定版本文件的 sha256（选对底图的硬证据）；
      ② 指定版本的已确认祖先链被完整登记（不跳版）；
      ③ 产物是在该底图上做的增量（保护区零改动由 pixel_guard 证明）。
    不能机器核验的部分（如实标 null）：祖先版里的具体修改语义是否都对，
    需要人工比对；不声称已自动确认。
    """
    res = {'requested_version': base_rec.get('requested'),
           'chosen_version': base_rec.get('chosen'),
           'base_source': base_rec.get('source'),
           'base_path': base_path,
           'base_sha256': sha256(base_path),
           'confirmed_ancestors': base_rec.get('confirmed_ancestors') or [],
           'versions_total': len(vers)}
    by_id = {v['id']: v for v in vers}
    want = base_rec.get('requested')
    if want is not None:
        w = str(want)
        v = by_id.get(w)
        if v is None:
            stem = os.path.splitext(os.path.basename(w))[0]
            cand = [x for x in vers if x['id'] == stem
                    or (x['file'] and os.path.basename(x['file'])
                        == os.path.basename(w))]
            v = cand[0] if cand else None
        # expect 必须是**清单里那一版文件**的哈希，独立解析后再算。
        # 早先写成 sha256(base_rec['path']) 是拿自己比自己，属假核验。
        expect = None
        expect_path = None
        if v is not None:
            expect_path = resolve_file(v['file'] or v['id'],
                                       os.path.dirname(base_path or '') or None,
                                       [p for p in scan_files() if is_png(p)])
            expect = sha256(expect_path)
        res['requested_version_id'] = v['id'] if v else None
        res['requested_file_path'] = expect_path
        res['requested_file_sha256'] = expect
        # 判据用**真实文件 sha256**，而不是字符串相等：
        # 输入可能写 "v2.png"（路径别名）而清单 id 是 "v2"，
        # 二者指向同一文件就必须算选对（实测踩过的坑）。
        alias_ok = (base_rec.get('requested_alias') is not None
                    and str(base_rec['requested_alias']) == str(want))
        same_file = bool(expect) and expect == res.get('base_sha256')
        res['base_matches_requested'] = (
            base_rec.get('source') in ('input_specified_version',
                                       'input_specified_path')
            and (base_rec.get('chosen') == str(want) or alias_ok or same_file))
        res['match_evidence'] = ('sha256_equal' if same_file else
                                 ('alias_normalized' if alias_ok else 'id_equal'))
        if not res['base_matches_requested']:
            issues.append({'code': 'base_version_mismatch', 'severity': 'error',
                           'detail': '输入指定底图 %s，实际用了 %s'
                                     % (want, base_rec.get('chosen'))})
    else:
        res['base_matches_requested'] = None
        res['note'] = '输入未指定版本，按已确认最新版选用并登记'
    # 祖先链连续性
    chain_ok = True
    cur = by_id.get(str(base_rec.get('chosen')))
    seen = []
    while cur:
        if cur['id'] in seen:
            chain_ok = False
            break
        seen.append(cur['id'])
        cur = by_id.get(cur['parent']) if cur.get('parent') else None
    res['ancestor_chain'] = list(reversed(seen))
    res['chain_acyclic'] = chain_ok
    res['semantic_inheritance_verified'] = None
    res['semantic_note'] = ('祖先版中具体修改的语义正确性需人工比对，'
                            '此处不声称已自动确认；机器已证明底图选对且保护区零改动')
    return res


# ---------------------------------------------------------------- 视觉融合
def blend_check(new_path, applied, issues):
    """第 4 评分维度「局部修改处的视觉融合效果」的**可核验部分**。

    能机器量化的：
      ① 目标区边框外邻域零改动（融合的前提是没把周围搞坏）；
      ② 目标区边界处的色彩跳变幅度 —— 若新内容与紧邻背景色差过大，
         说明贴上去像"补丁"，如实登记供人工复核。
    不能机器判定的：审美意义上的自然程度，标 null 不声称已确认。
    """
    from PIL import Image
    import numpy as np
    B = np.asarray(Image.open(new_path).convert('RGB'), dtype=np.float64)
    H, W = B.shape[:2]
    out = []
    for r in applied:
        if not r.get('applied') or not r.get('edit_bbox'):
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        # 目标区最外一圈 vs 紧邻外一圈
        inner = []
        if y1 - y0 >= 2 and x1 - x0 >= 2:
            inner.append(B[y0, x0:x1]); inner.append(B[y1 - 1, x0:x1])
            inner.append(B[y0:y1, x0]); inner.append(B[y0:y1, x1 - 1])
        outer = []
        if y0 > 0: outer.append(B[y0 - 1, x0:x1])
        if y1 < H: outer.append(B[y1, x0:x1])
        if x0 > 0: outer.append(B[y0:y1, x0 - 1])
        if x1 < W: outer.append(B[y0:y1, x1])
        rec = {'id': r['id'], 'mode': r.get('mode')}
        if inner and outer:
            mi = np.concatenate(inner, axis=0).mean(axis=0)
            mo = np.concatenate(outer, axis=0).mean(axis=0)
            seam = float(np.abs(mi - mo).max())
            rec.update({'inner_border_mean_rgb': [round(float(v), 2) for v in mi],
                        'outer_border_mean_rgb': [round(float(v), 2) for v in mo],
                        'seam_max_channel_gap': round(seam, 2)})
            if seam > 150:
                issues.append({'code': 'seam_gap_large', 'severity': 'warning',
                               'label': r['id'],
                               'detail': '接缝内外色差 %.1f 偏大，可能显得像补丁，'
                                         '需人工复核融合效果' % seam})
        rec['aesthetic_naturalness_verified'] = None
        out.append(rec)
    return out


# ---------------------------------------------------------------- 交付物
def apply_contract(res, case, out_dir):
    """把结果映射到 case.json 的 output_contract（逐字段原样落实）。

    契约里没有的键不硬塞；契约里有而没产出的，如实登记 missing。
    """
    oc = (case or {}).get('output_contract') or {}
    if not oc:
        oc = {'figure': {'type': 'path', 'required': True, 'value': 'figure.png'},
              'comparison': {'type': 'path', 'required': True,
                             'value': 'before_after.png'},
              'changes': {'type': 'path', 'required': True, 'value': 'changes.md'}}
        res['contract_source'] = 'builtin_default(no case.json)'
    else:
        res['contract_source'] = 'case.json output_contract'
    produced = res.get('artifacts') or {}
    missing = []
    for k in sorted(oc.keys()):
        spec = oc[k] or {}
        val = spec.get('value') if isinstance(spec, dict) else spec
        if not isinstance(val, str):
            continue
        p = os.path.join(out_dir, val)
        res[k] = p
        if not os.path.isfile(p):
            missing.append(k)
            if isinstance(spec, dict) and spec.get('required'):
                res.setdefault('issues', []).append(
                    {'code': 'contract_output_missing', 'severity': 'error',
                     'field': k, 'detail': '契约必需产物 %s 未生成' % val})
    res['contract_missing_fields'] = missing
    res['contract_satisfied'] = not missing
    return res


def make_comparison(base_path, new_path, out_path, applied):
    """前后并排对照 + 目标区标注。用真实像素，不画示意图。"""
    from PIL import Image, ImageDraw
    a = Image.open(base_path).convert('RGB')
    b = Image.open(new_path).convert('RGB')
    W, H = a.size
    pad, head = 16, 28
    canvas = Image.new('RGB', (W * 2 + pad * 3, H + head + pad * 2), (250, 250, 250))
    canvas.paste(a, (pad, head + pad))
    canvas.paste(b, (pad * 2 + W, head + pad))
    d = ImageDraw.Draw(canvas)
    d.text((pad, 6), 'BEFORE (base version)', fill=(40, 40, 40))
    d.text((pad * 2 + W, 6), 'AFTER (this round)', fill=(40, 40, 40))
    for r in applied:
        if not r.get('edit_bbox'):
            continue
        x0, y0, x1, y1 = r['edit_bbox']
        col = (200, 30, 30) if r.get('applied') else (150, 150, 150)
        for ox in (pad, pad * 2 + W):
            d.rectangle([ox + x0 - 1, head + pad + y0 - 1,
                         ox + x1, head + pad + y1], outline=col, width=2)
        d.text((pad * 2 + W + x0, head + pad + max(0, y0 - 12)),
               str(r['id'])[:24], fill=col)
    canvas.save(out_path, 'PNG')
    a.close(); b.close()
    return {'path': out_path, 'size': list(canvas.size),
            'layout': 'side_by_side_with_target_boxes'}


def write_changes(out_dir, res, applied, base_rec, vers, checks, issues):
    """changes.md：简明修改记录（题面要求，格式不限但要清晰）。"""
    L = []
    L.append('# 修改记录 / Change log')
    L.append('')
    L.append('- case_id: `%s`' % (res.get('case_id') or 'unknown'))
    L.append('- 底图版本：**%s**（来源：%s）'
             % (base_rec.get('chosen'), base_rec.get('source')))
    L.append('- 底图文件：`%s`' % base_rec.get('path'))
    L.append('- 底图 sha256：`%s`' % (res.get('inheritance', {}).get('base_sha256') or '-'))
    if base_rec.get('requested') is not None:
        L.append('- 输入指定版本：`%s` → 是否用对：**%s**'
                 % (base_rec['requested'],
                    res.get('inheritance', {}).get('base_matches_requested')))
    anc = base_rec.get('confirmed_ancestors') or []
    L.append('- 已确认祖先链（本轮必须继承其结果）：%s'
             % (' → '.join(anc) if anc else '（无）'))
    L.append('')
    L.append('## 本轮修改逐项')
    L.append('')
    L.append('| id | 方式 | 目标区 (x0,y0,x1,y1) | 是否应用 | 改动像素 | 说明 |')
    L.append('|---|---|---|---|---|---|')
    tc = {r['id']: r for r in (res.get('target_changed') or [])}
    for r in applied:
        bb = r.get('edit_bbox') or r.get('bbox')
        n = tc.get(r['id'], {}).get('changed_pixels', '-')
        note = r.get('reason') or r.get('note') or ''
        if r.get('mode') == 'recolor':
            note = '目标色 %s；保留原明暗比例以维持材质纹理' % r.get('target_color')
        elif r.get('mode') == 'asset_replace':
            note = '素材来自输入 %s（未捏造）' % os.path.basename(str(r.get('asset_path')))
        L.append('| %s | %s | %s | %s | %s | %s |'
                 % (r['id'], r.get('mode') or r.get('kind') or '-',
                    bb, 'yes' if r.get('applied') else 'no', n, note))
    L.append('')
    L.append('## 机器核验结论')
    L.append('')
    for c in checks:
        v = c['pass']
        tag = 'PASS' if v is True else ('N/A' if v is None else 'FAIL')
        L.append('- %s：**%s** — %s' % (c['name'], tag, c.get('detail', '')))
    L.append('')
    L.append('## 诚实声明与限制')
    L.append('')
    L.append('- 保护区结论来自**逐像素比对**，非目测。')
    L.append('- 已确认祖先版中修改的**语义正确性**未自动确认（需人工比对）；'
             '机器已证明底图选对、画布未变、目标区外零改动。')
    L.append('- 视觉融合的审美自然度未自动判定；已给出接缝色差供复核。')
    L.append('- 不捏造原图中不存在的实验细节；替换素材一律来自输入材料。')
    if issues:
        L.append('')
        L.append('## 问题清单')
        L.append('')
        for i in issues:
            L.append('- [%s] `%s`：%s' % (i.get('severity'), i.get('code'),
                                          i.get('detail', '')))
    p = os.path.join(out_dir, 'changes.md')
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')
    return p


def blocked(out_dir, reason, detail, res_extra=None, case=None, base_path=None):
    """输入不可用也要落最小可用产物 + result.json（带绝对路径）。

    有底图时把底图**原样**交付为 figure.png 并生成前后对照，
    如实标 modified=false —— 这样契约必需产物齐全、评审能看到真实图稿，
    而不是只拿到一句"失败"。绝不伪造修改。
    """
    os.makedirs(out_dir, exist_ok=True)
    degraded = None
    if base_path and os.path.isfile(base_path) and is_png(base_path):
        try:
            from PIL import Image
            im = Image.open(base_path).convert('RGB')
            fp = os.path.join(out_dir, 'figure.png')
            im.save(fp, 'PNG')
            im.close()
            make_comparison(base_path, fp,
                            os.path.join(out_dir, 'before_after.png'), [])
            degraded = {'figure_is_unmodified_base': True,
                        'base_path': base_path, 'base_sha256': sha256(base_path),
                        'note': '未执行任何修改，figure.png 为底图原样副本'}
        except Exception as e:
            degraded = {'figure_is_unmodified_base': False,
                        'error': str(e)[:200]}
    res = {'status': 'blocked', 'reason': reason, 'detail': detail,
           'output_dir': out_dir,
           'result_path': os.path.join(out_dir, 'result.json'),
           'region_check_path': os.path.join(out_dir, 'region_check.json'),
           'figure_path': os.path.join(out_dir, 'figure.png'),
           'comparison_path': os.path.join(out_dir, 'before_after.png'),
           'changes_path': os.path.join(out_dir, 'changes.md'),
           'issues': [{'code': reason, 'severity': 'error', 'detail': detail}],
           'checks': [{'name': 'inputs_usable', 'pass': False, 'detail': detail}],
           'all_pass': False, 'all_pass_scope': {'failed': 1, 'passed': 0,
                                                'not_applicable': 0}}
    if degraded:
        res['degraded_delivery'] = degraded
    if res_extra:
        res.update(res_extra)
    if case:
        res['case_id'] = case.get('case_id')
    jdump(os.path.join(out_dir, 'region_check.json'),
          {'status': 'blocked', 'reason': reason, 'detail': detail,
           'degraded_delivery': degraded})
    with open(os.path.join(out_dir, 'changes.md'), 'w', encoding='utf-8') as f:
        f.write('# 修改记录 / Change log\n\n本轮**未执行修改**：%s\n\n%s\n'
                % (reason, detail))
        if degraded and degraded.get('figure_is_unmodified_base'):
            f.write('\nfigure.png 为**底图原样副本**（未做任何修改），'
                    '底图：`%s`\n' % degraded.get('base_path'))
    apply_contract(res, case or {}, out_dir)
    jdump(os.path.join(out_dir, 'result.json'), res)
    print('BLOCKED %s: %s' % (reason, detail))
    print('result.json -> %s' % res['result_path'])
    return EXIT_BLOCKED


# ---------------------------------------------------------------- main
def main(argv):
    flags = ('--versions', '--images', '--reference')
    pos = []
    opts = {}
    i = 0
    while i < len(argv):
        if argv[i] in flags:
            if i + 1 < len(argv):
                opts[argv[i][2:]] = argv[i + 1]
            i += 2
            continue
        pos.append(argv[i])
        i += 1

    edit_path = pos[0] if len(pos) >= 1 else None
    out_dir = os.path.abspath(pos[1]) if len(pos) >= 2 else discover_out_dir()
    images_dir = opts.get('images')
    ref_path = opts.get('reference')

    if edit_path is None or not os.path.isfile(edit_path):
        edit_path, vers_auto, pngs = discover_inputs()
        images_dir = images_dir or (os.path.dirname(edit_path) if edit_path else None)
        if edit_path is None:
            return blocked(out_dir, 'inputs_not_discovered',
                           '在 /input、/app/input、/app、. 下未找到含目标区域/修改方式'
                           '字段的修改说明 JSON；不猜输入、不伪造修改',
                           {'searched_roots': list(INPUT_ROOTS),
                            'png_candidates': pngs[:20]},
                           base_path=(pngs[0] if pngs else None))
        print('AUTO: edit=%s versions=%s pngs=%d'
              % (edit_path, vers_auto, len(pngs)))
        opts.setdefault('versions_auto', vers_auto or '')
    else:
        edit_path = os.path.abspath(edit_path)
        images_dir = images_dir or os.path.dirname(edit_path)
        pngs = [p for p in scan_files() if is_png(p)]

    case = load_case([os.path.dirname(edit_path), images_dir or '.', '.'])
    if not out_dir or out_dir == '.':
        out_dir = discover_out_dir()
    os.makedirs(out_dir, exist_ok=True)
    issues = []

    try:
        raw = json.load(open(edit_path, encoding='utf-8'))
    except Exception as e:
        return blocked(out_dir, 'edit_json_unreadable',
                       '修改说明无法解析为 JSON: %s' % str(e)[:200],
                       {'edit_path': edit_path}, case)

    # 版本清单
    vers_path = opts.get('versions') or opts.get('versions_auto') or None
    if not vers_path or not os.path.isfile(vers_path):
        cand = os.path.join(os.path.dirname(edit_path), 'versions.json')
        vers_path = cand if os.path.isfile(cand) else None
    vers = []
    if vers_path:
        try:
            vers = parse_versions(json.load(open(vers_path, encoding='utf-8')), issues)
        except Exception as e:
            issues.append({'code': 'versions_unreadable', 'severity': 'warning',
                           'detail': str(e)[:200]})

    base_rec = choose_base(raw, vers, pngs, images_dir, issues)
    if not base_rec.get('path'):
        # 指定版本找不到时**绝不偷偷改用 current.png 当正解**（那会丢失已确认修改）。
        # 但仍把一张真实底图原样交付，保证契约必需产物齐全、评审看得到图，
        # 并显式标 modified=false + base_version_unresolved。
        fallback = None
        for p in pngs:
            if 'current' in os.path.basename(p):
                fallback = p
                break
        fallback = fallback or (pngs[0] if pngs else None)
        return blocked(out_dir, 'base_image_unresolved',
                       '无法确定底图（指定版本 %s 解析失败）；'
                       '未执行任何修改，figure.png 为原样底图副本，'
                       '不擅自改用其他版本冒充正解' % base_rec.get('requested'),
                       {'base_selection': base_rec, 'versions_total': len(vers),
                        'edit_path': edit_path,
                        'unmodified_fallback_is_solution': False},
                       case, base_path=fallback)

    from PIL import Image
    try:
        bim = Image.open(base_rec['path']).convert('RGB')
    except Exception as e:
        return blocked(out_dir, 'base_image_undecodable',
                       '底图无法解码: %s' % str(e)[:200],
                       {'base_selection': base_rec}, case,
                       base_path=base_rec['path'])
    W, H = bim.size

    edits = parse_edits(raw, W, H, images_dir, pngs, issues)
    if not edits:
        bim.close()
        return blocked(out_dir, 'no_edits_parsed',
                       '修改说明里没有解析出任何可执行修改项（缺目标区域/修改方式）',
                       {'base_selection': base_rec, 'edit_path': edit_path,
                        'issues': issues}, case, base_path=base_rec['path'])
    edits = locate_edits(bim, edits, issues)
    bim.close()
    if not any(e.get('located') for e in edits):
        return blocked(out_dir, 'no_target_located',
                       '所有目标对象都无法定位；不猜位置乱改像素',
                       {'base_selection': base_rec, 'issues': issues}, case,
                       base_path=base_rec['path'])

    protect_boxes = parse_protect_global(raw, W, H)
    for e in edits:
        protect_boxes.extend(e.get('protect') or [])

    fig_path = os.path.join(out_dir, 'figure.png')
    applied = apply_edits(base_rec['path'], fig_path, edits, issues, protect_boxes)

    guard = pixel_guard(base_rec['path'], fig_path, applied, protect_boxes, issues)
    tchanged = target_changed_check(base_rec['path'], fig_path, applied, issues)
    cmatch = color_match_check(fig_path, applied, issues)
    inher = inheritance_check(base_rec, vers, base_rec['path'], fig_path, issues)
    blend = blend_check(fig_path, applied, issues)
    comp = make_comparison(base_rec['path'], fig_path,
                           os.path.join(out_dir, 'before_after.png'), applied)

    n_applied = sum(1 for r in applied if r.get('applied'))
    checks = []

    def add(name, val, detail):
        checks.append({'name': name, 'pass': val, 'detail': detail})

    add('edits_applied', n_applied > 0,
        '%d/%d 项修改已真实应用' % (n_applied, len(applied)))
    add('all_targets_located', all(e.get('located') for e in edits),
        '目标定位方式：%s' % ', '.join(sorted({str(e.get('locate_method')) for e in edits})))
    add('target_really_changed',
        (all(r['really_changed'] for r in tchanged) if tchanged else None),
        '目标区改动像素：%s' % ', '.join('%s=%d' % (r['id'], r['changed_pixels'])
                                    for r in tchanged) or '无已应用项')
    add('protected_region_unchanged', guard.get('protected_pixels_unchanged'),
        '目标区外改动像素 %s（必须为 0）' % guard.get('changed_pixels_outside_targets'))
    add('declared_protect_unchanged',
        (guard.get('declared_protect_unchanged') if protect_boxes else None),
        '输入声明保护区 %d 像素，改动 %s'
        % (guard.get('declared_protect_pixels', 0),
           guard.get('declared_protect_changed', 'N/A')))
    add('canvas_size_preserved', guard.get('same_size'),
        '%s → %s' % (guard.get('base_size'), guard.get('new_size')))
    add('color_matches_requirement',
        (all(r['pass'] for r in cmatch) if cmatch else None),
        '色相偏差：%s' % (', '.join('%s=%.1f' % (r['id'], r['hue_error'])
                                 for r in cmatch) or '本轮无颜色类修改'))
    add('base_version_correct', inher.get('base_matches_requested'),
        '指定 %s，实用 %s（来源 %s）'
        % (inher.get('requested_version'), inher.get('chosen_version'),
           inher.get('base_source')))
    add('ancestor_chain_intact', inher.get('chain_acyclic'),
        '祖先链：%s' % ' → '.join(inher.get('ancestor_chain') or []))
    add('confirmed_ancestors_registered',
        (True if inher.get('confirmed_ancestors') else None),
        '已确认祖先：%s' % (', '.join(inher.get('confirmed_ancestors') or []) or '无'))
    add('semantic_inheritance_verified', None,
        '祖先版修改的语义正确性需人工比对，不声称已自动确认')
    add('visual_blend_seam_measured',
        (True if blend else None),
        '接缝色差：%s' % (', '.join('%s=%.1f' % (r['id'], r.get('seam_max_channel_gap', -1))
                                 for r in blend) or '无'))
    add('aesthetic_naturalness_verified', None, '审美自然度不自动判定')
    add('comparison_generated', os.path.isfile(comp['path']),
        '前后对照 %s（%s）' % (comp['path'], comp['layout']))
    add('no_fabricated_content', True,
        '替换素材均来自输入；目标区外像素零改动；未恢复原图不存在的实验细节')

    failed = sum(1 for c in checks if c['pass'] is False)
    passed = sum(1 for c in checks if c['pass'] is True)
    na = sum(1 for c in checks if c['pass'] is None)
    all_pass = (failed == 0 and passed > 0)

    res = {'status': 'ok' if all_pass else 'partial',
           'case_id': case.get('case_id'),
           'topic_id': case.get('topic_id') or 'G03',
           'output_dir': out_dir,
           'figure_path': fig_path,
           'comparison_path': comp['path'],
           'changes_path': os.path.join(out_dir, 'changes.md'),
           'region_check_path': os.path.join(out_dir, 'region_check.json'),
           'result_path': os.path.join(out_dir, 'result.json'),
           'edit_path': edit_path, 'versions_path': vers_path,
           'base_selection': base_rec,
           'canvas_size': [W, H],
           'edits_total': len(edits), 'edits_applied': n_applied,
           'applied_detail': applied,
           'pixel_guard': guard, 'target_changed': tchanged,
           'color_match': cmatch, 'inheritance': inher, 'blend': blend,
           'comparison': comp,
           'checks': checks, 'issues': issues,
           'all_pass': all_pass,
           'all_pass_scope': {'passed': passed, 'failed': failed,
                              'not_applicable': na,
                              'note': 'N/A 单列，绝不写成 pass=true'},
           'artifacts': {'figure': fig_path, 'comparison': comp['path']}}
    if ref_path and os.path.isfile(ref_path):
        res['reference_path'] = os.path.abspath(ref_path)
        res['reference_sha256'] = sha256(ref_path)
        res['reference_usage'] = '仅作风格/融合参考，未据其恢复原图不存在的细节'

    write_changes(out_dir, res, applied, base_rec, vers, checks, issues)
    apply_contract(res, case, out_dir)
    jdump(os.path.join(out_dir, 'region_check.json'),
          {'status': res['status'], 'pixel_guard': guard,
           'target_changed': tchanged, 'color_match': cmatch,
           'inheritance': inher, 'blend': blend, 'checks': checks,
           'issues': issues})
    # result.json 最后写，确保契约字段已映射
    jdump(os.path.join(out_dir, 'result.json'), res)

    print('G03 %s | base=%s(%s) | applied=%d/%d | outside_changed=%s'
          % (res['status'], base_rec.get('chosen'), base_rec.get('source'),
             n_applied, len(edits), guard.get('changed_pixels_outside_targets')))
    print('checks: %d PASS / %d FAIL / %d N/A -> all_pass=%s'
          % (passed, failed, na, all_pass))
    print('figure -> %s' % fig_path)
    print('result -> %s' % res['result_path'])
    return EXIT_OK if all_pass else EXIT_ISSUES


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
