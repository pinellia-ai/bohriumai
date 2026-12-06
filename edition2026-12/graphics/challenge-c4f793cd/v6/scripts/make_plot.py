#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_plot.py — S04 生物实验样本计数与误差线（challenge-c4f793cd）

题面接口：make_plot.py <raw.csv> <design.json> <输出目录>

四评分维度的机器化落实：
  D1 样本汇总与配对：技术重复先按 design 规定聚合到独立个体层级，再计 n；
     配对设计中缺少任一条件数据的个体整体剔除（剔除名单如实登记）。
  D2 均值与误差线：线性口径算术均值；对数口径先 log10，在该尺度完成
     技术重复聚合与全部统计，再 10**x 换回原单位显示（中心=几何均值）。
     误差线类型严格取 design（sd/sem/ci95，含 ddof 口径），不自选方法。
  D3 图文一致：figure.svg / figure.png / caption.txt / result.json 由同一份
     stats 数据结构生成；caption 的 n、口径、误差线定义与图逐字段对账。
  D4 完整可见：y 轴范围强制涵盖个体点与误差线端点；对数口径下界>0；
     所有图元坐标在画布内（审计器 A8 复核）。

能力边界（题面明文）：不做显著性检验/p 值，不推导新科学结论；
"重复"=实验设计意义的技术重复/独立生物学实验，与视觉点重叠无关。

产物：figure.svg（矢量）、figure.png（600 dpi，pHYs=23622 px/m）、
     caption.txt（英文）、result.json、metrics.json、changes.md、issues.json。
契约自适应：/input/case.json output_contract 存在时按契约复制真实字节。

退出码：0=ok；1=partial（登记 issue 但产物可用）；2=blocked（输入不可用/
       无有效数据/口径无法执行；仍落盘诊断性 result.json）。

