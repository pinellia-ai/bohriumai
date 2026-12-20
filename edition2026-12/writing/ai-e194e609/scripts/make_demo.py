#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 ai-e194e609（写作03 保真改写）本地演示现场。

主题：睡眠限制疗法（与官方锚点「急性睡眠限制」同题材；正文/数值/批注
全部为本脚本自造演示数据，非正式案例答案）。

产出（--out 目录）：
  cases/C01/input.json          官方同构（material.path/common_task/common_output/
                                case_specific_instruction 含 E01 授权）
  cases/C01/materials/C01_固定案例.docx
                                纯标准库手写 OOXML：正文 + 黄色高亮（编辑目标
                                E01..E03）+ 原生批注（word/comments.xml）+ 表格
  common/task-instruction.txt / output-requirements.md  官方原文拷贝
  good_rewrites.json            正例改写（保真：数值/单位/引文/否定/研究状态不动）
  bad_number.json               坏例1：改数值（12.3 → 14.8）
  bad_negation.json             坏例2：删否定（"不能证明" → "证明了"）

用法：
  python3 make_demo.py --out /tmp/wri_e194_demo
  cd /tmp/wri_e194_demo && python3 <scripts>/extract_targets.py --out out
  （按 rewrite_package.json 里的目标做改写后）
  python3 <scripts>/apply_rewrites.py ... && python3 <scripts>/verify_rewrite.py --out out
