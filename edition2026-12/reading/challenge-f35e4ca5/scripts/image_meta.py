#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""image_meta.py — 纯标准库图片元信息探测 + 运行时工具链探测（本题 Step 0.5）。

用途：
  1) 不依赖任何第三方库读取真实图片尺寸/格式（PNG IHDR、JPEG SOF、GIF、BMP、TIFF），
     供 reading_path 像素坐标范围核验与"必做对象真实存在"判定。
  2) 探测运行时声明的预装工具（environment/resources.yaml 声明 ocr-tool / pdf-text-tool /
     scientific-python 等）与常见命令/模块的可用性，写 tool_probe.json。
     原则：声明预装的工具优先用；未声明的库（如 pypdf/PIL）只作可选增强，不作主路径依赖。

用法：
  python3 image_meta.py --image fig.png [--image fig2.jpg ...] --out .
  python3 image_meta.py --probe-only --out .          # 只探测工具链
产物：image_meta.json（逐图 format/width/height/bytes/sha256/readable）、tool_probe.json。
退出码：0 全部图片可读；1 有图片不可读/损坏；2 输入参数不可用。
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import sys


def png_size(blob):
    if blob[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    # IHDR 必须是第一个块
    if blob[12:16] != b'IHDR':
        return None
    w, h = struct.unpack('>II', blob[16:24])
    return {'format': 'png', 'width': w, 'height': h}


def jpeg_size(blob):
    if blob[:2] != b'\xff\xd8':
        return None
    i = 2
    n = len(blob)
    while i + 9 < n:
        if blob[i] != 0xFF:
            i += 1
            continue
        marker = blob[i + 1]
        # 跳过填充 FF
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if i + 4 > n:
            break
        seglen = struct.unpack('>H', blob[i + 2:i + 4])[0]
        # SOF0..SOF15（排除 DHT/JPG/DAC）
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if i + 9 <= n:
                h, w = struct.unpack('>HH', blob[i + 5:i + 9])
                return {'format': 'jpeg', 'width': w, 'height': h}
            return None
        i += 2 + seglen
    return None


def gif_size(blob):
    if blob[:6] not in (b'GIF87a', b'GIF89a'):
        return None
    w, h = struct.unpack('<HH', blob[6:10])
    return {'format': 'gif', 'width': w, 'height': h}


def bmp_size(blob):
    if blob[:2] != b'BM':
        return None
    # DIB header 从偏移 14 开始；BITMAPINFOHEADER(40) 宽高为有符号 32 位
    if len(blob) < 26:
        return None
    dib = struct.unpack('<I', blob[14:18])[0]
    if dib >= 40:
        w, h = struct.unpack('<ii', blob[18:26])
        return {'format': 'bmp', 'width': w, 'height': abs(h)}
    if dib == 12:  # BITMAPCOREHEADER
        w, h = struct.unpack('<HH', blob[18:22])
        return {'format': 'bmp', 'width': w, 'height': h}
    return None


def tiff_size(blob):
    if blob[:2] == b'II':
        endian = '<'
    elif blob[:2] == b'MM':
        endian = '>'
    else:
        return None
    if len(blob) < 8:
        return None
    if struct.unpack(endian + 'H', blob[2:4])[0] != 42:
        return None
    ifd = struct.unpack(endian + 'I', blob[4:8])[0]
    if ifd + 2 > len(blob):
        return None
    n = struct.unpack(endian + 'H', blob[ifd:ifd + 2])[0]
    w = h = None
    for k in range(n):
        off = ifd + 2 + k * 12
        if off + 12 > len(blob):
            break
        tag, typ = struct.unpack(endian + 'HH', blob[off:off + 4])
        cnt = struct.unpack(endian + 'I', blob[off + 4:off + 8])[0]
        if tag in (256, 257) and cnt >= 1:
            if typ == 3:  # SHORT
                v = struct.unpack(endian + 'H', blob[off + 8:off + 10])[0]
            elif typ == 4:  # LONG
                v = struct.unpack(endian + 'I', blob[off + 8:off + 12])[0]
            else:
                continue
            if tag == 256:
                w = v
            else:
                h = v
    if w and h:
        return {'format': 'tiff', 'width': w, 'height': h}
    return None


def probe_image(path):
    rec = {'file': os.path.basename(path), 'path': path, 'readable': False}
    if not os.path.isfile(path):
        rec['error'] = 'file_missing'
        return rec
    blob = open(path, 'rb').read()
    rec['bytes'] = len(blob)
    rec['sha256'] = hashlib.sha256(blob).hexdigest()
    if not blob:
        rec['error'] = 'empty_file'
        return rec
    for fn in (png_size, jpeg_size, gif_size, bmp_size, tiff_size):
        meta = fn(blob)
        if meta:
            rec.update(meta)
            rec['readable'] = True
            return rec
    rec['error'] = 'unknown_format'
    rec['magic'] = blob[:8].hex()
    return rec


# ---------------- 工具链探测（Step 0.5） ----------------
# 声明预装工具（challenge resources）→ 常见命令候选；探测不到不装不猜，如实登记。
DECLARED_TOOL_CANDIDATES = {
    'ocr-tool': ['tesseract', 'ocrmypdf', 'paddleocr'],
    'pdf-text-tool': ['pdftotext', 'mutool'],
    'pdf-render-tool': ['pdftoppm', 'mutool', 'gs'],
    'office-renderer': ['libreoffice', 'soffice'],
    'latex-compiler': ['pdflatex', 'xelatex', 'tectonic'],
    'font-discovery': ['fc-list'],
}
MODULE_CANDIDATES = {
    'scientific-python': ['numpy', 'scipy', 'matplotlib', 'PIL'],
    'pdf-python-optional': ['pypdf', 'fitz', 'pdfplumber'],
}


def probe_tools(resources_yaml=None):
    out = {'resources_yaml_found': False, 'resources_yaml_path': None,
           'commands': {}, 'modules': {}, 'principles':
           '声明预装工具优先；未声明库只作可选增强；探测失败如实登记，不虚构可用性。'}
    # 找 resources.yaml（运行时相对路径优先）
    candidates = [resources_yaml] if resources_yaml else []
    candidates += ['environment/resources.yaml', '/input/environment/resources.yaml',
                   '../environment/resources.yaml']
    for c in candidates:
        if c and os.path.isfile(c):
            out['resources_yaml_found'] = True
            out['resources_yaml_path'] = c
            try:
                out['resources_yaml_text'] = open(c, encoding='utf-8').read()[:4000]
            except Exception as e:
                out['resources_yaml_error'] = str(e)
            break
    for tool, cmds in sorted(DECLARED_TOOL_CANDIDATES.items()):
        found = []
        for cmd in cmds:
            p = shutil.which(cmd)
            if p:
                found.append({'cmd': cmd, 'path': p})
        out['commands'][tool] = {'available': bool(found), 'found': found,
                                 'candidates': cmds}
    for group, mods in sorted(MODULE_CANDIDATES.items()):
        res = {}
        for m in mods:
            try:
                mod = __import__(m)
                res[m] = {'available': True,
                          'version': getattr(mod, '__version__', 'unknown')}
            except Exception:
                res[m] = {'available': False}
        out['modules'][group] = res
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', action='append', default=[])
    ap.add_argument('--out', default='.')
    ap.add_argument('--probe-only', action='store_true')
    ap.add_argument('--resources-yaml', default=None)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    probe = probe_tools(a.resources_yaml)
    with open(os.path.join(a.out, 'tool_probe.json'), 'w', encoding='utf-8') as fh:
        json.dump(probe, fh, ensure_ascii=False, indent=1)

    if a.probe_only:
        print('tool_probe: commands_available=%s modules=%s' % (
            sorted(k for k, v in probe['commands'].items() if v['available']),
            {g: sorted(m for m, r in ms.items() if r['available'])
             for g, ms in probe['modules'].items()}))
        return 0

    if not a.image:
        print('[FATAL] 未提供 --image（必做对象图片）')
        return 2
    metas = [probe_image(p) for p in a.image]
    with open(os.path.join(a.out, 'image_meta.json'), 'w', encoding='utf-8') as fh:
        json.dump({'images': metas}, fh, ensure_ascii=False, indent=1)
    bad = [m for m in metas if not m['readable']]
    for m in metas:
        if m['readable']:
            print('image=%s format=%s %dx%d bytes=%d' % (
                m['file'], m['format'], m['width'], m['height'], m['bytes']))
        else:
            print('image=%s UNREADABLE error=%s' % (m['file'], m.get('error')))
    if bad:
        print('[FATAL] %d 张图片不可读/损坏 → status=failed，不编造数值' % len(bad))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())