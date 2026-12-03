#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""structure_editable.py — 章节齐备与可编辑性审计（写作01「全得起来 / 改得动」）。

替代基线 17 行 docx_inventory.py（硬依赖 python-docx，缺库即退出 1，且只数段表图，
不检查章节齐备、不检查图注编号连续性、不检查作者能否继续改）。

两条路径：
  .docx → 优先 python-docx；不可用时**纯标准库 zipfile + ElementTree 解析 OOXML**（兜底）
  .md/.txt → 按标题层级解析

检查项：
  S1 学科模板必需章节齐备（缺项显式登记，不静默跳过）
  S2 声明字段齐备（数据可得性/伦理/利益冲突/基金/作者贡献）
  S3 图注与表注编号连续且唯一
  S4 正文图表引用与图表实体双向对账（引了 Figure 5 但没有图 5）
  S5 参考文献章节存在且非空
  S6 可编辑性：docx 无文档保护、非只读、样式层级真实存在（不是纯文本框堆砌）
  S7 层级不跳级（H1 直接到 H3）

用法:
  python3 structure_editable.py manuscript.docx --out .
      [--template imrad|review|case-report] [--required extra.json]

产出:
  sections.csv       章节树 + 齐备判定
  figures_tables.csv 图表实体与正文引用双向台账
  editable.json      可编辑性实测（provenance 标注走了哪条路径）
  issues.csv         问题清单
  counts.json        对账断言

退出码: 0 全通过 / 1 缺章节或图表对账不平 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
import zipfile
from collections import Counter
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

TEMPLATES = {
    'imrad': ['abstract', 'introduction', 'methods', 'results', 'discussion',
              'conclusion', 'references'],
    'review': ['abstract', 'introduction', 'methods', 'synthesis', 'discussion',
               'conclusion', 'references'],
    'case-report': ['abstract', 'introduction', 'case presentation', 'discussion',
                    'conclusion', 'references'],
}
ALIASES = {
    'abstract': ['abstract', '摘要'],
    'introduction': ['introduction', '引言', '前言'],
    'methods': ['methods', 'materials and methods', 'method', 'methodology', '方法', '材料与方法'],
    'results': ['results', '结果'],
    'discussion': ['discussion', '讨论'],
    'conclusion': ['conclusion', 'conclusions', '结论'],
    'references': ['references', 'bibliography', '参考文献'],
    'synthesis': ['synthesis', 'findings', '综合', '证据综合'],
    'case presentation': ['case presentation', 'case report', '病例 presentation', '病例报告'],
}
DECLARATIONS = {
    'data_availability': r'data\s+availability|数据可得性|数据可用性',
    'ethics': r'ethics\s+(?:statement|approval)|伦理(?:声明|审批)',
    'conflict_of_interest': r'conflict[s]?\s+of\s+interest|利益冲突',
    'funding': r'funding|基金|资助',
    'author_contributions': r'author\s+contributions?|作者贡献',
}
FIG_CAP = re.compile(r'^\s*(?:Figure|Fig\.?|图)\s*(\d+)', re.I)
TAB_CAP = re.compile(r'^\s*(?:Table|表)\s*(\d+)', re.I)
FIG_REF = re.compile(r'\b(?:Figure|Fig\.?)\s*(\d+)|图\s*(\d+)', re.I)
TAB_REF = re.compile(r'\bTable\s*(\d+)|表\s*(\d+)', re.I)


