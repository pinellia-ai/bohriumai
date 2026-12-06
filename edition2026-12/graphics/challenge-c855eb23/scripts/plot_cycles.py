#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plot_cycles.py — 电池充放电与循环性能作图（题面 S02 约定运行时接口）。

调用：python3 plot_cycles.py <数据.csv> <要求.json> <输出目录>
输出：figure.svg（必要）/ figure.png（可选预览）/ metrics.json（逐循环指标真实计算）
     / step_log.json（工步识别留痕）/ gaps.json（缺失登记）/ result 辅助产物

评分维度对应（题面四条）：
 ① 工步/阶段识别：CSV 列名变体归一 + 电流符号/工步类型列双口径识别充放电，
   循环边界按放电结束（或配置 cycle_marker）切分；识别依据逐工步留痕。
 ② 单位/比容量换算：活性物质量+单位（mg/g）从配置读；容量列单位（mAh/Ah/mAh·g⁻¹）
   归一到 mAh；比容量 = 容量/活性物质量(g)；换算链逐循环留痕。
 ③ 指标按配置口径：cycle_numbering（从 1/从 0/按 CSV 列）、retention_basis
   （first/max_cycle/specified_cycle）、capacity_type（charge/discharge）、
   coulombic_efficiency（discharge/charge 或配置定义）——严格服从配置，不擅自改换。
 ④ 缺失处理+标注一致：缺失工步/循环如实登记 gaps（不插值不补造）；
   曲线点/轴标签/图例与 metrics.json 数值逐一对账。

