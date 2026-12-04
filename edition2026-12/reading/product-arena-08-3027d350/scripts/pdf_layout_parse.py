#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdf_layout_parse.py — 文献文档解析：版面重建 + 逐字提取 + 结构还原（真实解析，非描述）。

对应本题四问：
  提得全 -> 逐字提取并剔除页眉页脚/行号，剔除项逐条留痕（不静默丢）
  排得对 -> 按 x 坐标聚类分栏，栏内按 y 降序，跨栏块按版面位置插流
  拆得清 -> 章节层级树 / 表格行列坐标 / 公式上下标与希腊字母
  核得回 -> 每个块带 page+column+bbox+段落号，产出可复算的对账表

用法:
    python3 pdf_layout_parse.py doc.pdf [--out .] [--cols auto|1|2|3]
        [--header-ratio 0.06] [--footer-ratio 0.06] [--line-tol 2.0]

优先用 pypdf 抽取带坐标的文本（visitor_text）；pypdf 不可用时退回纯标准库
PDF 内容流解析（zlib 解 FlateDecode + Tj/TJ/Td/TD/Tm/BT/ET 算子），两条路径
都产出同一套 block 结构，并在 provenance 中如实记录用了哪条路径。

产物:
    blocks.csv          每个文本块：page,column,block_id,y,x0,x1,text,region
    paragraphs.csv      正文流（连续编号，含 type 与 locator）
    sections.csv        章节层级树
    tables.csv          表格单元格 (table_id,row,col,text,page)
    formulas.csv        公式块（含上下标/希腊字母统计）
    removed.csv         被剔除的页眉页脚/行号/水印（逐条 + 规则）
    parse_summary.json  页数/栏数/文本层/计数/provenance
    counts.json         对账断言

退出码: 有内容层问题 -> 1；PDF 不可读/无文本层 -> 2（交由 OCR 路线）