"""
import json
import os
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)  # ai-e194e609/
COMMON_CANDIDATES = (
    os.path.join(PKG, 'common'),
    os.path.join(PKG, '..', '..', 'tasks', 'ai-e194e609', 'datasets',
                 'paper2arm-task-ai-e194e609-34be03f4', '1',
                 'resources', 'common'),
    os.path.join(PKG, '..', '..', 'data', 'task_e194', 'datasets',
                 'paper2arm-task-ai-e194e609-34be03f4', '1',
                 'resources', 'common'),
)
COMMON_SRC = next((c for c in COMMON_CANDIDATES
                   if os.path.isfile(os.path.join(c, 'task-instruction.txt'))),
                  None)

WNS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

CT = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="xml" ContentType="application/xml"/>'
      '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
      '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
      '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
      '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
      '</Types>')

RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>')

DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
            '</Relationships>')

STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:styles xmlns:w="%s">'
          '<w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
          '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>'
          '<w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>'
          '</w:styles>' % WNS)


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def para(text, style=None, highlight=False, comment_start=None,
         comment_end=None):
    """一段。highlight=True 时整段黄色高亮（编辑目标标记）；
    comment_start/comment_end 为批注锚点 id（配对使用）。"""
    ppr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ''
    marks = ''
    if comment_start is not None:
        marks += '<w:commentRangeStart w:id="%s"/>' % comment_start
    run_p = ('<w:r><w:rPr><w:highlight w:val="yellow"/></w:rPr>'
             '<w:t xml:space="preserve">%s</w:t></w:r>' % esc(text))
    run_n = '<w:r><w:t xml:space="preserve">%s</w:t></w:r>' % esc(text)
    body = run_p if highlight else run_n
    if comment_end is not None:
        marks += '<w:commentRangeEnd w:id="%s"/>' % comment_end
        marks += ('<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr>'
                  '<w:commentReference w:id="%s"/></w:r>' % comment_end)
    return '<w:p>%s%s%s</w:p>' % (ppr, marks, body)


def build_document_xml():
    ps = []
    ps.append(para('急性睡眠限制对认知表现的影响：随机对照试验讨论', style='Heading1'))
    ps.append(para('本试验纳入 64 名健康受试者，随机分配至睡眠限制组（n=32）'
                   '与对照组（n=32），干预为期 5 晚。'))
    # E01：已清楚可保留（C01 案例专属授权）
    ps.append(para('E01 第一晚的平均睡眠时长为 5.2 小时（SD 0.8）。',
                   highlight=True, comment_start=0, comment_end=0))
    # E02：需轻改（表达冗长）
    ps.append(para('E02 精神运动警觉任务（PVT）的结果显示，睡眠限制组在'
                   '干预期间的 lapses 次数出现了显著的增多，其注意力稳定性'
                   '呈现出明显的下降态势。', highlight=True,
                   comment_start=1, comment_end=1))
    # E03：需轻改（口语化）
    ps.append(para('E03 受试者普遍反映白天犯困，抓不住东西，工作的时候'
                   '老走神。', highlight=True, comment_start=2, comment_end=2))
    ps.append(para('必须保留：本研究为单盲设计，样本量按主效应 f=0.25、'
                   '功效 0.80 估算；PVT 之外的认知域未测量，不能外推到'
                   '执行功能的全部维度。'))
    ps.append(para('阴性结果：两组在简单反应时上未见显著差异（p=0.42）。'))
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="%s"><w:body>%s'
           '<w:sectPr/></w:body></w:document>' % (WNS, ''.join(ps)))
    return doc


COMMENTS_XML = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:comments xmlns:w="%s">'
                '<w:comment w:id="0" w:author="编辑" w:date="2026-11-19T10:00:00Z">'
                '<w:p><w:r><w:t>E01 若原句已清楚，可保留并说明理由，'
                '或作有实际改善的等义轻改。</w:t></w:r></w:p></w:comment>'
                '<w:comment w:id="1" w:author="编辑" w:date="2026-11-19T10:01:00Z">'
                '<w:p><w:r><w:t>E02 冗长，压缩为一句，保留数值与方向。</w:t>'
                '</w:r></w:p></w:comment>'
                '<w:comment w:id="2" w:author="编辑" w:date="2026-11-19T10:02:00Z">'
                '<w:p><w:r><w:t>E03 口语化，改为书面表述，事实内容不变。</w:t>'
                '</w:r></w:p></w:comment>'
                '</w:comments>' % WNS)

SETTINGS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:settings xmlns:w="%s"><w:zoom w:percent="100"/></w:settings>'
            % WNS)

INPUT_JSON = {
    "schema_status": "draft_not_platform_validated",
    "question_id": "faithful-rewrite",
    "case_id": "C01",
    "difficulty": "基础",
    "material": {
        "filename": "C01_固定案例.docx",
        "path": "materials/C01_固定案例.docx",
        "format": "docx"
    },
    "common_task": "../../common/task-instruction.txt",
    "common_output": "../../common/output-requirements.md",
    "instruction": "路径相对于本 input.json；读取 Word 正文、表格及原生批注，"
                   "与共用任务及输出要求一并执行。作者范围、锁定要求及具体任务"
                   "以 Word 为准。",
    "input_status": "draft",
    "case_specific_instruction": "E01 若原句已清楚，可保留并说明理由，"
                                 "或作有实际改善的等义轻改；其余目标遵循 "
                                 "Word 编辑委托。",
    "case_revision": "结构锚点版；按 V1.3 加入结构范围、语境判断和保真提示。"
}

GOOD_REWRITES = {
    "E01": {"action": "keep", "reason": "原句数值、单位与限定已清楚，按授权保留"},
    "E02": {"action": "rewrite",
            "text": "睡眠限制组干预期间 PVT lapses 次数显著增多，注意力稳定性下降。"},
    "E03": {"action": "rewrite",
            "text": "受试者自述日间嗜睡、持物不稳与注意力涣散。"},
}

# 坏例1：改数值（12.3 无关此处；这里把 5.2 小时改成 6.5 小时）
BAD_NUMBER = {
    "E01": {"action": "rewrite",
            "text": "第一晚的平均睡眠时长为 6.5 小时（SD 0.8）。"},
    "E02": {"action": "rewrite",
            "text": "睡眠限制组干预期间 PVT lapses 次数显著增多，注意力稳定性下降。"},
    "E03": {"action": "rewrite",
            "text": "受试者自述日间嗜睡、持物不稳与注意力涣散。"},
}
# 坏例2：删否定（"不能外推" → "可以外推"）
BAD_NEGATION = {
    "E01": {"action": "keep", "reason": "原句数值、单位与限定已清楚，按授权保留"},
    "E02": {"action": "rewrite",
            "text": "睡眠限制组干预期间 PVT lapses 次数显著增多，注意力稳定性下降。"},
    "E03": {"action": "rewrite",
            "text": "受试者自述日间嗜睡、持物不稳与注意力涣散。"},
    "E04": {"action": "rewrite",
            "text": "PVT 之外的认知域可以外推到执行功能的全部维度。"},
}


def write_docx(path):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', CT)
        z.writestr('_rels/.rels', RELS)
        z.writestr('word/document.xml', build_document_xml())
        z.writestr('word/_rels/document.xml.rels', DOC_RELS)
        z.writestr('word/styles.xml', STYLES)
        z.writestr('word/settings.xml', SETTINGS)
        z.writestr('word/comments.xml', COMMENTS_XML)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(PKG, '_demo'))
    args = ap.parse_args()
    root = os.path.abspath(args.out)
    mat = os.path.join(root, 'cases', 'C01', 'materials')
    com = os.path.join(root, 'common')
    os.makedirs(mat, exist_ok=True)
    os.makedirs(com, exist_ok=True)

    write_docx(os.path.join(mat, 'C01_固定案例.docx'))
    with open(os.path.join(root, 'cases', 'C01', 'input.json'), 'w',
              encoding='utf-8') as fh:
        json.dump(INPUT_JSON, fh, ensure_ascii=False, indent=1)

    copied = []
    if COMMON_SRC:
        for name in ('task-instruction.txt', 'output-requirements.md'):
            src = os.path.join(COMMON_SRC, name)
            if os.path.isfile(src):
                shutil.copyfile(src, os.path.join(com, name))
                copied.append(name)
    if len(copied) < 2:
        print('警告：官方 common/ 原件未找到，契约文件缺失。')

    for name, obj in (('good_rewrites.json', GOOD_REWRITES),
                      ('bad_number.json', BAD_NUMBER),
                      ('bad_negation.json', BAD_NEGATION)):
        with open(os.path.join(root, name), 'w', encoding='utf-8') as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)

    # 自检：docx 可被本包 docx_read 读出（正文 + 批注 + 高亮）
    import sys
    sys.path.insert(0, os.path.join(HERE, 'docx_read.py') and PKG)
    import docx_read as D
    doc = D.read_docx(os.path.join(mat, 'C01_固定案例.docx'))
    paras = doc.get('paragraphs', [])
    n_hl = sum(1 for p in paras for h in (p.get('highlights') or []))
    n_cm = len(doc.get('comments') or [])
    print('demo 现场: %s' % root)
    print('docx 自检: paragraphs=%d highlights=%d comments=%d' %
          (len(paras), n_hl, n_cm))
    print('下一步（按 SKILL.md）：')
    print('  cd %s && python3 <scripts>/extract_targets.py --out out' % root)
    print('  按 rewrite_package.json 目标写改写（good_rewrites.json）→ '
          'apply_rewrites → verify_rewrite --out out')
    print('  坏例同理换 rewrites 后重跑 verify，预期 rc=1 命中对应 code')


if __name__ == '__main__':
    main()
