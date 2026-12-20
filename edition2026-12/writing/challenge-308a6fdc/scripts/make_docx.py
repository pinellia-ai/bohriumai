#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯标准库手写真实 .docx（OOXML zip），用于 structure_editable.py 兜底路径实测。

本机无 python-docx，故自行构造合法 Word 包：
  [Content_Types].xml / _rels/.rels / word/document.xml / word/_rels/document.xml.rels
  / word/styles.xml / word/settings.xml
生成三份：
  manuscript.docx           规范稿（Heading1 样式 + 真实表格）
  manuscript_flat.docx      纯文本堆砌（无标题样式）
  manuscript_protected.docx 规范稿 + 文档编辑保护（w:documentProtection）
"""
import os
import re
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
WNS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

CT = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
</Types>'''

RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>'''

DOC_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
</Relationships>'''

STYLES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="%s">
<w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
</w:styles>''' % WNS


def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def para(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ''
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>'


def table(rows):
    trs = []
    for r in rows:
        tcs = ''.join(f'<w:tc><w:p><w:r><w:t>{esc(c)}</w:t></w:r></w:p></w:tc>' for c in r)
        trs.append(f'<w:tr>{tcs}</w:tr>')
    return ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr>'
            + ''.join(trs) + '</w:tbl>')


def build_docx(path, md_text, flat=False, protected=False):
    body = []
    lines = md_text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith('# '):
            body.append(para(ln[2:].strip(), None if flat else 'Heading1'))
        elif ln.strip().startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                cells = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                if not re.match(r'^[\s:|-]+$', '|'.join(cells)):
                    rows.append(cells)
                i += 1
            body.append(table(rows))
            continue
        elif ln.strip():
            body.append(para(ln.strip(), None))
        i += 1
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{WNS}"><w:body>' + ''.join(body) + '</w:body></w:document>')
    prot = '<w:documentProtection w:edit="readOnly" w:enforcement="1"/>' if protected else ''
    settings = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<w:settings xmlns:w="{WNS}">{prot}</w:settings>')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', CT)
        z.writestr('_rels/.rels', RELS)
        z.writestr('word/document.xml', doc)
        z.writestr('word/_rels/document.xml.rels', DOC_RELS)
        z.writestr('word/styles.xml', STYLES)
        z.writestr('word/settings.xml', settings)
    return path


if __name__ == '__main__':
    md = open(os.path.join(HERE, 'manuscript.md'), encoding='utf-8').read()
    # 给正例加一个真实 Word 表格（表注已在正文）
    md_tbl = md.replace('Table 1. Measured metrics for both sample groups.',
                        'Table 1. Measured metrics for both sample groups.\n\n'
                        '| sample | metric | value | unit |\n'
                        '|---|---|---|---|\n'
                        '| A | retention_72h | 88.0 | % |\n'
                        '| B | retention_72h | 94.0 | % |\n')
    build_docx(os.path.join(HERE, 'manuscript.docx'), md_tbl)
    build_docx(os.path.join(HERE, 'manuscript_flat.docx'), md_tbl, flat=True)
    build_docx(os.path.join(HERE, 'manuscript_protected.docx'), md_tbl, protected=True)
    print('wrote manuscript.docx / manuscript_flat.docx / manuscript_protected.docx (stdlib OOXML)')
