#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiff_io.py — 多页 16 位灰度 TIFF / OME-XML / PNG 纯标准库读写层。

无第三方依赖（不假设 PIL/tifffile/numpy 可用；本题 resources 只声明 harness+dataset）。

读 TIFF：
  - 字节序 II（小端）/ MM（大端）；classic TIFF magic 42（BigTIFF 43 如实报错不猜）
  - IFD 链多页；每页 tags：ImageWidth(256) ImageLength(257) BitsPerSample(258)
    Compression(259) PhotometricInterpretation(262) StripOffsets(273)
    SamplesPerPixel(277) RowsPerStrip(278) StripByteCounts(279)
    PlanarConfiguration(284) SampleFormat(339) TileWidth(322) TileLength(323)
    TileOffsets(324) TileByteCounts(325) ImageDescription(270)
  - 压缩：1 无压缩 / 5 LZW（TIFF 变体 EarlyChange=1）/ 32773 PackBits；
    其他压缩如实报错（不静默返回空图）
  - 位深 8/16/32 灰度；SampleFormat 1 uint / 2 int / 3 float

读元数据：
  - OME-XML（ImageDescription 内嵌，或输入目录 *.ome.xml / *.xml）
  - 同名 JSON（<tiff基名>.json / metadata.json）
  - PhysicalSizeX/Y + Unit（µm/um/nm/mm/cm/m）→ 统一 µm；位深；通道名与顺序