纯标准库；svg_raster.py 为降级光栅化基准（5x7 点阵 ASCII），
若环境有专业渲染器（rsvg-convert/inkscape/cairosvg）优先用之并如实登记。
"""
import csv
import io
import json
import math
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EXIT_OK, EXIT_ISSUES, EXIT_BLOCKED = 0, 1, 2
DPI = 600.0
FIG_W_IN, FIG_H_IN = 8.0, 5.5           # 物理尺寸（英寸）→ 4800x3300 px
PX_PER_IN = DPI                          # SVG 用户单位 = 1/600 in
DEFAULT_COLORS = ['#4C72B0', '#DD8452', '#55A868', '#C44E52',
                  '#8172B3', '#937860', '#DA8BC3', '#8C8C8C']


# ---------------------------------------------------------------- 基础 IO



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

def jdump(path, obj):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write('\n')


def norm_key(s):
    """键名归一：小写、去空白/下划线/连字符。"""
    return re.sub(r'[\s_\-]+', '', str(s).lower())


def pick(d, *names, default=None):
    """在 dict 中按归一化键名择一取值（names 按优先级）。"""
    if not isinstance(d, dict):
        return default
    nk = {norm_key(k): v for k, v in d.items()}
    for n in names:
        v = nk.get(norm_key(n))
        if v is not None:
            return v
    return default


def to_float(s):
    if s is None:
        return None
    t = str(s).strip()
    if t == '' or t.lower() in ('na', 'nan', 'n/a', 'null', 'none', '-', 'nd'):
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


# ---------------------------------------------------------------- design 解析

_ERR_ALIASES = {
    'sd': 'sd', 'stdev': 'sd', 'std': 'sd', 'standarddeviation': 'sd',
    'sem': 'sem', 'se': 'sem', 'standarderror': 'sem',
    'standarderrorofmean': 'sem', 'stderr': 'sem',
    'ci': 'ci95', 'ci95': 'ci95', '95ci': 'ci95', 'confidenceinterval': 'ci95',
    '95confidenceinterval': 'ci95', 'ci95t': 'ci95',
}
_SCALE_ALIASES = {'linear': 'linear', 'log': 'log10', 'log10': 'log10',
                  'logarithmic': 'log10', 'logscale': 'log10'}
_AGG_ALIASES = {'mean': 'mean', 'average': 'mean', 'arithmeticmean': 'mean',
                'median': 'median', 'geometricmean': 'geometric_mean',
                'geomean': 'geometric_mean'}

# t 分布 97.5% 分位数表（df=1..30），df>30 用 Cornish-Fisher 展开近似并登记。
_T975 = {1: 12.7062, 2: 4.3027, 3: 3.1824, 4: 2.7764, 5: 2.5706, 6: 2.4469,
         7: 2.3646, 8: 2.3060, 9: 2.2622, 10: 2.2281, 11: 2.2010, 12: 2.1788,
         13: 2.1604, 14: 2.1448, 15: 2.1314, 16: 2.1199, 17: 2.1098,
         18: 2.1009, 19: 2.0930, 20: 2.0860, 21: 2.0796, 22: 2.0739,
         23: 2.0687, 24: 2.0639, 25: 2.0595, 26: 2.0555, 27: 2.0518,
         28: 2.0484, 29: 2.0452, 30: 2.0423}


def t975(df):
    """t_{0.975,df}；返回 (value, exact)。"""
    if df in _T975:
        return _T975[df], True
    if df > 30:
        z = 1.959963985
        v = z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df * df)
        return v, False
    return None, False


def parse_design(design, issues):
    """design.json → 规范化配置。缺关键项如实登记，不臆造。"""
    cfg = {}
    # -- 列映射：兼容平铺与嵌套 columns/fields
    colsrc = pick(design, 'columns', 'fields', 'column_map', default=design)
    cfg['group_col'] = pick(colsrc, 'group', 'group_column', 'condition',
                            'condition_column', 'group_id')
    cfg['individual_col'] = pick(colsrc, 'individual', 'individual_id', 'subject',
                                 'subject_id', 'biological_replicate', 'animal_id',
                                 'donor', 'sample', 'sample_id')
    cfg['replicate_col'] = pick(colsrc, 'replicate', 'technical_replicate',
                                'tech_replicate', 'replicate_id', 'measurement_id',
                                'repeat')
    cfg['value_col'] = pick(colsrc, 'value', 'value_column', 'measurement',
                            'response', 'y')
    missing = [k for k in ('group_col', 'individual_col', 'value_col')
               if not cfg[k]]
    if missing:
        issues.append({'code': 'design_missing_columns', 'detail': missing,
                       'severity': 'error'})
    # -- 组别与顺序
    groups = pick(design, 'groups', 'group_order', 'conditions')
    cfg['groups'] = None
    if isinstance(groups, list) and groups:
        gg = []
        for g in groups:
            if isinstance(g, dict):
                name = pick(g, 'name', 'id', 'label', 'group')
                if name is not None:
                    gg.append(str(name))
            elif g is not None:
                gg.append(str(g))
        cfg['groups'] = gg or None
    # -- 配对
    paired = pick(design, 'paired', 'is_paired', 'pairing')
    if isinstance(paired, dict):
        cfg['paired'] = bool(pick(paired, 'enabled', 'paired', default=True))
        cfg['pair_col'] = pick(paired, 'pair_id', 'pair_column', 'id_column')
        cfg['pair_conditions'] = pick(paired, 'conditions', 'order')
    else:
        cfg['paired'] = bool(paired) if paired is not None else False
        cfg['pair_col'] = pick(colsrc, 'pair', 'pair_id')
        cfg['pair_conditions'] = None
    # -- 误差线
    eb = pick(design, 'error_bar', 'error_bars', 'errorbar', 'error_line',
              'error_type')
    if isinstance(eb, dict):
        et = pick(eb, 'type', 'kind', 'metric')
        cfg['ddof'] = pick(eb, 'ddof', 'sample_ddof')
        cfg['ci_level'] = pick(eb, 'level', 'confidence', 'ci_level', default=95)
    else:
        et = eb
        cfg['ddof'] = pick(design, 'ddof')
        cfg['ci_level'] = pick(design, 'ci_level', 'confidence', default=95)
    etn = _ERR_ALIASES.get(norm_key(et)) if et is not None else None
    if etn is None:
        issues.append({'code': 'design_error_bar_unknown', 'detail': str(et),
                       'severity': 'error'})
        etn = 'sd'
    cfg['error_type'] = etn
    cfg['error_type_raw'] = str(et)
    cfg['ddof'] = int(cfg['ddof']) if cfg['ddof'] is not None else 1
    if cfg['ddof'] not in (0, 1):
        issues.append({'code': 'design_ddof_invalid', 'detail': cfg['ddof'],
                       'severity': 'error'})
        cfg['ddof'] = 1
    lvl = to_float(cfg['ci_level'])
    if etn == 'ci95' and lvl is not None and abs(lvl - 95) > 1e-9 and abs(lvl - 0.95) > 1e-9:
        issues.append({'code': 'ci_level_not_95_unsupported', 'detail': lvl,
                       'severity': 'error'})
    # -- 线性/对数
    sc = pick(design, 'scale', 'value_scale', 'axis_scale', 'transform',
              'processing', 'y_scale')
    scn = _SCALE_ALIASES.get(norm_key(sc)) if sc is not None else None
    if scn is None:
        issues.append({'code': 'design_scale_unknown', 'detail': str(sc),
                       'severity': 'error'})
        scn = 'linear'
    cfg['scale'] = scn
    cfg['scale_raw'] = str(sc)
    # -- 技术重复聚合规则（缺省 mean；对数口径 mean 在 log10 尺度=几何均值）
    ag = pick(design, 'technical_replicate_aggregation', 'replicate_aggregation',
              'aggregation', 'aggregate_technical_replicates', 'tech_agg')
    if isinstance(ag, dict):
        ag = pick(ag, 'method', 'rule', 'type')
    agn = _AGG_ALIASES.get(norm_key(ag)) if ag is not None else 'mean'
    if agn is None:
        issues.append({'code': 'design_aggregation_unknown', 'detail': str(ag),
                       'severity': 'error'})
        agn = 'mean'
    cfg['agg'] = agn
    cfg['agg_raw'] = str(ag) if ag is not None else 'mean(default)'
    # -- 单位与测量名（caption 用）
    cfg['unit'] = pick(design, 'unit', 'units', 'value_unit', default='')
    cfg['measure'] = pick(design, 'measurement', 'measure', 'variable',
                          'y_label', 'metric_name', default='measurement')
    cfg['title'] = pick(design, 'title', default=None)
    return cfg


# ---------------------------------------------------------------- 数据读取与聚合

def read_rows(csv_path, cfg, issues):
    """raw.csv → 记录列表。BOM/编码兜底；空值/非数值登记不补造。"""
    raw = None
    for enc in ('utf-8-sig', 'utf-8', 'gb18030', 'latin-1'):
        try:
            with open(csv_path, encoding=enc) as fh:
                raw = fh.read()
            break
        except (UnicodeDecodeError, OSError):
            continue
    if raw is None:
        return None
    rdr = csv.DictReader(io.StringIO(raw))
    if not rdr.fieldnames:
        issues.append({'code': 'csv_no_header', 'severity': 'error'})
        return None
    hdr = {norm_key(h): h for h in rdr.fieldnames if h}

    def find(colname, fallback_pred=None):
        if colname and norm_key(colname) in hdr:
            return hdr[norm_key(colname)]
        if fallback_pred:
            for nk, h in sorted(hdr.items()):
                if fallback_pred(nk):
                    return h
        return None

    gcol = find(cfg['group_col'], lambda k: k in ('group', 'condition'))
    icol = find(cfg['individual_col'],
                lambda k: k in ('individual', 'individualid', 'subject', 'subjectid'))
    vcol = find(cfg['value_col'], lambda k: k in ('value', 'measurement', 'response'))
    rcol = find(cfg['replicate_col'], lambda k: k in ('replicate', 'technicalreplicate'))
    pcol = find(cfg.get('pair_col'), lambda k: k in ('pair', 'pairid'))
    if not (gcol and icol and vcol):
        issues.append({'code': 'csv_columns_not_found',
                       'detail': {'need': [cfg['group_col'], cfg['individual_col'],
                                           cfg['value_col']],
                                  'header': rdr.fieldnames},
                       'severity': 'error'})
        return None
    recs, dropped = [], []
    for i, row in enumerate(rdr, start=2):
        g = (row.get(gcol) or '').strip()
        ind = (row.get(icol) or '').strip()
        v = to_float(row.get(vcol))
        rep = (row.get(rcol) or '').strip() if rcol else ''
        pair = (row.get(pcol) or '').strip() if pcol else ''
        if not g or not ind:
            dropped.append({'line': i, 'reason': 'missing_group_or_individual',
                            'row': {k: row.get(k) for k in (gcol, icol, vcol)}})
            continue
        if v is None:
            dropped.append({'line': i, 'reason': 'missing_or_nonnumeric_value',
                            'group': g, 'individual': ind, 'replicate': rep})
            continue
        recs.append({'group': g, 'individual': ind, 'replicate': rep,
                     'pair': pair or ind, 'value': v, 'line': i})
    if dropped:
        issues.append({'code': 'rows_dropped', 'count': len(dropped),
                       'detail': dropped[:50], 'severity': 'warning'})
    return {'records': recs, 'dropped': dropped,
            'columns_used': {'group': gcol, 'individual': icol, 'value': vcol,
                             'replicate': rcol, 'pair': pcol}}


def aggregate(recs, cfg, issues):
    """技术重复 → 独立个体值（对数口径在 log10 尺度聚合）。

    返回 individuals: {group: {individual: {'value_display':x, 'value_stat':y,
                                            'n_reps':k, 'raw':[...]}}}
    value_stat 为统计尺度值（linear=原值, log10=log10 值）。
    """
    logmode = cfg['scale'] == 'log10'
    buckets = {}
    nonpositive = []
    for r in recs:
        v = r['value']
        if logmode and v <= 0:
            nonpositive.append({'group': r['group'], 'individual': r['individual'],
                                'replicate': r['replicate'], 'value': v,
                                'line': r['line']})
            continue
        sv = math.log10(v) if logmode else v
        buckets.setdefault(r['group'], {}).setdefault(r['individual'], []).append(
            (sv, r['replicate'], v))
    if nonpositive:
        issues.append({'code': 'log_nonpositive_dropped',
                       'count': len(nonpositive), 'detail': nonpositive[:50],
                       'severity': 'warning'})
    individuals = {}
    for g in _ordered_groups(buckets, cfg):
        individuals[g] = {}
        for ind in sorted(buckets[g]):
            items = buckets[g][ind]
            svs = [t[0] for t in items]
            if cfg['agg'] == 'median':
                sv = _median(svs)
            elif cfg['agg'] == 'geometric_mean' and not logmode:
                # linear 尺度声明几何均值：等价 log 均值再还原
                if any(t[2] <= 0 for t in items):
                    issues.append({'code': 'geomean_nonpositive',
                                   'detail': {'group': g, 'individual': ind},
                                   'severity': 'warning'})
                    continue
                sv = sum(math.log10(t[2]) for t in items) / len(items)
                individuals[g][ind] = {
                    'value_display': 10 ** sv, 'value_stat': 10 ** sv,
                    'n_reps': len(items), 'raw': [t[2] for t in items]}
                continue
            else:  # mean（对数口径即几何均值的 log10 形式）
                sv = sum(svs) / len(svs)
            disp = (10 ** sv) if logmode else sv
            individuals[g][ind] = {'value_display': disp, 'value_stat': sv,
                                   'n_reps': len(items),
                                   'raw': [t[2] for t in items]}
    return individuals


def _ordered_groups(buckets, cfg):
    """组顺序：design.groups 声明优先（保持声明序），其余按字典序补全。

    注意：不能用 sorted(buckets) 起步再重排——Python dict 推导式重排时
    若顺序来源本身经过 set/哈希途径会引入不可复现性；此处显式列表拼接。
    """
    declared = [g for g in (cfg.get('groups') or []) if g in buckets]
    extra = sorted(g for g in buckets if g not in declared)
    return declared + extra


def _median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def apply_pairing(individuals, cfg, issues):
    """配对设计：缺少任一条件数据的个体整体剔除。返回剔除名单。"""
    excluded = []
    if not cfg['paired']:
        return excluded
    groups = list(individuals)
    if len(groups) < 2:
        issues.append({'code': 'paired_needs_two_groups',
                       'detail': groups, 'severity': 'error'})
        return excluded
    # 配对键：records 里的 pair 字段（read_rows 已缺省=individual）
    pairmap = cfg.get('_pairmap') or {}
    keys_by_group = {}
    for g in groups:
        keys_by_group[g] = {pairmap.get((g, ind), ind) for ind in individuals[g]}
    common = set.intersection(*keys_by_group.values()) if keys_by_group else set()
    for g in groups:
        for ind in sorted(individuals[g]):
            k = pairmap.get((g, ind), ind)
            if k not in common:
                excluded.append({'group': g, 'individual': ind, 'pair_key': k,
                                 'reason': 'missing_in_other_conditions'})
                del individuals[g][ind]
    if excluded:
        issues.append({'code': 'paired_individuals_excluded',
                       'count': len(excluded), 'detail': excluded,
                       'severity': 'warning'})
    cfg['_common_pairs'] = sorted(common)
    return excluded


def group_stats(individuals, cfg, issues):
    """组级统计（统计尺度）→ 显示尺度。中心/误差线/n/端点全量输出。"""
    out = []
    for g in _ordered_groups(individuals, cfg):
        vals = [individuals[g][i]['value_stat'] for i in sorted(individuals[g])]
        disp = [individuals[g][i]['value_display'] for i in sorted(individuals[g])]
        n = len(vals)
        rec = {'group': g, 'n': n,
               'individuals': [{'id': i, 'value': individuals[g][i]['value_display'],
                                'n_reps': individuals[g][i]['n_reps']}
                               for i in sorted(individuals[g])]}
        if n == 0:
            rec.update({'center': None, 'error': None, 'lo': None, 'hi': None})
            issues.append({'code': 'group_empty_after_filter', 'group': g,
                           'severity': 'warning'})
            out.append(rec)
            continue
        mean = sum(vals) / n
        if n >= 2:
            var = sum((v - mean) ** 2 for v in vals) / (n - cfg['ddof'])
            sd = math.sqrt(var)
        else:
            sd = None
        et = cfg['error_type']
        err = None
        if et == 'sd':
            err = sd
        elif et == 'sem':
            err = sd / math.sqrt(n) if sd is not None else None
        elif et == 'ci95':
            if sd is not None and n >= 2:
                tv, exact = t975(n - 1)
                if tv is None:
                    issues.append({'code': 'ci_t_unavailable', 'group': g,
                                   'severity': 'error'})
                else:
                    err = tv * sd / math.sqrt(n)
                    rec['t_critical'] = tv
                    rec['t_exact'] = exact
                    if not exact:
                        issues.append({'code': 'ci_t_approx_df_gt_30', 'group': g,
                                       'df': n - 1, 'severity': 'warning'})
        if et in ('sd', 'sem') and n < 2:
            issues.append({'code': 'error_undefined_n1', 'group': g,
                           'error_type': et, 'severity': 'warning'})
        if et == 'ci95' and n < 2:
            issues.append({'code': 'error_undefined_n1', 'group': g,
                           'error_type': et, 'severity': 'warning'})
        logmode = cfg['scale'] == 'log10'
        if logmode:
            center = 10 ** mean
            lo = 10 ** (mean - err) if err is not None else None
            hi = 10 ** (mean + err) if err is not None else None
            sd_disp = None  # SD 在 log 尺度无对称显示意义，如实登记
        else:
            center = mean
            lo = mean - err if err is not None else None
            hi = mean + err if err is not None else None
            sd_disp = sd
        rec.update({'center': center, 'error': err, 'lo': lo, 'hi': hi,
                    'mean_stat': mean, 'sd_stat': sd, 'sd_display': sd_disp,
                    'values_display': disp})
        out.append(rec)
    return out


# ---------------------------------------------------------------- 轴与几何

def nice_ticks(lo, hi, want=6, logmode=False):
    """刻度生成。logmode 时 lo/hi 为 log10 值，取整 decade（跨度<2 用 2/5 步进）。"""
    if logmode:
        span = hi - lo
        if span >= 2:
            t0 = math.ceil(lo - 1e-9)
            t1 = math.floor(hi + 1e-9)
            ticks = [float(d) for d in range(int(t0), int(t1) + 1)]
            if len(ticks) < 2:
                ticks = [math.floor(lo), math.ceil(hi)]
            return ticks
        # 窄跨度：在 10^lo..10^hi 内取 1/2/5 步进的原单位刻度
        raw_lo, raw_hi = 10 ** lo, 10 ** hi
        rt = nice_ticks(raw_lo, raw_hi, want)
        return [math.log10(v) for v in rt if v > 0]
    if hi - lo <= 0:
        hi = lo + 1.0
    step0 = (hi - lo) / max(1, want)
    mag = 10 ** math.floor(math.log10(step0))
    for m in (1, 2, 2.5, 5, 10):
        if step0 <= m * mag:
            step = m * mag
            break
    else:
        step = 10 * mag
    t0 = math.ceil(lo / step - 1e-9) * step
    ticks = []
    t = t0
    while t <= hi + step * 1e-9:
        ticks.append(round(t, 12))
        t += step
    return ticks


def fmt_tick(v, logmode):
    if logmode:
        raw = 10 ** v
        if abs(v - round(v)) < 1e-9 and -4 <= round(v) <= 6:
            iv = int(round(v))
            if iv == 0:
                return '1'
            if iv == 1:
                return '10'
            return '10^%d' % iv
        return fmt_num(raw)
    return fmt_num(v)


def fmt_num(v):
    if v == 0:
        return '0'
    a = abs(v)
    if a >= 1e6 or a < 1e-3:
        return '%.3g' % v
    if a >= 100:
        return ('%.1f' % v).rstrip('0').rstrip('.')
    if a >= 1:
        return ('%.2f' % v).rstrip('0').rstrip('.')
    return ('%.4f' % v).rstrip('0').rstrip('.')


def esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def compute_layout(stats, cfg):
    """画布与轴范围。y 范围强制涵盖个体点+误差线端点（D4）。"""
    logmode = cfg['scale'] == 'log10'
    vals = []
    for s in stats:
        vals.extend(s.get('values_display') or [])
        if s.get('lo') is not None:
            vals.append(s['lo'])
        if s.get('hi') is not None:
            vals.append(s['hi'])
    if not vals:
        return None
    if logmode:
        sv = [math.log10(v) for v in vals if v > 0]
        lo, hi = min(sv), max(sv)
        pad = max(0.08, (hi - lo) * 0.10)
        ylo, yhi = lo - pad, hi + pad
    else:
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-12:
            lo, hi = lo - 1.0, hi + 1.0
        pad = (hi - lo) * 0.10
        ylo, yhi = lo - pad, hi + pad
        if lo >= 0 and ylo < 0:
            ylo = 0.0
    W, H = FIG_W_IN * PX_PER_IN, FIG_H_IN * PX_PER_IN   # 4800 x 3300
    fs = 96.0            # 基础字号（用户单位；96/600in ≈ 11.5pt）
    ml, mr = 620.0, 200.0
    mt, mb = 320.0, 560.0
    plot = {'x0': ml, 'x1': W - mr, 'y0': mt, 'y1': H - mb}
    ticks = nice_ticks(ylo, yhi, 6, logmode)
    return {'W': W, 'H': H, 'fs': fs, 'plot': plot, 'ylo': ylo, 'yhi': yhi,
            'ticks': ticks, 'logmode': logmode,
            'groups': [s['group'] for s in stats]}


def y_px(v, lay):
    """显示值 → 像素 y。"""
    sv = math.log10(v) if lay['logmode'] else v
    p = lay['plot']
    return p['y1'] - (sv - lay['ylo']) / (lay['yhi'] - lay['ylo']) * (p['y1'] - p['y0'])


def group_x(i, lay):
    p = lay['plot']
    ng = len(lay['groups'])
    slot = (p['x1'] - p['x0']) / ng
    return p['x0'] + slot * (i + 0.5)


def slot_w(lay):
    p = lay['plot']
    return (p['x1'] - p['x0']) / len(lay['groups'])


def jitter_dx(pi, n, lay):
    """个体点确定性抖动（唯一实现，build_svg 与 pair_links 共用）。"""
    if n <= 1:
        return 0.0
    jitter_w = min(slot_w(lay) * 0.30, 260.0)
    return (pi / (n - 1) - 0.5) * jitter_w


# ---------------------------------------------------------------- SVG 构建

def build_svg(stats, lay, cfg, pair_links):
    """全部图元带 id/class，便于审计器精确对账（id 即语义，不自报坐标）。"""
    W, H, fs = lay['W'], lay['H'], lay['fs']
    p = lay['plot']
    elems = []
    elems.append('<rect x="0" y="0" width="%g" height="%g" fill="#FFFFFF"/>' % (W, H))
    # 轴
    elems.append('<line id="axis-y" x1="%g" y1="%g" x2="%g" y2="%g" stroke="#000000" stroke-width="6"/>'
                 % (p['x0'], p['y0'], p['x0'], p['y1']))
    elems.append('<line id="axis-x" x1="%g" y1="%g" x2="%g" y2="%g" stroke="#000000" stroke-width="6"/>'
                 % (p['x0'], p['y1'], p['x1'], p['y1']))
    # y 刻度
    for t in lay['ticks']:
        yy = p['y1'] - (t - lay['ylo']) / (lay['yhi'] - lay['ylo']) * (p['y1'] - p['y0'])
        lab = fmt_tick(t, lay['logmode'])
        elems.append('<line class="tick-y" x1="%g" y1="%.3f" x2="%g" y2="%.3f" stroke="#000000" stroke-width="4"/>'
                     % (p['x0'] - 24, yy, p['x0'], yy))
        elems.append('<text class="ticklabel-y" x="%g" y="%.3f" font-size="%g" text-anchor="end" fill="#000000" font-family="Helvetica,Arial,sans-serif">%s</text>'
                     % (p['x0'] - 40, yy + fs * 0.35, fs, esc(lab)))
    # y 轴标题
    ylab = str(cfg['measure']) + ((' (%s)' % cfg['unit']) if cfg['unit'] else '')
    if lay['logmode']:
        ylab += ' [log10 scale]'
    elems.append('<text id="label-y" x="%g" y="%g" font-size="%g" text-anchor="middle" fill="#000000" font-family="Helvetica,Arial,sans-serif" transform="rotate(-90 %g %g)">%s</text>'
                 % (150, (p['y0'] + p['y1']) / 2, fs, 150, (p['y0'] + p['y1']) / 2, esc(ylab)))
    # 标题
    title = cfg['title'] or (str(cfg['measure']) + ' by group')
    elems.append('<text id="title" x="%g" y="%g" font-size="%g" text-anchor="middle" fill="#000000" font-family="Helvetica,Arial,sans-serif">%s</text>'
                 % (W / 2, 170, fs * 1.15, esc(title)))
    # 配对连线（先画，位于点下层）
    for li, link in enumerate(pair_links):
        x1 = group_x(link['i0'], lay) + link['dx0']
        x2 = group_x(link['i1'], lay) + link['dx1']
        y1 = y_px(link['v0'], lay)
        y2 = y_px(link['v1'], lay)
        elems.append('<line id="pair-%d" class="pair-link" x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#999999" stroke-width="4"/>'
                     % (li, x1, y1, x2, y2))
    # 每组：误差线 → 中心横线 → 个体点 → 组标签 + n
    for gi, s in enumerate(stats):
        gx = group_x(gi, lay)
        color = DEFAULT_COLORS[gi % len(DEFAULT_COLORS)]
        n = s['n']
        # 个体点确定性抖动：同值点微散开（视觉重叠≠技术重复，caption 声明）
        pts = s.get('individuals') or []
        for pi, pt in enumerate(pts):
            xx = gx + jitter_dx(pi, n, lay)
            yy = y_px(pt['value'], lay)
            elems.append('<circle id="pt-%d-%d" class="datapoint" data-group="%s" data-individual="%s" cx="%.3f" cy="%.3f" r="26" fill="%s" fill-opacity="0.85" stroke="#222222" stroke-width="3"/>'
                         % (gi, pi, esc(s['group']), esc(pt['id']), xx, yy, color))
        if s.get('center') is not None:
            cy = y_px(s['center'], lay)
            bw = min(slot_w(lay) * 0.42, 360.0)
            if s.get('lo') is not None and s.get('hi') is not None:
                ylo_px = y_px(s['lo'], lay)
                yhi_px = y_px(s['hi'], lay)
                cap = bw * 0.35
                elems.append('<line id="err-%d" class="errorbar" x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000000" stroke-width="7"/>'
                             % (gi, gx, yhi_px, gx, ylo_px))
                elems.append('<line id="errcap-%d-lo" class="errorcap" x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000000" stroke-width="7"/>'
                             % (gi, gx - cap, ylo_px, gx + cap, ylo_px))
                elems.append('<line id="errcap-%d-hi" class="errorcap" x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000000" stroke-width="7"/>'
                             % (gi, gx - cap, yhi_px, gx + cap, yhi_px))
            elems.append('<line id="center-%d" class="centerbar" x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="%s" stroke-width="12"/>'
                         % (gi, gx - bw / 2, cy, gx + bw / 2, cy, color))
        # 组标签 + n
        elems.append('<text id="grouplabel-%d" class="grouplabel" x="%.3f" y="%g" font-size="%g" text-anchor="middle" fill="#000000" font-family="Helvetica,Arial,sans-serif">%s</text>'
                     % (gi, gx, p['y1'] + fs * 1.5, fs, esc(s['group'])))
        elems.append('<text id="nlabel-%d" class="nlabel" x="%.3f" y="%g" font-size="%g" text-anchor="middle" fill="#444444" font-family="Helvetica,Arial,sans-serif">n=%d</text>'
                     % (gi, gx, p['y1'] + fs * 2.8, fs * 0.85, s['n']))
    # 图例（误差线含义）
    err_desc = {'sd': 'SD', 'sem': 'SEM', 'ci95': '95% CI'}[cfg['error_type']]
    legend = 'center: %s | bars: %s | dots: individuals' % (
        'geometric mean' if lay['logmode'] else 'arithmetic mean', err_desc)
    elems.append('<text id="legend" x="%g" y="%g" font-size="%g" text-anchor="middle" fill="#333333" font-family="Helvetica,Arial,sans-serif">%s</text>'
                 % (W / 2, H - 110, fs * 0.8, esc(legend)))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%g" height="%g" '
           'viewBox="0 0 %g %g">\n%s\n</svg>\n'
           % (W, H, W, H, '\n'.join(elems)))
    return svg


def make_pair_links(stats, cfg, individuals, lay):
    """配对连线表：同 pair 键在相邻组间的个体值连线。

    抖动偏移调用与 build_svg 相同的 jitter_dx（单一实现，禁止两处硬编码）。
    """
    links = []
    if not cfg['paired'] or len(stats) < 2:
        return links
    pairmap = cfg.get('_pairmap') or {}
    order = cfg.get('pair_conditions') or [s['group'] for s in stats]
    gidx = {s['group']: i for i, s in enumerate(stats)}
    order = [g for g in order if g in gidx]
    if len(order) < 2:
        order = [s['group'] for s in stats]

    def dx_of(gi, ind):
        s = stats[gi]
        ids = [p['id'] for p in s['individuals']]
        n = len(ids)
        if n <= 1 or ind not in ids:
            return 0.0
        return jitter_dx(ids.index(ind), n, lay)
    val_by = {}
    for gi, s in enumerate(stats):
        for pt in s['individuals']:
            key = pairmap.get((s['group'], pt['id']), pt['id'])
            val_by[(s['group'], key)] = (pt['id'], pt['value'])
    for k in cfg.get('_common_pairs') or []:
        for a, b in zip(order, order[1:]):
            if (a, k) in val_by and (b, k) in val_by:
                ia, va = val_by[(a, k)]
                ib, vb = val_by[(b, k)]
                links.append({'pair_key': k, 'i0': gidx[a], 'i1': gidx[b],
                              'v0': va, 'v1': vb,
                              'dx0': dx_of(gidx[a], ia), 'dx1': dx_of(gidx[b], ib)})
    return links


# ---------------------------------------------------------------- PNG（600dpi）

def write_png_phys(path, w, h, rows, dpi=DPI):
    """RGB 行 → PNG，带 pHYs（真实 dpi 元数据）。"""
    ppm = int(round(dpi / 0.0254))
    raw = b''.join(b'\x00' + r for r in rows)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)

    def chunk(typ, data):
        c = struct.pack('>I', len(data)) + typ + data
        return c + struct.pack('>I', zlib.crc32(typ + data) & 0xffffffff)

    blob = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'pHYs', struct.pack('>IIB', ppm, ppm, 1))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
    with open(path, 'wb') as fh:
        fh.write(blob)
    return {'width': w, 'height': h, 'dpi': dpi, 'ppm': ppm}


def _render_via_matplotlib(svg_path, png_path, W, H):
    """matplotlib 按 SVG 图元真实重绘（真字体 + 抗锯齿），再重写 pHYs 保证 600dpi。

    SVG 用户单位 = 1/600 in，故 figsize=(W/600, H/600)、dpi=600 时像素尺寸精确等于
    (W,H)。y 轴翻转以对齐 SVG 向下坐标。字号：用户单位 → pt 需乘 72/600。
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle, Polygon
    from xrd_common import parse_svg, parse_color, png_pixels
    doc = parse_svg(svg_path)
    if doc['errors']:
        return None
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.set_axis_off()
    fig.patch.set_facecolor('white')

    def col(c, default=None):
        rgb = parse_color(c) if c else None
        return ('#%02x%02x%02x' % rgb) if rgb else default

    for r in doc['rects']:
        xs = [p[0] for p in r['corners']]
        ys = [p[1] for p in r['corners']]
        f, s = col(r.get('fill')), col(r.get('stroke'))
        if f is None and s is None:
            continue
        ax.add_patch(Rectangle((min(xs), min(ys)), max(xs) - min(xs), max(ys) - min(ys),
                               facecolor=f or 'none', edgecolor=s or 'none',
                               linewidth=(r.get('stroke_width') or 1.0) * 72.0 / DPI,
                               zorder=1))
    for ln in doc['lines']:
        ax.plot([ln['p1'][0], ln['p2'][0]], [ln['p1'][1], ln['p2'][1]],
                color=col(ln.get('stroke'), '#000000'),
                linewidth=(ln.get('stroke_width') or 1.0) * 72.0 / DPI,
                solid_capstyle='butt', zorder=2)
    for pl in doc['polylines']:
        pts = pl['points']
        if len(pts) < 2:
            continue
        f, s = col(pl.get('fill')), col(pl.get('stroke'))
        closed = (abs(pts[0][0] - pts[-1][0]) < 1e-6
                  and abs(pts[0][1] - pts[-1][1]) < 1e-6)
        if f and closed:
            ax.add_patch(Polygon(pts, closed=True, facecolor=f, edgecolor=s or 'none',
                                 linewidth=(pl.get('stroke_width') or 1.0) * 72.0 / DPI,
                                 zorder=2))
        if s:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=s,
                    linewidth=(pl.get('stroke_width') or 1.0) * 72.0 / DPI,
                    solid_capstyle='butt', zorder=3)
    for c in doc['circles']:
        ax.add_patch(Circle(c['center'], c['r'], facecolor=col(c.get('fill')) or 'none',
                            edgecolor=col(c.get('stroke')) or 'none',
                            linewidth=72.0 / DPI, zorder=3))
    for t in doc['texts']:
        if not t['text'] or not t['text'].strip():
            continue
        anchor = {'middle': 'center', 'end': 'right'}.get(t.get('anchor'), 'left')
        ax.text(t['x'], t['y'], t['text'], color=col(t.get('fill'), '#000000'),
                fontsize=max(0.5, (t.get('font_size') or 96.0) * 72.0 / DPI),
                ha=anchor, va='baseline', zorder=4, family='DejaVu Sans')
    tmp = png_path + '.mpl.png'
    fig.savefig(tmp, dpi=DPI, facecolor='white')
    plt.close(fig)
    px = png_pixels(open(tmp, 'rb').read())
    os.remove(tmp)
    if not px:
        return None
    w, h, rows = px
    meta = write_png_phys(png_path, w, h, rows)
    meta['renderer'] = 'matplotlib_vector_replay'
    return meta


