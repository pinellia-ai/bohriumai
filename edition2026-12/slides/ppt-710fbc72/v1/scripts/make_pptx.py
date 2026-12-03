#!/usr/bin/env python3
"""make_pptx.py — 纯标准库最小 OOXML pptx 构建器（演示与运行时降级共用）。

用途：无 python-pptx 环境下真实构建/解析可编辑 pptx（母版→版式→占位符三级继承、
主题字体/色、图片等比缩放、页脚页码、备注）。构建产物是真实 ZIP+XML，可被
PowerPoint/WPS 打开（最小合规包），也被本 Skill 审计器真实解析核验。
仅用于演示与降级路径；正式运行优先 python-pptx（如环境提供）。

构建接口:
  build_deck(path, spec) — spec 见 build_demo 用法；全部尺寸 EMU（914400/inch）。
解析接口:
  parse_deck(path) — 返回 {masters, layouts, theme, slides:[{idx, layout_rid,
      layout_name, shapes:[{ph_type, ph_idx, text, x, y, cx, cy, font_sz, color,
      font_ref}], pics:[{rid, x, y, cx, cy, src_rect}], footer, page_number}],
      notes:{idx: text}, media:[names], rels}
"""
import os
import re
import zipfile
import xml.etree.ElementTree as ET

EMU_IN = 914400
NS = {
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'rel': 'http://schemas.openxmlformats.org/package/2006/relationships',
    'ct': 'http://schemas.openxmlformats.org/package/2006/content-types',
}
for k, v in NS.items():
    ET.register_namespace(k if k not in ('rel', 'ct') else '', v)
ET.register_namespace('', NS['p'])


def _strip_ns_attrs(el):
    """删除显式 xmlns:* 属性（ElementTree 按 register_namespace 自动声明，
    手动再加会重复属性导致 XML 不可解析）。"""
    for k in list(el.attrib):
        if k.startswith('xmlns:') or k == 'xmlns':
            del el.attrib[k]
    return el

SLIDE_W = 12192000  # 13.333in 16:9
SLIDE_H = 6858000


def q(tag):
    pfx, local = tag.split(':')
    return '{%s}%s' % (NS[pfx], local)


def _el(tag, attrs=None, text=None):
    e = ET.Element(q(tag), attrs or {})
    if text is not None:
        e.text = text
    return _strip_ns_attrs(e)


def _sub(parent, tag, attrs=None, text=None):
    e = ET.SubElement(parent, q(tag), attrs or {})
    if text is not None:
        e.text = text
    return e


def _xml_str(root):
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(root, encoding='unicode')


def _sp_tree(shapes_xml):
    """shapes_xml: 已构建的 p:sp/p:pic 元素列表 → spTree。"""
    root = _el('p:sld', {'xmlns:a': NS['a'], 'xmlns:r': NS['r'], 'xmlns:p': NS['p']})
    cSld = _sub(root, 'p:cSld')
    spTree = _sub(cSld, 'p:spTree')
    nv = _sub(spTree, 'p:nvGrpSpPr')
    _sub(nv, 'p:cNvPr', {'id': '1', 'name': ''})
    _sub(nv, 'p:cNvGrpSpPr')
    _sub(nv, 'p:nvPr')
    grp = _sub(spTree, 'p:grpSpPr')
    xfrm = _sub(grp, 'a:xfrm')
    _sub(xfrm, 'a:off', {'x': '0', 'y': '0'})
    _sub(xfrm, 'a:ext', {'cx': '0', 'cy': '0'})
    _sub(xfrm, 'a:chOff', {'x': '0', 'y': '0'})
    _sub(xfrm, 'a:chExt', {'cx': '0', 'cy': '0'})
    for s in shapes_xml:
        spTree.append(s)
    return root


