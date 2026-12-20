#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""figure_reading_audit.py — 科研图表读数审计（R1–R8）。本题专属，不套其他题模板。

四问落实：
  读得准 → R2 轴刻度一致性 / R3 单位量级逐字回链图注 / R4 对数轴按 log 映射复算
  提得全 → R6 系列-CSV 双向覆盖 / R7 非数据元素不得混入
  讲得清 → R8 三级结论（direct/inference/undetermined）证据强制
  交得出 → R5 reading_path 像素映射逐条复算（核心：自报读数必须可从锚点重算）

输入（全部真实文件，不自报）：
  --reading  reading.json   自报读数（axes/series/reading_path/conclusions）
  --csv      data.csv       提取数据（series,x,y[,y_err]）
  --image-meta image_meta.json  真实图片尺寸（image_meta.py 产出）
  --caption  caption.json   图注与领域标签 {"caption_text":..., "domain_label":...,
                            "figure_type_label":..., "material_domain":...,
                            "material_figure_type":...}
产物：reading_reconciliation.csv + reading_summary.json（--out 目录）
退出码：0 全 PASS；1 有阻断或空输入；2 输入不可用（JSON 坏/NaN/文件缺失）。
"""
import argparse
import csv
import json
import math
import os
import re
import sys

TOL = 1e-6
AXIS_TYPES = ('linear', 'log')
GRADES = ('direct', 'inference', 'undetermined')
NON_DATA_REGIONS = ('grid', 'gridline', 'legend', 'legend_box', 'watermark',
                    'frame', 'axis_line', 'background')


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh, parse_constant=lambda x: (_ for _ in ()).throw(
            ValueError('NaN/Infinity not allowed: %s' % x)))


def rel_tol_ok(a, b, tol=TOL):
    return abs(a - b) <= max(abs(a), abs(b), 1e-9) * tol


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def map_pixel(value, p0, p1, v0, v1, axis_type):
    """像素→数据值映射复算。linear 线性；log 按 log10 值域线性插值。"""
    if p1 == p0:
        return None
    frac = (value - p0) / (p1 - p0)
    if axis_type == 'log':
        if v0 <= 0 or v1 <= 0:
            return None
        lv0, lv1 = math.log10(v0), math.log10(v1)
        return 10 ** (lv0 + frac * (lv1 - lv0))
    return v0 + frac * (v1 - v0)



def _sha256(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def _grade_dist(conclusions):
    d = {}
    for c in conclusions:
        g = c.get('grade') or 'unknown'
        d[g] = d.get(g, 0) + 1
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--reading', required=True)
    ap.add_argument('--csv', required=True)
    ap.add_argument('--image-meta', required=True)
    ap.add_argument('--caption', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()

    for p in (a.reading, a.csv, a.image_meta, a.caption):
        if not os.path.isfile(p):
            print('[FATAL] 输入文件缺失: %s' % p)
            return 2
    try:
        reading = load_json(a.reading)
        meta = load_json(a.image_meta)
        caption = load_json(a.caption)
    except Exception as e:
        print('[FATAL] JSON 不可用: %s' % e)
        return 2

    issues = []
    recovery = []
    rows = []

    axes = reading.get('axes') or []
    series = reading.get('series') or []
    rpath = reading.get('reading_path') or []
    conclusions = reading.get('trend_conclusions') or []

    # 空输入：不得因"没有失败项"虚报 PASS
    if not axes and not series and not rpath:
        print('status_hint=empty_input reading 无轴/系列/读取路径，空输入不判 PASS')
        return 1

    # ---- R1 必做图片真实存在且尺寸一致 ----
    images = meta.get('images') or []
    img_by_name = {m['file']: m for m in images if m.get('readable')}
    fig = reading.get('figure') or {}
    fig_file = fig.get('file')
    if not fig_file:
        issues.append('figure_file_not_declared')
    elif fig_file not in img_by_name:
        issues.append('figure_image_unreadable_or_missing:%s' % fig_file)
    else:
        im = img_by_name[fig_file]
        if fig.get('width') is not None and fig['width'] != im['width']:
            issues.append('figure_width_mismatch:reported=%s,real=%s' % (fig['width'], im['width']))
        if fig.get('height') is not None and fig['height'] != im['height']:
            issues.append('figure_height_mismatch:reported=%s,real=%s' % (fig['height'], im['height']))

    # ---- R2 轴刻度一致性（线性等间隔 / 对数等比） ----
    axis_by_id = {}
    for ax in axes:
        aid = ax.get('axis')
        axis_by_id[aid] = ax
        atype = ax.get('type')
        if atype not in AXIS_TYPES:
            issues.append('axis_type_invalid:%s:%s' % (aid, atype))
            continue
        ticks = ax.get('ticks') or {}
        vals = ticks.get('values')
        if vals is not None:
            if not isinstance(vals, list) or len(vals) < 2:
                issues.append('axis_ticks_need_ge2:%s' % aid)
            else:
                try:
                    fv = [float(v) for v in vals]
                except Exception:
                    issues.append('axis_ticks_not_numeric:%s' % aid)
                    fv = []
                if fv:
                    if atype == 'linear':
                        steps = [fv[i + 1] - fv[i] for i in range(len(fv) - 1)]
                        if not all(rel_tol_ok(s, steps[0], 1e-3) for s in steps):
                            issues.append('axis_linear_ticks_not_equidistant:%s:%s' % (aid, fv))
                    else:
                        if any(v <= 0 for v in fv):
                            issues.append('axis_log_ticks_nonpositive:%s:%s' % (aid, fv))
                        else:
                            ratios = [fv[i + 1] / fv[i] for i in range(len(fv) - 1)]
                            if not all(rel_tol_ok(r, ratios[0], 1e-3) for r in ratios):
                                issues.append('axis_log_ticks_not_geometric:%s:%s' % (aid, fv))
                    start, step = ticks.get('start'), ticks.get('step')
                    if start is not None and not rel_tol_ok(float(start), fv[0], 1e-3):
                        issues.append('axis_tick_start_mismatch:%s:declared=%s,values0=%s' % (aid, start, fv[0]))
                    if atype == 'linear' and step is not None and len(fv) >= 2:
                        if not rel_tol_ok(float(step), fv[1] - fv[0], 1e-3):
                            issues.append('axis_tick_step_mismatch:%s:declared=%s,real=%s' % (aid, step, fv[1] - fv[0]))
        # 锚点（像素标定）必须给全，供 R5 复算
        anchors = ax.get('anchors')
        if not anchors or len(anchors) < 2:
            issues.append('axis_anchors_missing:%s（无锚点则读数不可复算）' % aid)

    # ---- R3 单位量级逐字回链图注 ----
    cap_text = norm_ws(caption.get('caption_text'))
    for ax in axes:
        unit = str(ax.get('unit') or '').strip()
        if not unit:
            issues.append('axis_unit_missing:%s' % ax.get('axis'))
            continue
        # 单位词面必须真实出现在图注（量级前缀 mV/V、ms/s 不得互换）
        if cap_text and unit not in cap_text:
            issues.append('axis_unit_not_in_caption:%s:%s' % (ax.get('axis'), unit))
    # 领域/图型标签按实际材料更正（修订 v2）
    for claimed, material in (('domain_label', 'material_domain'),
                              ('figure_type_label', 'material_figure_type')):
        cv, mv = caption.get(claimed), caption.get(material)
        if cv and mv and norm_ws(cv) != norm_ws(mv):
            if not caption.get('label_corrected'):
                issues.append('label_not_corrected_to_material:%s:claimed=%s,material=%s' % (claimed, cv, mv))
            else:
                recovery.append('label_corrected:%s:%s->%s' % (claimed, cv, mv))

    # ---- R4/R5 reading_path 逐条复算 + CSV 对账 ----
    csv_rows = []
    with open(a.csv, encoding='utf-8-sig', newline='') as fh:
        rd = csv.DictReader(fh)
        fields = rd.fieldnames or []
        for row in rd:
            csv_rows.append(row)
    need_cols = {'series', 'x', 'y'}
    if not need_cols.issubset(set(fields)):
        issues.append('csv_columns_missing:%s' % sorted(need_cols - set(fields)))
    csv_index = {}
    per_series_count = {}
    for i, row in enumerate(csv_rows):
        sname = str(row.get('series'))
        k = per_series_count.get(sname, 0)
        per_series_count[sname] = k + 1
        key = (sname, k)  # 系列内索引（与 reading_path.point_index 同口径）
        try:
            csv_index[key] = (float(row['x']), float(row['y']))
        except Exception:
            issues.append('csv_row_not_numeric:row%d' % (i + 2))

    series_by_name = {s.get('name'): s for s in series}
    checked = matched = 0
    for rp in rpath:
        checked += 1
        item = rp.get('item')
        sname = rp.get('series')
        idx = rp.get('point_index')
        pix = rp.get('pixel') or {}
        reported = rp.get('result') or {}
        if sname not in series_by_name:
            issues.append('reading_series_unknown:%s:%s' % (item, sname))
            continue
        sdef = series_by_name[sname]
        xax = axis_by_id.get(sdef.get('x_axis', 'x'))
        yax = axis_by_id.get(sdef.get('y_axis', 'y'))
        if not xax or not yax:
            issues.append('reading_axis_unknown:%s' % item)
            continue
        ok = True
        calc = {}
        for coord, ax in (('x', xax), ('y', yax)):
            anchors = ax.get('anchors') or []
            if len(anchors) < 2:
                ok = False
                break
            p0, v0 = anchors[0].get('pixel'), anchors[0].get('value')
            p1, v1 = anchors[-1].get('pixel'), anchors[-1].get('value')
            pv = pix.get(coord)
            if pv is None or p0 is None or p1 is None or v0 is None or v1 is None:
                issues.append('reading_anchor_incomplete:%s:%s' % (item, coord))
                ok = False
                break
            # 像素必须落在真实图片范围内
            if fig_file in img_by_name:
                im = img_by_name[fig_file]
                lim = im['width'] if coord == 'x' else im['height']
                if not (0 <= float(pv) <= lim):
                    issues.append('reading_pixel_out_of_image:%s:%s=%s>%s' % (item, coord, pv, lim))
                    ok = False
            cv = map_pixel(float(pv), float(p0), float(p1), float(v0), float(v1), ax.get('type'))
            if cv is None:
                issues.append('reading_map_invalid:%s:%s（log 轴锚点值非正或锚点重合）' % (item, coord))
                ok = False
                break
            calc[coord] = cv
            rv = reported.get(coord)
            if rv is None:
                issues.append('reading_result_missing:%s:%s' % (item, coord))
                ok = False
            elif not rel_tol_ok(float(rv), cv, 1e-3):
                issues.append('reading_value_not_recomputable:%s:%s:reported=%s,recount=%.6g' % (item, coord, rv, cv))
                ok = False
        if not ok:
            continue
        # 与 CSV 对应行对账
        key = (str(sname), idx)
        if idx is None or key not in csv_index:
            issues.append('reading_csv_row_missing:%s:series=%s,index=%s' % (item, sname, idx))
            continue
        cx, cy = csv_index[key]
        if not rel_tol_ok(cx, calc['x'], 1e-3) or not rel_tol_ok(cy, calc['y'], 1e-3):
            issues.append('reading_csv_mismatch:%s:csv=(%s,%s),recount=(%.6g,%.6g)' % (item, cx, cy, calc['x'], calc['y']))
            continue
        matched += 1
        rows.append({'item': item, 'series': sname, 'point_index': idx,
                     'x_recomputed': round(calc['x'], 6), 'y_recomputed': round(calc['y'], 6),
                     'verdict': 'matched'})

    # ---- R6 系列-CSV 双向覆盖 ----
    csv_series = sorted({str(r.get('series')) for r in csv_rows})
    declared_series = sorted(series_by_name)
    for s in declared_series:
        if s not in csv_series:
            issues.append('series_declared_not_in_csv:%s' % s)
    for s in csv_series:
        if s not in declared_series:
            issues.append('csv_series_not_declared:%s' % s)
    for s in series:
        n = s.get('points_extracted')
        real_n = sum(1 for r in csv_rows if str(r.get('series')) == s.get('name'))
        if n is not None and n != real_n:
            issues.append('series_point_count_mismatch:%s:reported=%s,csv=%s' % (s.get('name'), n, real_n))

    # ---- R7 非数据元素不得混入 ----
    for rp in rpath:
        region = str(rp.get('region') or '').lower()
        if region in NON_DATA_REGIONS:
            issues.append('non_data_element_in_reading:%s:%s' % (rp.get('item'), region))
    for s in series:
        if str(s.get('source_region') or '').lower() in NON_DATA_REGIONS:
            issues.append('non_data_series:%s' % s.get('name'))

    # ---- R8 三级结论证据强制 ----
    for c in conclusions:
        grade = c.get('grade')
        text = c.get('text')
        if grade not in GRADES:
            issues.append('conclusion_grade_invalid:%s:%s' % (text, grade))
            continue
        ev = c.get('evidence')
        if grade == 'direct':
            if not ev or not str(ev).strip():
                issues.append('direct_conclusion_without_evidence:%s' % text)
        elif grade == 'inference':
            chain = c.get('inference_chain')
            if not ev or not chain:
                issues.append('inference_without_evidence_or_chain:%s' % text)
        else:
            reason = c.get('reason')
            if not reason:
                issues.append('undetermined_without_reason:%s' % text)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'reading_reconciliation.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['item', 'series', 'point_index',
                                           'x_recomputed', 'y_recomputed', 'verdict'])
        w.writeheader()
        w.writerows(rows)
    summary = {'reading_paths_checked': checked, 'matched': matched,
               'axes': len(axes), 'series': len(series), 'csv_rows': len(csv_rows),
               'conclusions': len(conclusions), 'blocking_issues': len(issues),
               'recovery': recovery, 'issues': issues}
    with open(os.path.join(a.out, 'reading_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)

    # ---- 对账三件套：审计器自带产物登记 + sources 哈希（排除 result.json 自身）----
    # result.json 由 Agent 汇总组装；本器先把自己产物的绝对路径与哈希写进
    # reading_summary.json 的 artifacts/sources 键，Agent 组装时直接合并，
    # 评审不看文件也能对账（数字来自本次真实运行，禁止手填）。
    _mine = {'reading_reconciliation.csv': os.path.join(a.out, 'reading_reconciliation.csv'),
             'reading_summary.json': os.path.join(a.out, 'reading_summary.json')}
    summary['artifacts'] = {k: os.path.abspath(v) for k, v in sorted(_mine.items())
                            if os.path.isfile(v)}
    summary['sources'] = {'artifacts': {k: _sha256(v)
                                        for k, v in sorted(summary['artifacts'].items())
                                        if os.path.isfile(v)},
                          'inputs': {os.path.basename(p): _sha256(p)
                                     for p in (a.reading, a.csv, a.image_meta, a.caption)
                                     if os.path.isfile(p)}}
    summary['evidence'] = {'reading_paths_checked': checked, 'matched': matched,
                           'match_ratio': (round(matched / checked, 4) if checked else None),
                           'axes': len(axes), 'series': len(series),
                           'csv_rows': len(csv_rows), 'conclusions': len(conclusions),
                           'grade_distribution': _grade_dist(conclusions),
                           'blocking_issues': len(issues)}
    with open(os.path.join(a.out, 'reading_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    for iss in issues:
        print('BLOCK %s' % iss)
    print('reading_paths=%d matched=%d axes=%d series=%d csv_rows=%d conclusions=%d blocking=%d' % (
        checked, matched, len(axes), len(series), len(csv_rows), len(conclusions), len(issues)))
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())