写 PNG：8bit RGB（ctype 2）真实 zlib 压缩，供 300dpi 组图与伪彩通道图。
"""
import json
import math
import os
import re
import struct
import xml.etree.ElementTree as ET
import zlib

# ---------------------------------------------------------------- TIFF 读

TAG_NAMES = {
    256: 'ImageWidth', 257: 'ImageLength', 258: 'BitsPerSample',
    259: 'Compression', 262: 'PhotometricInterpretation', 270: 'ImageDescription',
    273: 'StripOffsets', 277: 'SamplesPerPixel', 278: 'RowsPerStrip',
    279: 'StripByteCounts', 284: 'PlanarConfiguration', 339: 'SampleFormat',
    322: 'TileWidth', 323: 'TileLength', 324: 'TileOffsets', 325: 'TileByteCounts',
    282: 'XResolution', 283: 'YResolution', 296: 'ResolutionUnit',
}
TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


class TiffError(Exception):
    pass


def _unpack(fmt, buf, little):
    return struct.unpack(('<' if little else '>') + fmt, buf)


def _lzw_decode(data, early_change=1):
    """TIFF LZW 解压（码宽 9→12，EarlyChange=1）。

    口径经 libtiff 真实 LZW 数据裁判确定（10/10 逐字节相等）：
      · 扩宽判据 next_code + early_change >= (1 << width)
      · 扩宽时机在**写入新字典项之后**（解码器字典比编码器滞后一项，
        这正是 TIFF EarlyChange=1 的由来；写成"之前"会在 510/1022/2046
        处提前扩宽，导致其后所有码错位 → 报"未定义码"或静默错图）
      · KwKwK 特例只在 code == next_code 时成立，不可放宽为任意未定义码
      · 每个 strip/tile 是**独立** LZW 流（各自 CLEAR 起、EOI 止），
        必须先按 offset/count 切块再逐块解压，不能拼接后一次解
    """
    out = bytearray()
    table = {i: bytes([i]) for i in range(256)}
    CLEAR, EOI = 256, 257
    next_code = 258
    width = 9
    prev = None
    bitpos = 0
    total = len(data) * 8
    while bitpos + width <= total:
        byte_i = bitpos >> 3
        chunk = data[byte_i:byte_i + 3]
        if len(chunk) < 3:
            chunk = chunk + b'\x00' * (3 - len(chunk))
        val = (chunk[0] << 16) | (chunk[1] << 8) | chunk[2]
        code = (val >> (24 - (bitpos & 7) - width)) & ((1 << width) - 1)
        bitpos += width
        if code == CLEAR:
            table = {i: bytes([i]) for i in range(256)}
            next_code, width, prev = 258, 9, None
            continue
        if code == EOI:
            break
        if code in table:
            entry = table[code]
        elif prev is not None and code == next_code:
            entry = prev + prev[:1]
        else:
            raise TiffError('LZW 未定义码 %d（next_code=%d width=%d）：'
                            '压缩流损坏或码宽节奏不符，不静默返回空图'
                            % (code, next_code, width))
        out += entry
        if prev is not None:
            table[next_code] = prev + entry[:1]
            next_code += 1
            if next_code + early_change >= (1 << width) and width < 12:
                width += 1
        prev = entry
    return bytes(out)


def _packbits_decode(data):
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        i += 1
        if b < 128:
            cnt = b + 1
            out += data[i:i + cnt]
            i += cnt
        elif b > 128:
            cnt = 257 - b
            if i >= n:
                break
            out += bytes([data[i]]) * cnt
            i += 1
        # b == 128: no-op
    return bytes(out)


def read_tiff(path):
    """读多页 TIFF → [{width,height,bits,samples,photometric,compression,
                      sample_format,pixels(list[int] 行主序),description,tags}]。"""
    with open(path, 'rb') as fh:
        blob = fh.read()
    if len(blob) < 8:
        raise TiffError('文件过短，非 TIFF')
    bom = blob[:2]
    if bom == b'II':
        little = True
    elif bom == b'MM':
        little = False
    else:
        raise TiffError('字节序标记非法：%r' % bom)
    magic = _unpack('H', blob[2:4], little)[0]
    if magic == 43:
        raise TiffError('BigTIFF（magic 43）本工具不支持，如实报错不猜')
    if magic != 42:
        raise TiffError('TIFF magic 非法：%d' % magic)
    ifd = _unpack('I', blob[4:8], little)[0]
    pages = []
    seen = set()
    while ifd and ifd not in seen:
        seen.add(ifd)
        if ifd + 2 > len(blob):
            raise TiffError('IFD 偏移越界：%d' % ifd)
        n = _unpack('H', blob[ifd:ifd + 2], little)[0]
        tags = {}
        for k in range(n):
            off = ifd + 2 + k * 12
            if off + 12 > len(blob):
                raise TiffError('IFD 条目越界')
            tag, typ, cnt = _unpack('HHI', blob[off:off + 8], little)
            raw = blob[off + 8:off + 12]
            size = TYPE_SIZE.get(typ, 1) * cnt
            if size <= 4:
                data = raw[:size]
            else:
                vo = _unpack('I', raw, little)[0]
                if vo + size > len(blob):
                    raise TiffError('tag %d 值偏移越界' % tag)
                data = blob[vo:vo + size]
            tags[tag] = _tag_values(typ, cnt, data, little)
        nxt_off = ifd + 2 + n * 12
        nxt = _unpack('I', blob[nxt_off:nxt_off + 4], little)[0] if nxt_off + 4 <= len(blob) else 0
        pages.append(_decode_page(blob, tags, little, len(pages)))
        ifd = nxt
    if not pages:
        raise TiffError('TIFF 无有效 IFD 页')
    return pages


def _tag_values(typ, cnt, data, little):
    if typ == 2:
        return data.rstrip(b'\x00').decode('utf-8', 'replace')
    if typ == 3:
        return list(_unpack('%dH' % cnt, data[:cnt * 2], little))
    if typ in (4, 9, 13):
        return list(_unpack('%dI' % cnt, data[:cnt * 4], little))
    if typ in (1, 6, 7):
        return list(data[:cnt])
    if typ == 8:
        return list(_unpack('%dh' % cnt, data[:cnt * 2], little))
    if typ in (5, 10):
        out = []
        for i in range(cnt):
            a, b = _unpack('II', data[i * 8:i * 8 + 8], little)
            out.append(a / b if b else None)
        return out
    if typ == 11:
        return list(_unpack('%df' % cnt, data[:cnt * 4], little))
    if typ == 12:
        return list(_unpack('%dd' % cnt, data[:cnt * 8], little))
    return list(data)


def _first(tags, tag, default=None):
    v = tags.get(tag)
    if isinstance(v, list) and v:
        return v[0]
    return v if v is not None else default


def _decode_page(blob, tags, little, page_index):
    w = _first(tags, 256)
    h = _first(tags, 257)
    if not w or not h:
        raise TiffError('第 %d 页缺 ImageWidth/ImageLength' % page_index)
    bits = _first(tags, 258, 8)
    samples = _first(tags, 277, 1)
    comp = _first(tags, 259, 1)
    photo = _first(tags, 262, 1)
    sfmt = _first(tags, 339, 1)
    planar = _first(tags, 284, 1)
    if samples != 1:
        raise TiffError('第 %d 页 SamplesPerPixel=%d，本题只处理灰度单通道' % (page_index, samples))
    if bits not in (8, 16, 32):
        raise TiffError('第 %d 页位深 %d 不支持（支持 8/16/32）' % (page_index, bits))
    if planar not in (1, 2):
        raise TiffError('第 %d 页 PlanarConfiguration=%d 非法' % (page_index, planar))

    tiled = 324 in tags and 325 in tags
    if tiled:
        offsets = tags[324]
        counts = tags[325]
        tw = _first(tags, 322, w)
        th = _first(tags, 323, h)
    else:
        offsets = tags.get(273)
        counts = tags.get(279)
        tw, th = w, _first(tags, 278, h)
        if not offsets or not counts:
            raise TiffError('第 %d 页缺 StripOffsets/StripByteCounts' % page_index)
    if isinstance(offsets, int):
        offsets = [offsets]
    if isinstance(counts, int):
        counts = [counts]
    if len(offsets) != len(counts):
        raise TiffError('第 %d 页 offsets/counts 数量不符' % page_index)

    raw = bytearray()
    for off, cnt in zip(offsets, counts):
        if off + cnt > len(blob):
            raise TiffError('第 %d 页像素数据越界' % page_index)
        chunk = blob[off:off + cnt]
        if comp == 1:
            raw += chunk
        elif comp == 5:
            raw += _lzw_decode(chunk)
        elif comp == 32773:
            raw += _packbits_decode(chunk)
        elif comp in (8, 32946):
            # Deflate/ZIP（8=Adobe Deflate，32946=旧式 PKZIP）——真实 tifffile /
            # ImageJ 默认压缩之一，纯标准库 zlib 可解，不需要第三方库。
            try:
                raw += zlib.decompress(chunk)
            except zlib.error:
                # 有些写入器带 raw deflate（无 zlib 头）
                raw += zlib.decompress(chunk, -15)
        else:
            raise TiffError('第 %d 页压缩方式 %d 不支持（支持 1/5/8/32773/32946），不静默返回空图'
                            % (page_index, comp))

    bpp = bits // 8
    if tiled:
        pixels = _untile(raw, w, h, tw, th, bpp, little, bits, sfmt)
    else:
        need = w * h * bpp
        if len(raw) < need:
            raise TiffError('第 %d 页解压后字节不足：需 %d 实得 %d' % (page_index, need, len(raw)))
        pixels = _to_values(raw[:need], bits, little, sfmt)
    return {'width': w, 'height': h, 'bits': bits, 'samples': samples,
            'photometric': photo, 'compression': comp, 'sample_format': sfmt,
            'pixels': pixels, 'description': tags.get(270, ''),
            'tiled': tiled,
            'tags': {TAG_NAMES.get(k, str(k)): v for k, v in sorted(tags.items())}}


def _to_values(raw, bits, little, sfmt):
    if bits == 8:
        vals = list(raw)
        if sfmt == 2:
            vals = [v - 256 if v > 127 else v for v in vals]
        return vals
    if bits == 16:
        n = len(raw) // 2
        vals = list(_unpack('%dH' % n, raw[:n * 2], little))
        if sfmt == 2:
            vals = [v - 65536 if v > 32767 else v for v in vals]
        return vals
    n = len(raw) // 4
    if sfmt == 3:
        return list(_unpack('%df' % n, raw[:n * 4], little))
    return list(_unpack('%dI' % n, raw[:n * 4], little))


def _untile(raw, w, h, tw, th, bpp, little, bits, sfmt):
    tiles_x = (w + tw - 1) // tw
    tiles_y = (h + th - 1) // th
    out = [0] * (w * h)
    tile_bytes = tw * th * bpp
    for ti in range(tiles_x * tiles_y):
        chunk = raw[ti * tile_bytes:(ti + 1) * tile_bytes]
        if len(chunk) < tile_bytes:
            chunk = chunk + b'\x00' * (tile_bytes - len(chunk))
        vals = _to_values(chunk, bits, little, sfmt)
        tx, ty = (ti % tiles_x) * tw, (ti // tiles_x) * th
        for r in range(th):
            yy = ty + r
            if yy >= h:
                break
            for c in range(tw):
                xx = tx + c
                if xx >= w:
                    break
                out[yy * w + xx] = vals[r * tw + c]
    return out


# ---------------------------------------------------------------- 单位换算

# 统一归一到 µm（题面：物理像素尺寸及单位会随案例变化）
_UNIT_TO_UM = {
    'um': 1.0, 'µm': 1.0, 'μm': 1.0, 'micron': 1.0, 'microns': 1.0,
    'micrometer': 1.0, 'micrometers': 1.0, 'micrometre': 1.0, 'micrometres': 1.0,
    'nm': 1e-3, 'nanometer': 1e-3, 'nanometers': 1e-3, 'nanometre': 1e-3,
    'mm': 1e3, 'millimeter': 1e3, 'millimeters': 1e3, 'millimetre': 1e3,
    'cm': 1e4, 'centimeter': 1e4, 'centimetre': 1e4,
    'm': 1e6, 'meter': 1e6, 'metre': 1e6,
    'å': 1e-4, 'angstrom': 1e-4, 'a': 1e-4,
    'pm': 1e-6, 'picometer': 1e-6,
    'inch': 25400.0, 'in': 25400.0,
}


def unit_to_um(unit):
    """单位 → µm 因子；无法识别返回 None（绝不默认 µm）。"""
    if unit is None:
        return None
    u = str(unit).strip().lower().replace(' ', '')
    u = u.replace('^', '').replace('**', '')
    return _UNIT_TO_UM.get(u)


# ---------------------------------------------------------------- OME-XML

def _strip_ns(tag):
    return tag.split('}')[-1]


def parse_ome_xml(text):
    """解析 OME-XML → {pixels:{...}, channels:[...], instrument:{...}}。

    只取声明值，不臆造；缺 PhysicalSizeX/Y 或 Unit 时返回 None 供上层登记缺口。
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise TiffError('OME-XML 解析失败：%s' % str(exc)[:160])
    images = []
    for el in root.iter():
        if _strip_ns(el.tag) != 'Image':
            continue
        img = {'name': el.get('Name'), 'id': el.get('ID')}
        for ch in el.iter():
            if _strip_ns(ch.tag) == 'Channel':
                img.setdefault('channels', []).append({
                    'id': ch.get('ID'), 'name': ch.get('Name'),
                    'color': ch.get('Color'), 'samples_per_pixel': ch.get('SamplesPerPixel'),
                    'fluor': ch.get('Fluor'), 'emission': ch.get('EmissionWavelength'),
                })
            elif _strip_ns(ch.tag) == 'Pixels':
                px = {
                    'size_x': _num(ch.get('SizeX')), 'size_y': _num(ch.get('SizeY')),
                    'size_z': _num(ch.get('SizeZ')), 'size_c': _num(ch.get('SizeC')),
                    'size_t': _num(ch.get('SizeT')),
                    'type': ch.get('Type'), 'dimension_order': ch.get('DimensionOrder'),
                    'physical_size_x': _num(ch.get('PhysicalSizeX')),
                    'physical_size_y': _num(ch.get('PhysicalSizeY')),
                    'physical_size_x_unit': ch.get('PhysicalSizeXUnit'),
                    'physical_size_y_unit': ch.get('PhysicalSizeYUnit'),
                    'interleaved': ch.get('Interleaved'),
                }
                img['pixels'] = px
        images.append(img)
    if not images:
        raise TiffError('OME-XML 无 Image 元素')
    return {'images': images}