def render_png(svg_path, png_path, issues):
    """优先专业渲染器（若环境存在），否则纯标准库降级光栅化。如实登记。"""
    import shutil
    import subprocess
    W = int(FIG_W_IN * DPI)
    H = int(FIG_H_IN * DPI)
    tool = None
    for name in ('rsvg-convert', 'inkscape'):
        if shutil.which(name):
            tool = name
            break
    if tool:
        try:
            if tool == 'rsvg-convert':
                cmd = ['rsvg-convert', '-w', str(W), '-h', str(H),
                       '--dpi-x', str(int(DPI)), '--dpi-y', str(int(DPI)),
                       '-o', png_path, svg_path]
            else:
                cmd = ['inkscape', svg_path, '--export-type=png',
                       '--export-filename=' + png_path,
                       '--export-width=' + str(W), '--export-height=' + str(H),
                       '--export-dpi=' + str(int(DPI))]
            r = subprocess.run(cmd, capture_output=True, timeout=120)
            if r.returncode == 0 and os.path.isfile(png_path):
                # 专业渲染器可能不写 pHYs：读出像素重写带 pHYs 的 PNG
                from xrd_common import png_pixels
                with open(png_path, 'rb') as fh:
                    blob = fh.read()
                px = png_pixels(blob)
                if px:
                    w, h, rows = px
                    meta = write_png_phys(png_path, w, h, rows)
                    meta['renderer'] = tool
                    return meta
        except (OSError, subprocess.TimeoutExpired) as e:
            issues.append({'code': 'pro_renderer_failed', 'tool': tool,
                           'detail': str(e)[:200], 'severity': 'warning'})
    # 真实渲染兜底（matplotlib）：环境声明 scientific-python 时可用。
    # 点阵降级器画的是 5x7 ASCII 假字，作为 600dpi 出版级位图不可接受。
    try:
        meta_m = _render_via_matplotlib(svg_path, png_path, W, H)
        if meta_m:
            return meta_m
    except Exception as e:
        issues.append({'code': 'matplotlib_render_unavailable',
                       'detail': str(e)[:200], 'severity': 'warning'})
    # 降级：纯标准库
    from svg_raster import rasterize
    from xrd_common import parse_svg
    doc = parse_svg(svg_path)
    if doc['errors']:
        issues.append({'code': 'svg_parse_error', 'detail': doc['errors'],
                       'severity': 'error'})
        return None
    cv, err = rasterize(doc, W, H)
    if cv is None:
        issues.append({'code': 'raster_failed', 'detail': err, 'severity': 'error'})
        return None
    meta = write_png_phys(png_path, cv.w, cv.h, cv.rows())
    meta['renderer'] = 'stdlib_scanline_degraded'
    meta['non_ascii_glyphs'] = cv.non_ascii
    return meta


