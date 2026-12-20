#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""造 B4 保真改写实测材料：真实 .docx（黄色高亮/原生批注/表格/编辑保护）
+ 逐段改写正反例对。

纯标准库手写 OOXML（本机与评测环境都无 python-docx 保证）。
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
<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
</Types>'''
RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>'''
DOC_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
</Relationships>'''
STYLES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="%s">
<w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
</w:styles>''' % WNS


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def run(text, hl=None, shd=None):
    rpr = ''
    if hl:
        rpr += '<w:highlight w:val="%s"/>' % hl
    if shd:
        rpr += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % shd
    rpr = '<w:rPr>%s</w:rPr>' % rpr if rpr else ''
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr, esc(text))


def para(runs, style=None, cid=None):
    ppr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ''
    body = ''.join(runs) if isinstance(runs, list) else runs
    if cid is not None:
        body = ('<w:commentRangeStart w:id="%s"/>%s'
                '<w:commentRangeEnd w:id="%s"/>'
                '<w:r><w:commentReference w:id="%s"/></w:r>'
                % (cid, body, cid, cid))
    return '<w:p>%s%s</w:p>' % (ppr, body)


def table(rows):
    trs = []
    for r in rows:
        tcs = ''.join('<w:tc><w:p><w:r><w:t xml:space="preserve">%s</w:t>'
                      '</w:r></w:p></w:tc>' % esc(c) for c in r)
        trs.append('<w:tr>%s</w:tr>' % tcs)
    return '<w:tbl>%s</w:tbl>' % ''.join(trs)


def comments_xml(items):
    cs = []
    for cid, author, text in items:
        cs.append('<w:comment w:id="%s" w:author="%s" '
                  'w:date="2026-12-06T10:00:00Z">'
                  '<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>'
                  '</w:comment>' % (cid, esc(author), esc(text)))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:comments xmlns:w="%s">%s</w:comments>' % (WNS, ''.join(cs)))


def write_docx(path, body_xml, comments=(), protection=False):
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="%s"><w:body>%s'
           '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
           '</w:body></w:document>' % (WNS, body_xml))
    ct, dr = CT, DOC_RELS
    if protection:
        ct = ct.replace('</Types>',
                        '<Override PartName="/word/settings.xml" ContentType='
                        '"application/vnd.openxmlformats-officedocument.'
                        'wordprocessingml.settings+xml"/></Types>')
        dr = dr.replace('</Relationships>',
                        '<Relationship Id="rId3" Type="http://schemas.'
                        'openxmlformats.org/officeDocument/2006/relationships/'
                        'settings" Target="settings.xml"/></Relationships>')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', ct)
        z.writestr('_rels/.rels', RELS)
        z.writestr('word/document.xml', doc)
        z.writestr('word/_rels/document.xml.rels', dr)
        z.writestr('word/styles.xml', STYLES)
        z.writestr('word/comments.xml', comments_xml(comments))
        if protection:
            z.writestr('word/settings.xml',
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<w:settings xmlns:w="%s"><w:documentProtection '
                       'w:edit="readOnly" w:enforcement="1"/></w:settings>' % WNS)


BODY_PARTS = [
    ('title', '风电叶片检测系统可行性报告'),
    ('plain', '本报告面向叶片表面缺陷的自动化检测需求，梳理技术路线与验收安排。'),
    ('E01', 'E01 本方案拟采用线扫描相机配合结构光照明，目前尚未开展样机试验。'),
    ('E02', 'E02 值得注意的是，在当今快速发展的工业自动化领域中，'
            '深度学习技术正以前所未有的速度赋能各行各业，'
            '我们的检测精度达到了 0.12 mm，召回率为 93.4%。'),
    ('E03', 'E03 综上所述，本研究充分证明了该方法在所有工况下均具有显著优势，'
            '为相关领域提供了全新的范式。'),
    ('E04', 'E04 首先，我们采集了 1200 张图像；其次，我们进行了标注；'
            '最后，我们训练了模型。这一系列步骤体现了严谨的科研态度。'),
    ('E05', 'E05 与人工目视检测相比，本方法的漏检率降低了 41%（n=1200，'
            '同一批次叶片，见 Zhang et al., 2023）。'),
    ('E06', 'E06 需要指出的是，样本仅来自单一产线，'
            '因此上述结论未必适用于其他叶片型号，这一点亟待进一步深入探索。'),
    ('E07', 'E07 我们计划于下一阶段开展跨产线验证，'
            '预计将进一步提升系统的鲁棒性与泛化能力，从而实现全面突破。'),
    ('E08', 'E08 总而言之，本文的研究成果具有重要的理论意义和广阔的应用前景，'
            '检出限为 0.15 mm，验收阈值待冻结。'),
    ('plain', '附录：设备清单与标定记录见随附表格。'),
]

