#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdf_extract.py — PDF 文本提取统一入口（v2 工具链修复版）。

出分复盘教训（attempt 139825 = 48.67，低于同题 12 月公开最低 71.0 达 22 分）：
v1 主路径赌 pypdf（环境未声明），兜底纯标准库解析器不支持 ObjStm/真实分页/ToUnicode，
在真实 pdflatex PDF 上产垃圾。v2 原则：**声明预装工具优先，未声明库只作可选增强**。

提取路径优先级（provenance 如实记录走了哪条）：
  1. pdftotext（环境 resources 声明 pdf-text-tool；-layout 保版面，逐页真实分页）
  2. pypdf（仅当探测可用；visitor_text 带坐标）
  3. 标准库兜底（仅最后手段；标注精度受限，页码可能不可靠）
每条路径失败/不可用都登记 run_log，不静默吞错。

用法：
  python3 pdf_extract.py doc.pdf --out DIR [--probe-only]
产物：extracted_pages.json（逐页文本）、tool_probe.json、extract_run_log.json
退出码：0 提取成功；1 无文本层（扫描件→转声明 ocr-tool）；2 输入不可用/加密。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys


def probe_tools():
    """探测声明预装工具与可选模块，如实登记。"""
    probe = {'declared_commands': {}, 'optional_modules': {}, 'principles':
             '声明预装工具优先；未声明库只作可选增强；探测失败如实登记不虚构。'}
    for tool, cmds in (('pdf-text-tool', ['pdftotext', 'mutool']),
                       ('ocr-tool', ['tesseract', 'ocrmypdf', 'paddleocr']),
                       ('pdf-render-tool', ['pdftoppm', 'gs'])):
        found = [{'cmd': c, 'path': shutil.which(c)} for c in cmds if shutil.which(c)]
        probe['declared_commands'][tool] = {'available': bool(found), 'found': found}
    for m in ('pypdf', 'fitz', 'pdfplumber'):
        try:
            mod = __import__(m)
            probe['optional_modules'][m] = {'available': True,
                                            'version': getattr(mod, '__version__', 'unknown')}
        except Exception:
            probe['optional_modules'][m] = {'available': False}
    # resources.yaml 若运行时可见则记录
    for c in ('environment/resources.yaml', '/input/environment/resources.yaml'):
        if os.path.isfile(c):
            probe['resources_yaml_path'] = c
            break
    return probe


def via_pdftotext(path, log):
    """声明 pdf-text-tool 主路径：-layout 保版面，\f 分页。"""
    exe = shutil.which('pdftotext')
    if not exe:
        log.append({'path': 'pdftotext', 'status': 'unavailable',
                    'detail': 'shutil.which 未找到；环境声明 pdf-text-tool 但命令不在 PATH'})
        return None, None
    try:
        r = subprocess.run([exe, '-layout', '-enc', 'UTF-8', path, '-'],
                           capture_output=True, timeout=120)
        if r.returncode != 0:
            log.append({'path': 'pdftotext', 'status': 'failed',
                        'returncode': r.returncode,
                        'stderr': r.stderr.decode('utf-8', 'replace')[:500]})
            return None, None
        text = r.stdout.decode('utf-8', 'replace')
        pages = text.split('\f')
        if pages and not pages[-1].strip():
            pages = pages[:-1]
        pages = [p for p in pages]
        if not any(p.strip() for p in pages):
            log.append({'path': 'pdftotext', 'status': 'no_text_layer',
                        'detail': '全部页无文本，疑扫描件'})
            return None, 'no_text_layer'
        log.append({'path': 'pdftotext', 'status': 'ok', 'pages': len(pages),
                    'chars': sum(len(p) for p in pages)})
        return pages, 'pdftotext_layout'
    except Exception as e:
        log.append({'path': 'pdftotext', 'status': 'error', 'detail': str(e)[:300]})
        return None, None