# ---------------------------------------------------------------- caption（英文）

def build_caption(stats, cfg, excluded, png_meta):
    """英文图注：n、口径、误差线定义、剔除声明与图完全一致。"""
    logmode = cfg['scale'] == 'log10'
    et = cfg['error_type']
    unit = (' %s' % cfg['unit']) if cfg['unit'] else ''
    parts = []
    gtxt = []
    for s in stats:
        if s.get('center') is None:
            gtxt.append('%s (n=%d, no valid data)' % (s['group'], s['n']))
            continue
        gtxt.append('%s (n=%d, center=%s%s)'
                    % (s['group'], s['n'], fmt_num(s['center']), unit))
    parts.append('%s across %d groups: %s.'
                 % (str(cfg['measure']).capitalize(), len(stats), '; '.join(gtxt)))
    parts.append('Each dot represents one independent biological individual '
                 '(n counts individuals, not technical replicates); technical '
                 'replicates were aggregated per individual by %s before '
                 'computing n and summary statistics.'
                 % ('the arithmetic mean' if cfg['agg'] == 'mean' else cfg['agg']))
    if logmode:
        parts.append('Values were log10-transformed at the raw-measurement level; '
                     'technical-replicate aggregation and all statistics were '
                     'computed on the log10 scale and back-transformed (10^x) for '
                     'display, so group centers are geometric means and the y axis '
                     'is logarithmic (tick labels show original units).')
    else:
        parts.append('Group centers are arithmetic means on the linear scale.')
    if et == 'sd':
        parts.append('Error bars show the sample standard deviation (SD, ddof=%d) '
                     'of individual-level values%s.'
                     % (cfg['ddof'],
                        ' computed on the log10 scale (asymmetric after '
                        'back-transformation)' if logmode else ''))
    elif et == 'sem':
        parts.append('Error bars show the standard error of the mean '
                     '(SEM = SD/sqrt(n), SD with ddof=%d) of individual-level '
                     'values%s.'
                     % (cfg['ddof'],
                        ' computed on the log10 scale (asymmetric after '
                        'back-transformation)' if logmode else ''))
    else:
        parts.append('Error bars show 95%% confidence intervals of the mean '
                     '(mean +/- t(0.975, n-1) x SEM, Student t) of '
                     'individual-level values%s.'
                     % (' computed on the log10 scale (asymmetric after '
                        'back-transformation)' if logmode else ''))
    if cfg['paired']:
        parts.append('The design is paired: individuals lacking data in any '
                     'condition were excluded entirely (%d individual-condition '
                     'entries removed); gray lines connect the same individual '
                     'across conditions.' % len(excluded))
    else:
        parts.append('The design is unpaired; groups contain independent '
                     'individuals.')
    parts.append('Horizontal position jitter within each group is for display '
                 'only and carries no experimental meaning; visual overlap of '
                 'dots does not indicate technical replication.')
    parts.append('No significance tests were performed and no p-values are '
                 'reported. figure.png is rendered at %d dpi%s.'
                 % (int(DPI),
                    '' if not png_meta else
                    (' (renderer: %s)' % png_meta.get('renderer', 'unknown'))))
    return ' '.join(parts) + '\n'