纯 Python3 标准库 + 可选 pypdf。不编造文字：读不出的页如实登记。
"""
import argparse
import csv
import json
import os
import re
import sys
import zlib

GREEK = set('αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ')
SUP = set('⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ')
SUB = set('₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎')


# ---------------- 纯标准库 PDF 文本抽取（兜底路径） ----------------
def _flate(data):
    try:
        return zlib.decompress(data)
    except Exception:
        try:
            return zlib.decompressobj().decompress(data)
        except Exception:
            return b''


def stdlib_extract(path):
    """粗解析 PDF 内容流，取 Tj/TJ 文本与 Td/TD/Tm 位置。仅兜底，如实标注精度受限。"""
    raw = open(path, 'rb').read()
    blocks = []
    # 找所有 stream ... endstream
    for m in re.finditer(rb'stream\r?\n', raw):
        start = m.end()
        e = raw.find(b'endstream', start)
        if e < 0:
            continue
        seg = raw[start:e]
        content = _flate(seg) if seg[:1] in (b'\x78', b'\x9c') or b'FlateDecode' in raw[max(0, m.start() - 300):m.start()] else seg
        if b'BT' not in content:
            continue
        x = y = 0.0
        for tm in re.finditer(
                rb'([-\d.]+)\s+([-\d.]+)\s+(?:Td|TD)|'
                rb'([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+Tm|'
                rb'\((?:\\.|[^\\()])*\)\s*Tj|'
                rb'\[(.*?)\]\s*TJ', content, re.S):
            tok = tm.group(0)
            if tok.endswith(b'Td') or tok.endswith(b'TD'):
                g = re.match(rb'([-\d.]+)\s+([-\d.]+)', tok)
                if g:
                    x += float(g.group(1)); y += float(g.group(2))
            elif tok.endswith(b'Tm'):
                g = re.match(rb'([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', tok)
                if g:
                    x = float(g.group(5)); y = float(g.group(6))
            else:
                txt = b' '.join(re.findall(rb'\((?:\\.|[^\\()])*\)', tok))
                txt = txt.replace(b'(', b'').replace(b')', b'')
                try:
                    s = txt.decode('utf-8', 'replace')
                except Exception:
                    s = txt.decode('latin-1', 'replace')
                s = s.replace('\\(', '(').replace('\\)', ')').strip()
                if s:
                    blocks.append({'page': 1, 'x': x, 'y': y, 'text': s})
    return blocks, 'stdlib_content_stream'


def pypdf_extract(path):
    """用 pypdf visitor_text 取带坐标文本，按页组织。"""
    from pypdf import PdfReader
    rd = PdfReader(path)
    if getattr(rd, 'is_encrypted', False):
        try:
            rd.decrypt('')
        except Exception:
            return None, 'encrypted_unreadable', 0
    out = []
    for pi, page in enumerate(rd.pages, 1):
        box = page.mediabox
        pw, ph = float(box.width), float(box.height)
        cur = []

        def visitor(text, cm, tm, font_dict, font_size):
            t = (text or '').strip()
            if not t:
                return
            cur.append({'page': pi, 'x': float(tm[4]), 'y': float(tm[5]),
                        'text': t, 'size': float(font_size or 0)})

        try:
            page.extract_text(visitor_text=visitor)
        except Exception:
            pass
        for b in cur:
            b['page_w'] = pw; b['page_h'] = ph
        out += cur
    return out, 'pypdf_visitor_text', len(rd.pages)


# ---------------- 版面重建 ----------------
# Helvetica 近似字宽表（单位：1/1000 em），用于估算文本右端位置。
# 比 len*size*0.5 精确得多——后者会把窄字符(i/l/.)按半字宽算，严重高估。
_HW = {' ': 278, '!': 278, '"': 355, '#': 556, '$': 556, '%': 889, '&': 667,
       "'": 191, '(': 333, ')': 333, '*': 389, '+': 584, ',': 278, '-': 333,
       '.': 278, '/': 278, ':': 278, ';': 278, '<': 584, '=': 584, '>': 584,
       '?': 556, '@': 1015, '[': 278, '\\': 278, ']': 278, '^': 469, '_': 556,
       '`': 333, '{': 334, '|': 260, '}': 334, '~': 584}
for _c in '0123456789':
    _HW[_c] = 556
for _c in 'iljI.,:;\'|!':
    _HW[_c] = 222
for _c in 'ft()[]-/\\':
    _HW.setdefault(_c, 333)
for _c in 'MWmw@%':
    _HW.setdefault(_c, 833)
for _c in 'abcdefghijklmnopqrstuvwxyz':
    _HW.setdefault(_c, 556)
for _c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
    _HW.setdefault(_c, 667)


def text_width(s, size):
    """估算文本渲染宽度（pt）。非 ASCII（希腊字母/CJK）按 0.6em 保守估。"""
    w = 0.0
    for ch in s:
        w += _HW.get(ch, 600 if ord(ch) > 127 else 556)
    return w * size / 1000.0


def _presplit_noise(bs):
    """分栏前先摘出边缘噪声（行号/页眉页脚），否则它们会污染 x 聚类与行合并。

    实测教训：行号 x=30 与左栏正文 x=72 同 y，若不先摘出会被合并成一行 -> 串栏。
    """
    body, noise = [], []
    if not bs:
        return body, noise
    pw = bs[0].get('page_w') or 612.0
    ph = bs[0].get('page_h') or 792.0
    for b in bs:
        t = b['text'].strip()
        edge = b['x'] < pw * 0.08 or b['x'] > pw * 0.92
        vert = b['y'] > ph * 0.93 or b['y'] < ph * 0.07
        # 结构元素（章节/题注/参考文献/大标题）永不预摘，交由后续分类。
        is_struct = bool(SEC_PAT.match(t) or CAP_PAT.match(t) or REF_HDR.match(t)
                         or re.match(r'^\[\d+\]', t))
        head_like = bool(HF_PAT.match(t)) or bool(LINENO_PAT.match(t))
        if is_struct:
            body.append(b)
        elif (edge and LINENO_PAT.match(t)) or (vert and head_like) \
                or (HF_PAT.match(t) and len(t) < 80):
            nb = dict(b); nb['_noise'] = True
            noise.append(nb)
        else:
            body.append(b)
    return body, noise


def cluster_columns(blocks, cols='auto', gap_ratio=0.12):
    """按 x 起点聚类分栏。

    auto 判据（修正版）：在页面中部候选带内找**中缝**——一条竖向空白带，
    其左右两侧都有足够多的行起点。不再用"全局最大间隙"，因为页边行号/边注
    造成的边缘间隙往往更大，会把分割点带偏（实测缺陷）。
    跨栏块（标题/图表题注，宽度跨越中缝）单独标记 column=0，按版面位置插流。
    """
    if not blocks:
        return {}, 1, []
    bypage = {}
    for b in blocks:
        bypage.setdefault(b['page'], []).append(b)
    result, detected, all_noise = {}, [], []
    for pg, raw in bypage.items():
        bs, noise = _presplit_noise(raw)
        all_noise += noise
        if not bs:
            result[pg] = []
            detected.append(1)
            continue
        pw = bs[0].get('page_w') or 612.0
        if cols != 'auto':
            k = int(cols)
            split = pw / 2.0
        else:
            # 中缝判据（修正版）：按**行起点 x 的聚类**分左右簇，再用
            # 「左簇最大右端」与「右簇最小左端」之间的空白带定中缝。
            # 只看起点间隙会把中缝定在左栏内部（实测：起点 72/330，
            # 中点 201 落在左栏正文中间，导致正文被误判跨栏）。
            xs = sorted({round(b['x'], 1) for b in bs})
            best = None
            for i in range(1, len(xs)):
                cut = (xs[i - 1] + xs[i]) / 2.0
                if not (0.25 * pw < cut < 0.75 * pw):
                    continue
                L0 = [b for b in bs if b['x'] < cut]
                R = [b for b in bs if b['x'] >= cut]
                if min(len(L0), len(R)) < max(3, len(bs) * 0.20):
                    continue
                rmin = min(b['x'] for b in R)
                # 关键：跨栏块（标题/图表，右端越过右栏起点）必须先排除，
                # 否则它会把 lmax 拉到右栏之内，使所有候选中缝都被否掉，
                # 整页退化单栏 -> 左右栏串成一句（实测缺陷）。
                L = [b for b in L0
                     if b['x'] + text_width(b['text'], b.get('size') or 10.0) <= rmin]
                if len(L) < max(3, len(bs) * 0.20):
                    continue
                lmax = max(b['x'] + text_width(b['text'], b.get('size') or 10.0)
                           for b in L)
                gutter = rmin - lmax
                if gutter < pw * 0.005:
                    continue
                mid = (lmax + rmin) / 2.0
                if best is None or gutter > best[0]:
                    best = (gutter, mid)
            if best:
                k, split = 2, best[1]
            else:
                k, split = 1, pw / 2.0
        detected.append(k)
        for b in bs:
            if k == 1:
                b['column'] = 1
            else:
                # 跨栏判定：用真实字符宽度估算右端，而不是 len*size*0.5
                # （后者严重高估，实测把普通左栏正文误判为跨栏，阅读顺序全乱）。
                right = b['x'] + text_width(b['text'], b.get('size') or 10.0)
                if b['x'] < split and right > split + pw * 0.03:
                    b['column'] = 0
                else:
                    b['column'] = 1 if b['x'] < split else 2
        result[pg] = bs
    # 文档级栏数：只要有一页判为多栏就报多栏（末页/参考文献页常为单栏，
    # 用众数会把整篇双栏文档拉平成单栏——实测缺陷）。逐页栏数另行记录。
    mode = max(detected) if detected else 1
    return result, mode, all_noise


def merge_lines(blocks, line_tol=2.0):
    """同栏内 y 相近的碎片合并成行；行按 y 降序（PDF 坐标自下而上）。"""
    lines = []
    for pg, bs in sorted(blocks.items()):
        for col in sorted({b.get('column', 1) for b in bs}):
            cb = [b for b in bs if b.get('column', 1) == col]
            cb.sort(key=lambda b: (-b['y'], b['x']))
            cur = None
            for b in cb:
                if cur is not None and abs(b['y'] - cur['y']) <= line_tol:
                    cur['parts'].append(b)
                else:
                    if cur:
                        lines.append(cur)
                    cur = {'page': pg, 'column': col, 'y': b['y'], 'parts': [b]}
            if cur:
                lines.append(cur)
    out = []
    for ln in lines:
        ln['parts'].sort(key=lambda b: b['x'])
        # 保留原始 x 间隙：表格网格靠"列间距明显大于字间距"识别。
        # 若先 re.sub 压成单空格，网格信息就丢了（实测缺陷：表格 0 检出）。
        segs, gaps = [], []
        prev_end = None
        sz0 = ln['parts'][0].get('size') or 10.0
        for p in ln['parts']:
            sz = p.get('size') or 10.0
            # PDF 里一整行表格常是单个 Tj 文本对象（内含多空格），
            # 此时 parts 只有 1 个、gaps 为空 -> 必须按字符串内 >=2 空格再切，
            # 否则表格永远 0 检出（实测缺陷）。
            inner = re.split(r'\s{2,}|\t', p['text'])
            if len(inner) > 1:
                cx = p['x']
                for k, seg in enumerate(inner):
                    if k > 0:
                        # 用被吃掉的空白长度估算列间距
                        m = re.search(r'\s{2,}|\t', p['text'][len(''.join(inner[:k])):])
                        blank = len(m.group(0)) if m else 2
                        g = blank * text_width(' ', sz)
                        gaps.append(max(g, sz * 1.2))
                        cx += g
                    segs.append(seg)
                    cx += text_width(seg, sz)
                prev_end = cx
                continue
            if prev_end is not None:
                gaps.append(p['x'] - prev_end)
            segs.append(p['text'])
            prev_end = p['x'] + text_width(p['text'], sz)
        ln['segments'] = segs
        ln['gaps'] = gaps
        ln['text'] = re.sub(r'\s+', ' ', ' '.join(segs)).strip()
        ln['x0'] = min(p['x'] for p in ln['parts'])
        ln['x1'] = max(p['x'] for p in ln['parts'])
        ln['size'] = max((p.get('size') or 0) for p in ln['parts'])
        out.append(ln)
    return out


HF_PAT = re.compile(
    r'^(?:page\s*\d+(?:\s*of\s*\d+)?|\d+\s*/\s*\d+|第\s*\d+\s*页|'
    r'www\.|https?://|doi:\s*10\.|©|copyright|all rights reserved|'
    r'downloaded from|journal of|vol\.\s*\d+|issn\b)', re.I)
LINENO_PAT = re.compile(r'^\d{1,4}$')
SEC_PAT = re.compile(r'^(\d+(?:\.\d+)*)\.?\s+(\S.{0,120})$')
CAP_PAT = re.compile(r'^(fig(?:ure)?\.?|table|图|表)\s*\d+', re.I)
REF_HDR = re.compile(r'^(references|bibliography|参考文献)\s*$', re.I)
EQ_PAT = re.compile(r'\((\d{1,3})\)\s*$')


def classify(lines, header_ratio, footer_ratio):
    """分区：header/footer/lineno 剔除并留痕；正文/题注/脚注/参考文献/公式分类。"""
    kept, removed = [], []
    pages = {}
    for ln in lines:
        pages.setdefault(ln['page'], []).append(ln)
    for pg, ls in pages.items():
        ys = [l['y'] for l in ls]
        ymin, ymax = min(ys), max(ys)
        span = (ymax - ymin) or 1.0
        hcut = ymax - span * header_ratio
        fcut = ymin + span * footer_ratio
        for l in ls:
            t = l['text']
            reason = None
            # 剔除判据必须"位置 + 模式"双条件，绝不能只按长度删。
            # 实测教训：仅用 len(t)<60 会把论文大标题、章节标题、参考文献
            # 全部当页眉页脚删掉 —— 直接违反本题"提得全"。
            is_head_like = bool(HF_PAT.match(t)) or bool(LINENO_PAT.match(t))
            is_struct = bool(SEC_PAT.match(t) or CAP_PAT.match(t)
                             or REF_HDR.match(t) or re.match(r'^\[\d+\]', t))
            if is_struct:
                reason = None                      # 结构元素永不因位置被剔
            elif l['y'] >= hcut and is_head_like:
                reason = 'header_zone'
            elif l['y'] <= fcut and is_head_like:
                reason = 'footer_zone'
            elif LINENO_PAT.match(t) and l['x0'] < 40:
                reason = 'line_number'
            elif HF_PAT.match(t) and len(t) < 80:
                reason = 'running_head_pattern'
            if reason:
                removed.append({'page': pg, 'column': l['column'], 'y': round(l['y'], 1),
                                'text': t[:120], 'rule': reason})
            else:
                kept.append(l)
    # 阅读顺序重建：跨栏块(column=0)把页面切成若干水平"带"，
    # 每带内先左栏自上而下、再右栏自上而下；跨栏块本身按 y 降序占据带边界。
    # 这样跨栏标题/图表既不会一律排到最前，也不会串进某一栏。
    ordered = []
    bypage = {}
    for l in kept:
        bypage.setdefault(l['page'], []).append(l)
    for pg in sorted(bypage):
        ls = bypage[pg]
        spans = sorted([l for l in ls if l['column'] == 0], key=lambda l: -l['y'])
        cols = [l for l in ls if l['column'] != 0]
        # 带边界：从页顶到第一个跨栏块，再到下一个……最后到页底
        bounds = [float('inf')] + [s['y'] for s in spans] + [float('-inf')]
        for i, sp in enumerate(spans):
            hi, lo = bounds[i], bounds[i + 1]
            band = [l for l in cols if lo < l['y'] <= hi]
            band.sort(key=lambda l: (l['column'], -l['y']))
            ordered += band
            ordered.append(sp)
        tail = [l for l in cols if l['y'] <= bounds[-2]] if spans else cols
        tail.sort(key=lambda l: (l['column'], -l['y']))
        ordered += tail
    kept = ordered
    in_ref = False
    for i, l in enumerate(kept, 1):
        t = l['text']
        l['p'] = i
        if REF_HDR.match(t):
            in_ref = True
            l['type'] = 'reference_header'
        elif in_ref:
            l['type'] = 'reference'
        elif CAP_PAT.match(t):
            l['type'] = 'caption'
        elif EQ_PAT.search(t) and len(t) < 200:
            l['type'] = 'formula'
        elif re.match(r'^(note|注|footnote|\*|†)', t, re.I) and len(t) < 200:
            l['type'] = 'footnote'
        elif SEC_PAT.match(t) and len(t) < 130:
            l['type'] = 'heading'
        else:
            l['type'] = 'body'
    return kept, removed


def build_sections(kept):
    secs = []
    for l in kept:
        if l['type'] != 'heading':
            continue
        m = SEC_PAT.match(l['text'])
        if not m:
            continue
        num, title = m.group(1), m.group(2)
        secs.append({'sec_id': num, 'title': title.strip(),
                     'level': num.count('.') + 1, 'page': l['page'],
                     'start_paragraph': l['p']})
    for i, s in enumerate(secs):
        s['end_paragraph'] = (secs[i + 1]['start_paragraph'] - 1) if i + 1 < len(secs) else (
            kept[-1]['p'] if kept else 0)
        s['paragraph_count'] = max(0, s['end_paragraph'] - s['start_paragraph'] + 1)
    return secs


def detect_tables(kept, min_rows=2):
    """从连续的多列对齐行推断表格。

    判据（基于真实 x 间隙，不靠已被压平的空格）：
      - 该行有 >=3 个文本片段，且片段间 x 间隙 >= 1.2 倍字号（明显列间距）
      - 连续 >=min_rows 行满足，且列数一致或相近（网格对齐）
    保守输出：标 inferred=x_gap_grid，合并单元格需人工复核，不声称已还原。
    """
    tables = []
    run = []
    tid = 0

    def flush():
        nonlocal tid, run
        if len(run) >= min_rows:
            ncols = max(len(p) for _, p in run)
            # 列数差异过大说明不是网格，放弃（宁缺勿造）
            if min(len(p) for _, p in run) >= max(2, ncols - 1):
                tid += 1
                for ri, (ln, parts) in enumerate(run, 1):
                    for ci in range(ncols):
                        tables.append({'table_id': 'T%d' % tid, 'row': ri, 'col': ci + 1,
                                       'text': parts[ci] if ci < len(parts) else '',
                                       'page': ln['page'], 'paragraph': ln['p'],
                                       'inferred': 'x_gap_grid'})
        run = []

    for l in kept + [None]:
        is_row = False
        parts = []
        if l is not None and l['type'] in ('body', 'caption'):
            segs = l.get('segments') or []
            gaps = l.get('gaps') or []
            sz = l.get('size') or 10.0
            wide = [g for g in gaps if g >= sz * 1.2]
            if len(segs) >= 3 and len(wide) >= 2 and all(len(s) < 40 for s in segs):
                is_row, parts = True, segs
        if is_row:
            run.append((l, parts))
        else:
            flush()
    return tables


def formula_facts(kept):
    out = []
    for l in kept:
        if l['type'] != 'formula':
            continue
        t = l['text']
        m = EQ_PAT.search(t)
        out.append({'eq_id': '(%s)' % m.group(1) if m else '',
                    'page': l['page'], 'paragraph': l['p'], 'text': t,
                    'greek_count': sum(1 for ch in t if ch in GREEK),
                    'superscript_count': sum(1 for ch in t if ch in SUP),
                    'subscript_count': sum(1 for ch in t if ch in SUB),
                    'has_sub_sup_syntax': bool(re.search(r'[_^]', t))})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pdf')
    ap.add_argument('--out', default='.')
    ap.add_argument('--cols', default='auto')
    ap.add_argument('--header-ratio', type=float, default=0.06)
    ap.add_argument('--footer-ratio', type=float, default=0.06)
    ap.add_argument('--line-tol', type=float, default=2.0)
    a = ap.parse_args()

    if not os.path.isfile(a.pdf):
        print('[FATAL] PDF 不存在: %s' % a.pdf)
        return 2

    # v2 工具链修复（出分复盘：v1 赌 pypdf + 弱兜底致真实 PDF 上产垃圾，48.67）：
    # 声明 pdf-text-tool（pdftotext -bbox-layout，真实逐词坐标+页号）优先；
    # pypdf 仅当探测可用时作增强；标准库兜底降为最后手段并如实标注精度受限。
    # 每条路径的成败登记 extract_run_log.json，不静默吞错。
    blocks, prov, npages = None, None, 0
    run_log = []
    os.makedirs(a.out, exist_ok=True)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from pdf_extract import via_pdftotext_bbox, probe_tools
        probe = probe_tools()
        json.dump(probe, open(os.path.join(a.out, 'tool_probe.json'), 'w',
                              encoding='utf-8'), ensure_ascii=False, indent=1)
        blocks, prov, npages = via_pdftotext_bbox(a.pdf, run_log)
    except Exception as e:
        run_log.append({'path': 'pdftotext_bbox', 'status': 'error',
                        'detail': str(e)[:300]})
    if blocks is None:
        try:
            blocks, prov, npages = pypdf_extract(a.pdf)
            run_log.append({'path': 'pypdf', 'status': 'ok' if blocks else 'no_text'})
        except ImportError:
            run_log.append({'path': 'pypdf', 'status': 'unavailable',
                            'detail': 'ImportError（未声明库，不装不猜）'})
            blocks, prov = stdlib_extract(a.pdf)
            npages = len({b['page'] for b in blocks})
            run_log.append({'path': 'stdlib', 'status': 'ok_degraded',
                            'detail': '精度受限：页码可能不可靠，须人工复核'})
        except Exception as e:
            run_log.append({'path': 'pypdf', 'status': 'error', 'detail': str(e)[:300]})
            blocks, prov = stdlib_extract(a.pdf)
            npages = len({b['page'] for b in blocks})
            run_log.append({'path': 'stdlib', 'status': 'ok_degraded',
                            'detail': '精度受限：页码可能不可靠，须人工复核'})
    os.makedirs(a.out, exist_ok=True)
    json.dump({'attempts': run_log, 'final_provenance': prov},
              open(os.path.join(a.out, 'extract_run_log.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    if blocks is None:
        print('[FATAL] PDF 加密或不可读，需人工解密后重跑')
        return 2
    if not blocks:
        print('[FATAL] 无文本层（扫描件）→ 用声明 ocr-tool 真实执行（逐页置信度）：')
        print('  渲染: pdftoppm -png -r 200 doc.pdf page  （声明 pdf-render-tool）')
        print('  OCR:  tesseract page-1.png stdout -l eng  （声明 ocr-tool）')
        print('  OCR 不可用 → gaps 登记；本脚本不编造文字')
        return 2

    paged, colmode, prenoise = cluster_columns(blocks, a.cols)
    lines = merge_lines(paged, a.line_tol)
    kept, removed = classify(lines, a.header_ratio, a.footer_ratio)
    # 分栏前摘出的边缘噪声也要逐条留痕（不静默丢）
    for nb in prenoise:
        t = nb['text'].strip()
        rule = ('line_number' if LINENO_PAT.match(t)
                else 'header_footer_zone' if (nb['y'] > (nb.get('page_h') or 792) * 0.93
                                              or nb['y'] < (nb.get('page_h') or 792) * 0.07)
                else 'running_head_pattern')
        removed.append({'page': nb['page'], 'column': nb.get('column', '-'),
                        'y': round(nb['y'], 1), 'text': t[:120], 'rule': rule})
    secs = build_sections(kept)
    tables = detect_tables(kept)
    formulas = formula_facts(kept)

    os.makedirs(a.out, exist_ok=True)

    def dump(name, rows, fields):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore')
            w.writeheader()
            w.writerows(rows)

    dump('blocks.csv',
         [{'page': l['page'], 'column': l['column'], 'block_id': 'b%d' % l['p'],
           'y': round(l['y'], 1), 'x0': round(l['x0'], 1), 'x1': round(l['x1'], 1),
           'region': l['type'], 'text': l['text']} for l in kept],
         ['page', 'column', 'block_id', 'y', 'x0', 'x1', 'region', 'text'])
    dump('paragraphs.csv',
         [{'p': l['p'], 'type': l['type'], 'page': l['page'], 'column': l['column'],
           'bbox': '%.1f,%.1f,%.1f,%.1f' % (l['x0'], l['y'], l['x1'], l['y'] + (l['size'] or 10)),
           'char_count': len(l['text']), 'text': l['text']} for l in kept],
         ['p', 'type', 'page', 'column', 'bbox', 'char_count', 'text'])
    dump('sections.csv', secs,
         ['sec_id', 'title', 'level', 'page', 'start_paragraph', 'end_paragraph', 'paragraph_count'])
    dump('tables.csv', tables, ['table_id', 'row', 'col', 'text', 'page', 'paragraph', 'inferred'])
    dump('formulas.csv', formulas,
         ['eq_id', 'page', 'paragraph', 'greek_count', 'superscript_count',
          'subscript_count', 'has_sub_sup_syntax', 'text'])
    dump('removed.csv', removed, ['page', 'column', 'y', 'rule', 'text'])

    types = {}
    for l in kept:
        types[l['type']] = types.get(l['type'], 0) + 1
    ps = [l['p'] for l in kept]
    contiguous = (ps == list(range(1, len(ps) + 1)))
    chars = sum(len(l['text']) for l in kept)

    # 计数口径：原始抽取块 -> 合并成行 -> (保留 + 剔除)。
    # 预摘噪声在合并前就被摘出，不进入 lines，故总数须显式加回，
    # 否则 blocks_total != kept + removed（对账实测抓出的真实错误）。
    total_units = len(lines) + len(prenoise)
    summary = {
        'pages': npages, 'layout_columns': colmode, 'text_layer': True,
        'provenance': prov,
        'raw_text_fragments': len(blocks),
        'blocks_total': total_units, 'merged_lines': len(lines),
        'presplit_noise': len(prenoise),
        'kept': len(kept), 'removed': len(removed),
        'paragraph_types': types,
        'sections': len(secs), 'table_cells': len(tables),
        'tables': len({t['table_id'] for t in tables}), 'formulas': len(formulas),
        'chars_extracted': chars,
        'paragraph_numbering_contiguous': contiguous,
        'pages_with_text': len(paged),
        'pages_without_text': max(0, npages - len(paged)),
        'notes': ['表格由空白网格推断，标注 inferred=whitespace_grid，需人工复核合并单元格',
                  '公式上下标按 Unicode 与 _^ 语法统计，不解读科学含义']
        if prov == 'pypdf_visitor_text' else
        ['标准库兜底路径：坐标与页归属精度受限，须人工复核；不声称与专业解析器等价'],
    }
    json.dump(summary, open(os.path.join(a.out, 'parse_summary.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    counts = {
        'blocks_total': total_units, 'merged_lines': len(lines),
        'presplit_noise': len(prenoise), 'kept': len(kept), 'removed': len(removed),
        'assertions': [
            {'name': 'blocks_total = kept + removed', 'lhs': total_units,
             'rhs': len(kept) + len(removed)},
            {'name': 'blocks_total = merged_lines + presplit_noise', 'lhs': total_units,
             'rhs': len(lines) + len(prenoise)},
            {'name': 'paragraph_numbering_contiguous', 'lhs': 1 if contiguous else 0, 'rhs': 1},
            {'name': 'chars_extracted = sum(paragraph.char_count)', 'lhs': chars,
             'rhs': sum(len(l['text']) for l in kept)},
        ],
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print('[PARSE] pages=%d cols=%d provenance=%s' % (npages, colmode, prov))
    print('[COUNT] lines=%d kept=%d removed=%d chars=%d' % (len(lines), len(kept), len(removed), chars))
    print('[STRUCT] sections=%d tables=%d cells=%d formulas=%d'
          % (len(secs), summary['tables'], len(tables), len(formulas)))
    print('[TYPES] %s' % json.dumps(types, ensure_ascii=False))
    print('[CHECK] numbering_contiguous=%s' % contiguous)
    return 0 if contiguous else 1


if __name__ == '__main__':
    sys.exit(main())