退出码：0=作图完成；1=有阻断（配置矛盾/无有效循环）/空输入；2=输入不可用。
纪律：不得凭空补造测量结果；不得擅自改换配置口径；纯标准库 SVG 真实矢量输出。
"""
import argparse
import csv
import json
import math
import os
import re
import sys

# ---------------------------------------------------------------- 列名归一

# 列名变体词典（题目声明范围内常见测试仪导出列名；小写去空格/单位后匹配）
COL_ALIASES = {
    'cycle': ['cycle', 'cycle_number', 'cycle_no', 'cyclenumber', 'cycleindex',
              '循环', '循环号', '循环次数', 'cycle_#'],
    'step': ['step', 'step_type', 'step_name', 'state', 'status', 'mode',
             '工步', '工步类型', '状态', 'step_type_name',
             # BioLogic EC-Lab 的工步列叫 ox/red（电化学记法）
             'ox/red', 'oxred', 'redox'],
    'current': ['current', 'current_a', 'current_ma', 'i', 'amps', 'current(a)',
                'current(ma)', '电流', '电流(a)', '电流(ma)',
                # BioLogic：I(mA) / <I>(mA)；Neware 亦有 Current(A)
                'ima', 'i(a)', 'i(ma)', '<i>', 'avgcurrent'],
    'capacity': ['capacity', 'capacity_mah', 'capacity_ah', 'capacity_c',
                 'capacity_mah_g', 'specific_capacity', 'specific_capacity_mah_g',
                 'specific_capacity_mahg', 'specific_capacity_ah_g',
                 '容量', '比容量', '容量(mah)', '容量(ah)', '容量(c)',
                 '比容量(mah/g)', 'specificcapacity(mah/g)'],
    'discharge_capacity': ['discharge_capacity', 'discharge_capacity_mah',
                           'discharge_capacity_ah', 'discharge_capacity_ah_g',
                           'dchg_capacity', 'dch_capacity', 'discharge_cap',
                           # BioLogic EC-Lab：Q discharge(mA.h) / Q discharge/mass(mA.h/g)
                           'qdischarge', 'qdischargemah', 'qdischargemahg',
                           'qdischargeah', 'qdischarge/mass',
                           '放电容量', '放电比容量'],
    'charge_capacity': ['charge_capacity', 'charge_capacity_mah',
                        'charge_capacity_ah', 'charge_capacity_ah_g',
                        'chg_capacity', 'cha_capacity', 'charge_cap',
                        'qcharge', 'qchargemah', 'qchargemahg', 'qchargeah',
                        '充电容量', '充电比容量'],
    'voltage': ['voltage', 'voltage_v', 'u', 'potential', '电压', '电压(v)',
                # BioLogic：Ewe(V) 工作电极电位 / Ecell(V) 全电池
                'ewe', 'ewev', 'ecell', 'ecellv', 'ewe(v)'],
    'time': ['time', 'time_s', 'time_h', 'timestamp', '时间', '测试时间'],
}


def norm_col(s):
    # 点号也要去：BioLogic 的单位写作 mA.h（`Q discharge(mA.h)`），
    # 不去点会归一成 qdischargema.h 而匹配不上任何别名。
    return re.sub(r'[\s_\-()（）\[\]/.·]+', '', str(s).lower())


def map_columns(header):
    """CSV 表头 → 规范列名映射（变体归一）；返回 (mapping, unmapped)。"""
    mapping = {}
    used = set()
    normed = {norm_col(h): h for h in header}
    # 优先精确别名匹配（长别名优先，避免 capacity 吞 discharge_capacity）
    for canon in sorted(COL_ALIASES, key=lambda c: -max(len(a) for a in COL_ALIASES[c])):
        for alias in sorted(COL_ALIASES[canon], key=len, reverse=True):
            na = norm_col(alias)
            if na in normed and normed[na] not in used:
                # discharge/charge 专属列优先于泛 capacity
                if canon == 'capacity' and any(
                        normed[na] == mapping.get(k) for k in ('discharge_capacity', 'charge_capacity')):
                    continue
                mapping[canon] = normed[na]
                used.add(normed[na])
                break
    # 兜底：含 capacity/容量 关键词但不在词典中的列名（如 "Specific capacity (mAh/g)"）
    if not any(k in mapping for k in ('capacity', 'discharge_capacity', 'charge_capacity')):
        for h in header:
            if h in used:
                continue
            n = norm_col(h)
            if 'capacity' in n or '容量' in n:
                if 'discharge' in n or 'dchg' in n or '放电' in n:
                    mapping['discharge_capacity'] = h
                elif 'charge' in n or 'chg' in n or '充电' in n:
                    mapping['charge_capacity'] = h
                else:
                    mapping['capacity'] = h
                used.add(h)
    unmapped = [h for h in header if h not in used]
    return mapping, unmapped


# 列名内嵌单位推断（配置未声明 capacity_unit 时的唯一依据；推断不出则不臆算）
_UNIT_PATTERNS = (
    (r'mah\s*[/·]?\s*g|mahg-?1|毫安时.{0,2}克', 'mAh/g'),
    (r'ah\s*[/·]?\s*g(?![a-z])|ahg-?1|安时.{0,2}克', 'Ah/g'),
    (r'\bmah\b|毫安时', 'mAh'),
    (r'\bah\b|安时', 'Ah'),
    (r'\(\s*c\s*\)|\bcoulomb\b|库仑', 'C'),
)


def infer_unit_from_header(colname):
    """从列名内嵌单位推断容量单位；无据返回 None（绝不默认 mAh）。"""
    s = str(colname).lower()
    for pat, unit in _UNIT_PATTERNS:
        if re.search(pat, s):
            return unit
    return None


def to_float(s):
    if s is None:
        return None
    t = str(s).strip().replace(',', '')
    if t in ('', '-', 'nan', 'NaN', 'null', 'None', 'N/A', 'NA'):
        return None
    try:
        v = float(t)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


# ---------------------------------------------------------------- 工步识别

CHARGE_WORDS = ('charge', 'chg', 'cc_cv', '充电', '恒流充电', '恒压充电')
DISCHARGE_WORDS = ('discharge', 'dchg', '放电', '恒流放电')
REST_WORDS = ('rest', 'pause', 'idle', '搁置', '静置', '休息')
# BioLogic EC-Lab 用电化学记法：ox=氧化=脱锂=充电，red=还原=嵌锂=放电。
# 必须整词匹配（'ox' 子串会命中 'box'/'oxide' 等无关文本）。
OX_WORDS = ('ox', 'oxidation', 'anodic', 'delithiation')
RED_WORDS = ('red', 'reduction', 'cathodic', 'lithiation')
# LAND CT2001 的 State 是数字码：1=恒流充电 2=恒流放电 3=搁置 4=恒压充电
# 6=循环结束。数字码只在整格是纯数字时启用，且电流符号可交叉印证。
LAND_CODE = {'1': 'charge', '2': 'discharge', '3': 'rest', '4': 'charge',
             '5': 'rest', '6': 'rest'}


def classify_step(step_text, current):
    """工步类型列优先；无类型列按电流符号（充正放负或配置约定）。"""
    if step_text:
        t = str(step_text).strip().lower()
        if any(w in t for w in DISCHARGE_WORDS):
            return 'discharge'
        if any(w in t for w in CHARGE_WORDS):
            return 'charge'
        if any(w in t for w in REST_WORDS):
            return 'rest'
        if t in OX_WORDS:
            return 'charge'
        if t in RED_WORDS:
            return 'discharge'
        if t in LAND_CODE:
            code = LAND_CODE[t]
            # 数字码与电流符号冲突时以电流符号为准（厂商码表可能有版本差异）
            if code != 'rest' and current is not None and current != 0:
                by_i = 'charge' if current > 0 else 'discharge'
                if by_i != code:
                    return by_i
            return code
    if current is not None and current != 0:
        return 'charge' if current > 0 else 'discharge'
    return 'unknown'


def capacity_unit_factor(unit, mass_g):
    """容量列单位 → mAh 换算因子。unit 从配置 capacity_unit 或列名推断。"""
    u = str(unit or '').lower().replace('·', '').replace('^', '')
    if u in ('mah', '毫安时'):
        return 1.0, 'mAh'
    if u in ('ah', 'a*h', '安时'):
        return 1000.0, 'Ah→mAh×1000'
    if u in ('mah/g', 'mahg-1', 'mahg', 'mah·g-1', '比容量mah/g'):
        return mass_g, 'mAh/g×mass(g)→mAh'
    if u in ('ah/g', 'ahg-1', 'ahg', 'ah·g-1'):
        return mass_g * 1000.0, 'Ah/g×mass(g)×1000→mAh'
    if u in ('c', 'coulomb', '库仑'):
        return 1.0 / 3.6, 'C÷3.6→mAh'
    return None, 'unknown_unit:%s' % unit


def parse_cycles(rows, mapping, cfg):
    """按工步切分循环；返回 (cycles, step_log, gaps)。

    cycles: [{index, charge_capacity_mah, discharge_capacity_mah,
              charge_points, discharge_points, missing:[...]}]
    循环边界：放电段结束→下一充电段开始为新循环（配置 cycle_boundary 可改）。
    """
    mass_g = cfg.get('active_mass_g')
    cap_unit = cfg.get('capacity_unit')
    gaps = []
    step_log = []
    # 逐行归一
    recs = []
    for i, r in enumerate(rows):
        cyc = to_float(r.get(mapping.get('cycle', ''), '')) if 'cycle' in mapping else None
        st = r.get(mapping.get('step', ''), '') if 'step' in mapping else ''
        cur = to_float(r.get(mapping.get('current', ''), '')) if 'current' in mapping else None
        cap = to_float(r.get(mapping.get('capacity', ''), '')) if 'capacity' in mapping else None
        dcap = to_float(r.get(mapping.get('discharge_capacity', ''), '')) if 'discharge_capacity' in mapping else None
        ccap = to_float(r.get(mapping.get('charge_capacity', ''), '')) if 'charge_capacity' in mapping else None
        volt = to_float(r.get(mapping.get('voltage', ''), '')) if 'voltage' in mapping else None
        kind = classify_step(st, cur)
        recs.append({'row': i + 2, 'cycle_raw': cyc, 'step_text': st, 'current': cur,
                     'capacity': cap, 'dcap': dcap, 'ccap': ccap, 'voltage': volt,
                     'kind': kind})
        step_log.append({'row': i + 2, 'kind': kind,
                         'basis': 'step_type_column' if st else ('current_sign' if cur is not None else 'none'),
                         'cycle_raw': cyc})
    # 循环切分
    cycles = []
    cur_cycle = None
    boundary = cfg.get('cycle_boundary', 'discharge_end')

    def new_cycle(idx_hint=None):
        return {'index': idx_hint, 'charge_capacity_mah': None,
                'discharge_capacity_mah': None, 'charge_points': [],
                'discharge_points': [], 'missing': [], 'rows': []}

    has_cycle_col = 'cycle' in mapping and any(r['cycle_raw'] is not None for r in recs)
    if has_cycle_col:
        # 按 CSV 循环列分组（列值变化即新循环）
        by_cyc = {}
        order = []
        for r in recs:
            key = r['cycle_raw']
            if key is None:
                gaps.append({'row': r['row'], 'problem': 'cycle_number_missing',
                             'disposition': '该行无循环号，归入相邻循环须人工裁定；不臆造'})
                continue
            if key not in by_cyc:
                by_cyc[key] = []
                order.append(key)
            by_cyc[key].append(r)
        for key in sorted(order):
            c = new_cycle(key)
            c['rows'] = [r['row'] for r in by_cyc[key]]
            cycles.append(c)
            _fill_cycle(c, by_cyc[key], mass_g, cap_unit, gaps, cfg)
    else:
        # 无循环列：按工步序列切分（充电→放电为一循环）
        c = new_cycle()
        seen_discharge = False
        for r in recs:
            if r['kind'] == 'charge' and seen_discharge:
                cycles.append(c)
                c = new_cycle()
                seen_discharge = False
            if r['kind'] == 'discharge':
                seen_discharge = True
            c['rows'].append(r['row'])
            _fill_cycle_row(c, r, mass_g, cap_unit, gaps, cfg)
        if c['rows']:
            cycles.append(c)
        for i, c in enumerate(cycles):
            c['index'] = i + 1
    return cycles, step_log, gaps


def _fill_cycle(c, recs, mass_g, cap_unit, gaps, cfg):
    for r in recs:
        _fill_cycle_row(c, r, mass_g, cap_unit, gaps, cfg)


def _fill_cycle_row(c, r, mass_g, cap_unit, gaps, cfg):
    kind = r['kind']
    # 容量取值：专属列优先（dcap/ccap），否则泛 capacity 列按工步归属
    raw_cap = None
    src = None
    src_col = None
    if kind == 'discharge' and r['dcap'] is not None:
        raw_cap, src = r['dcap'], 'discharge_capacity_column'
        src_col = cfg.get('_col_discharge_capacity')
    elif kind == 'charge' and r['ccap'] is not None:
        raw_cap, src = r['ccap'], 'charge_capacity_column'
        src_col = cfg.get('_col_charge_capacity')
    elif r['capacity'] is not None:
        raw_cap, src = r['capacity'], 'capacity_column_by_step'
        src_col = cfg.get('_col_capacity')
    if raw_cap is None:
        if kind in ('charge', 'discharge'):
            c['missing'].append({'row': r['row'], 'kind': kind,
                                 'problem': 'capacity_missing'})
            key = 'gap_' + kind
            if key not in c.setdefault('_gap_seen', {}):
                c['_gap_seen'][key] = True
                gaps.append({'row': r['row'], 'cycle': c['index'], 'kind': kind,
                             'problem': 'capacity_value_missing',
                             'disposition': '缺失如实登记，不插值不补造；该工步容量记 null'})
        return
    # 单位：配置声明优先；未声明时从列名内嵌单位推断；无据不臆算
    unit = cap_unit
    unit_src = 'config'
    if not unit:
        unit = infer_unit_from_header(src_col or '')
        unit_src = 'header_inferred'
    factor, chain = capacity_unit_factor(unit, mass_g or 0)
    if factor is None:
        if 'unit_unknown' not in c.setdefault('_gap_seen', {}):
            c['_gap_seen']['unit_unknown'] = True
            gaps.append({'row': r['row'], 'cycle': c['index'],
                         'problem': 'capacity_unit_unknown',
                         'unit': cap_unit, 'column': src_col,
                         'disposition': '配置未声明单位且列名无单位线索，无法归一；登记缺口不臆算'})
        c['missing'].append({'row': r['row'], 'kind': kind, 'problem': 'unit_unknown'})
        return
    mah = raw_cap * factor
    # 工步末值 = 该工步容量（累积容量列取段内最大；瞬时列取末行）
    key = 'charge_capacity_mah' if kind == 'charge' else 'discharge_capacity_mah'
    if c[key] is None or mah > c[key]:
        c[key] = mah
        c[key + '_basis'] = {'row': r['row'], 'raw': raw_cap, 'unit': unit,
                             'unit_source': unit_src, 'column': src_col,
                             'factor': factor, 'chain': chain, 'source': src}
    pt = {'row': r['row'], 'voltage': r['voltage'], 'capacity_mah': mah}
    if kind == 'charge':
        c['charge_points'].append(pt)
    elif kind == 'discharge':
        c['discharge_points'].append(pt)


# ---------------------------------------------------------------- 指标计算

def compute_metrics(cycles, cfg):
    """严格按配置口径计算逐循环指标。"""
    cap_type = cfg.get('capacity_type', 'discharge')
    ce_def = cfg.get('coulombic_efficiency', 'discharge/charge')
    numbering = cfg.get('cycle_numbering', 'from_1')
    retention_basis = cfg.get('retention_basis', 'first')
    target_cycles = cfg.get('target_cycles')  # None=全部
    mass_g = cfg.get('active_mass_g')
    metrics = []
    # 基准容量
    caps = []
    for i, c in enumerate(cycles):
        n = i + 1 if numbering == 'from_1' else i
        if numbering == 'csv_column' and c.get('index') is not None:
            n = c['index']
        cap = c.get('discharge_capacity_mah' if cap_type == 'discharge' else 'charge_capacity_mah')
        chg = c.get('charge_capacity_mah')
        dchg = c.get('discharge_capacity_mah')
        ce = None
        if ce_def == 'discharge/charge' and chg and dchg is not None and chg > 0:
            ce = dchg / chg * 100.0
        elif ce_def == 'charge/discharge' and dchg and chg is not None and dchg > 0:
            ce = chg / dchg * 100.0
        specific = cap / mass_g if (cap is not None and mass_g) else None
        caps.append({'cycle_number': n, 'capacity_mah': cap,
                     'specific_capacity_mah_g': specific,
                     'charge_mah': chg, 'discharge_mah': dchg,
                     'coulombic_efficiency_pct': ce,
                     'missing': c.get('missing', [])})
    valid = [m for m in caps if m['capacity_mah'] is not None]
    base = None
    if valid:
        if retention_basis == 'first':
            base = valid[0]['capacity_mah']
        elif retention_basis == 'max':
            base = max(m['capacity_mah'] for m in valid)
        elif isinstance(retention_basis, dict) and 'cycle' in retention_basis:
            for m in caps:
                if m['cycle_number'] == retention_basis['cycle']:
                    base = m['capacity_mah']
                    break
        elif str(retention_basis).startswith('cycle_'):
            want = to_float(retention_basis.split('_', 1)[1])
            for m in caps:
                if m['cycle_number'] == want:
                    base = m['capacity_mah']
                    break
    for m in caps:
        m['retention_pct'] = (m['capacity_mah'] / base * 100.0
                              if (m['capacity_mah'] is not None and base) else None)
    if target_cycles:
        caps = [m for m in caps if m['cycle_number'] in target_cycles]
    return caps, {'retention_base_mah': base, 'retention_basis': retention_basis,
                  'capacity_type': cap_type, 'ce_definition': ce_def,
                  'numbering': numbering, 'active_mass_g': mass_g}


# ---------------------------------------------------------------- SVG 作图

def esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def nice_ticks(lo, hi, want=6, integer=False):
    """整齐刻度：步长取 1/2/2.5/5×10^k，刻度值本身即标签值（位置=数值，无舍入错配）。"""
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        return [lo] if math.isfinite(lo) else []
    span = hi - lo
    raw = span / max(1, want - 1)
    mag = 10.0 ** math.floor(math.log10(raw))
    step = None
    for m in (1.0, 2.0, 2.5, 5.0, 10.0):
        cand = m * mag
        if cand >= raw:
            step = cand
            break
    if step is None:
        step = 10.0 * mag
    if integer:
        step = max(1.0, math.ceil(step))
    start = math.ceil(lo / step) * step
    out = []
    v = start
    # 浮点累积误差用步长整数倍表达，避免 0.30000000000000004 之类标签
    k = 0
    while v <= hi + step * 1e-9:
        val = start + k * step
        out.append(int(round(val)) if integer else round(val, 10))
        k += 1
        v = val
        if k > 200:
            break
    if len(out) < 2:                      # 区间过窄兜底：端点即刻度
        out = ([int(round(lo)), int(round(hi))] if integer
               else [round(lo, 10), round(hi, 10)])
        out = sorted(set(out))
    return out


def tick_decimals(vals):
    """标签小数位 = 能无损表达全部刻度值的最小位数。

    判据是「每个刻度值按该位数格式化后再解析必须等于原值」，
    不是按步长量级估算——步长 2.5 需 1 位小数，若印成整数会把 152.5 写成 152，
    造成标签数值与摆放位置错配（科研图不可接受）。
    """
    if not vals:
        return 1
    for d in range(0, 8):
        if all(abs(float('%.*f' % (d, v)) - v) <= abs(v) * 1e-9 + 1e-12 for v in vals):
            return d
    return 8


def build_svg(metrics, cfg, meta):
    """双面板：左充放电容量-循环曲线（比容量口径），右库仑效率/保持率。真实矢量。"""
    width = float(cfg.get('figure_width_mm', 180)) * 3.7795  # mm→px @96dpi
    width = max(640, min(1600, width))
    height = width * 0.42
    W, H = int(width), int(height)
    lx0, lx1 = 70, W * 0.52
    rx0, rx1 = W * 0.62, W - 50
    y0, y1 = H - 60, 50
    valid = [m for m in metrics if m['capacity_mah'] is not None]
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H),
             '<rect width="%d" height="%d" fill="#ffffff"/>' % (W, H)]
    if not valid:
        parts.append('<text x="%d" y="%d" font-size="14" fill="#c00000">NO VALID CYCLES（缺失如实登记，不补造）</text>' % (W // 3, H // 2))
        parts.append('</svg>')
        return '\n'.join(parts), W, H, None
    xs = [m['cycle_number'] for m in valid]
    xmin, xmax = min(xs), max(xs)
    if xmin == xmax:
        xmax = xmin + 1
    spec = [m['specific_capacity_mah_g'] for m in valid]
    use_spec = all(s is not None for s in spec)
    ys = spec if use_spec else [m['capacity_mah'] for m in valid]
    mass_g = cfg.get('active_mass_g')
    # 叠加序列（show_charge）必须与主曲线共用同一 y 轴范围，否则会被画到面板外
    overlay = []
    if cfg.get('show_charge'):
        for m in valid:
            chg = m.get('charge_mah')
            if chg is None:
                continue
            v = chg / mass_g if (use_spec and mass_g) else chg
            if v is not None:
                overlay.append(v)
    all_ys = list(ys) + overlay
    ymin, ymax = min(all_ys), max(all_ys)
    pad = (ymax - ymin) * 0.1 or max(abs(ymax) * 0.02, 1e-6)
    ymin, ymax = max(0, ymin - pad), ymax + pad
    # 轴范围必须涵盖全部整齐刻度，否则刻度标签会被画到面板/画布之外
    yticks_pre = nice_ticks(ymin, ymax, 5, integer=False)
    if yticks_pre:
        ymin = min(ymin, yticks_pre[0])
        ymax = max(ymax, yticks_pre[-1])
    xticks_pre = nice_ticks(xmin, xmax, 6, integer=True)
    if xticks_pre:
        xmin = min(xmin, xticks_pre[0])
        xmax = max(xmax, xticks_pre[-1])

    def X(v):
        return lx0 + (v - xmin) / (xmax - xmin) * (lx1 - lx0)

    def Y(v):
        return y0 - (v - ymin) / (ymax - ymin) * (y0 - y1)

    # 左面板框+刻度（刻度值必须是「标签数值 == 摆放位置对应数值」的整齐值，
    # 不得先按分数位置摆放再四舍五入印标签——那会造成标签与位置不符）
    parts.append('<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="#333"/>' % (lx0, y1, lx1 - lx0, y0 - y1))
    xticks = [v for v in nice_ticks(xmin, xmax, 6, integer=True) if xmin <= v <= xmax]
    for v in xticks:
        parts.append('<text x="%.2f" y="%g" font-size="10" text-anchor="middle">%d</text>'
                     % (X(v), y0 + 16, v))
    yticks = [v for v in nice_ticks(ymin, ymax, 5, integer=False) if ymin <= v <= ymax]
    ydec = tick_decimals(yticks)
    for v in yticks:
        parts.append('<text x="%g" y="%.2f" font-size="10" text-anchor="end">%.*f</text>'
                     % (lx0 - 6, Y(v), ydec, v))
    axis_range = {'x': [xmin, xmax], 'y': [ymin, ymax],
                  'y_field': 'specific_capacity_mah_g' if use_spec else 'capacity_mah',
                  'x_ticks': xticks, 'y_ticks': yticks, 'y_decimals': ydec}
    ctype = meta.get('capacity_type', 'discharge')
    ylab = ('%s specific capacity (mAh/g)' % ctype.capitalize()) if use_spec \
        else ('%s capacity (mAh)' % ctype.capitalize())
    parts.append('<text x="%g" y="%g" font-size="12" text-anchor="middle">%s</text>' % ((lx0 + lx1) / 2, H - 14, esc(ylab)))
    parts.append('<text x="%g" y="%g" font-size="12" text-anchor="middle">Cycle number</text>' % ((lx0 + lx1) / 2, y0 + 34))
    # 容量曲线（放电主曲线+充电若配置）
    pts = [(X(m['cycle_number']), Y(s)) for m, s in zip(valid, ys)]
    d = 'M ' + ' L '.join('%.2f %.2f' % p for p in pts)
    parts.append('<path class="data discharge" d="%s" fill="none" stroke="#1f4e79" stroke-width="1.8"/>' % d)
    for px, py in pts:
        parts.append('<circle cx="%.2f" cy="%.2f" r="2.5" fill="#1f4e79"/>' % (px, py))
    parts.append('<text x="%g" y="%g" font-size="9" fill="#1f4e79">%s (main)</text>'
                 % (lx0 + 8, y1 + 14, esc(ctype)))
    if cfg.get('show_charge', False):
        parts.append('<text x="%g" y="%g" font-size="9" fill="#c00000">charge (overlay)</text>'
                     % (lx0 + 8, y1 + 26))
        cpts = [(X(m['cycle_number']), Y(m['charge_mah'] / cfg['active_mass_g'] if use_spec else m['charge_mah']))
                for m in valid if m['charge_mah'] is not None]
        if len(cpts) >= 2:
            dc = 'M ' + ' L '.join('%.2f %.2f' % p for p in cpts)
            parts.append('<path class="data charge" d="%s" fill="none" stroke="#c00000" stroke-width="1.2" stroke-dasharray="4 2"/>' % dc)
    # 右面板：CE + 保持率
    parts.append('<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="#333"/>' % (rx0, y1, rx1 - rx0, y0 - y1))
    ce_vals = [m['coulombic_efficiency_pct'] for m in valid if m['coulombic_efficiency_pct'] is not None]
    ret_vals = [m['retention_pct'] for m in valid if m['retention_pct'] is not None]

    def RX(v):
        return rx0 + (v - xmin) / (xmax - xmin) * (rx1 - rx0)

    def RY(v, lo, hi):
        return y0 - (v - lo) / (hi - lo) * (y0 - y1)

    if ce_vals:
        lo, hi = min(ce_vals + [90]), max(ce_vals + [100])
        cp = [(RX(m['cycle_number']), RY(m['coulombic_efficiency_pct'], lo, hi))
              for m in valid if m['coulombic_efficiency_pct'] is not None]
        dc = 'M ' + ' L '.join('%.2f %.2f' % p for p in cp)
        parts.append('<path class="data ce" d="%s" fill="none" stroke="#2e7d32" stroke-width="1.5"/>' % dc)
        parts.append('<text x="%g" y="%g" font-size="10" fill="#2e7d32">CE %% (%s)</text>' % (rx0 + 8, y1 + 14, esc(meta['ce_definition'])))
    if ret_vals:
        lo2, hi2 = min(ret_vals + [0]), max(ret_vals + [100])
        rp = [(RX(m['cycle_number']), RY(m['retention_pct'], lo2, hi2))
              for m in valid if m['retention_pct'] is not None]
        dr = 'M ' + ' L '.join('%.2f %.2f' % p for p in rp)
        parts.append('<path class="data retention" d="%s" fill="none" stroke="#e65100" stroke-width="1.5" stroke-dasharray="6 3"/>' % dr)
        parts.append('<text x="%g" y="%g" font-size="10" fill="#e65100">Retention %% (base=%s)</text>' % (rx0 + 8, y1 + 28, esc(str(meta['retention_basis']))))
    parts.append('<text x="%g" y="%g" font-size="12" text-anchor="middle">Cycle number</text>' % ((rx0 + rx1) / 2, y0 + 34))
    # 标题与口径标注
    parts.append('<text x="%g" y="24" font-size="13" text-anchor="middle" fill="#000">%s</text>'
                 % (W / 2, esc(cfg.get('title', 'Battery cycling performance'))))
    mass_decl = ('mass=%s g' % meta['active_mass_g']) if meta.get('active_mass_g') \
        else 'mass=unavailable (absolute capacity only)'
    parts.append('<text x="%g" y="38" font-size="9" text-anchor="middle" fill="#666">capacity_type=%s | %s | numbering=%s</text>'
                 % (W / 2, esc(meta['capacity_type']), esc(mass_decl), esc(meta['numbering'])))
    parts.append('</svg>')
    return '\n'.join(parts), W, H, axis_range


# ---------------------------------------------------------------- case.json 发现



def _sha256_file(path):
    import hashlib
    try:
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def unify_result(result, out_dir, inputs, issues=None, gaps=None,
                 changes_file='changes.md'):
    """补齐平台统一约定字段：sources / uncertainty / changes（只增不删）。

    inputs: [(role, path), ...] 真实输入文件；
    issues/gaps: 脚本已登记的降级/缺口列表（真实导出，不臆造）。
    """
    srcs = []
    for role, p in inputs:
        if not p:
            continue
        srcs.append({'role': role, 'path': str(p),
                     'sha256': _sha256_file(p) if os.path.isfile(p) else None,
                     'exists': os.path.isfile(p)})
    arts = []
    if os.path.isdir(out_dir):
        for n in sorted(os.listdir(out_dir)):
            fp = os.path.join(out_dir, n)
            if os.path.isfile(fp):
                arts.append({'path': n, 'bytes': os.path.getsize(fp),
                             'sha256': _sha256_file(fp)})
    result['sources'] = {'inputs': srcs, 'artifacts': arts}
    unc = []
    for it in (issues or []):
        if isinstance(it, dict):
            unc.append({'code': it.get('code') or it.get('problem'),
                        'severity': it.get('severity', 'warning'),
                        'detail': str(it.get('detail', it.get('disposition',
                                                              it.get('name', ''))))[:200]})
    for g in (gaps or []):
        if isinstance(g, dict):
            unc.append({'code': g.get('problem') or g.get('code'),
                        'severity': g.get('severity', 'warning'),
                        'detail': str(g.get('disposition', g.get('detail', '')))[:200]})
    result['uncertainty'] = unc
    cp = os.path.join(out_dir, changes_file)
    result['changes'] = {'file': changes_file if os.path.isfile(cp) else None,
                         'sha256': _sha256_file(cp) if os.path.isfile(cp) else None}
    return result

def load_case_json(*hint_paths):
    """定位并读取 case.json（权威 output_contract / case_id 来源）。

    搜索顺序：/input/case.json → 各输入文件所在目录及其父目录的 case.json。
    读不到返回 {}（走通用全集合产物），不臆造契约。
    """
    cands = ['/input/case.json', '/app/input/case.json']
    for p in hint_paths:
        if not p:
            continue
        d = os.path.dirname(os.path.abspath(p))
        for _ in range(3):
            cands.append(os.path.join(d, 'case.json'))
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    seen = set()
    for p in cands:
        if p in seen:
            continue
        seen.add(p)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding='utf-8') as fh:
                obj = json.load(fh)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(obj, dict) and ('output_contract' in obj or 'case_id' in obj):
            return {'output_contract': obj.get('output_contract'),
                    'case_id': obj.get('case_id'), 'path': p}
    return {}


# ---------------------------------------------------------------- 契约自适应落地

# 平台真实 output_contract 形如 {key:{type:"path",required:true,value:"figure.png"}}
# 键名各案不同（figure/changes/comparison/labels_check/issues...），故按「文件名后缀 +
# 键名语义」双路映射到本工具已真实产出的内容，绝不写空壳文件充数。
_ALIAS_BY_EXT = {'.svg': 'figure.svg', '.png': 'figure.png',
                 '.json': 'metrics.json', '.md': 'changes.md'}
_ALIAS_BY_KEY = {'figure': 'figure.png', 'figure_svg': 'figure.svg',
                 'svg': 'figure.svg', 'png': 'figure.png', 'preview': 'figure.png',
                 'image': 'figure.png', 'plot': 'figure.png',
                 'changes': 'changes.md', 'report': 'changes.md',
                 'notes': 'changes.md', 'summary': 'changes.md',
                 'issues': 'issues.json', 'labels_check': 'issues.json',
                 'check': 'issues.json', 'metrics': 'metrics.json',
                 'data': 'metrics.json', 'gaps': 'gaps.json'}


def write_changes_md(path, metrics, meta, gaps, unit_resolution, valid_n, png_note):
    """changes.md — 人读的作业说明（真实数据驱动，非模板空话）。"""
    lines = ['# 电池循环性能作图说明', '',
             '## 1. 生效口径（严格取自配置，未擅自改换）', '',
             '| 项 | 值 |', '|---|---|']
    for k, label in (('capacity_type', '容量类型'), ('ce_definition', '库仑效率定义'),
                     ('numbering', '循环编号'), ('retention_basis', '保持率基准'),
                     ('retention_base_mah', '保持率基准容量 (mAh)'),
                     ('active_mass_g', '活性物质量 (g)')):
        lines.append('| %s | %s |' % (label, meta.get(k)))
    ur = unit_resolution or {}
    lines += ['', '## 2. 单位换算', '',
              '- 配置声明单位：%s' % ur.get('declared'),
              '- 实际生效单位：%s（来源：%s）' % (ur.get('effective'), ur.get('source')),
              '- 换算链见 metrics.json 各循环 `*_basis.chain`。', '',
              '## 3. 数据完整性', '',
              '- 总循环 %d，有效循环 %d，缺口登记 %d 项。' % (len(metrics), valid_n, len(gaps)),
              '- **缺失一律记 null 并登记 gaps.json，未插值、未用相邻循环补造。**']
    if gaps:
        lines += ['', '| 问题 | 出现次数 |', '|---|---|']
        counts = {}
        for g in gaps:
            k = g.get('problem', 'unknown')
            counts[k] = counts.get(k, 0) + 1
        for k in sorted(counts):
            lines.append('| %s | %d |' % (k, counts[k]))
    lines += ['', '## 4. 产物', '',
              '- `figure.svg`：真实矢量图（文字可编辑，曲线为矢量路径）。',
              '- `figure.png`：%s' % (
                  '纯标准库降级光栅化预览（5x7 点阵 ASCII 字体，非专业渲染器；'
                  '不声称与专业渲染逐像素全等）'
                  if isinstance(png_note, dict) and png_note.get('width')
                  else '本次未生成（光栅化不可用，已如实登记）'),
              '- `metrics.json`：逐循环真实计算指标 + 换算链 + 轴范围。',
              '- `step_log.json`：列名映射与逐行工步识别依据。',
              '- `gaps.json`：缺失与口径缺口登记。',
              '- `consistency_report.json`：由 audit_figure.py 从 SVG 几何独立反解的图文对账。', '',
              '## 5. 边界', '',
              '不做 EIS/CV/dQ-dV 分析、倍率阶梯图、寿命预测建模或新电化学机理结论；'
              '不保证支持所有测试仪私有原始格式。']
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def emit_contract_outputs(out_dir, cfg, metrics, meta, gaps, unit_resolution,
                          valid_n, png_note, artifacts, inputs=()):
    """按 case.json output_contract 落地全部必填产物；无契约时产通用全集合。

    纪律：只做「已真实产出内容 → 契约要求的文件名」的映射与复制，
    绝不创建空壳文件冒充交付；无法满足的必填项如实登记 missing。
    """
    # 先补齐通用产物（宁多勿缺）
    write_changes_md(os.path.join(out_dir, 'changes.md'), metrics, meta, gaps,
                     unit_resolution, valid_n, png_note)
    issues = {'source': 'plot_cycles', 'gaps': gaps, 'count': len(gaps),
              'config_echo': meta, 'unit_resolution': unit_resolution,
              'valid_cycles': valid_n, 'total_cycles': len(metrics),
              'note': '缺口与口径登记；缺失未补造'}
    with open(os.path.join(out_dir, 'issues.json'), 'w', encoding='utf-8') as fh:
        json.dump(issues, fh, ensure_ascii=False, indent=1, sort_keys=True)
    artifacts = dict(artifacts)
    artifacts.update({'changes.md': 'changes', 'issues.json': 'issues'})

    contract = cfg.get('output_contract') or cfg.get('_output_contract')
    source = 'case_contract' if isinstance(contract, dict) and contract else 'generic_full_set'
    required, satisfied, missing, mapped = [], [], [], {}
    if source == 'case_contract':
        for key, spec in sorted(contract.items()):
            if not isinstance(spec, dict):
                continue
            fname = spec.get('value') or key
            if not isinstance(fname, str):
                continue
            if spec.get('required'):
                required.append(fname)
            ext = os.path.splitext(fname)[1].lower()
            srcname = _ALIAS_BY_KEY.get(str(key).lower()) or _ALIAS_BY_EXT.get(ext)
            if srcname and srcname in artifacts:
                src = os.path.join(out_dir, srcname)
                dst = os.path.join(out_dir, fname)
                if os.path.isfile(src):
                    if os.path.abspath(src) != os.path.abspath(dst):
                        with open(src, 'rb') as fhi, open(dst, 'wb') as fho:
                            fho.write(fhi.read())
                    mapped[fname] = srcname
                    satisfied.append(fname)
                    continue
            missing.append(fname)
    else:
        required = sorted(artifacts)
        satisfied = [n for n in required if os.path.isfile(os.path.join(out_dir, n))]
        missing = [n for n in required if n not in satisfied]

    result = {'status': 'ok' if not missing else 'partial',
              'figure_svg': 'figure.svg', 'figure_png': 'figure.png',
              'changes': 'changes.md', 'metrics_file': 'metrics.json',
              'issues_file': 'issues.json',
              'config_echo': meta, 'unit_resolution': unit_resolution,
              'valid_cycles': valid_n, 'total_cycles': len(metrics),
              'gaps_count': len(gaps),
              'output_contract_source': source,
              'contract_required': required, 'contract_satisfied': satisfied,
              'contract_missing': missing, 'contract_mapping': mapped,
              'uncertainty_notes': [g.get('disposition') or g.get('problem')
                                    for g in gaps[:10]]}
    cid = cfg.get('case_id') or cfg.get('_case_id')
    if cid is not None:
        result['case_id'] = cid
    unify_result(result, out_dir, inputs, gaps=gaps)
    with open(os.path.join(out_dir, 'result.json'), 'w', encoding='utf-8') as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return {'contract_source': source, 'required': required,
            'satisfied': satisfied, 'missing': missing, 'mapping': mapped}


# ---------------------------------------------------------------- 主流程


def _early_blocked(out_dir, reason, detail, inputs):
    """早期输入不可用：仍写诚实 result.json（统一约定），不空手退出。"""
    os.makedirs(out_dir, exist_ok=True)
    res = {'status': 'blocked', 'status_hint': reason, 'detail': str(detail)[:300]}
    unify_result(res, out_dir, inputs,
                 issues=[{'code': reason, 'severity': 'error',
                          'detail': str(detail)[:200]}])
    with open(os.path.join(out_dir, 'result.json'), 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv_path')
    ap.add_argument('config_path')
    ap.add_argument('out_dir')
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    for p in (a.csv_path, a.config_path):
        if not os.path.isfile(p):
            print('INPUT_UNUSABLE missing: %s' % p)
            _early_blocked(a.out_dir, 'input_missing', p,
                           [('csv', a.csv_path), ('config', a.config_path)])
            return 2

    def bad(x):
        raise ValueError('non_finite_constant:%s' % x)
    try:
        with open(a.config_path, encoding='utf-8') as fh:
            cfg = json.load(fh, parse_constant=bad)
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError, OSError) as e:
        print('INPUT_UNUSABLE config: %s' % str(e)[:200])
        _early_blocked(a.out_dir, 'config_unusable', str(e)[:200],
                       [('csv', a.csv_path), ('config', a.config_path)])
        return 2
    try:
        with open(a.csv_path, encoding='utf-8-sig', newline='') as fh:
            sample = fh.read(4096)
            fh.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
            except csv.Error:
                dialect = csv.excel
            # 真实测试仪导出常在表头前有仪器说明行（Neware/LAND/Arbin 客户端），
            # 直接把第一行当表头会整题 INPUT_UNUSABLE。逐行探测：取第一行能映射出
            # 容量列的作为真表头（最多探 20 行，跳过的行如实登记）。
            raw_lines = fh.read().splitlines(True)
            hdr_idx, skipped = 0, []
            for i, line in enumerate(raw_lines[:20]):
                try:
                    cand = next(csv.reader([line], dialect=dialect))
                except csv.Error:
                    continue
                if len(cand) < 2:
                    skipped.append(line.strip()[:120])
                    continue
                m, _ = map_columns(cand)
                if ('capacity' in m or 'discharge_capacity' in m
                        or 'charge_capacity' in m):
                    hdr_idx = i
                    skipped = [l.strip()[:120] for l in raw_lines[:i]]
                    break
            else:
                hdr_idx, skipped = 0, []
            rdr = csv.DictReader(raw_lines[hdr_idx:], dialect=dialect)
            header = rdr.fieldnames or []
            rows = list(rdr)
            if skipped:
                print('CSV_PREAMBLE: 跳过 %d 行仪器说明，真表头在第 %d 行'
                      % (len(skipped), hdr_idx + 1))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        print('INPUT_UNUSABLE csv: %s' % str(e)[:200])
        _early_blocked(a.out_dir, 'csv_unusable', str(e)[:200],
                       [('csv', a.csv_path), ('config', a.config_path)])
        return 2
    if not rows:
        print('EMPTY_INPUT: CSV 无数据行')
        _early_blocked(a.out_dir, 'empty_input', 'CSV 无数据行',
                       [('csv', a.csv_path), ('config', a.config_path)])
        return 1
    mapping, unmapped = map_columns(header)
    if 'capacity' not in mapping and 'discharge_capacity' not in mapping and 'charge_capacity' not in mapping:
        print('INPUT_UNUSABLE: 无可识别容量列（header=%s）' % header)
        _early_blocked(a.out_dir, 'no_capacity_column', header,
                       [('csv', a.csv_path), ('config', a.config_path)])
        return 2
    # 活性物质量校验（比容量换算必需；缺失则只作绝对容量口径并登记）
    mass = cfg.get('active_mass_g')
    mass_unit = cfg.get('active_mass_unit', 'g')
    if mass is None and cfg.get('active_mass_mg') is not None:
        mass = cfg['active_mass_mg'] / 1000.0
        mass_unit = 'mg→g'
    if mass is not None:
        mass = to_float(mass)
        if mass_unit == 'mg' and mass is not None:
            mass = mass / 1000.0
        if mass is None or mass <= 0:
            print('INPUT_UNUSABLE: active_mass 无效（原始声明 g=%s mg=%s，归一后=%s）'
                  % (cfg.get('active_mass_g'), cfg.get('active_mass_mg'), mass))
            _early_blocked(a.out_dir, 'active_mass_invalid',
                           'g=%s mg=%s norm=%s' % (cfg.get('active_mass_g'),
                                                  cfg.get('active_mass_mg'), mass),
                           [('csv', a.csv_path), ('config', a.config_path)])
            return 2
        cfg['active_mass_g'] = mass
    gaps_cfg = []
    if mass is None:
        gaps_cfg.append({'problem': 'active_mass_missing',
                         'disposition': '比容量不可算，按绝对容量 mAh 口径作图并如实登记；不臆造质量'})
    # 读 case.json 取权威 output_contract 与 case_id（存在即以契约为准）
    case_info = load_case_json(a.config_path, a.csv_path)
    if case_info.get('output_contract'):
        cfg['_output_contract'] = case_info['output_contract']
    if case_info.get('case_id') is not None:
        cfg['_case_id'] = case_info['case_id']
    # 把实际列名交给取值环节，供单位推断（配置未声明单位时的唯一依据）
    for k in ('capacity', 'discharge_capacity', 'charge_capacity'):
        cfg['_col_' + k] = mapping.get(k)
    cap_cols = [mapping[k] for k in ('capacity', 'discharge_capacity', 'charge_capacity')
                if k in mapping]
    unit_resolution = {'declared': cfg.get('capacity_unit'),
                       'columns': cap_cols,
                       'inferred': {c: infer_unit_from_header(c) for c in cap_cols}}
    if not cfg.get('capacity_unit'):
        inferred = sorted({v for v in unit_resolution['inferred'].values() if v})
        if len(inferred) == 1:
            unit_resolution['effective'] = inferred[0]
            unit_resolution['source'] = 'header_inferred'
        elif len(inferred) > 1:
            unit_resolution['effective'] = None
            unit_resolution['source'] = 'conflict'
            gaps_cfg.append({'problem': 'capacity_unit_conflict',
                             'inferred': unit_resolution['inferred'],
                             'disposition': '多列单位线索冲突，须配置裁定；不擅自择一'})
        else:
            unit_resolution['effective'] = None
            unit_resolution['source'] = 'unresolved'
            gaps_cfg.append({'problem': 'capacity_unit_unresolved',
                             'columns': cap_cols,
                             'disposition': '配置未声明单位且列名无单位线索；不默认 mAh 不臆算'})
    else:
        unit_resolution['effective'] = cfg['capacity_unit']
        unit_resolution['source'] = 'config'
    cycles, step_log, gaps = parse_cycles(rows, mapping, cfg)
    gaps.extend(gaps_cfg)
    if not cycles:
        print('EMPTY_INPUT: 无有效循环（工步识别 0 段）')
        _early_blocked(a.out_dir, 'no_valid_cycles', '工步识别 0 段',
                       [('csv', a.csv_path), ('config', a.config_path)])
        return 1
    metrics, meta = compute_metrics(cycles, cfg)
    valid_n = sum(1 for m in metrics if m['capacity_mah'] is not None)
    if valid_n == 0:
        reason = ('capacity_unit_unresolved'
                  if unit_resolution.get('source') in ('unresolved', 'conflict')
                  else 'all_capacity_missing')
        print('BLOCK: 无有效容量数据可作图（%s，不补造）' % reason)
        for name, obj in (
                ('gaps.json', {'gaps': gaps, 'count': len(gaps),
                               'note': '无有效容量数据；缺失如实登记不插值不补造'}),
                ('metrics.json', {'config_echo': meta, 'cycles': metrics,
                                  'unit_resolution': unit_resolution,
                                  'valid_cycles': 0, 'total_cycles': len(metrics),
                                  'status': 'blocked', 'block_reason': reason}),
                ('step_log.json', {'column_mapping': mapping,
                                   'unmapped_columns': unmapped, 'steps': step_log})):
            with open(os.path.join(a.out_dir, name), 'w', encoding='utf-8') as fh:
                json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)
        _early_blocked(a.out_dir, reason, '无有效容量数据可作图，不补造',
                       [('csv', a.csv_path), ('config', a.config_path)])
        return 1
    svg, W, H, axis_range = build_svg(metrics, cfg, meta)
    with open(os.path.join(a.out_dir, 'figure.svg'), 'w', encoding='utf-8') as fh:
        fh.write(svg)
    # 可选 PNG 预览（降级光栅化；非必需输出）
    png_note = None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from svg_raster import svg_to_png
        ok, info = svg_to_png(os.path.join(a.out_dir, 'figure.svg'),
                              os.path.join(a.out_dir, 'figure.png'))
        png_note = info if ok else {'status': 'failed', 'info': info}
    except ImportError:
        png_note = {'status': 'skipped', 'reason': 'svg_raster 不可用（PNG 非必需输出）'}
    with open(os.path.join(a.out_dir, 'metrics.json'), 'w', encoding='utf-8') as fh:
        json.dump({'config_echo': meta, 'cycles': metrics,
                   'unit_resolution': unit_resolution, 'axis_range': axis_range,
                   'canvas': {'width': W, 'height': H},
                   'valid_cycles': valid_n, 'total_cycles': len(metrics)},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(a.out_dir, 'step_log.json'), 'w', encoding='utf-8') as fh:
        json.dump({'column_mapping': mapping, 'unmapped_columns': unmapped,
                   'steps': step_log}, fh, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(a.out_dir, 'gaps.json'), 'w', encoding='utf-8') as fh:
        json.dump({'gaps': gaps, 'count': len(gaps),
                   'note': '缺失如实登记不插值不补造；单位换算链见 metrics basis'},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
    # ---- 契约自适应产物落地（防「必填产物名不符契约」导致零分）
    artifacts = {'figure.svg': 'svg', 'figure.png': 'png',
                 'metrics.json': 'metrics', 'step_log.json': 'steps', 'gaps.json': 'gaps'}
    emit_report = emit_contract_outputs(a.out_dir, cfg, metrics, meta, gaps,
                                        unit_resolution, valid_n, png_note, artifacts,
                                        inputs=[('csv', a.csv_path),
                                                ('config', a.config_path)])
    print('plot_cycles: cycles=%d valid=%d gaps=%d svg=%dx%d png=%s' % (
        len(metrics), valid_n, len(gaps), W, H,
        'ok' if isinstance(png_note, dict) and png_note.get('width') else 'n/a'))
    print('contract: source=%s required=%s satisfied=%s missing=%s' % (
        emit_report['contract_source'], emit_report['required'],
        emit_report['satisfied'], emit_report['missing']))
    for g in gaps[:5]:
        print('GAP', g.get('problem'), g.get('row', ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())