def _num(s):
    if s is None:
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def ome_type_bits(t):
    return {'uint8': 8, 'int8': 8, 'uint16': 16, 'int16': 16,
            'uint32': 32, 'int32': 32, 'float': 32, 'double': 64}.get(str(t or '').lower())


# ---------------------------------------------------------------- 元数据汇总

def find_metadata(input_dir, tiff_path, pages):
    """按优先级取元数据：OME-XML（TIFF ImageDescription 内嵌）→ 目录 *.ome.xml/*.xml
    → 同名 JSON → metadata.json。返回 (meta, source, notes)。

    meta = {physical_size_x_um, physical_size_y_um, unit_raw, bits_declared,
            channels:[{name,color}], size_x, size_y, size_c, source_detail}
    """
    notes = []
    # ① 内嵌 OME-XML
    for i, pg in enumerate(pages):
        desc = pg.get('description') or ''
        if '<OME' in desc or 'ome.xsd' in desc:
            try:
                ome = parse_ome_xml(desc)
                meta = _meta_from_ome(ome, pages, notes)
                if meta:
                    meta['source_detail'] = 'tiff_page%d_ImageDescription' % i
                    return meta, 'ome_xml_embedded', notes
            except TiffError as exc:
                notes.append('内嵌 OME-XML 解析失败：%s' % str(exc)[:120])
    # ② 目录内 XML
    xmls = sorted(f for f in os.listdir(input_dir)
                  if f.lower().endswith(('.xml', '.ome', '.ome.xml', '.ome.tiff.xml')))
    for fn in xmls:
        p = os.path.join(input_dir, fn)
        try:
            with open(p, encoding='utf-8', errors='replace') as fh:
                txt = fh.read()
        except OSError:
            continue
        if '<OME' not in txt:
            continue
        try:
            ome = parse_ome_xml(txt)
        except TiffError as exc:
            notes.append('%s 解析失败：%s' % (fn, str(exc)[:120]))
            continue
        meta = _meta_from_ome(ome, pages, notes)
        if meta:
            meta['source_detail'] = fn
            return meta, 'ome_xml_file', notes
    # ③ 同名 JSON / metadata.json
    base = os.path.splitext(os.path.basename(tiff_path))[0]
    cands = [base + '.json', base + '.ome.json', 'metadata.json', 'meta.json', 'image_meta.json']
    for fn in cands:
        p = os.path.join(input_dir, fn)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding='utf-8') as fh:
                obj = json.load(fh)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            notes.append('%s 读取失败：%s' % (fn, str(exc)[:120]))
            continue
        meta = _meta_from_json(obj, pages, notes)
        if meta:
            meta['source_detail'] = fn
            return meta, 'sidecar_json', notes
    return None, 'unavailable', notes