def read_docx(path):
    """返回 (paras, facts)。paras=[(style, text)]；facts 为可编辑性实测。"""
    facts = {'provenance': '', 'paragraphs': 0, 'tables': 0, 'table_rows': 0,
             'inline_images': 0, 'sections': 0, 'style_distribution': {},
             'document_protection': False, 'readonly_recommended': False,
             'heading_styles_present': 0, 'textbox_only': False}
    try:
        from docx import Document  # noqa
        doc = Document(path)
        paras = [(p.style.name if p.style else 'Normal', p.text) for p in doc.paragraphs]
        facts.update({
            'provenance': 'python-docx',
            'paragraphs': len(doc.paragraphs), 'tables': len(doc.tables),
            'table_rows': sum(len(t.rows) for t in doc.tables),
            'inline_images': len(doc.inline_shapes), 'sections': len(doc.sections),
        })
        facts['style_distribution'] = dict(Counter(s for s, _ in paras))
        facts['heading_styles_present'] = sum(
            1 for s, _ in paras if re.match(r'Heading\s*\d|标题\s*\d', s or ''))
        # 保护设置需读 settings.xml
        with zipfile.ZipFile(path) as z:
            if 'word/settings.xml' in z.namelist():
                st = z.read('word/settings.xml').decode('utf-8', 'replace')
                facts['document_protection'] = '<w:documentProtection' in st
                facts['readonly_recommended'] = '<w:writeProtection' in st
        return paras, facts
    except ImportError:
        pass
    except Exception as e:
        facts['provenance_error'] = f'python-docx 解析失败: {type(e).__name__}'

    # ---- 纯标准库 OOXML 兜底 ----
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if 'word/document.xml' not in names:
                return [], facts
            root = ET.fromstring(z.read('word/document.xml'))
            paras = []
            for p in root.iter(f'{W}p'):
                style = ''
                ppr = p.find(f'{W}pPr')
                if ppr is not None:
                    ps = ppr.find(f'{W}pStyle')
                    if ps is not None:
                        style = ps.get(f'{W}val', '')
                txt = ''.join(t.text or '' for t in p.iter(f'{W}t'))
                paras.append((style or 'Normal', txt))
            tbls = list(root.iter(f'{W}tbl'))
            facts.update({
                'provenance': 'stdlib_ooxml',
                'paragraphs': len(paras), 'tables': len(tbls),
                'table_rows': sum(len(list(t.iter(f'{W}tr'))) for t in tbls),
                'inline_images': len(list(root.iter(
                    '{http://schemas.openxmlformats.org/drawingml/2006/main}blip'))),
                'sections': len(list(root.iter(f'{W}sectPr'))),
            })
            facts['style_distribution'] = dict(Counter(s for s, _ in paras))
            facts['heading_styles_present'] = sum(
                1 for s, _ in paras if re.match(r'Heading\d|Heading\s*\d|\d', s or ''))
            if 'word/settings.xml' in names:
                st = z.read('word/settings.xml').decode('utf-8', 'replace')
                facts['document_protection'] = '<w:documentProtection' in st
                facts['readonly_recommended'] = '<w:writeProtection' in st
            # 纯文本框堆砌判定：有文本但无任何标题样式
            nonempty = [t for _s, t in paras if t.strip()]
            facts['textbox_only'] = bool(nonempty) and facts['heading_styles_present'] == 0
            return paras, facts
    except (zipfile.BadZipFile, ET.ParseError, OSError) as e:
        facts['provenance_error'] = f'OOXML 解析失败: {type(e).__name__}'
        return [], facts


