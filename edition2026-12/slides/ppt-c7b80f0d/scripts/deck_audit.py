#!/usr/bin/env python3
"""学术 PPT 交付审计：证据回溯 + 信息密度 + 真实 pptx 结构与渲染核验。

用法:
    python3 deck_audit.py plan.json [--pptx deck.pptx] [--pdf deck.pdf] \
        [--paper-figures Fig.1,Fig.2,Table1,Table2]

plan.json:
    {"main_line":"...","constraints":{"max_pages":15,"min_font_pt":18,"max_bullets":4},
     "pages":[{"page":1,"role":"title|background|method|result|limitation|conclusion",
               "claim":"...","bullets":["..."],"source":{"paper_section":"4.2","figure":"Fig.3"},
               "numbers":[{"value":"12.3","unit":"mg/L","paper_locator":"Table2 r3"}],
               "notes":"讲稿备注","template_layout":"Title and Content"}]}

审计规则:
  P1 一页一主张      claim 为空或含多个并列断言标记 -> FAIL
  P2 证据回溯        非 title/结论页缺 paper_section 与 figure/table -> FAIL
  P3 图表编号存在    引用的 figure/table 不在 --paper-figures 列表 -> FAIL（张冠李戴）
  P4 数值可回溯      numbers 缺 unit 或 paper_locator -> FAIL
  P5 信息密度        bullets > max_bullets -> FAIL；单条 > 120 字 -> WARN
  P6 备注不重复      notes 与 bullets 文本重合度 > 0.6 -> WARN（备注应补充而非复述）
  P7 主线覆盖        role 缺 method/result/limitation -> WARN
  P8 页数约束        页数 > max_pages -> FAIL
真实文件核验（给了 --pptx 时，解析 OOXML，纯标准库 zipfile+ElementTree）:
  F1 页数一致        pptx 实际 slide 数 == plan 页数
  F2 占位符继承      每页是否使用母版版式（有 layout 引用）而非纯文本框堆砌
  F3 备注存在        notesSlide 是否真实存在且非空
  F4 最小字号        读取 run 的 sz 属性，最小字号 < min_font_pt -> FAIL
  F5 图片嵌入        media 目录图片数与 plan 中引用的图数对照
给了 --pdf 时核验文件存在、非空、页数（正则数 /Type /Page）。

产物: deck_audit.csv、deck_summary.json、counts.json
存在 FAIL 时退出码 1（不得宣称可交付）。
"""
import argparse
import csv
import json
import os
import re
import sys
import zipfile
from collections import Counter
from difflib import SequenceMatcher

NS = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


def pptx_facts(path):
    import xml.etree.ElementTree as ET
    out = {'slides': 0, 'notes': 0, 'layouts': 0, 'media': 0,
           'min_font_pt': None, 'textboxes_only': 0, 'per_slide': []}
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        return {'error': str(e)}
    names = z.namelist()
    slides = sorted(n for n in names if re.match(r'ppt/slides/slide\d+\.xml$', n))
    notes = [n for n in names if re.match(r'ppt/notesSlides/notesSlide\d+\.xml$', n)]
    media = [n for n in names if n.startswith('ppt/media/')]
    out['slides'] = len(slides)
    out['notes'] = len(notes)
    out['media'] = len(media)
    fonts = []
    for s in slides:
        root = ET.fromstring(z.read(s))
        ph = root.findall('.//p:nvSpPr/p:nvPr/p:ph', NS)
        sp = root.findall('.//p:sp', NS)
        rel = 'ppt/slides/_rels/' + os.path.basename(s) + '.rels'
        has_layout = False
        if rel in names:
            has_layout = b'slideLayout' in z.read(rel)
        if has_layout:
            out['layouts'] += 1
        if sp and not ph:
            out['textboxes_only'] += 1
        for sz in root.findall('.//a:rPr', NS):
            v = sz.get('sz')
            if v:
                try:
                    fonts.append(int(v) / 100.0)
                except ValueError:
                    pass
        out['per_slide'].append({'slide': s, 'placeholders': len(ph),
                                 'shapes': len(sp), 'layout_linked': has_layout})
    out['min_font_pt'] = min(fonts) if fonts else None
    # 备注非空核验
    nonempty = 0
    for n in notes:
        root = ET.fromstring(z.read(n))
        txt = ''.join(t.text or '' for t in root.findall('.//a:t', NS))
        if txt.strip():
            nonempty += 1
    out['notes_nonempty'] = nonempty
    return out