def _meta_from_ome(ome, pages, notes):
    imgs = ome.get('images') or []
    if not imgs:
        return None
    img = imgs[0]
    px = img.get('pixels') or {}
    ux = px.get('physical_size_x_unit')
    uy = px.get('physical_size_y_unit') or ux
    fx = unit_to_um(ux)
    fy = unit_to_um(uy)
    sx = px.get('physical_size_x')
    sy = px.get('physical_size_y')
    if sx is not None and fx is None:
        notes.append('PhysicalSizeXUnit=%r 无法识别，不默认 µm' % ux)
    if sy is not None and fy is None:
        notes.append('PhysicalSizeYUnit=%r 无法识别，不默认 µm' % uy)
    bits = ome_type_bits(px.get('type'))
    if bits and pages and bits != pages[0]['bits']:
        notes.append('OME 声明位深 %d 与 TIFF 实测 %d 不符（以 TIFF 实测为准并登记）'
                     % (bits, pages[0]['bits']))
    return {
        'physical_size_x_um': (sx * fx) if (sx is not None and fx is not None) else None,
        'physical_size_y_um': (sy * fy) if (sy is not None and fy is not None) else None,
        'unit_raw': ux, 'unit_raw_y': uy,
        'physical_size_x_raw': sx, 'physical_size_y_raw': sy,
        'bits_declared': bits, 'bits_ome_type': px.get('type'),
        'channels': img.get('channels') or [],
        'size_x': px.get('size_x'), 'size_y': px.get('size_y'),
        'size_c': px.get('size_c'), 'size_z': px.get('size_z'), 'size_t': px.get('size_t'),
        'dimension_order': px.get('dimension_order'),
        'image_name': img.get('name'),
        'all_images': len(imgs),
    }


