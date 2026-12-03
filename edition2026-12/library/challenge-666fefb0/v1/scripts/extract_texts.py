#!/usr/bin/env python3
"""extract_texts.py — 真实文件文本抽取（为分类/元数据审计提供 content 证据底料）

只读真实文件，绝不依据文件名/标签猜测内容。抽取路径分层：
  text  -> utf-8 直读（errors=replace，乱码登记）
  docx  -> zipfile + ElementTree 抽 word/document.xml 段落（纯标准库）
  pdf   -> pypdf 抽真实文本层；加密/无文本层如实登记，不 OCR 冒充
  其他  -> 字节头嗅探登记类型，文本置空 + extraction_status 说明

用法:
  python3 extract_texts.py --root /input/<材料目录> --out texts.json [--inventory inventory.csv]

产物: texts.json {相对路径: 抽取文本} + extraction_log.csv
      （path, kind, extraction_status, chars, note）
退出码: 0 正常（含诚实降级）/ 2 输入不可用
确定性: os.walk 排序遍历，无集合遍历进产物。
"""
import argparse
import csv
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

TEXT_EXT = {'.txt', '.md', '.csv', '.tsv', '.json', '.yaml', '.yml', '.xml',
            '.html', '.htm', '.tex', '.bib', '.ris', '.enw', '.log'}
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def sniff(path):
    try:
        with open(path, 'rb') as f:
            head = f.read(8)
    except OSError:
        return 'unreadable'
    if head.startswith(b'%PDF-'):
        return 'pdf'
    if head.startswith(b'PK\x03\x04'):
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
            if 'word/document.xml' in names:
                return 'docx'
            return 'zip'
        except zipfile.BadZipFile:
            return 'corrupt_zip'
    if head.startswith(b'\xd0\xcf\x11\xe0'):
        return 'ole_legacy'
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXT:
        return 'text'
    try:
        with open(path, 'rb') as f:
            f.read(4096).decode('utf-8')
        return 'text'
    except (OSError, UnicodeDecodeError):
        return 'binary'


def extract(path, kind):
    """返回 (text, status, note)。status: ok / encrypted / no_text_layer /
    corrupt / unreadable / binary_skipped / mojibake_replaced"""
    if kind == 'text':
        try:
            raw = open(path, 'rb').read()
        except OSError as e:
            return '', 'unreadable', str(e)
        txt = raw.decode('utf-8', errors='replace')
        note = ''
        if '\ufffd' in txt:
            note = f'replacement_chars={txt.count(chr(0xfffd))}（乱码如实登记，不猜测原文）'
            return txt, 'mojibake_replaced', note
        return txt, 'ok', ''
    if kind == 'docx':
        try:
            with zipfile.ZipFile(path) as z:
                root = ET.fromstring(z.read('word/document.xml'))
            paras = []
            for p in root.iter(f'{W}p'):
                t = ''.join(n.text or '' for n in p.iter(f'{W}t'))
                if t.strip():
                    paras.append(t)
            return '\n'.join(paras), 'ok', f'paragraphs={len(paras)}'
        except Exception as e:
            return '', 'corrupt', f'{type(e).__name__}:{e}'
    if kind == 'pdf':
        try:
            from pypdf import PdfReader
        except ImportError:
            return '', 'no_extractor', 'pypdf 不可用；不得用文件名冒充内容'
        try:
            r = PdfReader(path)
            if r.is_encrypted:
                return '', 'encrypted', '加密 PDF，无密码不解密不猜测'
            pages = []
            for i, pg in enumerate(r.pages):
                try:
                    pages.append(pg.extract_text() or '')
                except Exception as e:
                    pages.append('')
            txt = '\n'.join(pages)
            if not txt.strip():
                return '', 'no_text_layer', '扫描件/图片型 PDF，无文本层；需 OCR 时另走 OCR 并标置信度'
            return txt, 'ok', f'pages={len(r.pages)}'
        except Exception as e:
            return '', 'corrupt', f'{type(e).__name__}:{e}'
    if kind == 'corrupt_zip':
        return '', 'corrupt', 'PK 头但 zip 损坏'
    if kind == 'unreadable':
        return '', 'unreadable', '权限不足或 IO 错误'
    return '', 'binary_skipped', f'kind={kind}，无文本抽取路径，如实登记不猜测'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True)
    ap.add_argument('--out', default='texts.json')
    ap.add_argument('--log', default='extraction_log.csv')
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        print(f'INPUT_UNUSABLE root: {a.root}', file=sys.stderr)
        sys.exit(2)
    texts, rows = {}, []
    for dp, dn, fn in os.walk(a.root, followlinks=False):
        dn[:] = sorted(d for d in dn if d not in {'__pycache__', '.git'})
        for f in sorted(fn):
            if f == '.DS_Store':
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, a.root)
            kind = sniff(p)
            txt, status, note = extract(p, kind)
            texts[rel] = txt
            rows.append([rel, kind, status, len(txt), note])
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(texts, fh, ensure_ascii=False, indent=2, sort_keys=True)
    with open(a.log, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['path', 'kind', 'extraction_status', 'chars', 'note'])
        w.writerows(rows)
    n_ok = sum(1 for r in rows if r[2] == 'ok')
    print(f'extract_texts: files={len(rows)} ok={n_ok} '
          f'degraded={len(rows) - n_ok} -> {a.out}')
    sys.exit(0)


if __name__ == '__main__':
    main()