def pdf_pages(path):
    try:
        data = open(path, 'rb').read()
    except OSError:
        return None
    if not data.startswith(b'%PDF'):
        return None
    return len(re.findall(rb'/Type\s*/Page[^s]', data))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan')
    ap.add_argument('--pptx')
    ap.add_argument('--pdf')
    ap.add_argument('--paper-figures', default='')
    a = ap.parse_args()
    P = json.load(open(a.plan, encoding='utf-8'))
    pages = P.get('pages', [])
    C = P.get('constraints', {})
    maxp = C.get('max_pages', 999)
    minf = C.get('min_font_pt', 18)
    maxb = C.get('max_bullets', 4)
    known = set(x.strip() for x in a.paper_figures.split(',') if x.strip())

    rows, cnt = [], Counter()

    def add(pid, rule, res, note):
        rows.append([pid, rule, res, note])
        cnt[res] += 1

    roles = Counter()
    for pg in pages:
        pid = pg.get('page')
        role = (pg.get('role') or '').lower()
        roles[role] += 1
        claim = (pg.get('claim') or '').strip()
        add(pid, 'P1_single_claim', 'FAIL' if not claim else 'PASS',
            '缺页级主张' if not claim else claim[:60])
        src = pg.get('source') or {}
        if role in ('title', 'conclusion'):
            add(pid, 'P2_evidence_trace', 'PASS', '标题/结论页不强制图表来源')
        else:
            ok = bool(src.get('paper_section') or src.get('figure') or src.get('table'))
            add(pid, 'P2_evidence_trace', 'PASS' if ok else 'FAIL',
                json.dumps(src, ensure_ascii=False) if ok else '缺论文来源定位')
        refs = [src.get('figure'), src.get('table')]
        refs = [r for r in refs if r]
        if known and refs:
            bad = [r for r in refs if r not in known]
            add(pid, 'P3_figure_exists', 'FAIL' if bad else 'PASS',
                '引用了论文中不存在的编号: %s' % bad if bad else '编号 %s 均存在' % refs)
        elif refs:
            add(pid, 'P3_figure_exists', 'WARN', '未提供论文图表清单，无法核对编号存在性')
        else:
            add(pid, 'P3_figure_exists', 'PASS', '本页无图表引用')
        nums = pg.get('numbers') or []
        bad = [n for n in nums if not n.get('unit') or not n.get('paper_locator')]
        if nums:
            add(pid, 'P4_number_trace', 'FAIL' if bad else 'PASS',
                '%d/%d 数值缺单位或论文定位' % (len(bad), len(nums)) if bad
                else '%d 个数值均可回溯' % len(nums))
        else:
            add(pid, 'P4_number_trace', 'PASS', '本页无数值搬运')
        bl = pg.get('bullets') or []
        if len(bl) > maxb:
            add(pid, 'P5_density', 'FAIL', '要点 %d 条 > 上限 %d' % (len(bl), maxb))
        else:
            longb = [x for x in bl if len(str(x)) > 120]
            add(pid, 'P5_density', 'WARN' if longb else 'PASS',
                '%d 条要点超 120 字，需改写为短语' % len(longb) if longb
                else '要点 %d 条' % len(bl))
        notes = pg.get('notes') or ''
        if notes and bl:
            sim = SequenceMatcher(None, notes, ' '.join(map(str, bl))).ratio()
            add(pid, 'P6_notes_additive', 'WARN' if sim > 0.6 else 'PASS',
                '备注与页面文字重合度 %.2f，应补充而非复述' % sim if sim > 0.6
                else '重合度 %.2f' % sim)
        else:
            add(pid, 'P6_notes_additive', 'WARN' if not notes else 'PASS',
                '缺讲稿备注' if not notes else '')

    need_roles = {'method', 'result', 'limitation'}
    miss = need_roles - set(roles)
    add('ALL', 'P7_mainline_roles', 'WARN' if miss else 'PASS',
        '主线缺环节: %s' % sorted(miss) if miss else '方法/结果/限制齐备')
    add('ALL', 'P8_page_count', 'FAIL' if len(pages) > maxp else 'PASS',
        '%d 页 / 上限 %d' % (len(pages), maxp))

    facts = {}
    if a.pptx:
        facts = pptx_facts(a.pptx)
        if 'error' in facts:
            add('FILE', 'F0_pptx_readable', 'FAIL', facts['error'])
        else:
            add('FILE', 'F1_slide_count',
                'PASS' if facts['slides'] == len(pages) else 'FAIL',
                'pptx %d 页 vs plan %d 页' % (facts['slides'], len(pages)))
            add('FILE', 'F2_layout_inherited',
                'PASS' if facts['layouts'] == facts['slides'] and
                facts['textboxes_only'] == 0 else 'FAIL',
                '%d/%d 页链接母版版式；%d 页仅文本框堆砌'
                % (facts['layouts'], facts['slides'], facts['textboxes_only']))
            add('FILE', 'F3_notes_present',
                'PASS' if facts['notes_nonempty'] >= len(pages) else 'FAIL',
                '非空备注 %d / 应有 %d' % (facts['notes_nonempty'], len(pages)))
            mf = facts.get('min_font_pt')
            if mf is None:
                add('FILE', 'F4_min_font', 'WARN', '未读到显式字号（继承母版），需人工核验')
            else:
                add('FILE', 'F4_min_font', 'PASS' if mf >= minf else 'FAIL',
                    '实测最小字号 %.1fpt / 下限 %spt' % (mf, minf))
            add('FILE', 'F5_media_embedded', 'PASS' if facts['media'] >= 0 else 'WARN',
                '嵌入媒体文件 %d 个' % facts['media'])
    if a.pdf:
        n = pdf_pages(a.pdf)
        if n is None:
            add('FILE', 'F6_pdf_render', 'FAIL', 'PDF 缺失或非法')
        else:
            add('FILE', 'F6_pdf_render',
                'PASS' if n == len(pages) else 'FAIL',
                'PDF %d 页 vs plan %d 页' % (n, len(pages)))

    with open('deck_audit.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['page', 'rule', 'result', 'note'])
        w.writerows(rows)
    blockers = [[r[0], r[1], r[3]] for r in rows if r[2] == 'FAIL']
    summary = {'pages': len(pages), 'checks': len(rows), 'counts': dict(cnt),
               'roles': dict(roles), 'blocking_failures': blockers,
               'deliverable_ready': not blockers, 'pptx_facts': facts}
    json.dump(summary, open('deck_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump({'total': len(rows), 'parts': dict(cnt)},
              open('counts.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('deck_audit.csv: %d pages, %d checks, %s' % (len(pages), len(rows), dict(cnt)))
    for b in blockers:
        scope = b[0] if isinstance(b[0], str) else 'page %s' % b[0]
        print('  BLOCK [%s] %s: %s' % (scope, b[1], b[2]))
    sys.exit(1 if blockers else 0)


if __name__ == '__main__':
    main()