def _meta_from_json(obj, pages, notes):
    """同名 JSON：兼容 {physical_size_x,unit,channels} 与 {pixels:{...}} 与 OME 风格键。"""
    if not isinstance(obj, dict):
        return None
    px = obj.get('pixels') if isinstance(obj.get('pixels'), dict) else obj

    def pick(*keys):
        for k in keys:
            if k in px and px[k] is not None:
                return px[k]
            if k in obj and obj[k] is not None:
                return obj[k]
        return None

    sx = _num(pick('physical_size_x', 'PhysicalSizeX', 'pixel_size_x', 'pixelSizeX'))
    sy = _num(pick('physical_size_y', 'PhysicalSizeY', 'pixel_size_y', 'pixelSizeY'))
    if sy is None:
        sy = sx
    ux = pick('physical_size_x_unit', 'PhysicalSizeXUnit', 'unit', 'units', 'pixel_unit')
    uy = pick('physical_size_y_unit', 'PhysicalSizeYUnit') or ux
    fx, fy = unit_to_um(ux), unit_to_um(uy)
    if sx is not None and fx is None:
        notes.append('JSON 单位 %r 无法识别，不默认 µm' % ux)
    chs = pick('channels', 'Channels') or []
    channels = []
    if isinstance(chs, list):
        for c in chs:
            if isinstance(c, dict):
                channels.append({'name': c.get('name') or c.get('Name'),
                                 'color': c.get('color') or c.get('Color'),
                                 'fluor': c.get('fluor') or c.get('Fluor')})
            elif isinstance(c, str):
                channels.append({'name': c, 'color': None})
    bits = pick('bits', 'bit_depth', 'BitsPerSample')
    if bits is None:
        bits = ome_type_bits(pick('type', 'Type'))
    return {
        'physical_size_x_um': (sx * fx) if (sx is not None and fx is not None) else None,
        'physical_size_y_um': (sy * fy) if (sy is not None and fy is not None) else None,
        'unit_raw': ux, 'unit_raw_y': uy,
        'physical_size_x_raw': sx, 'physical_size_y_raw': sy,
        'bits_declared': int(bits) if bits else None, 'bits_ome_type': pick('type', 'Type'),
        'channels': channels,
        'size_x': _num(pick('size_x', 'SizeX', 'width')),
        'size_y': _num(pick('size_y', 'SizeY', 'height')),
        'size_c': _num(pick('size_c', 'SizeC')),
        'dimension_order': pick('dimension_order', 'DimensionOrder'),
        'image_name': pick('name', 'Name'), 'all_images': 1,
    }


