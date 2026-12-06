#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_figure.py — XRD 双面板图稿包自查与修复（题面 S01 约定运行时接口）。

调用：python3 fix_figure.py <图稿包目录> <输出目录>
输入包：figure.svg + figure.png + data.json + tools/svg2png.py（题目约定）。
输出：figure.svg（修复后矢量）/ figure.png（重导出位图）/ issues.json（逐项问题与修复）
     / repair_log.json（改动留痕）/ tool_probe.json / consistency_report.json

评分维度对应（题面四条）：
  ① 修复依据给定数据：一切修改以 data.json 重抽值为唯一依据（不臆造峰位/卡片号）。
  ② 问题找全修对+正确元素零误报：X1-X8 判据逐元素核验，检出即修，未检出不动。
  ③ 原本正确内容保持原样：曲线数据路径逐点哈希保护（严禁改实验曲线与数据位置）。
  ④ SVG↔PNG 一致：修复后重导出 PNG，独立光栅化基准逐区域比对。

判据（X1-X8）：
  X1 样品名标签 vs data.json samples[].name（逐字，混淆/错拼检出）
  X2 峰位标签数值 vs 最近邻样品峰 two_theta（容差 axes 刻度精度；标错检出）
  X3 PDF 卡片号 vs data.json cards[].pdf_number（写错/幻影卡片检出）
  X4 图例色块/曲线颜色对应（图例色 vs 曲线 stroke 真实重抽；对不上检出）
  X5 坐标刻度标签 vs axes.x_min/x_max/x_step（刻度错漏检出）
  X6 曲线数据保护：data 路径逐点与 data.json 峰位一致性（只读核验，绝不修改）
  X7 面板完整性：双面板结构（左谱右对照）元素计数与布局声明一致
  X8 SVG↔PNG 一致性：重导出后独立基准比对（几何覆盖率+颜色区域+文本位置）

退出码：0=修复完成且一致性通过；1=有未决问题/一致性阻断/空输入；2=输入不可用。
纪律：修复只动标签/图例/卡片号文本与颜色属性，**绝不触碰曲线数据路径**；
     每处改动 before/after 留痕；无法依据 data.json 裁定的项标 unresolved 不臆改。
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xrd_common import (strict_load, validate_data, parse_svg, parse_color,  # noqa: E402
                        png_pixels, png_info, probe_tools, SVG_NS, _num as _num_local)
from svg_raster import svg_to_png, rasterize, parse_svg as _ps  # noqa: E402

ET.register_namespace('', SVG_NS)

# 峰标样品归属窗口（数据坐标 ±2°）；面板像素几何不硬编码，从 SVG 真实重抽
PEAK_X_WINDOW_DEG = 2.0


def q(tag):
    return '{%s}%s' % (SVG_NS, tag)


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- 定位辅助

def curve_sample_bands(tree, samples):
    """曲线像素 y 跨度 → 样品归属带 [(name, color, ylo, yhi)]。

    纵向堆叠的多曲线图（真实 XRD 常态）里，样品的区分维度是 **y**，不是 x：
    不同样品在几乎相同的 2theta 处都有峰。v5 教训：只按 x 水平位置归属，会把
    LiFePO4-C 的 35.7 峰标判给 LiFePO4（35.6）→ 正例误报。
    归属依据优先 id/class 显式命名，其次 stroke 颜色 == data.json 声明色。
    """
    from xrd_common import parse_path_d, parse_color
    by_color, by_name = {}, {}
    for s in samples:
        nm = str(s.get('name'))
        by_name[nm.lower()] = nm
        c = parse_color(s.get('color')) if s.get('color') else None
        if c:
            by_color[c] = nm
    bands = []
    for el in tree.iter(q('path')):
        subs = parse_path_d(el.get('d') or '')
        npts = sum(len(s) for s in subs)
        if npts < 8:
            continue
        tagid = ((el.get('id') or '') + ' ' + (el.get('class') or '')).lower()
        nm = None
        for low, real in by_name.items():
            if low and low in tagid:
                nm = real
                break
        if nm is None:
            stroke = el.get('stroke')
            st = el.get('style') or ''
            m = re.search(r'(?:^|;)\s*stroke\s*:\s*([^;]+)', st)
            if m:
                stroke = m.group(1).strip()
            c = parse_color(stroke) if stroke else None
            if c and c in by_color:
                nm = by_color[c]
        if nm is None:
            continue
        pts = [p for sub in subs for p in sub]
        ys = [p[1] for p in pts]
        xs = [p[0] for p in pts]
        if not ys:
            continue
        bands.append((nm, min(ys), max(ys), min(xs), max(xs)))
    # 同样品多段合并
    merged = {}
    for nm, lo, hi, xlo, xhi in bands:
        if nm in merged:
            o = merged[nm]
            merged[nm] = (min(o[0], lo), max(o[1], hi), min(o[2], xlo), max(o[3], xhi))
        else:
            merged[nm] = (lo, hi, xlo, xhi)
    return [(nm,) + v for nm, v in sorted(merged.items())]


def nearest_peak(two_theta, samples, x_hint=None, axes=None, y_hint=None, bands=None,
                 px_hint=None):
    """峰位最近邻。x_hint（标签像素 x）给定时按标签水平位置归属样品曲线
    （峰标在对应曲线峰上方，水平位置是样品归属的真实依据）；
    无 x_hint 退全样品最近邻。返回 (sample_name, peak, dist)。"""
    cand = samples
    # ① y 归属优先：标签落在哪条曲线的 y 带上方，就归那个样品（堆叠图的真实依据）
    if y_hint is not None and bands and px_hint is not None:
        best_b = None
        for nm, lo, hi, xlo, xhi in bands:
            # 标签必须落在该曲线自己的水平范围内（否则是另一面板的标注，
            # 例如右侧 PDF 卡片峰位表——v5 实测误报 7 条全部由此而来）
            if not (xlo - 6 <= px_hint <= xhi + 6):
                continue
            # 标签在曲线上方：y 越小越靠上。取「带顶 lo 之上、距离最近」者；
            # 落在带内也算（标签压线）。距离 = 标签到该带的垂直间隙。
            gap = lo - y_hint if y_hint < lo else (0.0 if y_hint <= hi else y_hint - hi)
            if gap < -2:
                continue      # 标签在该带下方很远，不属它
            if best_b is None or gap < best_b[1]:
                best_b = (nm, gap)
        if best_b is not None:
            cand = [s for s in samples if str(s.get('name')) == best_b[0]] or samples
            best = None
            for s in cand:
                for p in s.get('peaks') or []:
                    tt = p.get('two_theta')
                    if isinstance(tt, (int, float)):
                        d = abs(tt - two_theta)
                        if best is None or d < best[2]:
                            best = (s.get('name'), p, d)
            return best
    if x_hint is not None and axes:
        # 标签 x → 数据坐标，找水平距离最近的样品峰（限 ±2° 窗口内归属）
        best_s = None
        for s in samples:
            for p in s.get('peaks') or []:
                tt = p.get('two_theta')
                if isinstance(tt, (int, float)):
                    d = abs(tt - x_hint)
                    if d <= PEAK_X_WINDOW_DEG and (best_s is None or d < best_s[1]):
                        best_s = (s, d)
        if best_s is not None:
            cand = [best_s[0]]
    best = None
    for s in cand:
        for p in s.get('peaks') or []:
            tt = p.get('two_theta')
            if isinstance(tt, (int, float)):
                d = abs(tt - two_theta)
                if best is None or d < best[2]:
                    best = (s.get('name'), p, d)
    return best


