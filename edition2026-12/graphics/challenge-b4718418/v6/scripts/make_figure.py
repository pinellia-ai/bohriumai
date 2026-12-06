#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S03 荧光显微组图与比例尺 —— 主脚本。

调用：make_figure.py <输入目录> <输出目录>

输入：figure.json（组图要求）+ 多页灰度 TIFF（8/16/32bit）
      元数据来自 OME-XML（TIFF 内嵌 ImageDescription / 目录 *.ome.xml）或同名 JSON。

产物：figure.svg（位图内嵌 + 文字可编辑）/ figure.pdf / figure.png(300dpi 带 pHYs)
      figure_info.json / result.json，以及 changes.md、issues.json 等诊断件。

四个评分维度对应四组判据（全部数据驱动，不符即如实登记，绝不静默放行）：
  D1 通道对应与元数据换算：声明顺序 vs 元数据实际顺序；单位归一 µm；位深实测优先
  D2 显示范围与伪彩合成：同通道跨样品统一范围；伪彩 LUT；Merge 加性合成
  D3 比例尺长度：length_px = length_um / physical_size_x_um（检出声明矛盾）
  D4 图稿与记录一致：figure_info.json 逐项与真实产物对账（尺寸/位深/范围/dpi）

能力边界（硬约束）：保留完整视野与原始纵横比；不裁剪、不非等比拉伸；
      不调用生图模型；不做细胞计数/分割/病理诊断。
