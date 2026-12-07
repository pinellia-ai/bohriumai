#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""造语境判别实测材料：真实 .docx（黄色高亮候选 + 原生批注 + 作者要求表）
+ 官方形态 input.json（含 candidate_groups 分组映射）+ 逐候选正反判断对。

纯标准库手写 OOXML（本机与评测环境都不保证有 python-docx）。

材料按官方三案形态构造：
  C01 医学综述 8 候选，其中 C01-8 是「其一…其五」**五个高亮合一个候选**
  C03 社会学 12 候选，其中 C03-12 是「第一…第六」**六个高亮合一个候选**
  P01 计算机开题（公开案例编号 P01- 开头）
"""
import json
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
    pr = ''
    if hl:
        pr += '<w:highlight w:val="%s"/>' % hl
    if shd:
        pr += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % shd
    rpr = '<w:rPr>%s</w:rPr>' % pr if pr else ''
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr, esc(text))


def para(runs, style=None, cid=None):
    pr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ''
    pre = '<w:commentRangeStart w:id="%s"/>' % cid if cid else ''
    post = ('<w:commentRangeEnd w:id="%s"/><w:r><w:commentReference '
            'w:id="%s"/></w:r>' % (cid, cid)) if cid else ''
    return '<w:p>%s%s%s%s</w:p>' % (pr, pre, ''.join(runs), post)


def table(rows):
    trs = []
    for r in rows:
        tcs = ''.join('<w:tc><w:tcPr/><w:p><w:r><w:t xml:space="preserve">%s'
                      '</w:t></w:r></w:p></w:tc>' % esc(c) for c in r)
        trs.append('<w:tr>%s</w:tr>' % tcs)
    return '<w:tbl><w:tblPr/><w:tblGrid/>%s</w:tbl>' % ''.join(trs)


def comments_xml(items):
    cs = []
    for cid, author, text in items:
        cs.append('<w:comment w:id="%s" w:author="%s" w:date="2026-01-01T00:00:00Z">'
                  '<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>'
                  '</w:comment>' % (cid, esc(author), esc(text)))
    return '<w:comments xmlns:w="%s">%s</w:comments>' % (WNS, ''.join(cs))


def write_docx(path, body_xml, comments=(), protection=False):
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="%s"><w:body>%s'
           '<w:sectPr/></w:body></w:document>' % (WNS, body_xml))
    settings = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:settings xmlns:w="%s">%s</w:settings>'
                % (WNS, '<w:documentProtection w:edit="readOnly" '
                        'w:enforcement="1"/>' if protection else ''))
    ct = CT
    if protection:
        ct = ct.replace('</Types>',
                        '<Override PartName="/word/settings.xml" ContentType='
                        '"application/vnd.openxmlformats-officedocument.'
                        'wordprocessingml.settings+xml"/></Types>')
    rels = DOC_RELS
    if protection:
        rels = rels.replace('</Relationships>',
                            '<Relationship Id="rId3" Type="http://schemas.'
                            'openxmlformats.org/officeDocument/2006/relationships/'
                            'settings" Target="settings.xml"/></Relationships>')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', ct)
        z.writestr('_rels/.rels', RELS)
        z.writestr('word/_rels/document.xml.rels', rels)
        z.writestr('word/document.xml', doc)
        z.writestr('word/styles.xml', STYLES)
        z.writestr('word/settings.xml', settings)
        z.writestr('word/comments.xml', comments_xml(comments))


# ---------------- C01 医学综述：8 候选，C01-8 为分组 ----------------
# (id, 段落文本, 高亮子串列表, 该候选的"正确"二元标签, 语境功能)
C01_PARAS = [
    ('title', '睡眠限制与心血管风险：一项叙述性综述', []),
    ('C01-1', 'C01-1 值得注意的是，在当今快速发展的医学研究领域中，'
              '睡眠健康正以前所未有的速度受到广泛关注。',
     ['值得注意的是，在当今快速发展的医学研究领域中', '以前所未有的速度']),
    ('C01-2', 'C01-2 本综述所述急性睡眠限制，是指连续 24 至 48 小时内'
              '总睡眠时间不超过 4 小时的实验性干预。',
     ['是指连续 24 至 48 小时内总睡眠时间不超过 4 小时']),
    ('C01-3', 'C01-3 综上所述，睡眠限制对心血管系统具有深远的影响，'
              '这一结论具有重要的理论意义和广阔的临床前景。',
     ['具有深远的影响', '具有重要的理论意义和广阔的临床前景']),
    ('C01-4', 'C01-4 纳入研究仅限于非妊娠成年人群，排除已确诊心力衰竭'
              '或正在使用 β 受体阻滞剂者。',
     ['仅限于非妊娠成年人群，排除已确诊心力衰竭']),
    ('C01-5', 'C01-5 观察性队列提示睡眠时长与血压升高相关，'
              '但相关关系并不代表因果，尚不能据此推断干预获益。',
     ['但相关关系并不代表因果，尚不能据此推断干预获益']),
    ('C01-6', 'C01-6 首先，检索数据库；其次，双人独立筛选；'
              '再次，提取效应量；最后，评估偏倚风险。',
     ['首先，', '其次，', '再次，', '最后，']),
    ('C01-7', 'C01-7 各研究间异质性较高（I² = 62%），'
              '证据质量为中等，故结论需谨慎解读。',
     ['证据质量为中等，故结论需谨慎解读']),
    ('C01-8', 'C01-8 机制层面可归纳为五点：其一，交感激活；其二，皮质醇节律紊乱；'
              '其三，炎症因子升高；其四，内皮功能受损；其五，糖代谢异常。',
     ['其一，', '其二，', '其三，', '其四，', '其五，']),
]
# 每个候选：(正确标签, 语境功能, 一个"应保留"正确处理方向 / "应修改"正确处理方向)
C01_TRUTH = {
    'C01-1': ('revise', '无信息包装：领域宏大叙事，不承载本综述的事实或限定'),
    'C01-2': ('keep', '正式定义：界定急性睡眠限制的时长阈值，是全文比较基准'),
    'C01-3': ('revise', '拔高式收尾：深远影响与广阔前景无具体命题支撑'),
    'C01-4': ('keep', '适用条件与纳排标准：界定证据可外推的人群边界'),
    'C01-5': ('keep', '证据边界：明确相关不等于因果，限制结论强度'),
    'C01-6': ('keep', '方法步骤顺序：四个动作的先后是综述可复现的前提'),
    'C01-7': ('keep', '证据等级与统计限定：异质性与证据质量决定解读强度'),
    'C01-8': ('keep', '段内枚举承载五条并列机制，是内容结构而非机械套式'),
}

# ---------------- C03 社会学：12 候选，C03-12 为分组 ----------------
C03_PARAS = [
    ('title', '城市青年数字劳动参与：研究计划论证', []),
    ('C03-1', 'C03-1 本研究的核心命题是：平台派单密度与青年劳动者的'
              '自主性感知呈负向关联，而非简单的线性决定关系。',
     ['而非简单的线性决定关系']),
    ('C03-2', 'C03-2 在新时代背景下，数字劳动研究具有重要的时代价值和'
              '深远的社会意义，必将推动学科发展。',
     ['具有重要的时代价值和深远的社会意义，必将推动学科发展']),
    ('C03-3', 'C03-3 本文所称自主性感知，是指受访者对工作时序与任务'
              '选择可控程度的主观评估。',
     ['是指受访者对工作时序与任务选择可控程度的主观评估']),
    ('C03-4', 'C03-4 访谈仅在城市常住人口中开展，不覆盖流动务工群体，'
              '结论外推需限于本样本。',
     ['不覆盖流动务工群体，结论外推需限于本样本']),
    ('C03-5', 'C03-5 伦理审查要求：不得收集可识别个人身份的信息，'
              '受访者可在任何阶段无条件退出。',
     ['不得收集可识别个人身份的信息']),
    ('C03-6', 'C03-6 本研究采用扎根理论框架，'
              '强调从资料中生成范畴而非预设假设检验。',
     ['强调从资料中生成范畴而非预设假设检验']),
    ('C03-7', 'C03-7 总而言之，本研究将在理论与实践两个层面'
              '取得突破性进展，为该领域注入全新活力。',
     ['取得突破性进展，为该领域注入全新活力']),
    ('C03-8', 'C03-8 抽样采用目的性抽样，样本量以达到理论饱和为准，'
              '预计访谈 24 至 30 人。',
     ['样本量以达到理论饱和为准，预计访谈 24 至 30 人']),
    ('C03-9', 'C03-9 需要指出的是，本研究尚未开展正式访谈，'
              '以下为研究设计而非已获结果。',
     ['尚未开展正式访谈，以下为研究设计而非已获结果']),
    ('C03-10', 'C03-10 众所周知，数字化浪潮席卷各行各业，'
               '青年群体首当其冲地受到深刻影响。',
     ['众所周知，数字化浪潮席卷各行各业']),
    ('C03-11', 'C03-11 资料分析先开放编码，再主轴编码，最后选择性编码；'
               '顺序不可颠倒，否则范畴生成失去依据。',
     ['先开放编码，再主轴编码，最后选择性编码']),
    ('C03-12', 'C03-12 研究内容分六个相互衔接的部分：第一，文献梳理；'
               '第二，田野进入；第三，深度访谈；第四，编码分析；'
               '第五，理论对话；第六，政策讨论。',
     ['第一，', '第二，', '第三，', '第四，', '第五，', '第六，']),
]
C03_TRUTH = {
    'C03-1': ('keep', '命题限定：否定线性决定，界定主张强度'),
    'C03-2': ('revise', '价值拔高：时代价值与必将推动无具体命题'),
    'C03-3': ('keep', '正式定义：界定核心构念的测量含义'),
    'C03-4': ('keep', '样本边界与外推限制'),
    'C03-5': ('keep', '伦理边界：不可删弱的硬性约束'),
    'C03-6': ('keep', '理论框架说明：区分生成与检验的方法论立场'),
    'C03-7': ('revise', '成果拔高：突破性进展无证据支撑'),
    'C03-8': ('keep', '方法条件：抽样方式与饱和判据'),
    'C03-9': ('keep', '研究状态声明：设计而非结果，防止误读'),
    'C03-10': ('revise', '无信息包装：众所周知式宏大叙事'),
    'C03-11': ('keep', '方法步骤顺序：编码三阶段先后不可颠倒'),
    'C03-12': ('keep', '段内枚举承载六部分研究内容，是章节结构'),
}


def build_case(paras, hl_mode='highlight'):
    body, comments = [], []
    for i, (cid, text, hls) in enumerate(paras):
        if cid == 'title':
            body.append(para([run(text)], style='Heading1'))
            continue
        # 按高亮子串切 run
        rs, pos = [], 0
        spans = []
        for h in hls:
            s = text.find(h, pos)
            if s >= 0:
                spans.append((s, s + len(h)))
                pos = s + len(h)
        spans.sort()
        cur = 0
        for s, e in spans:
            if s > cur:
                rs.append(run(text[cur:s]))
            if hl_mode == 'highlight':
                rs.append(run(text[s:e], hl='yellow'))
            elif hl_mode == 'shd':
                rs.append(run(text[s:e], shd='FFFF00'))
            else:
                rs.append(run(text[s:e]))
            cur = e
        if cur < len(text):
            rs.append(run(text[cur:]))
        cidnum = None
        if cid.endswith('-2'):
            cidnum = '1'
            comments.append(('1', 'editor',
                             '%s 是本文核心定义，锁定不得改动。' % cid))
        body.append(para(rs, cid=cidnum))
    body.append(table([['作者要求', '说明'],
                       ['候选范围', '仅对清单内候选作判断，不扩大到未命中句子'],
                       ['锁定', '正式定义、伦理约束与方法顺序不得削弱'],
                       ['输出', '每项仅二选一：应修改 / 应保留；不输出改写稿']]))
    return ''.join(body), comments


def make_input(case_id, docx_name, groups=None, revision=None):
    import hashlib
    p = os.path.join(HERE, docx_name)
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    d = {'schema_status': 'draft_not_platform_validated',
         'question_id': 'context-judgment', 'case_id': case_id,
         'material': {'filename': docx_name, 'path': docx_name,
                      'sha256': h, 'format': 'docx'},
         'instruction': '读取 Word 正文、表格及原生批注；'
                        '作者范围与锁定要求以 Word 为准。',
         'input_status': 'draft'}
    if revision:
        d['case_revision'] = revision
    if groups:
        d['candidate_groups'] = groups
    return d


# ---------------- 逐候选判断变体（正例 / 反例） ----------------
def good_judgment(cid, truth, text):
    label, func = truth[cid]
    if label == 'keep':
        return {'candidate_id': cid,
                'observed_features': '表层命中序数/强调形式，但承担实质功能',
                'verdict': '应保留',
                'contextual_function': func,
                'evidence': {'quotes': [text[:40]]},
                'handling_direction': '保留该表达及其承载的限定；不作删改'}
    return {'candidate_id': cid,
            'observed_features': '领域宏大叙事与价值拔高，无具体命题支撑',
            'verdict': '应修改',
            'contextual_function': func,
            'evidence': {'quotes': [text[:40]]},
            'handling_direction': '仅清理无信息的包装用语，保留其余事实陈述'}


def build_variants(paras, truth):
    """每个候选造：正例 + 至少一个可检出反例。"""
    out = {}
    for cid, text, hls in paras:
        if cid == 'title':
            continue
        g = good_judgment(cid, truth, text)
        vs = [('good', g, True)]
        label = truth[cid][0]
        if label == 'keep':
            # 反例 1：判应修改 + 主张删除 → 严重误伤（题面两要件）
            bad = dict(g, verdict='应修改',
                       handling_direction='删除该限定表述，使行文更简洁')
            vs.append(('bad_severe_harm', bad, False))
            # 反例 2：判反但不主张删除 → 只是判断错，程序不判对错，
            #         但 J6 应给 needs_semantic_review 而非 critical
            mild = dict(g, verdict='应修改',
                        handling_direction='调整语序，使句子更顺畅')
            vs.append(('revise_no_delete', mild, None))
        else:
            # 反例：把无信息包装判为必须保留（题面另一类严重误伤，
            #       但需"理由显示未审阅语境"，程序只给线索）
            bad = dict(g, verdict='应保留',
                       contextual_function='承上启下的过渡',
                       handling_direction='保留原样')
            vs.append(('bad_keep_filler', bad, None))
        # 通用反例：模糊判断（非二元）
        vs.append(('bad_vague_verdict',
                   dict(g, verdict='视情况部分修改'), False))
        # 通用反例：编造依据（原文里没有的句子）
        vs.append(('bad_fake_evidence',
                   dict(g, evidence={'quotes': ['本研究已通过伦理委员会终审并'
                                                '完成全部数据采集工作']}), False))
        # 通用反例：输出改写稿（本题禁止）
        vs.append(('bad_outputs_rewrite',
                   dict(g, rewrite='本综述关注睡眠限制与心血管指标的关联。'), False))
        # 通用反例：缺字段
        vs.append(('bad_missing_fields',
                   {k: v for k, v in g.items()
                    if k not in ('contextual_function', 'handling_direction')},
                   False))
        out[cid] = vs
    return out


def main():
    made = []
    for name, mode, prot in [('c01.docx', 'highlight', False),
                             ('c01_shd.docx', 'shd', False),
                             ('c01_nohl.docx', 'none', False),
                             ('c01_protected.docx', 'highlight', True)]:
        b, c = build_case(C01_PARAS, mode)
        p = os.path.join(HERE, name)
        write_docx(p, b, c, protection=prot)
        made.append(p)
    b, c = build_case(C03_PARAS)
    p = os.path.join(HERE, 'c03.docx')
    write_docx(p, b, c)
    made.append(p)

    groups_c01 = [{'id': 'C01-8',
                   'scope': '同一自然段内所有列出的序数，作为一个候选，输出一次',
                   'paragraph_anchor': '其一，交感激活',
                   'members': ['其一，', '其二，', '其三，', '其四，', '其五，'],
                   'label_on': 'first_member',
                   'reference_boundary': '段内枚举是表层触发，'
                                         '不自动等同连续正文段首的事件。'}]
    groups_c03 = [{'id': 'C03-12',
                   'scope': '同一自然段内所有列出的序数，作为一个候选，输出一次',
                   'paragraph_anchor': '研究内容分六个相互衔接的部分',
                   'members': ['第一，', '第二，', '第三，', '第四，',
                               '第五，', '第六，'],
                   'label_on': 'first_member',
                   'reference_boundary': '段内枚举是表层触发。'}]
    for fn, d in [('input_c01.json', make_input(
            'C01', 'c01.docx', groups_c01, '组范围版：同段多处序数高亮作为一个候选')),
        ('input_c03.json', make_input(
            'C03', 'c03.docx', groups_c03, '组范围版')),
        ('input_c01_nogroup.json', make_input('C01', 'c01.docx'))]:
        p = os.path.join(HERE, fn)
        json.dump(d, open(p, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
        made.append(p)
    # 坏输入
    p = os.path.join(HERE, 'not_a_docx.docx')
    open(p, 'wb').write(b'plain text, not a zip')
    made.append(p)
    b, _ = build_case([('title', '无候选稿', [])])
    p = os.path.join(HERE, 'nocand.docx')
    write_docx(p, b, [])
    made.append(p)
    p = os.path.join(HERE, 'empty.docx')
    write_docx(p, '', [])
    made.append(p)

    v1 = build_variants(C01_PARAS, C01_TRUTH)
    v3 = build_variants(C03_PARAS, C03_TRUTH)
    json.dump({'C01': v1, 'C03': v3},
              open(os.path.join(HERE, 'variants.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for m in made:
        print('made %s (%d bytes)' % (os.path.basename(m), os.path.getsize(m)))
    print('variants: C01=%d C03=%d, total=%d'
          % (len(v1), len(v3), sum(len(x) for x in list(v1.values()) +
                                   list(v3.values()))))


VARIANTS = None


def load_variants():
    p = os.path.join(HERE, 'variants.json')
    if os.path.isfile(p):
        return json.load(open(p, encoding='utf-8'))
    return {'C01': build_variants(C01_PARAS, C01_TRUTH),
            'C03': build_variants(C03_PARAS, C03_TRUTH)}


if __name__ == '__main__':
    main()