def make_text_shape(sp_id, name, ph_type, ph_idx, text, x, y, cx, cy,
                    font_sz=None, color=None, font_ref=None, bold=False):
    """占位符文本形状：ph_type ∈ title/body/ctrTitle/subTitle/ftr/sldNum/dt。"""
    sp = _el('p:sp')
    nv = _sub(sp, 'p:nvSpPr')
    _sub(nv, 'p:cNvPr', {'id': str(sp_id), 'name': name})
    _sub(nv, 'p:cNvSpPr', {'txBox': '1'} if ph_type is None else {})
    nvPr = _sub(nv, 'p:nvPr')
    if ph_type is not None:
        attrs = {'type': ph_type}
        if ph_idx is not None:
            attrs['idx'] = str(ph_idx)
        _sub(nvPr, 'p:ph', attrs)
    spPr = _sub(sp, 'p:spPr')
    xfrm = _sub(spPr, 'a:xfrm')
    _sub(xfrm, 'a:off', {'x': str(int(x)), 'y': str(int(y))})
    _sub(xfrm, 'a:ext', {'cx': str(int(cx)), 'cy': str(int(cy))})
    _sub(spPr, 'a:prstGeom', {'prst': 'rect'})
    txBody = _sub(sp, 'p:txBody')
    _sub(txBody, 'a:bodyPr', {'wrap': 'square', 'rtlCol': '0'})
    _sub(txBody, 'a:lstStyle')
    for line in str(text).split('\n'):
        para = _sub(txBody, 'a:p')
        run = _sub(para, 'a:r')
        rPr = _sub(run, 'a:rPr', {'lang': 'zh-CN', 'altLang': 'en-US', 'dirty': '0'})
        if bold:
            rPr.set('b', '1')
        if font_sz is not None:
            rPr.set('sz', str(int(font_sz * 100)))
        if color:
            fill = _sub(rPr, 'a:solidFill')
            _sub(fill, 'a:srgbClr', {'val': color})
        if font_ref:
            _sub(rPr, 'a:latin', {'typeface': font_ref})
            _sub(rPr, 'a:ea', {'typeface': font_ref})
        _sub(run, 'a:t', text=line)
    return sp


def make_pic_shape(sp_id, name, rid, x, y, cx, cy, src_rect=None):
    pic = _el('p:pic')
    nv = _sub(pic, 'p:nvPicPr')
    _sub(nv, 'p:cNvPr', {'id': str(sp_id), 'name': name})
    _sub(nv, 'p:cNvPicPr')
    _sub(nv, 'p:nvPr')
    blipFill = _sub(pic, 'p:blipFill')
    blip = _sub(blipFill, 'a:blip', {q('r:embed'): rid})
    if src_rect:
        _sub(blipFill, 'a:srcRect', {k: str(v) for k, v in sorted(src_rect.items())})
    _sub(blipFill, 'a:stretch')
    spPr = _sub(pic, 'p:spPr')
    xfrm = _sub(spPr, 'a:xfrm')
    _sub(xfrm, 'a:off', {'x': str(int(x)), 'y': str(int(y))})
    _sub(xfrm, 'a:ext', {'cx': str(int(cx)), 'cy': str(int(cy))})
    _sub(spPr, 'a:prstGeom', {'prst': 'rect'})
    return pic