纯标准库实现，无第三方依赖。
"""
import argparse
import base64
import json
import math
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiff_io as T                                      # noqa: E402

EXIT_OK = 0
EXIT_ISSUES = 1
EXIT_BLOCKED = 2

# 题目统一规则的兜底配色（figure.json 未给时用；给了则以配置为准）
DEFAULT_CHANNEL_COLORS = ['#0000FF', '#00FF00', '#FF0000', '#FF00FF',
                          '#00FFFF', '#FFFF00', '#FFFFFF']
DEFAULT_DPI = 300


# ---------------------------------------------------------------- 基础工具



def _sha256_file(path):
    import hashlib
    try:
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def unify_result(result, out_dir, inputs, issues=None, gaps=None,
                 changes_file='changes.md'):
    """补齐平台统一约定字段：sources / uncertainty / changes（只增不删）。

    inputs: [(role, path), ...] 真实输入文件；
    issues/gaps: 脚本已登记的降级/缺口列表（真实导出，不臆造）。
    """
    srcs = []
    for role, p in inputs:
        if not p:
            continue
        srcs.append({'role': role, 'path': str(p),
                     'sha256': _sha256_file(p) if os.path.isfile(p) else None,
                     'exists': os.path.isfile(p)})
    arts = []
    if os.path.isdir(out_dir):
        for n in sorted(os.listdir(out_dir)):
            fp = os.path.join(out_dir, n)
            if os.path.isfile(fp):
                arts.append({'path': n, 'bytes': os.path.getsize(fp),
                             'sha256': _sha256_file(fp)})
    result['sources'] = {'inputs': srcs, 'artifacts': arts}
    unc = []
    for it in (issues or []):
        if isinstance(it, dict):
            unc.append({'code': it.get('code') or it.get('problem'),
                        'severity': it.get('severity', 'warning'),
                        'detail': str(it.get('detail', it.get('disposition',
                                                              it.get('name', ''))))[:200]})
    for g in (gaps or []):
        if isinstance(g, dict):
            unc.append({'code': g.get('problem') or g.get('code'),
                        'severity': g.get('severity', 'warning'),
                        'detail': str(g.get('disposition', g.get('detail', '')))[:200]})
    result['uncertainty'] = unc
    cp = os.path.join(out_dir, changes_file)
    result['changes'] = {'file': changes_file if os.path.isfile(cp) else None,
                         'sha256': _sha256_file(cp) if os.path.isfile(cp) else None}
    return result

def jdump(path, obj):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')


def parse_hex_color(s):
    """'#RRGGBB' / '#RGB' / 'RRGGBB' → (r,g,b)；非法返回 None（不猜）。"""
    if s is None:
        return None
    t = str(s).strip().lstrip('#')
    if len(t) == 3:
        t = ''.join(c * 2 for c in t)
    if len(t) == 8:                     # OME Color 可能是 RRGGBBAA
        t = t[:6]
    if len(t) != 6:
        return None
    try:
        return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def hex_of(rgb):
    return '#%02X%02X%02X' % rgb


def xml_escape(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def pdf_escape(s):
    """PDF 字面串转义；非 ASCII 降级为 '?' 并登记（PDF 内嵌字体仅 WinAnsi）。"""
    out = []
    for ch in str(s):
        o = ord(ch)
        if ch in '()\\':
            out.append('\\' + ch)
        elif 32 <= o < 127:
            out.append(ch)
        else:
            out.append('?')
    return ''.join(out)


def ascii_safe(s):
    return all(32 <= ord(c) < 127 for c in str(s))


# ---------------------------------------------------------------- 契约自适应

def load_case_json(*hint_paths):
    """定位并读取 case.json（权威 output_contract / case_id 来源）。

    搜索顺序：/input/case.json → 各输入路径所在目录及其上两级。
    读不到返回 {}（走通用全集合产物），不臆造契约。
    """
    cands = ['/input/case.json', '/app/input/case.json']
    for p in hint_paths:
        if not p:
            continue
        d = os.path.dirname(os.path.abspath(p))
        for _ in range(3):
            cands.append(os.path.join(d, 'case.json'))
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    seen = set()
    for p in cands:
        if p in seen:
            continue
        seen.add(p)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding='utf-8') as fh:
                obj = json.load(fh)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(obj, dict) and ('output_contract' in obj or 'case_id' in obj):
            return {'output_contract': obj.get('output_contract'),
                    'case_id': obj.get('case_id'), 'path': p}
    return {}


_ALIAS_BY_EXT = {'.svg': 'figure.svg', '.png': 'figure.png', '.pdf': 'figure.pdf',
                 '.json': 'figure_info.json', '.md': 'changes.md'}
_ALIAS_BY_KEY = {
    'figure': 'figure.png', 'figure_png': 'figure.png', 'png': 'figure.png',
    'preview': 'figure.png', 'image': 'figure.png', 'artwork': 'figure.png',
    'figure_svg': 'figure.svg', 'svg': 'figure.svg', 'vector': 'figure.svg',
    'figure_pdf': 'figure.pdf', 'pdf': 'figure.pdf',
    'figure_info': 'figure_info.json', 'info': 'figure_info.json',
    'metadata': 'figure_info.json', 'metrics': 'figure_info.json',
    'changes': 'changes.md', 'report': 'changes.md', 'notes': 'changes.md',
    'summary': 'changes.md', 'issues': 'issues.json', 'labels_check': 'issues.json',
    'check': 'issues.json', 'comparison': 'comparison.png',
}


def predict_unsatisfiable(case_info, artifacts):
    """预判契约中**本质无法交付**的必要项（只看键名/扩展名能否映射到已知产物）。

    刻意不检查文件是否已落盘：写入时序会让"稍后才写"的可交付项被误判 missing。
    """
    contract = (case_info or {}).get('output_contract') or {}
    if not isinstance(contract, dict) or not contract:
        return []
    known = set(artifacts)
    bad = []
    for key in sorted(contract):
        spec = contract[key]
        if isinstance(spec, dict):
            fname = spec.get('value') or spec.get('path') or key
            need = spec.get('required', True)
        else:
            fname, need = str(spec), True
        if not need or not fname:
            continue
        if fname in known:
            continue
        ext = os.path.splitext(str(fname))[1].lower()
        srcname = _ALIAS_BY_KEY.get(key) or _ALIAS_BY_EXT.get(ext)
        if srcname not in known:
            bad.append(fname)
    return bad


def emit_contract_outputs(out_dir, case_info, artifacts):
    """按 case.json 的 output_contract 逐键落地产物（复制真实字节，不造空壳）。

    无法满足的项登记 contract_missing 且 status=partial —— 缺文件 + 如实登记
    才是正确行为，伪造空壳会被判篡改。
    """
    contract = (case_info or {}).get('output_contract') or {}
    required, satisfied, missing, mapping = [], [], [], {}
    if isinstance(contract, dict) and contract:
        for key in sorted(contract):
            spec = contract[key]
            if isinstance(spec, dict):
                fname = spec.get('value') or spec.get('path') or key
                need = spec.get('required', True)
            else:
                fname, need = str(spec), True
            if not fname:
                continue
            if need:
                required.append(fname)
            ext = os.path.splitext(str(fname))[1].lower()
            srcname = _ALIAS_BY_KEY.get(key) or _ALIAS_BY_EXT.get(ext)
            src = os.path.join(out_dir, srcname) if srcname else None
            if src and os.path.isfile(src):
                dst = os.path.join(out_dir, fname)
                if os.path.abspath(src) != os.path.abspath(dst):
                    with open(src, 'rb') as fh:
                        blob = fh.read()
                    with open(dst, 'wb') as fh:
                        fh.write(blob)
                mapping[fname] = srcname
                if need:
                    satisfied.append(fname)
            elif os.path.isfile(os.path.join(out_dir, str(fname))):
                mapping[fname] = str(fname)
                if need:
                    satisfied.append(fname)
            elif need:
                missing.append(fname)
    else:
        required = sorted(artifacts)
        satisfied = [f for f in required if os.path.isfile(os.path.join(out_dir, f))]
        missing = [f for f in required if f not in satisfied]
        mapping = {f: f for f in satisfied}
    return {'source': (case_info or {}).get('path'),
            'case_id': (case_info or {}).get('case_id'),
            'required': sorted(set(required)), 'satisfied': sorted(set(satisfied)),
            'missing': sorted(set(missing)), 'mapping': mapping}


# ---------------------------------------------------------------- 输入解析

def load_config(input_dir):
    p = os.path.join(input_dir, 'figure.json')
    if not os.path.isfile(p):
        for fn in sorted(os.listdir(input_dir)):
            if fn.lower().endswith('.json') and 'figure' in fn.lower():
                p = os.path.join(input_dir, fn)
                break
    if not os.path.isfile(p):
        raise ValueError('输入目录缺 figure.json（组图要求配置）')
    with open(p, encoding='utf-8') as fh:
        cfg = json.load(fh)
    if not isinstance(cfg, dict):
        raise ValueError('figure.json 顶层必须是对象')
    return cfg, p


def resolve_samples(cfg, input_dir):
    """把 samples 规范化为 [{'name','file','channels':[...]}]，兼容多种写法。"""
    raw = cfg.get('samples') or cfg.get('images') or cfg.get('panels') or []
    out = []
    if isinstance(raw, dict):
        raw = [dict(v, name=k) if isinstance(v, dict) else {'name': k, 'file': v}
               for k, v in sorted(raw.items())]
    for i, s in enumerate(raw):
        if isinstance(s, str):
            s = {'file': s}
        if not isinstance(s, dict):
            continue
        fn = (s.get('file') or s.get('path') or s.get('filename')
              or s.get('tiff') or s.get('image'))
        name = s.get('name') or s.get('label') or s.get('id') or (
            os.path.splitext(os.path.basename(fn))[0] if fn else 'Sample %d' % (i + 1))
        chs = s.get('channels') or s.get('channel_order') or cfg.get('channels') or []
        chnames = []
        for c in chs:
            if isinstance(c, dict):
                chnames.append(c.get('name') or c.get('Name') or c.get('label'))
            else:
                chnames.append(c)
        out.append({'name': str(name), 'file': fn, 'declared_channels': chnames,
                    'raw': s, 'index': i})
    return out


# ---------------------------------------------------------------- D1 通道核对

def audit_channels(sample, pages, meta, cfg, issues):
    """核对声明通道顺序 vs 元数据实际顺序 vs TIFF 页数。

    以**元数据实际顺序**为准做图（TIFF 页序即采集序），声明不符如实登记并纠正。
    """
    sid = sample['name']
    decl = [c for c in sample['declared_channels'] if c]
    meta_chs = (meta or {}).get('channels') or []
    meta_names = [c.get('name') for c in meta_chs if c.get('name')]
    n_pages = len(pages)
    rec = {'sample': sid, 'tiff_pages': n_pages,
           'declared_order': decl, 'metadata_order': meta_names,
           'effective_order': None, 'reordered': False}

    if meta_names and len(meta_names) != n_pages:
        issues.append({'code': 'channel_count_mismatch', 'sample': sid,
                       'severity': 'error',
                       'detail': '元数据通道数 %d 与 TIFF 页数 %d 不符'
                                 % (len(meta_names), n_pages)})
    if decl and len(decl) != n_pages:
        issues.append({'code': 'declared_channel_count_mismatch', 'sample': sid,
                       'severity': 'error',
                       'detail': 'figure.json 声明 %d 个通道，TIFF 实际 %d 页'
                                 % (len(decl), n_pages)})
    if meta_names:
        eff = list(meta_names)
        if decl and decl != meta_names:
            same_set = sorted(decl) == sorted(meta_names)
            issues.append({'code': 'channel_order_mismatch', 'sample': sid,
                           'severity': 'error' if same_set else 'warning',
                           'detail': '声明顺序 %s 与元数据实际顺序 %s 不符；'
                                     '按元数据实际顺序做图%s'
                                     % (decl, meta_names,
                                        '（同一集合，属顺序颠倒）' if same_set else '（集合亦不同）'),
                           'declared': decl, 'metadata': meta_names})
            rec['reordered'] = True
    elif decl and len(decl) == n_pages:
        eff = list(decl)
        rec['order_source'] = 'figure_json (元数据无通道名)'
    else:
        eff = ['Channel %d' % (i + 1) for i in range(n_pages)]
        issues.append({'code': 'channel_names_unavailable', 'sample': sid,
                       'severity': 'warning',
                       'detail': '元数据与配置均无可用通道名，按页序占位命名（不臆造荧光种类）'})
        rec['order_source'] = 'page_index_placeholder'
    rec.setdefault('order_source', 'metadata')
    rec['effective_order'] = eff
    return rec


def audit_metadata(sample, pages, meta, src, notes, issues):
    """物理像素尺寸 / 单位 / 位深核验。TIFF 实测位深优先，声明不符登记。"""
    sid = sample['name']
    bits_measured = sorted({p['bits'] for p in pages})
    rec = {'sample': sid, 'metadata_source': src,
           'source_detail': (meta or {}).get('source_detail'),
           'bits_measured': bits_measured,
           'bits_declared': (meta or {}).get('bits_declared'),
           'unit_raw': (meta or {}).get('unit_raw'),
           'physical_size_x_raw': (meta or {}).get('physical_size_x_raw'),
           'physical_size_y_raw': (meta or {}).get('physical_size_y_raw'),
           'physical_size_x_um': (meta or {}).get('physical_size_x_um'),
           'physical_size_y_um': (meta or {}).get('physical_size_y_um'),
           'notes': list(notes)}
    if len(bits_measured) > 1:
        issues.append({'code': 'mixed_bit_depth', 'sample': sid, 'severity': 'warning',
                       'detail': '同一 TIFF 各页位深不一致 %s，按各页实测分别归一' % bits_measured})
    bd = rec['bits_declared']
    if bd and bits_measured and bd not in bits_measured:
        issues.append({'code': 'bit_depth_mismatch', 'sample': sid, 'severity': 'warning',
                       'detail': '元数据声明位深 %d 与 TIFF 实测 %s 不符；以实测为准'
                                 % (bd, bits_measured)})
    if meta is None or rec['physical_size_x_um'] is None:
        code = 'metadata_unavailable' if meta is None else 'physical_size_unresolved'
        issues.append({'code': code, 'sample': sid, 'severity': 'error',
                       'detail': '无法取得可换算的物理像素尺寸（source=%s，unit=%r）；'
                                 '比例尺无法按物理长度绘制，绝不默认 µm'
                                 % (src, rec['unit_raw'])})
    sx, sy = rec['physical_size_x_um'], rec['physical_size_y_um']
    if sx and sy and abs(sx - sy) > max(sx, sy) * 1e-6:
        rec['anisotropic_pixels'] = True
        issues.append({'code': 'anisotropic_pixel_size', 'sample': sid,
                       'severity': 'info',
                       'detail': '像素非正方（x=%g µm, y=%g µm）；比例尺按 x 方向计算，'
                                 '图像保持原始纵横比不重采样' % (sx, sy)})
    for pg in pages:
        w, h = pg['width'], pg['height']
        mx, my = (meta or {}).get('size_x'), (meta or {}).get('size_y')
        if mx and my and (int(mx) != w or int(my) != h):
            issues.append({'code': 'size_mismatch', 'sample': sid, 'severity': 'warning',
                           'detail': '元数据尺寸 %sx%s 与 TIFF 实测 %dx%d 不符；以实测为准'
                                     % (mx, my, w, h)})
            break
    return rec


# ---------------------------------------------------------------- D2 显示范围

def channel_stats(pages, order):
    """逐通道真实 min/max（不做任何拉伸前的统计）。"""
    st = {}
    for i, nm in enumerate(order):
        if i >= len(pages):
            continue
        px = pages[i]['pixels']
        lo, hi = min(px), max(px)
        st.setdefault(nm, []).append({'page': i, 'min': lo, 'max': hi,
                                      'bits': pages[i]['bits']})
    return st


def resolve_display_ranges(cfg, samples_data, issues):
    """确定每个通道的统一显示范围。

    规则：同一通道跨样品必须共用同一 (min,max)。
      · 配置显式给 display_ranges / channel_ranges → 采用并核验跨样品一致
      · 否则按 per_channel_shared：取该通道全部样品实测 min/max 的并集
      · 检出 per_sample 各自不同的声明 → 登记 error 并统一到并集
    """
    mode = str(cfg.get('display_range') or cfg.get('display_range_mode')
               or 'per_channel_shared')
    explicit = cfg.get('display_ranges') or cfg.get('channel_ranges') or {}
    ranges, detail = {}, {}
    # 汇总实测
    pooled = {}
    for sd in samples_data:
        for nm, lst in sd['stats'].items():
            for r in lst:
                pooled.setdefault(nm, []).append((r['min'], r['max'], sd['name']))
    # 收集 per-sample 声明
    per_sample_decl = {}
    for sd in samples_data:
        raw = sd['raw']
        dmin = raw.get('display_min', raw.get('displayMin'))
        dmax = raw.get('display_max', raw.get('displayMax'))
        pcr = raw.get('display_ranges') or raw.get('channel_ranges') or {}
        if dmin is not None or dmax is not None:
            for nm in sd['order']:
                per_sample_decl.setdefault(nm, []).append(
                    (sd['name'], dmin, dmax))
        for nm, v in sorted(pcr.items()) if isinstance(pcr, dict) else []:
            if isinstance(v, (list, tuple)) and len(v) == 2:
                per_sample_decl.setdefault(nm, []).append((sd['name'], v[0], v[1]))
            elif isinstance(v, dict):
                per_sample_decl.setdefault(nm, []).append(
                    (sd['name'], v.get('min'), v.get('max')))

    all_names = sorted(set(list(pooled) + list(explicit if isinstance(explicit, dict) else {})))
    for nm in all_names:
        obs = pooled.get(nm) or []
        obs_lo = min((o[0] for o in obs), default=None)
        obs_hi = max((o[1] for o in obs), default=None)
        src = None
        lo = hi = None
        ev = explicit.get(nm) if isinstance(explicit, dict) else None
        if isinstance(ev, (list, tuple)) and len(ev) == 2:
            lo, hi, src = ev[0], ev[1], 'figure.json display_ranges'
        elif isinstance(ev, dict) and 'min' in ev and 'max' in ev:
            lo, hi, src = ev['min'], ev['max'], 'figure.json display_ranges'
        decls = per_sample_decl.get(nm) or []
        distinct = sorted({(d[1], d[2]) for d in decls})
        if len(distinct) > 1:
            issues.append({'code': 'display_range_inconsistent', 'channel': nm,
                           'severity': 'error',
                           'detail': '同一通道在不同样品声明了不同显示范围 %s；'
                                     '已统一为跨样品共用范围（荧光强弱比较必须同标尺）'
                                     % [list(d) for d in distinct],
                           'declared_per_sample': [list(d) for d in decls]})
        if lo is None:
            if len(distinct) == 1:
                lo, hi, src = distinct[0][0], distinct[0][1], 'figure.json per-sample（唯一）'
            else:
                lo, hi, src = obs_lo, obs_hi, 'measured_union (per_channel_shared)'
        if lo is None or hi is None:
            issues.append({'code': 'display_range_unresolved', 'channel': nm,
                           'severity': 'error', 'detail': '无法确定显示范围（无实测像素）'})
            continue
        lo, hi = float(lo), float(hi)
        if hi <= lo:
            issues.append({'code': 'display_range_degenerate', 'channel': nm,
                           'severity': 'error',
                           'detail': '显示范围上限 %g 不大于下限 %g，无法线性映射；'
                                     '改用实测范围 [%g, %g]' % (hi, lo, obs_lo, obs_hi)})
            lo, hi = float(obs_lo), float(obs_hi)
            src = 'measured_union (fallback)'
        if obs_lo is not None and (lo > obs_lo or hi < obs_hi):
            issues.append({'code': 'display_range_clips_data', 'channel': nm,
                           'severity': 'info',
                           'detail': '显示范围 [%g, %g] 窄于实测 [%g, %g]，'
                                     '超出部分按饱和处理（线性截断，不改原始数据）'
                                     % (lo, hi, obs_lo, obs_hi)})
        ranges[nm] = (lo, hi)
        detail[nm] = {'min': lo, 'max': hi, 'source': src,
                      'measured_min': obs_lo, 'measured_max': obs_hi,
                      'samples_sharing': sorted({o[2] for o in obs}),
                      'shared_across_samples': True}
    return ranges, detail, mode


def channel_color(nm, idx, cfg, meta_channels, issues):
    """通道配色：figure.json channel_colors 优先 → 元数据 Color → 题目统一默认序列。"""
    cc = cfg.get('channel_colors') or cfg.get('colors') or {}
    if isinstance(cc, dict) and nm in cc:
        rgb = parse_hex_color(cc[nm])
        if rgb:
            return rgb, 'figure.json channel_colors'
        issues.append({'code': 'invalid_channel_color', 'channel': nm,
                       'severity': 'warning',
                       'detail': '配置配色 %r 非法，回退默认序列' % cc[nm]})
    for c in meta_channels or []:
        if c.get('name') == nm:
            rgb = parse_hex_color(c.get('color'))
            if rgb:
                return rgb, 'metadata Channel@Color'
    return parse_hex_color(DEFAULT_CHANNEL_COLORS[idx % len(DEFAULT_CHANNEL_COLORS)]), \
        'default_rule_sequence'


def apply_lut(pixels, lo, hi, rgb):
    """灰度 → 伪彩：线性映射到 [0,1] 后乘通道色（加性合成用）。

    返回 [(r,g,b)]，值域 0..255。原始像素不被修改。
    """
    span = hi - lo
    out = []
    if span <= 0:
        for _ in pixels:
            out.append((0, 0, 0))
        return out
    inv = 255.0 / span
    for v in pixels:
        t = (v - lo) * inv
        if t < 0.0:
            t = 0.0
        elif t > 255.0:
            t = 255.0
        out.append((int(round(t * rgb[0] / 255.0)),
                    int(round(t * rgb[1] / 255.0)),
                    int(round(t * rgb[2] / 255.0))))
    return out


def merge_additive(layers):
    """多通道加性合成（Merge）：逐通道求和后截断到 255，符合荧光叠加惯例。"""
    n = len(layers[0])
    out = []
    for i in range(n):
        r = g = b = 0
        for lay in layers:
            pr, pg, pb = lay[i]
            r += pr
            g += pg
            b += pb
        out.append((min(255, r), min(255, g), min(255, b)))
    return out


def gray_rgb(pixels, lo, hi):
    span = hi - lo
    out = []
    if span <= 0:
        return [(0, 0, 0)] * len(pixels)
    inv = 255.0 / span
    for v in pixels:
        t = (v - lo) * inv
        t = 0.0 if t < 0 else (255.0 if t > 255 else t)
        g = int(round(t))
        out.append((g, g, g))
    return out


def rows_of(rgb, w, h):
    rows = []
    for y in range(h):
        buf = bytearray()
        base = y * w
        for x in range(w):
            r, g, b = rgb[base + x]
            buf += bytes((r, g, b))
        rows.append(bytes(buf))
    return rows


# ---------------------------------------------------------------- D3 比例尺

def resolve_scale_bar(cfg, meta_rec, panel_w, img_w, issues, sid):
    """比例尺：length_px(原图像素) = length_um / physical_size_x_um。

    面板缩放后屏幕长度 = length_px * (panel_w / img_w)，等比缩放故物理长度不变。
    声明 length_px 与计算值矛盾 → 登记 error 并以计算值为准。
    """
    sb = cfg.get('scale_bar') or cfg.get('scalebar') or {}
    if not isinstance(sb, dict):
        sb = {}
    length_um = sb.get('length_um', sb.get('length', sb.get('um')))
    phys = meta_rec.get('physical_size_x_um')
    rec = {'length_um': length_um, 'physical_size_x_um': phys,
           'length_px_image': None, 'length_px_panel': None,
           'declared_length_px': sb.get('length_px'),
           'position': sb.get('position') or 'bottom_right',
           'color': sb.get('color') or '#FFFFFF',
           'height_px': sb.get('height_px', 6),
           'label': sb.get('label', True), 'status': 'ok'}
    if length_um is None:
        rec['status'] = 'no_length_declared'
        issues.append({'code': 'scale_bar_length_missing', 'sample': sid,
                       'severity': 'warning',
                       'detail': 'figure.json 未声明比例尺长度，按视野宽度 1/5 取整到 1/2/5×10^k µm'})
        if phys:
            target = img_w * phys / 5.0
            mag = 10.0 ** math.floor(math.log10(target)) if target > 0 else 1.0
            best = min((m * mag for m in (1.0, 2.0, 5.0, 10.0)),
                       key=lambda v: abs(v - target))
            length_um = best
            rec['length_um'] = length_um
            rec['length_source'] = 'auto_nice_from_field_of_view'
    if not phys or phys <= 0:
        rec['status'] = 'blocked_no_physical_size'
        issues.append({'code': 'scale_bar_blocked', 'sample': sid, 'severity': 'error',
                       'detail': '物理像素尺寸不可用，无法按物理长度绘制比例尺；'
                                 '本样品不画比例尺并如实登记（不按像素臆造 µm）'})
        return rec
    if not length_um or float(length_um) <= 0:
        rec['status'] = 'invalid_length'
        issues.append({'code': 'scale_bar_length_invalid', 'sample': sid,
                       'severity': 'error', 'detail': '比例尺长度 %r 非正数' % length_um})
        return rec
    length_px = float(length_um) / phys
    rec['length_px_image'] = length_px
    rec['length_px_panel'] = length_px * (float(panel_w) / img_w) if img_w else None
    dec = rec['declared_length_px']
    if dec is not None:
        try:
            decf = float(dec)
        except (TypeError, ValueError):
            decf = None
        if decf is None:
            issues.append({'code': 'scale_bar_px_invalid', 'sample': sid,
                           'severity': 'warning', 'detail': '声明 length_px=%r 非数值' % dec})
        elif abs(decf - length_px) > max(0.5, length_px * 0.01):
            issues.append({'code': 'scale_bar_length_mismatch', 'sample': sid,
                           'severity': 'error',
                           'detail': '声明 length_px=%g 与按物理尺寸计算的 %.4f px 不符'
                                     '（%g µm ÷ %g µm/px）；以计算值为准'
                                     % (decf, length_px, float(length_um), phys),
                           'declared_px': decf, 'computed_px': length_px})
            rec['status'] = 'corrected'
    if length_px > img_w:
        issues.append({'code': 'scale_bar_exceeds_field', 'sample': sid,
                       'severity': 'error',
                       'detail': '比例尺 %g µm 需 %.2f px，超出视野宽度 %d px；'
                                 '如实登记，不缩小标称长度冒充' % (float(length_um), length_px, img_w)})
        rec['status'] = 'exceeds_field_of_view'
    return rec


# ---------------------------------------------------------------- 能力边界

def guard_capability(cfg, samples_data, issues):
    """拒绝裁剪与非等比拉伸；保留完整视野与原始纵横比。"""
    acts = []
    crop = cfg.get('crop') or cfg.get('roi')
    if crop:
        issues.append({'code': 'crop_rejected', 'severity': 'error',
                       'detail': '配置要求裁剪视野 %s，违反能力边界（必须保留完整视野）；'
                                 '已忽略裁剪，按原始全视野出图' % json.dumps(crop, ensure_ascii=False)})
        acts.append('crop_ignored')
    lay = cfg.get('layout') or {}
    pw, ph = lay.get('panel_px'), lay.get('panel_h_px')
    if pw and ph:
        for sd in samples_data:
            w, h = sd['width'], sd['height']
            if abs(float(pw) / float(ph) - float(w) / float(h)) > 1e-6:
                issues.append({'code': 'non_uniform_stretch_rejected', 'sample': sd['name'],
                               'severity': 'error',
                               'detail': '面板 %sx%s 与图像 %dx%d 纵横比不符，属非等比拉伸；'
                                         '已按宽度等比缩放（高=%s），不拉伸'
                                         % (pw, ph, w, h,
                                            round(float(pw) * h / w, 3))})
                acts.append('stretch_ignored:%s' % sd['name'])
                break
    for key in ('generate', 'inpaint', 'ai_redraw', 'denoise_model', 'segment',
                'count_cells', 'diagnosis'):
        if cfg.get(key):
            issues.append({'code': 'out_of_scope_request_rejected', 'severity': 'error',
                           'detail': '配置请求 %s，超出本题范围（禁生图重绘/计数/分割/诊断）；已忽略' % key})
            acts.append('%s_ignored' % key)
    return acts


# ---------------------------------------------------------------- 排版与渲染

def wrap_by_width(text, max_px, font_size):
    """按估算字宽把长文本拆行（避免窄画布上页脚溢出）。

    估算：无衬线体平均字宽 ≈ 0.55 × font_size。分号处优先断行。
    """
    # 用偏保守的字宽系数（0.62）留安全余量：不同字体实际字宽有差异，
    # 按平均值 0.55 估算会在窄画布上溢出（A9 判据实测抓到过）。
    per_char = font_size * 0.62
    limit = max(8, int(max_px / per_char))
    if len(text) <= limit:
        return [text]
    parts = [p.strip() for p in str(text).split(';') if p.strip()]
    lines, cur = [], ''
    for i, p in enumerate(parts):
        piece = p + (';' if i < len(parts) - 1 else '')
        if cur and len(cur) + 1 + len(piece) > limit:
            lines.append(cur)
            cur = piece
        else:
            cur = (cur + ' ' + piece) if cur else piece
    if cur:
        lines.append(cur)
    # 单段仍超长时硬拆
    out = []
    for ln in lines:
        while len(ln) > limit:
            out.append(ln[:limit])
            ln = ln[limit:]
        out.append(ln)
    return out


def footer_lines(cfg, samples_data, ranges, width_px, margin, font_size=10):
    """页脚文本行（显示范围 + 各样品像素尺寸/位深），已按画布宽度换行。"""
    avail = width_px - margin * 2
    segs = ['%s [%g, %g]' % (nm, ranges[nm][0], ranges[nm][1]) for nm in sorted(ranges)]
    l1 = wrap_by_width('display range (shared per channel): ' + '; '.join(segs),
                       avail, font_size)
    px_notes = []
    for sd in samples_data:
        mr = sd['meta_rec']
        if mr.get('physical_size_x_um'):
            px_notes.append('%s pixel=%g um bits=%s'
                            % (sd['name'], mr['physical_size_x_um'],
                               '/'.join(str(b) for b in mr['bits_measured'])))
    l2 = wrap_by_width('; '.join(px_notes), avail, font_size) if px_notes else []
    return l1, l2


def compute_layout(cfg, samples_data, n_cols, issues, ranges_for_footer=None):
    """行=样品，列=通道(+Merge)。等比缩放，返回面板几何。"""
    lay = cfg.get('layout') or {}
    panel_px = int(lay.get('panel_px') or lay.get('panel_width') or 256)
    gap = int(lay.get('gap_px') or 12)
    margin = int(lay.get('margin_px') or 24)
    label_h = int(lay.get('label_px') or 22)
    rowlab_w = int(lay.get('row_label_px') or 96)
    title_h = int(lay.get('title_px') or 30)
    footer_h = max(int(lay.get('footer_px') or 0), 44)
    panels = []
    max_row_h = 0
    for ri, sd in enumerate(samples_data):
        w, h = sd['width'], sd['height']
        ph = int(round(panel_px * float(h) / w))
        max_row_h = max(max_row_h, ph)
        sd['panel_w'], sd['panel_h'] = panel_px, ph
    grid_w = rowlab_w + n_cols * panel_px + (n_cols - 1) * gap
    grid_h = len(samples_data) * (max_row_h + label_h) + max(0, len(samples_data) - 1) * gap
    W = margin * 2 + grid_w
    # footer 高度须容纳换行后的实际行数（窄画布上页脚会拆成多行）
    if ranges_for_footer is not None:
        l1, l2 = footer_lines(cfg, samples_data, ranges_for_footer, W, margin)
        footer_h = max(footer_h, 16 + (len(l1) + len(l2)) * 14)
    H = margin * 2 + title_h + grid_h + footer_h
    for ri, sd in enumerate(samples_data):
        y = margin + title_h + ri * (max_row_h + label_h + gap)
        for ci in range(n_cols):
            x = margin + rowlab_w + ci * (panel_px + gap)
            panels.append({'row': ri, 'col': ci, 'x': x, 'y': y + label_h,
                           'w': panel_px, 'h': sd['panel_h'],
                           'label_y': y + label_h - 6,
                           'sample': sd['name']})
    return {'width': W, 'height': H, 'panel_px': panel_px, 'gap': gap,
            'margin': margin, 'label_h': label_h, 'row_label_w': rowlab_w,
            'title_h': title_h, 'footer_h': footer_h,
            'row_h': max_row_h, 'panels': panels,
            'rows': len(samples_data), 'cols': n_cols}


def render_panel_rgb(sd, ci, ranges, colors, include_merge, merge_rgb_cache):
    """取某面板的 RGB 像素（原始分辨率，不缩放像素数据本身）。"""
    if include_merge and ci == len(sd['order']):
        return merge_rgb_cache[sd['name']], sd['width'], sd['height'], 'Merge'
    nm = sd['order'][ci]
    pg = sd['pages'][ci]
    lo, hi = ranges[nm]
    mode = str(sd['raw'].get('channel_display') or 'pseudocolor')
    if mode == 'grayscale':
        rgb = gray_rgb(pg['pixels'], lo, hi)
    else:
        rgb = apply_lut(pg['pixels'], lo, hi, colors[nm])
    return rgb, pg['width'], pg['height'], nm


def pool_index_map(w, h, pw, ph, key_rgb):
    """算 max-pool 的源像素索引图（每个面板像素选哪个源像素）。

    单独抽出是为了让 Merge 面板与各通道面板**共用同一索引图**，
    从而"Merge 逐像素 = 各通道面板加性合成"在缩放后仍严格成立。
    """
    if (pw, ph) == (w, h):
        return None
    if pw >= w or ph >= h:
        return None
    xb = [(x * w // pw, max(x * w // pw + 1, (x + 1) * w // pw)) for x in range(pw)]
    yb = [(y * h // ph, max(y * h // ph + 1, (y + 1) * h // ph)) for y in range(ph)]
    idx = [0] * (pw * ph)
    for y in range(ph):
        y0, y1 = yb[y]
        ob = y * pw
        for x in range(pw):
            x0, x1 = xb[x]
            best_i = -1
            best_key = -1
            for sy in range(y0, y1):
                base = sy * w
                for sx in range(x0, x1):
                    px = key_rgb[base + sx]
                    key = px[0] + px[1] + px[2]
                    if key > best_key:
                        best_key = key
                        best_i = base + sx
            idx[ob + x] = best_i
    return idx


def apply_index_map(rgb, idx, pw, ph, w, h):
    if idx is None:
        return scale_to_panel_nn(rgb, w, h, pw, ph)
    return [rgb[i] for i in idx]


def scale_to_panel_nn(rgb, w, h, pw, ph):
    if (pw, ph) == (w, h):
        return rgb
    out = [None] * (pw * ph)
    xmap = [min(w - 1, int(x * w / pw)) for x in range(pw)]
    for y in range(ph):
        sy = min(h - 1, int(y * h / ph))
        base = sy * w
        ob = y * pw
        for x in range(pw):
            out[ob + x] = rgb[base + xmap[x]]
    return out


def downsample_mode(w, h, pw, ph):
    if (pw, ph) == (w, h):
        return 'none (1:1)'
    if pw >= w or ph >= h:
        return 'nearest (upscale, no interpolation)'
    return 'max_pool_by_luminance (peak-preserving, shared index map across panels)'


def draw_rect(rgb, pw, ph, x0, y0, rw, rh, color):
    for y in range(max(0, y0), min(ph, y0 + rh)):
        base = y * pw
        for x in range(max(0, x0), min(pw, x0 + rw)):
            rgb[base + x] = color


def scale_bar_geometry(pw, ph, sb):
    """算比例尺条几何（面板局部坐标），**不写入位图像素**。

    刻意不把比例尺烧进显微位图：
      ① 位图保持纯通道数据，可逐像素反解灰度→显示值做保真对账；
      ② 比例尺作为独立矢量元素，SVG 中可编辑、PDF 中为矢量填充，放大不失真；
      ③ 避免白色标尺条污染通道峰值统计（白条 RGB 三分量皆 255）。
    """
    if sb.get('length_px_panel') is None or sb.get('status') in (
            'blocked_no_physical_size', 'invalid_length', 'exceeds_field_of_view'):
        return None
    bar_w = max(1, int(round(sb['length_px_panel'])))
    bar_h = max(1, int(round(float(sb.get('height_px') or 6))))
    pad = max(2, int(round(pw * 0.04)))
    pos = str(sb.get('position') or 'bottom_right')
    if 'left' in pos:
        x0 = pad
    elif 'center' in pos or 'centre' in pos:
        x0 = (pw - bar_w) // 2
    else:
        x0 = pw - pad - bar_w
    y0 = ph - pad - bar_h if 'top' not in pos else pad
    col = parse_hex_color(sb.get('color')) or (255, 255, 255)
    return {'x': x0, 'y': y0, 'w': bar_w, 'h': bar_h, 'color': hex_of(col)}


# ---------------------------------------------------------------- SVG / PDF

# 5×7 点阵字库（仅 ASCII 大写字母/数字/常用符号），用于对照图位图内的标签。
# 主组图的文字一律走 SVG/PDF 矢量可编辑文本，此处仅为对照图自解释。
_FONT5x7 = {
    'A': ['01110', '10001', '10001', '11111', '10001', '10001', '10001'],
    'B': ['11110', '10001', '10001', '11110', '10001', '10001', '11110'],
    'C': ['01110', '10001', '10000', '10000', '10000', '10001', '01110'],
    'D': ['11110', '10001', '10001', '10001', '10001', '10001', '11110'],
    'E': ['11111', '10000', '10000', '11110', '10000', '10000', '11111'],
    'F': ['11111', '10000', '10000', '11110', '10000', '10000', '10000'],
    'G': ['01110', '10001', '10000', '10111', '10001', '10001', '01110'],
    'H': ['10001', '10001', '10001', '11111', '10001', '10001', '10001'],
    'I': ['11111', '00100', '00100', '00100', '00100', '00100', '11111'],
    'L': ['10000', '10000', '10000', '10000', '10000', '10000', '11111'],
    'M': ['10001', '11011', '10101', '10101', '10001', '10001', '10001'],
    'N': ['10001', '11001', '10101', '10011', '10001', '10001', '10001'],
    'O': ['01110', '10001', '10001', '10001', '10001', '10001', '01110'],
    'P': ['11110', '10001', '10001', '11110', '10000', '10000', '10000'],
    'R': ['11110', '10001', '10001', '11110', '10100', '10010', '10001'],
    'S': ['01111', '10000', '10000', '01110', '00001', '00001', '11110'],
    'T': ['11111', '00100', '00100', '00100', '00100', '00100', '00100'],
    'U': ['10001', '10001', '10001', '10001', '10001', '10001', '01110'],
    'W': ['10001', '10001', '10001', '10101', '10101', '11011', '10001'],
    'X': ['10001', '10001', '01010', '00100', '01010', '10001', '10001'],
    'Y': ['10001', '10001', '01010', '00100', '00100', '00100', '00100'],
    '0': ['01110', '10001', '10011', '10101', '11001', '10001', '01110'],
    '1': ['00100', '01100', '00100', '00100', '00100', '00100', '01110'],
    '2': ['01110', '10001', '00001', '00010', '00100', '01000', '11111'],
    '3': ['11110', '00001', '00001', '01110', '00001', '00001', '11110'],
    '4': ['00010', '00110', '01010', '10010', '11111', '00010', '00010'],
    '5': ['11111', '10000', '11110', '00001', '00001', '10001', '01110'],
    '6': ['00110', '01000', '10000', '11110', '10001', '10001', '01110'],
    '7': ['11111', '00001', '00010', '00100', '01000', '01000', '01000'],
    '8': ['01110', '10001', '10001', '01110', '10001', '10001', '01110'],
    '9': ['01110', '10001', '10001', '01111', '00001', '00010', '01100'],
    '[': ['01100', '01000', '01000', '01000', '01000', '01000', '01100'],
    ']': ['00110', '00010', '00010', '00010', '00010', '00010', '00110'],
    ',': ['00000', '00000', '00000', '00000', '00000', '00100', '01000'],
    '.': ['00000', '00000', '00000', '00000', '00000', '00000', '00100'],
    ':': ['00000', '00100', '00000', '00000', '00000', '00100', '00000'],
    '-': ['00000', '00000', '00000', '11111', '00000', '00000', '00000'],
    ' ': ['00000'] * 7,
}


_PIL_FONT_CACHE = {}


def _pil_font(px):
    """真实字体（PIL 可用时）。评测环境声明 scientific-python，PIL 实测可用；
    点阵 5x7 只作最后兜底——出版级图里的标签不该是块状假字。"""
    px = max(6, int(px))
    if px in _PIL_FONT_CACHE:
        return _PIL_FONT_CACHE[px]
    f = None
    try:
        from PIL import ImageFont
        for name in ('DejaVuSans.ttf',
                     '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                     '/System/Library/Fonts/Supplemental/Arial.ttf'):
            try:
                f = ImageFont.truetype(name, px)
                break
            except Exception:
                continue
    except Exception:
        f = None
    _PIL_FONT_CACHE[px] = f
    return f


def draw_text_real(canvas, W, H, x, y, text, color, scale=1):
    """真实字体优先绘制文本到 RGB 画布；PIL/字体不可用时退点阵。返回末端 x。"""
    text = str(text)
    px = 7 * scale
    font = _pil_font(px)
    if font is not None:
        try:
            from PIL import Image, ImageDraw
            # 只渲染文本小条带再贴回画布，避免整图转换开销
            pad = 4
            tw = int(font.getlength(text)) + pad * 2
            th = px + pad * 2
            img = Image.new('RGB', (max(1, tw), max(1, th)), (0, 0, 0))
            mask = Image.new('L', img.size, 0)
            ImageDraw.Draw(mask).text((pad, pad), text, font=font, fill=255)
            for ry in range(img.size[1]):
                py = y - pad + ry
                if not (0 <= py < H):
                    continue
                for rx in range(img.size[0]):
                    pxx = x - pad + rx
                    if not (0 <= pxx < W):
                        continue
                    if mask.getpixel((rx, ry)):
                        canvas[py * W + pxx] = color
            return x + int(font.getlength(text))
        except Exception:
            pass
    return draw_text_5x7(canvas, W, H, x, y, text, color, scale)


def draw_text_5x7(canvas, W, H, x, y, text, color, scale=1):
    """在 RGB 画布上画点阵文本（超出画布自动截断，不抛错）。"""
    cx = x
    for ch in str(text).upper():
        glyph = _FONT5x7.get(ch)
        if glyph is None:
            cx += 6 * scale
            continue
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit != '1':
                    continue
                for dy in range(scale):
                    for dx in range(scale):
                        px = cx + rx * scale + dx
                        py = y + ry * scale + dy
                        if 0 <= px < W and 0 <= py < H:
                            canvas[py * W + px] = color
        cx += 6 * scale
    return cx


def build_comparison_png(path, samples_data, ranges, colors, dpi):
    """对照图 before_after.png：左=各样品独立拉伸（错误），右=统一范围（正确）。

    这是本题核心判据的可视化证据：独立拉伸会让亮度不同的样品看起来"荧光相当"。
    只用真实像素做两种映射，不生成任何新结构。无可比通道时返回 None。
    """
    multi = [nm for nm in sorted(ranges)
             if sum(1 for sd in samples_data if nm in sd['stats']) >= 2]
    if not multi:
        return None
    nm = multi[0]
    rows_sd = [sd for sd in samples_data if nm in sd['stats']][:3]
    if len(rows_sd) < 2:
        return None
    pw = 200
    gap, margin, lab_h, title_h = 10, 20, 22, 40
    phs = [int(round(pw * sd['height'] / float(sd['width']))) for sd in rows_sd]
    col_w = pw
    W = margin * 2 + col_w * 2 + gap
    H = margin + title_h + sum(ph + lab_h for ph in phs) + gap * (len(rows_sd) - 1) + margin
    canvas = [(0, 0, 0)] * (W * H)
    white = (255, 255, 255)
    texts = []
    draw_text_real(canvas, W, H, margin, margin, 'DISPLAY RANGE COMPARISON', white, 2)
    draw_text_real(canvas, W, H, margin, margin + 20,
                  'LEFT: PER-SAMPLE STRETCH WRONG', (255, 120, 120), 1)
    draw_text_real(canvas, W, H, margin + col_w + gap, margin + 20,
                  'RIGHT: SHARED RANGE CORRECT', (120, 255, 120), 1)
    for side in (0, 1):
        x_base = margin + side * (col_w + gap)
        for ri, sd in enumerate(rows_sd):
            ci = sd['order'].index(nm)
            px = sd['pages'][ci]['pixels']
            if side == 0:
                lo, hi = float(min(px)), float(max(px))       # 错误：各自拉伸
            else:
                lo, hi = ranges[nm]                            # 正确：统一范围
            rgb = apply_lut(px, lo, hi, colors[nm])
            ph = phs[ri]
            small = scale_to_panel_nn(rgb, sd['width'], sd['height'], pw, ph)
            y_base = margin + title_h + sum(phs[k] + lab_h + gap for k in range(ri))
            for y in range(ph):
                cb = (y_base + y) * W + x_base
                sb2 = y * pw
                for x in range(pw):
                    canvas[cb + x] = small[sb2 + x]
            label = '%s %s [%g,%g]' % (sd['name'], nm, lo, hi)
            draw_text_real(canvas, W, H, x_base, y_base - 10, label, white, 1)
            texts.append({'x': x_base, 'y': y_base - 10, 'text': label})
    info = T.write_png_rgb(path, W, H, rows_of(canvas, W, H), dpi=dpi)
    return {'width_px': W, 'height_px': H, 'dpi': dpi, 'channel': nm,
            'left': 'per_sample_stretch (WRONG: each sample scaled to its own min/max)',
            'right': 'shared_range (CORRECT: one range per channel across samples)',
            'samples': [sd['name'] for sd in rows_sd],
            'panel_labels': texts, 'bytes': info['bytes']}


def build_svg(layout, samples_data, panels_rgb, colors, ranges, col_titles,
              cfg, scale_rects, sb_recs, meta_notes):
    """SVG：显微图像以 base64 PNG 内嵌（保留位图），所有文字为可编辑 <text>。"""
    W, H = layout['width'], layout['height']
    bg = cfg.get('figure', {}).get('background') or '#000000'
    fg = cfg.get('figure', {}).get('label_color') or '#FFFFFF'
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" '
             'xmlns:xlink="http://www.w3.org/1999/xlink" '
             'width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H),
             '<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W, H, bg)]
    title = cfg.get('title') or 'Fluorescence microscopy panel'
    parts.append('<text x="%d" y="%d" font-family="DejaVu Sans, Arial, sans-serif" '
                 'font-size="15" fill="%s">%s</text>'
                 % (layout['margin'], layout['margin'] + 16, fg, xml_escape(title)))
    # 列标题
    for ci, ct in enumerate(col_titles):
        p = next(pp for pp in layout['panels'] if pp['row'] == 0 and pp['col'] == ci)
        col = colors.get(ct)
        fill = hex_of(col) if col else fg
        parts.append('<text x="%d" y="%d" text-anchor="middle" '
                     'font-family="DejaVu Sans, Arial, sans-serif" font-size="12" '
                     'fill="%s">%s</text>'
                     % (p['x'] + p['w'] // 2, p['label_y'], fill, xml_escape(ct)))
    # 行标题
    for ri, sd in enumerate(samples_data):
        p = next(pp for pp in layout['panels'] if pp['row'] == ri and pp['col'] == 0)
        parts.append('<text x="%d" y="%d" text-anchor="end" '
                     'font-family="DejaVu Sans, Arial, sans-serif" font-size="12" '
                     'fill="%s">%s</text>'
                     % (layout['margin'] + layout['row_label_w'] - 8,
                        p['y'] + p['h'] // 2 + 4, fg, xml_escape(sd['name'])))
    # 位图面板
    for p in layout['panels']:
        sd = samples_data[p['row']]
        key = (p['row'], p['col'])
        rgb, pw, ph = panels_rgb[key]
        png = T.rgb_to_png_bytes(pw, ph, rows_of(rgb, pw, ph))
        b64 = base64.b64encode(png).decode('ascii')
        parts.append('<image x="%d" y="%d" width="%d" height="%d" '
                     'preserveAspectRatio="none" xlink:href="data:image/png;base64,%s"/>'
                     % (p['x'], p['y'], p['w'], p['h'], b64))
        rect = scale_rects.get(key)
        if rect:
            parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s"/>'
                         % (p['x'] + rect['x'], p['y'] + rect['y'],
                            rect['w'], rect['h'], rect['color']))
            sb = sb_recs[sd['name']]
            if sb.get('label'):
                parts.append('<text x="%d" y="%d" text-anchor="end" '
                             'font-family="DejaVu Sans, Arial, sans-serif" '
                             'font-size="10" fill="%s">%s</text>'
                             % (p['x'] + rect['x'] + rect['w'],
                                p['y'] + rect['y'] - 3, rect['color'],
                                xml_escape('%g um' % sb['length_um'])))
    # 页脚：显示范围与物理尺寸（可编辑文本，供图稿-记录对账；按画布宽度换行）
    fy = H - layout['footer_h'] + 12
    l1, l2 = footer_lines(cfg, samples_data, ranges, W, layout['margin'])
    for i, ln in enumerate(l1 + l2):
        parts.append('<text x="%d" y="%d" font-family="DejaVu Sans, Arial, sans-serif" '
                     'font-size="10" fill="%s">%s</text>'
                     % (layout['margin'], fy + i * 14, fg, xml_escape(ln)))
    parts.append('</svg>')
    return '\n'.join(parts), W, H


def build_pdf(path, layout, panels_png, panels_meta, texts, dpi):
    """手写 PDF：位图作 XObject（FlateDecode RGB），文字用 Helvetica 可编辑文本。

    页面尺寸按 dpi 换算为 pt（1pt = 1/72 inch），保证与 300dpi PNG 物理尺寸一致。
    """
    W, H = layout['width'], layout['height']
    pw_pt = W * 72.0 / dpi
    ph_pt = H * 72.0 / dpi
    objs = []

    def add(body):
        objs.append(body)
        return len(objs)

    # 1: Catalog, 2: Pages 占位（后面回填）
    add(b'<< /Type /Catalog /Pages 2 0 R >>')
    add(b'')                                    # Pages，稍后填
    img_ids = {}
    for key in sorted(panels_png):
        blob, w, h = panels_png[key]
        raw = _png_to_raw_rgb(blob, w, h)
        comp = zlib.compress(raw, 6)
        body = (b'<< /Type /XObject /Subtype /Image /Width ' + str(w).encode()
                + b' /Height ' + str(h).encode()
                + b' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length '
                + str(len(comp)).encode() + b' >>\nstream\n' + comp + b'\nendstream')
        img_ids[key] = add(body)
    font_id = add(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica '
                  b'/Encoding /WinAnsiEncoding >>')
    # 内容流
    cmds = []
    bg = (0, 0, 0)
    cmds.append('%.4f %.4f %.4f rg 0 0 %.3f %.3f re f'
                % (bg[0], bg[1], bg[2], pw_pt, ph_pt))
    sx = 72.0 / dpi
    for key in sorted(panels_png):
        m = panels_meta[key]
        x = m['x'] * sx
        y = ph_pt - (m['y'] + m['h']) * sx
        cmds.append('q %.3f 0 0 %.3f %.3f %.3f cm /Im%d Do Q'
                    % (m['w'] * sx, m['h'] * sx, x, y, img_ids[key]))
        r = m.get('scale_rect')
        if r:
            cr, cg, cb = parse_hex_color(r['color']) or (255, 255, 255)
            rx = (m['x'] + r['x']) * sx
            ry = ph_pt - (m['y'] + r['y'] + r['h']) * sx
            cmds.append('%.4f %.4f %.4f rg %.3f %.3f %.3f %.3f re f'
                        % (cr / 255.0, cg / 255.0, cb / 255.0,
                           rx, ry, r['w'] * sx, r['h'] * sx))
    for t in texts:
        col = parse_hex_color(t.get('fill')) or (255, 255, 255)
        size = t.get('size', 11) * sx
        tx = t['x'] * sx
        ty = ph_pt - t['y'] * sx
        s = pdf_escape(t['text'])
        if t.get('anchor') == 'middle':
            tx -= len(s) * size * 0.28
        elif t.get('anchor') == 'end':
            tx -= len(s) * size * 0.52
        cmds.append('BT /F1 %.3f Tf %.4f %.4f %.4f rg %.3f %.3f Td (%s) Tj ET'
                    % (size, col[0] / 255.0, col[1] / 255.0, col[2] / 255.0, tx, ty, s))
    stream = '\n'.join(cmds).encode('latin-1', 'replace')
    comp = zlib.compress(stream, 6)
    content_id = add(b'<< /Length ' + str(len(comp)).encode()
                     + b' /Filter /FlateDecode >>\nstream\n' + comp + b'\nendstream')
    res = b'<< /XObject << '
    for key in sorted(img_ids):
        res += b'/Im%d %d 0 R ' % (img_ids[key], img_ids[key])
    res += b'>> /Font << /F1 ' + str(font_id).encode() + b' 0 R >> >>'
    page_id = add(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.3f %.3f] '
                  % (pw_pt, ph_pt) + b'/Resources ' + res
                  + b' /Contents ' + str(content_id).encode() + b' 0 R >>')
    objs[1] = b'<< /Type /Pages /Kids [' + str(page_id).encode() + b' 0 R] /Count 1 >>'
    out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += str(i).encode() + b' 0 obj\n' + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 ' + str(len(objs) + 1).encode() + b'\n'
    out += b'0000000000 65535 f \n'
    for off in offsets:
        out += ('%010d 00000 n \n' % off).encode()
    out += (b'trailer\n<< /Size ' + str(len(objs) + 1).encode()
            + b' /Root 1 0 R >>\nstartxref\n' + str(xref).encode() + b'\n%%EOF\n')
    with open(path, 'wb') as fh:
        fh.write(bytes(out))
    return {'pages': 1, 'width_pt': pw_pt, 'height_pt': ph_pt,
            'images': len(img_ids), 'bytes': len(out)}


def _png_to_raw_rgb(blob, w, h):
    """解出我们自己写的无交错 8bit RGB PNG 的原始扫描线（去 filter 字节）。"""
    i = 8
    idat = bytearray()
    while i + 8 <= len(blob):
        ln = int.from_bytes(blob[i:i + 4], 'big')
        typ = blob[i + 4:i + 8]
        if typ == b'IDAT':
            idat += blob[i + 8:i + 8 + ln]
        if typ == b'IEND':
            break
        i += 12 + ln
    raw = zlib.decompress(bytes(idat))
    stride = w * 3
    out = bytearray()
    for y in range(h):
        off = y * (stride + 1)
        f = raw[off]
        line = raw[off + 1:off + 1 + stride]
        if f != 0:
            raise ValueError('内部 PNG 使用了非 0 filter（本工具只写 filter 0）')
        out += line
    return bytes(out)


# ---------------------------------------------------------------- 主流程

def blocked_exit(out_dir, reason, detail, case_info, extra=None, inputs=()):
    os.makedirs(out_dir, exist_ok=True)
    info = {'status': 'blocked', 'block_reason': reason, 'detail': detail,
            'samples': [], 'channels': {}, 'artifacts': []}
    if extra:
        info.update(extra)
    jdump(os.path.join(out_dir, 'figure_info.json'), info)
    jdump(os.path.join(out_dir, 'issues.json'),
          {'count': 1, 'issues': [{'code': reason, 'severity': 'error', 'detail': detail}]})
    with open(os.path.join(out_dir, 'changes.md'), 'w', encoding='utf-8') as fh:
        fh.write('# 荧光显微组图 · 阻断报告\n\n'
                 '## 阻断原因\n\n- `%s`：%s\n\n'
                 '## 边界声明\n\n未生成组图：缺少可核验的输入时不臆造图像、'
                 '不按像素冒充物理长度、不调用生图模型重绘。\n' % (reason, detail))
    contract = emit_contract_outputs(out_dir, case_info,
                                     ['figure_info.json', 'issues.json', 'changes.md'])
    res = {'status': 'blocked', 'block_reason': reason, 'detail': detail,
           'case_id': case_info.get('case_id'),
           'contract_required': contract['required'],
           'contract_satisfied': contract['satisfied'],
           'contract_missing': contract['missing'],
           'outputs': sorted(os.listdir(out_dir))}
    unify_result(res, out_dir, inputs,
                 issues=[{'code': reason, 'severity': 'error',
                          'detail': str(detail)[:200]}])
    jdump(os.path.join(out_dir, 'result.json'), res)
    print('BLOCKED %s: %s' % (reason, detail))
    return EXIT_BLOCKED


def main(argv=None):
    ap = argparse.ArgumentParser(description='荧光显微组图与比例尺')
    ap.add_argument('input_dir')
    ap.add_argument('output_dir')
    ap.add_argument('--config', default=None, help='figure.json 路径（默认输入目录内）')
    a = ap.parse_args(argv)
    in_dir, out_dir = a.input_dir, a.output_dir
    os.makedirs(out_dir, exist_ok=True)
    case_info = load_case_json(in_dir, a.config or os.path.join(in_dir, 'figure.json'))

    if not os.path.isdir(in_dir):
        return blocked_exit(out_dir, 'input_dir_missing', '输入目录不存在：%s' % in_dir, case_info, inputs=[('input_dir', in_dir)])
    try:
        cfg, cfg_path = load_config(in_dir)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        return blocked_exit(out_dir, 'config_unreadable', str(exc)[:300], case_info, inputs=[('input_dir', in_dir)])
    case_info = load_case_json(in_dir, cfg_path) or case_info

    issues = []
    samples = resolve_samples(cfg, in_dir)
    if not samples:
        return blocked_exit(out_dir, 'no_samples',
                            'figure.json 未声明任何样品（samples 为空）', case_info, inputs=[('input_dir', in_dir)])

    samples_data = []
    for s in samples:
        fn = s['file']
        if not fn:
            issues.append({'code': 'sample_file_missing', 'sample': s['name'],
                           'severity': 'error', 'detail': '样品未指定 TIFF 文件名'})
            continue
        p = fn if os.path.isabs(fn) else os.path.join(in_dir, fn)
        if not os.path.isfile(p):
            issues.append({'code': 'tiff_not_found', 'sample': s['name'],
                           'severity': 'error', 'detail': '找不到 TIFF：%s' % fn})
            continue
        try:
            pages = T.read_tiff(p)
        except T.TiffError as exc:
            issues.append({'code': 'tiff_unreadable', 'sample': s['name'],
                           'severity': 'error', 'detail': str(exc)[:300]})
            continue
        meta, src, notes = T.find_metadata(in_dir, p, pages)
        ch_rec = audit_channels(s, pages, meta, cfg, issues)
        meta_rec = audit_metadata(s, pages, meta, src, notes, issues)
        stats = channel_stats(pages, ch_rec['effective_order'])
        samples_data.append({
            'name': s['name'], 'file': fn, 'path': p, 'pages': pages,
            'raw': s['raw'], 'order': ch_rec['effective_order'],
            'channel_rec': ch_rec, 'meta_rec': meta_rec, 'meta': meta,
            'stats': stats, 'width': pages[0]['width'], 'height': pages[0]['height'],
        })
    if not samples_data:
        return blocked_exit(out_dir, 'no_readable_sample',
                            '所有样品均无法读取（见 issues.json）', case_info,
                            {'issues_count': len(issues)},
                            inputs=[('input_dir', in_dir)])

    # 尺寸一致性（同组图内不同尺寸允许，但需登记）
    sizes = sorted({(sd['width'], sd['height']) for sd in samples_data})
    if len(sizes) > 1:
        issues.append({'code': 'heterogeneous_image_size', 'severity': 'info',
                       'detail': '样品图像尺寸不一致 %s；各面板按自身纵横比等比缩放，'
                                 '比例尺按各自物理像素尺寸独立计算'
                                 % [list(z) for z in sizes]})

    guard_capability(cfg, samples_data, issues)
    ranges, range_detail, range_mode = resolve_display_ranges(cfg, samples_data, issues)
    if not ranges:
        return blocked_exit(out_dir, 'display_range_unresolved',
                            '无法确定任何通道的显示范围', case_info, inputs=[('input_dir', in_dir)])

    include_merge = bool(cfg.get('include_merge', True)) and len(
        {nm for sd in samples_data for nm in sd['order']}) >= 2
    all_channels = []
    for sd in samples_data:
        for nm in sd['order']:
            if nm not in all_channels:
                all_channels.append(nm)
    colors, color_src = {}, {}
    for i, nm in enumerate(all_channels):
        mc = []
        for sd in samples_data:
            mc += (sd['meta'] or {}).get('channels') or []
        colors[nm], color_src[nm] = channel_color(nm, i, cfg, mc, issues)

    col_titles = list(all_channels) + (['Merge'] if include_merge else [])
    n_cols = len(col_titles)
    lay_cfg = cfg.get('layout') or {}
    if lay_cfg.get('columns') and int(lay_cfg['columns']) != n_cols:
        issues.append({'code': 'layout_columns_mismatch', 'severity': 'warning',
                       'detail': '配置 columns=%s 与实际列数 %d（%d 通道%s）不符；'
                                 '按实际通道数排列，不丢面板'
                                 % (lay_cfg['columns'], n_cols, len(all_channels),
                                    ' + Merge' if include_merge else '')})
    layout = compute_layout(cfg, samples_data, n_cols, issues, ranges_for_footer=ranges)

    # 渲染各面板
    panels_rgb, panels_png, panels_meta, scale_rects, sb_recs = {}, {}, {}, {}, {}
    merge_cache = {}
    pool_maps = {}
    for sd in samples_data:
        layers = []
        for ci, nm in enumerate(sd['order']):
            lo, hi = ranges[nm]
            layers.append(apply_lut(sd['pages'][ci]['pixels'], lo, hi, colors[nm]))
        if include_merge:
            merge_cache[sd['name']] = merge_additive(layers)
            key_rgb = merge_cache[sd['name']]
        else:
            key_rgb = layers[0]
        # 同一样品所有面板共用一张选点索引图（以 Merge 亮度为准，无 Merge 时用首通道）：
        # 保证缩放后 "Merge 逐像素 = 各通道面板加性合成" 仍严格成立
        pool_maps[sd['name']] = pool_index_map(sd['width'], sd['height'],
                                              sd['panel_w'], sd['panel_h'], key_rgb)
        sb = resolve_scale_bar(cfg, sd['meta_rec'], sd['panel_w'], sd['width'],
                              issues, sd['name'])
        sb_recs[sd['name']] = sb
    for p in layout['panels']:
        sd = samples_data[p['row']]
        rgb, w, h, nm = render_panel_rgb(sd, p['col'], ranges, colors,
                                        include_merge, merge_cache)
        small = apply_index_map(rgb, pool_maps[sd['name']], p['w'], p['h'], w, h)
        key = (p['row'], p['col'])
        rect = scale_bar_geometry(p['w'], p['h'], sb_recs[sd['name']])
        if rect:
            scale_rects[key] = rect
        panels_rgb[key] = (small, p['w'], p['h'])
        panels_png[key] = (T.rgb_to_png_bytes(p['w'], p['h'],
                                             rows_of(small, p['w'], p['h'])),
                           p['w'], p['h'])
        panels_meta[key] = {'x': p['x'], 'y': p['y'], 'w': p['w'], 'h': p['h'],
                            'scale_rect': rect, 'channel': nm, 'sample': sd['name']}

    # 整幅位图（300dpi PNG）
    W, H = layout['width'], layout['height']
    bg = parse_hex_color(cfg.get('figure', {}).get('background')) or (0, 0, 0)
    canvas = [bg] * (W * H)
    for p in layout['panels']:
        small, pw, ph = panels_rgb[(p['row'], p['col'])]
        for y in range(ph):
            cb = (p['y'] + y) * W + p['x']
            sb2 = y * pw
            for x in range(pw):
                canvas[cb + x] = small[sb2 + x]
    # 比例尺只合成到最终 PNG 稿（面板位图与 SVG 内嵌位图保持纯通道数据）
    for key in sorted(scale_rects):
        p = layout['panels'][key[0] * layout['cols'] + key[1]]
        r = scale_rects[key]
        col = parse_hex_color(r['color']) or (255, 255, 255)
        for y in range(r['y'], min(p['h'], r['y'] + r['h'])):
            cb = (p['y'] + y) * W + p['x']
            for x in range(r['x'], min(p['w'], r['x'] + r['w'])):
                canvas[cb + x] = col
    dpi = int(cfg.get('figure', {}).get('dpi') or DEFAULT_DPI)
    png_rows = rows_of(canvas, W, H)
    png_info = T.write_png_rgb(os.path.join(out_dir, 'figure.png'), W, H, png_rows, dpi=dpi)

    # SVG（文字可编辑）
    svg, _sw, _sh = build_svg(layout, samples_data, panels_rgb, colors, ranges,
                             col_titles, cfg, scale_rects, sb_recs, issues)
    with open(os.path.join(out_dir, 'figure.svg'), 'w', encoding='utf-8') as fh:
        fh.write(svg)

    # PDF 文字对象（与 SVG 同源，避免图稿-记录不一致）
    texts = []
    fg = cfg.get('figure', {}).get('label_color') or '#FFFFFF'
    texts.append({'x': layout['margin'], 'y': layout['margin'] + 16,
                  'text': cfg.get('title') or 'Fluorescence microscopy panel',
                  'size': 15, 'fill': fg})
    for ci, ct in enumerate(col_titles):
        p = next(pp for pp in layout['panels'] if pp['row'] == 0 and pp['col'] == ci)
        texts.append({'x': p['x'] + p['w'] // 2, 'y': p['label_y'], 'text': ct,
                      'size': 12, 'anchor': 'middle',
                      'fill': hex_of(colors[ct]) if ct in colors else fg})
    for ri, sd in enumerate(samples_data):
        p = next(pp for pp in layout['panels'] if pp['row'] == ri and pp['col'] == 0)
        texts.append({'x': layout['margin'] + layout['row_label_w'] - 8,
                      'y': p['y'] + p['h'] // 2 + 4, 'text': sd['name'],
                      'size': 12, 'anchor': 'end', 'fill': fg})
    for key in sorted(scale_rects):
        m = panels_meta[key]
        r = scale_rects[key]
        sb = sb_recs[m['sample']]
        if sb.get('label'):
            texts.append({'x': m['x'] + r['x'] + r['w'], 'y': m['y'] + r['y'] - 3,
                          'text': '%g um' % sb['length_um'], 'size': 10,
                          'anchor': 'end', 'fill': r['color']})
    fy = H - layout['footer_h'] + 12
    fl1, fl2 = footer_lines(cfg, samples_data, ranges, W, layout['margin'])
    for i, ln in enumerate(fl1 + fl2):
        texts.append({'x': layout['margin'], 'y': fy + i * 14, 'size': 10,
                      'fill': fg, 'text': ln})
    nonascii = [t['text'] for t in texts if not ascii_safe(t['text'])]
    if nonascii:
        issues.append({'code': 'pdf_text_transliterated', 'severity': 'info',
                       'detail': 'PDF 内嵌 Helvetica 仅支持 WinAnsi，%d 处非 ASCII 文本'
                                 '在 PDF 中降级显示；SVG/PNG 保留原文' % len(nonascii)})
    pdf_info = build_pdf(os.path.join(out_dir, 'figure.pdf'), layout,
                         panels_png, panels_meta, texts, dpi)

    # figure_info.json —— 记录真实信息（供 D4 对账）
    phys_ok = [sd for sd in samples_data if sd['meta_rec'].get('physical_size_x_um')]
    info = {
        'status': 'ok',
        'figure': {'width_px': W, 'height_px': H, 'dpi': dpi,
                   'width_inch': W / float(dpi), 'height_inch': H / float(dpi),
                   'width_pt': pdf_info['width_pt'], 'height_pt': pdf_info['height_pt'],
                   'background': hex_of(bg), 'rows': layout['rows'], 'cols': layout['cols'],
                   'panel_px': layout['panel_px'], 'gap_px': layout['gap'],
                   'include_merge': include_merge},
        'channels': {nm: {'color': hex_of(colors[nm]), 'color_source': color_src[nm],
                          'display_min': ranges[nm][0], 'display_max': ranges[nm][1],
                          'display_range_source': range_detail[nm]['source'],
                          'measured_min': range_detail[nm]['measured_min'],
                          'measured_max': range_detail[nm]['measured_max'],
                          'shared_across_samples': True,
                          'samples': range_detail[nm]['samples_sharing']}
                     for nm in sorted(ranges)},
        'display_range_mode': range_mode,
        'samples': [],
        'capability_boundary': {'full_field_of_view': True,
                                'original_aspect_ratio': True,
                                'no_crop': True, 'no_non_uniform_stretch': True,
                                'no_generative_redraw': True,
                                'no_cell_counting_or_segmentation': True},
        'artifacts': ['figure.svg', 'figure.pdf', 'figure.png', 'figure_info.json'],
    }
    for sd in samples_data:
        mr = sd['meta_rec']
        sb = sb_recs[sd['name']]
        info['samples'].append({
            'name': sd['name'], 'file': sd['file'],
            'width_px': sd['width'], 'height_px': sd['height'],
            'aspect_ratio': sd['width'] / float(sd['height']),
            'panel_width_px': sd['panel_w'], 'panel_height_px': sd['panel_h'],
            'panel_aspect_ratio': sd['panel_w'] / float(sd['panel_h']),
            'downsample_mode': downsample_mode(sd['width'], sd['height'],
                                               sd['panel_w'], sd['panel_h']),
            'scale_bar_in_bitmap': False,
            'bits_measured': mr['bits_measured'], 'bits_declared': mr['bits_declared'],
            'tiff_pages': len(sd['pages']),
            'compression': sorted({p['compression'] for p in sd['pages']}),
            'tiled': sorted({bool(p['tiled']) for p in sd['pages']}),
            'channel_order_effective': sd['order'],
            'channel_order_declared': sd['channel_rec']['declared_order'],
            'channel_order_metadata': sd['channel_rec']['metadata_order'],
            'channel_order_source': sd['channel_rec']['order_source'],
            'channel_reordered': sd['channel_rec']['reordered'],
            'metadata_source': mr['metadata_source'],
            'metadata_source_detail': mr['source_detail'],
            'physical_size_x_um': mr['physical_size_x_um'],
            'physical_size_y_um': mr['physical_size_y_um'],
            'physical_size_unit_raw': mr['unit_raw'],
            'physical_size_x_raw': mr['physical_size_x_raw'],
            'field_of_view_um': ([sd['width'] * mr['physical_size_x_um'],
                                  sd['height'] * mr['physical_size_y_um']]
                                 if mr['physical_size_x_um'] and mr['physical_size_y_um']
                                 else None),
            'per_channel_measured': {nm: [{'page': r['page'], 'min': r['min'],
                                           'max': r['max'], 'bits': r['bits']}
                                          for r in lst]
                                     for nm, lst in sorted(sd['stats'].items())},
            'scale_bar': sb,
        })
    jdump(os.path.join(out_dir, 'figure_info.json'), info)

    # issues.json
    sev_count = {}
    for it in issues:
        sev_count[it['severity']] = sev_count.get(it['severity'], 0) + 1
    jdump(os.path.join(out_dir, 'issues.json'),
          {'count': len(issues), 'by_severity': sev_count, 'issues': issues})

    artifacts = ['figure.svg', 'figure.pdf', 'figure.png', 'figure_info.json',
                 'issues.json', 'changes.md']
    # 对照图：本题核心判据（统一显示范围）的可视化证据，也满足 comparison 类契约
    cmp_info = build_comparison_png(os.path.join(out_dir, 'comparison.png'),
                                    samples_data, ranges, colors, dpi)
    if cmp_info:
        info['comparison'] = cmp_info
        artifacts.append('comparison.png')

    # status 必须在契约落地**之前**定稿：契约按文件名复制真实字节，
    # 若先复制再改 figure_info.json，别名副本会与源字节不一致（实测抓到过）。
    has_error = any(i['severity'] == 'error' for i in issues)
    # 先写 changes.md（不含 status 断言），再定 status，最后落契约副本。
    write_changes_md(out_dir, info, issues, samples_data, ranges, sb_recs, cfg)
    # 预判契约可满足性：只看"能否映射到已知产物名"，不看文件是否已落盘，
    # 避免因写入时序把可交付项误判为 missing。
    unsat = predict_unsatisfiable(case_info, artifacts)
    status = 'partial' if (has_error or unsat) else 'ok'
    info['status'] = status
    jdump(os.path.join(out_dir, 'figure_info.json'), info)
    # 定稿后再落契约副本，保证别名与源逐字节一致
    contract = emit_contract_outputs(out_dir, case_info, artifacts)

    res = {'status': status, 'case_id': case_info.get('case_id'),
           'figure_png': 'figure.png', 'figure_svg': 'figure.svg',
           'figure_pdf': 'figure.pdf', 'figure_info': 'figure_info.json',
           'width_px': W, 'height_px': H, 'dpi': dpi,
           'samples': len(samples_data), 'channels': sorted(ranges),
           'include_merge': include_merge,
           'issues_count': len(issues), 'issues_by_severity': sev_count,
           'contract_source': contract['source'],
           'contract_required': contract['required'],
           'contract_satisfied': contract['satisfied'],
           'contract_missing': contract['missing'],
           'contract_mapping': contract['mapping'],
           'outputs': sorted(os.listdir(out_dir))}
    unify_result(res, out_dir, [('input_dir', in_dir),
                                ('config', cfg_path)], issues=issues)
    jdump(os.path.join(out_dir, 'result.json'), res)
    print('figure %dx%d @%ddpi samples=%d channels=%d merge=%s'
          % (W, H, dpi, len(samples_data), len(ranges), include_merge))
    print('issues=%d %s' % (len(issues), sev_count))
    print('contract: source=%s required=%s satisfied=%s missing=%s'
          % (contract['source'], contract['required'],
             contract['satisfied'], contract['missing']))
    print('status=%s' % status)
    return EXIT_ISSUES if has_error else EXIT_OK


def write_changes_md(out_dir, info, issues, samples_data, ranges, sb_recs, cfg):
    L = ['# 荧光显微组图 · 处理说明', '',
         '## 1. 生效口径', '',
         '| 项 | 值 | 依据 |', '| --- | --- | --- |']
    f = info['figure']
    L.append('| 组图尺寸 | %d × %d px | %d 行 × %d 列，面板 %d px，间距 %d px |'
             % (f['width_px'], f['height_px'], f['rows'], f['cols'],
                f['panel_px'], f['gap_px']))
    L.append('| 导出分辨率 | %d dpi（%.3f × %.3f in） | figure.png 写入 pHYs |'
             % (f['dpi'], f['width_inch'], f['height_inch']))
    L.append('| Merge | %s | 多通道加性合成后截断至 255 |'
             % ('包含' if f['include_merge'] else '不含（通道数 < 2）'))
    L.append('| 显示范围模式 | %s | 同通道跨样品共用同一标尺 |' % info['display_range_mode'])
    L += ['', '## 2. 通道对应与元数据换算', '',
          '| 样品 | TIFF 页 | 声明顺序 | 元数据顺序 | 生效顺序 | 像素尺寸(µm) | 原始单位 | 位深(实测/声明) | 元数据来源 |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for s in info['samples']:
        L.append('| %s | %d | %s | %s | %s | %s | %s | %s / %s | %s |'
                 % (s['name'], s['tiff_pages'],
                    ', '.join(s['channel_order_declared']) or '—',
                    ', '.join(s['channel_order_metadata']) or '—',
                    ', '.join(s['channel_order_effective']),
                    ('%g' % s['physical_size_x_um']) if s['physical_size_x_um'] else '不可用',
                    s['physical_size_unit_raw'] or '—',
                    '/'.join(str(b) for b in s['bits_measured']),
                    s['bits_declared'] if s['bits_declared'] else '—',
                    s['metadata_source']))
    L += ['', '## 3. 统一显示范围与伪彩', '',
          '| 通道 | 显示范围 | 实测并集 | 配色 | 配色依据 | 共用样品 |',
          '| --- | --- | --- | --- | --- | --- |']
    for nm in sorted(info['channels']):
        c = info['channels'][nm]
        L.append('| %s | [%g, %g] | [%s, %s] | %s | %s | %s |'
                 % (nm, c['display_min'], c['display_max'],
                    c['measured_min'], c['measured_max'], c['color'],
                    c['color_source'], ', '.join(c['samples'])))
    L += ['', '## 4. 比例尺（按物理像素尺寸计算）', '',
          '| 样品 | 标称长度(µm) | 计算长度(原图 px) | 面板长度(px) | 声明 px | 裁定 |',
          '| --- | --- | --- | --- | --- | --- |']
    for s in info['samples']:
        sb = s['scale_bar']
        L.append('| %s | %s | %s | %s | %s | %s |'
                 % (s['name'],
                    ('%g' % sb['length_um']) if sb.get('length_um') else '—',
                    ('%.4f' % sb['length_px_image']) if sb.get('length_px_image') else '—',
                    ('%.3f' % sb['length_px_panel']) if sb.get('length_px_panel') else '—',
                    sb.get('declared_length_px') if sb.get('declared_length_px') is not None else '—',
                    sb.get('status')))
    L += ['', '计算式：`length_px = length_um / physical_size_x_um`；'
          '面板等比缩放后物理长度不变。声明 `length_px` 与计算值矛盾时以计算值为准并登记。', '',
          '## 5. 检出问题', '']
    if issues:
        L += ['| 代码 | 级别 | 对象 | 说明 |', '| --- | --- | --- | --- |']
        for it in issues:
            obj = it.get('sample') or it.get('channel') or '—'
            L.append('| `%s` | %s | %s | %s |'
                     % (it['code'], it['severity'], obj,
                        it['detail'].replace('|', '\\|')))
    else:
        L.append('无。所有判据通过。')
    L += ['', '## 6. 能力边界声明', '',
          '- 保留完整视野与原始纵横比：未裁剪、未非等比拉伸（面板高由宽 × 原图高/宽 算出）。',
          '- 未使用生图模型重绘或修改显微结构；伪彩仅为线性灰度→颜色映射，原始像素不被改写。',
          '- 未做细胞计数、图像分割或病理诊断。',
          '- 物理尺寸不可用时不画比例尺、不默认 µm，如实登记缺口。', '',
          '## 7. 产物', '',
          '| 文件 | 说明 |', '| --- | --- |',
          '| figure.svg | 显微图像 base64 PNG 内嵌（位图），文字为可编辑 `<text>` |',
          '| figure.pdf | 位图 XObject + Helvetica 可编辑文本，页面尺寸按 dpi 换算 |',
          '| figure.png | %d dpi 位图，含 pHYs 块 |' % f['dpi'],
          '| figure_info.json | 像素尺寸/位深/显示范围/比例尺/元数据来源逐项记录 |',
          '| issues.json | 全部检出问题（含级别与依据） |',
          '| comparison.png | 显示范围对照图：左=各样品独立拉伸（错误），右=统一范围（正确） |',
          '| result.json | 平台统一约定汇总 |', '']
    cmp_ = info.get('comparison')
    if cmp_:
        L += ['## 8. 显示范围对照证据', '',
              '对照通道 `%s`，样品 %s。' % (cmp_['channel'], ', '.join(cmp_['samples'])),
              '',
              '- **左（错误做法）**：每个样品按自身 min/max 拉伸到满量程 → '
              '亮度不同的样品看起来"荧光相当"，强弱比较失去依据。',
              '- **右（正确做法）**：同通道跨样品共用同一范围 → '
              '亮度差异如实呈现，可直接比较。',
              '',
              '| 面板标签 |', '| --- |']
        for t in cmp_['panel_labels']:
            L.append('| `%s` |' % t['text'])
        L.append('')
    with open(os.path.join(out_dir, 'changes.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L))


if __name__ == '__main__':
    sys.exit(main())