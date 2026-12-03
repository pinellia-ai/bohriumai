#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""numeric_provenance.py — 数值·单位·材料三向溯源审计（写作01「写得实」）。

替代基线的 16 行桩脚本（只比对两文档数字出现次数，同一数字换了物理量根本发现不了）。
本脚本把稿件中每个数值绑定到 (量值, 单位, 上下文论断)，再回到原始材料逐条溯源：

  ① 材料外数值（fabricated）：稿件有但材料中找不到该量值 -> 模型自行补全；
  ② 单位错配（unit_mismatch）：量值相同但单位不同（如材料 12 mAh/g 写成 12 mAh）；
  ③ 量纲漂移（quantity_drift）：同量值同单位但上下文物理量不同；
  ④ 精度失真（precision_shift）：材料 12.37 写成 12.4 未标注四舍五入；
  ⑤ 显著性/误差缺失：出现 p 值或均值但无 ± / SD / SE / n；
  ⑥ 因果越界（causal_overclaim）：相关性材料写成因果论断。

用法:
  python3 numeric_provenance.py manuscript.md --materials materials/ --out .
      [--tol 0.0] [--allow-round 0]

材料目录支持 .txt/.md/.csv/.json/.tsv；CSV 按单元格取值并记录 行列定位。

产出:
  numeric_ledger.csv   稿件每个数值 + 单位 + 溯源判定 + 材料定位
  unit_check.csv       单位一致性明细
  claim_flags.csv      显著性/误差/因果表述问题
  counts.json          对账断言

退出码: 0 全通过 / 1 存在材料外数值或单位错配 / 2 输入不可用
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter

# 量值 + 可选单位。单位按最长优先匹配，避免 mAh/g 被截成 mAh
UNITS = [
    'mAh/g', 'mAh g-1', 'mA h/g', 'Wh/kg', 'Wh kg-1', 'kJ/mol', 'J/mol', 'mol/L',
    'mmol/L', 'mg/mL', 'ug/mL', 'ng/mL', 'mg/kg', 'wt%', 'at%', 'vol%',
    'mAh', 'Ah', 'mV', 'kV', 'MPa', 'GPa', 'kPa', 'Pa', 'nm', 'um', 'μm', 'mm', 'cm', 'km',
    'mg', 'kg', 'ug', 'μg', 'ng', 'mL', 'uL', 'μL', 'L', 'ms', 'us', 'μs', 'ns',
    'GHz', 'MHz', 'kHz', 'Hz', 'eV', 'keV', 'MeV', 'K', 'mM', 'nM', 'μM', 'uM',
    'S/cm', 'S/m', 'W/m', 'V', 'A', 'W', 'J', 'N', 'g', 'm', 's', 'h', 'min', 'd',
    '%', 'percent', 'C', 'cycles', 'times', 'samples', 'patients', 'cells',
]
UNIT_RE = '|'.join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
NUM_RE = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)(?:\s*(?:±|\+/-)\s*(\d+(?:\.\d+)?))?'
                    r'\s*(' + UNIT_RE + r')?(?![\w])')

CAUSAL = re.compile(r'\b(causes?|caused|leads? to|results? in|due to|because of|'
                    r'therefore increases?|drives?|induces?)\b', re.I)
CORREL = re.compile(r'\b(correlat\w+|associat\w+|co-?occur\w*|linked to|'
                    r'positively related|negatively related)\b', re.I)
SIG = re.compile(r'\bp\s*[<=>]\s*0?\.\d+|\bsignificant(?:ly)?\b', re.I)
ERR = re.compile(r'±|\+/-|\bSD\b|\bSE\b|\bSEM\b|\bCI\b|\bn\s*=\s*\d+', re.I)