# ---------------------------------------------------------------- PNG 写

def write_png_rgb(path, width, height, rows, dpi=None):
    """写 8bit RGB PNG（ctype 2）。rows = [bytes(len=width*3)]。

    dpi 非空时写 pHYs 块（300dpi 组图必需，供导出文件与记录相符核验）。
    """
    def chunk(typ, data):
        return (struct.pack('>I', len(data)) + typ + data
                + struct.pack('>I', zlib.crc32(typ + data) & 0xffffffff))

    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    out = bytearray(b'\x89PNG\r\n\x1a\n')
    out += chunk(b'IHDR', ihdr)
    if dpi:
        ppm = int(round(dpi / 0.0254))
        out += chunk(b'pHYs', struct.pack('>IIB', ppm, ppm, 1))
    raw = bytearray()
    for r in rows:
        if len(r) != width * 3:
            raise TiffError('PNG 行字节数不符：需 %d 实得 %d' % (width * 3, len(r)))
        raw += b'\x00' + r
    out += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    out += chunk(b'IEND', b'')
    with open(path, 'wb') as fh:
        fh.write(bytes(out))
    return {'width': width, 'height': height, 'dpi': dpi, 'bytes': len(out)}


def png_phys(path):
    """读 PNG pHYs → dpi（无 pHYs 返回 None）。用于导出文件与记录对账。"""
    with open(path, 'rb') as fh:
        blob = fh.read()
    if not blob.startswith(b'\x89PNG'):
        return None
    i = 8
    while i + 8 <= len(blob):
        ln = struct.unpack('>I', blob[i:i + 4])[0]
        typ = blob[i + 4:i + 8]
        if typ == b'pHYs' and ln == 9:
            x, y, unit = struct.unpack('>IIB', blob[i + 8:i + 17])
            if unit == 1:
                return {'dpi_x': x * 0.0254, 'dpi_y': y * 0.0254, 'ppm_x': x, 'ppm_y': y}
            return {'unit': unit, 'ppm_x': x, 'ppm_y': y}
        if typ == b'IEND':
            break
        i += 12 + ln
    return None


def rgb_to_png_bytes(width, height, rows):
    """内存版 PNG（供 SVG base64 内嵌与 PDF XObject）。"""
    def chunk(typ, data):
        return (struct.pack('>I', len(data)) + typ + data
                + struct.pack('>I', zlib.crc32(typ + data) & 0xffffffff))
    out = bytearray(b'\x89PNG\r\n\x1a\n')
    out += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
    raw = bytearray()
    for r in rows:
        raw += b'\x00' + r
    out += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    out += chunk(b'IEND', b'')
    return bytes(out)