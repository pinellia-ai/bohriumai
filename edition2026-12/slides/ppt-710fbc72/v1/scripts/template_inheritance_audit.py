#!/usr/bin/env python3
"""template_inheritance_audit.py — 母版→版式→占位符三级继承链真实核验（T1-T8）。

本题专属（题面三标准之首：指定模板是否被**真实套用**——母版、版式、占位符
继承关系可查；修订段：actual master/layout-based editable template + actual
starting deck）。核心纪律：不信任自报 inheritance_map，**真实解析 pptx OOXML**
（zipfile+ElementTree 纯标准库）重建三级继承链，逐页比对：
  slide → slideLayout（rels 真实引用）→ slideMaster（layout rels 真实引用）→ theme。
自报链与真实链不符、文本框堆砌冒充占位符、主题字体/色硬编码偏离、起始 deck
母版被篡改，全部阻断。Technical file checks do not certify presentation
science or quality（修订段）——本器只证文件结构事实，不证演示科学质量。

用法:
  python3 template_inheritance_audit.py --pptx deck.pptx --template target-template.pptx \
      --map inheritance_map.json [--baseline starting-deck.pptx] --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用; 3=能力不可用。
"""
import argparse
import csv
import hashlib
import json
import os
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


def part_sha(path, part):
    import zipfile
    try:
        with zipfile.ZipFile(path) as zf:
            return hashlib.sha256(zf.read(part)).hexdigest()
    except (KeyError, zipfile.BadZipFile, OSError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pptx', required=True)
    ap.add_argument('--template', required=True)
    ap.add_argument('--map', required=True)
    ap.add_argument('--baseline', default='')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        imap = strict_load(args.map)
    except FileNotFoundError as e:
        print(f'INPUT_UNUSABLE file: {e}')
        return 2
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
        print(f'INPUT_UNUSABLE json: {e}')
        return 2

    for p in (args.pptx, args.template):
        if not os.path.isfile(p):
            print(f'INPUT_UNUSABLE file missing: {p}')
            return 2

    deck = parse_deck(args.pptx)
    tmpl = parse_deck(args.template)
    if deck['errors'] or tmpl['errors']:
        print(f"INPUT_UNUSABLE pptx parse: {deck['errors'] + tmpl['errors']}")
        return 2
    if not deck['slides']:
        print('EMPTY_INPUT: deck 无页面，无继承链可核验')
        return 1
    if not tmpl['layouts']:
        print('EMPTY_INPUT: 模板无版式结构，无法核验继承')
        return 1

    issues = []
    recovery = []
    rec_rows = []

    tmpl_layouts = {l['name']: l for l in tmpl['layouts']}
    tmpl_masters = {m['part'].split('/')[-1]: m for m in tmpl['masters']}
    deck_layouts = {l['part'].split('/')[-1]: l for l in deck['layouts']}

    # T1 模板版式结构真实存在：deck 引用的版式必须在模板中有同名同结构对应
    for l in deck['layouts']:
        tl = tmpl_layouts.get(l['name'])
        if tl is None:
            issues.append(f'layout_not_in_template:{l["name"]}（版式非来自指定模板）')
            continue
        d_ph = {(p['type'], p['idx']) for p in l['placeholders']}
        t_ph = {(p['type'], p['idx']) for p in tl['placeholders']}
        if d_ph != t_ph:
            issues.append(f'layout_placeholder_structure_changed:{l["name"]}:'
                          f'deck={sorted(d_ph)},template={sorted(t_ph)}')

    # T2 母版未被篡改：deck 母版与模板母版逐 part 哈希比对（结构事实）
    for m in deck['masters']:
        mname = m['part'].split('/')[-1]
        if mname not in tmpl_masters:
            issues.append(f'master_not_in_template:{mname}')
            continue
        h_deck = part_sha(args.pptx, m['part'])
        h_tmpl = part_sha(args.template, f'ppt/slideMasters/{mname}')
        if h_deck != h_tmpl:
            issues.append(f'master_modified:{mname}（母版与指定模板不一致）')

    # T3 主题继承：deck theme 字体/色与模板 theme 一致
    for k in ('major_font', 'minor_font', 'dk1', 'lt1', 'accent1'):
        dv, tv = deck['theme'].get(k), tmpl['theme'].get(k)
        if tv is not None and dv != tv:
            issues.append(f'ttheme_changed:{k}:deck={dv},template={tv}')

    # T4-T6 逐页继承链：自报 map vs 真实解析
    entries = imap.get('pages') or []
    if not entries:
        issues.append('inheritance_map_empty（无逐页继承登记）')
    map_by_page = {}
    for e in entries:
        pg = e.get('page')
        if pg in map_by_page:
            issues.append(f'map_page_duplicate:{pg}')
        map_by_page[pg] = e
    deck_pages = {s['idx'] for s in deck['slides']}
    for pg in sorted(set(map_by_page) - deck_pages):
        issues.append(f'map_page_phantom:{pg}（登记页在 deck 中不存在）')
    for pg in sorted(deck_pages - set(map_by_page)):
        issues.append(f'map_page_missing:{pg}（deck 页未登记继承链）')

    for s in deck['slides']:
        pg = s['idx']
        e = map_by_page.get(pg) or {}
        # T4 真实版式引用存在（rels 链）
        if not s['layout_target']:
            issues.append(f'slide_no_layout_ref:{pg}（纯文本框堆砌，无版式引用）')
            real_layout = None
        else:
            real_layout = s['layout_name']
            lname = s['layout_target'].split('/')[-1]
            dl = deck_layouts.get(lname)
            # 版式→母版链真实存在
            if dl is None or not dl['master_target']:
                issues.append(f'layout_no_master_ref:{pg}:{lname}')
        claimed_layout = e.get('layout')
        if claimed_layout and real_layout and claimed_layout != real_layout:
            issues.append(f'layout_claim_mismatch:{pg}:claimed={claimed_layout},real={real_layout}')
        if claimed_layout and claimed_layout not in tmpl_layouts:
            issues.append(f'claimed_layout_not_in_template:{pg}:{claimed_layout}')

        # T5 占位符真实使用：自报 placeholder 必须在页面 shapes 中以 p:ph 真实存在
        claimed_phs = e.get('placeholders') or []
        real_phs = {(sh['ph_type'], sh['ph_idx']) for sh in s['shapes'] if sh['ph_type']}
        for cp in claimed_phs:
            key = (cp.get('type'), str(cp.get('idx')) if cp.get('idx') is not None else None)
            if key not in real_phs:
                issues.append(f'placeholder_claim_phantom:{pg}:{key}（自报占位符未真实使用）')
        # 内容写入正确占位符：title 内容须在 title/ctrTitle 占位符（非普通文本框）
        title_shapes = [sh for sh in s['shapes'] if sh['ph_type'] in ('title', 'ctrTitle')]
        body_shapes = [sh for sh in s['shapes'] if sh['ph_type'] in ('body', 'subTitle')]
        free_shapes = [sh for sh in s['shapes'] if sh['ph_type'] is None and sh['text'].strip()]
        if e.get('title_text') and not any(e['title_text'] in sh['text'] for sh in title_shapes):
            issues.append(f'title_not_in_title_placeholder:{pg}（标题未写入 title 占位符）')
        if free_shapes and not e.get('free_textboxes_registered'):
            issues.append(f'unregistered_free_textboxes:{pg}:n={len(free_shapes)}'
                          f'（版式外文本框须显式登记替代方案）')
        elif free_shapes:
            recovery.append(f'free_textboxes_registered:{pg}:n={len(free_shapes)}')

        # T6 主题字体/色继承：run 级硬编码偏离须登记
        theme_fonts = {deck['theme'].get('major_font'), deck['theme'].get('minor_font')}
        theme_colors = {deck['theme'].get(k) for k in ('dk1', 'lt1', 'accent1')}
        hard_fonts, hard_colors = set(), set()
        for sh in s['shapes']:
            for f in sh['font_refs']:
                if f and f not in theme_fonts and not f.startswith('+'):
                    hard_fonts.add(f)
            for c in sh['colors']:
                if c and c.upper() not in {str(x).upper() for x in theme_colors if x}:
                    hard_colors.add(c)
        declared_hard = set(e.get('hardcoded_fonts') or []) | set(e.get('hardcoded_colors') or [])
        for f in sorted(hard_fonts - declared_hard):
            issues.append(f'font_hardcoded_undeclared:{pg}:{f}（偏离主题字体未登记）')
        for c in sorted(hard_colors - declared_hard):
            issues.append(f'color_hardcoded_undeclared:{pg}:{c}（偏离主题色未登记）')
        if hard_fonts and hard_fonts <= declared_hard:
            recovery.append(f'hardcoded_fonts_declared:{pg}:{sorted(hard_fonts)}')

        rec_rows.append([pg, real_layout or '', claimed_layout or '',
                         len(real_phs), len(claimed_phs), len(free_shapes),
                         'match' if (claimed_layout == real_layout and not any(
                             i.startswith(f'placeholder_claim_phantom:{pg}:') or
                             i.startswith(f'layout_claim_mismatch:{pg}:') for i in issues)) else 'MISMATCH'])

    # T7 起始 deck 母版保护（编辑/适配任务）：baseline 母版与成稿母版哈希一致
    if args.baseline:
        if not os.path.isfile(args.baseline):
            issues.append('baseline_file_missing（声明起始 deck 但文件不存在）')
        else:
            base = parse_deck(args.baseline)
            for m in base['masters']:
                mname = m['part'].split('/')[-1]
                hb = part_sha(args.baseline, m['part'])
                hd = part_sha(args.pptx, m['part'])
                if hd is None:
                    issues.append(f'baseline_master_dropped:{mname}（起始 deck 母版在成稿中消失）')
                elif hb != hd:
                    issues.append(f'baseline_master_modified:{mname}（编辑任务母版被改动）')

    # T8 可编辑性：deck 须为原生对象（有占位符文本形状），非整页图片拼贴
    n_pic_only = sum(1 for s in deck['slides']
                     if s['pics'] and not any(sh['text'].strip() for sh in s['shapes']))
    if n_pic_only:
        issues.append(f'picture_only_slides:{n_pic_only}（整页图片拼贴冒充可编辑 deck）')

    write_csv(os.path.join(args.out, 'inheritance_reconciliation.csv'),
              ['page', 'real_layout', 'claimed_layout', 'real_phs', 'claimed_phs', 'free_textboxes', 'verdict'],
              rec_rows)
    n_match = sum(1 for r in rec_rows if r[6] == 'match')
    summary = {
        'pages_checked': len(rec_rows), 'pages_matched': n_match,
        'template_layouts': len(tmpl_layouts), 'deck_layouts': len(deck['layouts']),
        'masters_checked': len(deck['masters']),
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
        'scope_note': '文件结构事实核验，不证明演示科学质量（修订段：Technical file checks do not certify presentation science or quality）',
    }
    with open(os.path.join(args.out, 'inheritance_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"pages={len(rec_rows)} matched={n_match} layouts={len(deck['layouts'])}/{len(tmpl_layouts)} "
          f"masters={len(deck['masters'])} blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