def read_markdown(path):
    paras, facts = [], {
        'provenance': 'markdown', 'paragraphs': 0, 'tables': 0, 'table_rows': 0,
        'inline_images': 0, 'sections': 0, 'style_distribution': {},
        'document_protection': False, 'readonly_recommended': False,
        'heading_styles_present': 0, 'textbox_only': False}
    lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    ntab = nrow = nimg = 0
    for ln in lines:
        m = re.match(r'^(#{1,6})\s+(.*)$', ln)
        if m:
            paras.append((f'Heading {len(m.group(1))}', m.group(2).strip()))
            facts['heading_styles_present'] += 1
        elif ln.strip().startswith('|'):
            nrow += 1
            if re.match(r'^\|[\s:|-]+\|$', ln.strip()):
                ntab += 1
        else:
            if ln.strip():
                paras.append(('Normal', ln.strip()))
            nimg += len(re.findall(r'!\[', ln))
    facts.update({'paragraphs': len(paras), 'tables': ntab, 'table_rows': nrow,
                  'inline_images': nimg})
    facts['style_distribution'] = dict(Counter(s for s, _ in paras))
    facts['textbox_only'] = bool(paras) and facts['heading_styles_present'] == 0
    return paras, facts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manuscript')
    ap.add_argument('--out', default='.')
    ap.add_argument('--template', default='imrad', choices=list(TEMPLATES))
    ap.add_argument('--required', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    if not os.path.isfile(a.manuscript):
        print(f'[FATAL] 稿件不存在: {a.manuscript}', file=sys.stderr)
        sys.exit(2)
    ext = os.path.splitext(a.manuscript)[1].lower()
    if ext == '.docx':
        paras, facts = read_docx(a.manuscript)
    elif ext in ('.md', '.txt', '.markdown'):
        paras, facts = read_markdown(a.manuscript)
    else:
        print(f'[FATAL] 不支持的稿件格式: {ext}（支持 .docx/.md/.txt）', file=sys.stderr)
        sys.exit(2)
    if not paras:
        print('[FATAL] 稿件无可解析内容（加密/损坏/空文件）', file=sys.stderr)
        sys.exit(2)

    required = list(TEMPLATES[a.template])
    if a.required and os.path.isfile(a.required):
        required = json.load(open(a.required, encoding='utf-8')).get('sections', required)

    # ---- 章节树 ----
    headings = []
    for i, (style, txt) in enumerate(paras):
        if not txt.strip():
            continue
        m = re.match(r'Heading\s*(\d)', style or '')
        if m:
            headings.append((i, int(m.group(1)), txt.strip()))
    full_text = '\n'.join(t for _s, t in paras)

    sec_rows, issues = [], []
    present = {}
    for key in required:
        names = ALIASES.get(key, [key])
        hit = ''
        for i, lvl, txt in headings:
            low = txt.lower()
            if any(low == n or low.startswith(n) or n in low for n in names):
                hit = txt
                break
        if not hit:
            # 正文里出现同名段落也算存在，但标注"非标题样式"
            for _s, t in paras:
                low = t.strip().lower()
                if any(low == n or low.startswith(n + ':') for n in names):
                    hit = t.strip()
                    issues.append(['section_not_heading_styled', 'medium', key,
                                   f'章节"{key}"存在但未使用标题样式，作者难以导航', hit[:80]])
                    break
        present[key] = bool(hit)
        if not hit:
            issues.append(['section_missing', 'critical', key,
                           f'模板 {a.template} 必需章节缺失: {key}', ''])
        sec_rows.append([key, 'present' if hit else 'MISSING', hit[:80],
                         'yes' if hit else 'no'])

    # ---- 声明字段 ----
    decl_present = {}
    for key, pat in DECLARATIONS.items():
        ok = bool(re.search(pat, full_text, re.I))
        decl_present[key] = ok
        if not ok:
            issues.append(['declaration_missing', 'high', key, '声明字段缺失', ''])
        sec_rows.append([f'declaration:{key}', 'present' if ok else 'MISSING', '', ''])

    # ---- 层级跳级 ----
    prev = 0
    for i, lvl, txt in headings:
        if prev and lvl > prev + 1:
            issues.append(['heading_level_skip', 'medium', f'para#{i}',
                           f'标题层级从 H{prev} 跳到 H{lvl}', txt[:80]])
        prev = lvl

    # ---- 图表实体与正文引用双向对账 ----
    fig_caps, tab_caps = {}, {}
    for i, (_s, t) in enumerate(paras):
        ts = t.strip()
        mf, mt = FIG_CAP.match(ts), TAB_CAP.match(ts)
        if mf:
            n = int(mf.group(1))
            if n in fig_caps:
                issues.append(['figure_number_duplicated', 'high', f'para#{i}',
                               f'图注编号 {n} 重复', ts[:80]])
            fig_caps[n] = (i, ts[:100])
        if mt:
            n = int(mt.group(1))
            if n in tab_caps:
                issues.append(['table_number_duplicated', 'high', f'para#{i}',
                               f'表注编号 {n} 重复', ts[:80]])
            tab_caps[n] = (i, ts[:100])

    fig_refs = {int(g1 or g2) for g1, g2 in FIG_REF.findall(full_text)}
    tab_refs = {int(g1 or g2) for g1, g2 in TAB_REF.findall(full_text)}
    ft_rows = []
    for kind, caps, refs in (('figure', fig_caps, fig_refs), ('table', tab_caps, tab_refs)):
        for n in sorted(set(list(caps.keys()) + list(refs))):
            has_cap, has_ref = n in caps, n in refs
            state = ('matched' if has_cap and has_ref else
                     'caption_without_reference' if has_cap else 'referenced_without_entity')
            if state == 'referenced_without_entity':
                issues.append([f'{kind}_referenced_missing', 'critical', f'{kind}{n}',
                               f'正文引用 {kind} {n} 但无对应实体', ''])
            elif state == 'caption_without_reference':
                issues.append([f'{kind}_uncited', 'medium', f'{kind}{n}',
                               f'{kind} {n} 有题注但正文从未引用', ''])
            ft_rows.append([kind, n, 'yes' if has_cap else 'no', 'yes' if has_ref else 'no',
                            state, caps.get(n, (0, ''))[1]])
        # 编号连续性
        if caps:
            expect = list(range(1, max(caps) + 1))
            gaps = [n for n in expect if n not in caps]
            if gaps:
                issues.append([f'{kind}_numbering_gap', 'high', ','.join(map(str, gaps)),
                               f'{kind} 编号不连续，缺 {gaps}', ''])

    # ---- 可编辑性 ----
    if facts['document_protection']:
        issues.append(['document_protected', 'critical', 'settings.xml',
                       '文档启用了编辑保护，作者无法直接修改', ''])
    if facts['readonly_recommended']:
        issues.append(['readonly_recommended', 'high', 'settings.xml',
                       '文档设置了只读建议', ''])
    if facts['textbox_only']:
        issues.append(['no_heading_structure', 'high', 'document',
                       '全文无任何标题样式（纯文本堆砌），无法按章节继续编辑', ''])
    if facts['provenance'] == 'stdlib_ooxml':
        facts['precision_note'] = '走标准库 OOXML 兜底路径：样式名取自 w:pStyle@val，与 python-docx 显示名可能不同，须人工复核'

    json.dump(facts, open(os.path.join(a.out, 'editable.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    issues.sort(key=lambda x: order.get(x[1], 9))

    def dump(name, header, rows):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    dump('sections.csv', ['item', 'state', 'heading_text', 'required'], sec_rows)
    dump('figures_tables.csv', ['kind', 'number', 'has_caption', 'referenced_in_text',
                                'state', 'caption'], ft_rows)
    dump('issues.csv', ['type', 'severity', 'locator', 'detail', 'context'], issues)

    n_missing = sum(1 for v in present.values() if not v)
    n_decl_missing = sum(1 for v in decl_present.values() if not v)
    n_ft_bad = sum(1 for r in ft_rows if r[4] != 'matched')
    n_crit = sum(1 for x in issues if x[1] in ('critical', 'high'))
    counts = {
        'assertions': [
            {'name': 'required_sections_checked', 'lhs': len(present), 'rhs': len(required)},
            {'name': 'sections_rows = required + declarations',
             'lhs': len(sec_rows), 'rhs': len(required) + len(DECLARATIONS)},
            {'name': 'missing_required_sections = 0', 'lhs': n_missing, 'rhs': 0},
            {'name': 'missing_declarations = 0', 'lhs': n_decl_missing, 'rhs': 0},
            {'name': 'figure_table_unmatched = 0', 'lhs': n_ft_bad, 'rhs': 0},
            {'name': 'editable_not_protected',
             'lhs': 0 if facts['document_protection'] else 1, 'rhs': 1},
            {'name': 'critical_high_issues = 0', 'lhs': n_crit, 'rhs': 0},
        ],
        'template': a.template, 'provenance': facts['provenance'],
        'required_sections': len(required), 'missing_sections': n_missing,
        'declarations_present': sum(decl_present.values()),
        'declarations_missing': n_decl_missing,
        'figures': len(fig_caps), 'tables_captions': len(tab_caps),
        'figure_table_rows': len(ft_rows), 'figure_table_unmatched': n_ft_bad,
        'headings': len(headings), 'issues_by_type': dict(Counter(x[0] for x in issues)),
        'critical_high_issues': n_crit,
        'editable': not facts['document_protection'] and not facts['textbox_only'],
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[STRUCT] template={a.template} provenance={facts["provenance"]} '
          f'headings={len(headings)} paras={facts["paragraphs"]}')
    print(f'[SECTIONS] required={len(required)} missing={n_missing} '
          f'declarations_missing={n_decl_missing}')
    print(f'[FIGTAB] figures={len(fig_caps)} tables={len(tab_caps)} unmatched={n_ft_bad}')
    print(f'[EDITABLE] protected={facts["document_protection"]} '
          f'textbox_only={facts["textbox_only"]}')
    print(f'[RESULT] {"ALL PASS" if not n_crit else f"{n_crit} critical/high"}')
    for x in issues[:8]:
        print(f'  [{x[1]}] {x[0]} {x[2]} :: {x[3]}')
    sys.exit(1 if n_crit else 0)


if __name__ == '__main__':
    main()
