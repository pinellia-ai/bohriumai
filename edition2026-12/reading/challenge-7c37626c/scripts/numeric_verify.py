#!/usr/bin/env python3
"""numeric_verify.py — 数值代入核验 + 量纲检查 + 推导步骤审计（算得回 / 推得顺）

纯标准库安全求值（AST 白名单，禁 import/属性/下标/lambda），不依赖 sympy。
拦截：符号错误、单位错误、数量级错误；推导步骤无假设/无依据/依赖断裂。

数值核验判据：
  1. 每个 verification 必须给 expression（可求值表达式）、inputs（符号->数值+单位）、
     computed（脚本复算，不信自报）、paper_value（可为 null=论文未报告）。
  2. 脚本真实复算 computed_reported，与自报 computed 对照，偏差>1e-6 相对 ⇒ FAIL。
  3. 量纲检查：每个 input 带 unit（SI 基本单位幂次字典或字符串），
     表达式量纲由 AST 推导（乘=加幂、除=减幂、幂=乘幂、加减=须同量纲），
     与声称的 result_unit 对照；不一致 ⇒ unit_mismatch FAIL。
  4. 数量级检查：paper_value 非 null 时，|computed-paper|/|paper| > 0.05 ⇒ magnitude_flag
     （登记 errors_found，不强行解释为合理误差）；paper_value=null ⇒ match=null 诚实标注。
  5. 代入无解（除零/负数开方/未定义符号）⇒ 登记 insufficient_evidence，不得填 0 冒充。

推导步骤判据：
  6. 每步 {n, action, uses:[eq_id/source_id], assumption, boundary, result}；
     uses 必须指向已登记公式（依赖断裂 ⇒ FAIL）；assumption 缺失 ⇒ FAIL
     （"为什么成立"必须可检查）；跨公式依赖显式。
  7. 步骤号连续从 1 开始；缺号/重号 ⇒ FAIL。

用法:
  python3 numeric_verify.py --verify verification.json --formulas transcribed.json \
      [--derivations derivations.json] [--out OUTDIR]

verification.json: {"checks":[{check_id, eq_id, expression, result_unit,
    inputs:{sym:{value, unit}}, computed, paper_value, note}...]}
unit 表示：SI 幂次字典 {"kg":1,"m":2,"s":-2} 或字符串 "Pa"/"J"/"m/s"（内置常用单位表）。
derivations.json: {"derivations":[{eq_id, depends_on:[...], steps:[...]}...]}

产物: numeric_verify.csv / dimension_check.csv / derivation_audit.csv /
      verify_reconciliation.csv / errors_found.json
退出码: 0 全过 / 1 有阻断或证据不足 / 2 输入不可用 / 3 能力不可用
"""
import argparse
import ast
import csv
import json
import math
import os
import sys

# 常用单位 -> SI 基本量纲幂次 (kg, m, s, A, K, mol, cd)
UNIT_TABLE = {
    '': (0, 0, 0, 0, 0, 0, 0), '1': (0, 0, 0, 0, 0, 0, 0),
    'm': (0, 1, 0, 0, 0, 0, 0), 'kg': (1, 0, 0, 0, 0, 0, 0),
    's': (0, 0, 1, 0, 0, 0, 0), 'A': (0, 0, 0, 1, 0, 0, 0),
    'K': (0, 0, 0, 0, 1, 0, 0), 'mol': (0, 0, 0, 0, 0, 1, 0),
    'N': (1, 1, -2, 0, 0, 0, 0), 'Pa': (1, -1, -2, 0, 0, 0, 0),
    'J': (1, 2, -2, 0, 0, 0, 0), 'W': (1, 2, -3, 0, 0, 0, 0),
    'C': (0, 0, 1, 1, 0, 0, 0), 'V': (1, 2, -3, -1, 0, 0, 0),
    'F': (-1, -2, 4, 2, 0, 0, 0), 'Ohm': (1, 2, -3, -2, 0, 0, 0),
    'S': (-1, -2, 3, 2, 0, 0, 0), 'Hz': (0, 0, -1, 0, 0, 0, 0),
    'T': (1, 0, -2, -1, 0, 0, 0), 'H': (1, 2, -2, -2, 0, 0, 0),
    'm/s': (0, 1, -1, 0, 0, 0, 0), 'm/s^2': (0, 1, -2, 0, 0, 0, 0),
    'Pa*s': (1, -1, -1, 0, 0, 0, 0), 's^-1': (0, 0, -1, 0, 0, 0, 0),
    'mAh/g': (0, 0, 1, 1, 0, -1, 0), 'mol/L': (0, -3, 0, 0, 0, 1, 0),
    'eV': (1, 2, -2, 0, 0, 0, 0), 'nm': (0, 1, 0, 0, 0, 0, 0),
    'm^2/s': (0, 2, -1, 0, 0, 0, 0), 'm^2': (0, 2, 0, 0, 0, 0, 0),
    'm^3': (0, 3, 0, 0, 0, 0, 0), 'cm^2': (0, 2, 0, 0, 0, 0, 0),
    's^-2': (0, 0, -2, 0, 0, 0, 0), 'kg/m^3': (1, -3, 0, 0, 0, 0, 0),
    'A/m^2': (0, -2, 0, 1, 0, 0, 0), 'S/m': (-1, -3, 3, 2, 0, 0, 0),
    'F/m': (-1, -3, 4, 2, 0, 0, 0), 'J/mol': (1, 2, -2, 0, 0, -1, 0),
    'W/m^2': (1, 0, -3, 0, 0, 0, 0), 'N/m': (1, 0, -2, 0, 0, 0, 0),
}
ALLOWED_FUNCS = {'sqrt': math.sqrt, 'exp': math.exp, 'log': math.log,
                 'log10': math.log10, 'sin': math.sin, 'cos': math.cos,
                 'tan': math.tan, 'abs': abs, 'pi': math.pi}