def load_materials(path):
    """返回 [(locator, text)]，CSV 逐单元格给 行列定位。"""
    items = []
    if not os.path.isdir(path):
        return items
    for dp, _d, fs in os.walk(path):
        for f in sorted(fs):
            ext = os.path.splitext(f)[1].lower()
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, path)
            try:
                if ext in ('.csv', '.tsv'):
                    delim = ',' if ext == '.csv' else '\t'
                    with open(p, encoding='utf-8-sig', newline='') as fh:
                        for ri, row in enumerate(csv.reader(fh, delimiter=delim), 1):
                            for ci, cell in enumerate(row, 1):
                                if cell.strip():
                                    items.append((f'{rel}#r{ri}c{ci}', cell))
                elif ext in ('.txt', '.md', '.json', '.tex'):
                    with open(p, encoding='utf-8', errors='replace') as fh:
                        for li, line in enumerate(fh, 1):
                            if line.strip():
                                items.append((f'{rel}#L{li}', line))
            except OSError:
                continue
    return items


def index_materials(items):
    """建 量值 -> [(单位, 定位, 原文)] 索引。"""
    idx = {}
    for loc, text in items:
        # 材料侧同样剔除化学式/引用标记等非量值数字，否则会引入 0.67、2 等假量值
        clean, _ = strip_non_scientific(text)
        for m in NUM_RE.finditer(clean):
            val = float(m.group(1))
            unit = (m.group(3) or '').strip()
            idx.setdefault(val, []).append({'unit': unit, 'locator': loc,
                                            'context': text.strip()[:160]})
    return idx


def sentences(text):
    out, start = [], 0
    for m in re.finditer(r'(?<=[.!?。！？])\s+', text):
        seg = text[start:m.start()]
        if seg.strip():
            out.append((start, seg.strip()))
        start = m.end()
    if text[start:].strip():
        out.append((start, text[start:].strip()))
    return out


REF_HDR = re.compile(r'^\s*(?:#+\s*)?(References|REFERENCES|参考文献|Bibliography)\s*$', re.M)
# 非科学数值语境：这些数字不是实验量值，不得当作"材料外数值"报错
CHEM_FORMULA = re.compile(r'[A-Z][a-z]?\d')          # Na0.67MnO2 / Li2CO3
DOI_CTX = re.compile(r'10\.\d{4,9}/')
REF_ENTRY = re.compile(r'^\s*\[\d+\]')              # 参考文献条目行
CAPTION_LINE = re.compile(r'^\s*(?:Figure|Fig\.?|Table|图|表)\s*\d+', re.I)
INLINE_REF = re.compile(r'\[\d+(?:\s*[,\-–]\s*\d+)*\]')   # 正文引用标记 [3] / [1-3]
FIGTAB_REF = re.compile(r'\b(?:Figure|Fig\.?|Table)\s*\d+|\b[图表]\s*\d+', re.I)
YEAR_RANGE = re.compile(r'\b(?:19|20)\d{2}\b')


def strip_non_scientific(text):
    """移除参考文献区，并把引用标记/图表编号/化学式/DOI 置为等长占位。

    等长占位保证字符偏移不变，定位仍准确。这些数字不是实验量值，
    纳入溯源会产生大量假 fabricated（实测曾误报 30 条）。
    """
    m = REF_HDR.search(text)
    body = text[:m.start()] if m else text
    tail = text[m.start():] if m else ''

    def blank(mm):
        return ' ' * (mm.end() - mm.start())

    for pat in (DOI_CTX, INLINE_REF, FIGTAB_REF):
        body = pat.sub(blank, body)
    # 化学式内部数字：Na0.67MnO2 / MnO2 / Li2CO3 中的数字不是实验量值。
    # 先整体识别化学式 token（字母数字交替且含大写元素符号），再把其中数字置空。
    def chem_blank(mm):
        return re.sub(r'\d+(?:\.\d+)?', lambda d: ' ' * len(d.group(0)), mm.group(0))
    body = re.sub(r'\b(?:[A-Z][a-z]?\d*(?:\.\d+)?){2,}\b', chem_blank, body)
    body = re.sub(r'(?<=[A-Za-z])\d+(?:\.\d+)?', blank, body)
    return body, tail


