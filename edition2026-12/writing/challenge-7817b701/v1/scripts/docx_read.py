#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯标准库 .docx 读取层：正文 / 表格 / 黄色高亮 / 原生批注 / 编辑保护。

为什么自己写而不用 python-docx：
  本题运行环境 resources 未声明 python-docx，不能赌它存在。
  .docx 就是 zip + OOXML，标准库 zipfile + xml.etree 足够读出本题需要的
  全部信息，且**零依赖**，评测环境一定跑得起来。

本题必须读到的东西（缺一项就定位不到编辑目标）：
  1. 段落有序列表与段内 run 切分 —— 用于精确回查"第几段第几个字"
  2. **黄色高亮**（w:highlight val="yellow"，也认 w:shd 黄底）—— 题面说
     "黄色高亮定位具体表达"，这是定位 E01–E08 的关键信号
  3. **原生批注**（word/comments.xml + commentRangeStart/End）——
     input.json 明确要求"读取 Word 正文、表格及原生批注"
  4. 表格单元格文本（作者要求常写在表里）
  5. 编号标记 E01..E09（正文里、批注里、高亮里都可能出现）
  6. 文档编辑保护 w:documentProtection（锁定范围信号）

所有输出都带**可回查定位**：para_index / char_start / char_end / source。
"""
import os
import re
import zipfile
import xml.etree.ElementTree as ET

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W}


def _t(tag):
    return '{%s}%s' % (W, tag)


def local(tag):
    return tag.split('}')[-1] if '}' in tag else tag


def is_docx(path):
    """真实嗅探，不看扩展名。"""
    try:
        with zipfile.ZipFile(path) as z:
            return 'word/document.xml' in z.namelist()
    except Exception:
        return False


def _run_text(r):
    """一个 run 的可见文本：w:t + 制表/换行占位。"""
    out = []
    for el in r.iter():
        t = local(el.tag)
        if t == 't':
            out.append(el.text or '')
        elif t == 'tab':
            out.append('\t')
        elif t in ('br', 'cr'):
            out.append('\n')
    return ''.join(out)


def _run_highlight(r):
    """run 的高亮/底纹颜色。返回 None 或颜色名/十六进制。"""
    for rpr in r.findall(_t('rPr')):
        h = rpr.find(_t('highlight'))
        if h is not None:
            v = h.get(_t('val'))
            if v and v != 'none':
                return v
        shd = rpr.find(_t('shd'))
        if shd is not None:
            fill = (shd.get(_t('fill')) or '').lower()
            # 黄底：FFFF00 / FFFF99 / FFF2CC 等，按 RGB 判黄而不是死列字符串
            if re.fullmatch(r'[0-9a-f]{6}', fill):
                rr, gg, bb = (int(fill[i:i + 2], 16) for i in (0, 2, 4))
                if rr > 180 and gg > 170 and bb < 170 and (rr + gg) / 2 - bb > 50:
                    return 'shd:' + fill
    return None


def _para_style(p):
    ppr = p.find(_t('pPr'))
    if ppr is None:
        return None
    st = ppr.find(_t('pStyle'))
    return st.get(_t('val')) if st is not None else None


def read_docx(path):
    """读出全篇结构。返回 dict，所有定位可回查。

    paragraphs: [{index, text, style, runs:[{text,start,end,highlight}],
                  highlights:[{text,start,end,color}], comment_ids:[...]}]
    tables:     [{index, rows:[[cell_text,...]]}]
    comments:   [{id, author, date, text, anchored_para, anchored_text}]
    protection: {...} 或 None
    """
    if not is_docx(path):
        raise ValueError('不是合法 .docx（zip 内无 word/document.xml）: %s' % path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        doc = ET.fromstring(z.read('word/document.xml'))
        comments_xml = (ET.fromstring(z.read('word/comments.xml'))
                        if 'word/comments.xml' in names else None)
        # **编辑保护写在 word/settings.xml，不在 document.xml**
        # （实测踩过的坑：只扫 document.xml 会让保护稿检出 False）。
        settings_xml = (ET.fromstring(z.read('word/settings.xml'))
                        if 'word/settings.xml' in names else None)

    # ---- 批注正文
    cmap = {}
    if comments_xml is not None:
        for c in comments_xml.iter(_t('comment')):
            cid = c.get(_t('id'))
            txt = ''.join(_run_text(r) for r in c.iter(_t('r')))
            cmap[cid] = {'id': cid, 'author': c.get(_t('author')),
                         'date': c.get(_t('date')), 'text': txt,
                         'anchored_para': None, 'anchored_text': None}

    body = doc.find(_t('body'))
    paragraphs, tables = [], []
    open_comments = {}      # cid -> (para_index, char_start)

    def walk_para(p, pidx, table_ctx=None):
        runs, buf, hl, cids = [], [], [], []
        pos = 0
        for el in list(p):
            t = local(el.tag)
            if t == 'commentRangeStart':
                cid = el.get(_t('id'))
                open_comments[cid] = (pidx, pos)
                if cid not in cids:
                    cids.append(cid)
            elif t == 'commentRangeEnd':
                cid = el.get(_t('id'))
                if cid in open_comments:
                    p0, s0 = open_comments.pop(cid)
                    if cid in cmap:
                        cmap[cid]['anchored_para'] = p0
                        cmap[cid]['anchored_text'] = ''.join(buf)[s0:pos]
                if cid not in cids:
                    cids.append(cid)
            elif t == 'commentReference':
                cid = el.get(_t('id'))
                if cid and cid not in cids:
                    cids.append(cid)
            elif t == 'r':
                txt = _run_text(el)
                if not txt:
                    continue
                color = _run_highlight(el)
                runs.append({'text': txt, 'start': pos, 'end': pos + len(txt),
                             'highlight': color})
                if color:
                    hl.append({'text': txt, 'start': pos, 'end': pos + len(txt),
                               'color': color})
                buf.append(txt)
                pos += len(txt)
            elif t in ('hyperlink', 'smartTag', 'ins'):
                # 容器里还有 run，递归取（不能漏掉超链接里的引文）
                for sub in el.iter(_t('r')):
                    txt = _run_text(sub)
                    if not txt:
                        continue
                    color = _run_highlight(sub)
                    runs.append({'text': txt, 'start': pos,
                                 'end': pos + len(txt), 'highlight': color})
                    if color:
                        hl.append({'text': txt, 'start': pos,
                                   'end': pos + len(txt), 'color': color})
                    buf.append(txt)
                    pos += len(txt)
        text = ''.join(buf)
        # 相邻同色高亮 run 合并成一个连续区间（Word 常把一句话切成多个 run）
        merged = []
        for h in hl:
            if merged and merged[-1]['end'] == h['start'] and \
                    merged[-1]['color'] == h['color']:
                merged[-1]['end'] = h['end']
                merged[-1]['text'] += h['text']
            else:
                merged.append(dict(h))
        rec = {'index': pidx, 'text': text, 'style': _para_style(p),
               'runs': runs, 'highlights': merged, 'comment_ids': cids}
        if table_ctx is not None:
            rec['in_table'] = table_ctx
        paragraphs.append(rec)

    def walk_block(node, table_ctx=None):
        for el in list(node):
            t = local(el.tag)
            if t == 'p':
                walk_para(el, len(paragraphs), table_ctx)
            elif t == 'tbl':
                tidx = len(tables)
                rows = []
                for tr in el.findall(_t('tr')):
                    cells = []
                    for tc in tr.findall(_t('tc')):
                        cbuf = []
                        for p in tc.findall(_t('p')):
                            walk_para(p, len(paragraphs),
                                      {'table': tidx, 'row': len(rows),
                                       'col': len(cells)})
                            cbuf.append(paragraphs[-1]['text'])
                        cells.append('\n'.join(cbuf))
                    rows.append(cells)
                tables.append({'index': tidx, 'rows': rows})
            elif t == 'sdt':
                c = el.find(_t('sdtContent'))
                if c is not None:
                    walk_block(c, table_ctx)

    if body is not None:
        walk_block(body)

    prot = None
    for src in (settings_xml, doc):
        if src is None:
            continue
        for el in src.iter():
            if local(el.tag) == 'documentProtection':
                prot = {k.split('}')[-1]: v for k, v in el.attrib.items()}
                prot['source'] = ('word/settings.xml' if src is settings_xml
                                  else 'word/document.xml')
                break
        if prot:
            break

    full = '\n'.join(p['text'] for p in paragraphs)
    return {'path': os.path.abspath(path), 'paragraphs': paragraphs,
            'tables': tables, 'comments': list(cmap.values()),
            'protection': prot, 'full_text': full,
            'para_count': len(paragraphs)}


# ------------------------------------------------------------ 编辑目标定位
TARGET_RE = re.compile(r'\bE(\d{2})\b')


def find_targets(doc, id_prefix='E'):
    """定位编号编辑目标 E01..E09。

    三个来源都要找（题面：黄色高亮定位具体表达，编号可能在正文或批注里）：
      ① 段落正文里的编号
      ② 批注文本里的编号（锚定到被批注的段落）
      ③ 高亮区间（无编号但有高亮的段，登记为待人工确认，不猜编号）

    **绝不靠"第几段就是 E0几"的顺序假设** —— 顺序假设一旦错位，
    整份改写会改错段落，属重大错误。编号必须真实出现在材料里。
    """
    rx = re.compile(r'\b%s(\d{2})\b' % re.escape(id_prefix))
    found = {}
    for p in doc['paragraphs']:
        for m in rx.finditer(p['text']):
            tid = '%s%s' % (id_prefix, m.group(1))
            rec = found.setdefault(tid, {'id': tid, 'paras': [], 'sources': [],
                                         'mention_only': []})
            # **区分"目标定义处"与"要求提及处"**（实测踩过的坑）：
            #   作者要求表里写着「仅改 E01—E08」「E01 例外」，
            #   这些段落**提到了编号但不是编辑目标本身**。
            #   若把它们当目标段落，改写就会改到作者要求上 —— 改错对象。
            # 判据（按真实位置与语境，不靠猜）：
            #   ① 在表格里的编号 → 一律视为要求提及（作者要求常写在表里）
            #   ② 编号出现在段首（允许前导空白）→ 目标定义处
            #   ③ 段内非段首、且该段含范围/要求关键词 → 要求提及
            #   ④ 其余非段首出现 → 登记为 mention，不混入目标正文
            at_start = p['text'][:m.start()].strip() == ''
            in_table = 'in_table' in p
            req_kw = ('仅改', '只改', '范围', '例外', '锁定', '要求', '不得',
                      'only edit', 'scope', 'exception', 'lock')
            looks_req = any(k in p['text'].lower() or k in p['text']
                            for k in req_kw)
            is_def = at_start and not in_table
            if is_def:
                if p['index'] not in rec['paras']:
                    rec['paras'].append(p['index'])
                rec['sources'].append({'kind': 'body', 'para': p['index'],
                                       'char_start': m.start(),
                                       'char_end': m.end(), 'role': 'definition'})
            else:
                rec['mention_only'].append(
                    {'kind': 'table' if in_table else 'body_mention',
                     'para': p['index'], 'text': p['text'][:200],
                     'looks_requirement': bool(looks_req or in_table)})
    for c in doc['comments']:
        for m in rx.finditer(c['text'] or ''):
            tid = '%s%s' % (id_prefix, m.group(1))
            rec = found.setdefault(tid, {'id': tid, 'paras': [], 'sources': [],
                                         'mention_only': []})
            pi = c['anchored_para']
            # 批注锚定的段落就是编辑目标（批注是编辑委托的载体）
            if pi is not None and pi not in rec['paras']:
                rec['paras'].append(pi)
            rec['sources'].append({'kind': 'comment', 'comment_id': c['id'],
                                   'para': pi, 'role': 'delegation',
                                   'text': (c['text'] or '')[:300]})
    out = []
    for tid in sorted(found):
        rec = found[tid]
        rec['paras'].sort()
        rec['text'] = '\n'.join(doc['paragraphs'][i]['text']
                                for i in rec['paras']
                                if i < len(doc['paragraphs']))
        rec['highlights'] = [h for i in rec['paras']
                             for h in doc['paragraphs'][i]['highlights']]
        rec['delegations'] = [s['text'] for s in rec['sources']
                              if s.get('role') == 'delegation']
        # 只被提及、没有定义处的编号 → 如实标记，**不猜它在哪一段**
        rec['located'] = bool(rec['paras'])
        out.append(rec)
    return out


def yellow_highlights(doc):
    """所有黄色高亮区间（含 shd 黄底），带段落定位。"""
    out = []
    for p in doc['paragraphs']:
        for h in p['highlights']:
            c = str(h['color']).lower()
            if c == 'yellow' or c.startswith('shd:'):
                out.append({'para': p['index'], 'text': h['text'],
                            'start': h['start'], 'end': h['end'],
                            'color': h['color']})
    return out


def author_requirements(doc):
    """从批注/表格/含关键词段落里提取作者要求与锁定范围（如实登记来源）。"""
    keys = ('锁定', '不得修改', '保留原', '仅改', '只改', '范围', '要求',
            'lock', 'do not modify', 'keep', 'only edit', 'scope')
    out = []
    for c in doc['comments']:
        t = c['text'] or ''
        if any(k in t.lower() or k in t for k in keys):
            out.append({'source': 'comment', 'id': c['id'], 'text': t,
                        'para': c['anchored_para']})
    for tb in doc['tables']:
        for ri, row in enumerate(tb['rows']):
            line = ' | '.join(row)
            if any(k in line.lower() or k in line for k in keys):
                out.append({'source': 'table', 'table': tb['index'],
                            'row': ri, 'text': line})
    for p in doc['paragraphs']:
        # **表格单元格不在这里重复收**：它们已作为整行由上面的表格分支提取。
        # 单元格同时也在 paragraphs 里，不跳过会把「候选范围 | 仅对清单内…」
        # 拆成「候选范围」「仅对清单内…」两条碎片重复登记（实测发现）。
        if 'in_table' in p:
            continue
        t = p['text']
        if any(k in t.lower() or k in t for k in keys) and len(t) < 400:
            out.append({'source': 'paragraph', 'para': p['index'], 'text': t})
    return out


if __name__ == '__main__':
    import json
    import sys
    if len(sys.argv) < 2:
        print('用法: python3 docx_read.py <file.docx> [--json]')
        sys.exit(2)
    d = read_docx(sys.argv[1])
    tg = find_targets(d)
    hl = yellow_highlights(d)
    if '--json' in sys.argv:
        print(json.dumps({'doc': d, 'targets': tg, 'highlights': hl,
                          'requirements': author_requirements(d)},
                         ensure_ascii=False, indent=1))
    else:
        print('paras=%d tables=%d comments=%d protection=%s'
              % (d['para_count'], len(d['tables']), len(d['comments']),
                 bool(d['protection'])))
        print('targets: %s' % ', '.join(t['id'] for t in tg))
        print('yellow highlights: %d' % len(hl))
        for t in tg:
            print('  %s paras=%s hl=%d' % (t['id'], t['paras'],
                                           len(t['highlights'])))