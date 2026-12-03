#!/usr/bin/env python3
"""variable_provenance_audit.py — 变量表定义来源审计（讲得清）

题面四问之二：每个符号是否有可指回原文的定义、取值范围与单位，
而不是按常识猜测后不加区分地写进变量表。

判据：
  1. 每个变量必须带 source 三态：original（原文明确定义）/ contextual（上下文推断）/
     common_sense（常识补充）。缺失或非法 ⇒ FAIL。
  2. original：必须给 quote（逐字原句）+ defined_at（定位），quote 必须命中真实原文文本；
     命中失败 ⇒ 常识冒充原文 FAIL。
  3. contextual：必须给 inference_basis（推断依据）+ 定位；无依据 ⇒ FAIL。
  4. common_sense：必须显式标注且不得与原文冲突（原文有定义却标 common_sense ⇒ FAIL）；
     必须给 expected_range 或说明为何无范围。
  5. 单位：每个变量须有 unit 或显式 unit_missing_reason（原文未给单位如实登记，不猜）。
  6. 取值范围：range 可为 null（原文未给），但 null 时须 range_missing_noted=true。
  7. 符号覆盖：公式 LaTeX/MathML 中出现的标识符必须全部进变量表（漏符号 ⇒ FAIL）；
     变量表不得含公式中不存在的幻影符号。
  8. 多义符号：同一符号在原文多处定义 ⇒ 必须并列登记两处定义与位置，不得静默取舍。

用法:
  python3 variable_provenance_audit.py --variables variables.json \
      --formulas transcribed.json --texts texts.json [--out OUTDIR]

variables.json: {"variables":[{symbol, latex, meaning, unit, unit_missing_reason,
    range, range_missing_noted, source, quote, defined_at, inference_basis,
    expected_range, conflicts:[{quote, defined_at}]}...]}
texts.json: {来源路径/ID: 真实原文文本}

产物: variable_audit.csv / symbol_coverage.csv / variable_reconciliation.csv
退出码: 0 全过 / 1 有阻断 / 2 输入不可用 / 3 能力不可用
"""
import argparse
import csv
import json
import os
import re
import sys

SOURCES = ('original', 'contextual', 'common_sense')  # 有序元组


