#!/usr/bin/env python3
"""evidence_export_audit.py — 页级证据映射/数字回链/导出渲染一致性审计（E1-E8）。

本题专属（题面三标准之二三：页内内容与源论文和图表对得上；整册版式与导出
结果可复跑逐页核对。修订段：full-source/uncertainty rules；Technical file
checks do not certify presentation science or quality）。核心纪律：
每页主张/数字/图号必须回链**真实源材料文件**（逐字/数值定位重抽核验，
不信任自报 locator）；导出 PDF/PNG 真实存在且页数/字体/图片与 pptx 对账；
字体替换/图片丢失/备注错位逐项登记不掩盖；无法核验项显式 uncertainty。

用法:
  python3 evidence_export_audit.py --pptx deck.pptx --evidence evidence_map.json \
      --source paper_source.json [--pdf deck.pdf] [--png-dir pages/] \
      --export-log export_log.json --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用。
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_pptx import parse_deck  # noqa: E402


def strict_load(path):
    def bad_constant(x):
        raise ValueError(f'non_finite_constant:{x}')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=bad_constant)


def write_csv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def pdf_page_count(path):
    """纯标准库数 PDF 页对象（/Type /Page 非 /Pages）；压缩流内不可见时返回 None。"""
    try:
        with open(path, 'rb') as fh:
            blob = fh.read()
    except OSError:
        return None
    n = len(re.findall(rb'/Type\s*/Page[^s]', blob))
    return n if n > 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pptx', required=True)
    ap.add_argument('--evidence', required=True)
    ap.add_argument('--source', required=True)
    ap.add_argument('--pdf', default='')
    ap.add_argument('--png-dir', default='')
    ap.add_argument('--export-log', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        ev = strict_load(args.evidence)
        src = strict_load(args.source)
        elog = strict_load(args.export_log)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2
    if not os.path.isfile(args.pptx):
        print(f'INPUT_UNUSABLE file missing: {args.pptx}')
        return 2

    deck = parse_deck(args.pptx)
    if deck['errors']:
        print(f"INPUT_UNUSABLE pptx parse: {deck['errors']}")
        return 2
    if not deck['slides']:
        print('EMPTY_INPUT: deck 无页面，无证据映射可核验')
        return 1

    issues = []
    recovery = []
    rec_rows = []

    # 源材料索引：sections（逐字文本）/ figures（图号+图注）/ numbers（值+定位）
    sections = {str(k): str(v) for k, v in (src.get('sections') or {}).items()}
    figures = {str(k): v for k, v in (src.get('figures') or {}).items()}
    numbers = src.get('numbers') or []
    num_index = {}
    for nrec in numbers:
        key = (str(nrec.get('value')), str(nrec.get('locator', '')))
        num_index[key] = nrec

    entries = ev.get('pages') or []
    if not entries:
        issues.append('evidence_map_empty（无逐页证据登记）')
    ev_by_page = {}
    for e in entries:
        pg = e.get('page')
        if pg in ev_by_page:
            issues.append(f'evidence_page_duplicate:{pg}')
        ev_by_page[pg] = e
    deck_pages = {s['idx'] for s in deck['slides']}
    for pg in sorted(set(ev_by_page) - deck_pages):
        issues.append(f'evidence_page_phantom:{pg}')
    for pg in sorted(deck_pages - set(ev_by_page)):
        issues.append(f'evidence_page_missing:{pg}（deck 页无证据映射）')

    for s in deck['slides']:
        pg = s['idx']
        e = ev_by_page.get(pg) or {}
        page_text = norm_ws(' '.join(sh['text'] for sh in s['shapes']))
        role = e.get('role', '')

        # E1 页级主张存在且真实出现在页面文本（自报 claim≠页面内容检出）
        claim = str(e.get('claim', '')).strip()
        if role not in ('title', 'conclusion', 'agenda') and not claim:
            issues.append(f'page_claim_missing:{pg}')
        if claim and norm_ws(claim) not in page_text:
            issues.append(f'claim_not_on_page:{pg}（登记主张未真实出现在页面）')

        # E2 源定位逐字回链：locator 指向的章节文本须真实包含引用片段
        locators = e.get('source_locators') or []
        if role not in ('title', 'agenda') and not locators:
            issues.append(f'source_locator_missing:{pg}（内容页无源定位）')
        for loc in locators:
            sec = str(loc.get('section', ''))
            quote = str(loc.get('quote', ''))
            if sec not in sections:
                issues.append(f'source_section_unknown:{pg}:{sec}（幻影章节）')
                continue
            if quote and norm_ws(quote) not in norm_ws(sections[sec]):
                issues.append(f'source_quote_not_verbatim:{pg}:{sec}（引用非源文逐字）')
            rec_rows.append([f'quote:{pg}', sec, len(quote),
                             'verbatim' if quote and norm_ws(quote) in norm_ws(sections[sec]) else 'check',
                             '', 'match' if (not quote or norm_ws(quote) in norm_ws(sections[sec])) else 'MISMATCH'])

        # E3 数字回链：页面数字须与源 numbers 登记值+定位一致（改写事实检出）
        for nrec in (e.get('numbers') or []):
            val = str(nrec.get('value'))
            loc = str(nrec.get('locator', ''))
            if (val, loc) not in num_index:
                issues.append(f'number_not_in_source:{pg}:{val}@{loc}（数字无源登记）')
                continue
            if val not in page_text:
                issues.append(f'number_not_on_page:{pg}:{val}（登记数字未出现在页面）')
            unit = nrec.get('unit')
            src_unit = num_index[(val, loc)].get('unit')
            if unit and src_unit and str(unit) != str(src_unit):
                issues.append(f'number_unit_changed:{pg}:{val}:{unit}≠{src_unit}')

        # E4 图号引用真实存在：页面引用图号须在源 figures 且嵌入图与登记一致
        for fig in (e.get('figures') or []):
            fid = str(fig.get('figure_id', ''))
            if fid not in figures:
                issues.append(f'figure_unknown:{pg}:{fid}（张冠李戴：源无此图号）')
                continue
            media = fig.get('media')
            real_media = {pc['media'] for pc in s['pics']}
            if media and media not in real_media:
                issues.append(f'figure_not_embedded:{pg}:{fid}:{media}（登记图未真实嵌入）')
            caption = str(figures[fid].get('caption', ''))
            page_caption = str(fig.get('caption', ''))
            if page_caption and caption and norm_ws(page_caption) != norm_ws(caption):
                issues.append(f'figure_caption_changed:{pg}:{fid}（图注被改写）')

        # E5 备注真实存在且非复述（notes 与页面文本重合度>0.85 视为复述）
        notes = deck['notes'].get(pg, '')
        if e.get('notes_expected') and not notes.strip():
            issues.append(f'notes_missing:{pg}（登记须有讲稿备注但 notesSlide 为空）')
        if notes.strip() and page_text:
            nw = set(norm_ws(notes).split())
            pw = set(page_text.split())
            if nw and len(nw & pw) / len(nw) > 0.85:
                recovery.append(f'notes_restate_page:{pg}（备注高度复述页面，建议补充讲解）')

        # E6 不确定性登记：无法核验项须显式标注（full-source/uncertainty rules）
        if e.get('unverifiable') and not e.get('uncertainty_note'):
            issues.append(f'unverifiable_without_note:{pg}')

    # E7 导出渲染一致性：PDF/PNG 真实存在+页数对账+字体替换/图片丢失登记
    n_pages = len(deck['slides'])
    pdf_ok = None
    if args.pdf:
        if not os.path.isfile(args.pdf) or os.path.getsize(args.pdf) == 0:
            issues.append('export_pdf_missing_or_empty')
        else:
            pc = pdf_page_count(args.pdf)
            if pc is None:
                recovery.append('pdf_page_count_unavailable（压缩流，页数须人工核验）')
            elif pc != n_pages:
                issues.append(f'export_pdf_page_mismatch:pdf={pc},pptx={n_pages}')
            pdf_ok = True
    if args.png_dir:
        if not os.path.isdir(args.png_dir):
            issues.append('export_png_dir_missing')
        else:
            pngs = sorted(f for f in os.listdir(args.png_dir) if f.lower().endswith('.png'))
            if len(pngs) != n_pages:
                issues.append(f'export_png_count_mismatch:png={len(pngs)},pptx={n_pages}')
    if not args.pdf and not args.png_dir:
        issues.append('export_preview_absent（可编辑产物须附真实渲染预览）')

    # 导出日志逐项登记核验
    subs = elog.get('font_substitution') or []
    lost = elog.get('images_lost')
    notes_ok = elog.get('notes_ok')
    params = elog.get('params_recorded')
    if subs and not elog.get('font_substitution_registered'):
        issues.append(f'font_substitution_unregistered:{len(subs)}（字体替换未逐项登记）')
    if isinstance(lost, int) and lost > 0 and not elog.get('images_lost_disposition'):
        issues.append(f'images_lost_unhandled:{lost}（图片丢失无处置登记）')
    if notes_ok is False and not elog.get('notes_misalignment_note'):
        issues.append('notes_misalignment_unregistered（备注错位未登记）')
    if params is not True:
        issues.append('export_params_not_recorded（导出参数未记录，不可复跑）')
    # 导出日志自报图片数与 deck 真实嵌入数对账
    real_pics = sum(len(s['pics']) for s in deck['slides'])
    rep_pics = elog.get('images_exported')
    if isinstance(rep_pics, int) and rep_pics != real_pics - (lost or 0):
        issues.append(f'export_image_count_mismatch:reported={rep_pics},'
                      f'real={real_pics},lost={lost or 0}')

    # E8 源材料版本锁定：source digest 与登记一致
    import hashlib
    dg_calc = hashlib.sha256(json.dumps(src, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
    dg_rep = str(ev.get('source_digest', ''))
    if not dg_rep:
        issues.append('source_digest_missing（证据映射未锁定源版本）')
    elif dg_rep != dg_calc:
        issues.append('source_digest_mismatch（登记源版本≠实际源材料）')

    write_csv(os.path.join(args.out, 'evidence_reconciliation.csv'),
              ['item', 'locator', 'size', 'check', 'extra', 'verdict'], rec_rows)
    n_match = sum(1 for r in rec_rows if r[5] == 'match')
    summary = {
        'pages_checked': n_pages, 'quote_checks': len(rec_rows), 'quote_matched': n_match,
        'figures_in_source': len(figures), 'numbers_in_source': len(numbers),
        'export_pdf_checked': bool(pdf_ok), 'export_png_checked': bool(args.png_dir),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
        'scope_note': '证据回链与导出文件事实核验，不证明演示科学质量',
    }
    with open(os.path.join(args.out, 'evidence_export_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"pages={n_pages} quotes={len(rec_rows)} matched={n_match} "
          f"pdf={'yes' if args.pdf else 'no'} png={'yes' if args.png_dir else 'no'} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