# ---------------------------------------------------------------- 契约自适应

def load_case_json(*hint_paths):
    """定位并读取 case.json（权威 output_contract / case_id 来源）。"""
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


_ALIAS_BY_EXT = {'.svg': 'figure.svg', '.png': 'figure.png',
                 '.txt': 'caption.txt', '.md': 'changes.md',
                 '.json': 'metrics.json'}
_ALIAS_BY_KEY = {'figure': 'figure.png', 'figure_svg': 'figure.svg',
                 'svg': 'figure.svg', 'png': 'figure.png',
                 'plot': 'figure.png', 'image': 'figure.png',
                 'preview': 'figure.png',
                 'caption': 'caption.txt', 'figure_caption': 'caption.txt',
                 'legend': 'caption.txt',
                 'changes': 'changes.md', 'report': 'changes.md',
                 'notes': 'changes.md', 'summary': 'changes.md',
                 'issues': 'issues.json', 'check': 'issues.json',
                 'metrics': 'metrics.json', 'stats': 'metrics.json',
                 'data': 'metrics.json', 'result': 'result.json'}


def predict_unsatisfiable(case_info, artifact_names):
    """只看键名/扩展名能否映射到已知产物名（不看是否已落盘）。"""
    contract = case_info.get('output_contract')
    if not isinstance(contract, dict) or not contract:
        return []
    bad = []
    for key, spec in sorted(contract.items()):
        if not isinstance(spec, dict) or not spec.get('required'):
            continue
        fname = spec.get('value') or key
        if not isinstance(fname, str):
            bad.append(str(key))
            continue
        ext = os.path.splitext(fname)[1].lower()
        src = _ALIAS_BY_KEY.get(str(key).lower()) or _ALIAS_BY_EXT.get(ext)
        if not src or src not in artifact_names:
            bad.append(fname)
    return bad