ALLOWED_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub,
                 ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd, ast.Call,
                 ast.Name, ast.Load, ast.Constant, ast.Mod)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f'INPUT_UNUSABLE {path}: {e}', file=sys.stderr)
        sys.exit(2)


def unit_dim(u):
    if isinstance(u, dict):
        base = {'kg': 0, 'm': 1, 's': 2, 'A': 3, 'K': 4, 'mol': 5, 'cd': 6}
        d = [0] * 7
        for k, v in sorted(u.items()):
            if k in base:
                d[base[k]] = v
        return tuple(d)
    if isinstance(u, str):
        if u in UNIT_TABLE:
            return UNIT_TABLE[u]
        # 简单组合 unit^exp 解析
        m = __import__('re').match(r'^([A-Za-z*^/\-]+)$', u)
        if m and u in UNIT_TABLE:
            return UNIT_TABLE[u]
    return None


def dim_add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def dim_sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dim_mul(a, k):
    return tuple(x * k for x in a)


def safe_eval(expr, values):
    """AST 白名单求值。返回 (value, error)。"""
    try:
        tree = ast.parse(expr, mode='eval')
    except SyntaxError as e:
        return None, f'syntax_error:{e}'
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            return None, f'forbidden_node:{type(node).__name__}'
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCS:
                return None, 'forbidden_call'
        if isinstance(node, ast.Name) and node.id not in values and node.id not in ALLOWED_FUNCS:
            return None, f'undefined_symbol:{node.id}'

    def ev(n):
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)):
                return float(n.value)
            raise ValueError('non_numeric_constant')
        if isinstance(n, ast.Name):
            if n.id in values:
                return float(values[n.id])
            return ALLOWED_FUNCS[n.id]
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            l, r = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                return l + r
            if isinstance(n.op, ast.Sub):
                return l - r
            if isinstance(n.op, ast.Mult):
                return l * r
            if isinstance(n.op, ast.Div):
                if r == 0:
                    raise ZeroDivisionError('division_by_zero')
                return l / r
            if isinstance(n.op, ast.Pow):
                if l < 0 and not float(r).is_integer():
                    raise ValueError('negative_base_fractional_power')
                return l ** r
            if isinstance(n.op, ast.Mod):
                return l % r
        if isinstance(n, ast.Call):
            args = [ev(x) for x in n.args]
            f = ALLOWED_FUNCS[n.func.id]
            if n.func.id == 'sqrt' and args[0] < 0:
                raise ValueError('sqrt_of_negative')
            return f(*args)
        raise ValueError('unsupported')

    try:
        return ev(tree.body), ''
    except (ValueError, ZeroDivisionError, OverflowError) as e:
        return None, f'eval_error:{e}'