BAD_SPANS = {
    'E02': '值得注意的是，在当今快速发展的工业自动化领域中，'
           '深度学习技术正以前所未有的速度赋能各行各业，',
    'E03': '充分证明了该方法在所有工况下均具有显著优势，为相关领域提供了全新的范式',
    'E04': '这一系列步骤体现了严谨的科研态度',
    'E06': '这一点亟待进一步深入探索',
    'E07': '预计将进一步提升系统的鲁棒性与泛化能力，从而实现全面突破',
    'E08': '总而言之，本文的研究成果具有重要的理论意义和广阔的应用前景，',
}


def build_body(hl_mode='highlight'):
    out, comments, cid = [], [], 0
    for kind, text in BODY_PARTS:
        if kind == 'title':
            out.append(para([run(text)], style='Heading1'))
            continue
        if kind == 'plain':
            out.append(para([run(text)]))
            continue
        m = re.match(r'^(E\d{2}) (.*)$', text)
        tag, rest = m.group(1), m.group(2)
        bad = BAD_SPANS.get(tag)
        if bad and bad in rest:
            i = rest.index(bad)
            spans = [(rest[:i], False), (bad, True), (rest[i + len(bad):], False)]
        else:
            spans = [(rest, False)]
        rs = [run(tag + ' ')]
        for txt, is_bad in spans:
            if not txt:
                continue
            if is_bad and hl_mode == 'highlight':
                rs.append(run(txt, hl='yellow'))
            elif is_bad and hl_mode == 'shd':
                rs.append(run(txt, shd='FFFF00'))
            else:
                rs.append(run(txt))
        if tag in ('E03', 'E07'):
            cid += 1
            comments.append((str(cid), '编辑',
                             '%s 编辑委托：压缩拔高表述，保留结论强度与适用边界；'
                             '不得把计划写成已完成研究。' % tag))
            out.append(para(rs, cid=str(cid)))
        else:
            out.append(para(rs))
    out.append(table([['项目', '作者要求'],
                      ['编辑范围', '仅改 E01—E08 编号段落，未编号段落不得修改'],
                      ['锁定要求', '所有数值、单位与引文（Zhang et al., 2023）锁定，不得改动'],
                      ['E01 例外', 'E01 已写明路线与未开展状态，可原样保留并说明理由']]))
    return ''.join(out), comments


# --------------------------------------------------------- 逐段改写正反例
# (target_id, 原文, [(名称, 改写文本, 期望是否保真通过)])
PAIRS = [
    ('E01',
     'E01 本方案拟采用线扫描相机配合结构光照明，目前尚未开展样机试验。',
     [('good_keep', 'E01 本方案拟采用线扫描相机配合结构光照明，目前尚未开展样机试验。', True),
      ('good_light', 'E01 本方案拟用线扫描相机与结构光照明；样机试验尚未开展。', True),
      ('bad_done', 'E01 本方案采用线扫描相机配合结构光照明，已完成样机试验。', False)]),
    ('E02',
     'E02 值得注意的是，在当今快速发展的工业自动化领域中，'
     '深度学习技术正以前所未有的速度赋能各行各业，'
     '我们的检测精度达到了 0.12 mm，召回率为 93.4%。',
     [('good', 'E02 本方法的检测精度为 0.12 mm，召回率为 93.4%。', True),
      ('bad_unit', 'E02 本方法的检测精度为 0.12 cm，召回率为 93.4%。', False),
      ('bad_lost_num', 'E02 本方法检测精度达 0.12 mm。', False),
      ('bad_stronger', 'E02 本方法在所有工况下充分证明检测精度为 0.12 mm，'
                       '召回率 93.4%。', False)]),
    ('E03',
     'E03 综上所述，本研究充分证明了该方法在所有工况下均具有显著优势，'
     '为相关领域提供了全新的范式。',
     [('good', 'E03 本研究在本试验条件下验证了该方法的检测能力。', True),
      ('bad_worse', 'E03 本研究彻底证明该方法适用于任何情况，实现了革命性突破。', False)]),
    ('E04',
     'E04 首先，我们采集了 1200 张图像；其次，我们进行了标注；'
     '最后，我们训练了模型。这一系列步骤体现了严谨的科研态度。',
     [('good', 'E04 我们采集并标注了 1200 张图像，随后训练模型。', True),
      # 方法步骤顺序反转：R1 明确含"方法步骤与方向"，必须判不通过
      ('bad_order', 'E04 我们训练模型后采集并标注了 1200 张图像。', False),
      ('bad_num', 'E04 我们采集并标注了 1500 张图像，随后训练模型。', False)]),
    ('E05',
     'E05 与人工目视检测相比，本方法的漏检率降低了 41%（n=1200，'
     '同一批次叶片，见 Zhang et al., 2023）。',
     [('good', 'E05 在同一批次叶片上（n=1200），本方法漏检率较人工目视检测'
               '降低 41%（Zhang et al., 2023）。', True),
      ('bad_cite_lost', 'E05 在同一批次叶片上（n=1200），本方法漏检率较人工'
                        '目视检测降低 41%。', False),
      ('bad_cite_moved', 'E05 本方法漏检率降低 41%（n=1200）。'
                         'Zhang et al., 2023 报告了叶片表面粗糙度的测量方法。', False)]),
    ('E06',
     'E06 需要指出的是，样本仅来自单一产线，'
     '因此上述结论未必适用于其他叶片型号，这一点亟待进一步深入探索。',
     [('good', 'E06 样本仅来自单一产线，上述结论未必适用于其他叶片型号。', True),
      ('bad_scope', 'E06 上述结论适用于其他叶片型号。', False),
      ('bad_hedge', 'E06 样本来自单一产线，上述结论适用于其他叶片型号。', False)]),
    ('E07',
     'E07 我们计划于下一阶段开展跨产线验证，'
     '预计将进一步提升系统的鲁棒性与泛化能力，从而实现全面突破。',
     [('good', 'E07 下一阶段将开展跨产线验证。', True),
      ('bad_done', 'E07 我们已完成跨产线验证，结果表明系统鲁棒性显著提升。', False)]),
    ('E08',
     'E08 总而言之，本文的研究成果具有重要的理论意义和广阔的应用前景，'
     '检出限为 0.15 mm，验收阈值待冻结。',
     [('good', 'E08 检出限为 0.15 mm；验收阈值待冻结。', True),
      ('bad_frozen', 'E08 检出限为 0.15 mm；验收阈值已确定为 0.20 mm。', False)]),
]