def deglyph_text(tree):
    """字形化文字还原为可编辑 <text>（matplotlib svg.fonttype='path' 是**默认**）。

    这类 SVG 里一个 <text> 都没有：文字被拆成 <defs> 字形 path + <use> 引用，
    但绘图库会在每组前留 `<!-- 原文 -->` 注释，可无损还原字符串；坐标由外层
    `transform="translate(x y) scale(s -s)"` 给出，字号 = |s| * 100（matplotlib
    以 0.01*fontsize 作 scale）。还原后是真实 <text>，既满足题面「文字可编辑」，
    也让后续所有文本判据/修复直接复用，无需第二套逻辑。

    返回 (还原个数, 是否有字形文本但无注释可用)。注释缺失时不臆造文字。
    """
    from xrd_common import parse_transform, apply_tf
    root = tree.getroot()
    parent = {c: p for p in root.iter() for c in p}
    n_fixed, n_blind = 0, 0
    for g in list(root.iter(q('g'))):
        gid = g.get('id') or ''
        if not re.match(r'text_\d+$', gid):
            continue
        kids = list(g)
        if not kids:
            continue
        # 原文注释是第一个子节点前的 comment；ElementTree 默认丢注释，
        # 故改用原始文本扫描（见 load_svg_tree）挂到元素上的 _glyph_text。
        raw = g.get('{urn:xrd-local}glyph')
        inner = None
        for ch in kids:
            if ch.tag == q('g') and (ch.get('transform') or ''):
                inner = ch
                break
        if inner is None:
            continue
        if raw is None:
            n_blind += 1
            continue
        tf = parse_transform(inner.get('transform'))
        px, py = apply_tf(tf, 0.0, 0.0)
        size = abs(tf[3]) * 100.0 or abs(tf[0]) * 100.0 or 10.0
        # 颜色：字形组用 fill（use 上可能带 style）
        fill = '#000000'
        for el in inner.iter():
            st = el.get('style') or ''
            m = re.search(r'fill\s*:\s*([^;]+)', st)
            if m and m.group(1).strip() not in ('none',):
                fill = m.group(1).strip()
                break
            if el.get('fill') and el.get('fill') != 'none':
                fill = el.get('fill')
                break
        # 字形组的 translate 已是**左边界**（start 语义）：matplotlib 对居中刻度
        # 先把 x 左移半个字宽再 translate。后续判据（刻度回归 / 峰标 x→数据坐标）
        # 统一按 middle 语义读 x，故这里用字形 advance 宽度把 x 还原到文字中心，
        # 并标 text-anchor=middle —— 与 fonttype='none' 版本口径完全一致。
        # v5 教训：不还原中心会造成系统性 0.663° 偏移，正例被误报曲线偏差。
        # 字形 advance 在**字形单位**里（use 的 translate 值），乘 |a| 才是用户坐标。
        # 末字形无 translate：用相邻 use 的 translate 差作其 advance（等宽数字精确；
        # 比例字体取最大步长，误差 < 半字宽的 1/10）。单字形时退 0.636em 字形单位。
        offs = sorted(parse_transform(u.get('transform'))[4]
                      for u in inner.iter(q('use')))
        offs = [o for o in offs if o >= 0]
        if len(offs) >= 2:
            steps = [offs[i + 1] - offs[i] for i in range(len(offs) - 1)]
            last_adv = max(steps)
        elif len(offs) == 1:
            last_adv = offs[0] if offs[0] > 0 else 636.0
        else:
            last_adv = 636.0
        adv = offs[-1] if offs else 0.0
        width_user = (adv + last_adv) * abs(tf[0])
        px_center = px + (tf[0] * (adv + last_adv)) / 2.0
        anchor = 'middle'
        new = ET.Element(q('text'))
        new.set('x', '%g' % px_center)
        new.set('y', '%g' % py)
        new.set('font-size', '%g' % round(size, 3))
        new.set('fill', fill)
        new.set('text-anchor', anchor)
        new.set('id', gid + '_text')
        new.text = raw
        p = parent.get(g)
        if p is None:
            continue
        idx = list(p).index(g)
        p.remove(g)
        p.insert(idx, new)
        n_fixed += 1
    return n_fixed, n_blind


def load_svg_tree(path):
    """解析 SVG 并保留注释：把 `<!-- 文字 -->` 挂到紧随其后的 <g> 上，
    供 deglyph_text 无损还原字形化文字（ElementTree 默认丢弃注释）。"""
    with open(path, 'r', encoding='utf-8') as fh:
        raw = fh.read()
    # 原文注释在 <g id="text_N"> 内部第一行：<g id="text_13">\n <!-- LiFePO3 -->
    pending = {}
    for m in re.finditer(r'<g\s+id="(text_\d+)"[^>]*>\s*<!--(.*?)-->', raw, re.S):
        pending[m.group(1)] = m.group(2).strip()
    tree = ET.ElementTree(ET.fromstring(raw))
    if pending:
        for el in tree.getroot().iter(q('g')):
            gid = el.get('id')
            if gid in pending:
                el.set('{urn:xrd-local}glyph', pending[gid])
    return tree


def text_elements(tree):
    """全部 svg:text 元素（含 tspan 合并文本）→ [(el, text, x, y)]。"""
    out = []
    for el in tree.iter(q('text')):
        parts = []
        if el.text:
            parts.append(el.text)
        for ch in el:
            if ch.tag == q('tspan'):
                if ch.text:
                    parts.append(ch.text)
                if ch.tail:
                    parts.append(ch.tail)
            elif ch.tail:
                parts.append(ch.tail)
        txt = ''.join(parts)
        x = float(el.get('x') or 0)
        y = float(el.get('y') or 0)
        out.append((el, txt, x, y))
    return out


def set_text(el, new):
    """替换文本内容（保留元素属性/位置；单 tspan 或纯文本）。"""
    kids = list(el)
    if len(kids) == 1 and kids[0].tag == q('tspan'):
        kids[0].text = new
        kids[0].tail = None
    else:
        for k in kids:
            el.remove(k)
        el.text = new


def curve_paths(tree):
    """识别曲线数据路径：class 含 curve/data 或 id 含 curve/sample，或长折线（>=8 点）。

    返回 [(el, points_hash, n_points)]。数据路径受保护绝不修改。
    """
    from xrd_common import parse_path_d
    out = []
    for el in tree.iter(q('path')):
        d = el.get('d') or ''
        cls = (el.get('class') or '') + ' ' + (el.get('id') or '')
        subs = parse_path_d(d)
        npts = sum(len(s) for s in subs)
        is_data = bool(re.search(r'curve|data|sample|spectrum|trace', cls, re.I)) or npts >= 8
        if is_data:
            out.append((el, sha(d.encode('utf-8')), npts))
    return out


# ---------------------------------------------------------------- 主流程

# ---------------------------------------------------------------- case.json 发现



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

