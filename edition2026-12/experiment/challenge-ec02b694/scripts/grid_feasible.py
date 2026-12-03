#!/usr/bin/env python3
"""有限参数域网格枚举 + 联合可行筛选（本题 bounded_parameter_optimization 的核心证据）。

用法:
    python3 grid_feasible.py domains.json constraints.json [--max 5000] [--out grid_search.csv]

domains.json:
    {"temp": {"type":"range","min":25,"max":45,"step":5,"unit":"degC"},
     "time": {"type":"enum","values":[1,2,4],"unit":"h"},
     "conc": {"type":"range","min":0.1,"max":1.0,"step":0.3}}

constraints.json（约束必须来自材料或组织方合同，不自造）:
    {"constraints":[
      {"id":"C1","type":"linear","lhs":{"temp":1,"time":2},"op":"<=","rhs":50,
       "basis":"材料耐温-时间联合上限 SOP-S12"},
      {"id":"C2","type":"expr","expr":"temp <= 40","basis":"材料耐温 40degC"},
      {"id":"C3","type":"bound","param":"conc","op":"<=","value":0.8,"basis":"溶解度"}
    ],
    "constants":{"material_limit":40}}

输出 grid_search.csv:
    combo_id,<各参数>,in_domain,violated,joint_feasible
另出 grid_summary.json: total/in_domain/joint_feasible/violation_counts/coarsened。
网格规模超 --max 时按 step 倍增粗化并在 summary 记明粗化倍数与实际覆盖率，
不静默抽样冒充全枚举。存在 0 个可行组合时退出码 1（须放宽约束或扩域，交人决策）。
expr 求值使用受限 eval（仅算术与比较，无内建函数），不接受任意代码。
"""
import argparse
import csv
import itertools
import json
import sys

SAFE = {'__builtins__': {}}
OPS = {'<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b,
       '<': lambda a, b: a < b, '>': lambda a, b: a > b,
       '==': lambda a, b: abs(a - b) < 1e-9, '!=': lambda a, b: abs(a - b) >= 1e-9}


def axis(dom, mult=1):
    t = dom.get('type', 'range')
    if t == 'enum':
        vals = list(dom.get('values', []))
        return vals[::mult] if mult > 1 and len(vals) > 2 else vals
    lo, hi = float(dom['min']), float(dom['max'])
    st = float(dom.get('step') or (hi - lo) / 4 or 1) * mult
    out, v = [], lo
    while v <= hi + 1e-9:
        out.append(round(v, 10))
        v += st
    if not out or abs(out[-1] - hi) > 1e-9:
        out.append(hi)
    return out


def needed_vars(c):
    t = c.get('type', 'expr')
    if t == 'linear':
        return set(c.get('lhs', {}))
    if t == 'bound':
        return {c.get('param')}
    import re
    ids = set(re.findall(r'[A-Za-z_][A-Za-z_0-9]*', str(c.get('expr', ''))))
    return ids - {'and', 'or', 'not', 'True', 'False'}


def violated(combo, cons, consts):
    """返回 (违反列表, 不适用列表)。约束引用未知变量时判 NOT_APPLICABLE 而非违反。"""
    bad, na = [], []
    env = dict(consts)
    env.update(combo)
    for c in cons:
        cid = c.get('id', '?')
        t = c.get('type', 'expr')
        miss = needed_vars(c) - set(env)
        if miss:
            na.append('%s:NOT_APPLICABLE(missing %s)' % (cid, ','.join(sorted(miss))))
            continue
        try:
            if t == 'linear':
                lhs = sum(float(k) * combo.get(p, 0) for p, k in c['lhs'].items())
                if not OPS[c['op']](lhs, float(c['rhs'])):
                    bad.append(cid)
            elif t == 'bound':
                if not OPS[c['op']](combo.get(c['param'], 0), float(c['value'])):
                    bad.append(cid)
            else:
                if not eval(c['expr'], SAFE, env):  # noqa: S307 - restricted env
                    bad.append(cid)
        except Exception as e:
            bad.append('%s:EVAL_ERROR(%s)' % (cid, type(e).__name__))
    return bad, na


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('domains')
    ap.add_argument('constraints')
    ap.add_argument('--max', type=int, default=5000)
    ap.add_argument('--out', default='grid_search.csv')
    a = ap.parse_args()

    domains = json.load(open(a.domains, encoding='utf-8'))
    cj = json.load(open(a.constraints, encoding='utf-8'))
    cons = cj.get('constraints', [])
    consts = cj.get('constants', {})
    names = list(domains)

    mult, size = 1, 1
    for n in names:
        size *= max(len(axis(domains[n], 1)), 1)
    while size > a.max and mult < 64:
        mult *= 2
        size = 1
        for n in names:
            size *= max(len(axis(domains[n], mult)), 1)
    axes = [axis(domains[n], mult) for n in names]

    rows, vc, nac = [], {}, {}
    n_in = n_ok = 0
    for i, vals in enumerate(itertools.product(*axes), 1):
        combo = dict(zip(names, vals))
        in_dom = all(
            (v in domains[n].get('values', [])) if domains[n].get('type') == 'enum'
            else (float(domains[n]['min']) - 1e-9 <= v <= float(domains[n]['max']) + 1e-9)
            for n, v in combo.items())
        if in_dom:
            bad, na = violated(combo, cons, consts)
        else:
            bad, na = ['OUT_OF_DOMAIN'], []
        for b in bad:
            vc[b] = vc.get(b, 0) + 1
        for x in na:
            nac[x] = nac.get(x, 0) + 1
        if in_dom:
            n_in += 1
        ok = in_dom and not bad
        if ok:
            n_ok += 1
        rows.append([i] + [combo[n] for n in names] +
                    ['YES' if in_dom else 'NO', ';'.join(bad),
                     ';'.join(na), 'YES' if ok else 'NO'])

    with open(a.out, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['combo_id'] + names +
                   ['in_domain', 'violated', 'not_applicable', 'joint_feasible'])
        w.writerows(rows)
    summary = {'total_combos': len(rows), 'in_domain': n_in, 'joint_feasible': n_ok,
               'violation_counts': vc, 'not_applicable_counts': nac,
               'coarsened': mult > 1, 'step_multiplier': mult,
               'max_grid': a.max, 'axes_sizes': {n: len(x) for n, x in zip(names, axes)}}
    json.dump(summary, open('grid_summary.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('%s: %d combos, in_domain=%d, joint_feasible=%d, coarsened=%s(x%d)'
          % (a.out, len(rows), n_in, n_ok, mult > 1, mult))
    print('  violations: %s' % vc)
    if nac:
        print('  not_applicable (constraint refs variables absent from this domain): %s' % nac)
    if mult > 1:
        print('  NOTE step coarsened x%d to stay under %d; coverage is a subset, not full enumeration'
              % (mult, a.max))
    sys.exit(0 if n_ok else 1)


if __name__ == '__main__':
    main()