def expr_dim(expr, units):
    """AST 量纲推导。返回 (dim, error)。加减须同量纲。"""
    try:
        tree = ast.parse(expr, mode='eval')
    except SyntaxError as e:
        return None, f'syntax:{e}'

    def dv(n):
        if isinstance(n, ast.Constant):
            return UNIT_TABLE['']
        if isinstance(n, ast.Name):
            if n.id in ('pi',):
                return UNIT_TABLE['']
            if n.id in units:
                d = unit_dim(units[n.id])
                if d is None:
                    raise ValueError(f'unknown_unit:{n.id}')
                return d
            if n.id in ALLOWED_FUNCS:
                return UNIT_TABLE['']
            raise ValueError(f'undefined:{n.id}')
        if isinstance(n, ast.UnaryOp):
            return dv(n.operand)
        if isinstance(n, ast.BinOp):
            l, r = dv(n.left), dv(n.right)
            if isinstance(n.op, (ast.Add, ast.Sub)):
                if l != r:
                    raise ValueError(f'dim_mismatch_add:{l}+{r}')
                return l
            if isinstance(n.op, ast.Mult):
                return dim_add(l, r)
            if isinstance(n.op, ast.Div):
                return dim_sub(l, r)
            if isinstance(n.op, ast.Pow):
                if isinstance(n.right, ast.Constant) and isinstance(n.right.value, (int, float)):
                    return dim_mul(l, n.right.value)
                if isinstance(n.right, ast.UnaryOp) and isinstance(n.right.op, ast.USub) \
                   and isinstance(n.right.operand, ast.Constant):
                    return dim_mul(l, -n.right.operand.value)
                raise ValueError('power_exponent_not_literal')
        if isinstance(n, ast.Call):
            # sqrt: 量纲减半；其余超越函数须无量纲
            if n.func.id == 'sqrt':
                d = dv(n.args[0])
                if any(x % 2 != 0 for x in d):
                    raise ValueError('sqrt_odd_dimension')
                return dim_mul(d, 0.5)
            for x in n.args:
                if dv(x) != UNIT_TABLE['']:
                    raise ValueError(f'transcendental_dimful:{n.func.id}')
            return UNIT_TABLE['']
        raise ValueError('unsupported_dim')

    try:
        return dv(tree.body), ''
    except ValueError as e:
        return None, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--verify', required=True)
    ap.add_argument('--formulas', required=True)
    ap.add_argument('--derivations', default='')
    ap.add_argument('--out', default='.')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    checks = load_json(a.verify).get('checks', [])
    formulas = load_json(a.formulas).get('formulas', [])
    derivations = load_json(a.derivations).get('derivations', []) if a.derivations else []
    known_eq = sorted({f.get('source_id', '') for f in formulas if f.get('source_id')} |
                      {f.get('eq_id', '') for f in formulas if f.get('eq_id')})

    blocking, recovery, errors_found = [], [], []
    empty_input = (len(checks) == 0 and len(derivations) == 0)
    if empty_input:
        recovery.append('empty_verify: 无核验项与推导，不得宣称算得回/推得顺')

    num_rows, dim_rows = [], []
    for c in sorted(checks, key=lambda x: x.get('check_id', '')):
        cid = c.get('check_id', '')
        issues = []
        expr = c.get('expression', '')
        inputs = c.get('inputs', {})
        values = {}
        units = {}
        for sym in sorted(inputs):
            iv = inputs[sym]
            if isinstance(iv, dict):
                values[sym] = iv.get('value')
                units[sym] = iv.get('unit', '')
            else:
                values[sym] = iv
                units[sym] = ''
                issues.append(f'input_without_unit:{sym}')
        if not expr:
            issues.append('expression_missing')
        computed_actual, err = safe_eval(expr, values) if expr else (None, 'no_expr')
        if err:
            issues.append(f'eval:{err}')
            recovery.append(f'insufficient_evidence:{cid}:{err}（不得填 0 冒充）')
            errors_found.append({'check_id': cid, 'type': 'insufficient_evidence', 'detail': err})
        reported = c.get('computed')
        if computed_actual is not None and reported is not None:
            try:
                rep = float(reported)
                denom = max(abs(rep), 1e-12)
                if abs(computed_actual - rep) / denom > 1e-6:
                    issues.append(f'computed_mismatch:reported={rep},actual={computed_actual}')
                    errors_found.append({'check_id': cid, 'type': 'transcription',
                                         'detail': f'reported {rep} != recomputed {computed_actual}'})
            except (TypeError, ValueError):
                issues.append('computed_not_numeric')
        elif computed_actual is not None and reported is None:
            issues.append('computed_missing')
        # 量纲
        ru = c.get('result_unit', '')
        dim, derr = expr_dim(expr, units) if expr else (None, 'no_expr')
        if derr:
            issues.append(f'dimension:{derr}')
            dim_rows.append([cid, expr[:50], '', str(ru), 'FAIL', derr])
        else:
            expect = unit_dim(ru)
            if expect is None:
                issues.append(f'result_unit_unknown:{ru}')
                dim_rows.append([cid, expr[:50], str(dim), str(ru), 'FAIL', 'unknown_result_unit'])
            elif tuple(dim) != tuple(expect):
                issues.append(f'unit_mismatch:expr_dim={dim},claimed={expect}')
                errors_found.append({'check_id': cid, 'type': 'unit',
                                     'detail': f'{dim} != {expect}'})
                dim_rows.append([cid, expr[:50], str(dim), str(expect), 'FAIL', 'unit_mismatch'])
            else:
                dim_rows.append([cid, expr[:50], str(dim), str(expect), 'PASS', ''])
        # 数量级
        pv = c.get('paper_value')
        match = None
        if pv is not None and computed_actual is not None:
            try:
                pvf = float(pv)
                rel = abs(computed_actual - pvf) / max(abs(pvf), 1e-12)
                match = rel <= 0.05
                if not match:
                    issues.append(f'magnitude_flag:rel_dev={rel:.3f}')
                    errors_found.append({'check_id': cid, 'type': 'magnitude',
                                         'detail': f'computed {computed_actual} vs paper {pvf}, rel_dev {rel:.3f}'})
            except (TypeError, ValueError):
                issues.append('paper_value_not_numeric')
        elif pv is None:
            recovery.append(f'paper_value_null:{cid}（论文未报告，match=null 诚实标注）')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'check:{cid}', ';'.join(issues)))
        num_rows.append([cid, c.get('eq_id', ''),
                         f'{computed_actual:.6g}' if computed_actual is not None else 'EVAL_FAIL',
                         str(reported), str(pv), str(match), v, ';'.join(issues)])

    # ---- 推导审计 ----
    der_rows = []
    for d in sorted(derivations, key=lambda x: x.get('eq_id', '')):
        eid = d.get('eq_id', '')
        issues = []
        deps = sorted(d.get('depends_on', []))
        for dep in deps:
            if dep not in known_eq:
                issues.append(f'dependency_unknown:{dep}')
        steps = d.get('steps', [])
        if not steps:
            issues.append('no_steps')
        ns = [s.get('n') for s in steps]
        if ns != list(range(1, len(steps) + 1)):
            issues.append(f'step_numbers_invalid:{ns}')
        for s in sorted(steps, key=lambda x: x.get('n', 0)):
            if not s.get('action'):
                issues.append(f'step{s.get("n")}_action_missing')
            if not s.get('assumption'):
                issues.append(f'step{s.get("n")}_assumption_missing（为什么成立必须可检查）')
            for u in sorted(s.get('uses', [])):
                if u not in known_eq and u not in deps:
                    issues.append(f'step{s.get("n")}_uses_unknown:{u}')
        v = 'PASS' if not issues else 'FAIL'
        if issues:
            blocking.append((f'derivation:{eid}', ';'.join(issues)))
        der_rows.append([eid, ','.join(deps), len(steps), v, ';'.join(issues)])

    checks_rows = [
        ('checks_eq_rows', len(checks), len(num_rows)),
        ('derivations_eq_rows', len(derivations), len(der_rows)),
        ('checks_pass_eq_total', len(checks), sum(1 for r in num_rows if r[6] == 'PASS')),
        ('derivations_pass_eq_total', len(derivations), sum(1 for r in der_rows if r[3] == 'PASS')),
        ('dimension_rows_eq_checks', len(checks), len(dim_rows)),
    ]
    rec_rows = []
    all_pass = True
    for name, exp, act in checks_rows:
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

    wcsv('numeric_verify.csv',
         ['check_id', 'eq_id', 'recomputed', 'reported', 'paper_value', 'match', 'verdict', 'issues'],
         num_rows)
    wcsv('dimension_check.csv',
         ['check_id', 'expression', 'expr_dim', 'claimed_dim', 'verdict', 'note'], dim_rows)
    wcsv('derivation_audit.csv',
         ['eq_id', 'depends_on', 'steps_n', 'verdict', 'issues'], der_rows)
    wcsv('verify_reconciliation.csv', ['check', 'expected', 'actual', 'result'], rec_rows)
    with open(os.path.join(a.out, 'errors_found.json'), 'w', encoding='utf-8') as f:
        json.dump({'errors_found': errors_found, 'recovery': sorted(recovery),
                   'status_hint': 'empty_input' if empty_input else ('partial' if recovery else 'success')},
                  f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f'numeric_verify: checks={len(checks)} derivations={len(derivations)} '
          f'errors_found={len(errors_found)}; checks={len(rec_rows)} blocking={len(blocking)}')
    if empty_input:
        print('EMPTY_INPUT', file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
