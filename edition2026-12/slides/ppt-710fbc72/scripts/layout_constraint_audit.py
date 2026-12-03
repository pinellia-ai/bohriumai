#!/usr/bin/env python3
"""layout_constraint_audit.py — 版心/溢出/字号阶梯/图表等比/批量一致性审计（L1-L8）。

本题专属（题面方向2/4/5：固定版心内定位对齐、文本溢出以可解释字号阶梯处理
而非压到不可读、图表等比缩放绝不拉伸、整册页脚/页码/标题位/字号层级统一；
修订段：fixed audience/time/slide count）。核心纪律：全部从**真实解析的 pptx
几何与文本**重抽——形状坐标越出版心、文本估算高度超出容器（溢出硬塞）、
字号低于可读下限或跳档无登记、图片容器宽高比≠源图宽高比（拉伸变形）、
页脚/页码/标题位跨页不一致，全部阻断。约束参数从 workorder 读取不硬编码。

用法:
  python3 layout_constraint_audit.py --pptx deck.pptx --workorder workorder.json \
      --media-dir DIR --out OUTDIR
退出码: 0=全部通过; 1=有阻断/空输入; 2=输入不可用。
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_pptx import parse_deck, png_size, EMU_IN  # noqa: E402

# 文本高度估算：中文字符宽≈字号pt，行高≈1.2×字号；EMU/pt=12700
EMU_PT = 12700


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


def est_text_height_emu(text, font_pt, box_cx_emu):
    """估算文本渲染高度：每行容纳字符数=盒宽/(字号×EMU_PT)（中文口径），
    行高=1.2×字号。保守估算（不低估溢出）。"""
    if not text or not font_pt or not box_cx_emu:
        return 0
    chars_per_line = max(1, int(box_cx_emu / (font_pt * EMU_PT)))
    n_lines = 0
    for line in text.split('\n'):
        n_lines += max(1, -(-len(line) // chars_per_line))
    return int(n_lines * font_pt * 1.2 * EMU_PT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pptx', required=True)
    ap.add_argument('--workorder', required=True)
    ap.add_argument('--media-dir', default='')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    try:
        wo = strict_load(args.workorder)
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
        print('EMPTY_INPUT: deck 无页面，无版式可核验')
        return 1

    issues = []
    recovery = []
    rec_rows = []

    # 约束从 workorder 读取（不硬编码）
    slide_w, slide_h = deck['slide_size'] or (12192000, 6858000)
    margin = wo.get('margin_emu') or {}
    mx = int(margin.get('x', 457200))
    my = int(margin.get('y', 457200))
    body_x0, body_y0 = mx, my
    body_x1, body_y1 = slide_w - mx, slide_h - my
    min_font = float(wo.get('min_font_pt', 14))
    font_ladder = sorted(float(x) for x in (wo.get('font_ladder_pt') or [32, 24, 18, 14]))
    max_pages = wo.get('total_slide_count')
    tolerance = float(wo.get('aspect_tolerance', 0.02))
    footer_rule = wo.get('footer_text')
    title_y_tol = int(wo.get('title_y_tolerance_emu', 91440))  # 0.1in

    # L1 页数硬约束（修订段 fixed slide count）
    n_pages = len(deck['slides'])
    if isinstance(max_pages, int) and n_pages != max_pages:
        issues.append(f'slide_count_violation:actual={n_pages},workorder={max_pages}')

    # L2 版心约束：所有形状（页脚/页码除外）须在版心内
    for s in deck['slides']:
        pg = s['idx']
        for sh in s['shapes']:
            if sh['ph_type'] in ('ftr', 'sldNum', 'dt'):
                continue
            if sh['x'] is None or sh['cx'] is None:
                continue
            if sh['x'] < body_x0 - 1000 or sh['y'] < body_y0 - 1000 or \
               sh['x'] + sh['cx'] > body_x1 + 1000 or sh['y'] + sh['cy'] > body_y1 + 1000:
                issues.append(f'shape_out_of_body:{pg}:ph={sh["ph_type"]},'
                              f'box=({sh["x"]},{sh["y"]},{sh["cx"]},{sh["cy"]})')
        for pc in s['pics']:
            if pc['x'] is None:
                continue
            if pc['x'] < body_x0 - 1000 or pc['y'] < body_y0 - 1000 or \
               pc['x'] + pc['cx'] > body_x1 + 1000 or pc['y'] + pc['cy'] > body_y1 + 1000:
                issues.append(f'picture_out_of_body:{pg}:{pc["media"]}')

    # L3 文本溢出估算：文本高度超出容器高度 → 须有阶梯处置登记（精简/降档/拆页）
    ladder_actions = {int(k): v for k, v in (wo.get('overflow_actions') or {}).items()}
    for s in deck['slides']:
        pg = s['idx']
        for sh in s['shapes']:
            if not sh['text'].strip() or sh['font_sz'] is None or sh['cy'] is None:
                continue
            est = est_text_height_emu(sh['text'], sh['font_sz'], sh['cx'])
            if est > sh['cy'] * 1.05:  # 5% 容差
                act = ladder_actions.get(pg)
                if not act:
                    issues.append(f'text_overflow_unhandled:{pg}:ph={sh["ph_type"]},'
                                  f'est_h={est}>box_h={sh["cy"]}（溢出无阶梯处置登记）')
                else:
                    recovery.append(f'overflow_action_registered:{pg}:{act}')

    # L4 字号可读下限 + 阶梯跳档登记
    font_changes = {int(k): v for k, v in (wo.get('font_scale_steps') or {}).items()}
    for s in deck['slides']:
        pg = s['idx']
        for sh in s['shapes']:
            if sh['ph_type'] in ('ftr', 'sldNum', 'dt') or sh['font_sz'] is None:
                continue
            if sh['font_sz'] < min_font:
                issues.append(f'font_below_readable:{pg}:ph={sh["ph_type"]},'
                              f'sz={sh["font_sz"]}<{min_font}（压字号硬塞）')
            if font_ladder and sh['font_sz'] not in font_ladder:
                if pg not in font_changes:
                    issues.append(f'font_off_ladder_undeclared:{pg}:sz={sh["font_sz"]},'
                                  f'ladder={font_ladder}')
                else:
                    recovery.append(f'font_step_declared:{pg}:{font_changes[pg]}')

    # L5 图表等比缩放：容器宽高比 vs 源图真实宽高比（PNG IHDR 重抽）
    for s in deck['slides']:
        pg = s['idx']
        for pc in s['pics']:
            if not pc['media'] or pc['cx'] is None or pc['cy'] is None:
                continue
            mpath = os.path.join(args.media_dir, pc['media']) if args.media_dir else None
            if not mpath or not os.path.isfile(mpath):
                issues.append(f'figure_source_missing:{pg}:{pc["media"]}（图源文件失效）')
                continue
            with open(mpath, 'rb') as fh:
                blob = fh.read()
            wh = png_size(blob)
            if wh is None:
                recovery.append(f'figure_format_not_png:{pg}:{pc["media"]}（宽高比须人工核验）')
                continue
            src_w, src_h = wh
            # srcRect 裁切后有效源宽高
            sr = pc['src_rect'] or {}
            eff_w = src_w * (1 - (sr.get('l', 0) + sr.get('r', 0)) / 100000.0)
            eff_h = src_h * (1 - (sr.get('t', 0) + sr.get('b', 0)) / 100000.0)
            if eff_w <= 0 or eff_h <= 0:
                issues.append(f'figure_crop_invalid:{pg}:{pc["media"]}')
                continue
            src_aspect = eff_w / eff_h
            box_aspect = pc['cx'] / pc['cy']
            dev = abs(box_aspect - src_aspect) / src_aspect
            if dev > tolerance:
                issues.append(f'figure_stretched:{pg}:{pc["media"]}:'
                              f'box_aspect={box_aspect:.4f},src_aspect={src_aspect:.4f},dev={dev:.4f}'
                              f'（拉伸变形，须等比缩放或裁切）')
            rec_rows.append([f'figure:{pg}', pc['media'], round(src_aspect, 4), round(box_aspect, 4),
                             round(dev, 4), 'match' if dev <= tolerance else 'MISMATCH'])

    # L6 批量一致性：页脚文本统一（规则来自 workorder）
    if footer_rule is not None:
        for s in deck['slides']:
            if s['footer'] != footer_rule:
                issues.append(f'footer_inconsistent:{s["idx"]}:actual={s["footer"]!r},rule={footer_rule!r}')

    # L7 页码连续且与物理页序一致
    for s in deck['slides']:
        pn = s['page_number']
        if pn is None:
            issues.append(f'page_number_missing:{s["idx"]}')
        elif str(pn).strip() != str(s['idx']):
            issues.append(f'page_number_mismatch:{s["idx"]}:printed={pn}')

    # L8 标题位置跨页一致（同版式标题 y 坐标差须≤容差）
    title_y_by_layout = {}
    for s in deck['slides']:
        for sh in s['shapes']:
            if sh['ph_type'] in ('title', 'ctrTitle') and sh['y'] is not None:
                title_y_by_layout.setdefault(s['layout_name'], []).append((s['idx'], sh['y']))
    for lay in sorted(title_y_by_layout, key=lambda x: str(x)):
        ys = title_y_by_layout[lay]
        if len(ys) >= 2:
            y0 = ys[0][1]
            for pg, y in ys[1:]:
                if abs(y - y0) > title_y_tol:
                    issues.append(f'title_position_inconsistent:{lay}:page{pg} y={y} vs page{ys[0][0]} y={y0}')

    write_csv(os.path.join(args.out, 'layout_reconciliation.csv'),
              ['item', 'media', 'src_aspect', 'box_aspect', 'deviation', 'verdict'], rec_rows)
    n_match = sum(1 for r in rec_rows if r[5] == 'match')
    summary = {
        'pages_checked': n_pages, 'figures_checked': len(rec_rows), 'figures_matched': n_match,
        'min_font_pt': min_font, 'font_ladder': font_ladder,
        'body_box': [body_x0, body_y0, body_x1, body_y1],
        'blocking_issues': sorted(issues), 'recovery_notes': sorted(recovery),
        'status': 'pass' if not issues else 'blocked',
    }
    with open(os.path.join(args.out, 'layout_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"pages={n_pages} figures={len(rec_rows)} fig_matched={n_match} "
          f"blocking={len(issues)} recovery={len(recovery)}")
    for i in sorted(issues):
        print('BLOCK', i)
    return 0 if not issues else 1


if __name__ == '__main__':
    sys.exit(main())