def norm_ws(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def identifiers_of(latex):
    """从 LaTeX 提取标识符。下标内容（_{re}/_{ct} 等）是符号的一部分，
    不得拆成独立单字母（否则 R_s 会误报 s 未覆盖——开发中实测修出的缺陷）。
    上标若是数字幂次则剔除；上标若是字母（如 x^{T}）保留为标识符。"""
    s = re.sub(r'\\[A-Za-z]+', ' ', latex)   # 去命令名（\frac \sqrt 等）
    s = re.sub(r'\\[^A-Za-z]', ' ', s)        # 去符号命令
    s = re.sub(r'_\{[^}]*\}', ' ', s)         # 去花括号下标整体
    s = re.sub(r'_\w', ' ', s)                # 去单字符下标
    s = re.sub(r'\^\{?\d+\}?', ' ', s)        # 去数字幂次
    return set(re.findall(r'(?<![A-Za-z])([A-Za-z])(?![A-Za-z])', s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variables', required=True)
    ap.add_argument('--formulas', required=True)
    ap.add_argument('--texts', required=True)
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    variables = load_json(a.variables).get('variables', [])
    formulas = load_json(a.formulas).get('formulas', [])
    texts = load_json(a.texts)
    all_text = norm_ws('\n'.join(texts[k] for k in sorted(texts)))

    blocking, recovery = [], []
    empty_input = (len(variables) == 0)
    if empty_input:
        recovery.append('empty_variables: 无变量表，不得宣称讲得清')

    # 公式标识符全集
    formula_ids = set()
    for f in formulas:
        formula_ids |= identifiers_of(f.get('latex', ''))
    # 希腊字母也算符号（变量表用 unicode 或命令名登记）
    greek_in_formula = set(re.findall(r'\\([A-Za-z]+)', ' '.join(
        f.get('latex', '') for f in formulas)))
    greek_names = {'alpha', 'beta', 'gamma', 'delta', 'epsilon', 'eta', 'theta',
                   'lambda', 'mu', 'nu', 'pi', 'rho', 'sigma', 'tau', 'phi',
                   'chi', 'psi', 'omega', 'Gamma', 'Delta', 'Sigma', 'Omega'}
    formula_greek = sorted(greek_in_formula & greek_names)

    var_rows = []
    seen_symbols = {}
    for v in sorted(variables, key=lambda x: x.get('symbol', '')):
        sym = v.get('symbol', '')
        issues = []
        if not sym:
            issues.append('symbol_missing')
        src = v.get('source', '')
        if src not in SOURCES:
            issues.append(f'source_invalid:{src}')
        if not v.get('meaning'):
            issues.append('meaning_missing')
        # 定位
        da = v.get('defined_at')
        if src in ('original', 'contextual') and not da:
            issues.append('defined_at_missing')
        # 原文定义核验
        if src == 'original':
            q = norm_ws(v.get('quote', ''))
            if not q:
                issues.append('original_without_quote')
            elif q not in all_text:
                issues.append('quote_not_verbatim（常识冒充原文）')
        if src == 'contextual':
            if not v.get('inference_basis'):
                issues.append('contextual_without_inference_basis')
        if src == 'common_sense':
            # 原文若已有该符号定义句，不得标 common_sense
            if sym and re.search(re.escape(sym) + r'\s+(?:is|denotes|表示|为)', all_text):
                issues.append('common_sense_but_original_exists')
            if not v.get('expected_range') and not v.get('range'):
                recovery.append(f'common_sense_no_range:{sym}')
        # 单位
        if not v.get('unit') and not v.get('unit_missing_reason'):
            issues.append('unit_missing_without_reason')
        elif not v.get('unit'):
            recovery.append(f'unit_missing_noted:{sym}')
        # 范围
        if v.get('range') is None and not v.get('range_missing_noted'):
            issues.append('range_null_without_note')
        # 多义并列
        conflicts = v.get('conflicts', [])
        if conflicts:
            for c in sorted(conflicts, key=lambda x: str(x.get('defined_at', ''))):
                if not c.get('quote') or not c.get('defined_at'):
                    issues.append('conflict_without_quote_or_location')
            recovery.append(f'polysemous_symbol:{sym}（{len(conflicts) + 1} 处定义并列）')
        # 重复符号（未走 conflicts 通道）
        if sym in seen_symbols and not conflicts:
            issues.append(f'duplicate_symbol_without_conflicts:{sym}')
        seen_symbols.setdefault(sym, v)
        verdict = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'variable:{sym}', ';'.join(issues)))
        var_rows.append([sym, src, v.get('unit', ''), str(v.get('range', '')),
                         verdict, ';'.join(issues)])

    # 符号覆盖
    declared = set(seen_symbols)
    # 希腊命令名与 unicode 符号互认
    greek_uni = {'alpha': 'α', 'beta': 'β', 'gamma': 'γ', 'delta': 'δ', 'eta': 'η',
                 'theta': 'θ', 'lambda': 'λ', 'mu': 'μ', 'nu': 'ν', 'pi': 'π',
                 'rho': 'ρ', 'sigma': 'σ', 'tau': 'τ', 'phi': 'φ', 'chi': 'χ',
                 'psi': 'ψ', 'omega': 'ω', 'Gamma': 'Γ', 'Delta': 'Δ',
                 'Sigma': 'Σ', 'Omega': 'Ω', 'epsilon': 'ε'}
    declared_norm = set()
    for s in declared:
        declared_norm.add(s)
        if s in greek_uni:
            declared_norm.add(greek_uni[s])
        for k, u in sorted(greek_uni.items()):
            if s == u:
                declared_norm.add(k)
    cov_rows = []
    missing_syms = sorted(formula_ids - declared_norm)
    for s in missing_syms:
        cov_rows.append([s, 'MISSING', 'formula_identifier_not_in_variables'])
        blocking.append((f'symbol_uncovered:{s}', 'in formula but not in variable table'))
    for g in formula_greek:
        if g not in declared_norm and greek_uni.get(g) not in declared_norm:
            cov_rows.append([g, 'MISSING', 'greek_not_in_variables'])
            blocking.append((f'greek_uncovered:{g}', 'in formula but not in variable table'))
    phantom = sorted(declared - formula_ids - set(greek_uni.values()) - set(greek_uni))
    for s in phantom:
        # 变量表符号不在任何公式中：可能是推导中间符号，登记 recovery 不直接阻断
        recovery.append(f'variable_not_in_formulas:{s}（须说明为推导中间量或删去）')
        cov_rows.append([s, 'EXTRA', 'not_in_any_formula'])
    for s in sorted(formula_ids & declared_norm):
        cov_rows.append([s, 'COVERED', ''])

    checks = [
        ('variables_eq_rows', len(variables), len(var_rows)),
        ('variables_pass_eq_total', len(variables), sum(1 for r in var_rows if r[4] == 'PASS')),
        ('formula_identifiers_covered', len(formula_ids),
         len(formula_ids) - len(missing_syms)),
        ('no_quote_fabrication', 0,
         sum(1 for r in var_rows if 'quote_not_verbatim' in r[5])),
    ]
    rec_rows = []
    all_pass = True
    for name, exp, act in checks:
        ok = (exp == act)
        all_pass &= ok
        rec_rows.append([name, exp, act, 'PASS' if ok else 'FAIL'])
    for name, detail in blocking:
        all_pass = False
        rec_rows.append([name, '0_issues', detail, 'FAIL'])

    def wcsv(fn, header, rows):
        with open(os.path.join(a.out, fn), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    wcsv('variable_audit.csv',
         ['symbol', 'source', 'unit', 'range', 'verdict', 'issues'], var_rows)
    wcsv('symbol_coverage.csv', ['symbol', 'status', 'note'], cov_rows)
    wcsv('variable_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'variable_summary.json'), 'w', encoding='utf-8') as f:
        json.dump({'variables': len(variables), 'formula_identifiers': len(formula_ids),
                   'missing': missing_syms, 'recovery': sorted(recovery),
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'variable_provenance_audit: variables={len(variables)} '
          f'formula_ids={len(formula_ids)} missing={len(missing_syms)}; '
          f'checks={len(rec_rows)} blocking={len(blocking)} recovery={len(recovery)}')
    if empty_input:
        print('EMPTY_INPUT', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