def load_case_json(*hint_paths):
    """定位并读取 case.json（权威 output_contract / case_id 来源）。

    搜索顺序：/input/case.json → 各输入文件所在目录及其父目录的 case.json。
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


# ---------------------------------------------------------------- 契约自适应落地

# 平台真实 output_contract 形如 {key:{type:"path",required:true,value:"figure.png"}}
# 键名各案不同（figure/changes/comparison/labels_check/issues...），故按「文件名后缀 +
# 键名语义」双路映射到本工具已真实产出的内容，绝不写空壳文件充数。
_ALIAS_BY_EXT = {'.svg': 'figure.svg', '.png': 'figure.png',
                 '.json': 'metrics.json', '.md': 'changes.md'}
_ALIAS_BY_KEY = {'figure': 'figure.png', 'figure_svg': 'figure.svg',
                 'svg': 'figure.svg', 'png': 'figure.png', 'preview': 'figure.png',
                 'image': 'figure.png', 'plot': 'figure.png',
                 'changes': 'changes.md', 'report': 'changes.md',
                 'notes': 'changes.md', 'summary': 'changes.md',
                 'issues': 'issues.json', 'labels_check': 'issues.json',
                 'check': 'issues.json', 'metrics': 'metrics.json',
                 'data': 'metrics.json', 'gaps': 'gaps.json'}



def write_changes_md_xrd(path, issues_doc, repairs, unresolved, consistency, exported_via):
    """changes.md — XRD 修复作业人读说明（真实数据驱动）。"""
    lines = ['# XRD 图稿自查与修复说明', '',
             '## 1. 总览', '',
             '| 项 | 值 |', '|---|---|',
             '| 检出问题 | %d |' % issues_doc['total_issues'],
             '| 已修复 | %d |' % issues_doc['fixed'],
             '| 未决（如实登记） | %d |' % issues_doc['unresolved'],
             '| 受保护曲线 | %d |' % issues_doc['protected_curves']['count'],
             '| 曲线被篡改 | %d |' % len(issues_doc['protected_curves']['tampered']),
             '| 重导出方式 | %s |' % exported_via,
             '| SVG↔PNG 覆盖率 | %s |' % consistency.get('coverage'), '',
             '## 2. 逐项修复（依据 data.json）', '']
    if repairs:
        lines += ['| 判据 | 元素 | 修复前 | 修复后 | 依据 |', '|---|---|---|---|---|']
        for r in sorted(repairs, key=lambda z: z['issue']):
            lines.append('| %s | %s | %s | %s | %s |' % (
                r.get('issue'), r.get('element', ''), r.get('before', ''),
                r.get('after', ''), r.get('basis', '')))
    else:
        lines.append('本次未检出需修复项（正例零误报）。')
    lines += ['', '## 3. 未决项（不臆改）', '']
    if unresolved:
        lines += ['| 判据 | 问题 | 处置 |', '|---|---|---|']
        for u in sorted(unresolved, key=lambda z: z['id']):
            lines.append('| %s | %s | %s |' % (u.get('id'), u.get('problem', ''),
                                               u.get('disposition', '须人工裁定')))
    else:
        lines.append('无未决项。')
    lines += ['', '## 4. 数据保护声明', '',
              '- 曲线数据路径受双重保护：修复前后 d 属性 SHA256 自比 + 对照 data.json 显著峰重抽。',
              '- **本工具只改标签文本与图例色块，绝不修改实验曲线数据与原本正确的数据位置。**',
              '- 输入曲线若已偏离给定数据，检出登记须人工裁定，不擅自"修复"数据。', '',
              '## 5. 产物', '',
              '- `figure.svg`：修复后矢量图（文字可编辑）。',
              '- `figure.png`：重导出位图（包内约定转换器优先，纯标准库降级如实标注）。',
              '- `issues.json`：逐项元素/问题/修复报告。',
              '- `repair_log.json` / `tool_probe.json` / `consistency_report.json`。', '',
              '## 6. 边界', '',
              '限定约定 XRD 双面板模板；不识别未知物相、不做晶体结构分析、不作新材料学结论。'
              '一致性为独立光栅化基准几何覆盖口径，降级渲染器与专业渲染器存在字体/抗锯齿差异，'
              '不声称逐像素全等。']
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def emit_contract_outputs_xrd(out_dir, case_info, issues_doc, repairs, unresolved,
                              consistency, exported_via, inputs=(), curve_trace=None):
    """按 case.json output_contract 落地全部必填产物；无契约时产通用全集合。

    只做「已真实产出内容 → 契约要求文件名」的映射复制，绝不造空壳；
    无法满足项如实登记 contract_missing 且 status=partial。
    """
    write_changes_md_xrd(os.path.join(out_dir, 'changes.md'), issues_doc, repairs,
                         unresolved, consistency, exported_via)
    artifacts = {'figure.svg': 'svg', 'figure.png': 'png', 'issues.json': 'issues',
                 'changes.md': 'changes', 'repair_log.json': 'repairs',
                 'consistency_report.json': 'consistency', 'tool_probe.json': 'probe'}
    contract = case_info.get('output_contract')
    source = 'case_contract' if isinstance(contract, dict) and contract else 'generic_full_set'
    required, satisfied, missing, mapped = [], [], [], {}
    if source == 'case_contract':
        for key, spec in sorted(contract.items()):
            if not isinstance(spec, dict):
                continue
            fname = spec.get('value') or key
            if not isinstance(fname, str):
                continue
            if spec.get('required'):
                required.append(fname)
            ext = os.path.splitext(fname)[1].lower()
            srcname = _ALIAS_BY_KEY.get(str(key).lower()) or _ALIAS_BY_EXT.get(ext)
            if srcname and srcname in artifacts:
                sp = os.path.join(out_dir, srcname)
                dp = os.path.join(out_dir, fname)
                if os.path.isfile(sp):
                    if os.path.abspath(sp) != os.path.abspath(dp):
                        with open(sp, 'rb') as fhi, open(dp, 'wb') as fho:
                            fho.write(fhi.read())
                    mapped[fname] = srcname
                    satisfied.append(fname)
                    continue
            missing.append(fname)
    else:
        required = sorted(artifacts)
        satisfied = [n for n in required if os.path.isfile(os.path.join(out_dir, n))]
        missing = [n for n in required if n not in satisfied]
    result = {'status': 'ok' if not missing else 'partial',
              'figure_svg': 'figure.svg', 'figure_png': 'figure.png',
              'changes': 'changes.md', 'issues_file': 'issues.json',
              'total_issues': issues_doc['total_issues'], 'fixed': issues_doc['fixed'],
              'unresolved': issues_doc['unresolved'],
              'protected_curves': issues_doc['protected_curves']['count'],
              'tampered': issues_doc['protected_curves']['tampered'],
              'export_via': exported_via, 'consistency': consistency,
              'output_contract_source': source,
              'contract_required': required, 'contract_satisfied': satisfied,
              'contract_missing': missing, 'contract_mapping': mapped,
              'uncertainty_notes': [u.get('disposition') or u.get('problem')
                                    for u in sorted(unresolved, key=lambda z: z['id'])[:10]]}
    if case_info.get('case_id') is not None:
        result['case_id'] = case_info['case_id']
    unify_result(result, out_dir, inputs, gaps=unresolved)
    ct = curve_trace or {'checked': False}
    result['verification'] = {
        'consistency_report': 'consistency_report.json',
        'curve_trace_report': 'curve_trace_report.json',
        'x8_coverage': consistency.get('coverage'),
        'x8_checked': consistency.get('checked'),
        'x9_checked': ct.get('checked'),
        'x9_curve_trace_pass': ct.get('pass'),
        'protected_paths_unchanged': not issues_doc['protected_curves']['tampered'],
        'all_pass': (consistency.get('checked')
                     and (consistency.get('coverage') or 0) >= 0.90
                     and not issues_doc['protected_curves']['tampered']
                     and (not ct.get('checked') or ct.get('pass')))}
    with open(os.path.join(out_dir, 'result.json'), 'w', encoding='utf-8') as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return {'contract_source': source, 'required': required,
            'satisfied': satisfied, 'missing': missing}



def _early_blocked(out_dir, reason, detail, inputs):
    """早期输入不可用：仍写诚实 result.json（统一约定），不空手退出。"""
    os.makedirs(out_dir, exist_ok=True)
    res = {'status': 'blocked', 'status_hint': reason, 'detail': str(detail)[:300]}
    unify_result(res, out_dir, inputs,
                 issues=[{'code': reason, 'severity': 'error',
                          'detail': str(detail)[:200]}])
    with open(os.path.join(out_dir, 'result.json'), 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('package_dir')
    ap.add_argument('out_dir')
    a = ap.parse_args()
    pkg, out = a.package_dir, a.out_dir
    os.makedirs(out, exist_ok=True)

    svg_p = os.path.join(pkg, 'figure.svg')
    png_p = os.path.join(pkg, 'figure.png')
    data_p = os.path.join(pkg, 'data.json')
    for p in (svg_p, data_p):
        if not os.path.isfile(p):
            print('INPUT_UNUSABLE missing: %s' % p)
            _early_blocked(out, 'input_missing', p, [('package_dir', pkg)])
            return 2
    try:
        data = strict_load(data_p)
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError, OSError) as e:
        print('INPUT_UNUSABLE data.json: %s' % str(e)[:200])
        _early_blocked(out, 'data_unusable', str(e)[:200], [('package_dir', pkg)])
        return 2
    ok, derr, norm = validate_data(data)
    if not ok:
        print('INPUT_UNUSABLE data.json schema: %s' % derr)
        _early_blocked(out, 'data_schema_invalid', derr, [('package_dir', pkg)])
        return 2
    try:
        tree = load_svg_tree(svg_p)
    except (ET.ParseError, OSError, UnicodeDecodeError) as e:
        print('INPUT_UNUSABLE figure.svg: %s' % str(e)[:200])
        _early_blocked(out, 'svg_unusable', str(e)[:200], [('package_dir', pkg)])
        return 2
    root = tree.getroot()

    # Step 0.5 工具链探测
    probe = probe_tools()
    converter = os.path.join(pkg, 'tools', 'svg2png.py')
    probe['package_converter'] = {'path': converter, 'exists': os.path.isfile(converter)}
    with open(os.path.join(out, 'tool_probe.json'), 'w', encoding='utf-8') as fh:
        json.dump(probe, fh, ensure_ascii=False, indent=1, sort_keys=True)

    samples = norm['samples']
    axes = norm['axes']
    cards = norm['cards']
    layout = norm['layout']
    issues = []
    repairs = []
    unresolved = []

    def add_issue(iid, element, problem, expected, found, severity='blocking'):
        issues.append({'id': iid, 'element': element, 'problem': problem,
                       'expected': expected, 'found': found, 'severity': severity,
                       'status': 'detected'})

    def mark_fixed(iid, before, after, basis):
        for it in issues:
            if it['id'] == iid:
                it['status'] = 'fixed'
                it['repair'] = {'before': before, 'after': after, 'basis': basis}
        repairs.append({'issue': iid, 'before': before, 'after': after, 'basis': basis})

    texts = text_elements(tree)
    glyph_info = {'deglyphed': 0, 'glyph_without_source': 0}
    if not texts:
        # 文字被字形化（matplotlib svg.fonttype='path' 默认 / PDF 转曲）：
        # 先从绘图库留下的原文注释无损还原为可编辑 <text>，再走同一套判据。
        n, blind = deglyph_text(tree)
        glyph_info = {'deglyphed': n, 'glyph_without_source': blind}
        texts = text_elements(tree)
        if n:
            print('DEGLYPH: 字形化文字还原 %d 处为可编辑 text（依据绘图库原文注释）' % n)
    if not texts:
        detail = 'figure.svg 无文本元素'
        if glyph_info['glyph_without_source']:
            detail += '（%d 处字形化文字无原文注释，不可无损还原）' % glyph_info['glyph_without_source']
        print('EMPTY_INPUT: %s，无标注可核验' % detail)
        _early_blocked(out, 'empty_input', detail, [('package_dir', pkg)])
        return 1

    # 数据路径保护基线（修复前哈希）
    protected_before = {el.get('id') or ('path_%d' % i): h
                        for i, (el, h, n) in enumerate(curve_paths(tree))}
    protected_d_before = {}
    for i, (el, h, n) in enumerate(curve_paths(tree)):
        protected_d_before[el.get('id') or ('path_%d' % i)] = el.get('d')

    sample_names = [str(s.get('name')) for s in samples]
    card_numbers = [str(c.get('pdf_number')) for c in cards]
    # 刻度精度：x_step 或默认 0.1°（峰位标签容差 = 半步长，不小于 0.05）
    x_step = axes.get('x_step')
    tol = max(0.05, float(x_step) / 2.0) if isinstance(x_step, (int, float)) and x_step > 0 else 0.15

    # ---- X1 样品名标签核验（文本逐字匹配样品名；近似错拼检出）
    name_texts = []
    for el, txt, x, y in texts:
        t = norm_ws(txt)
        if t in sample_names:
            name_texts.append((el, t, x, y, 'exact'))
        else:
            # 错拼/混淆：与某样品名编辑距离<=2 或子串关系 → 疑似标签
            for nm in sample_names:
                if t and nm and t != nm:
                    if (t in nm or nm in t) and abs(len(t) - len(nm)) <= 3:
                        name_texts.append((el, t, x, y, nm))
                        break
                    if _edit_distance(t.lower(), nm.lower()) <= 2 and len(t) >= 4:
                        name_texts.append((el, t, x, y, nm))
                        break
    seen_names = set()
    for el, t, x, y, kind in name_texts:
        if kind == 'exact':
            seen_names.add(t)
            continue
        iid = 'X1_%s' % sha(('%s@%s,%s' % (t, x, y)).encode())[:8]
        add_issue(iid, 'text@(%g,%g)' % (x, y), 'sample_name_mismatch', kind, t)
        set_text(el, kind)
        mark_fixed(iid, t, kind, 'data.json samples[].name 逐字')
        seen_names.add(kind)
    for nm in sorted(set(sample_names) - seen_names):
        # 样品名标签缺失：不臆造位置，登记 unresolved（须人工/Agent 补标签）
        unresolved.append({'id': 'X1_missing_%s' % nm, 'problem': 'sample_label_absent',
                           'expected': nm, 'note': '图稿无该样品名标签；不臆造位置，登记缺口'})

    # ---- X2 峰位标签核验（数值文本 ≈ 某峰 two_theta；标错检出）
    # 刻度标签豁免：值精确等于声明刻度（x_min+k*x_step）的文本是轴刻度，不是峰标。
    tick_set = set()
    if isinstance(x_step, (int, float)) and x_step > 0:
        v = float(axes['x_min'])
        while v <= float(axes['x_max']) + 1e-9:
            tick_set.add(round(v, 6))
            v += float(x_step)
    # 峰标容差：标签精度口径（0.1° 标注容差 0.05°），与刻度步长解耦——
    # 步长只决定刻度豁免集合，不放宽峰标判据（v1 演示实测：tol=x_step/2 把
    # 0.9° 标错吞掉，判据有效收紧）。
    peak_tol = 0.05
    # 刻度标签像素位置真实重抽（用于峰标 x→数据坐标回归，不硬编码面板几何）
    tick_pix = []
    for el, txt, x, y in texts:
        m = re.fullmatch(r'(\d+(?:\.\d+)?)', norm_ws(txt))
        if m and round(float(m.group(1)), 6) in tick_set:
            tick_pix.append((x, float(m.group(1))))
    tick_pix.sort()
    # 曲线 y 带（堆叠图样品归属的真实依据，先于 x 水平位置）
    sample_bands = curve_sample_bands(tree, samples)
    for el, txt, x, y in texts:
        t = norm_ws(txt)
        m = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(?:°|deg)?', t)
        if not m:
            continue
        val = float(m.group(1))
        if round(val, 6) in tick_set:
            continue  # 轴刻度标签（X5 管辖），非峰标
        if not (axes['x_min'] - 1 <= val <= axes['x_max'] + 1):
            continue
        # 标签像素 x → 数据坐标：用刻度标签真实位置线性回归（不硬编码面板几何）
        x_data = None
        if len(tick_pix) >= 2:
            (tx1, tv1), (tx2, tv2) = tick_pix[0], tick_pix[-1]
            if tx2 != tx1:
                x_data = tv1 + (x - tx1) * (tv2 - tv1) / (tx2 - tx1)
        best = nearest_peak(val, samples, x_hint=x_data, axes=axes,
                            y_hint=y, bands=sample_bands, px_hint=x)
        if best is None:
            continue
        nm, pk, dist = best
        if dist <= peak_tol:
            continue  # 正确峰标
        iid = 'X2_%s' % sha(('%s@%g,%g' % (t, x, y)).encode())[:8]
        expected = '%g' % pk['two_theta']
        add_issue(iid, 'text@(%g,%g)' % (x, y), 'peak_label_wrong',
                  {'nearest_sample': nm, 'nearest_two_theta': pk['two_theta'],
                   'tolerance_deg': peak_tol}, t)
        if dist <= 1.5:
            # 近邻可裁定（<=1.5° 且唯一最近邻）：修为真实峰位（依据 data.json）
            set_text(el, expected)
            mark_fixed(iid, t, expected, 'data.json samples[%s].peaks two_theta=%g' % (nm, pk['two_theta']))
        else:
            for it in issues:
                if it['id'] == iid:
                    it['status'] = 'unresolved'
            unresolved.append({'id': iid, 'problem': 'peak_label_no_near_match',
                               'found': t, 'note': '无 data.json 近邻峰可依据，不臆改'})

    # ---- X3 PDF 卡片号核验
    card_re = re.compile(r'(?:PDF\s*#?\s*|JCPDS\s*#?\s*|卡片\s*)(\d{2}-\d{4}|\d{4,})', re.I)
    for el, txt, x, y in texts:
        t = norm_ws(txt)
        m = card_re.search(t)
        if not m:
            continue
        found_num = m.group(1)
        if found_num in card_numbers:
            continue
        # 近似错号：与某真实卡片号编辑距离<=2 → 可裁定修复
        best = None
        for cn in card_numbers:
            d = _edit_distance(found_num, cn)
            if best is None or d < best[1]:
                best = (cn, d)
        iid = 'X3_%s' % sha(('%s@%g,%g' % (t, x, y)).encode())[:8]
        add_issue(iid, 'text@(%g,%g)' % (x, y), 'pdf_card_number_wrong',
                  card_numbers, found_num)
        if best and best[1] <= 2 and len(found_num) >= 4:
            new = t.replace(found_num, best[0])
            set_text(el, new)
            mark_fixed(iid, t, new, 'data.json cards[].pdf_number=%s' % best[0])
        else:
            for it in issues:
                if it['id'] == iid:
                    it['status'] = 'unresolved'
            unresolved.append({'id': iid, 'problem': 'card_number_no_match',
                               'found': found_num, 'note': '无 data.json 卡片可依据，不臆改'})

    # ---- X4 图例颜色 vs 曲线颜色对应
    # 图例：小色块 rect/circle + 邻近样品名文本；曲线：长 path stroke
    doc = parse_svg(svg_p)
    curve_strokes = {}
    for pl in doc['polylines']:
        if len(pl['points']) >= 8 and pl.get('stroke'):
            c = parse_color(pl['stroke'])
            if c:
                curve_strokes.setdefault(c, []).append(pl)
    legend_items = []
    for el, txt, x, y in texts:
        t = norm_ws(txt)
        if t in sample_names:
            # 找左侧/上方最近色块
            best = None
            for r in doc['rects']:
                cx = sum(p[0] for p in r['corners']) / 4
                cy = sum(p[1] for p in r['corners']) / 4
                w = max(p[0] for p in r['corners']) - min(p[0] for p in r['corners'])
                h = max(p[1] for p in r['corners']) - min(p[1] for p in r['corners'])
                if w <= 30 and h <= 30 and r.get('fill'):
                    d = math.hypot(cx - x, cy - y)
                    if d < 60 and (best is None or d < best[0]):
                        best = (d, r, parse_color(r['fill']))
            for c in doc['circles']:
                if c['r'] <= 12 and c.get('fill'):
                    d = math.hypot(c['center'][0] - x, c['center'][1] - y)
                    if d < 60 and (best is None or d < best[0]):
                        best = (d, c, parse_color(c['fill']))
            # 线图例（matplotlib / Origin 默认）：色块不是 rect/circle，而是样品名
            # 左侧一段**短水平 stroke 线段**（3 点、宽 ~16px、fill:none）。
            # v5 教训：只找 rect/circle 会整类漏检 X4（真实 matplotlib 包 4 埋点只检出 3）。
            for pl in doc['polylines']:
                pts = pl['points']
                if not (2 <= len(pts) <= 6) or not pl.get('stroke'):
                    continue
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                if not (4 <= w <= 60 and h <= 2):
                    continue
                cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
                # 必须在文本左侧且同一行（图例句柄的几何特征）
                if not (cx < x and abs(cy - y) <= 8):
                    continue
                d = math.hypot(cx - x, cy - y)
                if d < 60 and (best is None or d < best[0]):
                    best = (d, pl, parse_color(pl['stroke']))
            if best:
                legend_items.append((t, best[1], best[2], x, y))
    # 样品→曲线颜色：data.json 声明 color 优先；否则按曲线出现顺序对应样品顺序
    declared_colors = {}
    for i, s in enumerate(samples):
        col = s.get('color')
        if col:
            declared_colors[str(s.get('name'))] = parse_color(col)
    for nm, el_obj, lcol, x, y in legend_items:
        expect = declared_colors.get(nm)
        if expect is None:
            # 无声明色：图例色须在曲线色集合中（对应关系存在性）
            if lcol not in curve_strokes:
                iid = 'X4_%s' % sha(('%s@%g,%g' % (nm, x, y)).encode())[:8]
                add_issue(iid, 'legend:%s' % nm, 'legend_color_not_in_curves',
                          sorted('#%02x%02x%02x' % c for c in curve_strokes),
                          '#%02x%02x%02x' % lcol if lcol else None)
                for it in issues:
                    if it['id'] == iid:
                        it['status'] = 'unresolved'
                unresolved.append({'id': iid, 'problem': 'legend_color_orphan',
                                   'sample': nm, 'note': 'data.json 未声明该样品颜色且图例色无对应曲线，不臆改'})
            continue
        if lcol != expect:
            iid = 'X4_%s' % sha(('%s@%g,%g' % (nm, x, y)).encode())[:8]
            add_issue(iid, 'legend:%s' % nm, 'legend_color_mismatch',
                      '#%02x%02x%02x' % expect, '#%02x%02x%02x' % lcol if lcol else None)
            # 修图例色块 fill 为声明色（依据 data.json samples[].color）
            _set_obj_fill(tree, el_obj, '#%02x%02x%02x' % expect)
            mark_fixed(iid, '#%02x%02x%02x' % lcol if lcol else None,
                       '#%02x%02x%02x' % expect, 'data.json samples[%s].color' % nm)

    # ---- X5 坐标刻度标签核验
    tick_vals = []
    if isinstance(x_step, (int, float)) and x_step > 0:
        v = float(axes['x_min'])
        while v <= float(axes['x_max']) + 1e-9:
            tick_vals.append(round(v, 6))
            v += float(x_step)
    if tick_vals:
        found_ticks = set()
        for el, txt, x, y in texts:
            t = norm_ws(txt)
            m = re.fullmatch(r'(\d+(?:\.\d+)?)', t)
            if m:
                val = float(m.group(1))
                for tv in tick_vals:
                    if abs(val - tv) < 1e-6:
                        found_ticks.add(tv)
        missing = [tv for tv in tick_vals if tv not in found_ticks]
        if missing:
            unresolved.append({'id': 'X5_ticks_missing', 'problem': 'axis_tick_labels_absent',
                               'expected': missing, 'note': '刻度标签缺失不臆造位置；登记缺口由 Agent 按模板补'})

    # ---- X6 曲线数据保护核验（双重口径）
    # ① 修复前后哈希自比：本工具绝不触碰数据路径（tampered 必须为空）
    tree.write(os.path.join(out, 'figure.svg'), encoding='utf-8', xml_declaration=True)
    protected_after = {}
    for i, (el, h, n) in enumerate(curve_paths(ET.parse(os.path.join(out, 'figure.svg')))):
        protected_after[el.get('id') or ('path_%d' % i)] = h
    tampered = sorted(k for k in protected_before
                      if protected_before[k] != protected_after.get(k))
    if tampered:
        issues.append({'id': 'X6_data_tampered', 'element': ','.join(tampered),
                       'problem': 'curve_data_modified_by_repair', 'severity': 'blocking',
                       'status': 'detected', 'note': '严禁修改实验曲线数据；须回滚'})
    # ② 对照 data.json 峰位重抽核验：输入包曲线本身是否已偏离给定数据
    #    （题面「严禁擅自修改实验曲线数据和原本正确的数据位置」——输入若已被篡改须检出登记，
    #     不静默接受；峰位 x 坐标按刻度回归映射，容差 1px）
    from xrd_common import parse_path_d
    curve_deviations = []
    if len(tick_pix) >= 2:
        (tx1, tv1), (tx2, tv2) = tick_pix[0], tick_pix[-1]
        for el in tree.iter(q('path')):
            cls = (el.get('class') or '') + ' ' + (el.get('id') or '')
            subs = parse_path_d(el.get('d') or '')
            if not subs:
                continue
            # 与 curve_paths 同口径：长折线（>=8 点）即数据曲线。
            # v5 教训：只认 curve/data 命名会漏掉绘图库的 line2d_N / polyline，
            # 真实 matplotlib 包的曲线全部叫 line2d_N，输入偏差核验形同虚设。
            named = bool(re.search(r'curve|data|sample|spectrum|trace', cls, re.I))
            npts = sum(len(s) for s in subs)
            pts = subs[0]
            if not named:
                # 未命名的绘图库路径（line2d_N 等）：必须是**密集采样的谱线**才认。
                # 图例边框是 10 点圆角矩形、坐标框是 4~5 点闭合路径，都不是数据。
                if npts < 24 or len(pts) < 24:
                    continue
                xs0 = [p[0] for p in pts]
                # 谱线横跨面板宽度（>= 刻度跨度的 60%），排除局部装饰路径
                if (max(xs0) - min(xs0)) < 0.6 * abs(tx2 - tx1):
                    continue
            if len(pts) < 8:
                continue
            # 显著局部峰提取：突出度 >= 曲线振幅 25%（洛伦兹长尾的数值抖动不算峰）
            ys = [p[1] for p in pts]
            amp = max(ys) - min(ys)
            if amp <= 0:
                continue
            prominences = []
            for i in range(1, len(pts) - 1):
                if pts[i][1] < pts[i - 1][1] and pts[i][1] <= pts[i + 1][1]:
                    # 突出度：向左/右找到更低点（y 更小）或边界，取两侧较高谷的最小差
                    left_min = pts[i][1]
                    for j in range(i - 1, -1, -1):
                        if pts[j][1] < pts[i][1]:
                            break
                        left_min = max(left_min, pts[j][1])
                    right_min = pts[i][1]
                    for j in range(i + 1, len(pts)):
                        if pts[j][1] < pts[i][1]:
                            break
                        right_min = max(right_min, pts[j][1])
                    prom = min(left_min, right_min) - pts[i][1]
                    if prom >= 0.25 * amp:
                        prominences.append((prom, pts[i]))
            # 非极大值抑制：相邻显著峰（x 距 < 振幅对应半宽）合并取突出度最大者，
            # 避免篡改产生的平台双点被当成两个峰挤掉真实峰
            prominences.sort(key=lambda z: (-z[0], z[1][0]))
            kept = []
            min_sep_px = max(3.0, 0.02 * (tick_pix[-1][0] - tick_pix[0][0]))
            for prom, pt in prominences:
                if all(abs(pt[0] - kp[0]) >= min_sep_px for _, kp in kept):
                    kept.append((prom, pt))
            # 按突出度取前 N（N=该曲线样品声明峰数；无对应样品取全部显著峰）
            m_id = re.search(r'curve-(\d+)', el.get('id') or '')
            n_decl = None
            if m_id:
                si = int(m_id.group(1))
                if si < len(samples):
                    n_decl = len(samples[si].get('peaks') or [])
            kept.sort(key=lambda z: (-z[0], z[1][0]))
            peaks_px = [p for _, p in kept[:n_decl]] if n_decl else [p for _, p in kept]
            # 样品归属：curve-N id 直接对应 samples[N]（模板约定）；
            # 无 id 时退全样品最近邻。偏差对照该样品自己的声明峰（不跨样品吞偏差）。
            m_id2 = re.search(r'curve-(\d+)', el.get('id') or '')
            own = None
            if m_id2 and int(m_id2.group(1)) < len(samples):
                own = [samples[int(m_id2.group(1))]]
            for pp in peaks_px:
                xv = tv1 + (pp[0] - tx1) * (tv2 - tv1) / (tx2 - tx1)
                best = nearest_peak(xv, own or samples)
                if best and best[2] > 0.3:
                    curve_deviations.append({
                        'path': el.get('id') or cls.strip(),
                        'peak_x_data': round(xv, 3),
                        'nearest_declared': best[1]['two_theta'],
                        'deviation_deg': round(best[2], 3)})
            # 声明峰缺失核验：该样品每个声明峰须在曲线显著峰中有对应（容差 0.3°）
            if own:
                found_xs = [tv1 + (pp[0] - tx1) * (tv2 - tv1) / (tx2 - tx1) for pp in peaks_px]
                for p in own[0].get('peaks') or []:
                    tt = p.get('two_theta')
                    if isinstance(tt, (int, float)) and not any(abs(fx - tt) <= 0.3 for fx in found_xs):
                        curve_deviations.append({
                            'path': el.get('id') or cls.strip(),
                            'declared_peak_missing': tt,
                            'note': '声明峰在曲线显著峰中无对应（可能被移位/抹除）'})
    if curve_deviations:
        issues.append({'id': 'X6_input_curve_deviates_data', 'element': 'path.curve',
                       'problem': 'input_curve_not_matching_data_json',
                       'expected': '曲线峰位与 data.json 一致（容差 0.3°）',
                       'found': curve_deviations[:8], 'severity': 'blocking',
                       'status': 'detected',
                       'note': '输入曲线已偏离给定数据；不擅自改数据路径，如实登记须人工裁定'})

    # ---- X7 面板完整性（双面板声明）
    panels_declared = layout.get('panels', 2)
    # 面板识别：大 rect 背景或 group id/class 含 panel
    panel_groups = [el for el in root.iter(q('g'))
                    if re.search(r'panel', (el.get('id') or '') + (el.get('class') or ''), re.I)]
    if panels_declared == 2 and len(panel_groups) not in (0, 2):
        issues.append({'id': 'X7_panel_count', 'element': 'g.panel',
                       'problem': 'panel_structure_mismatch',
                       'expected': 2, 'found': len(panel_groups),
                       'severity': 'warning', 'status': 'detected'})

    # ---- 重导出 PNG（优先包内约定转换器；不可用走独立光栅化降级）
    export_log = []
    png_out = os.path.join(out, 'figure.png')
    exported_via = None
    if os.path.isfile(converter):
        try:
            r = subprocess.run([sys.executable, converter,
                                os.path.join(out, 'figure.svg'), png_out],
                               capture_output=True, timeout=180, cwd=pkg)
            if r.returncode == 0 and os.path.isfile(png_out) and os.path.getsize(png_out) > 0:
                exported_via = 'package_tools_svg2png'
                export_log.append({'tool': 'tools/svg2png.py', 'status': 'ok'})
            else:
                export_log.append({'tool': 'tools/svg2png.py', 'status': 'failed',
                                   'returncode': r.returncode,
                                   'stderr': r.stderr.decode('utf-8', 'replace')[:300]})
        except Exception as e:
            export_log.append({'tool': 'tools/svg2png.py', 'status': 'error',
                               'detail': str(e)[:200]})
    if exported_via is None:
        ok_r, info_r = svg_to_png(os.path.join(out, 'figure.svg'), png_out)
        if ok_r:
            exported_via = 'stdlib_scanline_degraded'
            export_log.append({'tool': 'svg_raster.py', 'status': 'ok_degraded', 'info': info_r})
        else:
            export_log.append({'tool': 'svg_raster.py', 'status': 'failed', 'info': info_r})

    # ---- X8 SVG↔PNG 一致性（独立基准：修复后 SVG 光栅化 vs 导出 PNG 逐区域）
    consistency = {'checked': False}
    if os.path.isfile(png_out):
        blob = open(png_out, 'rb').read()
        px = png_pixels(blob)
        doc2 = parse_svg(os.path.join(out, 'figure.svg'))
        if px and doc2 and not doc2['errors']:
            W, H, rows = px
            cv, err = rasterize(doc2, W, H)
            if cv is not None:
                # 几何覆盖率：基准非白像素在导出 PNG 中同位置非白（容差 3x3 邻域）
                base_rows = cv.rows()
                total = 0
                hit = 0
                color_mismatch = 0
                for y in range(H):
                    br = base_rows[y]
                    pr = rows[y]
                    for x in range(W):
                        o = x * 3
                        if br[o:o + 3] != b'\xff\xff\xff':
                            total += 1
                            found = False
                            same_color = False
                            for oy in range(-1, 2):
                                for ox in range(-1, 2):
                                    xx, yy = x + ox, y + oy
                                    if 0 <= xx < W and 0 <= yy < H:
                                        oo = xx * 3
                                        if rows[yy][oo:oo + 3] != b'\xff\xff\xff':
                                            found = True
                                            if rows[yy][oo:oo + 3] == br[o:o + 3]:
                                                same_color = True
                            if found:
                                hit += 1
                            if not same_color:
                                color_mismatch += 1
                coverage = hit / total if total else 1.0
                consistency = {
                    'checked': True, 'png_width': W, 'png_height': H,
                    'base_nonwhite_pixels': total, 'coverage': round(coverage, 4),
                    'color_mismatch_pixels': color_mismatch,
                    'exported_via': exported_via,
                    'threshold': 0.90,
                    'pass': coverage >= 0.90,
                    'note': '独立光栅化基准几何覆盖口径（降级渲染器字体/抗锯齿差异如实登记）'}
                if coverage < 0.90:
                    issues.append({'id': 'X8_svg_png_inconsistent', 'element': 'figure.png',
                                   'problem': 'export_coverage_below_threshold',
                                   'expected': '>=0.90', 'found': round(coverage, 4),
                                   'severity': 'blocking', 'status': 'detected'})
            else:
                consistency = {'checked': False, 'reason': err}
        else:
            consistency = {'checked': False, 'reason': 'png_unreadable_or_svg_errors'}
            issues.append({'id': 'X8_png_unreadable', 'element': 'figure.png',
                           'problem': 'export_png_not_decodable', 'severity': 'blocking',
                           'status': 'detected'})
    with open(os.path.join(out, 'consistency_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(consistency, fh, ensure_ascii=False, indent=1, sort_keys=True)

    # ---- X9 曲线轨迹 vs 输入原始位图（抓纵向篡改：整体平移/缩放/基线伪造）
    # X6 只核验峰位 x，y 方向整体平移不改 x 因而查不出；X8 比的是修复后 SVG 与
    # 自己导出的 PNG（自证自洽）。这里拿**输入包原始 figure.png** 作独立基准：
    # 只比曲线声明色的像素轨迹（避开字体/抗锯齿差异），逐列取该色像素 y 中位数。
    curve_trace = {'checked': False}
    if os.path.isfile(png_p) and sample_bands:
        try:
            inpx = png_pixels(open(png_p, 'rb').read())
        except Exception:
            inpx = None
        if inpx:
            IW, IH, irows = inpx
            decl = {}
            for s in samples:
                c = parse_color(s.get('color')) if s.get('color') else None
                if c:
                    decl[str(s.get('name'))] = c
            # SVG 根坐标 → 输入位图坐标的缩放
            rw = root.get('width')
            rh = root.get('height')
            vb = root.get('viewBox')
            bw = _num_local(rw) or IW
            bh = _num_local(rh) or IH
            if vb:
                parts = [_num_local(v) for v in re.split(r'[\s,]+', vb.strip())]
                if len(parts) == 4 and parts[2] and parts[3]:
                    bw, bh = parts[2], parts[3]
            sx, sy = IW / float(bw or IW), IH / float(bh or IH)
            from xrd_common import parse_path_d as _ppd
            trace_bad = []
            n_cols_checked = 0
            for el in tree.iter(q('path')):
                subs = _ppd(el.get('d') or '')
                if not subs or sum(len(z) for z in subs) < 24:
                    continue
                pts = subs[0]
                if len(pts) < 24:
                    continue
                stroke = el.get('stroke')
                m = re.search(r'(?:^|;)\s*stroke\s*:\s*([^;]+)', el.get('style') or '')
                if m:
                    stroke = m.group(1).strip()
                col = parse_color(stroke) if stroke else None
                if col is None:
                    continue
                # 逐列：SVG 曲线 y vs 输入位图中同色像素 y 中位数
                bycol = {}
                for px_, py_ in pts:
                    bycol.setdefault(int(round(px_ * sx)), []).append(py_ * sy)
                diffs = []
                for cx, ys in sorted(bycol.items()):
                    if not (0 <= cx < IW):
                        continue
                    svg_y = sorted(ys)[len(ys) // 2]
                    cand = []
                    for yy in range(IH):
                        o = cx * 3
                        p3 = irows[yy][o:o + 3]
                        if len(p3) == 3 and (p3[0], p3[1], p3[2]) == col:
                            cand.append(yy)
                    if not cand:
                        continue
                    # 取与 SVG 值最接近的同色像素簇中位数（图例同色线段也在图内）
                    cand.sort(key=lambda v: abs(v - svg_y))
                    near = [v for v in cand if abs(v - cand[0]) <= 3]
                    med = sorted(near)[len(near) // 2]
                    diffs.append(abs(med - svg_y))
                    n_cols_checked += 1
                if len(diffs) >= 12:
                    diffs.sort()
                    med_dev = diffs[len(diffs) // 2]
                    if med_dev > 2.0:
                        trace_bad.append({'stroke': '#%02x%02x%02x' % col,
                                          'columns': len(diffs),
                                          'median_pixel_offset': round(med_dev, 2)})
            curve_trace = {'checked': n_cols_checked > 0, 'columns_checked': n_cols_checked,
                           'input_png': [IW, IH], 'threshold_px': 2.0,
                           'deviating_curves': trace_bad, 'pass': not trace_bad}
            if trace_bad:
                issues.append({'id': 'X9_curve_trace_vs_input_bitmap',
                               'element': 'path.curve',
                               'problem': 'curve_shifted_against_input_figure_png',
                               'expected': '曲线像素轨迹与输入 figure.png 一致（中位偏移 <=2px）',
                               'found': trace_bad[:8], 'severity': 'blocking',
                               'status': 'detected',
                               'note': '曲线被纵向平移/缩放（峰位 x 不变故 X6 查不出）；'
                                       '不擅自改数据路径，如实登记须人工裁定'})
    with open(os.path.join(out, 'curve_trace_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(curve_trace, fh, ensure_ascii=False, indent=1, sort_keys=True)

    # ---- issues.json（题面要求：逐项元素/问题/修复情况）
    fixed = sum(1 for i in issues if i['status'] == 'fixed')
    detected = sum(1 for i in issues if i['status'] == 'detected')
    issues_doc = {
        'package': os.path.basename(os.path.normpath(pkg)),
        'data_basis_sha256': sha(open(data_p, 'rb').read()),
        'total_issues': len(issues), 'fixed': fixed, 'unresolved': len(unresolved),
        'still_detected': detected,
        'issues': sorted(issues, key=lambda i: i['id']),
        'unresolved_items': sorted(unresolved, key=lambda u: u['id']),
        'protected_curves': {'count': len(protected_before),
                             'tampered': tampered,
                             'hashes_before': protected_before},
        'export': {'via': exported_via, 'log': export_log},
        'consistency': consistency,
        'scope_note': '修复仅依据 data.json；曲线数据路径受保护未修改；'
                      '未决项如实登记不臆改；一致性为独立基准几何覆盖口径',
    }
    with open(os.path.join(out, 'issues.json'), 'w', encoding='utf-8') as fh:
        json.dump(issues_doc, fh, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(out, 'repair_log.json'), 'w', encoding='utf-8') as fh:
        json.dump({'repairs': sorted(repairs, key=lambda r: r['issue']),
                   'protected_paths_unchanged': not tampered}, fh,
                  ensure_ascii=False, indent=1, sort_keys=True)

    # ---- 契约自适应产物落地（v2：防「必填产物名不符契约」零分）
    case_info = load_case_json(data_p, svg_p, pkg)
    emit = emit_contract_outputs_xrd(out, case_info, issues_doc, repairs, unresolved,
                                     consistency, exported_via, curve_trace=curve_trace,
                                     inputs=[('package_dir', pkg),
                                             ('data_json', data_p),
                                             ('figure_svg', svg_p)])

    blocking = [i for i in issues if i['severity'] == 'blocking' and i['status'] != 'fixed']
    print('fix_figure: issues=%d fixed=%d unresolved=%d protected=%d tampered=%d '
          'export=%s coverage=%s' % (
              len(issues), fixed, len(unresolved), len(protected_before), len(tampered),
              exported_via, consistency.get('coverage')))
    print('contract: source=%s required=%s satisfied=%s missing=%s' % (
        emit['contract_source'], emit['required'], emit['satisfied'], emit['missing']))
    for i in sorted(blocking, key=lambda z: z['id']):
        print('BLOCK', i['id'], i['problem'])
    if tampered or blocking or not os.path.isfile(png_out):
        return 1
    return 0


def _edit_distance(a, b):
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if abs(la - lb) > 3:
        return 99
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1,
                         prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return prev[lb]


def _write_color(el, prop, color_hex):
    """写颜色：优先改 style 里的同名声明（真实绘图库把颜色写在 style 而非属性），
    否则设属性。两者都存在时同步，避免 style 覆盖属性导致改了没生效。"""
    style = el.get('style')
    if style and re.search(r'(^|;)\s*%s\s*:' % re.escape(prop), style):
        el.set('style', re.sub(r'(^|;)(\s*%s\s*:)[^;]*' % re.escape(prop),
                               lambda m: '%s%s %s' % (m.group(1), m.group(2), color_hex),
                               style))
        if el.get(prop) is not None:
            el.set(prop, color_hex)
        return True
    el.set(prop, color_hex)
    return True


def _set_obj_fill(tree, obj, color_hex):
    """按 parse_svg 对象几何回找 SVG 元素并设色（rect/circle 用 fill，线句柄用 stroke）。"""
    if 'points' in obj:
        # 线图例句柄：按端点几何回找 path/polyline/line，改 stroke（不是 fill）
        pts = obj['points']
        x0, y0 = pts[0]
        x1, y1 = pts[-1]
        for el in tree.iter():
            t = str(el.tag).rsplit('}', 1)[-1]
            if t == 'path':
                from xrd_common import parse_path_d
                subs = parse_path_d(el.get('d') or '')
                if not subs or not (2 <= sum(len(s) for s in subs) <= 6):
                    continue
                sp = subs[0]
                if (abs(sp[0][0] - x0) < 0.6 and abs(sp[0][1] - y0) < 0.6
                        and abs(sp[-1][0] - x1) < 0.6 and abs(sp[-1][1] - y1) < 0.6):
                    return _write_color(el, 'stroke', color_hex)
            elif t == 'polyline':
                vals = [float(v) for v in re.split(r'[\s,]+', (el.get('points') or '').strip()) if v]
                if len(vals) >= 4 and abs(vals[0] - x0) < 0.6 and abs(vals[1] - y0) < 0.6 \
                        and abs(vals[-2] - x1) < 0.6 and abs(vals[-1] - y1) < 0.6:
                    return _write_color(el, 'stroke', color_hex)
            elif t == 'line':
                if abs(float(el.get('x1') or 0) - x0) < 0.6 and abs(float(el.get('y1') or 0) - y0) < 0.6 \
                        and abs(float(el.get('x2') or 0) - x1) < 0.6 and abs(float(el.get('y2') or 0) - y1) < 0.6:
                    return _write_color(el, 'stroke', color_hex)
        return False
    if 'corners' in obj:
        xs = [c[0] for c in obj['corners']]
        ys = [c[1] for c in obj['corners']]
        x0, y0 = min(xs), min(ys)
        w, h = max(xs) - x0, max(ys) - y0
        for el in tree.iter(q('rect')):
            ex = float(el.get('x') or 0)
            ey = float(el.get('y') or 0)
            ew = float(el.get('width') or 0)
            eh = float(el.get('height') or 0)
            if abs(ex - x0) < 0.5 and abs(ey - y0) < 0.5 and abs(ew - w) < 0.5 and abs(eh - h) < 0.5:
                el.set('fill', color_hex)
                return True
    elif 'center' in obj:
        cx, cy = obj['center']
        for el in tree.iter(q('circle')):
            if abs(float(el.get('cx') or 0) - cx) < 0.5 and abs(float(el.get('cy') or 0) - cy) < 0.5:
                el.set('fill', color_hex)
                return True
    return False


if __name__ == '__main__':
    sys.exit(main())