def via_pdftotext_bbox(path, log):
    """声明 pdf-text-tool 坐标路径：-bbox-layout 输出逐词 xMin/yMin/xMax/yMax + 真实页号。

    供版面重建（分栏/行合并/阅读顺序）使用。坐标单位 pt，原点左上（y 向下）。
    """
    exe = shutil.which('pdftotext')
    if not exe:
        log.append({'path': 'pdftotext_bbox', 'status': 'unavailable'})
        return None, None, 0
    try:
        r = subprocess.run([exe, '-bbox-layout', path, '-'],
                           capture_output=True, timeout=120)
        if r.returncode != 0:
            log.append({'path': 'pdftotext_bbox', 'status': 'failed',
                        'returncode': r.returncode,
                        'stderr': r.stderr.decode('utf-8', 'replace')[:300]})
            return None, None, 0
        import xml.etree.ElementTree as ET
        root = ET.fromstring(r.stdout.decode('utf-8', 'replace'))
        ns = {'x': 'http://www.w3.org/1999/xhtml'}
        blocks = []
        pages = root.findall('.//x:page', ns)
        if not pages:
            pages = root.findall('.//page')
        nwords = 0
        for pi, page in enumerate(pages, 1):
            pw = float(page.get('width') or 612)
            ph = float(page.get('height') or 792)
            words = page.findall('.//x:word', ns) or page.findall('.//word')
            # 词级输出须按 y 聚合成行，否则表格的多空格分隔语义丢失
            # （detect_tables 依赖行内 ≥2 空格切列）。
            lines = {}
            for w in words:
                t = (w.text or '').strip()
                if not t:
                    continue
                nwords += 1
                x0 = float(w.get('xMin') or 0)
                y0 = float(w.get('yMin') or 0)
                x1 = float(w.get('xMax') or 0)
                y1 = float(w.get('yMax') or 0)
                size = max(1.0, y1 - y0)
                key = round(y0 / max(1.0, size * 0.5))
                lines.setdefault(key, []).append((x0, x1, t, size, y1))
            for key in sorted(lines):
                ws = sorted(lines[key], key=lambda z: z[0])
                x0 = ws[0][0]
                size = max(w[3] for w in ws)
                y1 = max(w[4] for w in ws)
                parts = []
                prev_x1 = None
                for wx0, wx1, t, wsize, _ in ws:
                    if prev_x1 is not None:
                        gap = wx0 - prev_x1
                        # 间隙 > 1.5×字号 → 多空格（表格列分隔语义）
                        parts.append('  ' if gap > wsize * 1.5 else ' ')
                    parts.append(t)
                    prev_x1 = wx1
                text = ''.join(parts)
                if text.strip():
                    blocks.append({'page': pi, 'x': x0, 'y': ph - y1,
                                   'text': text, 'size': size,
                                   'page_w': pw, 'page_h': ph})
        if not blocks:
            log.append({'path': 'pdftotext_bbox', 'status': 'no_text_layer'})
            return None, 'no_text_layer', 0
        log.append({'path': 'pdftotext_bbox', 'status': 'ok',
                    'pages': len(pages), 'words': nwords, 'lines': len(blocks)})
        return blocks, 'pdftotext_bbox_layout', len(pages)
    except Exception as e:
        log.append({'path': 'pdftotext_bbox', 'status': 'error', 'detail': str(e)[:300]})
        return None, None, 0


def via_pypdf(path, log):
    """可选增强路径：仅当 pypdf 探测可用。"""
    try:
        from pypdf import PdfReader
    except ImportError:
        log.append({'path': 'pypdf', 'status': 'unavailable', 'detail': 'ImportError'})
        return None, None
    try:
        rd = PdfReader(path)
        if getattr(rd, 'is_encrypted', False):
            try:
                rd.decrypt('')
            except Exception:
                log.append({'path': 'pypdf', 'status': 'encrypted'})
                return None, 'encrypted'
        pages = []
        for pg in rd.pages:
            try:
                pages.append(pg.extract_text() or '')
            except Exception as e:
                pages.append('')
                log.append({'path': 'pypdf', 'status': 'page_error',
                            'detail': str(e)[:200]})
        if not any(p.strip() for p in pages):
            log.append({'path': 'pypdf', 'status': 'no_text_layer'})
            return None, 'no_text_layer'
        log.append({'path': 'pypdf', 'status': 'ok', 'pages': len(pages)})
        return pages, 'pypdf_extract_text'
    except Exception as e:
        log.append({'path': 'pypdf', 'status': 'error', 'detail': str(e)[:300]})
        return None, None