def emit_contract_outputs(out_dir, case_info, artifacts):
    """按契约复制真实字节；无契约走通用全集合。信息文件定稿后再调用。"""
    contract = case_info.get('output_contract')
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
    return {'source': source, 'required': required, 'satisfied': satisfied,
            'missing': missing, 'mapping': mapped}


def write_changes_md(path, stats, cfg, excluded, issues, png_meta, dropped):
    lines = ['# S04 生物实验样本计数与误差线 · 作业说明', '',
             '## 1. 生效口径（严格取自 design.json）', '',
             '| 项 | 值 |', '|---|---|',
             '| 组别 | %s |' % ', '.join(s['group'] for s in stats),
             '| 配对 | %s |' % ('是' if cfg['paired'] else '否'),
             '| 技术重复聚合 | %s |' % cfg['agg_raw'],
             '| 尺度 | %s |' % cfg['scale_raw'],
             '| 误差线 | %s (ddof=%d) |' % (cfg['error_type_raw'], cfg['ddof']),
             '| 单位 | %s |' % (cfg['unit'] or '(未声明)'), '',
             '## 2. 样本计数链', '',
             '- 原始有效行 %d；丢弃 %d 行（缺失/非数值，未补造）。'
             % (sum(sum(p['n_reps'] for p in s['individuals']) for s in stats)
                + len(dropped), len(dropped)),
             '- 技术重复聚合后独立个体数（各组）：%s。'
             % ', '.join('%s=%d' % (s['group'], s['n']) for s in stats)]
    if cfg['paired']:
        lines.append('- 配对剔除 %d 条个体-条件记录（缺任一条件整体剔除）：%s。'
                     % (len(excluded),
                        '; '.join('%s/%s' % (e['group'], e['individual'])
                                  for e in excluded[:20]) or '无'))
    lines += ['', '## 3. 统计口径', '',
              '- 线性：算术均值；对数：log10 尺度聚合与统计，10^x 换回显示（中心=几何均值）。',
              '- 误差线端点：%s。' % '; '.join(
                  '%s [%s, %s]' % (s['group'], fmt_num(s['lo']) if s['lo'] is not None else '-',
                                   fmt_num(s['hi']) if s['hi'] is not None else '-')
                  for s in stats),
              '- 不做显著性检验/p 值，不推导新科学结论（题面能力边界）。', '',
              '## 4. 产物', '',
              '- figure.svg：矢量，图元带语义 id（pt-*/err-*/center-*/pair-*）。',
              '- figure.png：600 dpi（pHYs=%d px/m），渲染器=%s。'
              % (png_meta.get('ppm', 0) if png_meta else 0,
                 png_meta.get('renderer', '未生成') if png_meta else '未生成'),
              '- caption.txt：英文图注，n/口径/误差线定义与图同源。',
              '- metrics.json：逐个体逐组全量数值（审计器独立反解对账基准）。',
              '- issues.json：全部登记项。', '',
              '## 5. 登记项', '']
    if issues:
        lines += ['| code | severity | 摘要 |', '|---|---|---|']
        for it in issues[:40]:
            lines.append('| %s | %s | %s |' % (
                it.get('code'), it.get('severity'),
                str(it.get('detail', it.get('count', '')))[:80]))
    else:
        lines.append('无。')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