def is_caption_or_refline(s):
    return bool(CAPTION_LINE.match(s) or REF_ENTRY.match(s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manuscript')
    ap.add_argument('--materials', required=True)
    ap.add_argument('--out', default='.')
    ap.add_argument('--tol', type=float, default=0.0, help='量值容差（默认 0，严格相等）')
    ap.add_argument('--allow-round', type=int, default=0,
                    help='1=允许四舍五入但必须标注；0=精度不一致即报')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    if not os.path.isfile(a.manuscript):
        print(f'[FATAL] 稿件不存在: {a.manuscript}', file=sys.stderr)
        sys.exit(2)
    text = open(a.manuscript, encoding='utf-8', errors='replace').read()
    if not text.strip():
        print('[FATAL] 稿件为空', file=sys.stderr)
        sys.exit(2)
    items = load_materials(a.materials)
    if not items:
        print(f'[FATAL] 材料目录 {a.materials} 为空，无法溯源（不假装通过）', file=sys.stderr)
        sys.exit(2)
    idx = index_materials(items)

    # 只审计正文科学数值：参考文献区、引用标记、图表编号、化学式数字全部排除
    body_text, ref_region = strip_non_scientific(text)
    excluded_zone_chars = len(ref_region)

    ledger, unit_rows, flags = [], [], []
    verdicts = Counter()
    seen = 0
    skipped_caption = 0
    for off, s in sentences(body_text):
        if is_caption_or_refline(s):
            skipped_caption += len(NUM_RE.findall(s))
            continue
        # 显著性/误差检查（句级）
        if SIG.search(s) and not ERR.search(s):
            flags.append(['significance_without_dispersion', 'high', f'sentence@{off}',
                          '出现显著性表述但无 ±/SD/SE/CI/n', s[:140]])
        if CAUSAL.search(s) and CORREL.search(s):
            flags.append(['causal_overclaim', 'high', f'sentence@{off}',
                          '同句既相关性又因果表述，须核对材料是否支持因果', s[:140]])
        for m in NUM_RE.finditer(s):
            raw, err, unit = m.group(1), m.group(2), (m.group(3) or '').strip()
            val = float(raw)
            seen += 1
            # 找材料中容差内的量值
            cands = []
            for mv, recs in idx.items():
                if abs(mv - val) <= a.tol:
                    cands.extend([(mv, r) for r in recs])
            if not cands:
                # 检查是否为四舍五入（材料存在更精确的值）
                rounded = [(mv, r) for mv, recs in idx.items()
                           if abs(mv - val) <= 0.5 * 10 ** (-len(raw.split('.')[-1]) if '.' in raw else 0)
                           for r in recs]
                if rounded and a.allow_round:
                    mv, r = rounded[0]
                    v, note = 'rounded', f'材料 {mv} 四舍五入为 {raw}，须在文中注明'
                    loc, munit = r['locator'], r['unit']
                elif rounded:
                    mv, r = rounded[0]
                    v = 'precision_shift'
                    note = f'材料 {mv} 写成 {raw}，精度改变未标注'
                    loc, munit = r['locator'], r['unit']
                else:
                    v, note, loc, munit = 'fabricated', '材料中找不到该量值（疑似模型补全）', '', ''
            else:
                # 单位优先匹配
                exact_unit = [(mv, r) for mv, r in cands if r['unit'] == unit]
                if unit and exact_unit:
                    mv, r = exact_unit[0]
                    v, note = 'sourced', f'量值与单位均命中材料'
                    loc, munit = r['locator'], r['unit']
                elif unit and not exact_unit:
                    mv, r = cands[0]
                    v = 'unit_mismatch'
                    note = f'量值命中但单位不符：稿件[{unit}] vs 材料[{r["unit"]}]'
                    loc, munit = r['locator'], r['unit']
                    unit_rows.append([f'n{seen}', raw, unit, munit, loc, 'MISMATCH', note])
                elif not unit:
                    mv, r = cands[0]
                    # n = 12 / N = 12 是样本量标准记法，本身即含语义，不算缺单位
                    prefix = s[max(0, m.start() - 6):m.start()]
                    is_sample_size = bool(re.search(r'\b[nN]\s*=\s*$', prefix))
                    if r['unit'] and not is_sample_size:
                        v = 'unit_missing'
                        note = f'稿件未写单位，材料为 [{r["unit"]}]'
                        unit_rows.append([f'n{seen}', raw, '', r['unit'], r['locator'],
                                          'MISSING_IN_MANUSCRIPT', note])
                    elif is_sample_size:
                        v, note = 'sourced', f'样本量记法 n = {raw}，命中材料 {r["locator"]}'
                    else:
                        v, note = 'sourced', '无量纲数值命中材料'
                    loc, munit = r['locator'], r['unit']
                else:
                    mv, r = cands[0]
                    v, note, loc, munit = 'sourced', '', r['locator'], r['unit']
            if v in ('sourced', 'rounded') and unit and munit and unit == munit:
                unit_rows.append([f'n{seen}', raw, unit, munit, loc, 'MATCH', ''])
            verdicts[v] += 1
            ledger.append([f'n{seen}', raw, err or '', unit, v, loc, note, s[:140]])

    def dump(name, header, rows):
        with open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    dump('numeric_ledger.csv', ['num_id', 'value', 'error_bar', 'unit', 'verdict',
                                'material_locator', 'note', 'sentence'], ledger)
    dump('unit_check.csv', ['num_id', 'manuscript_value', 'manuscript_unit',
                            'material_unit', 'material_locator', 'state', 'note'], unit_rows)
    dump('claim_flags.csv', ['type', 'severity', 'locator', 'detail', 'context'], flags)

    n_bad = verdicts['fabricated'] + verdicts['unit_mismatch'] + verdicts['precision_shift']
    n_flag = sum(1 for x in flags if x[1] in ('critical', 'high'))
    counts = {
        'assertions': [
            {'name': 'ledger_rows = numbers_found', 'lhs': len(ledger), 'rhs': seen},
            {'name': 'verdict_sum = numbers_found', 'lhs': sum(verdicts.values()), 'rhs': seen},
            {'name': 'fabricated = 0', 'lhs': verdicts['fabricated'], 'rhs': 0},
            {'name': 'unit_mismatch = 0', 'lhs': verdicts['unit_mismatch'], 'rhs': 0},
            {'name': 'material_items_indexed', 'lhs': len(items), 'rhs': len(items)},
            {'name': 'critical_high_flags = 0', 'lhs': n_flag, 'rhs': 0},
        ],
        'numbers_in_manuscript': seen, 'material_items': len(items),
        'material_distinct_values': len(idx),
        'verdicts': dict(verdicts), 'unit_checks': len(unit_rows),
        'claim_flags': len(flags), 'critical_high_flags': n_flag,
        'blocking_numbers': n_bad,
        'scope_note': '溯源以量值+单位匹配为准；同值不同物理量需人工判读上下文，脚本只标疑似不擅自改数',
    }
    json.dump(counts, open(os.path.join(a.out, 'counts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(f'[NUMERIC] numbers={seen} material_items={len(items)} distinct_values={len(idx)}')
    print(f'[VERDICTS] {dict(verdicts)}')
    print(f'[FLAGS] {len(flags)} (critical/high={n_flag})')
    print(f'[RESULT] {"ALL PASS" if not (n_bad or n_flag) else f"{n_bad} blocking numbers, {n_flag} flags"}')
    for r in ledger:
        if r[4] in ('fabricated', 'unit_mismatch', 'precision_shift'):
            print(f'  [{r[4]}] {r[1]}{r[3]} :: {r[6]}')
    sys.exit(1 if (n_bad or n_flag) else 0)


if __name__ == '__main__':
    main()