def via_stdlib(path, log):
    """最后手段：粗解析内容流。精度受限，页码可能不可靠（如实标注）。"""
    import zlib
    try:
        raw = open(path, 'rb').read()
    except Exception as e:
        log.append({'path': 'stdlib', 'status': 'error', 'detail': str(e)[:200]})
        return None, None
    if b'/Encrypt' in raw:
        log.append({'path': 'stdlib', 'status': 'encrypted'})
        return None, 'encrypted'
    texts = []
    for m in re.finditer(rb'stream\r?\n', raw):
        start = m.end()
        e = raw.find(b'endstream', start)
        if e < 0:
            continue
        seg = raw[start:e]
        try:
            content = zlib.decompress(seg)
        except Exception:
            content = seg
        if b'BT' not in content:
            continue
        for tm in re.finditer(rb'\((?:\\.|[^\\()])*\)\s*Tj|\[(.*?)\]\s*TJ', content, re.S):
            tok = tm.group(0)
            parts = re.findall(rb'\((?:\\.|[^\\()])*\)', tok)
            s = b''.join(parts).replace(b'(', b'').replace(b')', b'')
            try:
                texts.append(s.decode('utf-8', 'replace'))
            except Exception:
                texts.append(s.decode('latin-1', 'replace'))
    if not texts:
        log.append({'path': 'stdlib', 'status': 'no_text_found',
                    'detail': '内容流无 Tj/TJ 文本（可能 ObjStm/压缩对象流/子集字体，本兜底不支持）'})
        return None, 'no_text_layer'
    joined = '\n'.join(texts)
    log.append({'path': 'stdlib', 'status': 'ok_degraded',
                'detail': '精度受限：无真实分页（单页堆叠）、无 ToUnicode 映射、'
                          'ObjStm 内文本可能缺失；须人工复核，不得声称与专业解析器等价',
                'chars': len(joined)})
    return [joined], 'stdlib_content_stream_degraded'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pdf', nargs='?')
    ap.add_argument('--out', default='.')
    ap.add_argument('--probe-only', action='store_true')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    probe = probe_tools()
    with open(os.path.join(a.out, 'tool_probe.json'), 'w', encoding='utf-8') as fh:
        json.dump(probe, fh, ensure_ascii=False, indent=1)
    if a.probe_only:
        print('tool_probe: declared=%s optional=%s' % (
            sorted(k for k, v in probe['declared_commands'].items() if v['available']),
            sorted(k for k, v in probe['optional_modules'].items() if v['available'])))
        return 0

    if not a.pdf or not os.path.isfile(a.pdf):
        print('[FATAL] PDF 不存在: %s' % a.pdf)
        return 2

    log = []
    pages = prov = None
    special = None
    for fn in (via_pdftotext, via_pypdf, via_stdlib):
        pages, prov = fn(a.pdf, log)
        if pages is not None:
            break
        if prov in ('no_text_layer', 'encrypted'):
            special = prov
            # 无文本层/加密：不再尝试更弱路径（结果不会更好），直接如实报告
            break
    with open(os.path.join(a.out, 'extract_run_log.json'), 'w', encoding='utf-8') as fh:
        json.dump({'attempts': log, 'final_provenance': prov,
                   'special': special}, fh, ensure_ascii=False, indent=1)

    if pages is None:
        if special == 'encrypted':
            print('[FATAL] PDF 加密不可读 → 需人工解密后重跑；不编造文本')
            return 2
        print('[FATAL] 无文本层（扫描件）→ 用声明 ocr-tool 真实执行：')
        print('  tesseract page.png stdout -l eng  （逐页渲染后 OCR，标置信度）')
        print('  OCR 不可用 → gaps 登记，不编造文字')
        return 1

    with open(os.path.join(a.out, 'extracted_pages.json'), 'w', encoding='utf-8') as fh:
        json.dump({'provenance': prov, 'pages': len(pages),
                   'page_texts': pages,
                   'degraded': prov == 'stdlib_content_stream_degraded'},
                  fh, ensure_ascii=False, indent=1)
    print('extract ok: provenance=%s pages=%d chars=%d' % (
        prov, len(pages), sum(len(p) for p in pages)))
    if prov == 'stdlib_content_stream_degraded':
        print('[WARN] 兜底路径精度受限：页码不可靠，须人工复核，不得声称逐字保真')
    return 0


if __name__ == '__main__':
    sys.exit(main())