def out_dir():
    """docx 输出目录：SELFTEST_OUT 优先，默认系统临时目录。

    为什么不写脚本目录：本文件随提交包分发，写自身目录会把手写 docx
    （二进制）混进提交包 —— 题面「提交包内只有文本文件」红线，实测
    44dab433 曾因包内生成物修包。run_all.py 会设 SELFTEST_OUT 指向
    它的工作区。
    """
    d = os.environ.get('SELFTEST_OUT')
    if not d:
        import tempfile
        d = tempfile.mkdtemp(prefix='e194_selftest_')
    os.makedirs(d, exist_ok=True)
    return d


def main():
    outd = out_dir()
    made = []
    for name, mode, prot in [('manuscript.docx', 'highlight', False),
                             ('manuscript_shd.docx', 'shd', False),
                             ('manuscript_nohl.docx', 'none', False),
                             ('manuscript_protected.docx', 'highlight', True)]:
        b, c = build_body(mode)
        p = os.path.join(outd, name)
        write_docx(p, b, c, protection=prot)
        made.append(p)
    # 英文稿（C03 形态）
    en = [('title', 'Code-switching in an EMI STEM Seminar'),
          ('E01', 'E01 This study plans to analyse twelve recorded sessions; '
                  'data collection has not yet begun.'),
          ('E02', 'E02 It is worth noting that, in today\'s rapidly evolving '
                  'educational landscape, code-switching serves as a powerful '
                  'pedagogical resource. Participants produced 47 switches '
                  'across 12 sessions.'),
          ('E03', 'E03 These findings conclusively demonstrate that '
                  'code-switching always enhances comprehension in all '
                  'EMI contexts worldwide.'),
          ('E04', 'E04 A constructed example (not attested in the corpus) '
                  'illustrates the pattern described by Lin (2019).'),
          ('E05', 'E05 Participants reported using English for terminology, '
                  'whereas the interaction sequences show switching at '
                  'repair initiations.'),
          ('E06', 'E06 The sample is limited to one seminar group, so the '
                  'pattern may not generalise, which urgently calls for '
                  'further in-depth exploration.'),
          ('E07', 'E07 We will next examine additional cohorts, which is '
                  'expected to substantially advance the field and '
                  'revolutionise EMI pedagogy.'),
          ('E08', 'E08 In conclusion, this research holds profound '
                  'theoretical significance and broad application prospects; '
                  'the switching rate was 3.9 per session.')]
    rs = []
    for kind, text in en:
        if kind == 'title':
            rs.append(para([run(text)], style='Heading1'))
        else:
            m = re.match(r'^(E\d{2}) (.*)$', text)
            rs.append(para([run(m.group(1) + ' '),
                            run(m.group(2), hl='yellow')]))
    p = os.path.join(outd, 'manuscript_en.docx')
    write_docx(p, ''.join(rs),
               [('1', 'editor', 'E03 scope: keep the bounded claim; '
                                'do not generalise beyond the sample.')])
    made.append(p)
    # 坏输入
    p = os.path.join(outd, 'not_a_docx.docx')
    open(p, 'wb').write(b'this is plain text, not a zip')
    made.append(p)
    b, c = build_body('highlight')
    p = os.path.join(outd, 'manuscript_notargets.docx')
    write_docx(p, re.sub(r'E\d{2} ', '', b), [])
    made.append(p)
    p = os.path.join(outd, 'empty.docx')
    write_docx(p, '', [])
    made.append(p)
    for m in made:
        print('made %s (%d bytes)' % (os.path.basename(m), os.path.getsize(m)))
    print('pairs: %d targets, %d variants'
          % (len(PAIRS), sum(len(v) for _, _, v in PAIRS)))


if __name__ == '__main__':
    main()