# ---------------------------------------------------------------- 主流程

def blocked_exit(out_dir, reason, detail, case_info, inputs=()):
    os.makedirs(out_dir, exist_ok=True)
    result = {'status': 'blocked', 'status_hint': reason, 'detail': detail,
              'artifacts': [], 'contract_missing': []}
    if case_info.get('case_id') is not None:
        result['case_id'] = case_info['case_id']
    unify_result(result, out_dir, inputs,
                 issues=[{'code': reason, 'severity': 'error',
                          'detail': str(detail)[:200]}])
    jdump(os.path.join(out_dir, 'result.json'), result)
    jdump(os.path.join(out_dir, 'issues.json'),
          {'source': 'make_plot', 'blocked': reason, 'detail': detail})
    print('BLOCKED: %s — %s' % (reason, str(detail)[:300]), file=sys.stderr)
    return EXIT_BLOCKED


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 3:
        print('usage: make_plot.py <raw.csv> <design.json> <out_dir>',
              file=sys.stderr)
        return EXIT_BLOCKED
    csv_path, design_path, out_dir = argv[0], argv[1], argv[2]
    case_info = load_case_json(csv_path, design_path)
    os.makedirs(out_dir, exist_ok=True)
    issues = []
    if not os.path.isfile(csv_path):
        return blocked_exit(out_dir, 'csv_not_found', csv_path, case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    if not os.path.isfile(design_path):
        return blocked_exit(out_dir, 'design_not_found', design_path, case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    try:
        with open(design_path, encoding='utf-8-sig') as fh:
            design = json.load(fh)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
        return blocked_exit(out_dir, 'design_unreadable', str(e)[:200], case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    if not isinstance(design, dict):
        return blocked_exit(out_dir, 'design_not_object', type(design).__name__,
                            case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    cfg = parse_design(design, issues)
    if any(i['severity'] == 'error' and i['code'].startswith('design_')
           for i in issues):
        return blocked_exit(out_dir, 'design_incomplete',
                            [i for i in issues if i['severity'] == 'error'],
                            case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    rd = read_rows(csv_path, cfg, issues)
    if rd is None:
        return blocked_exit(out_dir, 'csv_unusable',
                            [i for i in issues if i['severity'] == 'error'],
                            case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    recs = rd['records']
    if not recs:
        return blocked_exit(out_dir, 'empty_input', 'no valid data rows',
                            case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    # 配对键映射（read_rows 已把 pair 缺省为 individual）
    cfg['_pairmap'] = {(r['group'], r['individual']): r['pair'] for r in recs}
    individuals = aggregate(recs, cfg, issues)
    # 组顺序已在 aggregate/group_stats 内按 design 声明序落实；此处只登记未声明组
    if cfg['groups']:
        extra = sorted(g for g in individuals if g not in cfg['groups'])
        if extra:
            issues.append({'code': 'groups_not_in_design', 'detail': extra,
                           'severity': 'warning'})
    excluded = apply_pairing(individuals, cfg, issues)
    stats = group_stats(individuals, cfg, issues)
    if not any(s['n'] > 0 for s in stats):
        return blocked_exit(out_dir, 'no_valid_individuals',
                            {'excluded': excluded, 'issues': issues}, case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    lay = compute_layout(stats, cfg)
    if lay is None:
        return blocked_exit(out_dir, 'layout_unusable', 'no plottable values',
                            case_info, inputs=[('raw_csv', csv_path), ('design', design_path)])
    pair_links = make_pair_links(stats, cfg, individuals, lay)
    svg = build_svg(stats, lay, cfg, pair_links)
    svg_path = os.path.join(out_dir, 'figure.svg')
    with open(svg_path, 'w', encoding='utf-8') as fh:
        fh.write(svg)
    png_meta = render_png(svg_path, os.path.join(out_dir, 'figure.png'), issues)
    caption = build_caption(stats, cfg, excluded, png_meta)
    with open(os.path.join(out_dir, 'caption.txt'), 'w', encoding='utf-8') as fh:
        fh.write(caption)
    metrics = {'source': 'make_plot', 'challenge': 'challenge-c4f793cd',
               'design_echo': {k: cfg[k] for k in
                               ('paired', 'scale', 'error_type', 'ddof', 'agg',
                                'unit', 'measure', 'groups')},
               'columns_used': rd['columns_used'],
               'groups': stats,
               'pair_links': pair_links,
               'excluded_paired': excluded,
               'dropped_rows': rd['dropped'],
               'axis': {'ylo': lay['ylo'], 'yhi': lay['yhi'],
                        'ticks': lay['ticks'], 'logmode': lay['logmode'],
                        'plot': lay['plot'], 'W': lay['W'], 'H': lay['H']},
               'png': png_meta}
    jdump(os.path.join(out_dir, 'metrics.json'), metrics)
    write_changes_md(os.path.join(out_dir, 'changes.md'), stats, cfg, excluded,
                     issues, png_meta, rd['dropped'])
    jdump(os.path.join(out_dir, 'issues.json'),
          {'source': 'make_plot', 'count': len(issues), 'issues': issues})
    artifacts = ['figure.svg', 'caption.txt', 'metrics.json', 'changes.md',
                 'issues.json']
    if png_meta:
        artifacts.append('figure.png')
    has_error = any(i['severity'] == 'error' for i in issues)
    # 误差线不可计算（n=1 的 SD/SEM/CI）是实质性降级 → partial，不静默 ok
    has_degraded = any(i['code'] in ('error_undefined_n1', 'ci_t_unavailable',
                                     'group_empty_after_filter')
                       for i in issues)
    unsat = predict_unsatisfiable(case_info, artifacts + ['result.json'])
    contract = emit_contract_outputs(out_dir, case_info, artifacts)
    status = 'partial' if (has_error or has_degraded or unsat or not png_meta) else 'ok'
    result = {'status': status,
              'figure_svg': 'figure.svg', 'figure_png': 'figure.png' if png_meta else None,
              'caption': 'caption.txt', 'metrics_file': 'metrics.json',
              'n_by_group': {s['group']: s['n'] for s in stats},
              'center_by_group': {s['group']: s['center'] for s in stats},
              'error_type': cfg['error_type'], 'scale': cfg['scale'],
              'paired': cfg['paired'],
              'excluded_paired_count': len(excluded),
              'issues_count': len(issues),
              'output_contract_source': contract['source'],
              'contract_required': contract['required'],
              'contract_satisfied': contract['satisfied'],
              'contract_missing': contract['missing'] + unsat,
              'contract_mapping': contract['mapping'],
              'png_dpi': int(DPI) if png_meta else None,
              'png_renderer': png_meta.get('renderer') if png_meta else None}
    if case_info.get('case_id') is not None:
        result['case_id'] = case_info['case_id']
    unify_result(result, out_dir,
                 [('raw_csv', csv_path), ('design', design_path)], issues=issues)
    jdump(os.path.join(out_dir, 'result.json'), result)
    print('make_plot: status=%s groups=%s n=%s issues=%d'
          % (status, [s['group'] for s in stats],
             {s['group']: s['n'] for s in stats}, len(issues)))
    return EXIT_OK if status == 'ok' else EXIT_ISSUES


if __name__ == '__main__':
    sys.exit(main())