def build_deck(path, spec):
    """spec = {
      'theme': {'name','major_font','minor_font','accent1','dk1','lt1'},
      'masters': [{'name','layouts':[{'name','placeholders':[{'type','idx','x','y','cx','cy','font_sz'}]}]}],
      'slides': [{'layout': '版式名', 'shapes': [shape dicts], 'pics': [pic dicts],
                  'footer': str, 'page_number': int, 'notes': str}],
      'media': {name: bytes},
    }
    shape dict: {'ph_type','ph_idx','text','x','y','cx','cy','font_sz','color','font_ref','bold'}
    pic dict: {'name','media','x','y','cx','cy','src_rect'}
    """
    theme = spec['theme']
    masters = spec['masters']
    slides = spec['slides']
    media = spec.get('media') or {}

    # 版式名→(master_idx, layout_idx) 映射
    layout_index = {}
    for mi, m in enumerate(masters):
        for li, lay in enumerate(m['layouts']):
            layout_index[lay['name']] = (mi, li)

    files = {}
    # [Content_Types].xml
    ct = _el('ct:Types')
    _sub(ct, 'ct:Default', {'Extension': 'rels', 'ContentType': 'application/vnd.openxmlformats-package.relationships+xml'})
    _sub(ct, 'ct:Default', {'Extension': 'xml', 'ContentType': 'application/xml'})
    _sub(ct, 'ct:Default', {'Extension': 'png', 'ContentType': 'image/png'})
    _sub(ct, 'ct:Override', {'PartName': '/ppt/presentation.xml', 'ContentType': 'application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml'})
    for mi in range(len(masters)):
        _sub(ct, 'ct:Override', {'PartName': f'/ppt/slideMasters/slideMaster{mi+1}.xml', 'ContentType': 'application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml'})
    for mi, m in enumerate(masters):
        for li in range(len(m['layouts'])):
            _sub(ct, 'ct:Override', {'PartName': f'/ppt/slideLayouts/slideLayout{mi*10+li+1}.xml', 'ContentType': 'application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml'})
    for si in range(len(slides)):
        _sub(ct, 'ct:Override', {'PartName': f'/ppt/slides/slide{si+1}.xml', 'ContentType': 'application/vnd.openxmlformats-officedocument.presentationml.slide+xml'})
        if slides[si].get('notes'):
            _sub(ct, 'ct:Override', {'PartName': f'/ppt/notesSlides/notesSlide{si+1}.xml', 'ContentType': 'application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml'})
    _sub(ct, 'ct:Override', {'PartName': '/ppt/theme/theme1.xml', 'ContentType': 'application/vnd.openxmlformats-officedocument.theme+xml'})
    files['[Content_Types].xml'] = _xml_str(ct)

    # _rels/.rels
    rels = _el('rel:Relationships')
    _sub(rels, 'rel:Relationship', {'Id': 'rId1', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument', 'Target': 'ppt/presentation.xml'})
    files['_rels/.rels'] = _xml_str(rels)

    # presentation.xml + rels
    pres = _el('p:presentation', {'xmlns:a': NS['a'], 'xmlns:r': NS['r'], 'xmlns:p': NS['p']})
    sldMasterIdLst = _sub(pres, 'p:sldMasterIdLst')
    for mi in range(len(masters)):
        _sub(sldMasterIdLst, 'p:sldMasterId', {'id': str(2147483648 + mi), q('r:id'): f'rId{mi+1}'})
    sldIdLst = _sub(pres, 'p:sldIdLst')
    for si in range(len(slides)):
        _sub(sldIdLst, 'p:sldId', {'id': str(256 + si), q('r:id'): f'rId{len(masters)+si+1}'})
    _sub(pres, 'p:sldSz', {'cx': str(SLIDE_W), 'cy': str(SLIDE_H)})
    _sub(pres, 'p:notesSz', {'cx': str(SLIDE_H), 'cy': str(SLIDE_W)})
    files['ppt/presentation.xml'] = _xml_str(pres)
    prels = _el('rel:Relationships')
    for mi in range(len(masters)):
        _sub(prels, 'rel:Relationship', {'Id': f'rId{mi+1}', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster', 'Target': f'slideMasters/slideMaster{mi+1}.xml'})
    for si in range(len(slides)):
        _sub(prels, 'rel:Relationship', {'Id': f'rId{len(masters)+si+1}', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide', 'Target': f'slides/slide{si+1}.xml'})
    _sub(prels, 'rel:Relationship', {'Id': f'rId{len(masters)+len(slides)+1}', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme', 'Target': 'theme/theme1.xml'})
    files['ppt/_rels/presentation.xml.rels'] = _xml_str(prels)

    # theme1.xml
    th = _el('a:theme', {'xmlns:a': NS['a'], 'name': theme.get('name', 'DemoTheme')})
    elems = _sub(th, 'a:themeElements')
    clrScheme = _sub(elems, 'a:clrScheme', {'name': theme.get('name', 'DemoTheme')})
    for slot, key in (('dk1', 'dk1'), ('lt1', 'lt1'), ('accent1', 'accent1')):
        c = _sub(clrScheme, f'a:{slot}')
        _sub(c, 'a:srgbClr', {'val': theme.get(key, '000000')})
    fontScheme = _sub(elems, 'a:fontScheme', {'name': theme.get('name', 'DemoTheme')})
    major = _sub(fontScheme, 'a:majorFont')
    _sub(major, 'a:latin', {'typeface': theme.get('major_font', 'Calibri')})
    _sub(major, 'a:ea', {'typeface': theme.get('major_font', 'Calibri')})
    minor = _sub(fontScheme, 'a:minorFont')
    _sub(minor, 'a:latin', {'typeface': theme.get('minor_font', 'Calibri')})
    _sub(minor, 'a:ea', {'typeface': theme.get('minor_font', 'Calibri')})
    _sub(elems, 'a:fmtScheme', {'name': 'Office'})
    files['ppt/theme/theme1.xml'] = _xml_str(th)

    # masters + layouts
    for mi, m in enumerate(masters):
        mroot = _el('p:sldMaster', {'xmlns:a': NS['a'], 'xmlns:r': NS['r'], 'xmlns:p': NS['p']})
        mcSld = _sub(mroot, 'p:cSld', {'name': m.get('name', f'Master{mi+1}')})
        mtree = _sub(mcSld, 'p:spTree')
        nv = _sub(mtree, 'p:nvGrpSpPr')
        _sub(nv, 'p:cNvPr', {'id': '1', 'name': ''})
        _sub(nv, 'p:cNvGrpSpPr')
        _sub(nv, 'p:nvPr')
        _sub(mtree, 'p:grpSpPr')
        clrMap = _sub(mroot, 'p:clrMap', {'bg1': 'lt1', 'tx1': 'dk1', 'bg2': 'lt2', 'tx2': 'dk2',
                                          'accent1': 'accent1', 'hlink': 'hlink', 'folHlink': 'folHlink'})
        layIdLst = _sub(mroot, 'p:sldLayoutIdLst')
        for li in range(len(m['layouts'])):
            _sub(layIdLst, 'p:sldLayoutId', {'id': str(2147483649 + mi * 10 + li), q('r:id'): f'rId{li+1}'})
        files[f'ppt/slideMasters/slideMaster{mi+1}.xml'] = _xml_str(mroot)
        mrels = _el('rel:Relationships')
        for li in range(len(m['layouts'])):
            _sub(mrels, 'rel:Relationship', {'Id': f'rId{li+1}', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout', 'Target': f'../slideLayouts/slideLayout{mi*10+li+1}.xml'})
        _sub(mrels, 'rel:Relationship', {'Id': f'rId{len(m["layouts"])+1}', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme', 'Target': '../theme/theme1.xml'})
        files[f'ppt/slideMasters/_rels/slideMaster{mi+1}.xml.rels'] = _xml_str(mrels)

        for li, lay in enumerate(m['layouts']):
            lroot = _el('p:sldLayout', {'xmlns:a': NS['a'], 'xmlns:r': NS['r'], 'xmlns:p': NS['p'], 'type': lay.get('type', 'cust')})
            lcSld = _sub(lroot, 'p:cSld', {'name': lay['name']})
            ltree = _sub(lcSld, 'p:spTree')
            nv = _sub(ltree, 'p:nvGrpSpPr')
            _sub(nv, 'p:cNvPr', {'id': '1', 'name': ''})
            _sub(nv, 'p:cNvGrpSpPr')
            _sub(nv, 'p:nvPr')
            _sub(ltree, 'p:grpSpPr')
            for pi, ph in enumerate(lay.get('placeholders') or []):
                ltree.append(make_text_shape(pi + 2, ph.get('name', f'ph{pi}'), ph['type'], ph.get('idx'),
                                             ph.get('prompt', ''), ph['x'], ph['y'], ph['cx'], ph['cy'],
                                             font_sz=ph.get('font_sz')))
            files[f'ppt/slideLayouts/slideLayout{mi*10+li+1}.xml'] = _xml_str(lroot)
            lrels = _el('rel:Relationships')
            _sub(lrels, 'rel:Relationship', {'Id': 'rId1', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster', 'Target': f'../slideMasters/slideMaster{mi+1}.xml'})
            files[f'ppt/slideLayouts/_rels/slideLayout{mi*10+li+1}.xml.rels'] = _xml_str(lrels)

    # slides + notes + media rels
    for si, s in enumerate(slides):
        mi, li = layout_index[s['layout']]
        shapes = []
        sp_id = 2
        for sh in s.get('shapes') or []:
            shapes.append(make_text_shape(sp_id, sh.get('name', f'sp{sp_id}'), sh.get('ph_type'), sh.get('ph_idx'),
                                          sh.get('text', ''), sh['x'], sh['y'], sh['cx'], sh['cy'],
                                          font_sz=sh.get('font_sz'), color=sh.get('color'),
                                          font_ref=sh.get('font_ref'), bold=sh.get('bold', False)))
            sp_id += 1
        pic_rids = []
        for pi, pc in enumerate(s.get('pics') or []):
            rid = f'rId{pi+2}'
            pic_rids.append((rid, pc['media']))
            shapes.append(make_pic_shape(sp_id, pc.get('name', f'pic{sp_id}'), rid,
                                         pc['x'], pc['y'], pc['cx'], pc['cy'], pc.get('src_rect')))
            sp_id += 1
        if s.get('footer') is not None:
            shapes.append(make_text_shape(sp_id, 'Footer', 'ftr', None, s['footer'],
                                          457200, 6400800, 8229600, 365125, font_sz=10))
            sp_id += 1
        if s.get('page_number') is not None:
            shapes.append(make_text_shape(sp_id, 'SlideNumber', 'sldNum', None, str(s['page_number']),
                                          11277600, 6400800, 609600, 365125, font_sz=10))
            sp_id += 1
        files[f'ppt/slides/slide{si+1}.xml'] = _xml_str(_sp_tree(shapes))
        srels = _el('rel:Relationships')
        _sub(srels, 'rel:Relationship', {'Id': 'rId1', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout', 'Target': f'../slideLayouts/slideLayout{mi*10+li+1}.xml'})
        for rid, mname in pic_rids:
            _sub(srels, 'rel:Relationship', {'Id': rid, 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image', 'Target': f'../media/{mname}'})
        if s.get('notes'):
            _sub(srels, 'rel:Relationship', {'Id': 'rIdN', 'Type': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide', 'Target': f'../notesSlides/notesSlide{si+1}.xml'})
            nroot = _el('p:notes', {'xmlns:a': NS['a'], 'xmlns:r': NS['r'], 'xmlns:p': NS['p']})
            ncSld = _sub(nroot, 'p:cSld')
            ntree = _sub(ncSld, 'p:spTree')
            nv = _sub(ntree, 'p:nvGrpSpPr')
            _sub(nv, 'p:cNvPr', {'id': '1', 'name': ''})
            _sub(nv, 'p:cNvGrpSpPr')
            _sub(nv, 'p:nvPr')
            _sub(ntree, 'p:grpSpPr')
            ntree.append(make_text_shape(2, 'NotesPlaceholder', 'body', None, s['notes'],
                                         457200, 457200, 5943600, 5943600, font_sz=12))
            files[f'ppt/notesSlides/notesSlide{si+1}.xml'] = _xml_str(nroot)
        files[f'ppt/slides/_rels/slide{si+1}.xml.rels'] = _xml_str(srels)

    for mname, blob in sorted(media.items()):
        files[f'ppt/media/{mname}'] = blob

    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(files):
            zf.writestr(name, files[name])
    return path


def parse_deck(path):
    """真实解析 pptx（zipfile+ElementTree），返回结构化事实。"""
    out = {'masters': [], 'layouts': [], 'theme': {}, 'slides': [], 'notes': {},
           'media': [], 'slide_size': None, 'errors': []}
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        out['errors'].append(f'zip_unreadable:{e}')
        return out
    with zf:
        names = zf.namelist()
        out['media'] = sorted(n.split('/')[-1] for n in names if n.startswith('ppt/media/'))

        def read_xml(name):
            try:
                return ET.fromstring(zf.read(name))
            except KeyError:
                return None
            except ET.ParseError as e:
                out['errors'].append(f'xml_parse_error:{name}:{e}')
                return None

        def read_rels(part):
            d, b = part.rsplit('/', 1)
            root = read_xml(f'{d}/_rels/{b}.rels')
            rels = {}
            if root is not None:
                for rel in root.findall(q('rel:Relationship')):
                    rels[rel.get('Id')] = {'type': rel.get('Type', '').split('/')[-1], 'target': rel.get('Target')}
            return rels

        # theme
        th = read_xml('ppt/theme/theme1.xml')
        if th is not None:
            elems = th.find(q('a:themeElements'))
            if elems is not None:
                fs = elems.find(q('a:fontScheme'))
                if fs is not None:
                    maj = fs.find(q('a:majorFont'))
                    mino = fs.find(q('a:minorFont'))
                    out['theme']['major_font'] = maj.find(q('a:latin')).get('typeface') if maj is not None and maj.find(q('a:latin')) is not None else None
                    out['theme']['minor_font'] = mino.find(q('a:latin')).get('typeface') if mino is not None and mino.find(q('a:latin')) is not None else None
                cs = elems.find(q('a:clrScheme'))
                if cs is not None:
                    for slot in ('dk1', 'lt1', 'accent1'):
                        c = cs.find(q(f'a:{slot}'))
                        if c is not None:
                            srgb = c.find(q('a:srgbClr'))
                            out['theme'][slot] = srgb.get('val') if srgb is not None else None

        # presentation slide size
        pres = read_xml('ppt/presentation.xml')
        if pres is not None:
            sz = pres.find(q('p:sldSz'))
            if sz is not None:
                out['slide_size'] = (int(sz.get('cx', 0)), int(sz.get('cy', 0)))

        # masters
        for name in sorted(n for n in names if re.match(r'ppt/slideMasters/slideMaster\d+\.xml$', n)):
            root = read_xml(name)
            if root is None:
                continue
            cSld = root.find(q('p:cSld'))
            out['masters'].append({'part': name, 'name': cSld.get('name') if cSld is not None else None})

        # layouts（含占位符结构）
        for name in sorted(n for n in names if re.match(r'ppt/slideLayouts/slideLayout\d+\.xml$', n)):
            root = read_xml(name)
            if root is None:
                continue
            cSld = root.find(q('p:cSld'))
            rels = read_rels(name)
            master_target = next((v['target'] for v in rels.values() if v['type'] == 'slideMaster'), None)
            phs = []
            tree = cSld.find(q('p:spTree')) if cSld is not None else None
            if tree is not None:
                for sp in tree.findall(q('p:sp')):
                    nv = sp.find(q('p:nvSpPr'))
                    ph = nv.find(q('p:nvPr')).find(q('p:ph')) if nv is not None and nv.find(q('p:nvPr')) is not None else None
                    if ph is None:
                        continue
                    spPr = sp.find(q('p:spPr'))
                    xfrm = spPr.find(q('a:xfrm')) if spPr is not None else None
                    off = xfrm.find(q('a:off')) if xfrm is not None else None
                    ext = xfrm.find(q('a:ext')) if xfrm is not None else None
                    tx = sp.find(q('p:txBody'))
                    sz = None
                    if tx is not None:
                        rPr = tx.find('.//' + q('a:rPr'))
                        if rPr is not None and rPr.get('sz'):
                            sz = int(rPr.get('sz')) / 100.0
                    phs.append({'type': ph.get('type'), 'idx': ph.get('idx'),
                                'x': int(off.get('x')) if off is not None else None,
                                'y': int(off.get('y')) if off is not None else None,
                                'cx': int(ext.get('cx')) if ext is not None else None,
                                'cy': int(ext.get('cy')) if ext is not None else None,
                                'font_sz': sz})
            out['layouts'].append({'part': name, 'name': cSld.get('name') if cSld is not None else None,
                                   'type': root.get('type'), 'master_target': master_target, 'placeholders': phs})

        # slides
        slide_names = sorted((n for n in names if re.match(r'ppt/slides/slide\d+\.xml$', n)),
                             key=lambda n: int(re.search(r'(\d+)', n).group(1)))
        for name in slide_names:
            idx = int(re.search(r'(\d+)', name).group(1))
            root = read_xml(name)
            if root is None:
                continue
            rels = read_rels(name)
            layout_target = next((v['target'] for v in rels.values() if v['type'] == 'slideLayout'), None)
            layout_name = None
            if layout_target:
                lp = 'ppt/slideLayouts/' + layout_target.split('/')[-1]
                lroot = read_xml(lp)
                if lroot is not None:
                    lc = lroot.find(q('p:cSld'))
                    layout_name = lc.get('name') if lc is not None else None
            shapes, pics = [], []
            footer, page_number = None, None
            tree = root.find(q('p:cSld')).find(q('p:spTree'))
            for sp in tree.findall(q('p:sp')):
                nv = sp.find(q('p:nvSpPr'))
                nvPr = nv.find(q('p:nvPr')) if nv is not None else None
                ph = nvPr.find(q('p:ph')) if nvPr is not None else None
                ph_type = ph.get('type') if ph is not None else None
                ph_idx = ph.get('idx') if ph is not None else None
                spPr = sp.find(q('p:spPr'))
                xfrm = spPr.find(q('a:xfrm')) if spPr is not None else None
                off = xfrm.find(q('a:off')) if xfrm is not None else None
                ext = xfrm.find(q('a:ext')) if xfrm is not None else None
                tx = sp.find(q('p:txBody'))
                texts, szs, colors, fonts = [], [], [], []
                if tx is not None:
                    for t in tx.findall('.//' + q('a:t')):
                        texts.append(t.text or '')
                    for rPr in tx.findall('.//' + q('a:rPr')):
                        if rPr.get('sz'):
                            szs.append(int(rPr.get('sz')) / 100.0)
                        sf = rPr.find(q('a:solidFill'))
                        if sf is not None:
                            srgb = sf.find(q('a:srgbClr'))
                            if srgb is not None:
                                colors.append(srgb.get('val'))
                        lat = rPr.find(q('a:latin'))
                        if lat is not None:
                            fonts.append(lat.get('typeface'))
                text = '\n'.join(texts)
                rec = {'ph_type': ph_type, 'ph_idx': ph_idx, 'text': text,
                       'x': int(off.get('x')) if off is not None else None,
                       'y': int(off.get('y')) if off is not None else None,
                       'cx': int(ext.get('cx')) if ext is not None else None,
                       'cy': int(ext.get('cy')) if ext is not None else None,
                       'font_sz': min(szs) if szs else None, 'colors': sorted(set(colors)),
                       'font_refs': sorted(set(fonts))}
                if ph_type == 'ftr':
                    footer = text
                elif ph_type == 'sldNum':
                    page_number = text
                shapes.append(rec)
            for pic in tree.findall(q('p:pic')):
                nv = pic.find(q('p:nvPicPr'))
                cNvPr = nv.find(q('p:cNvPr')) if nv is not None else None
                blipFill = pic.find(q('p:blipFill'))
                blip = blipFill.find(q('a:blip')) if blipFill is not None else None
                rid = blip.get(q('r:embed')) if blip is not None else None
                srcRect = blipFill.find(q('a:srcRect')) if blipFill is not None else None
                spPr = pic.find(q('p:spPr'))
                xfrm = spPr.find(q('a:xfrm')) if spPr is not None else None
                off = xfrm.find(q('a:off')) if xfrm is not None else None
                ext = xfrm.find(q('a:ext')) if xfrm is not None else None
                target = rels.get(rid, {}).get('target', '')
                pics.append({'name': cNvPr.get('name') if cNvPr is not None else None,
                             'rid': rid, 'media': target.split('/')[-1] if target else None,
                             'x': int(off.get('x')) if off is not None else None,
                             'y': int(off.get('y')) if off is not None else None,
                             'cx': int(ext.get('cx')) if ext is not None else None,
                             'cy': int(ext.get('cy')) if ext is not None else None,
                             'src_rect': {k: int(v) for k, v in sorted(srcRect.attrib.items())} if srcRect is not None else None})
            out['slides'].append({'idx': idx, 'part': name, 'layout_target': layout_target,
                                  'layout_name': layout_name, 'shapes': shapes, 'pics': pics,
                                  'footer': footer, 'page_number': page_number})
            # notes
            notes_target = next((v['target'] for v in rels.values() if v['type'] == 'notesSlide'), None)
            if notes_target:
                nroot = read_xml('ppt/notesSlides/' + notes_target.split('/')[-1])
                if nroot is not None:
                    ntexts = [t.text or '' for t in nroot.findall('.//' + q('a:t'))]
                    out['notes'][idx] = '\n'.join(ntexts)
    return out


def png_size(blob):
    """从 PNG IHDR 读真实宽高（纯标准库）。"""
    if blob[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    import struct
    w, h = struct.unpack('>II', blob[16:24])
    return w, h


def make_png(width, height, rgb=(200, 200, 200)):
    """生成真实纯色 PNG（演示图表占位，明示非正式图）。"""
    import struct
    import zlib

    def chunk(typ, data):
        c = struct.pack('>I', len(data)) + typ + data
        return c + struct.pack('>I', zlib.crc32(typ + data) & 0xffffffff)

    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    row = b'\x00' + bytes(rgb) * width
    idat = zlib.compress(row * height)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', idat) + chunk(b'IEND', b'')
